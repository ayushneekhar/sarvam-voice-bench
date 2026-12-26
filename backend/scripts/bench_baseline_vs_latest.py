"""Public Baseline (bulbul:v3) vs. Latest TTS Comparison & Streaming TTFB Benchmark.

Usage (from backend/):
    .venv/bin/python scripts/bench_baseline_vs_latest.py --phase probe
    .venv/bin/python scripts/bench_baseline_vs_latest.py --phase bench1
    .venv/bin/python scripts/bench_baseline_vs_latest.py --phase bench2
    .venv/bin/python scripts/bench_baseline_vs_latest.py --phase export

Design rules:
- NEVER hardcode any unreleased model ID. Read the latest TTS model strictly from
  `settings.tts_model` (loaded from `.env.local`).
- NEVER print or persist API keys or unreleased model IDs. Every upstream response,
  warning, error, header, and output JSON passes through `scrub_all()`.
- Zero automatic retries (`max_retries=0`) and disk checkpointing under
  `backend/data/comparison/` so re-runs never silently re-bill credits.
- Hard live API call budget guard (`MAX_LIVE_CALLS = 25`).
"""

from __future__ import annotations

import argparse
import array
import asyncio
import base64
import datetime
import io
import json
import math
import re
import shutil
import statistics
import struct
import sys
import time
import uuid
import wave
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
MAIN_REPO_DIR = Path("/home/ayushlive/code/sarvam-voice-bench")
MAIN_CLIPS_DIR = MAIN_REPO_DIR / "backend" / "data" / "clips"
MAIN_ASTRA_DIR = MAIN_REPO_DIR / "backend" / "data" / "astra"

LOCAL_CLIPS_DIR = BACKEND_DIR / "data" / "clips"
CACHE_DIR = BACKEND_DIR / "data" / "comparison"
EVIDENCE_OUT_PATH = BACKEND_DIR / "app" / "evidence_comparison.json"

sys.path.insert(0, str(BACKEND_DIR))

from app import audio as audio_mod  # noqa: E402
from app import config, metrics, store  # noqa: E402
from app.torture import TORTURE_PROBES  # noqa: E402

PUBLIC_BASELINE_MODEL = "bulbul:v3"
MAX_LIVE_CALLS = 25
REQUEST_OPTIONS = {"timeout_in_seconds": config.UPSTREAM_TIMEOUT_S, "max_retries": 0}
SARVAM_BASE_URL = "https://api.sarvam.ai"

# Earlier measured `sarvam-105b-conversations` LLM latencies from FINDINGS.md (Voice Agent table).
FINDINGS_VA_LLM_MS = {
    "support_turn_1": 400,
    "support_turn_2": 330,
    "hinglish_coach": 280,
    "storyteller": 310,
}
FINDINGS_VA_AVG_LLM_MS = 330  # round(mean([400, 330, 280, 310]))

_TORTURE_BY_ID = {p["id"]: p for p in TORTURE_PROBES}

# ---------------------------------------------------------------------------
# Benchmark 1: 8 High-Signal Scenarios (9 rows: 5a Hinglish + 5b Tanglish)
# ---------------------------------------------------------------------------

BENCH1_SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "expr-tags-hi",
        "slot": "1",
        "category": "expressive_tags",
        "title": "Expressive emotion + sound tags (<happy>, [LAUGH], <whisper>)",
        "language_code": "hi-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "shubh",
        "latest_speaker": "shubh_hi_stories_mixed",
        "same_voice_actor": True,
        "text": (
            "<happy> अरे वाह! आज तो कमाल हो गया। [LAUGH] "
            "<whisper> लेकिन यह बात किसी को मत बताना। [SIGH] "
            "<sad> काश तुम भी यहाँ होते।"
        ),
        "latest_reuse": {"evidence_file": "evidence_day1.json", "probe_id": "hi-secret"},
        "focus": "Does baseline bulbul:v3 speak expressive tags aloud while latest TTS performs them?",
    },
    {
        "id": "closing-tag-en",
        "slot": "2",
        "category": "closing_sound_tag",
        "title": "Closing sound tag trap ([/LAUGH], </whisper>)",
        "language_code": "en-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "ishita",
        "latest_speaker": "aparna_en_companion",
        "same_voice_actor": False,
        "text": (
            "<whisper> Keep your voice down. </whisper> "
            "The baby is asleep. [LAUGH] [/LAUGH] Now we can talk."
        ),
        "latest_reuse": {"evidence_file": "evidence_day2.json", "probe_id": "closing-tags-en"},
        "focus": "Closing tag leakage: [/LAUGH] becomes 'By LA' on latest TTS; what does bulbul:v3 say?",
    },
    {
        "id": "unsupported-html-en",
        "slot": "3",
        "category": "unsupported_html_trap",
        "title": "Unsupported tag + HTML trap (<calm>, <b>original</b>)",
        "language_code": "en-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "ishita",
        "latest_speaker": "aparna_en_companion",
        "same_voice_actor": False,
        "text": "<calm> Welcome back, please take a seat. Bring the <b>original</b> documents.",
        "latest_reuse": None,  # Fresh live synthesis on BOTH models for exact apples-to-apples
        "focus": "Unsupported emotion tag <calm> and inline HTML <b>original</b> spoken verbatim.",
    },
    {
        "id": "order-upi-en",
        "slot": "4",
        "category": "indian_entities",
        "title": "Indian order code + UPI (demo@okicici, #IND-2026-049)",
        "language_code": "en-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "shubh",
        "latest_speaker": "shubh_en_narration_gentle",
        "same_voice_actor": True,
        "text": _TORTURE_BY_ID["contact-en-male"]["text"],
        "spoken": _TORTURE_BY_ID["contact-en-male"]["spoken"],
        "entities": _TORTURE_BY_ID["contact-en-male"]["entities"],
        "latest_reuse": {"evidence_file": "evidence_day2.json", "probe_id": "contact-en-male"},
        "focus": "Latest TTS transposed IND -> 'I D N' (Bug #7); does bulbul:v3 spell IND & demo@okicici right?",
    },
    {
        "id": "codemix-hinglish",
        "slot": "5a",
        "category": "code_switching",
        "title": "Mixed-script Hinglish (Devanagari + English + tags)",
        "language_code": "hi-IN",
        "asr_mode": "codemix",
        "baseline_speaker": "ishita",
        "latest_speaker": "ishita_enhi_companion",
        "same_voice_actor": True,
        "text": (
            "<happy> कल का standup skip कर दो, client ने deadline extend कर दी है। [LAUGH] "
            "<whisper> Manager को मत बताना।"
        ),
        "latest_reuse": {"evidence_file": "evidence_day2.json", "probe_id": "mix-hinglish"},
        "focus": "Code-switched Hinglish intelligibility and tag handling on same actor (Ishita).",
    },
    {
        "id": "codemix-tanglish",
        "slot": "5b",
        "category": "code_switching",
        "title": "Mixed-script Tanglish (Tamil + English + tags)",
        "language_code": "ta-IN",
        "asr_mode": "codemix",
        "baseline_speaker": "gokul",
        "latest_speaker": "gokul_ta_narration",
        "same_voice_actor": True,
        "text": (
            "<happy> இந்த weekend beach-க்கு போலாமா? [LAUGH] "
            "Traffic ரொம்ப அதிகம், so காலையிலேயே கிளம்பலாம்."
        ),
        "latest_reuse": {"evidence_file": "evidence_day2.json", "probe_id": "mix-tanglish"},
        "focus": "Code-switched Tanglish with Tamil suffix on English ('beach-க்கு') on same actor (Gokul).",
    },
    {
        "id": "punct-onset-en",
        "slot": "6",
        "category": "punctuation_onset",
        "title": "Punctuation onset stress (What?!)",
        "language_code": "en-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "ishita",
        "latest_speaker": "aparna_en_companion",
        "same_voice_actor": False,
        "text": "What?!",
        "latest_reuse": {"evidence_file": "evidence_astra.json", "probe_id": "what"},
        "focus": "Astra Bug A1: latest TTS produced 1.37s sustained 'vvvv' buzz before 'What?'. Regression vs bulbul:v3?",
    },
    {
        "id": "gujarati-numerals-gu",
        "slot": "7",
        "category": "native_numerals",
        "title": "Native Gujarati numerals (૧૨,૪૫૦, ૨૦૨૬) + Arabic control (350)",
        "language_code": "gu-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "pooja",
        "latest_speaker": "pooja_gu_conversational",
        "same_voice_actor": True,
        "text": "તમારું બિલ ૧૨,૪૫૦ રૂપિયા છે, જે ૨૦૨૬ સુધીમાં ભરવાનું છે. ઉપરાંત 350 રૂપિયા ચાર્જ છે.",
        "entities": {
            "૧૨,૪૫૦": ["બાર હજાર ચારસો પચાસ", "બાર હજાર ચાર સો પચાસ"],
            "૨૦૨૬": ["બે હજાર છવ્વીસ", "વીસ છવ્વીસ"],
            "350": ["ત્રણસો પચાસ", "ત્રણ સો પચાસ", "સાડા ત્રણસો"],
        },
        "latest_reuse": {"evidence_file": "evidence_neon.json", "probe_id": "neon-num-gu"},
        "focus": "Neon Bug NEON-1: latest TTS read ૨૦૨૬ digit-by-digit ('બે શૂન્ય બે છ'). Does bulbul:v3 read it as a year?",
    },
    {
        "id": "long-form-hi",
        "slot": "8",
        "category": "long_form",
        "title": "Long-form Hindi paragraph (5 sentences, 4 emotions, final [LAUGH])",
        "language_code": "hi-IN",
        "asr_mode": "verbatim",
        "baseline_speaker": "shubh",
        "latest_speaker": "shubh_hi_stories_mixed",
        "same_voice_actor": True,
        "text": (
            "<happy> जब मेरी दादी अस्सी साल की हुईं, तो उन्होंने तैरना सीखने का फैसला किया। "
            "<fear> पूरा परिवार घबरा गया, और मेरे चाचा रस्सी लेकर तालाब के किनारे खड़े हो गए। "
            "<whisper> दादी ने मुझे बताया कि वह एक महीने से चुपचाप अभ्यास कर रही थीं। "
            "<excited> फिर वह पानी में कूदीं, पूरा तालाब पार किया, और चाचा से पूछा कि रस्सी "
            "उन्हें तो नहीं चाहिए। सब लोग हंस पड़े। [LAUGH]"
        ),
        "latest_reuse": {"evidence_file": "evidence_day2.json", "probe_id": "long-hi"},
        "focus": "Long-form Hindi stability, latency, dead-air gaps, and tag handling on same actor (Shubh).",
    },
]

# ---------------------------------------------------------------------------
# Benchmark 2: Real Voice Agent Turns (English + Hindi)
# ---------------------------------------------------------------------------

BENCH2_TURNS: list[dict[str, Any]] = [
    {
        "id": "va-en-support-1",
        "persona": "Support Agent",
        "language_code": "en-IN",
        "latest_speaker": "aparna_en_companion",
        "baseline_speaker": "ishita",
        "llm_latency_ms_ref": 400,
        "text_tagged": (
            "<happy> I have checked your account. Your UPI refund of ₹12,450 is confirmed "
            "and will reach your bank by 28/12/2026 at 6:00 PM IST."
        ),
        "text_plain": (
            "I have checked your account. Your UPI refund of ₹12,450 is confirmed "
            "and will reach your bank by 28/12/2026 at 6:00 PM IST."
        ),
    },
    {
        "id": "va-en-support-2",
        "persona": "Support Agent (follow-up)",
        "language_code": "en-IN",
        "latest_speaker": "aparna_en_companion",
        "baseline_speaker": "ishita",
        "llm_latency_ms_ref": 330,
        "text_tagged": (
            "<whisper> Just to be sure, please never share your OTP with anyone. "
            "<happy> You will get an SMS confirmation within ten minutes."
        ),
        "text_plain": (
            "Just to be sure, please never share your OTP with anyone. "
            "You will get an SMS confirmation within ten minutes."
        ),
    },
    {
        "id": "va-hi-storyteller",
        "persona": "Storyteller (Hindi)",
        "language_code": "hi-IN",
        "latest_speaker": "shubh_hi_stories_dramatic",
        "baseline_speaker": "shubh",
        "llm_latency_ms_ref": 310,
        "text_tagged": (
            "<fear> आधी रात को हवेली का पुराना दरवाज़ा धीरे से खुला। [SIGH] "
            "<whisper> अंधेरे में किसी के कदमों की आवाज़ आ रही थी, और दिया अचानक बुझ गया।"
        ),
        "text_plain": (
            "आधी रात को हवेली का पुराना दरवाज़ा धीरे से खुला। "
            "अंधेरे में किसी के कदमों की आवाज़ आ रही थी, और दिया अचानक बुझ गया।"
        ),
    },
    {
        "id": "va-hi-hinglish",
        "persona": "Hinglish Coach",
        "language_code": "hi-IN",
        "latest_speaker": "ishita_enhi_companion",
        "baseline_speaker": "ishita",
        "llm_latency_ms_ref": 280,
        "text_tagged": (
            "<happy> Tension मत लो यार, तुम्हारा interview बहुत अच्छा जाएगा! [LAUGH] "
            "बस confidence रखो और salary range पहले से ready रखना।"
        ),
        "text_plain": (
            "Tension मत लो यार, तुम्हारा interview बहुत अच्छा जाएगा! "
            "बस confidence रखो और salary range पहले से ready रखना।"
        ),
    },
]

# ---------------------------------------------------------------------------
# Settings & NDA Scrubbing
# ---------------------------------------------------------------------------


def load_settings(env_path: Path | None = None) -> config.Settings:
    candidates = [p for p in (env_path, config.ENV_FILE, MAIN_REPO_DIR / ".env.local") if p]
    for path in candidates:
        if path.is_file():
            values = dotenv_values(path)
            return config.Settings(
                api_key=(values.get("SARVAM_API_KEY") or "").strip(),
                tts_model=(values.get("SARVAM_TTS_MODEL") or "").strip(),
                agent_key=(values.get("SARVAM_VOICE_AGENT_API_KEY") or "").strip(),
                agent_org=(values.get("SARVAM_VOICE_AGENT_ORG_ID") or "").strip(),
                agent_workspace=(values.get("SARVAM_VOICE_AGENT_WORKSPACE_ID") or "").strip(),
                agent_app=(values.get("SARVAM_VOICE_AGENT_APP_ID") or "").strip(),
            )
    return config.get_settings()


_UNRELEASED_BULBUL_RE = re.compile(r"\bbulbul\s*[:_\-\s]*v[4-9](?:[a-z0-9_\-\.]*)", re.I)
_PRO_MODE_RE = re.compile(r"\s+for\s+pro\s+mode\b", re.I)


def scrub_text(text: str, settings: config.Settings) -> str:
    """Scrub API keys, settings.tts_model, Sarvam links, and any unreleased mode/model hints."""
    cleaned = settings.scrub(text)
    cleaned = _UNRELEASED_BULBUL_RE.sub(config.PUBLIC_MODEL_NAME, cleaned)
    cleaned = _PRO_MODE_RE.sub("", cleaned)
    return cleaned


def scrub_obj(obj: Any, settings: config.Settings) -> Any:
    if isinstance(obj, str):
        return scrub_text(obj, settings)
    if isinstance(obj, list):
        return [scrub_obj(item, settings) for item in obj]
    if isinstance(obj, dict):
        return {k: scrub_obj(v, settings) for k, v in obj.items()}
    return obj


# ---------------------------------------------------------------------------
# Budget Ledger & Checkpointing
# ---------------------------------------------------------------------------


class Ledger:
    """Tracks every live upstream attempt and enforces MAX_LIVE_CALLS."""

    def __init__(self, settings: config.Settings, max_calls: int = MAX_LIVE_CALLS):
        self.settings = settings
        self.max_calls = max_calls
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        LOCAL_CLIPS_DIR.mkdir(parents=True, exist_ok=True)
        self.path = CACHE_DIR / "_ledger.json"
        if self.path.exists():
            self.data = json.loads(self.path.read_text())
        else:
            self.data = {"live_calls": 0, "billed_calls": 0, "events": []}

    def _save(self) -> None:
        self.path.write_text(
            json.dumps(scrub_obj(self.data, self.settings), ensure_ascii=False, indent=2) + "\n"
        )

    def can_spend(self, n: int = 1) -> bool:
        return self.data["billed_calls"] + n <= self.max_calls

    def assert_budget(self, n: int = 1) -> None:
        if not self.can_spend(n):
            raise SystemExit(
                f"Budget guard hit: {self.data['billed_calls']}/{self.max_calls} billed calls used."
            )

    def record(self, key: str, endpoint: str, status: int | None, billed: bool) -> None:
        self.data["live_calls"] += 1
        if billed:
            self.data["billed_calls"] += 1
        self.data["events"].append(
            {
                "key": key,
                "endpoint": endpoint,
                "status": status,
                "billed": billed,
                "ts": datetime.datetime.now(datetime.UTC).isoformat(),
            }
        )
        self._save()


def load_ckpt(name: str) -> dict | None:
    p = CACHE_DIR / f"{name}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text())


def save_ckpt(name: str, payload: dict, settings: config.Settings) -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cleaned = scrub_obj(payload, settings)
    (CACHE_DIR / f"{name}.json").write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n")
    return cleaned


def resolve_clip_bytes(clip_id: str) -> bytes | None:
    for root in (LOCAL_CLIPS_DIR, MAIN_CLIPS_DIR):
        p = root / f"{clip_id}.wav"
        if p.is_file():
            return p.read_bytes()
    return None


def ensure_local_clip(clip_id: str) -> Path | None:
    dst = LOCAL_CLIPS_DIR / f"{clip_id}.wav"
    if dst.is_file():
        return dst
    src = MAIN_CLIPS_DIR / f"{clip_id}.wav"
    if src.is_file():
        LOCAL_CLIPS_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return dst
    return None


# ---------------------------------------------------------------------------
# Pure-Python DSP Signal Audit (RMS, Clipping, Leading Buzz, Dead-Air Gaps)
# ---------------------------------------------------------------------------


def _dbfs(linear: float) -> float:
    if linear <= 1e-12:
        return -120.0
    return round(20.0 * math.log10(linear), 2)


def audit_wav(
    wav: bytes,
    *,
    first_word_start_ms: int | None = None,
    silence_dbfs: float = -45.0,
    gap_threshold_ms: int = 600,
    frame_ms: int = 10,
) -> dict[str, Any]:
    """Full PCM16 acoustic & DSP audit: RMS, peak/clipping, dead-air gaps, and leading buzz."""
    with wave.open(io.BytesIO(wav), "rb") as src:
        params = src.getparams()
        raw = src.readframes(params.nframes)

    if params.sampwidth != 2:
        raise ValueError(f"Unsupported sample width: {params.sampwidth}")

    samples = array.array("h", raw)
    if sys.byteorder == "big":
        samples.byteswap()

    n_channels = params.nchannels
    sample_rate = params.framerate
    n_frames = len(samples) // n_channels
    duration_ms = round((n_frames / sample_rate) * 1000) if sample_rate else 0

    scale = 32768.0
    clipped_samples = 0
    rail_hits = 0
    peak_abs = 0.0
    sum_sq = 0.0

    mono: list[float] = []
    if n_channels == 1:
        for s in samples:
            a = abs(s)
            x = a / scale
            if x >= 0.999:
                clipped_samples += 1
            if a >= 32767:
                rail_hits += 1
            if x > peak_abs:
                peak_abs = x
            sum_sq += x * x
            mono.append(s / scale)
    else:
        for i in range(0, len(samples), n_channels):
            ch_sum = 0.0
            for c in range(n_channels):
                s = samples[i + c]
                a = abs(s)
                x = a / scale
                if x >= 0.999:
                    clipped_samples += 1
                if a >= 32767:
                    rail_hits += 1
                if x > peak_abs:
                    peak_abs = x
                sum_sq += x * x
                ch_sum += s / scale
            mono.append(ch_sum / n_channels)

    total_samples = len(samples)
    rms = math.sqrt(sum_sq / total_samples) if total_samples else 0.0
    rms_dbfs = _dbfs(rms)
    peak_dbfs = _dbfs(peak_abs)

    frame_len = max(1, int(sample_rate * frame_ms / 1000))
    frame_dbfs_vals: list[float] = []
    for start in range(0, len(mono), frame_len):
        chunk = mono[start : start + frame_len]
        if not chunk:
            continue
        f_rms = math.sqrt(sum(v * v for v in chunk) / len(chunk))
        frame_dbfs_vals.append(_dbfs(f_rms))

    silent_flags = [db < silence_dbfs for db in frame_dbfs_vals]
    n_f = len(silent_flags)
    first_active = next((i for i, sil in enumerate(silent_flags) if not sil), None)
    last_active = next((i for i in range(n_f - 1, -1, -1) if not silent_flags[i]), None)

    max_zero_samples = 0
    cur_zero = 0
    for s in samples:
        if s == 0:
            cur_zero += 1
            if cur_zero > max_zero_samples:
                max_zero_samples = cur_zero
        else:
            cur_zero = 0
    max_exact_zero_run_ms = (
        round((max_zero_samples / (sample_rate * n_channels)) * 1000) if sample_rate else 0
    )

    def _idx_ms(idx: int) -> int:
        return round((idx * frame_len / sample_rate) * 1000) if sample_rate else 0

    if first_active is None or last_active is None:
        leading_silence_ms = duration_ms
        trailing_silence_ms = duration_ms
        mid_gaps: list[dict[str, int]] = []
        max_mid_gap_ms = 0
        active_ratio = 0.0
    else:
        leading_silence_ms = _idx_ms(first_active)
        trailing_silence_ms = max(0, duration_ms - _idx_ms(last_active + 1))
        mid_gaps = []
        max_mid_gap_ms = 0
        run_start: int | None = None
        for idx in range(first_active, last_active + 1):
            if silent_flags[idx]:
                if run_start is None:
                    run_start = idx
            else:
                if run_start is not None:
                    start_ms = _idx_ms(run_start)
                    end_ms = _idx_ms(idx)
                    g_ms = end_ms - start_ms
                    if g_ms > max_mid_gap_ms:
                        max_mid_gap_ms = g_ms
                    if g_ms > gap_threshold_ms:
                        mid_gaps.append({"start_ms": start_ms, "end_ms": end_ms, "duration_ms": g_ms})
                    run_start = None
        active_frames = sum(1 for sil in silent_flags if not sil)
        active_ratio = round(active_frames / n_f, 4) if n_f else 0.0

    # Leading buzz / sustained non-speech onset detection (Astra A1 metric):
    # When first_word_start_ms is known from ASR word alignment, measure the RMS and active
    # duration in [leading_silence_ms, first_word_start_ms). Sustained active audio (>300ms
    # and >= -35 dBFS) before the first recognized word flags a leading onset buzz.
    pre_word_rms_dbfs: float | None = None
    pre_word_active_ms: int | None = None
    leading_buzz_detected = False
    if first_word_start_ms is not None and first_word_start_ms > 0 and sample_rate:
        end_sample = min(len(mono), int((first_word_start_ms / 1000.0) * sample_rate))
        if end_sample > 0:
            seg = mono[:end_sample]
            pre_rms = math.sqrt(sum(v * v for v in seg) / len(seg))
            pre_word_rms_dbfs = _dbfs(pre_rms)
            pre_frames = frame_dbfs_vals[: max(1, end_sample // frame_len)]
            active_pre = sum(1 for db in pre_frames if db >= -40.0)
            pre_word_active_ms = active_pre * frame_ms
            if pre_word_active_ms >= 300 and pre_word_rms_dbfs >= -35.0:
                leading_buzz_detected = True

    return {
        "duration_ms": duration_ms,
        "sample_rate_hz": sample_rate,
        "nchannels": n_channels,
        "rms_dbfs": rms_dbfs,
        "peak_dbfs": peak_dbfs,
        "peak_linear": round(peak_abs, 6),
        "clipped_samples": clipped_samples,
        "rail_hits": rail_hits,
        "clipped_pct": round((clipped_samples / total_samples) * 100.0, 4) if total_samples else 0.0,
        "leading_silence_ms": leading_silence_ms,
        "trailing_silence_ms": trailing_silence_ms,
        "max_mid_gap_ms": max_mid_gap_ms,
        "max_exact_zero_run_ms": max_exact_zero_run_ms,
        "dead_air_gaps": mid_gaps,
        "dead_air_gap_count": len(mid_gaps),
        "active_speech_ratio": active_ratio,
        "first_word_start_ms": first_word_start_ms,
        "pre_word_rms_dbfs": pre_word_rms_dbfs,
        "pre_word_active_ms": pre_word_active_ms,
        "leading_buzz_detected": leading_buzz_detected,
    }


# ---------------------------------------------------------------------------
# Low-level HTTP / Stream / WebSocket Call Helpers
# ---------------------------------------------------------------------------


def _extract_error(response: httpx.Response) -> tuple[str | None, str]:
    rid = response.headers.get("x-request-id")
    try:
        data = response.json()
    except Exception:
        return rid, response.text[:400]
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            rid = rid or err.get("request_id") or data.get("request_id")
            msg = str(err.get("message") or data)
        else:
            rid = rid or data.get("request_id")
            msg = str(data.get("detail") or data.get("message") or data)
    else:
        msg = str(data)
    return rid, msg[:400]


async def call_rest_tts(
    *,
    ckpt_name: str,
    model: str,
    model_label: str,
    text: str,
    language_code: str,
    speaker: str,
    settings: config.Settings,
    ledger: Ledger,
    save_audio: bool = True,
) -> dict[str, Any]:
    cached = load_ckpt(ckpt_name)
    if cached is not None:
        return cached

    ledger.assert_budget(1)
    payload = {
        "text": text,
        "language_code": language_code,
        "speaker": speaker,
        "model": model,
        "output_audio_codec": "wav",
    }
    async with httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT_S) as client:
        started = time.perf_counter()
        response = await client.post(
            f"{SARVAM_BASE_URL}/text-to-speech",
            json=payload,
            headers={"api-subscription-key": settings.api_key},
        )
        latency_ms = round((time.perf_counter() - started) * 1000)

    billed = response.is_success
    ledger.record(ckpt_name, "POST /text-to-speech", response.status_code, billed)

    result: dict[str, Any] = {
        "ckpt": ckpt_name,
        "model_label": model_label,
        "language_code": language_code,
        "speaker": speaker,
        "raw_text": text,
        "status_code": response.status_code,
        "tts_latency_ms": latency_ms,
        "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
    }

    if response.is_success:
        data = response.json()
        wav = audio_mod.join_wavs([base64.b64decode(p) for p in data.get("audios") or []])
        clip_id = uuid.uuid4().hex
        if save_audio and wav:
            (LOCAL_CLIPS_DIR / f"{clip_id}.wav").write_bytes(wav)
        result.update(
            id=clip_id,
            request_id=data.get("request_id") or response.headers.get("x-request-id"),
            warnings=data.get("warnings") or [],
            audio_bytes=len(wav),
        )
    else:
        rid, err_msg = _extract_error(response)
        result.update(request_id=rid, error=err_msg, warnings=[])

    saved = save_ckpt(ckpt_name, result, settings)
    print(
        f"[REST TTS] {ckpt_name} ({model_label}) -> HTTP {saved['status_code']} in {latency_ms} ms"
        + (f" clip={saved.get('id')}" if saved.get("id") else f" err={saved.get('error', '')[:120]}"),
        flush=True,
    )
    return saved


async def call_http_stream_tts(
    *,
    ckpt_name: str,
    model: str,
    model_label: str,
    text: str,
    language_code: str,
    speaker: str,
    settings: config.Settings,
    ledger: Ledger,
    codec: str = "wav",
    save_audio: bool = True,
) -> dict[str, Any]:
    """Stream via POST /text-to-speech/stream and measure TTFB (first byte + first audio frame)."""
    cached = load_ckpt(ckpt_name)
    if cached is not None:
        return cached

    ledger.assert_budget(1)
    payload = {
        "text": text,
        "language_code": language_code,
        "speaker": speaker,
        "model": model,
        "output_audio_codec": codec,
    }
    chunk_times_ms: list[int] = []
    chunk_sizes: list[int] = []
    buf = bytearray()
    headers_ms: int | None = None
    first_byte_ms: int | None = None
    first_audio_frame_ms: int | None = None
    status_code = 0
    resp_headers: dict[str, str] = {}
    err_msg: str | None = None
    request_id: str | None = None
    warnings_hdr: list[str] = []

    async with httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT_S) as client:
        started = time.perf_counter()
        async with client.stream(
            "POST",
            f"{SARVAM_BASE_URL}/text-to-speech/stream",
            json=payload,
            headers={"api-subscription-key": settings.api_key},
        ) as response:
            headers_ms = round((time.perf_counter() - started) * 1000)
            status_code = response.status_code
            resp_headers = {k.lower(): v for k, v in response.headers.items()}
            request_id = resp_headers.get("x-request-id")
            if "x-tts-warnings" in resp_headers:
                try:
                    parsed_w = json.loads(resp_headers["x-tts-warnings"])
                    warnings_hdr = parsed_w if isinstance(parsed_w, list) else [str(parsed_w)]
                except Exception:
                    warnings_hdr = [resp_headers["x-tts-warnings"]]

            if response.is_success:
                async for chunk in response.aiter_bytes():
                    if not chunk:
                        continue
                    now_ms = round((time.perf_counter() - started) * 1000)
                    if first_byte_ms is None:
                        first_byte_ms = now_ms
                    buf.extend(chunk)
                    chunk_times_ms.append(now_ms)
                    chunk_sizes.append(len(chunk))
                    # For WAV, the first 44 bytes are the RIFF header; require actual PCM bytes.
                    min_playable = 45 if codec == "wav" else 1
                    if first_audio_frame_ms is None and len(buf) >= min_playable:
                        first_audio_frame_ms = now_ms
            else:
                await response.aread()
                rid, err_msg = _extract_error(response)
                request_id = request_id or rid
        total_ms = round((time.perf_counter() - started) * 1000)

    billed = 200 <= status_code < 300
    ledger.record(ckpt_name, "POST /text-to-speech/stream", status_code, billed)

    result: dict[str, Any] = {
        "ckpt": ckpt_name,
        "transport": "http_stream",
        "model_label": model_label,
        "language_code": language_code,
        "speaker": speaker,
        "codec": codec,
        "raw_text": text,
        "status_code": status_code,
        "request_id": request_id,
        "warnings": warnings_hdr,
        "headers_ms": headers_ms,
        "ttfb_ms": first_byte_ms,
        "first_playable_audio_ms": first_audio_frame_ms,
        "total_stream_ms": total_ms,
        "chunk_count": len(chunk_sizes),
        "total_bytes": len(buf),
        "first_5_chunk_ms": chunk_times_ms[:5],
        "first_5_chunk_bytes": chunk_sizes[:5],
        "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
    }
    if err_msg:
        result["error"] = err_msg

    if billed and buf and save_audio:
        clip_id = uuid.uuid4().hex
        ext = "wav" if codec == "wav" else codec
        raw_bytes = bytes(buf)
        # Streaming WAV responses carry 0xFFFFFFFF placeholder chunk sizes in the 44-byte header.
        # Patch RIFF & data sizes when persisting to disk so every audio player reads the clip cleanly.
        if codec == "wav" and len(raw_bytes) >= 44 and raw_bytes[:4] == b"RIFF" and raw_bytes[36:40] == b"data":
            patched = bytearray(raw_bytes)
            patched[4:8] = struct.pack("<I", len(patched) - 8)
            patched[40:44] = struct.pack("<I", len(patched) - 44)
            raw_bytes = bytes(patched)
        (LOCAL_CLIPS_DIR / f"{clip_id}.{ext}").write_bytes(raw_bytes)
        result["id"] = clip_id
        if codec == "wav" and raw_bytes[:4] == b"RIFF":
            result["audio_duration_ms"] = audit_wav(raw_bytes)["duration_ms"]

    saved = save_ckpt(ckpt_name, result, settings)
    print(
        f"[HTTP STREAM] {ckpt_name} ({model_label}) -> HTTP {status_code} "
        f"TTFB={first_byte_ms}ms playable={first_audio_frame_ms}ms total={total_ms}ms "
        f"chunks={len(chunk_sizes)} bytes={len(buf)}"
        + (f" err={saved.get('error', '')[:120]}" if err_msg else ""),
        flush=True,
    )
    return saved


async def call_ws_stream_tts(
    *,
    ckpt_name: str,
    model: str,
    model_label: str,
    text: str,
    language_code: str,
    speaker: str,
    settings: config.Settings,
    ledger: Ledger,
    codec: str = "wav",
    save_audio: bool = True,
) -> dict[str, Any]:
    """Stream via wss://api.sarvam.ai/text-to-speech/ws using the official sarvamai SDK."""
    cached = load_ckpt(ckpt_name)
    if cached is not None:
        return cached

    ledger.assert_budget(1)
    client = AsyncSarvamAI(api_subscription_key=settings.api_key)
    chunk_times_ms: list[int] = []
    chunk_sizes: list[int] = []
    audio_parts: list[bytes] = []
    connect_ms: int | None = None
    ttfb_from_connect_ms: int | None = None
    ttfb_from_send_ms: int | None = None
    total_from_connect_ms: int | None = None
    total_from_send_ms: int | None = None
    status_code = 200
    request_id: str | None = None
    error_msg: str | None = None
    completion_received = False

    started_connect = time.perf_counter()
    try:
        async with client.text_to_speech_streaming.connect(
            model=model,
            send_completion_event="true",
        ) as ws:
            connect_ms = round((time.perf_counter() - started_connect) * 1000)
            await ws.configure(
                target_language_code=language_code,
                speaker=speaker,
                output_audio_codec=codec,
                speech_sample_rate=22050,
            )
            started_send = time.perf_counter()
            await ws.convert(text)
            await ws.flush()

            async with asyncio.timeout(config.UPSTREAM_TIMEOUT_S):
                async for msg in ws:
                    mtype = getattr(msg, "type", None)
                    if mtype == "audio":
                        now_connect = round((time.perf_counter() - started_connect) * 1000)
                        now_send = round((time.perf_counter() - started_send) * 1000)
                        raw = base64.b64decode(msg.data.audio)
                        request_id = request_id or getattr(msg.data, "request_id", None)
                        if ttfb_from_connect_ms is None:
                            ttfb_from_connect_ms = now_connect
                            ttfb_from_send_ms = now_send
                        chunk_times_ms.append(now_send)
                        chunk_sizes.append(len(raw))
                        audio_parts.append(raw)
                    elif mtype == "event":
                        ev = getattr(msg.data, "event_type", None)
                        if ev == "final":
                            completion_received = True
                            total_from_connect_ms = round(
                                (time.perf_counter() - started_connect) * 1000
                            )
                            total_from_send_ms = round((time.perf_counter() - started_send) * 1000)
                            break
                    elif mtype == "error":
                        status_code = getattr(msg.data, "code", 400) or 400
                        error_msg = str(getattr(msg.data, "message", msg))
                        break
    except ApiError as exc:
        status_code = exc.status_code or 400
        error_msg = str(exc.body or exc)
        # The SDK wraps websockets' InvalidStatus without `from None`; inspect __context__
        # for the server's actual response body and x-request-id header.
        orig = exc.__context__ or exc.__cause__
        resp = getattr(orig, "response", None) if orig is not None else None
        if resp is not None:
            status_code = getattr(resp, "status_code", status_code)
            hdrs = {k.lower(): v for k, v in (getattr(resp, "headers", None) or {}).items()}
            request_id = hdrs.get("x-request-id") or request_id
            raw_body = getattr(resp, "body", b"")
            if raw_body:
                decoded = (
                    raw_body.decode("utf-8", errors="replace")
                    if isinstance(raw_body, bytes)
                    else str(raw_body)
                )
                error_msg = decoded[:400]
    except Exception as exc:
        status_code = getattr(exc, "status_code", None) or 502
        resp = getattr(exc, "response", None)
        if resp is not None:
            status_code = getattr(resp, "status_code", status_code)
            hdrs = getattr(resp, "headers", {}) or {}
            request_id = hdrs.get("x-request-id") or request_id
            body = getattr(resp, "body", b"")
            if isinstance(body, bytes):
                error_msg = body.decode("utf-8", errors="replace")[:400]
            else:
                error_msg = str(body)[:400]
        if not error_msg:
            error_msg = f"{type(exc).__name__}: {exc}"[:400]

    billed = status_code == 200 and len(audio_parts) > 0
    ledger.record(ckpt_name, "WSS /text-to-speech/ws", status_code, billed)

    result: dict[str, Any] = {
        "ckpt": ckpt_name,
        "transport": "websocket",
        "model_label": model_label,
        "language_code": language_code,
        "speaker": speaker,
        "codec": codec,
        "raw_text": text,
        "status_code": status_code,
        "request_id": request_id,
        "connect_ms": connect_ms,
        "ttfb_ms": ttfb_from_send_ms,
        "ttfb_including_handshake_ms": ttfb_from_connect_ms,
        "total_stream_ms": total_from_send_ms,
        "total_including_handshake_ms": total_from_connect_ms,
        "completion_received": completion_received,
        "chunk_count": len(chunk_sizes),
        "total_bytes": sum(chunk_sizes),
        "first_5_chunk_ms": chunk_times_ms[:5],
        "first_5_chunk_bytes": chunk_sizes[:5],
        "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
    }
    if error_msg:
        result["error"] = error_msg

    if billed and save_audio:
        clip_id = uuid.uuid4().hex
        try:
            joined = audio_mod.join_wavs(audio_parts) if codec == "wav" else b"".join(audio_parts)
        except Exception:
            joined = b"".join(audio_parts)
        ext = "wav" if codec == "wav" else codec
        (LOCAL_CLIPS_DIR / f"{clip_id}.{ext}").write_bytes(joined)
        result["id"] = clip_id
        if codec == "wav" and joined[:4] == b"RIFF":
            result["audio_duration_ms"] = audit_wav(joined)["duration_ms"]

    saved = save_ckpt(ckpt_name, result, settings)
    print(
        f"[WS STREAM] {ckpt_name} ({model_label}) -> status={status_code} "
        f"connect={connect_ms}ms TTFB(send)={ttfb_from_send_ms}ms "
        f"TTFB(total)={ttfb_from_connect_ms}ms total(send)={total_from_send_ms}ms "
        f"chunks={len(chunk_sizes)}"
        + (f" err={saved.get('error', '')[:120]}" if error_msg else ""),
        flush=True,
    )
    return saved


async def call_saaras_asr(
    *,
    ckpt_name: str,
    wav: bytes,
    language_code: str,
    mode: str,
    settings: config.Settings,
    ledger: Ledger,
    word_timestamps: bool = False,
    spans: list[list[Any]] | None = None,
) -> dict[str, Any]:
    cached = load_ckpt(ckpt_name)
    if cached is not None:
        return cached

    parts = audio_mod.split_for_asr(wav)
    ledger.assert_budget(len(parts))

    texts: list[str] = []
    all_words: list[dict[str, Any]] = []
    request_ids: list[str | None] = []
    total_latency_ms = 0
    offset_s = 0.0

    async with httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT_S) as http:
        client = AsyncSarvamAI(api_subscription_key=settings.api_key, httpx_client=http)
        for idx, part in enumerate(parts):
            started = time.perf_counter()
            kwargs: dict[str, Any] = {
                "file": ("clip.wav", part, "audio/wav"),
                "model": config.ASR_MODEL,
                "mode": mode,
                "language_code": language_code,
                "request_options": REQUEST_OPTIONS,
            }
            if word_timestamps:
                kwargs["timestamp_granularity"] = "word"
            try:
                resp = await client.speech_to_text.transcribe(**kwargs)
                elapsed = round((time.perf_counter() - started) * 1000)
                ledger.record(f"{ckpt_name}[{idx}]", "POST /speech-to-text", 200, True)
                total_latency_ms += elapsed
                texts.append((resp.transcript or "").strip())
                request_ids.append(resp.request_id)
                if word_timestamps and getattr(resp, "words", None):
                    for w in resp.words:
                        wd = w.model_dump()
                        if wd.get("start") is not None:
                            wd["start"] = round(wd["start"] + offset_s, 4)
                        if wd.get("end") is not None:
                            wd["end"] = round(wd["end"] + offset_s, 4)
                        all_words.append(wd)
            except ApiError as exc:
                ledger.record(f"{ckpt_name}[{idx}]", "POST /speech-to-text", exc.status_code, False)
                raise SystemExit(
                    f"Saaras failed for {ckpt_name}: HTTP {exc.status_code} "
                    f"{scrub_text(str(exc.body), settings)[:200]}"
                ) from None

            with wave.open(io.BytesIO(part), "rb") as src:
                offset_s += src.getnframes() / src.getframerate()

    result = {
        "ckpt": ckpt_name,
        "language_code": language_code,
        "mode": mode,
        "parts": len(parts),
        "spans": spans,
        "transcript": " ".join(t for t in texts if t),
        "words": all_words,
        "asr_latency_ms": total_latency_ms,
        "request_ids": request_ids,
        "request_id": request_ids[0] if request_ids else None,
        "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
    }
    saved = save_ckpt(ckpt_name, result, settings)
    print(
        f"[SAARAS] {ckpt_name} ({language_code}/{mode}, {len(parts)}p) -> {total_latency_ms}ms "
        f"heard={saved['transcript'][:100]!r}",
        flush=True,
    )
    return saved


def build_spaced_batch(clips: list[tuple[str, bytes]]) -> tuple[bytes, list[list[Any]]]:
    """Join short same-language WAVs with 300ms silence spacers and return (joined_wav, spans)."""
    parts: list[bytes] = []
    spans: list[list[Any]] = []
    offset_frames = 0
    rate: int | None = None
    for name, wav in clips:
        params, frames = audio_mod._read(wav)
        if rate is None:
            rate = params.framerate
        elif rate != params.framerate:
            raise ValueError(f"Mismatched sample rates in batch: {rate} vs {params.framerate}")
        if params.sampwidth != 2 or params.nchannels != 1:
            raise ValueError("Expected mono 16-bit WAV")
        if parts:
            gap = int(rate * 0.30)
            parts.append(audio_mod.pcm_wav(bytes(2 * gap), rate))
            offset_frames += gap
        parts.append(wav)
        n_frames = len(frames) // 2
        spans.append([name, round(offset_frames / rate, 4), round((offset_frames + n_frames) / rate, 4)])
        offset_frames += n_frames
    if rate is None or offset_frames > 28.5 * rate:
        raise ValueError(f"Batch duration exceeds 28.5s ({offset_frames / (rate or 1):.2f}s)")
    return audio_mod.join_wavs(parts), spans


def split_batched_transcript(batch_ckpt: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Attribute timed words from a spaced batch back to each clip using word midpoint."""
    spans = batch_ckpt["spans"]
    words = batch_ckpt.get("words") or []
    out: dict[str, dict[str, Any]] = {
        name: {"words": [], "first_word_start_ms": None, "asr_latency_ms": batch_ckpt["asr_latency_ms"],
               "request_id": batch_ckpt["request_id"]}
        for name, _, _ in spans
    }
    for w in words:
        s, e = w.get("start"), w.get("end")
        if s is None or e is None:
            continue
        mid = 0.5 * (s + e)
        token = (w.get("text") or w.get("word") or "").strip()
        for name, span_start, span_end in spans:
            if span_start - 0.12 <= mid <= span_end + 0.12:
                if token:
                    out[name]["words"].append(token)
                rel_ms = max(0, round((s - span_start) * 1000))
                if out[name]["first_word_start_ms"] is None:
                    out[name]["first_word_start_ms"] = rel_ms
                break
    for name in out:
        out[name]["transcript"] = " ".join(out[name]["words"]).strip()
    return out


# ---------------------------------------------------------------------------
# Phases
# ---------------------------------------------------------------------------


async def run_probe(settings: config.Settings, ledger: Ledger) -> None:
    """Check public model availability and streaming support on settings.tts_model."""
    print("=== PHASE: PROBE ===", flush=True)

    # 1. Check whether legacy `bulbul:v2` still works on this key (expect 400/422 -> 0 credits).
    await call_rest_tts(
        ckpt_name="probe_bulbul_v2",
        model="bulbul:v2",
        model_label="bulbul:v2",
        text="Hello.",
        language_code="en-IN",
        speaker="anushka",
        settings=settings,
        ledger=ledger,
        save_audio=False,
    )

    # 2. Check WebSocket streaming on settings.tts_model (SDK states unavailable -> expect 4xx, 0 credits).
    turn1 = BENCH2_TURNS[0]
    await call_ws_stream_tts(
        ckpt_name="probe_ws_latest",
        model=settings.tts_model,
        model_label=config.PUBLIC_MODEL_NAME,
        text=turn1["text_tagged"],
        language_code=turn1["language_code"],
        speaker=turn1["latest_speaker"],
        settings=settings,
        ledger=ledger,
        codec="wav",
        save_audio=False,
    )

    # 3. Check HTTP chunked streaming (POST /text-to-speech/stream) on settings.tts_model using Turn 1.
    #    If HTTP 200, this directly serves as Turn 1 of Benchmark 2 (zero wasted calls!).
    await call_http_stream_tts(
        ckpt_name="bench2_latest_stream_va-en-support-1",
        model=settings.tts_model,
        model_label=config.PUBLIC_MODEL_NAME,
        text=turn1["text_tagged"],
        language_code=turn1["language_code"],
        speaker=turn1["latest_speaker"],
        settings=settings,
        ledger=ledger,
        codec="wav",
        save_audio=True,
    )
    print(
        f"Probe done. Ledger: {ledger.data['billed_calls']}/{ledger.max_calls} billed calls "
        f"({ledger.data['live_calls']} total attempts).",
        flush=True,
    )


async def run_bench1(settings: config.Settings, ledger: Ledger) -> None:
    """Run Benchmark 1: bulbul:v3 vs settings.tts_model across all 8 scenarios (9 rows)."""
    print("=== PHASE: BENCHMARK 1 (bulbul:v3 vs Latest TTS) ===", flush=True)

    # Step 1: Synthesize all 9 rows on public baseline `bulbul:v3`, plus fresh latest on #3.
    v3_results: dict[str, dict[str, Any]] = {}
    latest_fresh_results: dict[str, dict[str, Any]] = {}

    for sc in BENCH1_SCENARIOS:
        sid = sc["id"]
        v3_results[sid] = await call_rest_tts(
            ckpt_name=f"b1_v3_{sid}",
            model=PUBLIC_BASELINE_MODEL,
            model_label=PUBLIC_BASELINE_MODEL,
            text=sc["text"],
            language_code=sc["language_code"],
            speaker=sc["baseline_speaker"],
            settings=settings,
            ledger=ledger,
            save_audio=True,
        )
        if sc["latest_reuse"] is None:
            latest_fresh_results[sid] = await call_rest_tts(
                ckpt_name=f"b1_latest_{sid}",
                model=settings.tts_model,
                model_label=config.PUBLIC_MODEL_NAME,
                text=sc["text"],
                language_code=sc["language_code"],
                speaker=sc["latest_speaker"],
                settings=settings,
                ledger=ledger,
                save_audio=True,
            )

    # Step 2: Transcribe new clips with Saaras v4 (efficiently batching short English clips with word timestamps!).
    # Batch English short clips: punct-onset-en FIRST (offset 0 -> exact onset timestamp!),
    # closing-tag-en (v3), unsupported-html-en (v3), unsupported-html-en (latest).
    en_short_items: list[tuple[str, bytes]] = []
    for key, rec in [
        ("v3_punct-onset-en", v3_results["punct-onset-en"]),
        ("v3_closing-tag-en", v3_results["closing-tag-en"]),
        ("v3_unsupported-html-en", v3_results["unsupported-html-en"]),
        ("latest_unsupported-html-en", latest_fresh_results["unsupported-html-en"]),
    ]:
        if rec.get("id"):
            wav = resolve_clip_bytes(rec["id"])
            if wav:
                en_short_items.append((key, wav))

    # Split into batches <= 27s just in case a leaky clip runs long.
    en_batches: list[list[tuple[str, bytes]]] = []
    cur_batch: list[tuple[str, bytes]] = []
    cur_dur = 0.0
    for key, wav in en_short_items:
        dur = audit_wav(wav)["duration_ms"] / 1000.0
        if cur_batch and cur_dur + 0.35 + dur > 27.0:
            en_batches.append(cur_batch)
            cur_batch = [(key, wav)]
            cur_dur = dur
        else:
            cur_batch.append((key, wav))
            cur_dur += (0.35 if cur_batch[:-1] else 0.0) + dur
    if cur_batch:
        en_batches.append(cur_batch)

    for b_idx, batch in enumerate(en_batches):
        joined_wav, spans = build_spaced_batch(batch)
        await call_saaras_asr(
            ckpt_name=f"b1_asr_en_batch_{b_idx}",
            wav=joined_wav,
            language_code="en-IN",
            mode="verbatim",
            settings=settings,
            ledger=ledger,
            word_timestamps=True,
            spans=spans,
        )

    # Individual Saaras calls for order-upi-en (clean spelling accuracy), Hindi, Tamil, Gujarati.
    individual_targets = [
        ("order-upi-en", "en-IN", "verbatim", False),
        ("expr-tags-hi", "hi-IN", "verbatim", False),
        ("codemix-hinglish", "hi-IN", "codemix", False),
        ("codemix-tanglish", "ta-IN", "codemix", False),
        ("gujarati-numerals-gu", "gu-IN", "verbatim", False),
        ("long-form-hi", "hi-IN", "verbatim", False),
    ]
    for sid, lang, mode, ts in individual_targets:
        rec = v3_results[sid]
        if rec.get("id"):
            wav = resolve_clip_bytes(rec["id"])
            if wav:
                await call_saaras_asr(
                    ckpt_name=f"b1_asr_v3_{sid}",
                    wav=wav,
                    language_code=lang,
                    mode=mode,
                    settings=settings,
                    ledger=ledger,
                    word_timestamps=ts,
                )

    print(
        f"Benchmark 1 done. Ledger: {ledger.data['billed_calls']}/{ledger.max_calls} billed calls "
        f"({ledger.data['live_calls']} total attempts).",
        flush=True,
    )


async def run_bench2(settings: config.Settings, ledger: Ledger) -> None:
    """Run Benchmark 2: Streaming TTS TTFB vs REST across real Voice Agent turns (EN + HI)."""
    print("=== PHASE: BENCHMARK 2 (Streaming TTFB vs REST) ===", flush=True)

    probe_latest_stream = load_ckpt("bench2_latest_stream_va-en-support-1")
    latest_http_stream_ok = bool(probe_latest_stream and probe_latest_stream.get("status_code") == 200)

    if latest_http_stream_ok:
        print(
            "Latest TTS supports POST /text-to-speech/stream! "
            "Benchmarking 3 Voice Agent turns (HTTP Stream vs REST) on Latest TTS + 1 bulbul:v3 WS check.",
            flush=True,
        )
        # Run 3 turns (EN Support 1, HI Storyteller, HI Hinglish Coach) on Latest TTS: HTTP Stream vs REST
        selected_turns = [BENCH2_TURNS[0], BENCH2_TURNS[2], BENCH2_TURNS[3]]
        # If we have >=2 spare calls, include Turn 2 (EN Support 2) too!
        if ledger.can_spend(7):
            selected_turns = BENCH2_TURNS[:4]
        for turn in selected_turns:
            tid = turn["id"]
            await call_http_stream_tts(
                ckpt_name=f"bench2_latest_stream_{tid}",
                model=settings.tts_model,
                model_label=config.PUBLIC_MODEL_NAME,
                text=turn["text_tagged"],
                language_code=turn["language_code"],
                speaker=turn["latest_speaker"],
                settings=settings,
                ledger=ledger,
                codec="wav",
                save_audio=True,
            )
            await call_rest_tts(
                ckpt_name=f"bench2_latest_rest_{tid}",
                model=settings.tts_model,
                model_label=config.PUBLIC_MODEL_NAME,
                text=turn["text_tagged"],
                language_code=turn["language_code"],
                speaker=turn["latest_speaker"],
                settings=settings,
                ledger=ledger,
                save_audio=True,
            )
        # Optional comparison point: 1 WebSocket stream call on bulbul:v3 if budget allows
        if ledger.can_spend(1):
            t0 = BENCH2_TURNS[0]
            await call_ws_stream_tts(
                ckpt_name=f"bench2_v3_ws_{t0['id']}",
                model=PUBLIC_BASELINE_MODEL,
                model_label=PUBLIC_BASELINE_MODEL,
                text=t0["text_plain"],
                language_code=t0["language_code"],
                speaker=t0["baseline_speaker"],
                settings=settings,
                ledger=ledger,
                codec="wav",
                save_audio=True,
            )
    else:
        print(
            "Latest TTS HTTP stream NOT enabled on this account! Documenting rejection and "
            "benchmarking bulbul:v3 (HTTP Stream + WebSocket vs REST) + Latest REST reference.",
            flush=True,
        )
        # Benchmark 3 turns (EN Support 1, HI Storyteller, HI Hinglish Coach) on bulbul:v3:
        # WebSocket + HTTP Stream + REST, constrained cleanly by remaining budget.
        selected_turns = [BENCH2_TURNS[0], BENCH2_TURNS[2], BENCH2_TURNS[3]]
        for turn in selected_turns:
            tid = turn["id"]
            if ledger.can_spend(1):
                await call_ws_stream_tts(
                    ckpt_name=f"bench2_v3_ws_{tid}",
                    model=PUBLIC_BASELINE_MODEL,
                    model_label=PUBLIC_BASELINE_MODEL,
                    text=turn["text_plain"],
                    language_code=turn["language_code"],
                    speaker=turn["baseline_speaker"],
                    settings=settings,
                    ledger=ledger,
                    codec="wav",
                    save_audio=True,
                )
            if ledger.can_spend(1):
                await call_http_stream_tts(
                    ckpt_name=f"bench2_v3_stream_{tid}",
                    model=PUBLIC_BASELINE_MODEL,
                    model_label=PUBLIC_BASELINE_MODEL,
                    text=turn["text_plain"],
                    language_code=turn["language_code"],
                    speaker=turn["baseline_speaker"],
                    settings=settings,
                    ledger=ledger,
                    codec="wav",
                    save_audio=True,
                )
        # Also measure bulbul:v3 REST on Turn 0 & Turn 2 if budget allows (or all 3!)
        for turn in selected_turns:
            tid = turn["id"]
            if ledger.can_spend(1):
                await call_rest_tts(
                    ckpt_name=f"bench2_v3_rest_{tid}",
                    model=PUBLIC_BASELINE_MODEL,
                    model_label=PUBLIC_BASELINE_MODEL,
                    text=turn["text_plain"],
                    language_code=turn["language_code"],
                    speaker=turn["baseline_speaker"],
                    settings=settings,
                    ledger=ledger,
                    save_audio=True,
                )

    print(
        f"Benchmark 2 done. Ledger: {ledger.data['billed_calls']}/{ledger.max_calls} billed calls "
        f"({ledger.data['live_calls']} total attempts).",
        flush=True,
    )


# ---------------------------------------------------------------------------
# Offline Export & Regression Scoring
# ---------------------------------------------------------------------------


def _load_existing_evidence(filename: str, probe_id: str) -> dict[str, Any]:
    path = BACKEND_DIR / "app" / filename
    rows = json.loads(path.read_text())
    for r in rows:
        if r.get("probe_id") == probe_id:
            return r
    raise KeyError(f"Probe {probe_id!r} not found in {filename}")


def _astra_what_onset_ms() -> int | None:
    p = MAIN_ASTRA_DIR / "asr-short.json"
    if not p.is_file():
        return 1371  # Documented in docs/STRESS_ASTRA.md (A1)
    data = json.loads(p.read_text())
    spans = {name: (s, e) for name, s, e in data["params"]["spans"]}
    if "what" not in spans:
        return 1371
    s0, e0 = spans["what"]
    for w in data.get("words") or []:
        if w.get("start") is not None and s0 - 0.05 <= w["start"] <= e0 + 0.05:
            return round((w["start"] - s0) * 1000)
    return 1371


def _score_side(
    *,
    scenario: dict[str, Any],
    rec: dict[str, Any],
    transcript: str,
    asr_latency_ms: int | None,
    asr_request_id: str | None,
    first_word_start_ms: int | None,
    reused_from: str | None,
) -> dict[str, Any]:
    raw_text = scenario["text"]
    spoken_ref = scenario.get("spoken")
    scores = store.score(raw_text, transcript, spoken_ref)

    entities = scenario.get("entities") or {}
    missed = metrics.missed_entities(entities, transcript) if entities else []

    # Check HTML/markup leaks explicitly too (e.g. <b>, </b>) — detect_leaked_tags covers <tags>
    # and [tags], so tag_leaks already catches <calm>, <b>, </b>, [/LAUGH], <happy>, etc.
    clip_id = rec.get("id")
    dsp = None
    if clip_id:
        ensure_local_clip(clip_id)
        wav = resolve_clip_bytes(clip_id)
        if wav:
            dsp = audit_wav(wav, first_word_start_ms=first_word_start_ms)

    return {
        "clip_id": clip_id,
        "clip_file": f"backend/data/clips/{clip_id}.wav" if clip_id else None,
        "speaker": rec.get("speaker"),
        "status_code": rec.get("status_code", 200),
        "tts_latency_ms": rec.get("tts_latency_ms"),
        "asr_latency_ms": asr_latency_ms,
        "request_id": rec.get("request_id"),
        "asr_request_id": asr_request_id,
        "warnings": rec.get("warnings") or [],
        "transcript": transcript,
        "wer": scores["wer"],
        "adjusted_wer": scores["adjusted_wer"],
        "cer": scores["cer"],
        "tag_leaks": scores["leaked_tags"],
        "tag_leak_count": len(scores["leaked_tags"]),
        "entities_checked": list(entities.keys()),
        "missed_entities": missed,
        "dsp": dsp,
        "reused_from": reused_from,
    }


def _classify_delta(sc: dict[str, Any], base: dict[str, Any], latest: dict[str, Any]) -> dict[str, Any]:
    """Compute an honest regression / improvement verdict for Sarvam engineers."""
    sid = sc["id"]
    b_leaks = base["tag_leak_count"]
    l_leaks = latest["tag_leak_count"]
    b_wer = base["adjusted_wer"]
    l_wer = latest["adjusted_wer"]
    b_missed = base["missed_entities"]
    l_missed = latest["missed_entities"]
    b_buzz = bool((base.get("dsp") or {}).get("leading_buzz_detected"))
    l_buzz = bool((latest.get("dsp") or {}).get("leading_buzz_detected"))
    b_lat = base["tts_latency_ms"] or 0
    l_lat = latest["tts_latency_ms"] or 0
    lat_delta_ms = l_lat - b_lat

    notes: list[str] = []
    if sid == "punct-onset-en":
        if l_buzz and not b_buzz:
            verdict = "regressed"
            notes.append(
                f"Latest TTS introduced a {(latest['dsp'] or {}).get('first_word_start_ms')}ms "
                f"sustained leading buzz before 'What?' (bulbul:v3 onset: "
                f"{(base['dsp'] or {}).get('first_word_start_ms')}ms, clean)."
            )
        elif l_buzz and b_buzz:
            verdict = "same_broken"
            notes.append("Both models exhibit leading onset buzz before 'What?'.")
        else:
            verdict = "same_pass"
            notes.append("Neither clip exhibited leading onset buzz.")
    elif b_leaks > l_leaks and l_leaks == 0 and not l_missed:
        verdict = "improved"
        notes.append(
            f"Latest TTS eliminated all {b_leaks} tag leak(s) that {PUBLIC_BASELINE_MODEL} spoke aloud "
            f"(adj WER {b_wer:.1%} -> {l_wer:.1%})."
        )
    elif l_leaks > 0 and b_leaks > 0:
        if l_leaks < b_leaks:
            verdict = "improved_partial"
            notes.append(
                f"Latest TTS reduced tag leaks ({b_leaks} -> {l_leaks}) and cut adj WER "
                f"({b_wer:.1%} -> {l_wer:.1%}), but still leaks {latest['tag_leaks']}."
            )
        else:
            verdict = "same_broken"
            notes.append(
                f"Unresolved in latest TTS: still leaks {latest['tag_leaks']} "
                f"(baseline leaked {base['tag_leaks']}; adj WER {b_wer:.1%} vs {l_wer:.1%})."
            )
    elif l_missed and not b_missed:
        verdict = "regressed"
        notes.append(
            f"Regression in latest TTS: missed entities {l_missed} whereas {PUBLIC_BASELINE_MODEL} got all right."
        )
    elif b_missed and not l_missed:
        verdict = "improved"
        notes.append(
            f"Latest TTS fixed entity handling: {PUBLIC_BASELINE_MODEL} missed {b_missed}, latest missed 0."
        )
    elif l_missed and b_missed:
        verdict = "same_broken"
        notes.append(
            f"Shared defect: both missed entities (baseline: {b_missed}; latest: {l_missed})."
        )
    elif b_wer - l_wer >= 0.05:
        verdict = "improved"
        notes.append(f"Adjusted WER improved from {b_wer:.1%} to {l_wer:.1%}.")
    elif l_wer - b_wer >= 0.05:
        verdict = "regressed"
        notes.append(f"Adjusted WER regressed from {b_wer:.1%} to {l_wer:.1%}.")
    else:
        verdict = "same_pass"
        notes.append(f"Both clean (adj WER baseline {b_wer:.1%} vs latest {l_wer:.1%}).")

    if b_lat and l_lat:
        ratio = round(l_lat / b_lat, 2)
        notes.append(f"TTS latency: {b_lat}ms ({PUBLIC_BASELINE_MODEL}) vs {l_lat}ms (latest, {ratio}x).")

    return {
        "verdict": verdict,
        "wer_delta": round(l_wer - b_wer, 4),
        "tag_leak_delta": l_leaks - b_leaks,
        "latency_delta_ms": lat_delta_ms,
        "latency_ratio": round(l_lat / b_lat, 2) if b_lat else None,
        "summary": " ".join(notes),
    }


def export_evidence(settings: config.Settings) -> dict[str, Any]:
    """Assemble backend/app/evidence_comparison.json offline from checkpoints and saved clips."""
    ledger = Ledger(settings)

    # Reconstruct English batched ASR attributions
    en_batched: dict[str, dict[str, Any]] = {}
    for b_idx in range(10):
        ck = load_ckpt(f"b1_asr_en_batch_{b_idx}")
        if ck is None:
            break
        en_batched.update(split_batched_transcript(ck))

    comparisons: list[dict[str, Any]] = []
    for sc in BENCH1_SCENARIOS:
        sid = sc["id"]
        v3_rec = load_ckpt(f"b1_v3_{sid}")
        if v3_rec is None:
            raise SystemExit(f"Missing baseline checkpoint b1_v3_{sid}; run --phase bench1 first.")

        # Resolve baseline ASR
        if f"v3_{sid}" in en_batched:
            b_asr = en_batched[f"v3_{sid}"]
            b_transcript = b_asr["transcript"]
            b_asr_ms = b_asr["asr_latency_ms"]
            b_asr_rid = b_asr["request_id"]
            b_onset = b_asr["first_word_start_ms"]
        else:
            b_asr_ck = load_ckpt(f"b1_asr_v3_{sid}")
            if b_asr_ck is None:
                raise SystemExit(f"Missing baseline ASR checkpoint b1_asr_v3_{sid}.")
            b_transcript = b_asr_ck["transcript"]
            b_asr_ms = b_asr_ck["asr_latency_ms"]
            b_asr_rid = b_asr_ck["request_id"]
            b_onset = None

        baseline_scored = _score_side(
            scenario=sc,
            rec=v3_rec,
            transcript=b_transcript,
            asr_latency_ms=b_asr_ms,
            asr_request_id=b_asr_rid,
            first_word_start_ms=b_onset,
            reused_from=None,
        )

        # Resolve latest TTS side
        if sc["latest_reuse"] is None:
            l_rec = load_ckpt(f"b1_latest_{sid}")
            if l_rec is None:
                raise SystemExit(f"Missing latest checkpoint b1_latest_{sid}.")
            l_asr = en_batched[f"latest_{sid}"]
            latest_scored = _score_side(
                scenario=sc,
                rec=l_rec,
                transcript=l_asr["transcript"],
                asr_latency_ms=l_asr["asr_latency_ms"],
                asr_request_id=l_asr["request_id"],
                first_word_start_ms=l_asr["first_word_start_ms"],
                reused_from=None,
            )
        else:
            ev_file = sc["latest_reuse"]["evidence_file"]
            ev_pid = sc["latest_reuse"]["probe_id"]
            ev = _load_existing_evidence(ev_file, ev_pid)
            # Use verbatim_transcript when asr_mode == verbatim and verbatim_transcript is set
            if sc["asr_mode"] == "verbatim" and ev.get("verbatim_transcript"):
                l_transcript = ev["verbatim_transcript"]
            else:
                l_transcript = ev["asr_transcript"]
            l_onset = _astra_what_onset_ms() if sid == "punct-onset-en" else None
            latest_scored = _score_side(
                scenario=sc,
                rec=ev,
                transcript=l_transcript,
                asr_latency_ms=ev.get("asr_latency_ms"),
                asr_request_id=ev.get("asr_request_id"),
                first_word_start_ms=l_onset,
                reused_from=f"{ev_file}:{ev_pid}",
            )

        delta = _classify_delta(sc, baseline_scored, latest_scored)
        comparisons.append(
            {
                "id": sid,
                "slot": sc["slot"],
                "category": sc["category"],
                "title": sc["title"],
                "language_code": sc["language_code"],
                "asr_mode": sc["asr_mode"],
                "same_voice_actor": sc["same_voice_actor"],
                "text": sc["text"],
                "focus": sc["focus"],
                "baseline": baseline_scored,
                "latest": latest_scored,
                "delta": delta,
            }
        )

    # Aggregate Benchmark 1 summary stats
    b_wers = [c["baseline"]["adjusted_wer"] for c in comparisons]
    l_wers = [c["latest"]["adjusted_wer"] for c in comparisons]
    b_lats = [c["baseline"]["tts_latency_ms"] for c in comparisons if c["baseline"]["tts_latency_ms"]]
    l_lats = [c["latest"]["tts_latency_ms"] for c in comparisons if c["latest"]["tts_latency_ms"]]
    verdict_counts: dict[str, int] = {}
    for c in comparisons:
        v = c["delta"]["verdict"]
        verdict_counts[v] = verdict_counts.get(v, 0) + 1

    # Assemble Capability Discovery + Benchmark 2 (Streaming TTFB vs REST)
    probe_v2 = load_ckpt("probe_bulbul_v2")
    probe_ws_latest = load_ckpt("probe_ws_latest")
    probe_stream_latest = load_ckpt("bench2_latest_stream_va-en-support-1")

    streaming_turns: list[dict[str, Any]] = []
    for turn in BENCH2_TURNS:
        tid = turn["id"]
        l_stream = load_ckpt(f"bench2_latest_stream_{tid}")
        l_rest = load_ckpt(f"bench2_latest_rest_{tid}")
        v3_stream = load_ckpt(f"bench2_v3_stream_{tid}")
        v3_ws = load_ckpt(f"bench2_v3_ws_{tid}")
        v3_rest = load_ckpt(f"bench2_v3_rest_{tid}")
        if not any((l_stream, l_rest, v3_stream, v3_ws, v3_rest)):
            continue

        llm_ms = turn["llm_latency_ms_ref"]
        entry: dict[str, Any] = {
            "id": tid,
            "persona": turn["persona"],
            "language_code": turn["language_code"],
            "chars_tagged": len(turn["text_tagged"]),
            "chars_plain": len(turn["text_plain"]),
            "llm_latency_ms_ref": llm_ms,
            "text_tagged": turn["text_tagged"],
            "text_plain": turn["text_plain"],
            "transports": {},
        }

        for label, ck in (
            ("latest_http_stream", l_stream),
            ("latest_rest", l_rest),
            ("baseline_http_stream", v3_stream),
            ("baseline_ws_stream", v3_ws),
            ("baseline_rest", v3_rest),
        ):
            if ck is None:
                continue
            item: dict[str, Any] = {
                "status_code": ck.get("status_code"),
                "model_label": ck.get("model_label"),
                "speaker": ck.get("speaker"),
                "request_id": ck.get("request_id"),
                "clip_id": ck.get("id"),
                "clip_file": f"backend/data/clips/{ck['id']}.wav" if ck.get("id") else None,
            }
            if "error" in ck:
                item["error"] = ck["error"]
            if label.endswith("_rest"):
                tts_ms = ck.get("tts_latency_ms")
                item["tts_latency_ms"] = tts_ms
                item["caller_wait_ms"] = (llm_ms + tts_ms) if tts_ms is not None else None
                item["tts_share_of_wait_pct"] = (
                    round((tts_ms / (llm_ms + tts_ms)) * 100, 1) if tts_ms else None
                )
            else:
                ttfb = ck.get("first_playable_audio_ms") or ck.get("ttfb_ms")
                item["ttfb_first_byte_ms"] = ck.get("ttfb_ms")
                item["ttfb_playable_ms"] = ttfb
                item["total_stream_ms"] = ck.get("total_stream_ms")
                item["connect_ms"] = ck.get("connect_ms")
                item["ttfb_including_handshake_ms"] = ck.get("ttfb_including_handshake_ms")
                item["chunk_count"] = ck.get("chunk_count")
                item["total_bytes"] = ck.get("total_bytes")
                item["audio_duration_ms"] = ck.get("audio_duration_ms")
                item["warnings"] = ck.get("warnings") or []
                if ttfb is not None:
                    item["caller_wait_ms"] = llm_ms + ttfb
                    item["tts_share_of_wait_pct"] = round((ttfb / (llm_ms + ttfb)) * 100, 1)
            entry["transports"][label] = item

        # Compute direct savings when paired stream + REST exist for the same model
        for prefix, s_key, r_key in (
            ("latest_http_vs_rest", "latest_http_stream", "latest_rest"),
            ("baseline_http_vs_rest", "baseline_http_stream", "baseline_rest"),
            ("baseline_ws_vs_rest", "baseline_ws_stream", "baseline_rest"),
        ):
            st = entry["transports"].get(s_key)
            rt = entry["transports"].get(r_key)
            if (
                st
                and rt
                and st.get("status_code") == 200
                and rt.get("status_code") == 200
                and st.get("ttfb_playable_ms") is not None
                and rt.get("tts_latency_ms") is not None
            ):
                tts_saved_ms = rt["tts_latency_ms"] - st["ttfb_playable_ms"]
                wait_rest = rt["caller_wait_ms"]
                wait_stream = st["caller_wait_ms"]
                entry.setdefault("savings", {})[prefix] = {
                    "tts_saved_ms": tts_saved_ms,
                    "tts_reduction_pct": round((tts_saved_ms / rt["tts_latency_ms"]) * 100, 1),
                    "caller_wait_rest_ms": wait_rest,
                    "caller_wait_stream_ms": wait_stream,
                    "caller_wait_saved_ms": wait_rest - wait_stream,
                    "caller_wait_reduction_pct": round(((wait_rest - wait_stream) / wait_rest) * 100, 1),
                }
        streaming_turns.append(entry)

    # Aggregate Benchmark 2 summary stats across paired Latest TTS HTTP Stream vs REST turns
    paired_latest = [
        t for t in streaming_turns if "latest_http_vs_rest" in (t.get("savings") or {})
    ]
    b2_summary: dict[str, Any] = {
        "paired_latest_turn_count": len(paired_latest),
        "reference_voice_agent_llm_avg_ms": FINDINGS_VA_AVG_LLM_MS,
    }
    if paired_latest:
        rest_ms_list = [t["transports"]["latest_rest"]["tts_latency_ms"] for t in paired_latest]
        fb_ms_list = [t["transports"]["latest_http_stream"]["ttfb_first_byte_ms"] for t in paired_latest]
        play_ms_list = [t["transports"]["latest_http_stream"]["ttfb_playable_ms"] for t in paired_latest]
        tot_ms_list = [t["transports"]["latest_http_stream"]["total_stream_ms"] for t in paired_latest]
        cw_rest_list = [t["savings"]["latest_http_vs_rest"]["caller_wait_rest_ms"] for t in paired_latest]
        cw_stream_list = [t["savings"]["latest_http_vs_rest"]["caller_wait_stream_ms"] for t in paired_latest]
        avg_rest = round(statistics.mean(rest_ms_list))
        avg_fb = round(statistics.mean(fb_ms_list))
        avg_play = round(statistics.mean(play_ms_list))
        avg_tot = round(statistics.mean(tot_ms_list))
        avg_cw_rest = round(statistics.mean(cw_rest_list))
        avg_cw_stream = round(statistics.mean(cw_stream_list))
        b2_summary.update(
            {
                "latest_rest_avg_ms": avg_rest,
                "latest_stream_avg_first_byte_ms": avg_fb,
                "latest_stream_avg_playable_ttfb_ms": avg_play,
                "latest_stream_avg_total_ms": avg_tot,
                "avg_tts_wait_saved_ms": avg_rest - avg_play,
                "avg_tts_wait_reduction_pct": round(((avg_rest - avg_play) / avg_rest) * 100, 1),
                "avg_caller_wait_rest_ms": avg_cw_rest,
                "avg_caller_wait_stream_ms": avg_cw_stream,
                "avg_caller_wait_saved_ms": avg_cw_rest - avg_cw_stream,
                "avg_caller_wait_reduction_pct": round(
                    ((avg_cw_rest - avg_cw_stream) / avg_cw_rest) * 100, 1
                ),
                "avg_tts_share_rest_pct": round((avg_rest / avg_cw_rest) * 100, 1),
                "avg_tts_share_stream_pct": round((avg_play / avg_cw_stream) * 100, 1),
            }
        )

    v3_http_tested = any("baseline_http_stream" in t["transports"] for t in streaming_turns)
    v3_ws_tested = any("baseline_ws_stream" in t["transports"] for t in streaming_turns)

    # DSP aggregate summary for Benchmark 1
    b_clipped_clips = sum(
        1 for c in comparisons if ((c["baseline"].get("dsp") or {}).get("clipped_samples") or 0) > 0
    )
    l_clipped_clips = sum(
        1 for c in comparisons if ((c["latest"].get("dsp") or {}).get("clipped_samples") or 0) > 0
    )
    b_dead_air_clips = sum(
        1 for c in comparisons if ((c["baseline"].get("dsp") or {}).get("dead_air_gap_count") or 0) > 0
    )
    l_dead_air_clips = sum(
        1 for c in comparisons if ((c["latest"].get("dsp") or {}).get("dead_air_gap_count") or 0) > 0
    )

    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.datetime.now(datetime.UTC).isoformat(),
        "models": {
            "public_baseline": PUBLIC_BASELINE_MODEL,
            "latest_tts": config.PUBLIC_MODEL_NAME,
            "asr": config.ASR_MODEL,
        },
        "capability_discovery": {
            "bulbul_v2": {
                "status_code": probe_v2.get("status_code") if probe_v2 else None,
                "supported": bool(probe_v2 and probe_v2.get("status_code") == 200),
                "request_id": probe_v2.get("request_id") if probe_v2 else None,
                "error": probe_v2.get("error") if probe_v2 else None,
            },
            "bulbul_v3": {
                "rest_supported": True,
                "http_stream_supported": (
                    any(
                        t["transports"].get("baseline_http_stream", {}).get("status_code") == 200
                        for t in streaming_turns
                    )
                    if v3_http_tested
                    else None
                ),
                "ws_stream_supported": (
                    any(
                        t["transports"].get("baseline_ws_stream", {}).get("status_code") == 200
                        for t in streaming_turns
                    )
                    if v3_ws_tested
                    else None
                ),
            },
            "latest_tts": {
                "rest_supported": True,
                "http_stream_status_code": probe_stream_latest.get("status_code")
                if probe_stream_latest
                else None,
                "http_stream_supported": bool(
                    probe_stream_latest and probe_stream_latest.get("status_code") == 200
                ),
                "http_stream_request_id": probe_stream_latest.get("request_id")
                if probe_stream_latest
                else None,
                "http_stream_error": probe_stream_latest.get("error")
                if probe_stream_latest
                else None,
                "ws_stream_status_code": probe_ws_latest.get("status_code")
                if probe_ws_latest
                else None,
                "ws_stream_supported": bool(
                    probe_ws_latest and probe_ws_latest.get("status_code") == 200
                ),
                "ws_stream_request_id": probe_ws_latest.get("request_id")
                if probe_ws_latest
                else None,
                "ws_stream_error": probe_ws_latest.get("error") if probe_ws_latest else None,
            },
        },
        "api_call_accounting": {
            "budget_max": ledger.max_calls,
            "billed_calls": ledger.data["billed_calls"],
            "total_attempts": ledger.data["live_calls"],
            "reused_latest_clips": sum(1 for sc in BENCH1_SCENARIOS if sc["latest_reuse"] is not None),
        },
        "benchmark1_summary": {
            "scenario_count": len(comparisons),
            "baseline_avg_adjusted_wer": round(statistics.mean(b_wers), 4) if b_wers else None,
            "latest_avg_adjusted_wer": round(statistics.mean(l_wers), 4) if l_wers else None,
            "baseline_total_tag_leaks": sum(c["baseline"]["tag_leak_count"] for c in comparisons),
            "latest_total_tag_leaks": sum(c["latest"]["tag_leak_count"] for c in comparisons),
            "baseline_avg_tts_latency_ms": round(statistics.mean(b_lats)) if b_lats else None,
            "latest_avg_tts_latency_ms": round(statistics.mean(l_lats)) if l_lats else None,
            "baseline_clipped_clips": b_clipped_clips,
            "latest_clipped_clips": l_clipped_clips,
            "baseline_dead_air_clips": b_dead_air_clips,
            "latest_dead_air_clips": l_dead_air_clips,
            "verdict_counts": verdict_counts,
        },
        "benchmark1_comparisons": comparisons,
        "benchmark2_streaming": {
            "summary": b2_summary,
            "turns": streaming_turns,
        },
    }

    cleaned = scrub_obj(payload, settings)
    EVIDENCE_OUT_PATH.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {EVIDENCE_OUT_PATH} ({len(comparisons)} comparisons, {len(streaming_turns)} streaming turns).")
    return cleaned


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--phase",
        choices=("probe", "bench1", "bench2", "export", "all"),
        default="export",
    )
    parser.add_argument("--env", type=Path, default=None, help="Optional path to .env.local")
    args = parser.parse_args()

    settings = load_settings(args.env)
    if args.phase != "export" and not settings.live_configured:
        raise SystemExit("Missing SARVAM_API_KEY or SARVAM_TTS_MODEL in .env.local.")

    ledger = Ledger(settings)
    if args.phase == "probe":
        asyncio.run(run_probe(settings, ledger))
    elif args.phase == "bench1":
        asyncio.run(run_bench1(settings, ledger))
    elif args.phase == "bench2":
        asyncio.run(run_bench2(settings, ledger))
    elif args.phase == "export":
        export_evidence(settings)
    elif args.phase == "all":
        asyncio.run(run_probe(settings, ledger))
        asyncio.run(run_bench1(settings, ledger))
        asyncio.run(run_bench2(settings, ledger))
        export_evidence(settings)


if __name__ == "__main__":
    main()
