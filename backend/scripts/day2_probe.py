"""The Day 2 stress probes, live: tag stacking, code-switching, and numbers.

    .venv/bin/python scripts/day2_probe.py [--only ID,ID] [--save]

Each probe costs one Bulbul call and two Saaras calls: the usual scored pass, and a verbatim
pass that shows how numbers and abbreviations were said. Clips and runs go to backend/data/.
--save also writes the results to app/evidence_day2.json, which /api/findings/matrix serves.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import findings, main, metrics, sarvam, store  # noqa: E402
from app.catalog import STRESS_PROBES  # noqa: E402
from app.config import get_settings  # noqa: E402


async def probe(case: dict) -> dict:
    request = {key: case[key] for key in ("text", "language_code", "speaker")}
    run, _ = await main.round_trip(main.StressTestRequest(**request, preset_id=case["id"]))
    audio = store.clip_path(run.id).read_bytes()
    verbatim = await sarvam.transcribe(
        audio, run.expected_text, run.language_code, get_settings(), mode="verbatim"
    )
    saved = run.model_dump(
        include={
            "id", "created_at", "language_code", "speaker", "raw_text", "asr_transcript",
            "tts_latency_ms", "asr_latency_ms", "warnings", "request_id",
        }
    )  # fmt: skip
    return {
        "probe_id": case["id"],
        "category": case["category"],
        "title": case["title"],
        **saved,
        "verbatim_transcript": verbatim.text,
    }


async def run_all(cases: list[dict], save: bool) -> None:
    rows = []
    for case in cases:  # one at a time, so that latencies are not affected by each other
        row = await probe(case)
        rows.append(row)
        scores = store.score(row["raw_text"], row["asr_transcript"])
        missed = metrics.missed_entities(case.get("entities", {}), row["verbatim_transcript"])
        print(f"\n{case['id']}  {row['request_id']}  clip {row['id']}")
        print(f"  script    {row['raw_text']}\n  heard     {row['asr_transcript']}")
        print(f"  verbatim  {row['verbatim_transcript']}")
        print(f"  WER {scores['wer']:.1%}, adjusted {scores['adjusted_wer']:.1%}, "
              f"CER {scores['cer']:.1%}, leaks {scores['leaked_tags']}, missed {missed}, "
              f"warnings {row['warnings']}")  # fmt: skip
    if save:
        text = json.dumps(rows, ensure_ascii=False, indent=2)
        findings.EVIDENCE["day2"].write_text(text + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="comma separated probe IDs")
    parser.add_argument("--save", action="store_true")
    arguments = parser.parse_args()
    wanted = set(arguments.only.split(",")) if arguments.only else {p["id"] for p in STRESS_PROBES}
    chosen = [p for p in STRESS_PROBES if p["id"] in wanted]
    if arguments.save and len(chosen) != len(STRESS_PROBES):
        parser.error("--save needs all probes")
    try:
        asyncio.run(run_all(chosen, arguments.save))
    except sarvam.SarvamError as error:
        sys.exit(error.message)
