"""The 50x repeat study: how often do four headline bugs come back?

    .venv/bin/python scripts/run_repeat_study.py --live [--workers 4]   # paid calls
    .venv/bin/python scripts/run_repeat_study.py --export               # score the saved trials again

Every trial is one fresh synthesis (response caching off) and one verbatim Saaras pass. Trials are
kept in data/repeats/trials.jsonl as they finish, so a run that stops can go on without paying
twice. Nothing is thrown away: a trial that never got an answer is counted under `errors`.

The model ID comes from .env.local. All that is written down is the label "Latest TTS".
"""

import argparse
import asyncio
import json
import math
import re
import statistics
import sys
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, metrics, postflight, sarvam  # noqa: E402
from app.catalog import ALL_PROBES, PRESETS  # noqa: E402
from app.shield import shield_text  # noqa: E402

EVIDENCE = config.BACKEND_DIR / "app" / "evidence_repeats.json"
LATEST = "Latest TTS"
PUBLIC_MODELS = config.PUBLIC_TTS_MODELS
_UNRELEASED = re.compile(r"\bbulbul[\s:_-]*v[4-9](?!-flash\b)[\w.-]*", re.I)
RETRY_STATUS = {429, 502, 503, 504}
MAX_ATTEMPTS = 7
Z = 1.959964  # 95%

_PROBES = {probe["id"]: probe for probe in [*PRESETS, *ALL_PROBES]}
_YEAR = "તમારું બિલ ૧૨,૪૫૦ રૂપિયા છે, જે ૨૦૨૬ સુધીમાં ભરવાનું છે. ઉપરાંત 350 રૂપિયા ચાર્જ છે."
# Two thousand twenty-six, in the spellings that Saaras uses for it.
_YEAR_FORMS = ["બે હજાર છવ્વીસ", "બે હજાર છવીસ", "વીસ છવ્વીસ", "વીસ છવીસ"]

CASES = [
    {
        "id": "bug13-what-buzz", "bug_id": 13, "title": "“What?!” starts with a buzz",
        "text": "What?!", "language_code": "en-IN", "speaker": "aparna_en_companion",
        "public_speaker": "ishita", "detector": "buzz", "trials": 50,
        "fail_rule": "Postflight finds at least 0.6 s of steady hum before the first vowel.",
    },
    {
        "id": "bug1-tag-leak", "bug_id": 1, "title": "Unsupported tag <calm> is read aloud",
        "text": _PROBES["en-leak-probe"]["text"], "language_code": "en-IN",
        "speaker": "aparna_en_companion", "public_speaker": "ishita", "detector": "calm", "trials": 50,
        "fail_rule": "The tag-leak detector finds <calm> in the verbatim transcript.",
    },
    {
        "id": "bug7-order-code", "bug_id": 7, "title": "Letters of the order code IND are wrong",
        "text": _PROBES["codes-en"]["text"], "language_code": "en-IN",
        "speaker": "aparna_en_companion", "public_speaker": "ishita", "detector": "ind", "trials": 50,
        "fail_rule": "The verbatim transcript does not have I N D where the order code is. “I and D” counts as right, because it sounds the same.",
    },
    {
        "id": "bug12-gujarati-year-before", "bug_id": 12, "title": "૨૦૨૬ as typed, before the Shield",
        "text": _YEAR, "language_code": "gu-IN", "speaker": "pooja_gu_conversational",
        "public_speaker": "pooja", "detector": "year", "trials": 50,
        "fail_rule": "The verbatim transcript does not have the year as a number (બે હજાર છવ્વીસ).",
    },
    {
        "id": "bug12-gujarati-year-after", "bug_id": 12, "title": "2026, after the Shield",
        "text": shield_text(_YEAR, "gu-IN")["cleaned"], "language_code": "gu-IN",
        "speaker": "pooja_gu_conversational", "public_speaker": "pooja", "detector": "year", "trials": 20,
        "fail_rule": "The verbatim transcript does not have the year as a number (બે હજાર છવ્વીસ).",
        "latest_only": True,
    },
    {
        "id": "bug12-gujarati-year-words", "bug_id": 12, "title": "The year written in words",
        "text": shield_text(_YEAR, "gu-IN")["cleaned"].replace("2026", "બે હજાર છવ્વીસ"),
        "language_code": "gu-IN", "speaker": "pooja_gu_conversational", "public_speaker": "pooja",
        "detector": "year", "trials": 20, "latest_only": True,
        "fail_rule": "The verbatim transcript does not have the year as a number (બે હજાર છવ્વીસ).",
    },
]  # fmt: skip
_BY_ID = {case["id"]: case for case in CASES}


def wilson(failures: int, n: int) -> list[float]:
    """The 95% Wilson score interval of a rate."""
    if not n:
        return [0.0, 1.0]
    p, z2 = failures / n, Z * Z
    middle = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return [round(max(0.0, middle - half), 4), round(min(1.0, middle + half), 4)]


def percentile(values: list[int], q: float) -> int | None:
    """Nearest rank, so it is always a latency that was measured."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)] if ordered else None


def heard_code(transcript: str) -> str:
    """What was said between "your order" and the first number."""
    words = metrics.normalize(transcript).split()
    start = words.index("order") + 1 if "order" in words else 0
    numbers = {"zero", "two", "twenty", "oh"}
    end = next((i for i, w in enumerate(words[start:], start) if w in numbers or w[0].isdigit()), len(words))
    return " ".join(words[start:end]).upper()


def failed(case: dict, trial: dict) -> bool:
    if case["detector"] == "buzz":
        return bool(trial["postflight"]["leading_buzz_s"])
    heard = trial["transcript"]
    if case["detector"] == "calm":
        return "<calm>" in metrics.detect_leaked_tags(case["text"], heard)
    if case["detector"] == "ind":
        return heard_code(heard) not in ("I N D", "IND", "I AND D")
    return bool(metrics.missed_entities({"2026": _YEAR_FORMS}, heard))


def scrub(text: str, settings: config.Settings) -> str:
    return _UNRELEASED.sub(LATEST, settings.scrub(text))


# --- live --------------------------------------------------------------------


async def _patiently(call, *args, **options):
    """Retry when Sarvam is busy. Returns the answer and how many times it was asked."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await call(*args, **options), attempt
        except sarvam.SarvamError as error:
            if error.status_code not in RETRY_STATUS or attempt == MAX_ATTEMPTS:
                raise
            await asyncio.sleep(min(30, 2**attempt))


async def _trial(case: dict, model: str, number: int, settings: config.Settings, folder: Path) -> dict:
    row = {"case": case["id"], "model": model, "trial": number, "at": datetime.now(UTC).isoformat()}
    speaker = case["public_speaker"] if model == "bulbul:v3" else case["speaker"]  # v3 has its own voices
    try:
        speech, attempts = await _patiently(
            sarvam.synthesize, case["text"], case["language_code"], speaker, settings,
            model=None if model == LATEST else model,
        )  # fmt: skip
        row["clip"] = uuid.uuid4().hex
        (folder / f"{row['clip']}.wav").write_bytes(speech.audio)
        heard, _ = await _patiently(
            sarvam.transcribe, speech.audio, case["text"], case["language_code"], settings, mode="verbatim"
        )
    except sarvam.SarvamError as error:
        return row | {"error": scrub(error.message, settings), "status": error.status_code}
    return row | {
        "speaker": speaker, "tts_latency_ms": speech.latency_ms, "tts_attempts": attempts,
        "request_id": speech.request_id, "warnings": [scrub(w, settings) for w in speech.warnings],
        "transcript": scrub(heard.text, settings), "postflight": postflight.check(speech.audio),
    }  # fmt: skip


def read_trials(path: Path) -> list[dict]:
    """The last row of every trial, so a repeated one replaces its error."""
    lines = path.read_text().splitlines() if path.exists() else []
    rows = [json.loads(line) for line in lines]
    return list({(row["case"], row["model"], row["trial"]): row for row in rows}.values())


def plan(limit: int | None, baseline: int) -> list[tuple[dict, str, int]]:
    jobs = [(c, LATEST, n) for c in CASES for n in range(min(c["trials"], limit or c["trials"]))]
    count = min(baseline, limit or baseline)
    jobs += [(c, m, n) for m in PUBLIC_MODELS for c in CASES if "latest_only" not in c for n in range(count)]
    return jobs


async def run(folder: Path, workers: int, limit: int | None, baseline: int) -> None:
    settings = config.get_settings()
    if not settings.live_configured:
        sys.exit("The API key or the model ID is missing from .env.local.")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "trials.jsonl"
    done = {(r["case"], r["model"], r["trial"]) for r in read_trials(path) if "error" not in r}
    queue = [job for job in plan(limit, baseline) if (job[0]["id"], job[1], job[2]) not in done]
    print(f"{len(done)} trials saved, {len(queue)} to go", flush=True)
    gate = asyncio.Semaphore(workers)

    async def one(case: dict, model: str, number: int) -> None:
        async with gate:
            row = await _trial(case, model, number, settings, folder)
        with path.open("a") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
        verdict = row.get("error") or ("FAIL" if failed(case, row) else "ok")
        print(f"{model} {case['id']} {number}: {verdict} {row.get('transcript', '')[:90]}", flush=True)

    await asyncio.gather(*(one(*job) for job in queue))


# --- scoring -----------------------------------------------------------------


def summarize(case: dict, rows: list[dict]) -> dict:
    good = sorted((r for r in rows if "error" not in r), key=lambda r: r["trial"])
    failures = [r for r in good if failed(case, r)]
    latencies = [r["tts_latency_ms"] for r in good]
    reference = _PROBES["codes-en"]["spoken"] if case["detector"] == "ind" else metrics.strip_tags(case["text"])
    result = {
        "speaker": good[0]["speaker"] if good else None,
        "trials": len(good),
        "failures": len(failures),
        "label": f"{len(failures)}/{len(good)}",
        "fail_rate": round(len(failures) / len(good), 4) if good else None,
        "wilson_95": wilson(len(failures), len(good)),
        "errors": len(rows) - len(good),
        "latency_ms": {"p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95)},
        "retried_trials": sum(r["tts_attempts"] > 1 for r in good),
        "trials_with_api_warnings": sum(bool(r["warnings"]) for r in good),
        "heard": [{"transcript": t, "count": n} for t, n in Counter(r["transcript"] for r in good).most_common(5)],
        "failing_request_ids": [r["request_id"] for r in failures[:5]],
    }
    if errors := sorted({r["error"] for r in rows if "error" in r}):
        result["error_messages"] = errors
    detail = {}
    if case["detector"] == "buzz":
        buzz = [r["postflight"]["leading_buzz_s"] for r in failures]
        statuses = Counter(r["postflight"]["status"] for r in good)
        detail = {
            "dsp_failures": statuses["fail"],  # the buzz, or audible clipping, or no sound
            "failures_at_zero_wer": sum(metrics.wer(reference, r["transcript"]) == 0 for r in failures),
            "buzz_s": {"min": min(buzz), "median": round(statistics.median(buzz), 3), "max": max(buzz)}
            if buzz else None,
            "duration_s": {"min": min(d := [r["postflight"]["duration_s"] for r in good]),
                           "median": round(statistics.median(d), 3), "max": max(d)} if good else None,
        }  # fmt: skip
    elif case["detector"] == "calm":
        leaks = [metrics.detect_leaked_tags(case["text"], r["transcript"]) for r in good]
        detail = {"leaks_by_tag": {tag: sum(tag in found for found in leaks)
                                   for tag in metrics.extract_tags(case["text"])}}  # fmt: skip
    elif case["detector"] == "ind":
        detail = {"heard_as": dict(Counter(heard_code(r["transcript"]) for r in good).most_common())}
    return result | detail


def export(folder: Path) -> dict:
    trials = read_trials(folder / "trials.jsonl")
    cases = []
    for case in CASES:
        models = {}
        for model in (LATEST, *PUBLIC_MODELS):
            rows = [r for r in trials if r["case"] == case["id"] and r["model"] == model]
            if rows:
                models[model] = summarize(case, rows)
        kept = ("id", "bug_id", "title", "language_code", "text", "fail_rule")
        cases.append({key: case[key] for key in kept} | {"models": models})
    return {
        "schema_version": "1.0",
        "recorded_from": min(r["at"] for r in trials),
        "recorded_to": max(r["at"] for r in trials),
        "models": {"latest_tts": LATEST, "public_baselines": list(PUBLIC_MODELS), "asr": config.ASR_MODEL},
        "method": {
            "interval": "95% Wilson score interval",
            "latency": "Wall time of the last synthesis attempt from one client, with several requests in flight.",
            "caveats": [
                "One script and one voice per bug, so a rate holds for that pair and not for the model.",
                "Public models have other voices, so differences between models include the voice.",
                "Bugs 1, 7 and 12 are judged from a Saaras transcript, which can itself be wrong.",
            ],
        },
        "cases": cases,
    }


def save_pair(folder: Path, data: dict) -> None:
    """One typical clip of each arm of Bug 12, for the site."""
    trials = read_trials(folder / "trials.jsonl")
    pair = {}
    for half in ("before", "after", "words"):
        case = _BY_ID[f"bug12-gujarati-year-{half}"]
        rows = sorted((r for r in trials if r["case"] == case["id"] and r["model"] == LATEST and "error" not in r),
                      key=lambda r: r["trial"])  # fmt: skip
        # The result that most clips had, so that the pair does not show an exception.
        usual = 2 * sum(failed(case, r) for r in rows) >= len(rows)
        row = next(r for r in rows if failed(case, r) is usual)
        name = f"bug12-{half}.wav"
        (config.BACKEND_DIR / "static").mkdir(exist_ok=True)
        (config.BACKEND_DIR / "static" / name).write_bytes((folder / f"{row['clip']}.wav").read_bytes())
        pair[half] = {
            "audio_url": f"/{name}", "year_read_wrong": usual, "script": case["text"], "transcript": row["transcript"],
            "speaker": row["speaker"], "request_id": row["request_id"],
            "duration_s": row["postflight"]["duration_s"],
        }  # fmt: skip
    data["bug12_clips"] = pair


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="agree to paid calls")
    parser.add_argument("--export", action="store_true", help="only score the saved trials")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--baseline", type=int, default=10, help="trials per script on each public model")
    parser.add_argument("--limit", type=int, help="at most this many trials per script, for a dry run")
    parser.add_argument("--folder", type=Path, default=config.DATA_DIR / "repeats")
    options = parser.parse_args()
    if not (options.live or options.export):
        sys.exit("This uses paid credits. Add --live to go ahead.")
    if options.live:
        asyncio.run(run(options.folder, options.workers, options.limit, options.baseline))
    if options.limit:
        return
    data = export(options.folder)
    save_pair(options.folder, data)
    text = scrub(json.dumps(data, ensure_ascii=False, indent=2), config.get_settings())
    EVIDENCE.write_text(text + "\n")
    for case in data["cases"]:
        for model, result in case["models"].items():
            low, high = result["wilson_95"]
            print(f"{case['id']:28} {model:16} {result['label']:>6}  [{low:.1%}, {high:.1%}]")


if __name__ == "__main__":
    main()
