"""The findings as data: probes in categories, the bugs they showed, and coverage by language.

The runs are saved evidence, word for word from the live API, in five evidence files. Scores are
worked out here, so they always match metrics.py. The bugs themselves are in bug_catalog.py.
"""

import json
from functools import cache
from pathlib import Path

from . import config, metrics, store
from .bug_catalog import FINDINGS, HERO_BUGS, WHAT_HELD_UP
from .catalog import ALL_PROBES, LANGUAGES

EVIDENCE = {
    suite: Path(__file__).with_name(f"evidence_{suite}.json")
    for suite in ("day1", "day2", "astra", "neon", "validation")
}
POSTFLIGHT_FILE = Path(__file__).with_name("evidence_postflight.json")
COMPARISON_FILE = Path(__file__).with_name("evidence_comparison.json")
REPEATS_FILE = Path(__file__).with_name("evidence_repeats.json")
_PROBES = {probe["id"]: probe for probe in ALL_PROBES} | {
    "external-tag-markdown": {"symbols": {"_": "underscore"}},
}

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
    ("punctuation", 2, "Punctuation", "Ellipses, dashes, capitals and “?!” in one voice."),
    ("boundary", 2, "Very short and very long", "One word, one sound tag, and 500 characters."),
    ("determinism", 2, "Same request, three times", "One Hinglish script, sent again unchanged."),
    ("speaker", 2, "Same Hinglish script, other voices", "A shout, a laugh and a whisper in 3 voices."),
    ("non_devanagari_expressive", 2, "Five tags in 8 languages", "Every script outside Devanagari."),
    ("native_numerals", 2, "Native numerals", "१२, ১২, ૧૨ and ௧௨ next to 350 in the same clip."),
    ("external_validation", 2, "Cases from another bench", "Markup cases of ChaosVoice, run again here."),
]



def _status(run: dict) -> str:
    """fail: something was said or translated wrongly. warn: look at it. pass: clean."""
    audio = (run["postflight"] or {}).get("status")
    if run["tag_leaks"] or run["missed_entities"] or run["lost_tags"] or audio == "fail":
        return "fail"
    if audio == "warn":
        return "warn"
    if run["suite"] == "neon":
        # Every clip has the harmless <excited> warning, and a numeral costs WER however it is read.
        return "pass" if run["entities_checked"] or run["adjusted_wer"] <= 0.1 else "warn"
    return "warn" if run["warnings"] or run["adjusted_wer"] > 0.1 else "pass"


def _row(saved: dict, suite: str) -> dict:
    probe = _PROBES.get(saved["probe_id"], {})
    text, transcript = saved["raw_text"], saved["asr_transcript"]
    scores = store.score(text, transcript, probe.get("spoken"))
    symbols = {written: [words] for written, words in probe.get("symbols", {}).items()}
    silent = metrics.missed_entities(symbols, transcript)
    entities = probe.get("entities", {})
    recorded = saved.get("scores") or {}  # the Neon suite kept its own check of the numerals
    # A local Whisper transcript is saved where Saaras did not write what was said.
    spoken = saved.get("whisper_transcript") or saved.get("verbatim_transcript")
    kept = metrics.extract_tags(text)
    run = {
        "probe_id": saved["probe_id"],
        "run_id": saved["id"],
        "day": 1 if suite == "day1" else 2,
        "suite": suite,
        "category": "external_validation" if suite == "validation" else saved["category"],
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
        "entities_checked": recorded.get("entities_checked", list(entities)),
        "missed_entities": recorded.get(
            "missed_entities", metrics.missed_entities(entities, spoken or "")
        ),
        "warnings": saved["warnings"],
        "tts_latency_ms": saved["tts_latency_ms"],
        "asr_latency_ms": saved["asr_latency_ms"],
        "request_id": saved["request_id"],
        "created_at": saved["created_at"],
        "postflight": _postflight().get(saved["id"]),
        "cross_product": saved.get("cross_product"),
    }
    return {**run, "status": _status(run)}


def save_evidence(rows: list[dict]) -> None:
    """Put new runs in the Day 2 archive, each in place of the last run of the same probe."""
    path = EVIDENCE["day2"]
    saved = {row["probe_id"]: row for row in json.loads(path.read_text())}
    saved |= {row["probe_id"]: row for row in rows}
    path.write_text(json.dumps(list(saved.values()), ensure_ascii=False, indent=2) + "\n")


@cache
def _postflight() -> dict[str, dict]:
    """The audio check of every saved clip, by clip ID."""
    return json.loads(POSTFLIGHT_FILE.read_text()) if POSTFLIGHT_FILE.exists() else {}


@cache
def _rows() -> list[dict]:
    rows: dict[str, dict] = {}
    for suite, path in EVIDENCE.items():
        for saved in json.loads(path.read_text()):
            if saved["probe_id"] in rows:  # a clip that a later suite sent to more products
                rows[saved["probe_id"]]["cross_product"] = saved.get("cross_product")
            else:
                rows[saved["probe_id"]] = _row(saved, suite)
    return list(rows.values())


def saved_runs() -> list[dict]:
    return _rows()


def leak_regions(probe_id: str) -> list[dict]:
    """Where a clip reads markup aloud, over all bugs."""
    return [region for bug in FINDINGS for region in bug.get("regions", {}).get(probe_id, [])]


def evidence_clip_ids() -> list[str]:
    return [row["run_id"] for row in _rows()]


@cache
def _findings() -> list[dict]:
    """The bugs, with the counts that come from Postflight filled in."""
    reports = _postflight().values()
    counts = {
        "clips": len(reports),
        "gap_clips": sum(bool(report["dead_air_gaps"]) for report in reports),
        "peak_clips": sum(bool(report["clipped_samples"]) for report in reports),
    }
    return [
        {**bug, **{key: bug[key].format(**counts) for key in ("actual", "clips") if bug.get("measured")}}
        for bug in FINDINGS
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


def _audio_url(row: dict) -> str | None:
    # A clip is only offered if this server has it: clips are not in git.
    return f"/api/clips/{row['run_id']}.wav" if store.clip_path(row["run_id"]) else None


def matrix() -> dict:
    rows = [{**row, "audio_url": _audio_url(row)} for row in _rows()]
    by_probe = {row["probe_id"]: row for row in rows}
    categories = []
    for category, day, title, description in _CATEGORIES:
        runs = [row for row in rows if row["category"] == category]
        categories.append(
            {
                "id": category,
                "day": day,
                "suite": runs[0]["suite"],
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
                **{key: value for key, value in finding.items() if key not in ("regions", "chain")},
                "request_ids": [by_probe[probe]["request_id"] for probe in finding["probes"]],
            }
            for finding in _findings()
        ],
        "totals": _summary(rows),
    }


# --- the bug list ------------------------------------------------------------


def _regions(bug: dict, row: dict) -> list[dict]:
    """The places that show the bug. Those of Postflight only count for a bug about the audio."""
    marked = bug.get("regions", {}).get(row["probe_id"], [])
    if not bug.get("measured"):
        return marked
    kinds = {region["kind"] for region in marked}
    measured = [r for r in (row["postflight"] or {}).get("regions", []) if r["kind"] not in kinds]
    return sorted(marked + measured, key=lambda region: region["start_s"])


def _evidence_clip(bug: dict, row: dict) -> dict:
    return {
        "probe_id": row["probe_id"],
        "title": row["title"],
        "language_code": row["language_code"],
        "speaker": row["speaker"],
        "script": row["script"],
        "transcript": row["transcript"],
        "wer": row["wer"],
        "request_id": row["request_id"],
        "audio_url": _audio_url(row),
        "clip_duration_s": (row["postflight"] or {}).get("duration_s"),
        "waveform_regions": _regions(bug, row),
    }


def bugs() -> dict:
    """The catalog. Each bug has one main clip, and all of its clips in `evidence_clips`.

    `waveform_regions` belong to the main clip. The other clips carry their own.
    """
    by_probe = {row["probe_id"]: row for row in _rows()}
    listed = []
    for bug in _findings():
        clips = {probe: _evidence_clip(bug, by_probe[probe]) for probe in bug["probes"]}
        main = clips[bug.get("lead", bug["probes"][0])]
        chain = {"disagreement_chain": bug["chain"]} if "chain" in bug else {}
        listed.append(
            {
                "id": bug["number"],
                "slug": bug["id"],
                "title": bug["title"],
                "severity": bug["severity"],
                "products": bug.get("products", [bug["product"]]),
                "clip_count_label": bug["clips"],
                "shield_coverage": bug["shield"],
                "source_suite": bug["suite"],
                "summary": bug["summary"],
                "expected": bug["expected"],
                "actual": bug["actual"],
                "audio_url": main["audio_url"],
                "clip_duration_s": main["clip_duration_s"],
                "waveform_regions": main["waveform_regions"],
                "request_ids": [clip["request_id"] for clip in clips.values()],
                "workaround": bug["workaround"],
                "suggested_fix": bug["suggested_fix"],
                **chain,
                "main_probe_id": main["probe_id"],
                "evidence_clips": list(clips.values()),
            }
        )
    severities = [bug["severity"] for bug in listed]
    return {
        "summary": {
            "total_bugs": len(listed),
            **{severity: severities.count(severity) for severity in ("high", "medium", "low")},
            "products_count": len({product for bug in listed for product in bug["products"]}),
            "total_clips": len(_rows()),
            "what_held_up": WHAT_HELD_UP,
        },
        "hero_bug_ids": HERO_BUGS,
        "bugs": listed,
    }


def comparison() -> dict:
    """Two saved studies: one run per script on two models, and up to 50 runs of four bugs."""
    repeats = json.loads(REPEATS_FILE.read_text())
    for clip in repeats["bug12_clips"].values():
        if not (config.STATIC_DIR / clip["audio_url"].lstrip("/")).is_file():
            clip["audio_url"] = None  # not in git, so this server may not have it
    return {"comparison": json.loads(COMPARISON_FILE.read_text()), "repeats": repeats}


# --- coverage by language ----------------------------------------------------

# The two long scripts carry five tags each, as the scripts of the Neon suite do.
_EXPRESSIVE = {"hi-IN": "long-hi", "en-IN": "long-en"} | {
    f"{code}-IN": f"neon-expr-{code}" for code in ("bn", "ta", "te", "gu", "kn", "ml", "pa", "od")
}
_NUMERALS = {f"{code}-IN": f"neon-num-{code}" for code in ("hi", "bn", "gu", "ta")}


def languages() -> dict:
    """What was tested in each language, and how it went. An untested cell says so."""
    by_probe = {row["probe_id"]: row for row in _rows()}
    baseline = {r["language_code"]: r for r in by_probe.values() if r["category"] == "language_baseline"}

    def cell(row: dict | None, untested: str = "") -> dict:
        if row is None:
            return {"status": "not_tested", **({"note": untested} if untested else {})}
        gaps = (row["postflight"] or {}).get("dead_air_gaps", [])
        notes = [f"{gap['duration_ms']} ms of silence inside the clip" for gap in gaps]
        if row["tag_leaks"] or row["missed_entities"]:
            status = "fail"
        else:
            status = "warn" if gaps or row["adjusted_wer"] > 0.1 else "pass"
        note = {"note": ". ".join(notes)} if notes else {}
        return {"status": status, "wer": row["wer"], "leaks": len(row["tag_leaks"]),
                "probe_id": row["probe_id"], **note}  # fmt: skip

    def numerals(code: str) -> dict:
        row = by_probe.get(_NUMERALS.get(code, ""))
        if row is None:
            note = "English has no numerals of its own." if code == "en-IN" else ""
            return cell(None, note)
        missed, checked = row["missed_entities"], row["entities_checked"]
        note = f"Misread {', '.join(missed)}" if missed else f"All {len(checked)} numbers read correctly"
        return {"status": "fail" if missed else "pass", "note": note, "probe_id": row["probe_id"]}

    return {
        "languages": [
            {
                "code": language["code"],
                "name": language["name"],
                "native_name": language["native_name"],
                "baseline": cell(baseline.get(language["code"])),
                "expressive_tags": cell(by_probe.get(_EXPRESSIVE.get(language["code"], ""))),
                "native_numerals": numerals(language["code"]),
            }
            for language in LANGUAGES
        ]
    }


# --- the report --------------------------------------------------------------

_COVERAGE = {
    "fixes": "The Preflight Shield removes the cause before synthesis.",
    "warns": "The Preflight Shield warns about it before synthesis.",
    "postflight": "The Postflight audio check finds it after synthesis.",
    "unfixable": "Neither check can help. It needs a fix in the model or product.",
}


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _code(text: str) -> str:
    """Inline code, so that tags and Markdown in a script show as they are."""
    return f"`{_cell(text)}`" if text else "(nothing heard)"


def _escape(text: str) -> str:
    return text.replace("<", "\\<").replace("*", "\\*").replace("_", "\\_")


def dossier() -> str:
    """Every bug as one Markdown report."""
    data = bugs()
    totals = data["summary"]
    lines = [
        "# Sarvam Voice Lab: bug report",
        "",
        f"**{totals['total_bugs']} bugs: {totals['high']} high, {totals['medium']} medium and "
        f"{totals['low']} low, in {totals['products_count']} products.** They come from "
        f"{totals['total_clips']} saved probe clips (25–26 December 2026) plus a 320-trial "
        f"repeat study (28 December 2026).",
        "",
        "| # | Severity | Product | Bug | Seen in |",
        "| --- | --- | --- | --- | --- |",
        *(
            f"| {bug['id']} | {bug['severity'].title()} | {', '.join(bug['products'])} | "
            f"{_escape(bug['title'])} | {bug['clip_count_label']} |"
            for bug in data["bugs"]
        ),
        "",
        "## What held up",
        "",
        *(f"- {line}" for line in totals["what_held_up"]),
    ]
    for bug in data["bugs"]:
        lines += [
            "",
            f"## Bug {bug['id']} ({bug['severity'].title()}): {_escape(bug['title'])}",
            "",
            _escape(bug["summary"]),
            "",
            f"- **Products:** {', '.join(bug['products'])}",
            f"- **Seen in:** {bug['clip_count_label']}",
            f"- **Expected:** {_escape(bug['expected'])}",
            f"- **Actual:** {_escape(bug['actual'])}",
            f"- **Workaround:** {_escape(bug['workaround'])}",
            f"- **Suggested fix:** {_escape(bug['suggested_fix'])}",
            f"- **In this app:** {_COVERAGE[bug['shield_coverage']]}",
        ]
        if chain := bug.get("disagreement_chain"):
            lines += ["", "| Stage | Output | Result |", "| --- | --- | --- |"]
            lines += [
                f"| {step['stage']} | {_cell(_escape(step['output']))} | "
                f"{step['status']}{': ' + step['note'] if 'note' in step else ''} |"
                for step in chain
            ]
        lines += ["", "| Script | Heard | Voice | TTS request ID |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {_code(clip['script'])} | {_code(clip['transcript'])} | "
            f"`{clip['speaker']}`, {clip['language_code']} | `{clip['request_id']}` |"
            for clip in bug["evidence_clips"]
        ]
        lines += [
            f"- `{clip['probe_id']}`, {region['start_s']:.2f} to {region['end_s']:.2f} s: "
            f"{_escape(region['label'])}"
            for clip in bug["evidence_clips"]
            for region in clip["waveform_regions"]
        ]
    if REPEATS_FILE.is_file():
        repeats = json.loads(REPEATS_FILE.read_text())
        lines += [
            "",
            "## Repeat study (320 fresh trials, 28 December 2026)",
            "",
            "| Bug | Case | Latest TTS (95% Wilson CI) | `bulbul:v3` | `bulbul:v4-flash` |",
            "| --- | --- | --- | --- | --- |",
        ]
        for case in repeats.get("cases", []):
            models = case.get("models", {})
            latest = models.get("Latest TTS")
            if not latest:
                continue
            lo, hi = latest["wilson_95"]
            latest_cell = f"**{latest['label']}** [{lo:.1%}–{hi:.1%}]"
            v3 = models.get("bulbul:v3", {}).get("label", "—")
            v4f = models.get("bulbul:v4-flash", {}).get("label", "—")
            lines.append(
                f"| #{case['bug_id']} | {_escape(case['title'])} | {latest_cell} | {v3} | {v4f} |"
            )
    return "\n".join(lines) + "\n"
