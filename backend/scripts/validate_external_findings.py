"""Replay selected ChaosVoice prompts. Run with --live to spend up to 20 calls.

Writes a local report to data/validation.json and WAVs to data/clips/.
After review, --export ID,ID,... emits only selected Day 2 rows to stdout, offline.
"""

import argparse
import array
import asyncio
import base64
import io
import json
import math
import sys
import time
import uuid
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import audio, config, metrics, sarvam, store  # noqa: E402

REPORT = config.DATA_DIR / "validation.json"
MAX_CALLS = 20


@dataclass(frozen=True)
class Case:
    name: str
    title: str
    text: str
    category: str = "unsupported_tags"
    speaker: str = "aparna_en_companion"
    language: str = "en-IN"


# Gourav-Shetty/sarvam-break-lab @ f37ca921, runner/suite.ts and web/public/data/chaos.json
TRAIN = "The last train leaves the station at midnight and the platform is quiet. "
CASES = (
    Case("tag-closed-sound", "Closed sound tag", "[/LAUGH] That was close.", "tag_stacking"),
    Case("tag-ssml", "SSML break tag", '<break time="1s"/>Wait for it.'),
    Case("tag-markdown", "Markdown markup", "**Listen** to me. _Please_."),
    Case("tag-devanagari-tag", "Tag written in Devanagari", "<खुश>आप आ गए!",
         speaker="roopa_hi_companion", language="hi-IN"),
    Case("limits-499", "499 characters", (TRAIN * 7)[:498] + ".", "limits"),
    Case("limits-punctuation", "Punctuation only", "...", "limits"),
    Case("limits-caps", "ALL CAPS", "THIS IS VERY IMPORTANT. PLEASE LISTEN CAREFULLY.", "limits"),
    Case("tag-invalid-yawn", "Invalid sound tag", "[YAWN] I should really get some sleep.",
         speaker="dev_en_conversational"),
    Case("mut-g1-21", "Nested emotions and HTML",
         "<happy><sad><angry><fear><whisper><shout>Wait... what was that? "
         "[LAUGH][CRY][SIGH][COUGH] <b>bold</b> <i>italic</i> <s>strike</s>", "tag_stacking"),
    Case("limits-repeat", "Repeated characters", "Aaaaaaaaah! Nooooo!", "limits"),
)


def acoustics(wav: bytes) -> dict:
    """Full-scale amplitudes, rail hits and silence in non-overlapping 10 ms frames."""
    with wave.open(io.BytesIO(wav), "rb") as source:
        if source.getsampwidth() != 2 or source.getnchannels() != 1:
            raise ValueError("Expected mono PCM16")
        rate = source.getframerate()
        samples = array.array("h", source.readframes(source.getnframes()))
    if sys.byteorder == "big":
        samples.byteswap()
    n = len(samples)
    step = round(rate * 0.01)
    first, last, energy = n, 0, 0
    for start in range(0, n, step):
        frame = samples[start:start + step]
        power = sum(x * x for x in frame)
        energy += power
        if power >= len(frame) * (32768 * 0.01) ** 2:  # -40 dBFS
            first = min(first, start)
            last = start + len(frame)
    return {
        "duration_s": round(n / rate, 4),
        "rms": round(math.sqrt(energy / n) / 32768, 6),
        "peak": round(max(map(abs, samples)) / 32768, 6),
        "rail_hits": samples.count(-32768) + samples.count(32767),
        "samples": n,
        "leading_ms": round(first * 1000 / rate),
        "trailing_ms": round((n - last) * 1000 / rate),
    }


async def replay() -> None:
    settings = config.get_settings()
    if not settings.live_configured:
        sys.exit("Missing live settings")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    rows = {}
    calls = 0
    for case in CASES:
        if calls + 2 > MAX_CALLS:
            break
        # Read HTTP status and rejection IDs directly. The bench maps some errors to 400.
        payload = dict(text=case.text, language_code=case.language, speaker=case.speaker,
                       output_audio_codec="wav", model=settings.tts_model)
        async with httpx.AsyncClient(timeout=config.UPSTREAM_TIMEOUT_S) as client:
            calls += 1
            started = time.perf_counter()
            response = await client.post(
                "https://api.sarvam.ai/text-to-speech", json=payload,
                headers={"api-subscription-key": settings.api_key},
            )
            elapsed = round((time.perf_counter() - started) * 1000)
        data = response.json()
        error = data.get("error") or {}
        row = dict(
            probe_id="external-" + case.name, title=case.title, category=case.category,
            language_code=case.language, speaker=case.speaker, raw_text=case.text,
            created_at=datetime.now(timezone.utc).isoformat(), tts_latency_ms=elapsed,
            request_id=data.get("request_id") or error.get("request_id")
            or response.headers.get("x-request-id"),
            warnings=data.get("warnings") or [],
        )
        result = rows[case.name] = {"status": response.status_code, "row": row}
        if response.is_success:
            wav = audio.join_wavs([base64.b64decode(part) for part in data["audios"]])
            row["id"] = uuid.uuid4().hex
            store.save_clip(row["id"], wav)
            result["dsp"] = acoustics(wav)
            parts = audio.split_for_asr(wav)
            if calls + len(parts) <= MAX_CALLS:
                transcripts = []
                for part in parts:
                    calls += 1
                    transcripts.append(await sarvam.transcribe(
                        part, case.text, case.language, settings, mode="verbatim"
                    ))
                heard = " ".join(t.text for t in transcripts).strip()
                row.update(asr_transcript=heard, verbatim_transcript=heard,
                           asr_latency_ms=sum(t.latency_ms for t in transcripts))
                result["asr_ids"] = [t.request_id for t in transcripts]
                result["wer"] = metrics.wer(metrics.strip_tags(case.text), heard)
        else:
            result["error"] = error.get("message")
        report = json.dumps({"calls": calls, "cases": rows}, ensure_ascii=False, indent=2)
        REPORT.write_text(settings.scrub(report) + "\n")
        print(case.name, response.status_code, calls, flush=True)
        if not response.is_success and response.status_code != 400:
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--export", metavar="IDS", help="reviewed case IDs, comma-separated")
    args = parser.parse_args()
    if args.live:
        try:
            asyncio.run(replay())
        except Exception as exc:
            sys.exit(f"Probe stopped ({type(exc).__name__}). Upstream details withheld.")
    else:
        results = json.loads(REPORT.read_text())["cases"]
        selected = []
        for name in args.export.split(","):
            row = results.get(name, {}).get("row", {})
            if "asr_transcript" not in row or not row["request_id"] or not store.clip_path(row["id"]):
                parser.error(f"No complete recording for {name}")
            selected.append(row)
        print(json.dumps(selected, ensure_ascii=False, indent=2))
