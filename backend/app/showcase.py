"""Saved live results that a visitor can play for free: Shield proof pairs and a conversation.

Both files hold what the live API returned. Scores and Shield reports are worked out here, so
they always match the code. A clip is only offered if this server has it: clips are not in git.
"""

import json
from functools import cache
from pathlib import Path

from . import findings, metrics, store
from .shield import shield_text

SHIELD_FILE = Path(__file__).with_name("evidence_shield.json")
CONVERSATION_FILE = Path(__file__).with_name("evidence_conversation.json")


@cache
def _load(path: Path) -> dict | list:
    return json.loads(path.read_text())


def _audio_url(clip_id: str) -> str | None:
    return f"/api/clips/{clip_id}.wav" if store.clip_path(clip_id) else None


def shield_examples() -> dict:
    """The same script without and with the Shield, in the same voice, one take each."""
    before_runs = {run["probe_id"]: run for run in findings.saved_runs()}
    examples = []
    for saved in _load(SHIELD_FILE):
        before = before_runs[saved["before_probe_id"]]
        shield = shield_text(before["script"], before["language_code"])
        # Both takes are held against the same words.
        scores = store.score(saved["raw_text"], saved["asr_transcript"], before["expected_text"])
        examples.append(
            {
                "id": saved["probe_id"],
                "title": saved["title"],
                "bug_id": saved["bug_id"],
                "language_code": before["language_code"],
                "speaker": before["speaker"],
                "expected_text": before["expected_text"],
                "shield_result": shield,
                "before": {
                    "script": before["script"],
                    "transcript": before["transcript"],
                    **{key: before[key] for key in ("wer", "adjusted_wer", "tag_leaks", "warnings")},
                    "request_id": before["request_id"],
                    "created_at": before["created_at"],
                    "audio_url": _audio_url(before["run_id"]),
                    "waveform_regions": findings.leak_regions(before["probe_id"]),
                    "postflight": before["postflight"],
                },
                "after": {
                    "script": saved["raw_text"],
                    "transcript": saved["asr_transcript"],
                    "wer": scores["wer"],
                    "adjusted_wer": scores["adjusted_wer"],
                    "tag_leaks": scores["leaked_tags"],
                    "warnings": saved["warnings"],
                    "request_id": saved["request_id"],
                    "created_at": saved["created_at"],
                    "audio_url": _audio_url(saved["id"]),
                    "waveform_regions": [],
                    "postflight": saved["postflight"],
                },
                "improved": scores["wer"] < before["wer"],
            }
        )
    return {"examples": examples}


def _turn(saved: dict, language: str) -> dict:
    script = saved["reply_script"]
    scores = store.score(script, saved["transcript"])
    return {
        **saved,
        "expected_text": metrics.strip_tags(script),
        "wer": scores["wer"],
        "adjusted_wer": scores["adjusted_wer"],
        "cer": scores["cer"],
        "tag_leaks": scores["leaked_tags"],
        "audio_url": _audio_url(saved["run_id"]),
        # Only a reply that was spoken as written can be shown as what the agent wrote.
        "shield_result": None if saved["dropped_tags"] else shield_text(script, language),
    }


def seeded_conversation() -> dict:
    saved = _load(CONVERSATION_FILE)
    return {
        **saved,
        "turns": [_turn(turn, saved["language"]) for turn in saved["turns"]],
        "cleaned_example": _turn(saved["cleaned_example"], saved["cleaned_example"]["language"]),
    }
