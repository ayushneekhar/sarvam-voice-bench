"""Benchmark runs in SQLite, clips on disk."""

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from . import config, metrics
from .catalog import PROBE_TEXTS, sweep_presets

# benchmark: the controlled baseline, one run per language. probe: unsupported tags.
# community: everything else.
SUITES = ("benchmark", "probe", "community")
# Raise this when the scoring in metrics.py changes: saved runs are then scored again.
_SCORING_VERSION = 2

_COLUMNS = (
    "id", "created_at", "language_code", "speaker", "preset_id", "raw_text", "expected_text",
    "asr_transcript", "wer", "cer", "tag_leak_detected", "leaked_tags", "tts_latency_ms",
    "asr_latency_ms", "warnings", "request_id", "suite", "adjusted_wer",
)  # fmt: skip
_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    language_code TEXT NOT NULL,
    speaker TEXT NOT NULL,
    preset_id TEXT,
    raw_text TEXT NOT NULL,
    expected_text TEXT NOT NULL,
    asr_transcript TEXT NOT NULL,
    wer REAL NOT NULL,
    cer REAL NOT NULL,
    tag_leak_detected INTEGER NOT NULL,
    leaked_tags TEXT NOT NULL,
    tts_latency_ms INTEGER NOT NULL,
    asr_latency_ms INTEGER NOT NULL,
    warnings TEXT NOT NULL,
    request_id TEXT,
    suite TEXT NOT NULL DEFAULT 'community',
    adjusted_wer REAL
)
"""
_CLIP_ID = re.compile(r"[0-9a-f]{32}")


def _connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(config.DATA_DIR / "bench.db", timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(_SCHEMA)
    connection.execute("CREATE TABLE IF NOT EXISTS paid_calls (day TEXT PRIMARY KEY, calls INTEGER)")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS dubs (id TEXT PRIMARY KEY, job_id TEXT NOT NULL, "
        "created_at REAL NOT NULL)"
    )
    if _outdated(connection):
        _migrate(connection)
    return connection


def _names(connection: sqlite3.Connection) -> set[str]:
    return {row["name"] for row in connection.execute("PRAGMA table_info(runs)")}


def _outdated(connection: sqlite3.Connection) -> bool:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    return version < _SCORING_VERSION or not {"suite", "adjusted_wer"} <= _names(connection)


def _migrate(connection: sqlite3.Connection) -> None:
    """Add the newer columns, sort old runs into suites and score every run again."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")  # only one connection may migrate
        if not _outdated(connection):
            return
        names = _names(connection)
        if "adjusted_wer" not in names:
            connection.execute("ALTER TABLE runs ADD COLUMN adjusted_wer REAL")
        if "suite" not in names:
            connection.execute("ALTER TABLE runs ADD COLUMN suite TEXT NOT NULL DEFAULT 'community'")
            _backfill_suites(connection)
        for row in connection.execute("SELECT * FROM runs").fetchall():
            scores = score(row["raw_text"], row["asr_transcript"])
            connection.execute(
                "UPDATE runs SET wer = :wer, cer = :cer, adjusted_wer = :adjusted_wer, "
                "tag_leak_detected = :tag_leak_detected, leaked_tags = :leaked_tags WHERE id = :id",
                {**scores, "leaked_tags": _json(scores["leaked_tags"]), "id": row["id"]},
            )
        connection.execute(f"PRAGMA user_version = {_SCORING_VERSION}")


def _backfill_suites(connection: sqlite3.Connection) -> None:
    for text in PROBE_TEXTS:
        connection.execute("UPDATE runs SET suite = 'probe' WHERE raw_text = ?", (text,))
    # The sweep sends its presets unchanged. The first such run of each is the baseline.
    for preset in sweep_presets():
        connection.execute(
            "UPDATE runs SET suite = 'benchmark' WHERE id = (SELECT id FROM runs WHERE "
            "preset_id = :id AND raw_text = :text AND speaker = :speaker "
            "AND language_code = :language_code ORDER BY created_at LIMIT 1)",
            {key: preset[key] for key in ("id", "text", "speaker", "language_code")},
        )


def _json(value: list[str]) -> str:
    return json.dumps(value, ensure_ascii=False)


def score(raw_text: str, transcript: str, spoken: str | None = None) -> dict:
    """`spoken` is the script in words, for probes that are compared with a verbatim transcript."""
    expected = spoken or metrics.strip_tags(raw_text)
    leaked = metrics.detect_leaked_tags(raw_text, transcript)
    return {
        "wer": metrics.wer(expected, transcript),
        "adjusted_wer": metrics.adjusted_wer(expected, transcript),
        "cer": metrics.cer(expected, transcript),
        "tag_leak_detected": bool(leaked),
        "leaked_tags": leaked,
    }


def suite_of(raw_text: str) -> str:
    """The suite of a public run. Only `promote_baseline` makes benchmark runs."""
    return "probe" if raw_text.strip() in PROBE_TEXTS else "community"


def promote_baseline(run_ids: list[str]) -> None:
    """Make these runs the benchmark suite in place of the current ones."""
    marks = ", ".join("?" * len(run_ids))
    with closing(_connect()) as connection, connection:
        connection.execute("UPDATE runs SET suite = 'community' WHERE suite = 'benchmark'")
        changed = connection.execute(
            f"UPDATE runs SET suite = 'benchmark' WHERE id IN ({marks})", run_ids
        ).rowcount
        if changed != len(run_ids):
            raise ValueError("some of these runs are not in this database")  # rolls back


def count_paid_call(day: str, limit: int) -> bool:
    """Count one call towards the day's cap, or return False if the cap is reached.

    A day may carry a suffix, as in "2026-12-25 dub", to be counted on its own.
    """
    with closing(_connect()) as connection, connection:
        connection.execute("DELETE FROM paid_calls WHERE day < ?", (day[:10],))
        connection.execute("INSERT OR IGNORE INTO paid_calls VALUES (?, 0)", (day,))
        return bool(
            connection.execute(
                "UPDATE paid_calls SET calls = calls + 1 WHERE day = ? AND calls < ?", (day, limit)
            ).rowcount
        )


def save_clip(clip_id: str, audio: bytes) -> None:
    folder = config.DATA_DIR / "clips"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{clip_id}.wav").write_bytes(audio)


def clip_path(clip_id: str) -> Path | None:
    """None unless the ID is one we could have issued, so it can never leave the folder."""
    if not _CLIP_ID.fullmatch(clip_id):
        return None
    path = config.DATA_DIR / "clips" / f"{clip_id}.wav"
    return path if path.is_file() else None


def save_dub(dub_id: str, job_id: str, created_at: float) -> None:
    with closing(_connect()) as connection, connection:
        connection.execute("INSERT INTO dubs VALUES (?, ?, ?)", (dub_id, job_id, created_at))


def get_dub(dub_id: str) -> dict | None:
    with closing(_connect()) as connection:
        row = connection.execute("SELECT * FROM dubs WHERE id = ?", (dub_id,)).fetchone()
        return dict(row) if row else None


def delete_old_dubs(before: float) -> None:
    """Dubs carry a visitor's cloned voice, so they are not kept like the bench clips."""
    with closing(_connect()) as connection, connection:
        old = connection.execute("SELECT id FROM dubs WHERE created_at < ?", (before,)).fetchall()
        for row in old:
            if path := clip_path(row["id"]):
                path.unlink(missing_ok=True)
        connection.execute("DELETE FROM dubs WHERE created_at < ?", (before,))


def save_run(run: dict) -> None:
    row = {**run, "leaked_tags": _json(run["leaked_tags"]), "warnings": _json(run["warnings"])}
    placeholders = ", ".join(f":{name}" for name in _COLUMNS)
    with closing(_connect()) as connection, connection:
        connection.execute(
            f"INSERT INTO runs ({', '.join(_COLUMNS)}) VALUES ({placeholders})",
            {name: row[name] for name in _COLUMNS},
        )


def _run(row: sqlite3.Row) -> dict:
    adjusted = row["adjusted_wer"]
    return {
        **dict(row),
        # Null only if an older version of the app wrote to a migrated database.
        "adjusted_wer": row["wer"] if adjusted is None else adjusted,
        "tag_leak_detected": bool(row["tag_leak_detected"]),
        "leaked_tags": json.loads(row["leaked_tags"]),
        "warnings": json.loads(row["warnings"]),
        "audio_url": f"/api/clips/{row['id']}.wav",
    }


def list_runs() -> list[dict]:
    with closing(_connect()) as connection:
        rows = connection.execute("SELECT * FROM runs ORDER BY created_at DESC, rowid DESC")
        return [_run(row) for row in rows]


def get_run(run_id: str) -> dict | None:
    with closing(_connect()) as connection:
        row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return _run(row) if row else None


def _aggregate(runs: list[dict]) -> dict:
    count = len(runs)

    def mean(key: str, digits: int) -> float:
        return round(sum(run[key] for run in runs) / count, digits) if count else 0.0

    return {
        "total_runs": count,
        "avg_wer": mean("wer", 4),
        "avg_cer": mean("cer", 4),
        "tag_leak_rate": mean("tag_leak_detected", 4),
        "avg_tts_latency_ms": mean("tts_latency_ms", 1),
    }


def summarize(runs: list[dict]) -> dict:
    groups = defaultdict(list)
    for run in runs:
        groups[run["language_code"]].append(run)
    by_language = {code: _aggregate(group) for code, group in sorted(groups.items())}
    return {**_aggregate(runs), "by_language": by_language}


def overview(runs: list[dict]) -> dict:
    """Everything but the runs themselves. `runs` is newest first."""
    suites = {suite: [run for run in runs if run["suite"] == suite] for suite in SUITES}
    leaks = [run for run in suites["probe"] if run["leaked_tags"] and clip_path(run["id"])]
    return {
        "summary": summarize(suites["benchmark"] or runs),
        "all_summary": summarize(runs),
        "suite_counts": {suite: len(members) for suite, members in suites.items()},
        # Most leaked tags. The oldest wins a tie, so new visitors do not change it.
        "featured_leak_run": max(reversed(leaks), key=lambda r: len(r["leaked_tags"]), default=None),
    }
