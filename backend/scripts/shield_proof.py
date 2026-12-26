"""The "after" half of the Shield proof pairs, live. The "before" half is saved evidence.

    .venv/bin/python scripts/shield_proof.py --live [--only ID,ID]

One Bulbul and one verbatim Saaras call per pair, so 8 calls for all four. Each script is a saved
probe that leaked. It goes through the Shield and to the same voice once, and whatever comes back
is kept. The clips go to backend/data/clips/, and the runs to app/evidence_shield.json.
"""

import argparse
import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, findings, metrics, postflight, sarvam, showcase, store  # noqa: E402
from app.shield import shield_text  # noqa: E402

PAIRS = [
    ("shield-markdown", "Markdown and HTML", 8, "markdown-en"),
    ("shield-closing-tag", "Closing sound tag", 4, "closing-laugh-en"),
    ("shield-unsupported-tags", "Tags the voice does not know", 1, "en-leak-probe"),
    ("shield-ssml-break", "SSML break", 1, "external-tag-ssml"),
]


async def main(only: set[str]) -> None:
    settings = config.get_settings()
    runs = {run["probe_id"]: run for run in findings.saved_runs()}
    path = showcase.SHIELD_FILE
    saved = {row["probe_id"]: row for row in json.loads(path.read_text())} if path.exists() else {}
    for pair_id, title, bug, probe in PAIRS:
        if only and pair_id not in only:
            continue
        before = runs[probe]
        language, speaker = before["language_code"], before["speaker"]
        script = shield_text(before["script"], language)["cleaned"]
        row = {
            "probe_id": pair_id, "before_probe_id": probe, "bug_id": bug, "title": title,
            "id": uuid.uuid4().hex, "created_at": datetime.now(UTC).isoformat(),
            "language_code": language, "speaker": speaker, "raw_text": script,
        }  # fmt: skip
        speech = await sarvam.synthesize(script, language, speaker, settings)
        store.save_clip(row["id"], speech.audio)
        print(pair_id, row["id"], speech.request_id, flush=True)  # paid for, even if Saaras fails
        heard = await sarvam.transcribe(speech.audio, script, language, settings, mode="verbatim")
        row |= {
            "tts_latency_ms": speech.latency_ms, "warnings": speech.warnings,
            "request_id": speech.request_id, "asr_transcript": settings.scrub(heard.text),
            "asr_latency_ms": heard.latency_ms, "asr_request_id": heard.request_id,
            "postflight": postflight.check(speech.audio),
        }  # fmt: skip
        saved[pair_id] = row
        path.write_text(json.dumps(list(saved.values()), ensure_ascii=False, indent=2) + "\n")
        after = metrics.wer(before["expected_text"], heard.text)
        print(f"  {heard.text}\n  WER {before['wer']:.1%} -> {after:.1%}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="agree to paid calls")
    parser.add_argument("--only", default="")
    options = parser.parse_args()
    if not options.live:
        sys.exit("This uses paid credits. Add --live to go ahead.")
    asyncio.run(main(set(filter(None, options.only.split(",")))))
