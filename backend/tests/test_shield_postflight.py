"""The Shield, Postflight, the bug catalog and the saved showcase. Nothing here calls Sarvam."""

import io
import json
import time
import wave

import numpy as np
import pytest
from .test_bench import body, client, make_wav, turn_body, upstream  # noqa: F401 (fixtures)

from app import catalog, config, findings, limits, metrics, postflight, store
from app.shield import shield_text

SHARED = json.loads((config.BACKEND_DIR.parent / "shared" / "shield_cases.json").read_text())
CASES = SHARED["cases"]
RATE = 24000


def to_wav(samples: np.ndarray, rate: int = RATE, channels: int = 1, width: int = 2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes((np.clip(samples, -1, 32767 / 32768) * 32768).astype("<i2").tobytes())
    return buffer.getvalue()


def tone(seconds: float, *hertz: float, level: float = 0.3) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    return level * sum(np.sin(2 * np.pi * f * t) for f in hertz) / len(hertz)


VOICE = tone(1, 200, 600, 900)  # has energy above 300 Hz, as a vowel does


# --- Shield -------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_shield_case(case):
    result = shield_text(case["text"], case["language_code"])
    assert result["original"] == case["text"]
    assert result["cleaned"] == case["cleaned"]
    assert result["changed"] == case["changed"] == (case["text"] != case["cleaned"])
    assert result["fixes"] == case["fixes"]
    rules = [w["rule"] for w in result["warnings"]]
    assert rules == case["warning_rules"]
    if "warnings" in case:
        assert result["warnings"] == case["warnings"]
    # No edit without an entry, and a clean script stays clean.
    assert bool(result["fixes"]) == result["changed"]
    assert not shield_text(result["cleaned"], case["language_code"])["changed"]


@pytest.mark.parametrize("digits", ["૨૦૨૬", "२०२६", "২০২৬"])
def test_shield_normalizes_native_numerals(digits):
    result = shield_text(f"Year {digits}")
    assert result["cleaned"] == "Year 2026"
    assert result["fixes"] == [{"rule": "normalized_native_numerals", "before": digits, "after": "2026"}]
    (warning,) = result["warnings"]
    assert warning["rule"] == "native_numerals" and f"{digits} → 2026" in warning["message"]


@pytest.mark.parametrize("text", ["Year 2026", "वर्ष 2026", "বাংলা", "ગુજરાતી", "௰ ² ١٢ １２"])
def test_shield_leaves_other_text_unchanged(text):
    result = shield_text(text)
    assert result["cleaned"] == text
    assert not result["changed"] and not result["fixes"]


@pytest.mark.parametrize("year", ["૨૦૨૬", "2026"])
def test_shield_warns_about_gujarati_years(year):
    """Bug 12: the voice misreads the year in either kind of digits."""
    result = shield_text(f"જે {year} સુધીમાં ભરવાનું છે.", "gu-IN")
    (warning,) = [w for w in result["warnings"] if w["rule"] == "gujarati_year"]
    assert warning["message"].startswith("2026: ") and "in words" in warning["message"]


@pytest.mark.parametrize(
    ("text", "language"),
    [("બિલ ૧૨,૪૫૦ રૂપિયા", "gu-IN"), ("તારીખ 26/12/2026", "gu-IN"), ("₹2026.50 રૂપિયા", "gu-IN"),
     ("ફોન 92026 43210", "gu-IN"), ("साल २०२६", "hi-IN")],
)  # fmt: skip
def test_shield_does_not_take_other_numbers_for_gujarati_years(text, language):
    assert "gujarati_year" not in {w["rule"] for w in shield_text(text, language)["warnings"]}


def test_shield_cases_cover_every_rule():
    fixed = {fix["rule"] for case in CASES for fix in case["fixes"]}
    warned = {rule for case in CASES for rule in case["warning_rules"]}
    assert (fixed, warned) == (set(SHARED["fix_rules"]), set(SHARED["warning_rules"]))


@pytest.mark.parametrize("tag", [*catalog.EMOTION_TAGS, *catalog.SOUND_TAGS])
def test_shield_keeps_supported_tags(tag):
    for form in (tag, tag.lower(), tag.upper()):
        assert shield_text(f"{form} hello there")["changed"] is False


def test_shield_is_fast():
    longest = "**a **" * 84, "<" * 500, "[" * 500, "_a" * 250, "*a " * 166, "A1-" * 166
    texts = [case["text"] for case in CASES] + [text[:500] for text in longest]

    def cost(work, *args) -> float:
        started = time.thread_time()
        work(*args)
        return time.thread_time() - started

    # Compared with a fixed amount of work, because a busy or
    # throttled machine slows both down. A pattern that backtracks costs many times more.
    best = [min(pair) for pair in zip(*(
        [cost(sum, range(20_000)), *(cost(shield_text, text) for text in texts)] for _ in range(40)
    ))]  # fmt: skip
    assert max(best[1:]) < 1.5 * best[0]


def test_shield_preview_is_free(client, upstream):
    text = "## Hi <b>there</b> [/LAUGH]"
    data = client.post("/api/shield/preview", json={"text": text}).json()
    assert set(data) == {"original", "cleaned", "changed", "elapsed_ms", "fixes", "warnings"}
    assert (data["original"], data["cleaned"], data["changed"]) == (text, "Hi there", True)
    assert data["fixes"][0] == {"rule": "markdown", "before": "##", "after": ""}
    assert "/api/shield/preview" in limits.FREE_POST_PATHS and upstream.requests == []

    empty = client.post("/api/shield/preview", json={"text": ""})  # an empty editor is no error
    assert empty.status_code == 200 and empty.json()["changed"] is False
    wrong = {"text": "hello", "language_code": "fr-FR"}
    assert client.post("/api/shield/preview", json=wrong).status_code == 422


@pytest.mark.parametrize("path", ["/api/synthesize", "/api/stress-test"])
def test_shield_cleans_what_the_voice_gets(client, upstream, path):
    text = "<calm> <happy> hello there [/LAUGH]"
    upstream.wav = to_wav(VOICE)

    def spoken(**extra) -> tuple[dict, str]:
        upstream.requests.clear()
        upstream.transcripts = ["hello there"]
        response = client.post(path, json=body(text, **extra))
        assert response.status_code == 200
        return response.json(), json.loads(upstream.requests[0].content)["text"]

    data, sent = spoken()
    assert sent == data["shield_result"]["cleaned"] == "<happy> hello there"
    assert data["shield_result"]["original"] == text
    assert [fix["before"] for fix in data["shield_result"]["fixes"]] == ["<calm>", "[/LAUGH]"]
    assert data["postflight"]["status"] == "pass"

    data, sent = spoken(shield=False)
    assert (sent, data["shield_result"]) == (text, None)


def test_a_run_is_scored_on_the_cleaned_script(client, upstream):
    upstream.transcripts = ["hello there"]
    run = client.post("/api/stress-test", json=body("## hello <b>there</b>")).json()
    assert (run["raw_text"], run["expected_text"], run["wer"]) == ("hello there", "hello there", 0)
    assert store.get_run(run["id"])["raw_text"] == "hello there"


@pytest.mark.parametrize("text", ["<calm> [LAUGH]", "## <b></b>", "[/LAUGH]"])
def test_nothing_left_to_speak(client, upstream, text):
    response = client.post("/api/synthesize", json=body(text))
    assert response.status_code == 422 and upstream.requests == []


def test_voice_agent_shield(client, upstream):
    line = "**hello** there [/LAUGH]"
    upstream.agent_line = line
    upstream.wav = to_wav(VOICE)
    upstream.transcripts = ["hello there"]
    data = client.post("/api/voice-agent/turn", json=turn_body()).json()
    assert data["shield_result"]["original"] == line
    assert data["reply_script"] == data["shield_result"]["cleaned"] == "hello there"
    assert data["dropped_tags"] == ["[/LAUGH]"] and data["postflight"]["status"] == "pass"

    upstream.requests.clear()
    upstream.transcripts = ["hello there by la"]
    data = client.post("/api/voice-agent/turn", json=turn_body(shield=False)).json()
    assert json.loads(upstream.requests[1].content)["text"] == line == data["reply_script"]
    assert data["shield_result"] is None and data["dropped_tags"] == []
    assert data["tag_leaks"] == ["[/LAUGH]"]


def test_voice_agent_cut_is_listed(client, upstream):
    upstream.agent_line = "hello there. " * 60
    upstream.transcripts = ["hello there"]
    result = client.post("/api/voice-agent/turn", json=turn_body()).json()["shield_result"]
    (cut,) = result["fixes"]
    assert cut["rule"] == "too_long" and result["changed"] is True
    assert len(result["cleaned"]) <= config.MAX_TEXT_CHARS
    assert f"{result['cleaned']} {cut['before']}" == upstream.agent_line.strip()


def test_comparisons_are_not_tags():
    text = "a < b and c > d"
    assert metrics.strip_tags(text) == text and metrics.extract_tags(text) == []
    assert metrics.extract_tags("< happy > < /happy> <break time='1s'/> [ LAUGH ]") == [
        "< happy >", "< /happy>", "<break time='1s'/>", "[ LAUGH ]",
    ]  # fmt: skip


# --- Postflight ---------------------------------------------------------------


def test_postflight_of_a_clean_clip():
    report = postflight.check(to_wav(VOICE))
    assert report["status"] == "pass" and report["duration_s"] == 1.0
    assert report["rms_dbfs"] == pytest.approx(-18.2, abs=0.2)
    assert report["clipped_samples"] == 0 and report["leading_buzz_s"] is None
    assert report["dead_air_gaps"] == report["regions"] == []


@pytest.mark.parametrize(("ms", "found"), [(500, False), (600, False), (700, True)])
def test_postflight_dead_air(ms, found):
    # Silence before the first sound and after the last one is not a gap.
    edge = np.zeros(RATE)
    clip = np.concatenate([edge, VOICE, np.zeros(RATE * ms // 1000), VOICE, edge])
    report = postflight.check(to_wav(clip))
    assert report["status"] == ("warn" if found else "pass")
    if found:
        (gap,) = report["dead_air_gaps"]
        assert (gap["start_s"], gap["end_s"], gap["duration_ms"]) == (2.0, 2.7, 700)
        assert report["regions"][0]["kind"] == "dead_air"
        assert "digital zero" in report["regions"][0]["label"]


def test_postflight_buzz():
    report = postflight.check(to_wav(np.concatenate([tone(1.3, 120), VOICE])))
    assert report["status"] == "fail" and report["leading_buzz_s"] == pytest.approx(1.3, abs=0.05)
    assert report["regions"][0]["kind"] == "buzz" and report["regions"][0]["start_s"] == 0
    short = postflight.check(to_wav(np.concatenate([tone(0.3, 120), VOICE])))
    assert (short["status"], short["leading_buzz_s"]) == ("pass", None)


def test_postflight_clipping():
    lone, long = VOICE.copy(), VOICE.copy()
    lone[12000] = 1
    long[12000:12010] = 1
    report = postflight.check(to_wav(lone))
    assert (report["status"], report["clipped_samples"]) == ("pass", 1)
    assert report["regions"][0]["kind"] == "clip" and report["peak_dbfs"] == 0
    report = postflight.check(to_wav(long))
    assert (report["status"], report["clipped_samples"]) == ("fail", 10)


def test_postflight_odd_clips():
    silent = postflight.check(to_wav(np.zeros(RATE)))
    assert silent["status"] == "fail" and silent["regions"][0]["label"] == "No sound"
    stereo = postflight.check(to_wav(np.repeat(VOICE, 2), channels=2))
    assert (stereo["status"], stereo["duration_s"]) == ("pass", 1.0)
    for unreadable in (b"", b"not a wav", to_wav(np.zeros(0)), to_wav(VOICE, width=1)):
        assert postflight.check(unreadable) is None


def test_unreadable_audio_has_no_postflight(client, monkeypatch):
    monkeypatch.setattr(postflight, "check", lambda wav: None)
    response = client.post("/api/synthesize", json=body())
    assert (response.status_code, response.json()["postflight"]) == (200, None)


# --- The bug catalog ----------------------------------------------------------


def test_bugs(client, upstream):
    data = client.get("/api/findings/bugs").json()
    bugs = {bug["id"]: bug for bug in data["bugs"]}
    assert list(bugs) == list(range(1, 19)) and data["hero_bug_ids"] == [13, 1, 7, 12]
    summary = data["summary"]
    assert (summary["total_bugs"], summary["high"], summary["medium"], summary["low"]) == (18, 5, 11, 2)
    assert summary["products_count"] == len({p for bug in data["bugs"] for p in bug["products"]})
    assert summary["what_held_up"] and upstream.requests == []

    for bug in data["bugs"]:
        assert bug["shield_coverage"] in {"fixes", "warns", "postflight", "unfixable"}
        assert bug["severity"] in {"high", "medium", "low"}
        for key in ("title", "summary", "expected", "actual", "workaround", "suggested_fix"):
            assert bug[key], (bug["id"], key)
        assert bug["request_ids"] and all(bug["request_ids"])
        assert bug["audio_url"] is None  # no clips here, and a dead link would be worse
        for clip in [bug, *bug["evidence_clips"]]:
            for region in clip["waveform_regions"]:
                assert region["kind"] in {"buzz", "dead_air", "clip", "leak"}
                assert 0 <= region["start_s"] < region["end_s"] <= clip["clip_duration_s"] + 0.01
        for step in bug.get("disagreement_chain", []):
            assert step["status"] in {"ok", "warn", "fail"} and step["stage"] and step["output"]
    assert {10, 12} <= {bug["id"] for bug in data["bugs"] if bug.get("disagreement_chain")}


def test_bug_regions_match_the_evidence(client):
    bugs = {bug["id"]: bug for bug in client.get("/api/findings/bugs").json()["bugs"]}

    def region(bug: dict, probe: str, kind: str) -> tuple:
        clip = next(clip for clip in bug["evidence_clips"] if clip["probe_id"] == probe)
        found = next(r for r in clip["waveform_regions"] if r["kind"] == kind)
        return found["start_s"], found["end_s"], found["label"]

    assert region(bugs[13], "what", "buzz") == (0, 1.371, "Buzz before word · WER 0%")
    kannada = (7.722, 8.391, "669 ms gap (503 ms digital zero)")
    assert region(bugs[17], "neon-expr-kn", "dead_air") == kannada
    assert region(bugs[17], "neon-expr-bn", "dead_air")[:2] == (10.506, 11.145)


def test_a_bug_links_its_clip_once_the_server_has_it(client):
    before = client.get("/api/findings/bugs").json()["bugs"][0]
    store.save_clip("229cbd283c3b4405a04172e3183948ce", make_wav(1))
    after = client.get("/api/findings/bugs").json()["bugs"][0]
    assert before["audio_url"] is None
    assert client.get(after["audio_url"]).status_code == 200


def test_matrix_keeps_its_old_keys(client):
    data = client.get("/api/findings/matrix").json()
    for finding in data["findings"]:
        assert {"number", "severity", "product", "title", "expected", "actual", "workaround",
                "request_ids", "category"} <= set(finding)  # fmt: skip
    runs = [run for category in data["categories"] for run in category["runs"]]
    assert {run["suite"] for run in runs} == {"day1", "day2", "astra", "neon", "validation"}
    assert all(run["postflight"]["status"] in ("pass", "warn", "fail") for run in runs)


def test_languages(client):
    languages = client.get("/api/findings/languages").json()["languages"]
    assert {language["code"] for language in languages} == catalog.LANGUAGE_CODES
    cells = [language[key] for language in languages
             for key in ("baseline", "expressive_tags", "native_numerals")]  # fmt: skip
    assert {cell["status"] for cell in cells} <= {"pass", "warn", "fail", "not_tested"}
    assert "not_tested" in {cell["status"] for cell in cells}
    assert all("wer" not in cell for cell in cells if cell["status"] == "not_tested")


def test_export(client):
    response = client.get("/api/findings/export.md")
    assert response.headers["content-type"].startswith("text/markdown")
    name = 'attachment; filename="sarvam-voice-lab-bugs.md"'
    assert response.headers["content-disposition"] == name
    for bug in client.get("/api/findings/bugs").json()["bugs"]:
        assert bug["title"] in response.text
        assert all(request_id in response.text for request_id in bug["request_ids"])
    assert "## Repeat study (320 fresh trials" in response.text
    assert "| #7 |" in response.text and "**34/50**" in response.text and "| 1/10 | 1/10 |" in response.text


def test_findings_file_has_every_bug(client):
    """FINDINGS.md and the API number the bugs in the same way."""
    text = config.FINDINGS_FILE.read_text()
    for finding in findings.matrix()["findings"]:
        severity = finding["severity"].capitalize()
        assert f"\n## Bug {finding['number']} ({severity}" in text, finding["number"]
        assert f"\n| {finding['number']} | " in text


# --- The saved showcase -------------------------------------------------------


def test_shield_examples(client, upstream):
    examples = client.get("/api/shield/examples").json()["examples"]
    assert len(examples) == 4 and upstream.requests == []
    for example in examples:
        before, after = example["before"], example["after"]
        # The saved audio is of what the Shield does today, not of an older version of it.
        now = shield_text(before["script"], example["language_code"])
        assert now["cleaned"] == after["script"] == example["shield_result"]["cleaned"]
        assert now["changed"] and now["fixes"] == example["shield_result"]["fixes"]
        assert before["request_id"] != after["request_id"]
        assert before["tag_leaks"] and not after["tag_leaks"]
        assert before["wer"] > after["wer"]


def test_seeded_conversation(client, upstream):
    data = client.get("/api/voice-agent/seeded").json()
    assert len(data["turns"]) >= 2 and upstream.requests == []
    for turn in data["turns"]:
        assert turn["message"] and turn["reply_script"] and turn["transcript"]
        assert turn["wer"] == metrics.wer(turn["expected_text"], turn["transcript"])
        assert turn["shield_result"]["cleaned"] == turn["reply_script"]
        assert turn["postflight"]["status"] in ("pass", "warn", "fail")
