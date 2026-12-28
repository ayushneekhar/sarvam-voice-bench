"""Release gate for a TTS model: exit 0 if it passes, 1 if it regressed, 2 if it could not be tested.

    .venv/bin/python scripts/voice_gate.py --live                         # the model of .env.local
    .venv/bin/python scripts/voice_gate.py --live --model bulbul:v3 --format json --output v3.json
    .venv/bin/python scripts/voice_gate.py --live --baseline v3.json      # only new failures count
    .venv/bin/python scripts/voice_gate.py                                # Shield rules only, free

First the Shield has to pass shared/shield_cases.json. Then each probe goes through the Shield, the
voice, Postflight and a verbatim Saaras pass. The voice is not deterministic, so use --repeats to
catch faults that come and go. --raw skips the Shield, to test the model on its own.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, metrics, postflight, sarvam  # noqa: E402
from app.catalog import ALL_PROBES, LANGUAGES, PRESETS  # noqa: E402
from app.shield import BACKEND_ONLY_WARNINGS, shield_text  # noqa: E402

LATEST = "Latest TTS"
SHIELD_CASES = config.BACKEND_DIR.parent / "shared" / "shield_cases.json"
_SAVED = {probe["id"]: probe for probe in [*PRESETS, *ALL_PROBES]}


def _saved(probe_id: str, **extra) -> dict:
    return {key: _SAVED[probe_id][key] for key in ("id", "text", "language_code")} | extra


# `max_wer` is on adjusted WER. Scripts with codes or amounts are judged by `entities` instead.
PROBES = [
    {"id": "plain-en", "language_code": "en-IN", "max_wer": 0.1,
     "text": "Your appointment is confirmed. Please bring the original documents and arrive early."},
    {"id": "emotion-tag-hi", "language_code": "hi-IN", "max_wer": 0.2,
     "text": "<happy> आपका काम हो गया है। कल सुबह फिर मिलते हैं।"},
    {"id": "one-word-onset", "language_code": "en-IN", "max_wer": 0.0, "text": "What?!"},
    _saved("en-leak-probe", max_wer=0.15),
    _saved("closing-laugh-en", max_wer=0.15),
    _saved("markdown-en", max_wer=0.15),
    {"id": "order-code", "language_code": "en-IN", "text": "Your order IND-2026-049 has shipped.",
     "entities": {"IND": ["i n d", "ind", "i and d"], "049": ["zero four nine", "oh four nine", "o four nine"]}},
    {"id": "gujarati-year", "language_code": "gu-IN", "text": "તમારું બિલ ૨૦૨૬ સુધીમાં ભરવાનું છે.",
     "entities": {"2026": ["બે હજાર છવ્વીસ", "બે હજાર છવીસ", "વીસ છવ્વીસ", "વીસ છવીસ"]}},
]  # fmt: skip


def check_shield() -> list[str]:
    """The IDs of the shared cases that the Shield gets wrong."""
    wrong = []
    for case in json.loads(SHIELD_CASES.read_text())["cases"]:
        result = shield_text(case["text"], case["language_code"])
        rules = [w["rule"] for w in result["warnings"] if w["rule"] not in BACKEND_ONLY_WARNINGS]
        if (result["cleaned"], result["fixes"], rules) != (case["cleaned"], case["fixes"], case["warning_rules"]):
            wrong.append(case["id"])
    return wrong


def judge(probe: dict, script: str, transcript: str, audio: dict | None) -> list[str]:
    """Why a clip fails, or an empty list. `script` is what the voice was given."""
    problems = []
    if leaks := metrics.detect_leaked_tags(script, transcript):
        problems.append(f"read aloud: {' '.join(leaks)}")
    if missed := metrics.missed_entities(probe.get("entities", {}), transcript):
        problems.append(f"misread: {', '.join(missed)}")
    if audio is None:
        problems.append("audio could not be read")
    elif audio["leading_buzz_s"]:
        problems.append(f"{audio['leading_buzz_s']:.2f} s of buzz before the first word")
    elif audio["status"] == "fail":
        problems.append("no sound, or audible clipping")
    if "max_wer" in probe:
        # Compared with the clean words also under --raw, where markup that is spoken adds errors.
        words = metrics.strip_tags(shield_text(probe["text"], probe["language_code"])["cleaned"])
        wer = metrics.adjusted_wer(words, transcript)
        if wer > probe["max_wer"]:
            problems.append(f"WER {wer:.0%}, limit {probe['max_wer']:.0%}")
    return problems


async def run_probe(probe: dict, model: str | None, speaker: str | None, raw: bool,
                    settings: config.Settings, gate: asyncio.Semaphore) -> list[str]:  # fmt: skip
    language = probe["language_code"]
    script = probe["text"] if raw else shield_text(probe["text"], language)["cleaned"]
    defaults = {entry["code"]: entry["default_speaker"] for entry in LANGUAGES}
    speaker = speaker or ("shubh" if model == "bulbul:v3" else defaults[language])
    async with gate:
        for attempt in range(5):
            try:
                speech = await sarvam.synthesize(script, language, speaker, settings, model=model)
                heard = await sarvam.transcribe(speech.audio, script, language, settings, mode="verbatim")
                break
            except sarvam.SarvamError as error:
                if error.status_code not in (429, 502, 504) or attempt == 4:
                    raise
                await asyncio.sleep(2 ** (attempt + 1))
    return judge(probe, script, heard.text, postflight.check(speech.audio))


async def run_live(model: str | None, speaker: str | None, raw: bool, repeats: int, workers: int) -> list[dict]:
    settings, gate = config.get_settings(), asyncio.Semaphore(workers)
    jobs = [(probe, run_probe(probe, model, speaker, raw, settings, gate)) for probe in PROBES for _ in range(repeats)]
    found = await asyncio.gather(*(job for _, job in jobs))
    rows = []
    for probe in PROBES:
        results = [problems for (owner, _), problems in zip(jobs, found) if owner is probe]
        problems = list(dict.fromkeys(text for result in results for text in result))
        rows.append({"id": probe["id"], "runs": repeats, "failures": sum(map(bool, results)), "problems": problems})
    return rows


def scorecard(label: str, shield_failures: list[str], rows: list[dict], known: set[str], raw: bool) -> dict:
    for row in rows:
        row["status"] = "pass" if not row["failures"] else "known" if row["id"] in known else "fail"
    regressed = bool(shield_failures) or any(row["status"] == "fail" for row in rows)
    return {
        "model": label, "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "passed": not regressed, "shield_in_front": not raw,
        "shield_cases_failed": shield_failures, "probes": rows,
    }  # fmt: skip


def as_markdown(card: dict) -> str:
    failed = card["shield_cases_failed"]
    lines = [
        f"# Voice gate: {'PASS' if card['passed'] else 'FAIL'}", "",
        f"- **Model:** {card['model'] if card['probes'] else 'not tested (add --live)'}",
        f"- **Shield rules:** {'failed ' + ', '.join(failed) if failed else 'all cases pass'}",
    ]  # fmt: skip
    if card["probes"]:
        lines += [f"- **Shield in front of the voice:** {'yes' if card['shield_in_front'] else 'no'}", "",
                  "| Probe | Result | Failed | Why |", "| --- | --- | --- | --- |"]  # fmt: skip
        for row in card["probes"]:
            why = "; ".join(row["problems"]).replace("|", "\\|").replace("<", "\\<")
            lines.append(f"| {row['id']} | {row['status']} | {row['failures']}/{row['runs']} | {why} |")
    return "\n".join(lines) + "\n"


def known_failures(path: Path) -> set[str]:
    return {row["id"] for row in json.loads(path.read_text())["probes"] if row["failures"]}


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="test the voice, which uses paid credits")
    parser.add_argument("--model", default="latest", help="latest (from .env.local) or a public model ID")
    parser.add_argument("--speaker", help="one voice for all probes, instead of one per language")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--raw", action="store_true", help="do not put the Shield in front of the voice")
    parser.add_argument("--baseline", type=Path, help="a JSON scorecard whose failures are already known")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--output", type=Path, help="also write the scorecard to this file")
    options = parser.parse_args(arguments)
    if options.repeats < 1 or options.workers < 1:
        parser.error("--repeats and --workers must be at least 1")

    settings = config.get_settings()
    latest = options.model in ("latest", settings.tts_model)
    label = LATEST if latest else settings.scrub(options.model)  # never print the configured ID
    rows = []
    try:
        known = known_failures(options.baseline) if options.baseline else set()
        if options.live:
            rows = asyncio.run(run_live(None if latest else options.model, options.speaker, options.raw,
                                        options.repeats, options.workers))  # fmt: skip
    except sarvam.SarvamError as error:
        print(f"The gate could not run: {settings.scrub(error.message)}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"The gate could not run: {type(error).__name__}", file=sys.stderr)
        return 2
    card = scorecard(label, check_shield(), rows, known, options.raw)
    text = as_markdown(card) if options.format == "markdown" else json.dumps(card, ensure_ascii=False, indent=2) + "\n"
    print(text, end="")
    if options.output:
        options.output.write_text(text)
    return 0 if card["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
