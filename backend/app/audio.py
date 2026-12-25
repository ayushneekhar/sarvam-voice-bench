"""WAV helpers. Saaras rejects clips over 30 s, and 500 characters can run longer."""

import array
import io
import sys
import wave

MAX_ASR_SECONDS = 28.0
_SEARCH_SECONDS = 10.0
_WINDOW_SECONDS = 0.2


def _write(params: wave._wave_params, frames: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(params.nchannels)
        out.setsampwidth(params.sampwidth)
        out.setframerate(params.framerate)
        out.writeframes(frames)
    return buffer.getvalue()


def _read(wav: bytes) -> tuple[wave._wave_params, bytes]:
    with wave.open(io.BytesIO(wav), "rb") as source:
        return source.getparams(), source.readframes(source.getnframes())


def pcm_wav(frames: bytes, rate: int) -> bytes:
    """A mono 16-bit WAV."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(frames)
    return buffer.getvalue()


def join_wavs(parts: list[bytes]) -> bytes:
    """One WAV from all parts; raises wave.Error or EOFError if a part is not a WAV."""
    decoded = [_read(part) for part in parts]
    if len(parts) < 2:
        return parts[0] if parts else b""
    return _write(decoded[0][0], b"".join(frames for _, frames in decoded))


def _quietest_cut(samples: array.array, low: int, high: int, window: int) -> int:
    """Middle of the quietest window in [low, high), as a sample index."""
    step = max(1, window // 4)
    stride = max(1, window // 200)  # a subsample is enough to find a pause
    starts = range(low, max(low + 1, high - window), step)
    best = min(starts, key=lambda s: sum(abs(v) for v in samples[s : s + window : stride]))
    return best + window // 2


def split_for_asr(wav: bytes, max_seconds: float = MAX_ASR_SECONDS) -> list[bytes]:
    """Split a long clip at pauses so that every part is at most `max_seconds`."""
    params, frames = _read(wav)
    frame_size = params.nchannels * params.sampwidth
    limit = int(max_seconds * params.framerate)
    total = len(frames) // frame_size
    if total <= limit:
        return [wav]

    samples = None
    if params.sampwidth == 2 and params.nchannels == 1:
        samples = array.array("h", frames[: total * 2])
        if sys.byteorder == "big":
            samples.byteswap()

    parts, start = [], 0
    while total - start > limit:
        end = start + limit
        if samples is not None:
            search = int(min(_SEARCH_SECONDS, max_seconds / 2) * params.framerate)
            end = _quietest_cut(
                samples, end - search, end, int(_WINDOW_SECONDS * params.framerate)
            )
        parts.append(_write(params, frames[start * frame_size : end * frame_size]))
        start = end
    parts.append(_write(params, frames[start * frame_size :]))
    return parts
