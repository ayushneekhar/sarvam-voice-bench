#!/usr/bin/env python3
"""Build the flagship 60-second Sarvam Voice Lab Launch Demo Film (demo-v3.mp4).

Renders 1920x1080 @ 30fps editorial motion graphics (PyCairo + PangoCairo with
HarfBuzz Indic shaping) driven by REAL saved WAV clips from backend/data/clips/
and ZERO mockups. Mixes unaltered real bug clips with ducked dark-studio ambient
sound design and masters to EBU R128 -14 LUFS stereo AAC + H.264 High Profile.

NDA rule: never mention any unreleased model's internal name or preview docs URL.
Always refer to "Sarvam's latest TTS model" or "Bulbul".
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import html
import json
import math
import multiprocessing
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave

import numpy as np

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------

DEFAULT_CLIPS_DIR = Path("/home/ayushlive/code/sarvam-voice-bench/backend/data/clips")
DEFAULT_OUTPUT = Path("/home/ayushlive/code/sarvam-voice-bench/backend/static/demo-v3.mp4")

W, H = 1920, 1080
FPS = 30
DURATION_S = 60.0
TOTAL_FRAMES = int(DURATION_S * FPS)  # 1800 frames
AUDIO_SR = 48000

# Color Palette (hex -> normalized RGB)
def hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


C_BG = hex_rgb("#0B0D11")
C_SURFACE = hex_rgb("#131720")
C_SURFACE_HI = hex_rgb("#181D29")
C_WELL = hex_rgb("#0C0F16")
C_BORDER = hex_rgb("#242B3B")
C_BORDER_SUBTLE = hex_rgb("#1B2130")

C_TEXT = hex_rgb("#F5F5F7")
C_TEXT_SUB = hex_rgb("#A1A8B8")
C_TEXT_MUTED = hex_rgb("#6B7280")

C_RED = hex_rgb("#FF4D4F")
C_AMBER = hex_rgb("#F59E0B")
C_GREEN = hex_rgb("#10B981")
C_CYAN = hex_rgb("#38BDF8")
C_INDIGO = hex_rgb("#818CF8")

FONT_SANS = "Ubuntu Sans"
FONT_MONO = "Ubuntu Sans Mono"

# Real saved clips featured in the 60-second film (all from backend/data/clips/)
CLIP_SPECS = [
    {
        "key": "closing_laugh",
        "probe_id": "closing-laugh-en",
        "filename": "4bf5eadc333946a19fef4376d6d84fd1.wav",
        "slice_start": 0.00,
        "slice_end": 5.68,
        "film_start": 0.70,
        "fault_range": (1.70, 2.55),  # "By La." spoken for [/LAUGH]
        "theme": "red",
        "duck_mode": "speech",
        "bars": 170,
        "label": "closing-laugh-en · aditi_en_stories · en-IN",
        "req_id": "20261226_a1342cff-7c0d-4c5a-8678-f31fb7d71442",
    },
    {
        "key": "codes_en",
        "probe_id": "codes-en",
        "filename": "3ddeab9aa92a43ceabdfda6def14939d.wav",
        "slice_start": 0.00,
        "slice_end": 5.15,
        "film_start": 9.05,
        "fault_range": (0.85, 1.85),  # "I D N" spoken for IND
        "theme": "red",
        "duck_mode": "speech",
        "bars": 120,
        "label": "codes-en · aparna_en_companion · en-IN",
        "req_id": "20261226_0a37c720-1297-4b91-9319-a6f2162a2c48",
    },
    {
        "key": "markdown_en",
        "probe_id": "markdown-en",
        "filename": "eaaa6c56a3ea44ae9a64a81b17c04c6b.wav",
        "slice_start": 0.00,
        "slice_end": 3.40,
        "film_start": 14.70,
        "fault_range": (0.00, 1.85),  # "Hashtag, hashtag" spoken for ##
        "theme": "red",
        "duck_mode": "speech",
        "bars": 120,
        "label": "markdown-en · aparna_en_companion · en-IN",
        "req_id": "20261226_f2abd6ff-8b33-42e9-81d4-17faccf17413",
    },
    {
        "key": "astra_what",
        "probe_id": "what",
        "filename": "65c5c443a4094f1d8e0a722cc7677f15.wav",
        "slice_start": 0.00,
        "slice_end": 2.08,
        "film_start": 19.60,
        "fault_range": (0.00, 1.371),  # 1.371s sustained "vvvv" buzz onset
        "theme": "red",
        "duck_mode": "silent_bed",  # complete silence on bed so buzz is crystal clear
        "bars": 180,
        "label": "what · aparna_en_companion · en-IN",
        "req_id": "20261226_a562d1b6-aaec-438d-a7a8-7b1612fc2734",
    },
    {
        "key": "neon_kn",
        "probe_id": "neon-expr-kn",
        "filename": "175ca15126584e2db3bed97746173082.wav",
        "slice_start": 6.55,
        "slice_end": 10.60,
        "film_start": 22.80,
        "fault_range": (1.172, 1.841),  # 7.722s..8.391s = 669ms dead-air (503ms 0x0000)
        "theme": "red",
        "duck_mode": "silent_bed",  # complete silence on bed so 0x0000 gap is chilling
        "bars": 180,
        "label": "neon-expr-kn · chaitra_kn_conversation · kn-IN",
        "req_id": "20261226_1c17a12c-eae6-477b-af91-72be0f00dfda",
    },
    {
        "key": "neon_gu",
        "probe_id": "neon-num-gu",
        "filename": "bdf60b4355d84749a16d8161be31262e.wav",
        "slice_start": 3.25,
        "slice_end": 6.70,
        "film_start": 27.60,
        "fault_range": (0.35, 1.95),  # "બે શૂન્ય બે છ" = "two zero two six"
        "theme": "red",
        "duck_mode": "speech",
        "bars": 170,
        "label": "neon-num-gu · pooja_gu_conversational · gu-IN",
        "req_id": "20261226_d61db17d-76e4-4ef0-961a-9e3f272be706",
    },
    {
        "key": "mix_hinglish",
        "probe_id": "mix-hinglish",
        "filename": "62027f55efaf4faf9dbcbcfa9c5d4ac2.wav",
        "slice_start": 0.00,
        "slice_end": 4.10,
        "film_start": 41.60,
        "fault_range": None,
        "theme": "green",
        "duck_mode": "speech",
        "bars": 170,
        "label": "mix-hinglish · ishita_enhi_companion · hi-IN",
        "req_id": "20261226_24ecfbae-a774-4e2d-a2ee-3b99a407eb04",
    },
]

# Act boundaries (for timeline progress bar & scene dispatch)
ACTS = [
    (0.0, 8.5, "01 / COLD OPEN", C_RED),
    (8.5, 19.0, "02 / THE VERDICT", C_AMBER),
    (19.0, 33.5, "03 / WHY WER MISSED IT", C_RED),
    (33.5, 46.5, "04 / PREFLIGHT + POSTFLIGHT SHIELD", C_GREEN),
    (46.5, 60.0, "05 / 11-PRODUCT LIVE STACK", C_CYAN),
]


# ---------------------------------------------------------------------------
# Easing & Math Helpers
# ---------------------------------------------------------------------------

def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out_cubic(x: float) -> float:
    x = clamp(x)
    return 4 * x * x * x if x < 0.5 else 1.0 - ((-2 * x + 2) ** 3) / 2.0


def prog(t: float, t0: float, dur: float) -> float:
    if dur <= 0:
        return 1.0 if t >= t0 else 0.0
    return clamp((t - t0) / dur)


def fade_in_out(t: float, start: float, end: float, fi: float = 0.35, fo: float = 0.35) -> float:
    a = ease_out_cubic(prog(t, start, fi)) if fi > 0 else 1.0
    b = 1.0 - ease_out_cubic(prog(t, end - fo, fo)) if fo > 0 else 1.0
    return clamp(min(a, b))


# ---------------------------------------------------------------------------
# Audio Loading, Analysis, and Mastering
# ---------------------------------------------------------------------------

def load_wav_pcm(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        nch = w.getnchannels()
        raw = w.readframes(w.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if nch > 1:
        arr = arr.reshape(-1, nch).mean(axis=1)
    return arr, sr


def resample_wav_ffmpeg(path: Path, start_s: float, end_s: float, target_sr: int = AUDIO_SR) -> np.ndarray:
    """High-quality ffmpeg polyphase resample + exact slice to float32 mono."""
    dur = end_s - start_s
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{start_s:.6f}",
        "-t", f"{dur:.6f}",
        "-i", str(path),
        "-ar", str(target_sr),
        "-ac", "1",
        "-f", "f32le",
        "-",
    ]
    out = subprocess.check_output(cmd)
    return np.frombuffer(out, dtype=np.float32).astype(np.float64)


def analyze_clip_for_viz(spec: dict, clips_dir: Path) -> dict:
    """Extract real RMS bar envelope + per-frame 16-band FFT from actual WAV."""
    wav_path = clips_dir / spec["filename"]
    if not wav_path.is_file():
        raise FileNotFoundError(f"Missing real audio clip: {wav_path}")

    samples, sr = load_wav_pcm(wav_path)
    i0 = max(0, int(round(spec["slice_start"] * sr)))
    i1 = min(len(samples), int(round(spec["slice_end"] * sr)))
    seg = samples[i0:i1]
    dur = len(seg) / sr

    n_bars = spec["bars"]
    edges = np.linspace(0, len(seg), n_bars + 1, dtype=int)
    bars = []
    is_zero = []
    for k in range(n_bars):
        chunk = seg[edges[k]:edges[k + 1]]
        if len(chunk) == 0:
            bars.append(0.0)
            is_zero.append(True)
            continue
        rms = float(np.sqrt(np.mean(chunk * chunk)))
        peak = float(np.max(np.abs(chunk)))
        # Detect bit-exact or near-digital-zero windows cleanly
        if peak < 1e-4:
            bars.append(0.0)
            is_zero.append(True)
        else:
            # Blend RMS and peak with mild compression for editorial visual clarity
            val = 0.65 * rms + 0.35 * peak
            bars.append(val)
            is_zero.append(False)

    max_v = max(bars) if bars else 1.0
    if max_v < 1e-6:
        max_v = 1.0
    norm_bars = []
    for v, z in zip(bars, is_zero):
        if z:
            norm_bars.append(0.008)  # unmistakably flat digital zero!
        else:
            norm_bars.append(float(clamp((v / max_v) ** 0.62, 0.035, 1.0)))

    # Compute 16-band FFT per 30fps video frame of this clip
    n_vid_frames = max(1, int(math.ceil(dur * FPS)) + 2)
    win_len = 1024
    hann = np.hanning(win_len)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / sr)
    band_edges = np.geomspace(100.0, min(8000.0, sr * 0.48), 17)
    fft_frames = []
    for f in range(n_vid_frames):
        center = int((f / FPS) * sr)
        a = center - win_len // 2
        b = a + win_len
        buf = np.zeros(win_len, dtype=np.float64)
        sa = max(0, a)
        sb = min(len(seg), b)
        if sb > sa:
            buf[sa - a:sb - a] = seg[sa:sb]
        mag = np.abs(np.fft.rfft(buf * hann))
        bands = []
        for bi in range(16):
            mask = (freqs >= band_edges[bi]) & (freqs < band_edges[bi + 1])
            if np.any(mask):
                e = float(np.sqrt(np.mean(mag[mask] ** 2)))
            else:
                e = 0.0
            bands.append(e)
        fft_frames.append(bands)

    fft_arr = np.array(fft_frames, dtype=np.float64)
    p95 = float(np.percentile(fft_arr, 98)) if fft_arr.size else 1.0
    if p95 < 1e-6:
        p95 = 1.0
    fft_norm = np.clip((fft_arr / p95) ** 0.65, 0.02, 1.0).tolist()

    fault_frac = None
    if spec["fault_range"] is not None:
        fs, fe = spec["fault_range"]
        fault_frac = (clamp(fs / dur), clamp(fe / dur))

    return {
        "key": spec["key"],
        "probe_id": spec["probe_id"],
        "filename": spec["filename"],
        "film_start": spec["film_start"],
        "film_end": spec["film_start"] + dur,
        "dur": dur,
        "slice_start": spec["slice_start"],
        "slice_end": spec["slice_end"],
        "fault_range": spec["fault_range"],
        "fault_frac": fault_frac,
        "theme": spec["theme"],
        "label": spec["label"],
        "req_id": spec["req_id"],
        "bars": norm_bars,
        "is_zero": is_zero,
        "fft": fft_norm,
    }


def synthesize_audio_master(clips_dir: Path, tmp_dir: Path) -> tuple[Path, dict]:
    """Build 60.0s 48kHz stereo master mixing 7 real clips + ducked studio bed, mastered to -14 LUFS."""
    n_samples = int(DURATION_S * AUDIO_SR)
    t = np.arange(n_samples, dtype=np.float64) / AUDIO_SR

    speech_mix = np.zeros(n_samples, dtype=np.float64)
    duck_gain = np.ones(n_samples, dtype=np.float64)

    # 1. Place all 7 real saved WAV clips with uniform per-clip RMS leveling
    for spec in CLIP_SPECS:
        wav_path = clips_dir / spec["filename"]
        clip_48k = resample_wav_ffmpeg(wav_path, spec["slice_start"], spec["slice_end"], AUDIO_SR)

        # Normalize speech loudness cleanly (preserve dynamic envelope inside clip!)
        # For clips with long dead-air or buzz, measure RMS over active samples > -40 dB
        active = clip_48k[np.abs(clip_48k) > 0.01]
        rms = float(np.sqrt(np.mean(active ** 2))) if len(active) > 100 else float(np.sqrt(np.mean(clip_48k ** 2)))
        target_rms = 0.165  # ~ -15.6 dBFS
        gain = target_rms / max(rms, 1e-6)
        # Never clip peak above -1.5 dBFS (0.84)
        peak = float(np.max(np.abs(clip_48k)))
        if peak * gain > 0.84:
            gain = 0.84 / peak
        clip_48k = clip_48k * gain

        # Smooth micro fade-in/out to prevent clicks (keep astra_what start instant-clean with 8ms fade)
        fi_n = int(0.010 * AUDIO_SR)
        fo_n = int(0.025 * AUDIO_SR)
        if len(clip_48k) > fi_n + fo_n:
            clip_48k[:fi_n] *= 0.5 * (1.0 - np.cos(np.pi * np.arange(fi_n) / fi_n))
            clip_48k[-fo_n:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(fo_n) / fo_n))

        i0 = int(round(spec["film_start"] * AUDIO_SR))
        i1 = min(n_samples, i0 + len(clip_48k))
        speech_mix[i0:i1] += clip_48k[:i1 - i0]

        # Compute smooth sidechain ducking envelope for ambient bed
        pre = int(0.16 * AUDIO_SR)
        post = int(0.28 * AUDIO_SR)
        floor = 0.0 if spec["duck_mode"] == "silent_bed" else 0.10
        d_start = max(0, i0 - pre)
        d_end = min(n_samples, i1 + post)
        env = np.full(d_end - d_start, floor, dtype=np.float64)
        ramp_in = min(pre, i0 - d_start)
        if ramp_in > 0:
            r = 0.5 * (1.0 + np.cos(np.pi * np.arange(ramp_in) / ramp_in))
            env[:ramp_in] = floor + (1.0 - floor) * r
        ramp_out = min(post, d_end - i1)
        if ramp_out > 0:
            r = 0.5 * (1.0 - np.cos(np.pi * np.arange(ramp_out) / ramp_out))
            env[-ramp_out:] = floor + (1.0 - floor) * r
        duck_gain[d_start:d_end] = np.minimum(duck_gain[d_start:d_end], env)

    # 2. Synthesize subtle, classy dark-studio ambient underscore (stereo)
    # Chord progression:
    #   0.0 - 33.5s: Moody D minor9 editorial bed (D2, A2, F3, C4, E4)
    #  33.5 - 46.5s: Hopeful G major9 resolution (G2, D3, B3, F#4, A4)
    #  46.5 - 60.0s: Confident D major9 flagship finish (D2, A2, F#3, C#4, E4)
    pad_L = np.zeros(n_samples, dtype=np.float64)
    pad_R = np.zeros(n_samples, dtype=np.float64)

    chords = [
        (0.0, 34.0, [73.42, 110.00, 174.61, 261.63, 329.63], 0.042),   # Dm9
        (33.0, 47.0, [98.00, 146.83, 246.94, 369.99, 440.00], 0.048),  # Gmaj9
        (46.0, 60.0, [73.42, 110.00, 185.00, 277.18, 329.63], 0.056),  # Dmaj9
    ]
    for c_start, c_end, freqs, amp in chords:
        s0 = int(c_start * AUDIO_SR)
        s1 = min(n_samples, int(c_end * AUDIO_SR))
        tt = t[s0:s1]
        seg_len = s1 - s0
        env = np.ones(seg_len, dtype=np.float64)
        xf = int(1.2 * AUDIO_SR)
        if c_start > 0 and seg_len > xf:
            env[:xf] = np.sin(0.5 * np.pi * np.arange(xf) / xf) ** 2
        if c_end < 60.0 and seg_len > xf:
            env[-xf:] = np.cos(0.5 * np.pi * np.arange(xf) / xf) ** 2
        elif c_end >= 60.0:
            fo = int(1.8 * AUDIO_SR)
            env[-fo:] *= np.cos(0.5 * np.pi * np.arange(fo) / fo) ** 2

        # Soft fade in at very beginning of film
        if c_start == 0.0:
            fi = int(0.5 * AUDIO_SR)
            env[:fi] *= np.sin(0.5 * np.pi * np.arange(fi) / fi) ** 2

        lfo = 0.85 + 0.15 * np.sin(2 * np.pi * 0.22 * tt)
        cL = np.zeros(seg_len, dtype=np.float64)
        cR = np.zeros(seg_len, dtype=np.float64)
        weights = [0.34, 0.24, 0.18, 0.13, 0.11]
        for idx, (f, w) in enumerate(zip(freqs, weights)):
            det = 1.0 + (0.0022 if idx % 2 == 0 else -0.0019)
            cL += w * np.sin(2 * np.pi * f * tt + 0.4 * idx)
            cR += w * np.sin(2 * np.pi * (f * det) * tt + 1.1 * idx)
            # Gentle warm 2nd harmonic
            cL += 0.18 * w * np.sin(2 * np.pi * 2 * f * tt)
            cR += 0.18 * w * np.sin(2 * np.pi * 2 * f * det * tt)

        pad_L[s0:s1] += cL * env * lfo * amp
        pad_R[s0:s1] += cR * env * lfo * amp

    # 3. Subtle muted editorial pulse ticks ONLY during non-speech visual showcases
    #    (Act 4A Preflight Shield 33.8..40.8s and Act 5 46.8..58.2s)
    beat_period = 60.0 / 112.0  # crisp 112 BPM subtle modern pulse
    pulse_L = np.zeros(n_samples, dtype=np.float64)
    pulse_R = np.zeros(n_samples, dtype=np.float64)
    for window_s, window_e, vol in [(33.8, 40.8, 0.040), (46.8, 58.2, 0.048)]:
        bt = window_s
        step_i = 0
        while bt < window_e:
            idx = int(bt * AUDIO_SR)
            dur_n = int(0.09 * AUDIO_SR)
            if idx + dur_n < n_samples:
                tt = np.arange(dur_n, dtype=np.float64) / AUDIO_SR
                # Soft low-thump on downbeats, delicate woody click on offbeats
                if step_i % 2 == 0:
                    freq = 92.0 * np.exp(-tt * 22.0) + 52.0
                    sig = np.sin(2 * np.pi * np.cumsum(freq) / AUDIO_SR) * np.exp(-tt * 34.0) * vol
                else:
                    sig = np.sin(2 * np.pi * 880.0 * tt) * np.exp(-tt * 75.0) * (vol * 0.28)
                pan = 0.48 if step_i % 2 == 0 else 0.54
                pulse_L[idx:idx + dur_n] += sig * (1.0 - pan) * 1.4
                pulse_R[idx:idx + dur_n] += sig * pan * 1.4
            bt += beat_period
            step_i += 1

    # 4. Crisp glassy studio transition cues (very tasteful, short decay)
    sfx_L = np.zeros(n_samples, dtype=np.float64)
    sfx_R = np.zeros(n_samples, dtype=np.float64)
    cues = [
        (0.05, 587.33, 0.032, 0.35),   # Cold open subtle cue (D5)
        (6.70, 440.00, 0.042, 0.45),   # Thesis drop (A4)
        (8.50, 523.25, 0.038, 0.40),   # Act 2 Verdict (C5)
        (19.00, 392.00, 0.036, 0.40),  # Act 3A Astra/DSP (G4)
        (27.10, 440.00, 0.036, 0.40),  # Act 3B Triple-stack (A4)
        (33.50, 587.33, 0.045, 0.55),  # Act 4A Shield bright chime (D5+A5)
        (41.00, 659.25, 0.038, 0.45),  # Act 4B What Held Up (E5)
        (46.50, 587.33, 0.044, 0.55),  # Act 5A 11-product stack
        (54.00, 739.99, 0.046, 0.85),  # Act 5B Finale lockup (F#5 shimmer)
    ]
    for ct, freq, vol, decay_s in cues:
        idx = int(ct * AUDIO_SR)
        dur_n = int(decay_s * AUDIO_SR)
        if idx + dur_n < n_samples:
            tt = np.arange(dur_n, dtype=np.float64) / AUDIO_SR
            attack = np.minimum(1.0, tt / 0.008)
            env = attack * np.exp(-tt * (5.2 / decay_s))
            tone = (
                0.70 * np.sin(2 * np.pi * freq * tt)
                + 0.25 * np.sin(2 * np.pi * (freq * 1.5) * tt)
                + 0.12 * np.sin(2 * np.pi * (freq * 2.0) * tt)
            ) * env * vol
            sfx_L[idx:idx + dur_n] += tone
            sfx_R[idx:idx + dur_n] += tone * 0.96

    # Combine stereo mix with sidechain ducking on pad + pulse
    bed_L = (pad_L + pulse_L) * duck_gain + sfx_L * (0.25 + 0.75 * duck_gain)
    bed_R = (pad_R + pulse_R) * duck_gain + sfx_R * (0.25 + 0.75 * duck_gain)

    mix_L = np.clip(speech_mix + bed_L, -0.95, 0.95)
    mix_R = np.clip(speech_mix + bed_R, -0.95, 0.95)

    # Write intermediate raw 16-bit stereo WAV
    raw_wav = tmp_dir / "mix_raw.wav"
    interleaved = np.empty(n_samples * 2, dtype=np.int16)
    interleaved[0::2] = np.round(mix_L * 32767.0).astype(np.int16)
    interleaved[1::2] = np.round(mix_R * 32767.0).astype(np.int16)
    with wave.open(str(raw_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(AUDIO_SR)
        w.writeframes(interleaved.tobytes())

    # Two-pass EBU R128 loudnorm to exact -14.0 LUFS, TP=-1.5 dBTP
    pass1 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_wav),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, check=True,
    )
    # Extract JSON block from stderr
    stderr = pass1.stderr
    j_start = stderr.rfind("{")
    j_end = stderr.rfind("}") + 1
    stats = json.loads(stderr[j_start:j_end])

    master_m4a = tmp_dir / "mix_master.m4a"
    ln_filter = (
        f"loudnorm=I=-14:TP=-1.5:LRA=11"
        f":measured_I={stats['input_i']}"
        f":measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}"
        f":measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}"
        f":linear=true:print_format=json"
    )
    pass2 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_wav),
            "-af", ln_filter,
            "-c:a", "aac", "-b:a", "192k", "-ar", str(AUDIO_SR), "-ac", "2",
            str(master_m4a),
        ],
        capture_output=True, text=True, check=True,
    )
    s2 = pass2.stderr
    out_stats = json.loads(s2[s2.rfind("{"):s2.rfind("}") + 1])
    return master_m4a, out_stats


# ---------------------------------------------------------------------------
# PyCairo + PangoCairo Drawing Primitives (imported inside worker processes)
# ---------------------------------------------------------------------------

class _PangoBridge:
    """Direct ctypes bridge to libcairo + libpango + libpangocairo on a shared pixel buffer."""

    PANGO_SCALE = 1024
    ALIGN_LEFT = 0
    ALIGN_CENTER = 1
    ALIGN_RIGHT = 2
    WRAP_WORD_CHAR = 2

    def __init__(self, buf_ptr: int, width: int, height: int) -> None:
        import ctypes

        self.ctypes = ctypes
        self.lc = ctypes.CDLL("libcairo.so.2")
        self.lp = ctypes.CDLL("libpango-1.0.so.0")
        self.lpc = ctypes.CDLL("libpangocairo-1.0.so.0")
        self.lg = ctypes.CDLL("libgobject-2.0.so.0")

        c_vp, c_i, c_d, c_cp = ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_char_p

        self.lc.cairo_image_surface_create_for_data.argtypes = [c_vp, c_i, c_i, c_i, c_i]
        self.lc.cairo_image_surface_create_for_data.restype = c_vp
        self.lc.cairo_create.argtypes = [c_vp]
        self.lc.cairo_create.restype = c_vp
        self.lc.cairo_set_source_rgba.argtypes = [c_vp, c_d, c_d, c_d, c_d]
        self.lc.cairo_move_to.argtypes = [c_vp, c_d, c_d]
        self.lc.cairo_save.argtypes = [c_vp]
        self.lc.cairo_restore.argtypes = [c_vp]
        self.lc.cairo_surface_flush.argtypes = [c_vp]
        self.lc.cairo_surface_mark_dirty.argtypes = [c_vp]
        self.lc.cairo_destroy.argtypes = [c_vp]
        self.lc.cairo_surface_destroy.argtypes = [c_vp]

        self.lpc.pango_cairo_create_layout.argtypes = [c_vp]
        self.lpc.pango_cairo_create_layout.restype = c_vp
        self.lpc.pango_cairo_show_layout.argtypes = [c_vp, c_vp]

        self.lp.pango_font_description_from_string.argtypes = [c_cp]
        self.lp.pango_font_description_from_string.restype = c_vp
        self.lp.pango_font_description_set_absolute_size.argtypes = [c_vp, c_d]
        self.lp.pango_font_description_free.argtypes = [c_vp]
        self.lp.pango_layout_set_font_description.argtypes = [c_vp, c_vp]
        self.lp.pango_layout_set_width.argtypes = [c_vp, c_i]
        self.lp.pango_layout_set_wrap.argtypes = [c_vp, c_i]
        self.lp.pango_layout_set_alignment.argtypes = [c_vp, c_i]
        self.lp.pango_layout_set_line_spacing.argtypes = [c_vp, ctypes.c_float]
        self.lp.pango_layout_set_text.argtypes = [c_vp, c_cp, c_i]
        self.lp.pango_layout_set_markup.argtypes = [c_vp, c_cp, c_i]
        self.lp.pango_layout_get_pixel_size.argtypes = [c_vp, ctypes.POINTER(c_i), ctypes.POINTER(c_i)]
        self.lg.g_object_unref.argtypes = [c_vp]

        self.c_surf = self.lc.cairo_image_surface_create_for_data(buf_ptr, 0, width, height, width * 4)
        self.c_ctx = self.lc.cairo_create(self.c_surf)
        self._fd_cache: dict[tuple[str, str, int], int] = {}

    def _get_fd(self, family: str, weight: str, size_px: float) -> int:
        key = (family, weight, int(round(size_px * 10)))
        fd = self._fd_cache.get(key)
        if fd is None:
            fd = self.lp.pango_font_description_from_string(f"{family} {weight}".encode("utf-8"))
            self.lp.pango_font_description_set_absolute_size(fd, size_px * self.PANGO_SCALE)
            self._fd_cache[key] = fd
        return fd

    def create_layout(
        self,
        text: str,
        size_px: float,
        weight: str = "Regular",
        family: str = FONT_SANS,
        max_w: float | None = None,
        align: str = "left",
        line_spacing: float = 1.25,
        markup: bool = False,
    ) -> tuple[int, float, float]:
        layout = self.lpc.pango_cairo_create_layout(self.c_ctx)
        self.lp.pango_layout_set_font_description(layout, self._get_fd(family, weight, size_px))
        if max_w is not None:
            self.lp.pango_layout_set_width(layout, int(round(max_w * self.PANGO_SCALE)))
            self.lp.pango_layout_set_wrap(layout, self.WRAP_WORD_CHAR)
        al = self.ALIGN_CENTER if align == "center" else (self.ALIGN_RIGHT if align == "right" else self.ALIGN_LEFT)
        self.lp.pango_layout_set_alignment(layout, al)
        self.lp.pango_layout_set_line_spacing(layout, float(line_spacing))
        encoded = text.encode("utf-8")
        if markup:
            self.lp.pango_layout_set_markup(layout, encoded, -1)
        else:
            self.lp.pango_layout_set_text(layout, encoded, -1)
        pw, ph = self.ctypes.c_int(), self.ctypes.c_int()
        self.lp.pango_layout_get_pixel_size(layout, self.ctypes.byref(pw), self.ctypes.byref(ph))
        return layout, float(pw.value), float(ph.value)

    def show_layout(self, layout: int, x: float, y: float, r: float, g: float, b: float, a: float) -> None:
        self.lc.cairo_surface_mark_dirty(self.c_surf)
        self.lc.cairo_save(self.c_ctx)
        self.lc.cairo_set_source_rgba(self.c_ctx, r, g, b, a)
        self.lc.cairo_move_to(self.c_ctx, x, y)
        self.lpc.pango_cairo_show_layout(self.c_ctx, layout)
        self.lc.cairo_restore(self.c_ctx)
        self.lc.cairo_surface_flush(self.c_surf)

    def free_layout(self, layout: int) -> None:
        self.lg.g_object_unref(layout)


class Renderer:
    """High-craft dark editorial vector renderer at 1920x1080."""

    def __init__(self, viz_clips: dict[str, dict]) -> None:
        import cairo
        import ctypes

        self.cairo = cairo
        self.viz = viz_clips
        self._buf = (ctypes.c_ubyte * (W * H * 4))()
        self.surface = cairo.ImageSurface.create_for_data(self._buf, cairo.FORMAT_ARGB32, W, H, W * 4)
        self.ctx = cairo.Context(self.surface)
        self.ctx.set_antialias(cairo.ANTIALIAS_BEST)
        self.pango = _PangoBridge(ctypes.addressof(self._buf), W, H)

        # Pre-render static subtle background grid surface once for blazing speed
        self.grid_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        gctx = cairo.Context(self.grid_surf)
        gctx.set_source_rgb(*C_BG)
        gctx.paint()
        gctx.set_source_rgba(1.0, 1.0, 1.0, 0.024)
        gctx.set_line_width(1.0)
        for x in range(72, W, 64):
            gctx.move_to(x + 0.5, 0)
            gctx.line_to(x + 0.5, H)
        for y in range(48, H, 64):
            gctx.move_to(0, y + 0.5)
            gctx.line_to(W, y + 0.5)
        gctx.stroke()

    # -- Vector helpers --

    def rounded_rect(self, x: float, y: float, w: float, h: float, r: float) -> None:
        r = min(r, w / 2.0, h / 2.0)
        c = self.ctx
        c.new_sub_path()
        c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        c.close_path()

    def fill_glow(self, cx: float, cy: float, radius: float, rgb: tuple, alpha: float) -> None:
        if alpha <= 0.001:
            return
        pat = self.cairo.RadialGradient(cx, cy, 0.0, cx, cy, radius)
        pat.add_color_stop_rgba(0.0, rgb[0], rgb[1], rgb[2], alpha)
        pat.add_color_stop_rgba(0.45, rgb[0], rgb[1], rgb[2], alpha * 0.35)
        pat.add_color_stop_rgba(1.0, rgb[0], rgb[1], rgb[2], 0.0)
        self.ctx.save()
        self.ctx.set_source(pat)
        self.ctx.arc(cx, cy, radius, 0, 2 * math.pi)
        self.ctx.fill()
        self.ctx.restore()

    def draw_card(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        r: float = 16.0,
        fill: tuple = C_SURFACE,
        fill_alpha: float = 1.0,
        border: tuple = C_BORDER,
        border_alpha: float = 1.0,
        border_w: float = 1.3,
        glow_color: tuple | None = None,
        glow_alpha: float = 0.0,
    ) -> None:
        c = self.ctx
        if glow_color is not None and glow_alpha > 0.005:
            c.save()
            for pad, a in [(14, glow_alpha * 0.16), (6, glow_alpha * 0.28)]:
                self.rounded_rect(x - pad, y - pad, w + 2 * pad, h + 2 * pad, r + pad * 0.6)
                c.set_source_rgba(glow_color[0], glow_color[1], glow_color[2], a)
                c.fill()
            c.restore()

        # Card fill
        self.rounded_rect(x, y, w, h, r)
        c.set_source_rgba(fill[0], fill[1], fill[2], fill_alpha)
        c.fill()

        # Subtle top editorial sheen gradient
        c.save()
        self.rounded_rect(x, y, w, h, r)
        c.clip()
        pat = self.cairo.LinearGradient(x, y, x, y + min(120, h))
        pat.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.032 * fill_alpha)
        pat.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
        c.set_source(pat)
        c.rectangle(x, y, w, min(120, h))
        c.fill()
        c.restore()

        # Border
        if border_w > 0 and border_alpha > 0.005:
            self.rounded_rect(x + 0.5, y + 0.5, w - 1.0, h - 1.0, r)
            c.set_source_rgba(border[0], border[1], border[2], border_alpha)
            c.set_line_width(border_w)
            c.stroke()

    def draw_text(
        self,
        text: str,
        x: float,
        y: float,
        size_px: float,
        color: tuple = C_TEXT,
        alpha: float = 1.0,
        weight: str = "Regular",
        family: str = FONT_SANS,
        max_w: float | None = None,
        align: str = "left",
        line_spacing: float = 1.25,
        markup: bool = False,
    ) -> tuple[float, float]:
        if alpha <= 0.005:
            return (0.0, 0.0)
        layout, lw, lh = self.pango.create_layout(text, size_px, weight, family, max_w, align, line_spacing, markup)
        try:
            draw_x = x
            if max_w is None:
                if align == "center":
                    draw_x = x - lw / 2.0
                elif align == "right":
                    draw_x = x - lw
            self.surface.flush()
            self.pango.show_layout(layout, draw_x, y, color[0], color[1], color[2], alpha)
            self.surface.mark_dirty()
        finally:
            self.pango.free_layout(layout)
        return (lw, lh)

    def draw_pill(
        self,
        text: str,
        x: float,
        y: float,
        color: tuple,
        alpha: float = 1.0,
        size_px: float = 16.0,
        weight: str = "Bold",
        family: str = FONT_MONO,
        pad_x: float = 14.0,
        pad_y: float = 7.0,
        fill_opacity: float = 0.15,
        border_opacity: float = 0.55,
        dot: bool = False,
        dot_alpha: float | None = None,
        align_right: bool = False,
        align_center: bool = False,
    ) -> tuple[float, float]:
        if alpha <= 0.005:
            return (0.0, 0.0)
        layout, lw, lh = self.pango.create_layout(text, size_px, weight, family)
        try:
            dot_extra = 16.0 if dot else 0.0
            pw = lw + 2 * pad_x + dot_extra
            ph = lh + 2 * pad_y
            if align_center:
                px = x - pw / 2.0
            elif align_right:
                px = x - pw
            else:
                px = x

            c = self.ctx
            self.rounded_rect(px, y, pw, ph, ph / 2.0)
            c.set_source_rgba(color[0], color[1], color[2], fill_opacity * alpha)
            c.fill()
            self.rounded_rect(px + 0.5, y + 0.5, pw - 1.0, ph - 1.0, ph / 2.0)
            c.set_source_rgba(color[0], color[1], color[2], border_opacity * alpha)
            c.set_line_width(1.2)
            c.stroke()

            if dot:
                da = alpha if dot_alpha is None else dot_alpha
                c.save()
                c.set_source_rgba(color[0], color[1], color[2], da)
                c.arc(px + pad_x + 4.5, y + ph / 2.0, 4.5, 0, 2 * math.pi)
                c.fill()
                c.restore()

            self.surface.flush()
            self.pango.show_layout(layout, px + pad_x + dot_extra, y + pad_y, color[0], color[1], color[2], alpha)
            self.surface.mark_dirty()
        finally:
            self.pango.free_layout(layout)
        return (pw, ph)

    def draw_waveform(
        self,
        clip_key: str,
        t: float,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float = 1.0,
        fault_label: str | None = None,
        clean_label: str | None = None,
        show_fft: bool = True,
        show_axis: bool = True,
        force_played: bool = False,
    ) -> None:
        """Render real PCM bar waveform with synchronized playhead, fault shading & live FFT."""
        v = self.viz[clip_key]
        bars = v["bars"]
        n = len(bars)
        c = self.ctx

        # Determine playhead progress inside this clip
        clip_t = t - v["film_start"]
        playing = 0.0 <= clip_t <= v["dur"]
        if force_played:
            play_frac = 1.0
        elif clip_t < 0:
            play_frac = 0.0
        elif clip_t > v["dur"]:
            play_frac = 1.0
        else:
            play_frac = clip_t / v["dur"]

        # Inset well
        self.draw_card(x, y, w, h, r=12.0, fill=C_WELL, fill_alpha=alpha, border=C_BORDER_SUBTLE, border_alpha=alpha)

        pad_x = 20.0
        fft_w = 108.0 if show_fft else 0.0
        wf_x = x + pad_x
        wf_w = w - 2 * pad_x - (fft_w + 18.0 if show_fft else 0.0)
        top_pad = 32.0 if (fault_label or clean_label or show_fft) else 14.0
        bot_pad = 30.0 if show_axis else 14.0
        wf_y = y + top_pad
        wf_h = h - top_pad - bot_pad
        mid_y = wf_y + wf_h / 2.0

        # Subtle center zero axis
        c.save()
        c.set_source_rgba(1.0, 1.0, 1.0, 0.07 * alpha)
        c.set_line_width(1.0)
        c.move_to(wf_x, mid_y)
        c.line_to(wf_x + wf_w, mid_y)
        c.stroke()
        c.restore()

        # Fault region highlight backdrop
        fault_frac = v["fault_frac"]
        if fault_frac is not None:
            f0, f1 = fault_frac
            fx0 = wf_x + f0 * wf_w
            fx1 = wf_x + f1 * wf_w
            fw = max(6.0, fx1 - fx0)
            # Pulse brighter when playhead is inside fault region
            in_fault = playing and (f0 <= play_frac <= f1)
            bg_a = (0.24 if in_fault else 0.14) * alpha
            bd_a = (0.85 if in_fault else 0.45) * alpha
            c.save()
            self.rounded_rect(fx0, wf_y - 4, fw, wf_h + 8, 6.0)
            c.set_source_rgba(C_RED[0], C_RED[1], C_RED[2], bg_a)
            c.fill()
            self.rounded_rect(fx0 + 0.5, wf_y - 3.5, fw - 1.0, wf_h + 7.0, 6.0)
            c.set_source_rgba(C_RED[0], C_RED[1], C_RED[2], bd_a)
            c.set_line_width(1.2)
            c.stroke()
            c.restore()

            if fault_label:
                lbl_x = clamp(fx0 + fw / 2.0, wf_x + 120, wf_x + wf_w - 120)
                self.draw_text(
                    fault_label, lbl_x, y + 7.0, 13.5,
                    color=C_RED, alpha=alpha, weight="Bold", family=FONT_MONO, align="center",
                )

            if clean_label and f1 < 0.85:
                cx0 = wf_x + f1 * wf_w + 6.0
                cw = wf_x + wf_w - cx0
                if cw > 90:
                    self.draw_text(
                        clean_label, cx0 + cw / 2.0, y + 7.0, 13.5,
                        color=C_GREEN, alpha=0.9 * alpha, weight="Bold", family=FONT_MONO, align="center",
                    )

        # Draw real PCM bars
        step = wf_w / n
        bar_w = max(2.0, step * 0.64)
        base_played = C_GREEN if v["theme"] == "green" else C_TEXT
        base_unplayed = (0.14, 0.38, 0.30) if v["theme"] == "green" else (0.24, 0.28, 0.36)

        for i, amp in enumerate(bars):
            frac = (i + 0.5) / n
            bx = wf_x + i * step + (step - bar_w) / 2.0
            bh = max(2.0, amp * (wf_h * 0.90))
            by = mid_y - bh / 2.0

            in_f = fault_frac is not None and (fault_frac[0] <= frac <= fault_frac[1])
            passed = frac <= play_frac

            if in_f:
                col = C_RED if passed else (0.58, 0.20, 0.22)
                bar_a = (1.0 if passed else 0.72) * alpha
            else:
                col = base_played if passed else base_unplayed
                bar_a = (0.95 if passed else 0.65) * alpha

            c.set_source_rgba(col[0], col[1], col[2], bar_a)
            self.rounded_rect(bx, by, bar_w, bh, min(bar_w / 2.0, 2.0))
            c.fill()

        # Live sweeping playhead
        if 0.0 < play_frac < 1.0 and not force_played:
            px = wf_x + play_frac * wf_w
            in_f = fault_frac is not None and (fault_frac[0] <= play_frac <= fault_frac[1])
            ph_col = C_RED if in_f else (C_GREEN if v["theme"] == "green" else C_TEXT)
            c.save()
            # Soft vertical glow
            pat = self.cairo.LinearGradient(px - 10, 0, px + 10, 0)
            pat.add_color_stop_rgba(0.0, ph_col[0], ph_col[1], ph_col[2], 0.0)
            pat.add_color_stop_rgba(0.5, ph_col[0], ph_col[1], ph_col[2], 0.35 * alpha)
            pat.add_color_stop_rgba(1.0, ph_col[0], ph_col[1], ph_col[2], 0.0)
            c.set_source(pat)
            c.rectangle(px - 10, wf_y - 6, 20, wf_h + 12)
            c.fill()
            # Crisp needle
            c.set_source_rgba(1.0, 1.0, 1.0, 0.96 * alpha)
            c.set_line_width(2.0)
            c.move_to(px, wf_y - 6)
            c.line_to(px, wf_y + wf_h + 6)
            c.stroke()
            c.restore()

        # Time axis footer
        if show_axis:
            el = clamp(clip_t, 0.0, v["dur"]) if not force_played else v["dur"]
            self.draw_text(
                f"{v['slice_start']:.2f}s", wf_x, y + h - 20.0, 12.5,
                color=C_TEXT_MUTED, alpha=alpha, family=FONT_MONO,
            )
            self.draw_text(
                f"{el:04.2f}s / {v['dur']:04.2f}s", wf_x + wf_w, y + h - 20.0, 12.5,
                color=C_TEXT_SUB if playing else C_TEXT_MUTED, alpha=alpha,
                weight="Bold" if playing else "Regular", family=FONT_MONO, align="right",
            )

        # Live 16-band real FFT spectrum analyzer on right side of well
        if show_fft:
            fx = x + w - pad_x - fft_w
            fy = wf_y
            fh = wf_h
            # Subtle divider
            c.save()
            c.set_source_rgba(1.0, 1.0, 1.0, 0.08 * alpha)
            c.set_line_width(1.0)
            c.move_to(fx - 10, y + 14)
            c.line_to(fx - 10, y + h - 14)
            c.stroke()
            c.restore()

            self.draw_text(
                "LIVE FFT", fx + fft_w / 2.0, y + 7.0, 12.0,
                color=C_TEXT_MUTED, alpha=alpha, weight="Bold", family=FONT_MONO, align="center",
            )
            f_idx = int(clamp(clip_t, 0.0, v["dur"]) * FPS)
            f_idx = min(f_idx, len(v["fft"]) - 1)
            bands = v["fft"][f_idx] if playing else [0.05] * 16
            in_f = playing and fault_frac is not None and (fault_frac[0] <= play_frac <= fault_frac[1])
            b_col = C_RED if in_f else (C_GREEN if v["theme"] == "green" else C_CYAN)
            b_step = fft_w / 16.0
            bw = max(3.0, b_step * 0.65)
            for bi, bv in enumerate(bands):
                bh = max(3.0, bv * (fh - 4.0))
                bx = fx + bi * b_step + (b_step - bw) / 2.0
                by = fy + fh - bh
                c.set_source_rgba(b_col[0], b_col[1], b_col[2], (0.92 if playing else 0.25) * alpha)
                self.rounded_rect(bx, by, bw, bh, 1.5)
                c.fill()

    def draw_logo_mark(self, x: float, y: float, size: float, t: float, alpha: float = 1.0, n_bars: int = 5) -> None:
        c = self.ctx
        heights = [0.42, 0.78, 1.0, 0.68, 0.36] if n_bars == 5 else [0.28, 0.55, 0.82, 1.0, 0.72, 0.92, 0.60, 0.42, 0.25]
        bar_w = size / (n_bars * 1.75)
        gap = bar_w * 0.75
        total_w = n_bars * bar_w + (n_bars - 1) * gap
        sx = x - total_w / 2.0 if n_bars > 5 else x
        for i, base in enumerate(heights):
            osc = 0.85 + 0.15 * math.sin(t * 4.2 + i * 0.95)
            bh = size * base * osc
            bx = sx + i * (bar_w + gap)
            by = y + (size - bh) / 2.0
            col = C_AMBER if i == n_bars // 2 else (C_GREEN if i % 2 == 1 else C_TEXT)
            c.set_source_rgba(col[0], col[1], col[2], alpha)
            self.rounded_rect(bx, by, bar_w, bh, bar_w / 2.0)
            c.fill()

    # -- Persistent Editorial Chrome --

    def draw_chrome(self, t: float) -> None:
        # Determine active act
        act_idx = 0
        act_label = ACTS[0][2]
        act_col = ACTS[0][3]
        for i, (s, e, lbl, col) in enumerate(ACTS):
            if s <= t < e or (i == len(ACTS) - 1 and t >= s):
                act_idx, act_label, act_col = i, lbl, col
                break

        # Top chrome (fade softly during final 54-60s lockup so end card is monumental)
        chrome_a = 1.0 - 0.55 * ease_out_cubic(prog(t, 54.0, 0.8))

        # Left brand mark + Act label
        self.draw_logo_mark(72, 42, 24, t, alpha=chrome_a)
        self.draw_text("SARVAM VOICE LAB", 110, 44, 17.5, color=C_TEXT, alpha=chrome_a, weight="Bold")
        self.draw_text("·", 296, 44, 17.5, color=C_TEXT_MUTED, alpha=chrome_a, weight="Bold")
        self.draw_text(act_label, 314, 45, 15.5, color=act_col, alpha=chrome_a, weight="Bold", family=FONT_MONO)

        # Right status pill: shows REAL CLIP PLAYING whenever an authentic WAV is live!
        active_clip = None
        for v in self.viz.values():
            if v["film_start"] <= t <= v["film_end"]:
                active_clip = v
                break

        if active_clip is not None:
            pcol = C_GREEN if active_clip["theme"] == "green" else C_RED
            dot_pulse = 0.45 + 0.55 * abs(math.sin(t * 7.0))
            self.draw_pill(
                f"REAL AUDIO · {active_clip['probe_id']}.wav",
                1848, 37, pcol, alpha=0.98, size_px=14.5,
                pad_x=14, pad_y=6, dot=True, dot_alpha=dot_pulse, align_right=True,
            )
        else:
            self.draw_pill(
                "BETA TESTERS TRACK · bulbul.neekhar.dev",
                1848, 37, C_TEXT_SUB, alpha=chrome_a * 0.9, size_px=14.0,
                pad_x=14, pad_y=6, fill_opacity=0.07, border_opacity=0.25, align_right=True,
            )

        # Subtle top rule
        c = self.ctx
        c.save()
        c.set_source_rgba(1.0, 1.0, 1.0, 0.06 * chrome_a)
        c.set_line_width(1.0)
        c.move_to(72, 82.5)
        c.line_to(1848, 82.5)
        c.stroke()
        c.restore()

        # Bottom segmented 5-act micro-timeline bar
        bar_y = 1022.0
        bar_x = 72.0
        total_w = 1776.0
        gap = 10.0
        for i, (s, e, _, col) in enumerate(ACTS):
            seg_x = bar_x + (s / DURATION_S) * total_w + (gap / 2.0 if i > 0 else 0.0)
            seg_w = ((e - s) / DURATION_S) * total_w - (gap if 0 < i < len(ACTS) - 1 else gap / 2.0)
            # Track
            self.rounded_rect(seg_x, bar_y, seg_w, 4.0, 2.0)
            c.set_source_rgba(1.0, 1.0, 1.0, 0.10)
            c.fill()
            # Fill
            f = clamp((t - s) / (e - s))
            if f > 0:
                self.rounded_rect(seg_x, bar_y, max(4.0, seg_w * f), 4.0, 2.0)
                c.set_source_rgba(col[0], col[1], col[2], 0.92)
                c.fill()

        self.draw_text(
            "Sarvam's latest TTS model (Bulbul) · 94 saved audio clips · Zero mockups",
            72, 1036, 14.0, color=C_TEXT_MUTED, alpha=0.85, family=FONT_MONO,
        )
        self.draw_text(
            f"00:{t:04.1f} / 01:00.0",
            1848, 1036, 14.5, color=C_TEXT_SUB, alpha=0.92, weight="Bold", family=FONT_MONO, align="right",
        )

    # =======================================================================
    # ACT 1 (0.0s – 8.5s): COLD OPEN — Real [/LAUGH] Leak + Thesis Lockup
    # =======================================================================

    def render_act1(self, t: float) -> None:
        # Ambient crimson studio light
        self.fill_glow(960, 420, 720, C_RED, 0.12)
        self.fill_glow(1550, 820, 480, C_AMBER, 0.06)

        # Phase 1A: 0.00 - 6.75s (live forensic audio player)
        p1_a = fade_in_out(t, 0.0, 6.95, fi=0.30, fo=0.45)
        if p1_a > 0.005:
            dy = (1.0 - ease_out_cubic(prog(t, 0.0, 0.45))) * 18.0
            self.draw_pill(
                "BUG #4 · HIGH SEVERITY · REAL SAVED AUDIO",
                72, 106 + dy, C_RED, alpha=p1_a, size_px=15.0, dot=True,
            )
            self.draw_text(
                "When an LLM writes [/LAUGH], the voice literally says “By La.”",
                72, 152 + dy, 46.0, color=C_TEXT, alpha=p1_a, weight="Bold", max_w=1776,
            )

            # Main Waveform Card
            card_y = 232 + dy * 0.5
            self.draw_card(
                72, card_y, 1776, 336, r=18.0,
                border=C_RED, border_alpha=0.45 * p1_a, border_w=1.5,
                glow_color=C_RED, glow_alpha=0.22 * p1_a,
                fill_alpha=p1_a,
            )
            v = self.viz["closing_laugh"]
            self.draw_text(
                f"CLIP: {v['filename']}  ·  aditi_en_stories  ·  en-IN  ·  22.05 kHz PCM",
                98, card_y + 18, 15.5, color=C_TEXT_SUB, alpha=p1_a, family=FONT_MONO,
            )
            self.draw_text(
                f"REQ {v['req_id']}",
                1822, card_y + 18, 14.5, color=C_TEXT_MUTED, alpha=p1_a, family=FONT_MONO, align="right",
            )
            self.draw_waveform(
                "closing_laugh", t, 96, card_y + 52, 1728, 262, alpha=p1_a,
                fault_label='[/LAUGH] SPOKEN AS "BY LA" · 0 WARNINGS',
            )

            # Two-column Script vs Saaras Transcript
            row_y = 594
            # Left: Input Script
            self.draw_card(72, row_y, 870, 260, r=16.0, fill_alpha=p1_a, border_alpha=p1_a)
            self.draw_text(
                "INPUT SCRIPT SENT TO BULBUL TTS", 102, row_y + 24, 15.0,
                color=C_TEXT_MUTED, alpha=p1_a, weight="Bold", family=FONT_MONO,
            )
            script_markup = (
                'The baby is asleep. '
                '<span foreground="#FF4D4F" weight="bold">[/LAUGH]</span>'
                ' Now we can talk.'
            )
            self.draw_text(
                script_markup, 102, row_y + 72, 32.0,
                color=C_TEXT, alpha=p1_a, weight="Medium", max_w=810, line_spacing=1.35, markup=True,
            )
            self.draw_text(
                "Closing sound tags mirror SSML — LLMs (incl. Sarvam 105B) emit them spontaneously.",
                102, row_y + 206, 16.0, color=C_TEXT_MUTED, alpha=p1_a, max_w=810,
            )

            # Right: Saaras Transcript (highlights crimson exactly when "By La" hits at t=2.40s!)
            hit_leak = t >= 2.38
            r_border = C_RED if hit_leak else C_BORDER
            r_glow = 0.28 if hit_leak else 0.0
            self.draw_card(
                978, row_y, 870, 260, r=16.0, fill_alpha=p1_a,
                border=r_border, border_alpha=(0.78 if hit_leak else 1.0) * p1_a,
                border_w=1.8 if hit_leak else 1.3,
                glow_color=C_RED, glow_alpha=r_glow * p1_a,
            )
            self.draw_text(
                "SAARAS v4 VERBATIM TRANSCRIPT (ROUND-TRIP)", 1008, row_y + 24, 15.0,
                color=C_RED if hit_leak else C_TEXT_MUTED, alpha=p1_a, weight="Bold", family=FONT_MONO,
            )
            if hit_leak:
                tx_markup = (
                    '“The baby is asleep. '
                    '<span foreground="#FF4D4F" weight="bold" underline="single">By La.</span>'
                    ' Now we can talk.”'
                )
            else:
                tx_markup = '“The baby is asleep. …”'
            self.draw_text(
                tx_markup, 1008, row_y + 72, 32.0,
                color=C_TEXT, alpha=p1_a, weight="Medium", max_w=810, line_spacing=1.35, markup=True,
            )
            self.draw_text(
                "API warnings: []  ·  Reproduced in 3/3 closing-tag clips across 2 voices.",
                1008, row_y + 206, 16.0, color=C_RED if hit_leak else C_TEXT_MUTED,
                alpha=p1_a, weight="SemiBold" if hit_leak else "Regular", family=FONT_MONO, max_w=810,
            )

            # Bottom metric strip (shows both exact closing-tag metric AND 87.5% unsupported-tag headline!)
            kpi_y = 886
            w1, _ = self.draw_pill("THIS CLIP: WER 25.0% · 0 API WARNINGS", 72, kpi_y, C_RED, alpha=p1_a, size_px=17.0, pad_x=18, pad_y=10)
            w2, _ = self.draw_pill("UNSUPPORTED TAGS (4/4): WER 87.5% · 0 API WARNINGS", 72 + w1 + 18, kpi_y, C_AMBER, alpha=p1_a, size_px=17.0, pad_x=18, pad_y=10)
            self.draw_pill("SARVAM'S LATEST TTS MODEL", 1848, kpi_y, C_TEXT_SUB, alpha=p1_a * 0.85, size_px=16.0, pad_x=16, pad_y=10, fill_opacity=0.08, border_opacity=0.25, align_right=True)

        # Phase 1B: 6.55 - 8.50s (Punchy Thesis Lockup!)
        p2_a = fade_in_out(t, 6.55, 8.55, fi=0.35, fo=0.30)
        if p2_a > 0.005:
            # Dark obsidian scrim over fading waveform
            c = self.ctx
            c.set_source_rgba(C_BG[0], C_BG[1], C_BG[2], 0.90 * p2_a)
            c.rectangle(0, 84, W, 936)
            c.fill()

            self.fill_glow(960, 500, 620, C_AMBER, 0.10 * p2_a)
            self.draw_pill(
                "SARVAM VOICE LAB · LAUNCH AUDIT",
                960, 290, C_AMBER, alpha=p2_a, size_px=16.5, pad_x=20, pad_y=8, align_center=True,
            )

            lines = [
                (6.62, "Hear the bug.", C_RED),
                (7.02, "See why WER missed it.", C_AMBER),
                (7.42, "Stop it before it ships.", C_GREEN),
            ]
            for idx, (lt0, text, col) in enumerate(lines):
                la = ease_out_cubic(prog(t, lt0, 0.32)) * p2_a
                ly = 370 + idx * 102 + (1.0 - ease_out_cubic(prog(t, lt0, 0.32))) * 22
                # Accent dot + headline
                tw, _ = self.draw_text(
                    text, 960, ly, 68.0, color=C_TEXT, alpha=la, weight="ExtraBold", align="center",
                )
                c.save()
                c.set_source_rgba(col[0], col[1], col[2], la)
                c.arc(960 - tw / 2.0 - 26, ly + 42, 8.5, 0, 2 * math.pi)
                c.fill()
                c.restore()

            sub_a = ease_out_cubic(prog(t, 7.65, 0.35)) * p2_a
            self.draw_text(
                "Real saved audio clips from Sarvam's latest TTS model — zero mockups.",
                960, 718, 25.0, color=C_TEXT_SUB, alpha=sub_a, align="center",
            )

    # =======================================================================
    # ACT 2 (8.5s – 19.0s): THE VERDICT — 18 Bugs · 6 Products · 94 Clips
    # =======================================================================

    def render_act2(self, t: float) -> None:
        a = fade_in_out(t, 8.45, 19.05, fi=0.35, fo=0.35)
        self.fill_glow(360, 260, 560, C_RED, 0.09 * a)
        self.fill_glow(1560, 740, 560, C_AMBER, 0.09 * a)

        dy = (1.0 - ease_out_cubic(prog(t, 8.50, 0.40))) * 16.0

        # Top Hero KPIs
        stats = [
            ("18", "BUGS FOUND", C_RED, 72),
            ("6", "SARVAM PRODUCTS", C_AMBER, 372),
            ("94", "SAVED AUDIO CLIPS", C_GREEN, 714),
        ]
        for num, lbl, col, sx in stats:
            self.draw_text(num, sx, 102 + dy, 66.0, color=col, alpha=a, weight="ExtraBold", family=FONT_MONO)
            num_w = 104 if len(num) == 2 else 62
            self.draw_text(lbl, sx + num_w, 124 + dy, 16.5, color=C_TEXT_SUB, alpha=a, weight="Bold", family=FONT_MONO)
            self.draw_text("VERIFIED LIVE", sx + num_w, 148 + dy, 13.0, color=C_TEXT_MUTED, alpha=a, family=FONT_MONO)

        # Product pills on top right
        prods = ["Bulbul", "Saaras", "Mayura", "Dictate", "Prism", "105B"]
        px = 1848.0
        for p in reversed(prods):
            pw, _ = self.draw_pill(
                p, px, 124 + dy, C_TEXT_SUB, alpha=a * 0.92, size_px=15.0,
                weight="SemiBold", family=FONT_MONO, pad_x=13, pad_y=7,
                fill_opacity=0.09, border_opacity=0.28, align_right=True,
            )
            px -= pw + 10.0

        # Animated Stacked Severity Bar Card
        bar_card_y = 200.0
        self.draw_card(72, bar_card_y, 1776, 134, r=16.0, fill_alpha=a, border_alpha=a)
        self.draw_text(
            "SEVERITY BREAKDOWN ACROSS 18 CONFIRMED FINDINGS",
            100, bar_card_y + 18, 14.5, color=C_TEXT_MUTED, alpha=a, weight="Bold", family=FONT_MONO,
        )
        self.draw_text(
            "Day 1–2 Stress · Torture · Astra Prosody · Neon Multilingual/DSP",
            1820, bar_card_y + 18, 14.0, color=C_TEXT_MUTED, alpha=a, family=FONT_MONO, align="right",
        )

        # Bar track & animated stacked segments: 5 High (27.8%), 11 Medium (61.1%), 2 Low (11.1%)
        fill_p = ease_out_cubic(prog(t, 8.70, 0.85))
        bx = 100.0
        by = bar_card_y + 50.0
        bw = 1720.0
        bh = 38.0
        segs = [
            (5 / 18.0, C_RED, "5 HIGH  ·  28%"),
            (11 / 18.0, C_AMBER, "11 MEDIUM  ·  61%"),
            (2 / 18.0, C_CYAN, "2 LOW · 11%"),
        ]
        # Background track
        c = self.ctx
        self.rounded_rect(bx, by, bw, bh, 8.0)
        c.set_source_rgba(1.0, 1.0, 1.0, 0.06 * a)
        c.fill()

        cur_x = bx
        gap_s = 6.0
        for idx, (ratio, col, label) in enumerate(segs):
            sw = (bw - 2 * gap_s) * ratio * fill_p
            if sw > 6:
                self.rounded_rect(cur_x, by, sw, bh, 7.0)
                c.set_source_rgba(col[0], col[1], col[2], 0.90 * a)
                c.fill()
                if fill_p > 0.72:
                    self.draw_text(
                        label, cur_x + sw / 2.0, by + 9.0, 15.5,
                        color=C_BG, alpha=a * ease_out_cubic((fill_p - 0.72) / 0.28),
                        weight="ExtraBold", family=FONT_MONO, align="center",
                    )
                cur_x += sw + gap_s

        self.draw_text(
            "High: silent tag leaks, swapped order codes/UPI, spoken HTML/Markdown, Gujarati date corruption   ·   Medium: 1.37s buzz, 669ms dead-air, ASR/Prism/Dictate faults",
            100, bar_card_y + 100, 14.5, color=C_TEXT_SUB, alpha=a, max_w=1720,
        )

        # Two Discovery Cards Side-by-Side (taking turns playing REAL audio!)
        cards_y = 358.0
        cards_h = 626.0
        left_active = 8.95 <= t <= 14.40
        right_active = 14.50 <= t <= 18.50

        # -- LEFT CARD: BUG #7 — IND -> "I D N" in 4 of 5 clips --
        la = a * (1.0 if not right_active else 0.62)
        self.draw_card(
            72, cards_y, 870, cards_h, r=18.0, fill_alpha=la,
            border=C_RED if left_active else C_BORDER,
            border_alpha=(0.85 if left_active else 0.85) * la,
            border_w=2.0 if left_active else 1.3,
            glow_color=C_RED, glow_alpha=(0.24 if left_active else 0.0) * la,
        )
        self.draw_pill("BUG #7 · HIGH", 100, cards_y + 24, C_RED, alpha=la, size_px=14.0)
        if left_active:
            self.draw_pill("PLAYING REAL CLIP", 914, cards_y + 24, C_RED, alpha=la, size_px=13.5, dot=True, align_right=True)
        else:
            self.draw_text("4 OF 5 CLIPS · 3 VOICES", 914, cards_y + 30, 14.0, color=C_TEXT_MUTED, alpha=la, weight="Bold", family=FONT_MONO, align="right")

        self.draw_text(
            'Order code IND spoken as “I D N”',
            100, cards_y + 72, 30.0, color=C_TEXT, alpha=la, weight="Bold", max_w=814,
        )
        self.draw_waveform(
            "codes_en", t, 100, cards_y + 124, 814, 196, alpha=la,
            fault_label='IND → "I D N" (SWAPPED)', show_fft=True,
        )

        # Script vs Heard diff inside left card
        self.draw_card(100, cards_y + 340, 814, 174, r=12.0, fill=C_WELL, fill_alpha=la, border=C_BORDER_SUBTLE, border_alpha=la)
        self.draw_text("SCRIPT", 122, cards_y + 358, 13.5, color=C_TEXT_MUTED, alpha=la, weight="Bold", family=FONT_MONO)
        self.draw_text(
            'Your order <span foreground="#F59E0B" weight="bold">IND</span>-2026-049 has shipped.',
            218, cards_y + 354, 22.5, color=C_TEXT, alpha=la, weight="Medium", max_w=680, markup=True,
        )
        self.draw_text("HEARD", 122, cards_y + 412, 13.5, color=C_RED, alpha=la, weight="Bold", family=FONT_MONO)
        self.draw_text(
            '“Your order <span foreground="#FF4D4F" weight="bold" underline="single">I D N</span> 2 0 2 6 0 4 9 has shipped.”',
            218, cards_y + 408, 22.5, color=C_TEXT, alpha=la, weight="SemiBold", max_w=680, markup=True,
        )
        self.draw_text(
            "UPI demo@okicici also gained an extra C → O K I C I C I C · Whisper confirmed",
            122, cards_y + 468, 15.5, color=C_TEXT_SUB, alpha=la, max_w=770,
        )

        # Bottom pills in left card
        pw1, _ = self.draw_pill("4/5 CLIPS WRONG", 100, cards_y + 540, C_RED, alpha=la, size_px=14.5)
        self.draw_pill("0 API WARNINGS", 100 + pw1 + 12, cards_y + 540, C_AMBER, alpha=la, size_px=14.5)
        self.draw_text("req 20261226_0a37c720", 914, cards_y + 549, 13.5, color=C_TEXT_MUTED, alpha=la, family=FONT_MONO, align="right")

        # -- RIGHT CARD: BUG #8 — ## / <b> spoken aloud --
        ra = a * (1.0 if not left_active else 0.62)
        self.draw_card(
            978, cards_y, 870, cards_h, r=18.0, fill_alpha=ra,
            border=C_RED if right_active else C_BORDER,
            border_alpha=(0.85 if right_active else 0.85) * ra,
            border_w=2.0 if right_active else 1.3,
            glow_color=C_RED, glow_alpha=(0.24 if right_active else 0.0) * ra,
        )
        self.draw_pill("BUG #8 · HIGH", 1006, cards_y + 24, C_RED, alpha=ra, size_px=14.0)
        if right_active:
            self.draw_pill("PLAYING REAL CLIP", 1820, cards_y + 24, C_RED, alpha=ra, size_px=13.5, dot=True, align_right=True)
        else:
            self.draw_text("WER 92.9% · LLM MARKUP", 1820, cards_y + 30, 14.0, color=C_TEXT_MUTED, alpha=ra, weight="Bold", family=FONT_MONO, align="right")

        self.draw_text(
            "LLM Markdown & HTML spoken aloud",
            1006, cards_y + 72, 30.0, color=C_TEXT, alpha=ra, weight="Bold", max_w=814,
        )
        self.draw_waveform(
            "markdown_en", t, 1006, cards_y + 124, 814, 196, alpha=ra,
            fault_label='## → "HASHTAG HASHTAG"', show_fft=True,
        )

        # Two crisp markup rows
        self.draw_card(1006, cards_y + 340, 814, 174, r=12.0, fill=C_WELL, fill_alpha=ra, border=C_BORDER_SUBTLE, border_alpha=ra)
        self.draw_text(
            '<span foreground="#F59E0B" font_family="Ubuntu Sans Mono">## Your appointment</span>  →  '
            '<span foreground="#FF4D4F" weight="bold">“Hashtag hashtag your appointment”</span>',
            1028, cards_y + 358, 19.5, color=C_TEXT, alpha=ra, max_w=770, line_spacing=1.35, markup=True,
        )
        self.draw_text(
            '<span foreground="#F59E0B" font_family="Ubuntu Sans Mono">&lt;b&gt;original&lt;/b&gt;</span>  →  '
            '<span foreground="#FF4D4F" weight="bold">“less than b greater than original less than by b…”</span>',
            1028, cards_y + 422, 19.5, color=C_TEXT, alpha=ra, max_w=770, line_spacing=1.35, markup=True,
        )

        pw2, _ = self.draw_pill("WER 92.9%", 1006, cards_y + 540, C_RED, alpha=ra, size_px=14.5)
        self.draw_pill("NO TAG WARNING", 1006 + pw2 + 12, cards_y + 540, C_AMBER, alpha=ra, size_px=14.5)
        self.draw_text("req 20261226_f2abd6ff", 1820, cards_y + 549, 13.5, color=C_TEXT_MUTED, alpha=ra, family=FONT_MONO, align="right")

    # =======================================================================
    # ACT 3 (19.0s – 33.5s): "SEE WHY WER MISSED IT"
    #   3A (19.0 – 27.1s): Astra "What?!" 1.37s Buzz + Kannada 669ms Dead-Air
    #   3B (27.1 – 33.5s): Neon Triple-Stack Gujarati Financial Corruption
    # =======================================================================

    def render_act3a(self, t: float) -> None:
        a = fade_in_out(t, 18.95, 27.15, fi=0.35, fo=0.35)
        self.fill_glow(420, 380, 560, C_RED, 0.11 * a)
        self.fill_glow(1480, 760, 560, C_CYAN, 0.08 * a)

        dy = (1.0 - ease_out_cubic(prog(t, 19.0, 0.35))) * 14.0
        self.draw_text(
            "See why WER missed it: acoustic & DSP defects.",
            72, 104 + dy, 44.0, color=C_TEXT, alpha=a, weight="Bold",
        )
        self.draw_text(
            "Text transcripts read 100% clean while callers hear buzzing onsets and dead-air dropouts.",
            72, 160 + dy, 20.5, color=C_TEXT_SUB, alpha=a,
        )

        top_active = t < 22.55
        bot_active = t >= 22.55

        # -- TOP FORENSIC PANEL: ASTRA A1 ("What?!" 1.37s Buzzing Onset) --
        ta = a * (1.0 if top_active else 0.56)
        ty = 208.0
        th = 376.0
        self.draw_card(
            72, ty, 1776, th, r=18.0, fill_alpha=ta,
            border=C_RED if top_active else C_BORDER,
            border_alpha=(0.85 if top_active else 0.85) * ta,
            border_w=2.0 if top_active else 1.3,
            glow_color=C_RED, glow_alpha=(0.24 if top_active else 0.0) * ta,
        )
        self.draw_pill("ASTRA A1 · ACOUSTIC ONSET BUZZ", 100, ty + 20, C_RED, alpha=ta, size_px=14.5, dot=top_active)
        self.draw_text(
            'Input: “What?!”  →  1.37 s sustained “vvvv” buzz before the word',
            446, ty + 24, 24.0, color=C_TEXT, alpha=ta, weight="Bold",
        )
        # Giant right-hand "WER 0.0%" badge
        self.draw_pill("WER 0.0% — INVISIBLE TO TEXT", 1820, ty + 20, C_AMBER, alpha=ta, size_px=15.5, align_right=True)

        self.draw_waveform(
            "astra_what", t, 100, ty + 72, 1720, 232, alpha=ta,
            fault_label='0.00s – 1.37s: SUSTAINED "VVVV" BUZZ (−22.7 dBFS RMS · 0 QUIET FRAMES)',
            clean_label='1.37s: "What?"',
            show_fft=True,
        )
        self.draw_text(
            "Clip 65c5c443...wav · 2.08 s · aparna_en_companion · Saaras transcript: “What?” (0% WER) · req 20261226_a562d1b6",
            100, ty + 324, 15.5, color=C_TEXT_SUB, alpha=ta, family=FONT_MONO,
        )
        self.draw_text(
            "Other 5 punctuation clips align within 26 ms",
            1820, ty + 324, 15.0, color=C_TEXT_MUTED, alpha=ta, family=FONT_MONO, align="right",
        )

        # -- BOTTOM FORENSIC PANEL: NEON-4 (Kannada 669ms Bit-Exact 0x0000 Dead-Air) --
        ba = a * (1.0 if bot_active else 0.56)
        by = 606.0
        bh = 376.0
        self.draw_card(
            72, by, 1776, bh, r=18.0, fill_alpha=ba,
            border=C_RED if bot_active else C_BORDER,
            border_alpha=(0.85 if bot_active else 0.85) * ba,
            border_w=2.0 if bot_active else 1.3,
            glow_color=C_RED, glow_alpha=(0.24 if bot_active else 0.0) * ba,
        )
        self.draw_pill("NEON-4 · DSP DEAD-AIR AUDIT", 100, by + 20, C_RED, alpha=ba, size_px=14.5, dot=bot_active)
        self.draw_text(
            "Kannada clip flatlines for 669 ms (503 ms bit-exact 0x0000 digital zero)",
            426, by + 24, 24.0, color=C_TEXT, alpha=ba, weight="Bold",
        )
        self.draw_pill("−120.0 dBFS · BIT-EXACT 0x0000", 1820, by + 20, C_CYAN, alpha=ba, size_px=15.0, align_right=True)

        self.draw_waveform(
            "neon_kn", t, 100, by + 72, 1720, 232, alpha=ba,
            fault_label="669 ms DEAD AIR (503 ms 0x0000)",
            clean_label="Speech resumes",
            show_fft=True,
        )
        self.draw_text(
            "kn-IN 175ca151...wav (7.72–8.39 s)  ·  Also bn-IN 639 ms gap at 0.0% WER  ·  3/13 clips clipped 0.00 dBFS",
            100, by + 324, 15.5, color=C_TEXT_SUB, alpha=ba, family=FONT_MONO,
        )
        self.draw_text(
            "Triggers false telephony VAD barge-in",
            1820, by + 324, 15.0, color=C_AMBER, alpha=ba, weight="Bold", family=FONT_MONO, align="right",
        )

    def render_act3b(self, t: float) -> None:
        a = fade_in_out(t, 27.05, 33.55, fi=0.35, fo=0.35)
        self.fill_glow(960, 380, 680, C_RED, 0.11 * a)
        self.fill_glow(1550, 420, 480, C_AMBER, 0.09 * a)

        dy = (1.0 - ease_out_cubic(prog(t, 27.10, 0.35))) * 14.0
        self.draw_pill("NEON-1 · HIGH · TRIPLE-STACK FINANCIAL CORRUPTION CHAIN", 72, 104 + dy, C_RED, alpha=a, size_px=15.0, dot=True)
        self.draw_text(
            "One Gujarati year broke Bulbul, Dictate & Prism in a single chain.",
            72, 148 + dy, 43.0, color=C_TEXT, alpha=a, weight="Bold",
        )

        # 4-Stage Animated Horizontal Pipeline
        pipe_y = 224.0
        pipe_h = 374.0
        card_w = 408.0
        gap_w = 48.0
        stages = [
            {
                "t0": 27.15,
                "step": "01 · INPUT SCRIPT",
                "badge": "gu-IN · FINANCIAL",
                "bcol": C_INDIGO,
                "hero": "૨૦૨૬",
                "sub_hero": "(year 2026)",
                "body": "…જે ૨૦૨૬ સુધીમાં ભરવાનું છે.\n(“payable by 2026”)",
                "footer": "Devanagari २०२६ & Bengali ২০২৬ passed",
                "status_ok": True,
            },
            {
                "t0": 27.70,
                "step": "02 · BULBUL TTS",
                "badge": "✕  DIGIT FALLBACK",
                "bcol": C_RED,
                "hero": "“two zero two six”",
                "sub_hero": "બે શૂન્ય બે છ",
                "body": "Read ungrouped 4-digit Gujarati year digit-by-digit instead of 2026.",
                "footer": "Audio playing below →",
                "status_ok": False,
            },
            {
                "t0": 29.40,
                "step": "03 · SARVAM DICTATE",
                "badge": "✕  HALLUCINATED DATE",
                "bcol": C_RED,
                "hero": "2-02-26",
                "sub_hero": "5 digits invented from 4!",
                "body": "Turned spoken “2 0 2 6” into calendar date 2 Feb 2026.",
                "footer": "Shifts deadline by ~11 months",
                "status_ok": False,
            },
            {
                "t0": 30.80,
                "step": "04 · SARVAM PRISM",
                "badge": "✕  MISSED IT!",
                "bcol": C_AMBER,
                "hero": "94.2%",
                "sub_hero": "MEANING KEPT · PASS",
                "body": "dictate_rewrote: 2.8%\nRubber-stamped a corrupted financial deadline.",
                "footer": "Single-judge QA failed silently",
                "status_ok": False,
            },
        ]

        c = self.ctx
        for idx, st in enumerate(stages):
            sx = 72.0 + idx * (card_w + gap_w)
            sp = ease_out_cubic(prog(t, st["t0"], 0.42))
            sa = a * (0.22 + 0.78 * sp)
            s_dy = (1.0 - sp) * 14.0
            active = sp > 0.4

            self.draw_card(
                sx, pipe_y + s_dy, card_w, pipe_h, r=16.0, fill_alpha=sa,
                border=st["bcol"] if active else C_BORDER,
                border_alpha=(0.75 if active else 0.7) * sa,
                border_w=1.8 if active else 1.2,
                glow_color=st["bcol"], glow_alpha=(0.20 if active and not st["status_ok"] else 0.0) * sa,
            )
            self.draw_text(st["step"], sx + 22, pipe_y + 20 + s_dy, 14.0, color=C_TEXT_MUTED, alpha=sa, weight="Bold", family=FONT_MONO)
            self.draw_pill(st["badge"], sx + 22, pipe_y + 48 + s_dy, st["bcol"], alpha=sa, size_px=13.5, pad_x=12, pad_y=5)

            hero_sz = 52.0 if idx in (0, 2, 3) else 32.0
            self.draw_text(
                st["hero"], sx + 22, pipe_y + 108 + s_dy, hero_sz,
                color=C_TEXT if idx == 0 else st["bcol"], alpha=sa, weight="ExtraBold",
                family=FONT_MONO if idx in (2, 3) else FONT_SANS, max_w=card_w - 44,
            )
            self.draw_text(
                st["sub_hero"], sx + 22, pipe_y + 182 + s_dy, 18.5,
                color=C_TEXT_SUB, alpha=sa, weight="SemiBold", max_w=card_w - 44,
            )
            self.draw_text(
                st["body"], sx + 22, pipe_y + 226 + s_dy, 17.5,
                color=C_TEXT, alpha=sa * 0.92, max_w=card_w - 44, line_spacing=1.35,
            )
            self.draw_text(
                st["footer"], sx + 22, pipe_y + 332 + s_dy, 14.0,
                color=st["bcol"] if active else C_TEXT_MUTED, alpha=sa, weight="Bold", family=FONT_MONO, max_w=card_w - 44,
            )

            # Arrow between cards
            if idx < 3:
                ax0 = sx + card_w + 8.0
                ax1 = sx + card_w + gap_w - 8.0
                ay = pipe_y + pipe_h / 2.0
                arr_a = a * ease_out_cubic(prog(t, stages[idx + 1]["t0"] - 0.15, 0.35))
                c.save()
                c.set_source_rgba(C_RED[0], C_RED[1], C_RED[2], 0.85 * arr_a)
                c.set_line_width(3.0)
                c.move_to(ax0, ay)
                c.line_to(ax1 - 6, ay)
                c.stroke()
                c.move_to(ax1, ay)
                c.line_to(ax1 - 11, ay - 7)
                c.line_to(ax1 - 11, ay + 7)
                c.close_path()
                c.fill()
                c.restore()

        # Bottom Real Gujarati Audio Proof Card
        wy = 626.0
        wh = 356.0
        self.draw_card(
            72, wy, 1776, wh, r=18.0, fill_alpha=a,
            border=C_RED, border_alpha=0.55 * a, border_w=1.5,
            glow_color=C_RED, glow_alpha=0.16 * a,
        )
        self.draw_text(
            'REAL GUJARATI CLIP: bdf60b43...wav  ·  pooja_gu_conversational  ·  Heard: “જે બે શૂન્ય બે છ સુધીમાં ભરવાનું છે”',
            100, wy + 20, 17.5, color=C_TEXT, alpha=a, weight="SemiBold",
        )
        self.draw_text(
            "req 20261226_d61db17d", 1820, wy + 22, 14.5,
            color=C_TEXT_MUTED, alpha=a, family=FONT_MONO, align="right",
        )
        self.draw_waveform(
            "neon_gu", t, 100, wy + 60, 1720, 236, alpha=a,
            fault_label='GUJARATI ૨૦૨૬ → "બે શૂન્ય બે છ" ("TWO ZERO TWO SIX")',
            show_fft=True,
        )
        self.draw_text(
            "Fix: normalize native Indic digits → ASCII before Bulbul TTS + assert canonical entities against Saaras verbatim.",
            100, wy + 314, 16.5, color=C_GREEN, alpha=a, weight="SemiBold", family=FONT_MONO,
        )

    # =======================================================================
    # ACT 4 (33.5s – 46.5s): "STOP IT BEFORE IT SHIPS"
    #   4A (33.5 – 41.0s): Preflight (<0.12 ms) + Postflight Audio DSP QA
    #   4B (41.0 – 46.5s): What Held Up — Honest Scorecard + Real Hinglish Clip
    # =======================================================================

    def render_act4a(self, t: float) -> None:
        a = fade_in_out(t, 33.45, 41.05, fi=0.35, fo=0.35)
        self.fill_glow(480, 500, 650, C_GREEN, 0.11 * a)
        self.fill_glow(1460, 520, 560, C_CYAN, 0.08 * a)

        dy = (1.0 - ease_out_cubic(prog(t, 33.50, 0.35))) * 14.0
        self.draw_pill("TWO-LAYER DETERMINISTIC PRODUCTION GUARD", 72, 104 + dy, C_GREEN, alpha=a, size_px=15.0, dot=True)
        self.draw_text(
            "Stop silent voice bugs before audio ever reaches a caller.",
            72, 148 + dy, 45.0, color=C_TEXT, alpha=a, weight="Bold",
        )

        # -- LEFT PANEL: PREFLIGHT TEXT SHIELD (< 0.12 ms) --
        py = 222.0
        ph = 760.0
        self.draw_card(
            72, py, 944, ph, r=18.0, fill_alpha=a,
            border=C_GREEN, border_alpha=0.55 * a, border_w=1.6,
            glow_color=C_GREEN, glow_alpha=0.16 * a,
        )
        self.draw_text("PREFLIGHT TEXT SHIELD", 102, py + 24, 24.0, color=C_TEXT, alpha=a, weight="Bold")
        self.draw_pill("< 0.12 ms · 0 API COST", 986, py + 22, C_GREEN, alpha=a, size_px=14.5, align_right=True)
        self.draw_text(
            "Deterministic sanitizer runs before Bulbul synthesis — strips leaking markup without false positives.",
            102, py + 62, 16.5, color=C_TEXT_SUB, alpha=a, max_w=884,
        )

        rules = [
            (33.9, "Closing sound tags", "[/LAUGH] Now we can talk.", "Now we can talk.", "STRIPPED", C_RED),
            (34.6, "Markdown & HTML", "## Appt <b>original</b>", "Appt original", "STRIPPED", C_RED),
            (35.3, "SSML & unknown tags", '<break time="1s"/> <calm> Hi', "Hi", "STRIPPED", C_RED),
            (36.0, "Native Indic digits", "જે ૨૦૨૬ સુધીમાં ભરવાનું", "જે 2026 સુધીમાં ભરવાનું", "NORMALIZED", C_AMBER),
            (36.8, "Math & code guard", "a < b and c > d", "a < b and c > d", "PRESERVED ✓", C_GREEN),
            (37.5, "Valid Bulbul tags", "<happy> Great news! [LAUGH]", "<happy> Great news! [LAUGH]", "PRESERVED ✓", C_GREEN),
        ]

        for idx, (rt0, title, raw, clean, badge, bcol) in enumerate(rules):
            rp = ease_out_cubic(prog(t, rt0, 0.35))
            ra = a * (0.25 + 0.75 * rp)
            ry = py + 114 + idx * 100
            is_guard = (idx == 4)
            self.draw_card(
                100, ry, 888, 86, r=12.0,
                fill=C_SURFACE_HI if is_guard else C_WELL,
                fill_alpha=ra,
                border=C_GREEN if is_guard and rp > 0.5 else C_BORDER_SUBTLE,
                border_alpha=(0.78 if is_guard else 0.9) * ra,
                border_w=1.6 if is_guard else 1.1,
            )
            self.draw_text(title, 120, ry + 12, 14.5, color=C_TEXT_MUTED, alpha=ra, weight="Bold", family=FONT_MONO)
            self.draw_pill(badge, 968, ry + 10, bcol, alpha=ra, size_px=12.5, pad_x=10, pad_y=4, align_right=True)

            # Before -> After monospace line
            esc_raw = html.escape(raw)
            esc_clean = html.escape(clean)
            if badge == "PRESERVED ✓":
                line_m = (
                    f'<span foreground="#A1A8B8">{esc_raw}</span>  '
                    f'<span foreground="#10B981" weight="bold">→  {esc_clean}</span>'
                )
            else:
                line_m = (
                    f'<span foreground="#FF4D4F" strikethrough="true">{esc_raw}</span>  '
                    f'<span foreground="#10B981" weight="bold">→  {esc_clean}</span>'
                )
            self.draw_text(
                line_m, 120, ry + 44, 17.5, color=C_TEXT, alpha=ra,
                family=FONT_MONO, max_w=848, markup=True,
            )

        self.draw_text(
            "Zero LLM latency · Preserves math comparisons (a < b and c > d) & every valid Bulbul tag.",
            102, py + 722, 15.0, color=C_GREEN, alpha=a, weight="SemiBold", family=FONT_MONO,
        )

        # -- RIGHT PANEL: POSTFLIGHT AUDIO DSP QA (0-credit 16-bit PCM) --
        rx = 1044.0
        rw = 804.0
        self.draw_card(
            rx, py, rw, ph, r=18.0, fill_alpha=a,
            border=C_CYAN, border_alpha=0.50 * a, border_w=1.6,
            glow_color=C_CYAN, glow_alpha=0.14 * a,
        )
        self.draw_text("POSTFLIGHT AUDIO DSP QA", rx + 28, py + 24, 24.0, color=C_TEXT, alpha=a, weight="Bold")
        self.draw_pill("16-BIT PCM · 0 CREDITS", rx + rw - 28, py + 22, C_CYAN, alpha=a, size_px=14.5, align_right=True)
        self.draw_text(
            "Pure-Python acoustic verifier catches every defect invisible to WER before audio streams.",
            rx + 28, py + 62, 16.5, color=C_TEXT_SUB, alpha=a, max_w=rw - 56,
        )

        # 3 Stacked DSP Detector Cards with REAL mini-waveforms!
        # Detector 1: Onset Buzz Guard (real What?! waveform)
        d1p = ease_out_cubic(prog(t, 34.4, 0.45))
        d1y = py + 114
        self.draw_card(rx + 26, d1y, rw - 52, 192, r=14.0, fill=C_WELL, fill_alpha=a * d1p, border=C_RED, border_alpha=0.45 * a * d1p)
        self.draw_text("1 · ONSET BUZZ DETECTOR", rx + 46, d1y + 14, 15.5, color=C_TEXT, alpha=a * d1p, weight="Bold", family=FONT_MONO)
        self.draw_pill("CAUGHT: 1.37s BUZZ", rx + rw - 44, d1y + 11, C_RED, alpha=a * d1p, size_px=13.0, pad_x=10, pad_y=4, align_right=True)
        self.draw_waveform("astra_what", 25.0, rx + 44, d1y + 46, rw - 88, 102, alpha=a * d1p, show_fft=False, show_axis=False, force_played=True)
        self.draw_text("Flags pre-word energy > −25 dBFS lasting > 400 ms (0% WER blind spot).", rx + 46, d1y + 158, 15.0, color=C_TEXT_SUB, alpha=a * d1p)

        # Detector 2: Dead-Air & 0x0000 Guard (real Kannada waveform)
        d2p = ease_out_cubic(prog(t, 35.8, 0.45))
        d2y = py + 324
        self.draw_card(rx + 26, d2y, rw - 52, 192, r=14.0, fill=C_WELL, fill_alpha=a * d2p, border=C_RED, border_alpha=0.45 * a * d2p)
        self.draw_text("2 · DEAD-AIR & 0x0000 GUARD", rx + 46, d2y + 14, 15.5, color=C_TEXT, alpha=a * d2p, weight="Bold", family=FONT_MONO)
        self.draw_pill("CAUGHT: 669 ms GAP", rx + rw - 44, d2y + 11, C_RED, alpha=a * d2p, size_px=13.0, pad_x=10, pad_y=4, align_right=True)
        self.draw_waveform("neon_kn", 30.0, rx + 44, d2y + 46, rw - 88, 102, alpha=a * d2p, show_fft=False, show_axis=False, force_played=True)
        self.draw_text("Flags > 600 ms silence & bit-exact 0x0000 splices (kn-IN 669ms, bn-IN 639ms).", rx + 46, d2y + 158, 15.0, color=C_TEXT_SUB, alpha=a * d2p)

        # Detector 3: True-Peak Clipping Guard (animated meter)
        d3p = ease_out_cubic(prog(t, 37.2, 0.45))
        d3y = py + 534
        self.draw_card(rx + 26, d3y, rw - 52, 182, r=14.0, fill=C_WELL, fill_alpha=a * d3p, border=C_AMBER, border_alpha=0.50 * a * d3p)
        self.draw_text("3 · TRUE-PEAK CLIPPING GUARD", rx + 46, d3y + 14, 15.5, color=C_TEXT, alpha=a * d3p, weight="Bold", family=FONT_MONO)
        self.draw_pill("−1.5 dBFS HEADROOM", rx + rw - 44, d3y + 11, C_GREEN, alpha=a * d3p, size_px=13.0, pad_x=10, pad_y=4, align_right=True)

        # Horizontal peak meter visualization
        c = self.ctx
        mx = rx + 46
        my = d3y + 62
        mw = rw - 92
        self.rounded_rect(mx, my, mw, 26, 6.0)
        c.set_source_rgba(1.0, 1.0, 1.0, 0.07 * a * d3p)
        c.fill()
        # Green safe zone up to 84%, amber 84-94%, red rail 94-100%
        self.rounded_rect(mx, my, mw * 0.84 * d3p, 26, 6.0)
        c.set_source_rgba(C_GREEN[0], C_GREEN[1], C_GREEN[2], 0.85 * a * d3p)
        c.fill()
        c.set_source_rgba(C_AMBER[0], C_AMBER[1], C_AMBER[2], 0.85 * a * d3p)
        c.rectangle(mx + mw * 0.84 * d3p, my, mw * 0.10 * d3p, 26)
        c.fill()
        c.set_source_rgba(C_RED[0], C_RED[1], C_RED[2], 0.92 * a * d3p)
        c.rectangle(mx + mw * 0.94 * d3p, my, mw * 0.06 * d3p, 26)
        c.fill()
        # Limit marker at -1.5 dBFS
        lim_x = mx + mw * 0.84
        c.set_source_rgba(1.0, 1.0, 1.0, 0.95 * a * d3p)
        c.set_line_width(2.0)
        c.move_to(lim_x, my - 6)
        c.line_to(lim_x, my + 32)
        c.stroke()
        self.draw_text("−1.5 dBTP safe ceiling (recommended limiter)", mx, my + 38, 13.5, color=C_GREEN, alpha=a * d3p, weight="Bold", family=FONT_MONO)
        self.draw_text("0.00 dBFS rail (3/13 clips)", mx + mw, my + 38, 13.5, color=C_RED, alpha=a * d3p, weight="Bold", family=FONT_MONO, align="right")
        self.draw_text("Prevents inter-sample distortion after Opus / G.711 telephony encoding.", rx + 46, d3y + 140, 15.0, color=C_TEXT_SUB, alpha=a * d3p)

    def render_act4b(self, t: float) -> None:
        a = fade_in_out(t, 40.95, 46.55, fi=0.35, fo=0.35)
        self.fill_glow(960, 460, 740, C_GREEN, 0.11 * a)

        dy = (1.0 - ease_out_cubic(prog(t, 41.0, 0.35))) * 14.0
        self.draw_pill("HONEST BETA SCORECARD · WHAT HELD UP STRONG", 72, 104 + dy, C_GREEN, alpha=a, size_px=15.0, dot=True)
        self.draw_text(
            "When inputs are clean, Bulbul's multilingual core shines.",
            72, 148 + dy, 45.0, color=C_TEXT, alpha=a, weight="Bold",
        )

        # 3 Emerald Proof Cards
        proofs = [
            (
                41.10, "0 / 40", "English tag leaks across 8 non-Devanagari scripts",
                "0.8% avg adjusted WER across ML · TA · TE · KN · BN · OD · PA · GU — including English fallback voices.",
            ),
            (
                41.30, "0.0%", "Adjusted WER on Hinglish, Tanglish & Benglish",
                "Mixed-script code-switching held up cleanly with native suffixes like beach-க்கு and office-এ.",
            ),
            (
                41.50, "7 / 7", "OTPs & phone numbers read digit-by-digit",
                "EN · HI · TA · BN — zero collapsed numbers. Plus 3.3% 11-language baseline WER (6/11 at 0%).",
            ),
        ]
        cw = 568.0
        gap = 36.0
        cy = 228.0
        ch = 330.0
        for idx, (pt0, big, headline, desc) in enumerate(proofs):
            pp = ease_out_cubic(prog(t, pt0, 0.40))
            pa = a * pp
            px = 72.0 + idx * (cw + gap)
            pdy = (1.0 - pp) * 16.0
            self.draw_card(
                px, cy + pdy, cw, ch, r=18.0, fill_alpha=pa,
                border=C_GREEN, border_alpha=0.45 * pa, border_w=1.4,
                glow_color=C_GREEN, glow_alpha=0.10 * pa,
            )
            self.draw_text(big, px + 28, cy + 26 + pdy, 68.0, color=C_GREEN, alpha=pa, weight="ExtraBold", family=FONT_MONO)
            self.draw_text(headline, px + 28, cy + 124 + pdy, 23.0, color=C_TEXT, alpha=pa, weight="Bold", max_w=cw - 56, line_spacing=1.22)
            self.draw_text(desc, px + 28, cy + 214 + pdy, 17.5, color=C_TEXT_SUB, alpha=pa, max_w=cw - 56, line_spacing=1.35)

        # Bottom Real Hinglish Positive Proof Waveform
        wy = 586.0
        wh = 394.0
        self.draw_card(
            72, wy, 1776, wh, r=18.0, fill_alpha=a,
            border=C_GREEN, border_alpha=0.65 * a, border_w=1.6,
            glow_color=C_GREEN, glow_alpha=0.20 * a,
        )
        self.draw_pill("REAL CLEAN CLIP · 0.0% ADJ WER · 0 LEAKS", 100, wy + 22, C_GREEN, alpha=a, size_px=14.5, dot=True)
        self.draw_text(
            "ishita_enhi_companion · hi-IN · req 20261226_24ecfbae",
            1820, wy + 28, 14.5, color=C_TEXT_MUTED, alpha=a, family=FONT_MONO, align="right",
        )
        self.draw_waveform(
            "mix_hinglish", t, 100, wy + 70, 1720, 224, alpha=a,
            show_fft=True,
        )
        self.draw_text(
            '“कल का standup skip कर दो, client ने deadline extend कर दी है।”',
            100, wy + 318, 28.0, color=C_TEXT, alpha=a, weight="SemiBold",
        )
        self.draw_text(
            "Natural Hindi-English prosody · Saaras codemix verified",
            1820, wy + 328, 16.0, color=C_GREEN, alpha=a, weight="Bold", family=FONT_MONO, align="right",
        )

    # =======================================================================
    # ACT 5 (46.5s – 60.0s): FULL 11-PRODUCT LIVE STACK & FLAGSHIP CTA
    #   5A (46.5 – 54.0s): All 11 Sarvam Products Live in One Lab
    #   5B (54.0 – 60.0s): Monumental Closing Lockup & CTA
    # =======================================================================

    def render_act5a(self, t: float) -> None:
        a = fade_in_out(t, 46.45, 54.05, fi=0.35, fo=0.40)
        self.fill_glow(420, 320, 620, C_CYAN, 0.10 * a)
        self.fill_glow(1500, 760, 620, C_GREEN, 0.10 * a)

        dy = (1.0 - ease_out_cubic(prog(t, 46.50, 0.35))) * 14.0
        self.draw_text(
            "All 11 Sarvam products — wired & live in one voice lab.",
            72, 104 + dy, 45.0, color=C_TEXT, alpha=a, weight="Bold",
        )

        # App surface tabs strip
        tabs = ["Studio", "11-Lang Benchmark", "Voice Agent Lab", "Findings & Shield", "Cowork MCP /api/cowork/mcp"]
        tx = 72.0
        for idx, tb in enumerate(tabs):
            col = C_GREEN if idx == 4 else (C_AMBER if idx == 0 else C_CYAN)
            pw, _ = self.draw_pill(tb, tx, 168 + dy, col, alpha=a * 0.95, size_px=15.0, pad_x=15, pad_y=7)
            tx += pw + 12.0

        # 4 x 3 Grid (11 Sarvam Products + 1 Live URL Feature Tile)
        products = [
            ("01", "Bulbul TTS", "Expressive speech across 11 Indian languages & 22+ voices", C_AMBER),
            ("02", "Saaras ASR", "verbatim & codemix round-trip WER/CER & tag-leak scoring", C_CYAN),
            ("03", "Mayura Translate", "Tag-preserving translation across all 11 languages", C_CYAN),
            ("04", "Sarvam 105B", "AI Script Director & structured root-cause diagnosis", C_INDIGO),
            ("05", "Dictate", "Voice-to-script dictation & Saaras vs Dictate diff audit", C_CYAN),
            ("06", "Document AI", "PDF & image script extraction with auto-chunking", C_INDIGO),
            ("07", "Sarvam Prism", "Single-pass Quality Gate & meaning-kept probabilities", C_AMBER),
            ("08", "Token Factory", "Embeddings + open-weight 2nd-opinion judge (gemma4)", C_GREEN),
            ("09", "Content Studio", "Same-voice cross-lingual audio & video dubbing", C_AMBER),
            ("10", "Voice Agents", "Multi-turn persona stress lab (105B-conversations + Samvaad)", C_RED),
            ("11", "Cowork MCP", "Live remote MCP server at /api/cowork/mcp + SKILL.md", C_GREEN),
            ("LIVE", "bulbul.neekhar.dev", "Zero mockups · Replay all 94 real clips & Preflight Shield", C_GREEN),
        ]

        cols = 4
        gap_x, gap_y = 24.0, 22.0
        grid_y = 228.0
        tile_w = (1776.0 - (cols - 1) * gap_x) / cols  # 426px
        tile_h = 236.0

        for idx, (num, name, desc, col) in enumerate(products):
            r = idx // cols
            col_i = idx % cols
            px = 72.0 + col_i * (tile_w + gap_x)
            py = grid_y + r * (tile_h + gap_y)
            tp = ease_out_cubic(prog(t, 46.65 + idx * 0.14, 0.35))
            ta = a * tp
            tdy = (1.0 - tp) * 16.0
            is_cta = (idx == 11)

            # Travelling spotlight sweep across tiles between 48.5s and 53.5s
            wave_idx = (t - 48.3) * 2.4
            dist = abs(wave_idx - idx)
            pulse = clamp(1.0 - dist * 0.7) if t > 48.2 else 0.0

            self.draw_card(
                px, py + tdy, tile_w, tile_h, r=16.0,
                fill=C_SURFACE_HI if (is_cta or pulse > 0.3) else C_SURFACE,
                fill_alpha=ta,
                border=col if (is_cta or pulse > 0.3) else C_BORDER,
                border_alpha=(0.88 if is_cta else (0.35 + 0.55 * pulse)) * ta,
                border_w=2.0 if is_cta else (1.3 + 0.7 * pulse),
                glow_color=col, glow_alpha=(0.24 if is_cta else 0.16 * pulse) * ta,
            )

            self.draw_pill(num, px + 22, py + 22 + tdy, col, alpha=ta, size_px=13.5, pad_x=11, pad_y=5, dot=is_cta)
            # Small live status indicator on top right
            if not is_cta:
                c = self.ctx
                c.save()
                c.set_source_rgba(C_GREEN[0], C_GREEN[1], C_GREEN[2], (0.65 + 0.35 * pulse) * ta)
                c.arc(px + tile_w - 28, py + 36 + tdy, 4.5, 0, 2 * math.pi)
                c.fill()
                c.restore()

            self.draw_text(
                name, px + 22, py + 72 + tdy, 25.0 if not is_cta else 26.0,
                color=C_GREEN if is_cta else C_TEXT, alpha=ta, weight="Bold",
                family=FONT_MONO if is_cta else FONT_SANS, max_w=tile_w - 44,
            )
            self.draw_text(
                desc, px + 22, py + 116 + tdy, 17.5,
                color=C_TEXT if is_cta else C_TEXT_SUB, alpha=ta, max_w=tile_w - 44, line_spacing=1.32,
            )

    def render_act5b(self, t: float) -> None:
        a = fade_in_out(t, 53.95, 60.05, fi=0.45, fo=0.0)
        # Dramatic studio lighting + subtle fade out only at very final 0.3s
        end_fade = 1.0 - ease_out_cubic(prog(t, 59.65, 0.35))
        a *= end_fade

        self.fill_glow(960, 440, 760, C_GREEN, 0.13 * a)
        self.fill_glow(520, 680, 520, C_AMBER, 0.08 * a)
        self.fill_glow(1420, 320, 520, C_CYAN, 0.08 * a)

        # Animated harmonic studio frequency ribbon along the lower background
        c = self.ctx
        n_rib = 96
        rib_x = 120.0
        rib_w = 1680.0
        rib_y = 898.0
        step = rib_w / n_rib
        for i in range(n_rib):
            u = i / (n_rib - 1)
            env = math.sin(u * math.pi) ** 1.6
            h_val = (
                0.45
                + 0.30 * math.sin(u * 14.0 - t * 3.8)
                + 0.25 * math.cos(u * 23.0 + t * 2.6)
            )
            bh = max(4.0, 56.0 * env * abs(h_val))
            col = C_GREEN if u > 0.55 else (C_AMBER if u > 0.30 else C_CYAN)
            c.set_source_rgba(col[0], col[1], col[2], 0.34 * a)
            self.rounded_rect(rib_x + i * step, rib_y - bh / 2.0, step * 0.55, bh, 2.5)
            c.fill()

        # Monumental Brand Lockup
        p_logo = ease_out_cubic(prog(t, 54.05, 0.45))
        self.draw_logo_mark(960, 178 + (1 - p_logo) * 18, 66, t, alpha=a * p_logo, n_bars=9)

        p_title = ease_out_cubic(prog(t, 54.25, 0.45))
        self.draw_text(
            "Sarvam Voice Lab", 960, 276 + (1 - p_title) * 18, 78.0,
            color=C_TEXT, alpha=a * p_title, weight="ExtraBold", align="center",
        )

        p_tag = ease_out_cubic(prog(t, 54.50, 0.45))
        tagline = (
            '<span foreground="#FF4D4F">●</span> Hear the bug.   '
            '<span foreground="#F59E0B">●</span> See why WER missed it.   '
            '<span foreground="#10B981">●</span> Stop it before it ships.'
        )
        self.draw_text(
            tagline, 960, 386 + (1 - p_tag) * 14, 30.0,
            color=C_TEXT_SUB, alpha=a * p_tag, weight="Medium", align="center", markup=True,
        )

        # Glowing Primary URL Card
        p_url = ease_out_cubic(prog(t, 54.85, 0.45))
        uy = 478 + (1 - p_url) * 16
        self.draw_card(
            540, uy, 840, 110, r=20.0, fill=C_SURFACE_HI, fill_alpha=a * p_url,
            border=C_GREEN, border_alpha=0.82 * a * p_url, border_w=2.2,
            glow_color=C_GREEN, glow_alpha=0.30 * a * p_url,
        )
        self.draw_text(
            "https://bulbul.neekhar.dev", 960, uy + 30, 40.0,
            color=C_GREEN, alpha=a * p_url, weight="Bold", family=FONT_MONO, align="center",
        )

        # GitHub Repo Pill
        p_gh = ease_out_cubic(prog(t, 55.15, 0.45))
        gy = 620 + (1 - p_gh) * 14
        self.draw_card(
            610, gy, 700, 68, r=14.0, fill=C_SURFACE, fill_alpha=a * p_gh,
            border=C_BORDER, border_alpha=a * p_gh, border_w=1.4,
        )
        self.draw_text(
            "github.com/ayushneekhar/sarvam-voice-bench", 960, gy + 19, 23.0,
            color=C_TEXT, alpha=a * p_gh, weight="Medium", family=FONT_MONO, align="center",
        )

        # Credential Summary Strip
        p_meta = ease_out_cubic(prog(t, 55.45, 0.45))
        self.draw_text(
            "11 Sarvam Products  ·  11 Indian Languages  ·  18 Bugs  ·  94 Real Audio Clips  ·  Beta Testers Track",
            960, 734, 19.5, color=C_TEXT_SUB, alpha=a * p_meta, weight="SemiBold", family=FONT_MONO, align="center",
        )
        self.draw_text(
            "Preflight Shield (<0.12 ms)  ·  Postflight Audio DSP QA  ·  Cowork Remote MCP Server",
            960, 774, 17.5, color=C_TEXT_MUTED, alpha=a * p_meta, family=FONT_MONO, align="center",
        )

    # -- Master Frame Dispatcher --

    def render_frame(self, frame_idx: int) -> bytes:
        t = frame_idx / float(FPS)
        c = self.ctx

        # Base dark studio grid canvas
        c.set_source_surface(self.grid_surf, 0, 0)
        c.paint()

        # Dispatch active scene(s) with smooth crossfades across cuts
        if t < 8.55:
            self.render_act1(t)
        if 8.45 <= t < 19.05:
            self.render_act2(t)
        if 18.95 <= t < 27.15:
            self.render_act3a(t)
        if 27.05 <= t < 33.55:
            self.render_act3b(t)
        if 33.45 <= t < 41.05:
            self.render_act4a(t)
        if 40.95 <= t < 46.55:
            self.render_act4b(t)
        if 46.45 <= t < 54.05:
            self.render_act5a(t)
        if t >= 53.95:
            self.render_act5b(t)

        self.draw_chrome(t)
        self.surface.flush()
        return self._buf


# ---------------------------------------------------------------------------
# Parallel Video Chunk Worker
# ---------------------------------------------------------------------------

def render_chunk_worker(args: tuple[int, int, int, dict, str]) -> str:
    chunk_idx, f_start, f_end, viz_clips, out_path = args
    renderer = Renderer(viz_clips)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo",
        "-pix_fmt", "bgra",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264",
        "-threads", "2",
        "-profile:v", "high",
        "-level", "4.1",
        "-crf", "17",
        "-preset", "fast",
        "-rc-lookahead", "15",
        "-pix_fmt", "yuv420p",
        "-g", str(FPS),
        "-keyint_min", str(FPS),
        "-sc_threshold", "0",
        out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for f in range(f_start, f_end):
            proc.stdin.write(renderer.render_frame(f))
    finally:
        proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed for chunk {chunk_idx} with exit {rc}")
    return out_path


# ---------------------------------------------------------------------------
# Main Build Pipeline
# ---------------------------------------------------------------------------

def verify_nda_clean() -> None:
    """Guardrail: ensure this script never embeds preview docs URLs or secret env values."""
    src = Path(__file__).read_text(encoding="utf-8").lower()
    if "preview" + ".sarvam" in src or "docs-" + "preview" in src:
        raise RuntimeError("NDA violation detected in generator script.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Sarvam Voice Lab 60s launch demo film (demo-v3.mp4).")
    parser.add_argument("--clips-dir", type=Path, default=DEFAULT_CLIPS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--preview-dir", type=Path, default=None, help="If set, render 10 key PNG frames only (fast visual check).")
    args = parser.parse_args()

    t0 = time.monotonic()
    verify_nda_clean()

    print(f"[1/4] Analyzing {len(CLIP_SPECS)} real WAV clips from {args.clips_dir}...")
    viz_clips = {spec["key"]: analyze_clip_for_viz(spec, args.clips_dir) for spec in CLIP_SPECS}
    for k, v in viz_clips.items():
        print(f"      - {v['probe_id']:18s} ({v['filename']})  slice={v['slice_start']:.2f}-{v['slice_end']:.2f}s  film={v['film_start']:.2f}-{v['film_end']:.2f}s")

    if args.preview_dir is not None:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
        renderer = Renderer(viz_clips)
        sample_times = [2.6, 7.8, 11.5, 16.0, 20.6, 24.3, 31.2, 38.5, 43.2, 51.0, 56.5]
        for idx, st in enumerate(sample_times, start=1):
            f_idx = int(round(st * FPS))
            renderer.render_frame(f_idx)
            out_png = args.preview_dir / f"preview_{idx:02d}_{st:04.1f}s.png"
            renderer.surface.write_to_png(str(out_png))
        print(f"Wrote {len(sample_times)} preview PNGs to {args.preview_dir} in {time.monotonic() - t0:.2f}s")
        return

    tmp_dir = Path(tempfile.mkdtemp(prefix="demo_v3_build_"))
    try:
        print("[2/4] Mastering 60.0s stereo audio track to EBU R128 -14 LUFS...")
        master_m4a, ln_stats = synthesize_audio_master(args.clips_dir, tmp_dir)
        print(
            f"      Measured output loudness: I={ln_stats.get('output_i')} LUFS, "
            f"TP={ln_stats.get('output_tp')} dBTP, LRA={ln_stats.get('output_lra')} LU"
        )

        # Split 1800 frames into equal chunks (each a multiple of FPS=30 for exact GOP concat)
        n_chunks = max(1, min(args.workers, 10))
        frames_per_chunk = TOTAL_FRAMES // n_chunks
        # Align chunk sizes to exact 30-frame boundaries
        frames_per_chunk = max(FPS, (frames_per_chunk // FPS) * FPS)
        tasks = []
        f_cur = 0
        idx = 0
        while f_cur < TOTAL_FRAMES:
            f_nxt = min(TOTAL_FRAMES, f_cur + frames_per_chunk)
            if TOTAL_FRAMES - f_nxt < FPS:
                f_nxt = TOTAL_FRAMES
            chunk_mp4 = str(tmp_dir / f"chunk_{idx:02d}.mp4")
            tasks.append((idx, f_cur, f_nxt, viz_clips, chunk_mp4))
            f_cur = f_nxt
            idx += 1

        print(f"[3/4] Rendering {TOTAL_FRAMES} frames (1920x1080 @ {FPS}fps) across {len(tasks)} parallel workers...")
        mp_ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(max_workers=len(tasks), mp_context=mp_ctx) as ex:
            chunk_paths = list(ex.map(render_chunk_worker, tasks))

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text(
            "".join(f"file '{p}'\n" for p in chunk_paths),
            encoding="utf-8",
        )

        args.output.parent.mkdir(parents=True, exist_ok=True)
        print(f"[4/4] Muxing H.264 + AAC -14 LUFS with faststart -> {args.output}...")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-i", str(master_m4a),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "copy",
                "-movflags", "+faststart",
                "-shortest",
                str(args.output),
            ],
            check=True,
        )
        size_mb = args.output.stat().st_size / (1024 * 1024)
        elapsed = time.monotonic() - t0
        print(f"DONE in {elapsed:.1f}s -> {args.output} ({size_mb:.2f} MB)")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
