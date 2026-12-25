"""Per-IP rate limits and body size limits for the endpoints that cost money.

Counts live in memory, so run a single worker process.
"""

import ipaddress
import math
import time
from collections import deque

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from . import config

PAID_PATHS = {
    "/api/synthesize", "/api/stress-test", "/api/translate", "/api/direct-script",
    "/api/dictate", "/api/extract-document",
}  # fmt: skip
PAID_PREFIX = "/api/analyze-run/"
UPLOAD_PATHS = {"/api/dictate", "/api/extract-document"}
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


class PaidEndpointGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)

        path = scope["path"]
        if path in PAID_PATHS or path.startswith(PAID_PREFIX):
            wait = retry_after(client_ip(scope), time.monotonic())
            if wait:
                unit = f"{wait} seconds" if wait <= 90 else f"{math.ceil(wait / 60)} minutes"
                response = JSONResponse(
                    {"detail": f"Too many requests. Try again in {unit}."},
                    status_code=429,
                    headers={"Retry-After": str(wait)},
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
