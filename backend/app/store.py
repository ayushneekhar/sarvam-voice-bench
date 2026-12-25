"""Benchmark runs in SQLite, clips on disk."""

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from . import config

_COLUMNS = (
    "id", "created_at", "language_code", "speaker", "preset_id", "raw_text", "expected_text",
    "asr_transcript", "wer", "cer", "tag_leak_detected", "leaked_tags", "tts_latency_ms",
    "asr_latency_ms", "warnings", "request_id",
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
    request_id TEXT
)
"""
_CLIP_ID = re.compile(r"[0-9a-f]{32}")


def _connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(config.DATA_DIR / "bench.db", timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(_SCHEMA)
    return connection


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


def save_run(run: dict) -> None:
    row = {**run, "leaked_tags": json.dumps(run["leaked_tags"], ensure_ascii=False)}
    row["warnings"] = json.dumps(run["warnings"], ensure_ascii=False)
    placeholders = ", ".join(f":{name}" for name in _COLUMNS)
    with closing(_connect()) as connection, connection:
        connection.execute(
            f"INSERT INTO runs ({', '.join(_COLUMNS)}) VALUES ({placeholders})",
            {name: row[name] for name in _COLUMNS},
        )


def _run(row: sqlite3.Row) -> dict:
    return {
        **dict(row),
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
