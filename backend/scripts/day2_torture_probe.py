"""The Day 2 torture probes, live: broken markup, Indian entities, wrong language codes.

    .venv/bin/python scripts/day2_torture_probe.py [--only ID,ID] [--max-calls N]

One Bulbul and one verbatim Saaras call per probe (two Saaras calls if a clip is over 28 s).
Every answer is appended to backend/data/torture_runs.jsonl as it arrives, so nothing that was
paid for gets lost, and the clips go to backend/data/clips/. --save also puts the runs in
app/evidence_day2.json, which /api/findings/matrix serves.

    .venv/bin/python scripts/day2_torture_probe.py --translate ta-IN,bn-IN

sends a tagged script through Mayura with its default settings, and prints what came back.
"""

import argparse
import asyncio
import json
import sys
import uuid
import wave
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, findings, metrics, sarvam, store  # noqa: E402
from app.audio import split_for_asr  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.torture import MAYURA_SOURCE, TORTURE_PROBES  # noqa: E402

LOG = config.DATA_DIR / "torture_runs.jsonl"


class Budget:
    def __init__(self, calls: int):
        self.left, self.used = calls, 0

    def spend(self, calls: int = 1) -> None:
        if calls > self.left:
            sys.exit(f"Stopped: the budget of {self.used + self.left} calls is used up.")
        self.left, self.used = self.left - calls, self.used + calls


def log(row: dict) -> None:
    with LOG.open("a") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")


def seconds(audio: bytes) -> float:
    with wave.open(BytesIO(audio)) as clip:
        return round(clip.getnframes() / clip.getframerate(), 2)


async def probe(case: dict, budget: Budget) -> dict | None:
    """The run, or None if there is no audio."""
    settings = get_settings()
    row = {
        "probe_id": case["id"],
        "category": case["category"],
        "title": case["title"],
        "id": uuid.uuid4().hex,
        "created_at": datetime.now(UTC).isoformat(),
        "language_code": case["language_code"],
        "speaker": case["speaker"],
        "raw_text": case["text"],
    }
    budget.spend()
    try:
        speech = await sarvam.synthesize(case["text"], case["language_code"], case["speaker"], settings)
    except sarvam.SarvamError as error:
        log({**row, "error": error.message})
        print(f"\n{case['id']}  FAILED {error.status_code}: {error.message}")
        return None
    store.save_clip(row["id"], speech.audio)
    row |= {
        "tts_latency_ms": speech.latency_ms,
        "warnings": speech.warnings,
        "request_id": speech.request_id,
    }
    log(row)  # before Saaras, which may fail

    budget.spend(len(split_for_asr(speech.audio)))
    heard = await sarvam.transcribe(
        speech.audio,
        case["text"],
        case.get("spoken_language", case["language_code"]),
        settings,
        mode="verbatim",
    )
    row |= {
        "asr_transcript": heard.text,
        "asr_latency_ms": heard.latency_ms,
        "verbatim_transcript": heard.text,
        "asr_request_id": heard.request_id,
    }
    log(row)

    expected = case.get("spoken") or metrics.strip_tags(case["text"])
    print(f"\n{case['id']}  {row['request_id']}  clip {row['id']}  {seconds(speech.audio)} s")
    print(f"  script   {case['text']!r}\n  heard    {heard.text}")
    print(f"  WER {metrics.wer(expected, heard.text):.1%}, "
          f"CER {metrics.cer(expected, heard.text):.1%}, "
          f"leaks {metrics.detect_leaked_tags(case['text'], heard.text)}, "
          f"missed {metrics.missed_entities(case.get('entities', {}), heard.text)}, "
          f"warnings {row['warnings']}")  # fmt: skip
    return row


async def translate(target: str, budget: Budget) -> None:
    """Mayura as a developer would first call it: no tag protection, default options."""
    settings = get_settings()
    budget.spend()
    async with sarvam._session(settings, "Translation") as client:
        answer = await client.text.translate(
            input=MAYURA_SOURCE,
            source_language_code="en-IN",
            target_language_code=target,
            model=config.TRANSLATE_MODEL,
            request_options=sarvam._REQUEST_OPTIONS,
        )
    text = settings.scrub(answer.translated_text)
    log({"translate": target, "input": MAYURA_SOURCE, "output": text, "request_id": answer.request_id})
    print(f"\n{target}  {answer.request_id}\n  {MAYURA_SOURCE}\n  {text}")


async def main(arguments: argparse.Namespace) -> None:
    budget = Budget(arguments.max_calls)
    if arguments.translate:
        for target in arguments.translate.split(","):
            await translate(target, budget)
    else:
        wanted = arguments.only.split(",") if arguments.only else [p["id"] for p in TORTURE_PROBES]
        for case in (p for name in wanted for p in TORTURE_PROBES if p["id"] == name):
            row = await probe(case, budget)
            if row and arguments.save:
                findings.save_evidence([row])
    print(f"\n{budget.used} live calls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="comma separated probe IDs")
    parser.add_argument("--translate", help="comma separated target languages")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--max-calls", type=int, default=35)
    try:
        asyncio.run(main(parser.parse_args()))
    except sarvam.SarvamError as error:
        sys.exit(error.message)
