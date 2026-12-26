"""Offline tests for the Public Baseline vs. Latest TTS comparison & streaming benchmark."""

import array
import io
import json
import math
import sys
import wave
from pathlib import Path

from app import config

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR / "scripts"))
import bench_baseline_vs_latest as bench  # noqa: E402

EVIDENCE_PATH = BACKEND_DIR / "app" / "evidence_comparison.json"


def _synth_wav(
    duration_s: float,
    *,
    rate: int = 22050,
    amp: int = 10000,
    silence_ranges: tuple[tuple[float, float], ...] = (),
    clip_at: tuple[int, ...] = (),
) -> bytes:
    n = int(duration_s * rate)
    samples = array.array("h")
    for i in range(n):
        t = i / rate
        if i in clip_at:
            samples.append(32767)
        elif any(a <= t < b for a, b in silence_ranges):
            samples.append(0)
        else:
            samples.append(int(amp * math.sin(2 * math.pi * 440 * t)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return buf.getvalue()


def test_evidence_comparison_schema_and_metrics():
    data = json.loads(EVIDENCE_PATH.read_text())
    assert data["schema_version"] == "1.0"
    assert data["models"]["public_baseline"] == "bulbul:v3"
    assert data["models"]["latest_tts"] == config.PUBLIC_MODEL_NAME
    assert data["models"]["asr"] == config.ASR_MODEL

    cap = data["capability_discovery"]
    assert cap["bulbul_v2"]["supported"] is False
    assert cap["bulbul_v2"]["status_code"] == 400
    assert cap["latest_tts"]["http_stream_supported"] is True
    assert cap["latest_tts"]["ws_stream_supported"] is False
    assert cap["latest_tts"]["ws_stream_status_code"] == 400
    assert cap["bulbul_v3"]["ws_stream_supported"] is True

    assert data["api_call_accounting"]["billed_calls"] <= 25

    comps = data["benchmark1_comparisons"]
    assert len(comps) == 9
    slots = [c["slot"] for c in comps]
    assert slots == ["1", "2", "3", "4", "5a", "5b", "6", "7", "8"]

    for row in comps:
        for side_name in ("baseline", "latest"):
            side = row[side_name]
            assert side["status_code"] == 200
            assert side["transcript"].strip(), f"Empty transcript in {row['id']}.{side_name}"
            assert side["request_id"]
            assert side["tts_latency_ms"] > 0
            assert side["dsp"]["duration_ms"] > 0
            assert side["dsp"]["sample_rate_hz"] == 22050
        assert row["delta"]["verdict"] in {
            "improved", "improved_partial", "regressed", "same_broken", "same_pass"
        }

    # Verify headline findings match recorded measurements
    by_id = {c["id"]: c for c in comps}
    assert by_id["punct-onset-en"]["delta"]["verdict"] == "regressed"
    assert by_id["punct-onset-en"]["baseline"]["dsp"]["leading_buzz_detected"] is False
    assert by_id["punct-onset-en"]["latest"]["dsp"]["leading_buzz_detected"] is True
    assert by_id["gujarati-numerals-gu"]["delta"]["verdict"] == "same_broken"
    assert "૨૦૨૬" in by_id["gujarati-numerals-gu"]["baseline"]["missed_entities"]
    assert "૨૦૨૬" in by_id["gujarati-numerals-gu"]["latest"]["missed_entities"]
    assert by_id["unsupported-html-en"]["delta"]["verdict"] == "same_broken"
    assert by_id["expr-tags-hi"]["delta"]["verdict"] == "improved"

    # Benchmark 2 streaming summary & turns
    b2 = data["benchmark2_streaming"]
    assert b2["summary"]["paired_latest_turn_count"] == 3
    assert b2["summary"]["latest_stream_avg_playable_ttfb_ms"] < 400
    assert b2["summary"]["avg_tts_wait_reduction_pct"] > 80.0
    assert b2["summary"]["avg_caller_wait_reduction_pct"] > 70.0
    assert len(b2["turns"]) == 3


def test_dsp_audit_detects_clipping_dead_air_and_leading_buzz():
    clean = _synth_wav(1.0, amp=8000)
    d_clean = bench.audit_wav(clean, first_word_start_ms=20)
    assert d_clean["clipped_samples"] == 0
    assert d_clean["dead_air_gap_count"] == 0
    assert d_clean["leading_buzz_detected"] is False

    bad = _synth_wav(
        2.5,
        amp=10000,
        silence_ranges=((0.8, 1.6),),
        clip_at=(100, 101),
    )
    d_bad = bench.audit_wav(bad, first_word_start_ms=700)
    assert d_bad["clipped_samples"] == 2
    assert d_bad["rail_hits"] == 2
    assert d_bad["dead_air_gap_count"] == 1
    assert d_bad["max_mid_gap_ms"] >= 750
    assert d_bad["leading_buzz_detected"] is True
    assert d_bad["pre_word_rms_dbfs"] > -20.0


def test_scrub_text_hides_secrets_and_unreleased_model_ids():
    fake = config.Settings(api_key="sk_secret_123", tts_model="acme:v9-secret")
    raw = (
        "Error for acme:v9-secret and bulbul:v9-preview using sk_secret_123 "
        "for pro mode at https://docs.sarvam.ai/private"
    )
    scrubbed = bench.scrub_text(raw, fake)
    assert "sk_secret_123" not in scrubbed
    assert "acme:v9-secret" not in scrubbed
    assert "bulbul:v9-preview" not in scrubbed
    assert "for pro mode" not in scrubbed
    assert "docs.sarvam.ai" not in scrubbed
    assert config.PUBLIC_MODEL_NAME in scrubbed


def test_split_batched_transcript_handles_text_field():
    batch = {
        "spans": [["clip_a", 0.0, 0.5], ["clip_b", 0.8, 2.0]],
        "asr_latency_ms": 400,
        "request_id": "req-1",
        "words": [
            {"text": "What?", "start": 0.03, "end": 0.35},
            {"text": "Hello", "start": 0.85, "end": 1.2},
            {"text": "world", "start": 1.25, "end": 1.6},
        ],
    }
    split = bench.split_batched_transcript(batch)
    assert split["clip_a"]["transcript"] == "What?"
    assert split["clip_a"]["first_word_start_ms"] == 30
    assert split["clip_b"]["transcript"] == "Hello world"
    assert split["clip_b"]["first_word_start_ms"] == 50
