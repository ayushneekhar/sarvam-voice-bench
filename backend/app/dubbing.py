"""Dubbing jobs. Visitors only ever see our own IDs, never Sarvam's job IDs."""

import asyncio
import time
import uuid

from fastapi import HTTPException

from . import limits, sarvam, store
from .config import DUB_KEEP_HOURS, DUB_TIMEOUT_S, Settings

_POLL_SECONDS = 3.0

# The last answer per job, so that many visitors or fast polling reach Sarvam only every few
# seconds. In memory, like the rate limits: run a single worker process.
_seen: dict[str, tuple[float, sarvam.DubProgress]] = {}
_locks: dict[str, asyncio.Lock] = {}


def _answer(dub_id: str, progress: sarvam.DubProgress) -> dict:
    done = progress.state == "completed"
    return {
        "id": dub_id,
        "status": progress.state,
        "progress": progress.percent,
        "step": progress.step,
        "audio_url": f"/api/clips/{dub_id}.wav" if done else None,
    }


async def start(wav: bytes, source: str, target: str, settings: Settings) -> dict:
    if not settings.api_key:
        raise sarvam.SarvamError(503, "The server is missing its Sarvam API key.")
    limits.count_dub()
    now = time.time()
    store.delete_old_dubs(now - DUB_KEEP_HOURS * 3600)
    job_id = await sarvam.start_dub(wav, source, target, settings)
    dub_id = uuid.uuid4().hex
    store.save_dub(dub_id, job_id, now)
    return _answer(dub_id, sarvam.DubProgress("running", 0, "Queued"))


async def status(dub_id: str, settings: Settings) -> dict:
    dub = store.get_dub(dub_id)
    if dub is None:
        raise HTTPException(404, "Dub not found")
    lock = _locks.setdefault(dub_id, asyncio.Lock())
    async with lock:
        progress = await _progress(dub_id, dub, settings)
    if progress.state != "running":
        _locks.pop(dub_id, None)
    return _answer(dub_id, progress)


async def _progress(dub_id: str, dub: dict, settings: Settings) -> sarvam.DubProgress:
    if store.clip_path(dub_id):
        _seen.pop(dub_id, None)
        return sarvam.DubProgress("completed", 100, "Completed")
    checked, last = _seen.get(dub_id, (float("-inf"), None))
    if last and (last.state == "failed" or time.monotonic() - checked < _POLL_SECONDS):
        return last
    try:
        progress = await sarvam.dub_progress(dub["job_id"], settings)
    except sarvam.SarvamError as error:
        if error.status_code != 429:
            raise
        progress = last or sarvam.DubProgress("running", 0, "Waiting")  # ask again later
    if progress.audio:
        store.save_clip(dub_id, progress.audio)
        _seen.pop(dub_id, None)
        return progress
    if progress.state == "running" and time.time() - dub["created_at"] > DUB_TIMEOUT_S:
        progress = sarvam.DubProgress("failed", progress.percent, "Dubbing took too long.")
    _seen[dub_id] = (time.monotonic(), progress)
    return progress
