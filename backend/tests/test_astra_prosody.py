"""Offline checks. No real credentials, WAVs or network required."""

import json
import struct

import pytest

from app import audio, config
from scripts import stress_astra_prosody as suite


def test_pcm_threshold_tail_and_silence():
    pcm = struct.pack("<4h", -32768, 32735, -32735, 32736) + bytes(232)
    stats = suite.acoustics(audio.pcm_wav(pcm, 1000))
    assert stats["peak"] == 1 and stats["hits_s"] == [0, 0.003]
    assert not stats["silent"] and stats["tail_ms"] == 100
    assert suite.acoustics(audio.pcm_wav(bytes(240), 1000))["silent"]


def test_word_assignment_preserves_nonverbal_clip_and_rejects_gap():
    batch = {
        "params": {"spans": [["laugh", 0, 1], ["hi", 1.25, 2]]},
        "words": [{"text": "Hi.", "start": 1.5, "end": 1.75}],
        "transcript": "Hi.",
        "latency_ms": 100,
        "request_id": "example",
    }
    rows = suite.transcripts([batch])
    assert rows["laugh"]["text"] == ""
    assert rows["hi"]["text"] == "Hi." and rows["hi"]["timings"] == [(0.25, 0.5)]
    batch["words"][0].update(start=1.01, end=1.2)
    with pytest.raises(SystemExit, match="spacer"):
        suite.transcripts([batch])


def test_rejected_attempt_counts_once_and_is_scrubbed(monkeypatch, tmp_path):
    monkeypatch.setattr(suite, "CACHE", tmp_path)
    monkeypatch.setattr(suite, "LIMIT", 1)
    monkeypatch.setattr(config, "get_settings", lambda: config.Settings("fake-key", "example:v0"))
    run = suite.Run(False)
    run.client = object()

    def reject(_):
        raise suite.ApiError(status_code=400, body={"error": {"message": "fake-key Example v0"}})

    result = run.call("tts-one", {}, reject)
    assert result["status"] == 400
    assert "fake-key" not in result["error"] and "Example" not in result["error"]
    assert run.call("tts-one", {}, pytest.fail) == result
    with pytest.raises(SystemExit, match="budget"):
        run.call("tts-two", {}, pytest.fail)


def test_evidence_matches_day2_fields_and_inputs():
    app = config.BACKEND_DIR / "app"
    fields = json.loads((app / "evidence_day2.json").read_text())[0].keys()
    rows = json.loads((app / "evidence_astra.json").read_text())
    assert all(row.keys() == fields for row in rows)
    assert len(suite.LONG) == config.MAX_TEXT_CHARS
    assert [(r["probe_id"], r["raw_text"], r["speaker"]) for r in rows] == [
        (name, text, speaker) for name, _, text, _, speaker in suite.probes() if name != "question"
    ]
