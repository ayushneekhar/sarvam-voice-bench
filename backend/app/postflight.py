"""Postflight: a quick look at the audio itself, for faults that a transcript cannot show.

A clip can score 0% WER and still buzz for a second or go silent mid-sentence. The limits were
set on the saved clips of this bench. The buzz check has only ever had one true example, so
treat it as a prompt to listen.
"""

import io
import wave

import numpy as np

FRAME_S = 0.01
SILENCE_DBFS = -45.0
DEAD_AIR_MS = 600  # voice activity detectors often end a turn after 500 to 600 ms
CLIP_LEVEL = 0.999
CLIP_RUN = 3  # this many samples in a row at full scale can be heard
BUZZ_S = 0.6  # the longest onset of a clean clip was 0.32 s, and the known fault is 1.38 s
_MAX_REGIONS = 20


def _dbfs(level: float) -> float:
    return round(20 * float(np.log10(max(level, 1e-6))), 2)


def _runs(flags: np.ndarray) -> np.ndarray:
    """Start and end (exclusive) of every run of True."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], flags.astype(np.int8), [0]))))
    return edges.reshape(-1, 2)


def _frame_levels(samples: np.ndarray, size: int) -> np.ndarray:
    """RMS of each frame in dBFS. The last frame may be short."""
    starts = np.arange(0, len(samples), size)
    counts = np.minimum(size, len(samples) - starts)
    rms = np.sqrt(np.add.reduceat(samples**2, starts) / counts)
    return 20 * np.log10(np.maximum(rms, 1e-6))


def _buzz(samples: np.ndarray, rate: int) -> float:
    """Seconds of steady hum before the first vowel, or 0.

    A drawn-out "vvv" has nearly all its energy in the fundamental, below 300 Hz. As soon as a
    vowel starts, the band above 300 Hz takes over.
    """
    size, hop = int(0.04 * rate), int(0.02 * rate)
    head = samples[: 5 * rate]
    if len(head) < size + hop:
        return 0.0
    frames = np.lib.stride_tricks.sliding_window_view(head, size)[::hop]
    level = 20 * np.log10(np.maximum(np.sqrt((frames**2).mean(axis=1)), 1e-6))
    power = np.abs(np.fft.rfft(frames * np.hanning(size), axis=1)) ** 2
    hertz = np.fft.rfftfreq(size, 1 / rate)
    total = power.sum(axis=1) + 1e-12
    low = power[:, (hertz >= 60) & (hertz < 300)].sum(axis=1) / total
    middle = power[:, (hertz >= 300) & (hertz < 1000)].sum(axis=1) / total
    loud = level > SILENCE_DBFS
    if not loud.any():
        return 0.0
    first = last = int(np.argmax(loud))
    for i in range(first, len(frames)):
        if loud[i] and low[i] > 0.6 and middle[i] < 0.16:
            last = i
        elif i - last > 2:
            break
    return round((last + 1) * hop / rate, 3) if (last - first) * hop / rate >= BUZZ_S else 0.0


def check(wav: bytes) -> dict | None:
    """The report on a clip, or None if it is not 16-bit PCM."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as source:
            channels, width, rate = source.getnchannels(), source.getsampwidth(), source.getframerate()
            raw = source.readframes(source.getnframes())
    except (wave.Error, EOFError):
        return None
    raw = raw[: len(raw) // (2 * channels) * 2 * channels]
    if width != 2 or not raw or rate < 1000:
        return None
    levels = np.frombuffer(raw, "<i2").reshape(-1, channels) / 32768
    samples = levels.mean(axis=1)

    regions: list[dict] = []

    def mark(start: float, end: float, label: str, kind: str) -> None:
        regions.append({"start_s": round(start, 3), "end_s": round(end, 3), "label": label, "kind": kind})

    size = int(FRAME_S * rate)
    loud = np.flatnonzero(_frame_levels(samples, size) >= SILENCE_DBFS)
    duration = round(len(samples) / rate, 3)
    buzz = _buzz(samples, rate)
    if buzz:
        mark(0, buzz, f"Buzz before word · {buzz:.2f} s", "buzz")

    # Silence between the first and the last sound.
    gaps = []
    for before, after in zip(loud, loud[1:]):
        # Rounded to whole milliseconds before subtracting, as in the saved evidence.
        start_ms = round((int(before) + 1) * size / rate * 1000)
        end_ms = round(int(after) * size / rate * 1000)
        if end_ms - start_ms > DEAD_AIR_MS:
            inside = samples[(int(before) + 1) * size : int(after) * size]
            zeros = _runs(inside == 0)
            zero_ms = round(1000 * int(max(zeros[:, 1] - zeros[:, 0], default=0)) / rate)
            gaps.append({"start_s": start_ms / 1000, "end_s": end_ms / 1000, "duration_ms": end_ms - start_ms})
            note = f" ({zero_ms} ms digital zero)" if zero_ms >= 100 else ""
            mark(start_ms / 1000, end_ms / 1000, f"{end_ms - start_ms} ms gap{note}", "dead_air")

    hot = (np.abs(levels) >= CLIP_LEVEL).any(axis=1)
    clipped = int((np.abs(levels) >= CLIP_LEVEL).sum())
    runs = _runs(hot)
    sustained = bool(len(runs)) and int((runs[:, 1] - runs[:, 0]).max()) >= CLIP_RUN
    spots: list[list[int]] = []
    for start, end in runs.tolist():  # hits within 50 ms are one place to look at
        if spots and start - spots[-1][1] < 0.05 * rate:
            spots[-1][1] = end
            spots[-1][2] += end - start
        else:
            spots.append([start, end, end - start])
    for start, end, count in spots:
        label = f"{count} sample{'s' if count > 1 else ''} at full scale"
        mark(max(0, start / rate - 0.01), min(duration, end / rate + 0.01), label, "clip")

    silent = not len(loud)
    if silent:
        mark(0, duration, "No sound", "dead_air")
    # Lone samples at full scale are listed, but they are in a third of all clips and nobody hears them.
    status = "fail" if silent or buzz or sustained else "warn" if gaps else "pass"
    return {
        "status": status,
        "duration_s": duration,
        "rms_dbfs": _dbfs(float(np.sqrt((levels**2).mean()))),
        "peak_dbfs": _dbfs(float(np.abs(levels).max())),
        "clipped_samples": clipped,
        "dead_air_gaps": gaps,
        "leading_buzz_s": buzz or None,
        "regions": sorted(regions, key=lambda region: region["start_s"])[:_MAX_REGIONS],
    }
