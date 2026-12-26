"""The findings of both days as data: probes in categories, and the bugs they showed.

The runs are saved evidence, word for word from the live API, in evidence_day1.json and
evidence_day2.json. Scores are worked out here, so they always match metrics.py.
"""

import json
from functools import cache
from pathlib import Path

from . import metrics, store
from .catalog import STRESS_PROBES

EVIDENCE = {
    "day1": Path(__file__).with_name("evidence_day1.json"),
    "day2": Path(__file__).with_name("evidence_day2.json"),
}
_PROBES = {probe["id"]: probe for probe in STRESS_PROBES}

_CATEGORIES = [
    ("language_baseline", 1, "11-language baseline", "One expressive script per language."),
    ("unsupported_tags", 1, "Unsupported tags", "Tags that the voice does not know."),
    ("tag_stacking", 2, "Tag stacking", "Emotion tags in a row, repeated sounds, closing tags."),
    ("code_switching", 2, "Code-switching", "Hinglish, Tanglish and Benglish in one sentence."),
    ("numbers_currency", 2, "Numbers and currency", "₹ amounts, dates, times, UPI, EMI and IST."),
]

FINDINGS = [
    {
        "id": "unsupported-tags-spoken",
        "number": 1,
        "day": 1,
        "severity": "high",
        "category": "unsupported_tags",
        "product": "Bulbul",
        "title": "Unsupported tags are spoken without a warning",
        "expected": "An unknown tag is dropped or mapped, and `warnings` says so.",
        "actual": "All four unknown tags were read out loud, brackets included. `warnings` was empty.",
        "workaround": "Remove every tag outside the supported list before synthesis.",
        "probes": ["en-leak-probe"],
    },
    {
        "id": "romanized-hinglish-wer",
        "number": 2,
        "day": 1,
        "severity": "medium",
        "category": "code_switching",
        "product": "Saaras",
        "title": "Romanized Hinglish does not match Saaras' Devanagari",
        "expected": "Correct speech scores close to 0% WER.",
        "actual": "Hindi typed in Latin letters scored 43 to 45% WER, because Saaras writes it in "
        "Devanagari.",
        "workaround": "Write Hindi words in Devanagari and English words in Latin letters.",
        "probes": ["hinglish-romanized", "hinglish-romanized-tidy", "hinglish-mixed-script",
                   "hinglish-mixed-script-2"],
    },
    {
        "id": "punjabi-spelling",
        "number": 3,
        "day": 1,
        "severity": "low",
        "category": "language_baseline",
        "product": "Saaras",
        "title": "Punjabi spelling variants count as word errors",
        "expected": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ matches itself.",
        "actual": "Saaras wrote ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ, which cost 13.3% WER.",
        "workaround": "Prefer CER for short Indic scripts.",
        "probes": ["pa-mela"],
    },
    {
        "id": "closing-sound-tags-spoken",
        "number": 4,
        "day": 2,
        "severity": "high",
        "category": "tag_stacking",
        "product": "Bulbul",
        "title": "Closing sound tags are spoken without a warning",
        "expected": "[/LAUGH] is ignored like </whisper> is, or `warnings` names it.",
        "actual": "Heard as “By LA” or “By” in 3 of 3 clips, with 2 voices. `warnings` was empty.",
        "workaround": "Remove tags that match \\[\\s*/[^\\]]*\\] before synthesis.",
        "probes": ["closing-tags-en", "closing-laugh-en", "closing-sigh-en"],
    },
    {
        "id": "english-numbers-inconsistent",
        "number": 5,
        "day": 2,
        "severity": "medium",
        "category": "numbers_currency",
        "product": "Saaras",
        "title": "Saaras writes Hindi numbers as digits but often leaves English ones as words",
        "expected": "`transcribe` writes ₹12,450 and 26 December 2026 in both languages.",
        "actual": "The English receipt came back spelled out in `transcribe` and `codemix` mode. All 7 "
        "values were spoken correctly, yet WER was 96.2%. Other English clips had digits for dates, but "
        "still words for the amount.",
        "workaround": "Compare the values with their spoken forms, not the digits with WER.",
        "probes": ["numbers-en", "numbers-hi"],
    },
    {
        "id": "emotion-tags-do-not-stack",
        "number": 6,
        "day": 2,
        "severity": "low",
        "category": "tag_stacking",
        "product": "Bulbul",
        "title": "Of two emotion tags in a row, only the last one counts",
        "expected": "<whisper> <excited> is an excited whisper, or the docs say that it is not.",
        "actual": "It resolved to <happy>, so the whisper was lost. The API does warn about it.",
        "workaround": "Use one emotion tag per sentence, and check `warnings` for “conflicting tags”.",
        "probes": ["stack-emotions-en"],
    },
]  # fmt: skip


def _status(run: dict) -> str:
    """fail: the voice said something wrong. warn: look at it. pass: clean."""
    if run["tag_leaks"] or run["missed_entities"]:
        return "fail"
    return "warn" if run["warnings"] or run["adjusted_wer"] > 0.1 else "pass"


def _row(saved: dict, day: int) -> dict:
    probe = _PROBES.get(saved["probe_id"], {})
    scores = store.score(saved["raw_text"], saved["asr_transcript"])
    entities = probe.get("entities", {})
    spoken = saved.get("verbatim_transcript")
    run = {
        "probe_id": saved["probe_id"],
        "run_id": saved["id"],
        "day": day,
        "category": saved["category"],
        "title": saved["title"],
        "language_code": saved["language_code"],
        "speaker": saved["speaker"],
        "script": saved["raw_text"],
        "expected_text": metrics.strip_tags(saved["raw_text"]),
        "transcript": saved["asr_transcript"],
        "verbatim_transcript": spoken,
        "wer": scores["wer"],
        "adjusted_wer": scores["adjusted_wer"],
        "cer": scores["cer"],
        "tag_leaks": scores["leaked_tags"],
        "entities_checked": list(entities),
        "missed_entities": metrics.missed_entities(entities, spoken or ""),
        "warnings": saved["warnings"],
        "tts_latency_ms": saved["tts_latency_ms"],
        "asr_latency_ms": saved["asr_latency_ms"],
        "request_id": saved["request_id"],
        "created_at": saved["created_at"],
    }
    return {**run, "status": _status(run)}


@cache
def _rows() -> list[dict]:
    return [
        _row(saved, day)
        for day, path in enumerate(EVIDENCE.values(), start=1)
        for saved in json.loads(path.read_text())
    ]


def _summary(runs: list[dict]) -> dict:
    def mean(key: str) -> float:
        return round(sum(run[key] for run in runs) / len(runs), 4)

    return {
        "runs": len(runs),
        "avg_wer": mean("wer"),
        "avg_adjusted_wer": mean("adjusted_wer"),
        "runs_with_leaks": sum(bool(run["tag_leaks"]) for run in runs),
        "entities_checked": sum(len(run["entities_checked"]) for run in runs),
        "entities_missed": sum(len(run["missed_entities"]) for run in runs),
        "statuses": {s: sum(run["status"] == s for run in runs) for s in ("pass", "warn", "fail")},
    }


def matrix() -> dict:
    # A clip is only offered if this server has it: clips are not in git.
    rows = [
        {**row, "audio_url": f"/api/clips/{row['run_id']}.wav" if store.clip_path(row["run_id"]) else None}
        for row in _rows()
    ]
    by_probe = {row["probe_id"]: row for row in rows}
    categories = []
    for category, day, title, description in _CATEGORIES:
        runs = [row for row in rows if row["category"] == category]
        categories.append(
            {
                "id": category,
                "day": day,
                "title": title,
                "description": description,
                "summary": _summary(runs),
                "runs": runs,
            }
        )
    return {
        "categories": categories,
        "findings": [
            {
                **finding,
                "request_ids": [by_probe[probe]["request_id"] for probe in finding["probes"]],
            }
            for finding in FINDINGS
        ],
        "totals": _summary(rows),
    }
