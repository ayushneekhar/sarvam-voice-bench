"""Neon Multilingual Non-Devanagari, Native Numerals & Cross-Product Pipeline Stress Suite.

Usage:
    .venv/bin/python scripts/stress_neon_multilingual.py [--phase all|synth|cross] [--save]

Covers four stress categories against Sarvam's live Bulbul + Saaras + Dictate + Prism stack:
1. Non-Devanagari Expressive Tag Stress (ml, ta, te, kn, bn, od, pa, gu)
2. Native-Script Numerals vs Arabic Numerals (Devanagari, Bengali, Gujarati, Tamil)
3. Saaras vs Dictate vs Prism Disagreement Hunt (4-5 tricky clips)
4. Acoustic & DSP Signal Audit (RMS dBFS, peak dBFS, clipping, silences, mid-clip dead-air)

Never prints or persists secrets or unreleased model IDs.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import datetime
import io
import json
import math
import shutil
import sys
import uuid
import wave
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
MAIN_REPO_DIR = Path("/home/ayushlive/code/sarvam-voice-bench")
EVIDENCE_NEON_PATH = BACKEND_DIR / "app" / "evidence_neon.json"

sys.path.insert(0, str(BACKEND_DIR))

from app import audio as audio_mod  # noqa: E402
from app import config, metrics, sarvam, store  # noqa: E402

# ---------------------------------------------------------------------------
# Probe Definitions
# ---------------------------------------------------------------------------

CAT1_PROBES: list[dict] = [
    {
        "id": "neon-expr-ml",
        "category": "non_devanagari_expressive",
        "title": "Malayalam · Expressive tags on English fallback voice",
        "language_code": "ml-IN",
        "speaker": "aparna_en_companion",
        "text": (
            "<excited> നമ്മുടെ ടീം മത്സരം ജയിച്ചു! [LAUGH] "
            "<whisper> പക്ഷേ സമ്മാനത്തിന്റെ കാര്യം ഇപ്പോൾ ആരോടും പറയരുത്. [SIGH] "
            "<sad> കഴിഞ്ഞ വർഷം നമ്മൾ തോറ്റത് ഓർക്കുമ്പോൾ സങ്കടം വരുന്നു."
        ),
    },
    {
        "id": "neon-expr-ta",
        "category": "non_devanagari_expressive",
        "title": "Tamil · Expressive tags (5 tags)",
        "language_code": "ta-IN",
        "speaker": "gokul_ta_narration",
        "text": (
            "<excited> நம் ஊரில் இன்று பெரிய திருவிழா நடக்கிறது! [LAUGH] "
            "<whisper> ஆனால் இரவு நிகழ்ச்சி பற்றி யாருக்கும் தெரியாது. [SIGH] "
            "<sad> என் தங்கை இந்த முறை ஊருக்கு வரவில்லை."
        ),
    },
    {
        "id": "neon-expr-te",
        "category": "non_devanagari_expressive",
        "title": "Telugu · Expressive tags (5 tags)",
        "language_code": "te-IN",
        "speaker": "kavitha_te_conversation",
        "text": (
            "<excited> మనకు కొత్త ఇల్లు దొరికింది! [LAUGH] "
            "<whisper> కానీ తాళం ఎక్కడ పెట్టానో ఎవరికీ చెప్పకు. [SIGH] "
            "<sad> పాత ఇంటిని వదిలి వెళ్ళాలంటే బాధగా ఉంది."
        ),
    },
    {
        "id": "neon-expr-kn",
        "category": "non_devanagari_expressive",
        "title": "Kannada · Expressive tags (5 tags)",
        "language_code": "kn-IN",
        "speaker": "chaitra_kn_conversation",
        "text": (
            "<excited> ನಾಳೆ ನಾವು ಮೈಸೂರಿಗೆ ಪ್ರವಾಸ ಹೋಗುತ್ತಿದ್ದೇವೆ! [LAUGH] "
            "<whisper> ಆದರೆ ಈ ವಿಷಯ ಇನ್ನೂ ಅಪ್ಪನಿಗೆ ಗೊತ್ತಿಲ್ಲ. [SIGH] "
            "<sad> ಮಳೆ ಬಂದರೆ ಎಲ್ಲಾ ಯೋಜನೆ ಹಾಳಾಗುತ್ತದೆ."
        ),
    },
    {
        "id": "neon-expr-bn",
        "category": "non_devanagari_expressive",
        "title": "Bengali · Expressive tags (5 tags)",
        "language_code": "bn-IN",
        "speaker": "roopa_bn_conversational",
        "text": (
            "<excited> আমরা অবশেষে ট্রেনের টিকিট পেয়ে গেছি! [LAUGH] "
            "<whisper> কিন্তু দার্জিলিং যাওয়ার কথাটা এখন গোপন রাখো। [SIGH] "
            "<sad> ঠাকুমা এবার আমাদের সঙ্গে যেতে পারবেন না।"
        ),
    },
    {
        "id": "neon-expr-od",
        "category": "non_devanagari_expressive",
        "title": "Odia · Expressive tags on English fallback voice",
        "language_code": "od-IN",
        "speaker": "aparna_en_companion",
        "text": (
            "<excited> ଆଜି ଆମ ବିଦ୍ୟାଳୟରେ ବାର୍ଷିକ ଉତ୍ସବ ଅଛି! [LAUGH] "
            "<whisper> କିନ୍ତୁ ନାଟକର ଶେଷ ଦୃଶ୍ୟ କାହାକୁ କୁହ ନାହିଁ। [SIGH] "
            "<sad> ମୋର ପ୍ରିୟ ସାଙ୍ଗ ଆଜି ଆସି ପାରିଲା ନାହିଁ।"
        ),
    },
    {
        "id": "neon-expr-pa",
        "category": "non_devanagari_expressive",
        "title": "Punjabi · Expressive tags (5 tags)",
        "language_code": "pa-IN",
        "speaker": "harpreet_pa_narration",
        "text": (
            "<excited> ਅੱਜ ਸਾਡੀ ਟੀਮ ਨੇ ਫਾਈਨਲ ਮੈਚ ਜਿੱਤ ਲਿਆ! [LAUGH] "
            "<whisper> ਪਰ ਪਾਰਟੀ ਦੀ ਗੱਲ ਅਜੇ ਕਿਸੇ ਨੂੰ ਨਾ ਦੱਸਿਓ। [SIGH] "
            "<sad> ਕਾਸ਼ ਮੇਰੇ ਦਾਦਾ ਜੀ ਅੱਜ ਇਹ ਦੇਖ ਸਕਦੇ।"
        ),
    },
    {
        "id": "neon-expr-gu",
        "category": "non_devanagari_expressive",
        "title": "Gujarati · Expressive tags (5 tags)",
        "language_code": "gu-IN",
        "speaker": "pooja_gu_conversational",
        "text": (
            "<excited> આપણે આખરે નવી ગાડી ખરીદી લીધી! [LAUGH] "
            "<whisper> પણ ચાવી ક્યાં મૂકી છે તે કોઈને કહેતા નહીં. [SIGH] "
            "<sad> જૂની ગાડી વેચતા મને ખૂબ દુઃખ થયું."
        ),
    },
]

CAT2_PROBES: list[dict] = [
    {
        "id": "neon-num-hi",
        "category": "native_numerals",
        "title": "Devanagari numerals (१२,४५० + २०२६) vs Arabic control (350)",
        "language_code": "hi-IN",
        "speaker": "shubh_hi_stories_mixed",
        "text": "आपका बिल १२,४५० रुपये है, जो २०२६ तक जमा करना है। इसके अलावा 350 रुपये शुल्क है।",
        "entities": {
            "१२,४५०": ["बारह हजार चार सौ पचास"],
            "२०२६": ["दो हजार छब्बीस", "बीस छब्बीस"],
            "350": ["तीन सौ पचास"],
        },
    },
    {
        "id": "neon-num-bn",
        "category": "native_numerals",
        "title": "Bengali numerals (১২,৪৫০ + ২০২৬) vs Arabic control (350)",
        "language_code": "bn-IN",
        "speaker": "roopa_bn_conversational",
        "text": "আপনার বিল ১২,৪৫০ টাকা, যা ২০২৬ সালের মধ্যে দিতে হবে। এছাড়া 350 টাকা চার্জ আছে।",
        "entities": {
            "১২,৪৫০": ["বারো হাজার চারশো পঞ্চাশ", "বারো হাজার চার শত পঞ্চাশ", "বার হাজার চারশ পঞ্চাশ"],
            "২০২৬": ["দুই হাজার ছাব্বিশ", "দুহাজার ছাব্বিশ", "কুড়ি ছাব্বিশ"],
            "350": ["তিনশো পঞ্চাশ", "তিন শত পঞ্চাশ", "সাড়ে তিনশো"],
        },
    },
    {
        "id": "neon-num-gu",
        "category": "native_numerals",
        "title": "Gujarati numerals (૧૨,૪૫૦ + ૨૦૨૬) vs Arabic control (350)",
        "language_code": "gu-IN",
        "speaker": "pooja_gu_conversational",
        "text": "તમારું બિલ ૧૨,૪૫૦ રૂપિયા છે, જે ૨૦૨૬ સુધીમાં ભરવાનું છે. ઉપરાંત 350 રૂપિયા ચાર્જ છે.",
        "entities": {
            "૧૨,૪૫૦": ["બાર હજાર ચારસો પચાસ", "બાર હજાર ચાર સો પચાસ"],
            "૨૦૨૬": ["બે હજાર છવ્વીસ", "વીસ છવ્વીસ"],
            "350": ["ત્રણસો પચાસ", "ત્રણ સો પચાસ", "સાડા ત્રણસો"],
        },
    },
    {
        "id": "neon-num-ta",
        "category": "native_numerals",
        "title": "Tamil numerals (௧௨௩ + ௧௨,௪௫௦) vs Arabic control (350)",
        "language_code": "ta-IN",
        "speaker": "gokul_ta_narration",
        "text": "உங்கள் டோக்கன் எண் ௧௨௩ மற்றும் கட்டணம் ௧௨,௪௫௦ ரூபாய். கூடுதல் கட்டணம் 350 ரூபாய்.",
        "entities": {
            "௧௨௩": [
                "நூற்று இருபத்தி மூன்று",
                "நூற்று இருபத்து மூன்று",
                "நூற்றி இருபத்து மூன்று",
                "நூற்றி இருபத்தி மூன்று",
                "ஒன்று இரண்டு மூன்று",
            ],
            "௧௨,௪௫௦": ["பன்னிரண்டாயிரத்து நானூற்று ஐம்பது", "பன்னிரண்டு ஆயிரத்து நானூற்று ஐம்பது"],
            "350": ["முன்னூற்று ஐம்பது", "முந்நூற்று ஐம்பது"],
        },
    },
]

# Day 2 saved code-switched clip (reused with zero TTS/Saaras cost for Cat 3).
DAY2_CODEMIX_CLIP = {
    "probe_id": "mix-hinglish",
    "id": "62027f55efaf4faf9dbcbcfa9c5d4ac2",
    "category": "cross_product_disagreement",
    "title": "Hinglish · Skip the standup (Day 2 clip reused for Dictate+Prism)",
    "language_code": "hi-IN",
    "speaker": "ishita_enhi_companion",
    "raw_text": (
        "<happy> कल का standup skip कर दो, client ने deadline extend कर दी है। [LAUGH] "
        "<whisper> Manager को मत बताना।"
    ),
    "asr_transcript": (
        "कल का stand-up skip कर दो, client ने deadline extend कर दी है। Manager को मत बताना।"
    ),
    "verbatim_transcript": (
        "कल का स्टैंड अप स्किप कर दो क्लाइंट ने डेडलाइन एक्सटेंड कर दी है मैनेजर को मत बताना।"
    ),
    "tts_latency_ms": 1243,
    "asr_latency_ms": 428,
    "warnings": [],
    "request_id": "20261226_24ecfbae-a774-4e2d-a2ee-3b99a407eb04",
    "created_at": "2026-12-26T04:10:26.683329+00:00",
}


# ---------------------------------------------------------------------------
# Settings loader (read-only fallback to main repo .env.local; never prints)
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


# ---------------------------------------------------------------------------
# Category 4: Pure-Python Acoustic & DSP Signal Audit
# ---------------------------------------------------------------------------


def _dbfs(linear: float) -> float:
    if linear <= 1e-12:
        return -120.0
    return round(20.0 * math.log10(linear), 2)


def audit_wav(
    wav: bytes,
    silence_dbfs: float = -45.0,
    gap_threshold_ms: int = 600,
    frame_ms: int = 10,
) -> dict:
    """Compute RMS/peak dBFS, clipping, leading/trailing silence, and mid-clip dead-air gaps."""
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

    # Downmix to mono float [-1.0, 1.0] if needed, while checking per-sample clipping on raw PCM.
    scale = 32768.0
    clipped_samples = 0
    full_scale_clipped = 0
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
                full_scale_clipped += 1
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
                    full_scale_clipped += 1
                if x > peak_abs:
                    peak_abs = x
                sum_sq += x * x
                ch_sum += s / scale
            mono.append(ch_sum / n_channels)

    total_samples = len(samples)
    rms = math.sqrt(sum_sq / total_samples) if total_samples else 0.0
    rms_dbfs = _dbfs(rms)
    peak_dbfs = _dbfs(peak_abs)

    # Frame-level RMS envelope (10ms frames) for silence & dead-air detection.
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

    # Track longest contiguous bit-exact digital zero run (sample == 0).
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
        leading_ms = duration_ms
        trailing_ms = duration_ms
        mid_gaps: list[dict] = []
        max_mid_gap_ms = 0
        active_ratio = 0.0
    else:
        leading_ms = _idx_ms(first_active)
        trailing_ms = max(0, duration_ms - _idx_ms(last_active + 1))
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
                        mid_gaps.append(
                            {
                                "start_ms": start_ms,
                                "end_ms": end_ms,
                                "duration_ms": g_ms,
                            }
                        )
                    run_start = None
        active_frames = sum(1 for sil in silent_flags if not sil)
        active_ratio = round(active_frames / n_f, 4) if n_f else 0.0

    sorted_db = sorted(frame_dbfs_vals) if frame_dbfs_vals else [-120.0]

    def _pct(p: float) -> float:
        idx = min(len(sorted_db) - 1, max(0, int(len(sorted_db) * p)))
        return sorted_db[idx]

    return {
        "duration_ms": duration_ms,
        "sample_rate_hz": sample_rate,
        "nchannels": n_channels,
        "rms_dbfs": rms_dbfs,
        "peak_dbfs": peak_dbfs,
        "clipped_samples": clipped_samples,
        "full_scale_clipped_samples": full_scale_clipped,
        "clipped_pct": round((clipped_samples / total_samples) * 100.0, 4) if total_samples else 0.0,
        "silence_threshold_dbfs": silence_dbfs,
        "leading_silence_ms": leading_ms,
        "trailing_silence_ms": trailing_ms,
        "max_mid_gap_ms": max_mid_gap_ms,
        "max_exact_zero_run_ms": max_exact_zero_run_ms,
        "dead_air_gaps": mid_gaps,
        "dead_air_gap_count": len(mid_gaps),
        "active_speech_ratio": active_ratio,
        "frame_dbfs_p10": _pct(0.10),
        "frame_dbfs_p50": _pct(0.50),
        "frame_dbfs_p90": _pct(0.90),
    }


# ---------------------------------------------------------------------------
# Live Probe Runners
# ---------------------------------------------------------------------------


async def run_tts_asr_probe(case: dict, settings: config.Settings, api_counter: dict) -> dict:
    """Synthesize with Bulbul, transcribe with Saaras (verbatim), and run DSP audit."""
    clip_id = uuid.uuid4().hex
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    expected = metrics.strip_tags(case["text"])

    try:
        speech = await sarvam.synthesize(
            case["text"], case["language_code"], case["speaker"], settings
        )
        api_counter["tts"] += 1
    except sarvam.SarvamError as err:
        return {
            "probe_id": case["id"],
            "category": case["category"],
            "title": case["title"],
            "id": clip_id,
            "created_at": created_at,
            "language_code": case["language_code"],
            "speaker": case["speaker"],
            "raw_text": case["text"],
            "asr_transcript": "",
            "tts_latency_ms": 0,
            "asr_latency_ms": 0,
            "warnings": [],
            "request_id": None,
            "verbatim_transcript": "",
            "error": settings.scrub(f"TTS HTTP {err.status_code}: {err.message}"),
            "scores": None,
            "acoustic": None,
            "cross_product": None,
        }

    store.save_clip(clip_id, speech.audio)
    acoustic = audit_wav(speech.audio)

    asr_error = None
    asr_text = ""
    asr_latency_ms = 0
    asr_request_id = None
    try:
        transcript = await sarvam.transcribe(
            speech.audio, expected, case["language_code"], settings, mode="verbatim"
        )
        api_counter["saaras"] += 1
        asr_text = settings.scrub(transcript.text)
        asr_latency_ms = transcript.latency_ms
        asr_request_id = transcript.request_id
    except sarvam.SarvamError as err:
        asr_error = settings.scrub(f"Saaras HTTP {err.status_code}: {err.message}")

    scores = store.score(case["text"], asr_text)
    missed = metrics.missed_entities(case.get("entities", {}), asr_text)
    if case.get("entities"):
        scores["entities_checked"] = list(case["entities"])
        scores["missed_entities"] = missed

    return {
        "probe_id": case["id"],
        "category": case["category"],
        "title": case["title"],
        "id": clip_id,
        "created_at": created_at,
        "language_code": case["language_code"],
        "speaker": case["speaker"],
        "raw_text": case["text"],
        "asr_transcript": asr_text,
        "tts_latency_ms": speech.latency_ms,
        "asr_latency_ms": asr_latency_ms,
        "warnings": speech.warnings,
        "request_id": speech.request_id,
        "verbatim_transcript": asr_text,
        "asr_request_id": asr_request_id,
        "asr_mode": "verbatim",
        "error": asr_error,
        "scores": scores,
        "acoustic": acoustic,
        "cross_product": None,
    }


async def run_cross_product_check(
    row: dict, wav_bytes: bytes, settings: config.Settings, api_counter: dict
) -> dict:
    """Run Dictate + Sarvam Prism on an already-synthesized & Saaras-transcribed WAV."""
    expected = metrics.strip_tags(row["raw_text"])
    saaras_text = row["asr_transcript"]
    lang = row["language_code"]

    parts = audio_mod.split_for_asr(wav_bytes)
    dictate_error = None
    dictation = None
    try:
        dictation = await sarvam.dictate(parts, "wav", "audio/wav", lang, settings)
        api_counter["dictate"] += 1
    except sarvam.SarvamError as err:
        dictate_error = settings.scrub(f"Dictate HTTP {err.status_code}: {err.message}")

    dictate_text = dictation.text if dictation else ""
    dictate_raw_transcript = dictation.transcript if dictation else ""
    dictate_scores = store.score(row["raw_text"], dictate_text) if dictation else None
    saaras_scores = row.get("scores") or store.score(row["raw_text"], saaras_text)

    # Single Prism forward pass scoring Saaras meaning, Dictate meaning, and Dictate rewrite.
    prism_error = None
    prism_probs: dict[str, float] = {}
    prism_latency_ms = 0
    if dictation is not None:
        state = {
            "language": lang,
            "expected": expected,
            "saaras_heard": saaras_text,
            "dictate_output": dictate_text,
        }
        questions = {
            "saaras_meaning": {
                "instructions": (
                    "`expected` was spoken aloud and `saaras_heard` is the Saaras speech "
                    "recognition transcript. Does `saaras_heard` keep the full meaning of "
                    "`expected`? Ignore spelling, script, punctuation, and numeral format differences."
                ),
                "criteria": {
                    "true": "Every fact, number, and intent of `expected` is present in `saaras_heard`, with nothing added.",
                    "false": "Something was lost, changed, garbled, or added (such as a tag spoken aloud or dropped number).",
                },
            },
            "dictate_meaning": {
                "instructions": (
                    "`expected` was spoken aloud and `dictate_output` is the Sarvam Dictate "
                    "output for the exact same audio. Does `dictate_output` keep the full meaning "
                    "of `expected`? Ignore spelling, script, punctuation, and numeral format differences."
                ),
                "criteria": {
                    "true": "Every fact, number, and intent of `expected` is present in `dictate_output`, with nothing added.",
                    "false": "Something was lost, rewritten, dropped, or added compared to `expected`.",
                },
            },
            "dictate_rewrote": {
                "instructions": (
                    "Compare `saaras_heard` and `dictate_output` for the exact same audio clip. "
                    "Did `dictate_output` materially alter, drop, or rewrite words, numbers, or "
                    "script/language compared to `saaras_heard` (beyond punctuation/casing cleanup)?"
                ),
                "criteria": {
                    "true": "Dictate dropped words, altered meaning, changed numbers, or rewrote phrasing compared to Saaras.",
                    "false": "Dictate preserved the same words and facts as Saaras, differing only in punctuation or formatting.",
                },
            },
        }
        try:
            decisions = await sarvam.decide(state, questions, settings)
            api_counter["prism"] += 1
            prism_probs = decisions.probabilities
            prism_latency_ms = decisions.latency_ms
        except sarvam.SarvamError as err:
            prism_error = settings.scrub(f"Prism HTTP {err.status_code}: {err.message}")

    def _verdict(p: float | None) -> str | None:
        if p is None:
            return None
        return "pass" if p >= 0.6 else "review" if p >= 0.4 else "fail"

    return {
        "saaras_wer": saaras_scores["wer"],
        "saaras_adjusted_wer": saaras_scores["adjusted_wer"],
        "saaras_cer": saaras_scores["cer"],
        "dictate_text": dictate_text,
        "dictate_raw_transcript": dictate_raw_transcript,
        "dictate_language_code": dictation.language_code if dictation else None,
        "dictate_latency_ms": dictation.latency_ms if dictation else 0,
        "dictate_wer": dictate_scores["wer"] if dictate_scores else None,
        "dictate_adjusted_wer": dictate_scores["adjusted_wer"] if dictate_scores else None,
        "dictate_cer": dictate_scores["cer"] if dictate_scores else None,
        "dictate_leaked_tags": dictate_scores["leaked_tags"] if dictate_scores else [],
        "dictate_error": dictate_error,
        "prism_saaras_meaning": prism_probs.get("saaras_meaning"),
        "prism_saaras_verdict": _verdict(prism_probs.get("saaras_meaning")),
        "prism_dictate_meaning": prism_probs.get("dictate_meaning"),
        "prism_dictate_verdict": _verdict(prism_probs.get("dictate_meaning")),
        "prism_dictate_rewrote": prism_probs.get("dictate_rewrote"),
        "prism_latency_ms": prism_latency_ms,
        "prism_error": prism_error,
    }


def _print_row_summary(row: dict) -> None:
    scores = row.get("scores") or {}
    ac = row.get("acoustic") or {}
    print(f"\n[{row['probe_id']}] ({row['language_code']} / {row['speaker']}) req={row['request_id']} clip={row['id']}")
    print(f"  raw      : {row['raw_text']}")
    print(f"  saaras   : {row['asr_transcript']}")
    if row.get("error"):
        print(f"  ERROR    : {row['error']}")
    if scores:
        print(
            f"  metrics  : WER={scores['wer']:.1%} adjWER={scores['adjusted_wer']:.1%} "
            f"CER={scores['cer']:.1%} leaks={scores['leaked_tags']} "
            f"missed={scores.get('missed_entities', [])} warnings={row['warnings']}"
        )
    if ac:
        print(
            f"  acoustic : dur={ac['duration_ms']}ms rms={ac['rms_dbfs']}dBFS "
            f"peak={ac['peak_dbfs']}dBFS clip={ac['clipped_samples']}({ac['clipped_pct']}%) "
            f"lead={ac['leading_silence_ms']}ms trail={ac['trailing_silence_ms']}ms "
            f"maxGap={ac['max_mid_gap_ms']}ms deadAir(>600ms)={ac['dead_air_gap_count']}"
        )
    cp = row.get("cross_product")
    if cp:
        print(f"  dictate  : {cp['dictate_text']} (raw: {cp['dictate_raw_transcript']})")
        print(
            f"  cross    : dictWER={cp['dictate_wer']} saarasPrism={cp['prism_saaras_meaning']} "
            f"dictPrism={cp['prism_dictate_meaning']} rewrote={cp['prism_dictate_rewrote']} "
            f"err={cp['dictate_error'] or cp['prism_error']}"
        )


def _select_cross_product_ids(rows: list[dict], explicit_ids: list[str] | None) -> list[str]:
    if explicit_ids:
        return explicit_ids
    by_id = {r["probe_id"]: r for r in rows}
    chosen: list[str] = []

    # 1. Cross-lingual fallback voice (ml or od): pick higher WER / more anomalies.
    fallback = [by_id[i] for i in ("neon-expr-ml", "neon-expr-od") if i in by_id and by_id[i].get("scores")]
    if fallback:
        fallback.sort(
            key=lambda r: (
                bool(r["scores"]["leaked_tags"]),
                r["scores"]["wer"],
                (r.get("acoustic") or {}).get("dead_air_gap_count", 0),
            ),
            reverse=True,
        )
        chosen.append(fallback[0]["probe_id"])

    # 2. Native-voice regional expressive: pick highest WER / anomaly.
    native_expr = [
        r for r in rows
        if r["category"] == "non_devanagari_expressive"
        and r["probe_id"] not in ("neon-expr-ml", "neon-expr-od")
        and r.get("scores")
    ]
    if native_expr:
        native_expr.sort(
            key=lambda r: (
                bool(r["scores"]["leaked_tags"]),
                r["scores"]["wer"],
                (r.get("acoustic") or {}).get("dead_air_gap_count", 0),
            ),
            reverse=True,
        )
        chosen.append(native_expr[0]["probe_id"])

    # 3 & 4. Two trickiest native-numeral probes (prioritize missed entities & high WER).
    num_rows = [r for r in rows if r["category"] == "native_numerals" and r.get("scores")]
    num_rows.sort(
        key=lambda r: (
            len(r["scores"].get("missed_entities") or []),
            r["scores"]["wer"],
        ),
        reverse=True,
    )
    for r in num_rows[:2]:
        chosen.append(r["probe_id"])

    return chosen


async def main_async(args: argparse.Namespace) -> None:
    if args.phase == "reaudit":
        rows = json.loads(EVIDENCE_NEON_PATH.read_text())
        probes_by_id = {p["id"]: p for p in CAT1_PROBES + CAT2_PROBES}
        for row in rows:
            clip_file = store.clip_path(row["id"])
            if clip_file:
                row["acoustic"] = audit_wav(clip_file.read_bytes())
            scores = store.score(row["raw_text"], row["asr_transcript"])
            probe = probes_by_id.get(row["probe_id"], {})
            if probe.get("entities"):
                scores["entities_checked"] = list(probe["entities"])
                scores["missed_entities"] = metrics.missed_entities(
                    probe["entities"], row.get("verbatim_transcript") or row["asr_transcript"]
                )
            row["scores"] = scores
            _print_row_summary(row)
        if args.save:
            EVIDENCE_NEON_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
            print(f"\nRe-audited {len(rows)} rows (0 API calls) -> {EVIDENCE_NEON_PATH}")
        return

    settings = load_settings(Path(args.env_file) if args.env_file else None)
    if not settings.live_configured:
        sys.exit("Missing SARVAM_API_KEY or SARVAM_TTS_MODEL in .env.local")

    api_counter = {"tts": 0, "saaras": 0, "dictate": 0, "prism": 0}
    rows: list[dict] = []

    if args.phase == "cross" and EVIDENCE_NEON_PATH.is_file():
        rows = json.loads(EVIDENCE_NEON_PATH.read_text())

    if args.phase in ("all", "synth"):
        all_probes = CAT1_PROBES + CAT2_PROBES
        if args.only:
            wanted = set(args.only.split(","))
            all_probes = [p for p in all_probes if p["id"] in wanted]
        for probe in all_probes:
            row = await run_tts_asr_probe(probe, settings, api_counter)
            rows.append(row)
            _print_row_summary(row)

    if args.phase in ("all", "cross"):
        explicit = args.cross_ids.split(",") if args.cross_ids else None
        selected_ids = _select_cross_product_ids(rows, explicit)

        # Include Day 2 code-switched Hinglish clip if WAV exists in main repo or worktree.
        day2_src = MAIN_REPO_DIR / "backend" / "data" / "clips" / f"{DAY2_CODEMIX_CLIP['id']}.wav"
        day2_dst = config.DATA_DIR / "clips" / f"{DAY2_CODEMIX_CLIP['id']}.wav"
        if day2_src.is_file() or day2_dst.is_file():
            if not day2_dst.is_file():
                day2_dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(day2_src, day2_dst)
            existing_ids = {r["probe_id"] for r in rows}
            if DAY2_CODEMIX_CLIP["probe_id"] not in existing_ids:
                wav_bytes = day2_dst.read_bytes()
                day2_row = {
                    **DAY2_CODEMIX_CLIP,
                    "asr_request_id": None,
                    "asr_mode": "codemix",
                    "error": None,
                    "scores": store.score(
                        DAY2_CODEMIX_CLIP["raw_text"], DAY2_CODEMIX_CLIP["asr_transcript"]
                    ),
                    "acoustic": audit_wav(wav_bytes),
                    "cross_product": None,
                }
                rows.append(day2_row)
            if "mix-hinglish" not in selected_ids and not explicit:
                selected_ids.insert(0, "mix-hinglish")

        by_id = {r["probe_id"]: r for r in rows}
        print(f"\n=== Category 3: Saaras vs Dictate vs Prism on {selected_ids} ===")
        for pid in selected_ids:
            row = by_id.get(pid)
            if not row:
                continue
            clip_file = store.clip_path(row["id"])
            if not clip_file:
                print(f"Skipping {pid}: clip {row['id']} not found")
                continue
            wav_bytes = clip_file.read_bytes()
            row["cross_product"] = await run_cross_product_check(
                row, wav_bytes, settings, api_counter
            )
            _print_row_summary(row)

    total_calls = sum(api_counter.values())
    print(f"\n=== API Call Summary: total={total_calls} {api_counter} ===")

    if args.save:
        EVIDENCE_NEON_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
        print(f"Saved {len(rows)} rows to {EVIDENCE_NEON_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Neon multilingual & pipeline stress suite")
    parser.add_argument("--phase", choices=("all", "synth", "cross", "reaudit"), default="all")
    parser.add_argument("--only", help="Comma-separated probe IDs for synth phase")
    parser.add_argument("--cross-ids", help="Comma-separated probe IDs for Category 3")
    parser.add_argument("--env-file", help="Optional path to .env.local")
    parser.add_argument("--save", action="store_true", help="Write backend/app/evidence_neon.json")
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
