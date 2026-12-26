"""The findings of both days as data: probes in categories, and the bugs they showed.

The runs are saved evidence, word for word from the live API, in evidence_day1.json and
evidence_day2.json. Scores are worked out here, so they always match metrics.py.
"""

import json
from functools import cache
from pathlib import Path

from . import metrics, store
from .catalog import ALL_PROBES

EVIDENCE = {
    "day1": Path(__file__).with_name("evidence_day1.json"),
    "day2": Path(__file__).with_name("evidence_day2.json"),
}
_PROBES = {probe["id"]: probe for probe in ALL_PROBES}

_CATEGORIES = [
    ("language_baseline", 1, "11-language baseline", "One expressive script per language."),
    ("unsupported_tags", 1, "Unsupported tags", "Tags that the voice does not know."),
    ("tag_stacking", 2, "Tag stacking", "Emotion tags in a row, repeated sounds, closing tags."),
    ("code_switching", 2, "Code-switching", "Hinglish, Tanglish and Benglish in one sentence."),
    ("numbers_currency", 2, "Numbers and currency", "₹ amounts, dates, times, UPI, EMI and IST."),
    ("markup", 2, "Markup from an LLM", "Markdown, HTML, wrong case, empty and unclosed tags."),
    ("indian_entities", 2, "OTPs, UPI IDs and codes", "OTPs, phone numbers, order codes, GSTIN, paise."),
    ("cross_speaker", 2, "Same script, other voices", "One contact script in three voices."),
    ("language_mismatch", 2, "Wrong language code", "Hindi sent as en-IN, and English as hi-IN."),
    ("long_form", 2, "Long scripts", "Five sentences and four emotions, ending on a sound tag."),
    ("translation", 2, "Mayura to speech", "A tagged payment script, translated and then spoken."),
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
    {
        "id": "codes-misspelled",
        "number": 7,
        "day": 2,
        "severity": "high",
        "category": "indian_entities",
        "product": "Bulbul",
        "title": "Letters in order codes and UPI IDs are swapped or added",
        "expected": "IND-2026-049 is spelled I N D, and demo@okicici ends in I C I C I.",
        "actual": "IND was spoken as “I D N” in 3 clips and “I D A” in 1, out of 5. One clip in 4 "
        "ended the UPI ID in “I C I C I C”. All digits were right, and `warnings` was empty.",
        "workaround": "Show codes and UPI IDs on screen or by SMS. Transcribe spoken ones before "
        "playing them.",
        "probes": ["contact-en", "contact-en-male", "contact-en-female", "codes-en"],
        "live_probes": [],  # a live check looks for spoken tags, and these have none
    },
    {
        "id": "markup-spoken",
        "number": 8,
        "day": 2,
        "severity": "high",
        "category": "markup",
        "product": "Bulbul",
        "title": "Markdown headings, HTML tags and empty brackets are spoken",
        "expected": "Markup is dropped, as **, *, - and [] are, or `warnings` names it.",
        "actual": "## was heard as “hashtag hashtag”, <b> as “less than b greater than” and <> as “less "
        "than greater than”. At most, `warnings` said that some audio could not be quality-checked.",
        "workaround": "Turn LLM output into plain text before synthesis.",
        "probes": ["markdown-en", "malformed-tags-en"],
        "live_probes": ["markdown-en"],
    },
    {
        "id": "numbers-follow-language-code",
        "number": 9,
        "day": 2,
        "severity": "medium",
        "category": "language_mismatch",
        "product": "Bulbul",
        "title": "Numbers are read in the language of the code, not of the sentence",
        "expected": "₹12,450 is read in the language of the words around it.",
        "actual": "A Hindi sentence sent as en-IN said “twelve thousand four hundred and fifty rupees” "
        "and “three दिन”. An English one sent as hi-IN said “बारह हज़ार चार सौ पचास” and “तीन days”.",
        "workaround": "Detect the language of every reply and send that code, or write numbers as words.",
        "probes": ["hindi-as-english", "english-as-hindi"],
    },
    {
        "id": "saaras-translates-numbers",
        "number": 10,
        "day": 2,
        "severity": "medium",
        "category": "language_mismatch",
        "product": "Saaras",
        "title": "Verbatim mode writes Hindi numbers as English ones",
        "expected": "`verbatim` writes the words that were said.",
        "actual": "Saaras (en-IN, verbatim) wrote “twelve thousand four hundred fifty” and “three days” "
        "where the clip says the numbers in Hindi. The clip scored 0% WER.",
        "workaround": "Check clips with mixed languages by ear or with a second ASR.",
        "probes": ["english-as-hindi"],
    },
    {
        "id": "mayura-drops-tags",
        "number": 11,
        "day": 2,
        "severity": "medium",
        "category": "translation",
        "product": "Mayura",
        "title": "Mayura deletes the voice's tags",
        "expected": "<happy> and [LAUGH] come back unchanged, or the response says that they are gone.",
        "actual": "Both tags were missing from the Tamil and the Bengali translation. The amount, UPI "
        "and the OTP survived.",
        "workaround": "Replace tags with numbered markers, and put them back after the translation.",
        "probes": ["mayura-ta", "mayura-bn"],
    },
]  # fmt: skip


def _status(run: dict) -> str:
    """fail: something was said or translated wrongly. warn: look at it. pass: clean."""
    if run["tag_leaks"] or run["missed_entities"] or run["lost_tags"]:
        return "fail"
    return "warn" if run["warnings"] or run["adjusted_wer"] > 0.1 else "pass"


def _row(saved: dict, day: int) -> dict:
    probe = _PROBES.get(saved["probe_id"], {})
    text, transcript = saved["raw_text"], saved["asr_transcript"]
    scores = store.score(text, transcript, probe.get("spoken"))
    symbols = {written: [words] for written, words in probe.get("symbols", {}).items()}
    silent = metrics.missed_entities(symbols, transcript)
    entities = probe.get("entities", {})
    # A local Whisper transcript is saved where Saaras did not write what was said.
    spoken = saved.get("whisper_transcript") or saved.get("verbatim_transcript")
    kept = metrics.extract_tags(text)
    run = {
        "probe_id": saved["probe_id"],
        "run_id": saved["id"],
        "day": day,
        "category": saved["category"],
        "title": saved["title"],
        "language_code": saved["language_code"],
        "speaker": saved["speaker"],
        "script": text,
        "expected_text": probe.get("spoken") or metrics.strip_tags(text),
        "transcript": transcript,
        "verbatim_transcript": saved.get("verbatim_transcript"),
        "whisper_transcript": saved.get("whisper_transcript"),
        "note": saved.get("note", ""),
        "wer": scores["wer"],
        "adjusted_wer": scores["adjusted_wer"],
        "cer": scores["cer"],
        "tag_leaks": scores["leaked_tags"] + [s for s in symbols if s not in silent],
        "lost_tags": [tag for tag in metrics.extract_tags(probe.get("source", "")) if tag not in kept],
        "entities_checked": list(entities),
        "missed_entities": metrics.missed_entities(entities, spoken or ""),
        "warnings": saved["warnings"],
        "tts_latency_ms": saved["tts_latency_ms"],
        "asr_latency_ms": saved["asr_latency_ms"],
        "request_id": saved["request_id"],
        "created_at": saved["created_at"],
    }
    return {**run, "status": _status(run)}


def save_evidence(rows: list[dict]) -> None:
    """Put new runs in the Day 2 archive, each in place of the last run of the same probe."""
    path = EVIDENCE["day2"]
    saved = {row["probe_id"]: row for row in json.loads(path.read_text())}
    saved |= {row["probe_id"]: row for row in rows}
    path.write_text(json.dumps(list(saved.values()), ensure_ascii=False, indent=2) + "\n")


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
