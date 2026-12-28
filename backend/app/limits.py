"""Rate limits, a daily cap and body size limits for the endpoints that cost money.

Per-IP counts live in memory, so run a single worker process. The daily count is in the
database, so a restart does not hand out a new budget. Both count requests, not credits.
"""

import ipaddress
import math
import time
from collections import deque
from datetime import UTC, datetime

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from . import config, store

PAID_PATHS = {
    "/api/synthesize", "/api/stress-test", "/api/translate", "/api/direct-script",
    "/api/dictate", "/api/extract-document", "/api/prism/evaluate", "/api/semantic-similarity",
    "/api/dub", "/api/voice-agent/turn", "/api/token-factory/compare", "/v1/audio/speech",
}  # fmt: skip
PAID_PREFIX = "/api/analyze-run/"
# These answer from saved data or on this machine. The audit calls charge() itself when a live check is asked for.
FREE_POST_PATHS = {"/api/cowork/audit", "/api/cowork/mcp", "/api/shield/preview"}
UPLOAD_PATHS = {"/api/dictate", "/api/extract-document", "/api/dub"}
MAX_JSON_BYTES = 64 * 1024

_calls: dict[str, deque[float]] = {}


def reset() -> None:
    _calls.clear()


def client_ip(scope) -> str:
    """The visitor's address. The Cloudflare header only counts when the tunnel sent it."""
    address = scope["client"][0] if scope.get("client") else "unknown"
    try:
        if ipaddress.ip_address(address).is_loopback:
            address = Headers(scope=scope).get("cf-connecting-ip", address)
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address if len(address) <= 64 else "unknown"
    # One IPv6 customer usually holds a whole /64.
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)


def retry_after(ip: str, now: float) -> int:
    """0 if the call may go ahead (and is counted), else the seconds to wait."""
    for key in [k for k, times in _calls.items() if now - times[-1] >= 3600]:
        del _calls[key]
    times = _calls.get(ip, deque())
    while times and now - times[0] >= 3600:
        times.popleft()
    waits = [0.0]
    per_minute, per_hour = config.rate_limits()
    for limit, window in ((per_minute, 60), (per_hour, 3600)):
        # The call that must expire before another one fits. A limit of 0 means no limit.
        if limit and len(times) >= limit and now - times[-limit] < window:
            waits.append(window - (now - times[-limit]))
    if max(waits) > 0:
        return math.ceil(max(waits))
    times.append(now)
    _calls[ip] = times
    return 0


def refusal(ip: str) -> tuple[str, int] | None:
    """Why a paid call may not go ahead and the seconds to wait, or None once it is counted."""
    wait = retry_after(ip, time.monotonic())
    if wait:
        unit = f"{wait} seconds" if wait <= 90 else f"{math.ceil(wait / 60)} minutes"
        return f"Too many requests. Try again in {unit}.", wait
    now = datetime.now(UTC)
    limit = config.global_daily_limit()
    if limit and not store.count_paid_call(now.date().isoformat(), limit):
        seconds_today = now.hour * 3600 + now.minute * 60 + now.second
        return (
            "Today's shared budget for live Sarvam calls is used up. You can still explore the "
            "saved runs and their audio, and demo mode. Live calls return at 00:00 UTC.",
            86400 - seconds_today,
        )
    return None


def charge(scope) -> None:
    """Count a paid call from an endpoint that is otherwise free."""
    if refused := refusal(client_ip(scope)):
        detail, wait = refused
        raise HTTPException(429, detail, headers={"Retry-After": str(wait)})


def count_dub() -> None:
    """Dubbing costs far more than the other calls, so it has a daily cap of its own."""
    limit = config.dubbing_daily_limit()
    if limit and not store.count_paid_call(f"{datetime.now(UTC).date().isoformat()} dub", limit):
        raise HTTPException(
            429, "Today's shared budget for dubbing is used up. It returns at 00:00 UTC."
        )


class PaidEndpointGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)

        path = scope["path"]
        if path in PAID_PATHS or path.startswith(PAID_PREFIX):
            if refused := refusal(client_ip(scope)):
                detail, wait = refused
                response = JSONResponse(
                    {"detail": detail}, status_code=429, headers={"Retry-After": str(wait)}
                )
                return await response(scope, receive, send)

        limit = config.MAX_UPLOAD_BYTES + 4096 if path in UPLOAD_PATHS else MAX_JSON_BYTES
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, "The upload is too large.")
            return message

        await self.app(scope, limited_receive, send)
