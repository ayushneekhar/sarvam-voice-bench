"""The repeat study, the comparison endpoint, the OpenAI-compatible endpoint and the release gate."""

import json
import re
import subprocess
import sys

import httpx
import pytest
from .test_bench import FAKE_MODEL, REPO, body, client, make_wav, upstream  # noqa: F401 (fixtures)

from app import config, findings, limits, sarvam
from app.shield import shield_text

sys.path.insert(0, str(config.BACKEND_DIR / "scripts"))
import run_repeat_study as study  # noqa: E402
import voice_gate  # noqa: E402

REPEATS = json.loads(findings.REPEATS_FILE.read_text())
CASES = {case["id"]: case for case in REPEATS["cases"]}
LATEST = "Latest TTS"


# --- the repeat study ---------------------------------------------------------


@pytest.mark.parametrize(
    ("failures", "n", "low", "high"),
    [(0, 50, 0.0, 0.0713), (50, 50, 0.9287, 1.0), (1, 50, 0.0035, 0.1050), (5, 10, 0.2366, 0.7634), (0, 0, 0, 1)],
)
def test_wilson(failures, n, low, high):
    assert study.wilson(failures, n) == [pytest.approx(low, abs=1e-4), pytest.approx(high, abs=1e-4)]


def test_percentile():
    assert study.percentile(list(range(1, 51)), 0.5) == 25
    assert study.percentile(list(range(1, 51)), 0.95) == 48
    assert study.percentile([], 0.5) is None


@pytest.mark.parametrize(
    ("case", "transcript", "wrong"),
    [
        ("bug7-order-code", "Your order I N D two zero two six zero four nine has shipped.", False),
        ("bug7-order-code", "Your order I and D two zero two six zero four nine has shipped.", False),
        ("bug7-order-code", "Your order I D n two zero two six zero four nine has shipped.", True),
        ("bug12-gujarati-year-before", "જે બે શૂન્ય બે છ સુધીમાં ભરવાનું છે", True),
        ("bug12-gujarati-year-words", "જે બે હજાર છવ્વીસ સુધીમાં ભરવાનું છે", False),
        ("bug1-tag-leak", "Less than calm, greater than welcome back, please take a seat.", True),
        ("bug1-tag-leak", "Welcome back, please take a seat.", False),
    ],
)
def test_study_detectors(case, transcript, wrong):
    assert study.failed(study._BY_ID[case], {"transcript": transcript}) is wrong


def test_study_retries_when_sarvam_is_busy(monkeypatch):
    async def no_wait(_):
        pass

    answers = [sarvam.SarvamError(429, "busy"), sarvam.SarvamError(429, "busy"), "done"]

    async def call():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    real = study.asyncio.run
    monkeypatch.setattr(study.asyncio, "sleep", no_wait)
    assert real(study._patiently(call)) == ("done", 3)
    answers[:] = [sarvam.SarvamError(400, "bad")]
    with pytest.raises(sarvam.SarvamError):
        real(study._patiently(call))


def test_repeat_evidence_adds_up():
    assert {case["bug_id"] for case in CASES.values()} == {1, 7, 12, 13}
    for case in CASES.values():
        planned = study._BY_ID[case["id"]]
        assert case["text"] == planned["text"] and case["fail_rule"] == planned["fail_rule"]
        assert case["models"][LATEST]["trials"] == planned["trials"]
        for model, result in case["models"].items():
            assert model == LATEST or result["trials"] == 10
            assert result["label"] == f"{result['failures']}/{result['trials']}"
            assert result["wilson_95"] == study.wilson(result["failures"], result["trials"])
            assert result["errors"] == 0
            assert 0 < result["latency_ms"]["p50"] <= result["latency_ms"]["p95"]


def test_bug12_arms_match_the_shield():
    before, after, words = (CASES[f"bug12-gujarati-year-{arm}"] for arm in ("before", "after", "words"))
    assert shield_text(before["text"], "gu-IN")["cleaned"] == after["text"]
    # Converting the digits did not help, and the words did. The Shield has to keep warning.
    assert after["models"][LATEST]["fail_rate"] == 1 and words["models"][LATEST]["fail_rate"] == 0
    for case in (before, after):
        assert "gujarati_year" in {w["rule"] for w in shield_text(case["text"], "gu-IN")["warnings"]}
    assert "gujarati_year" not in {w["rule"] for w in shield_text(words["text"], "gu-IN")["warnings"]}


def test_comparison_endpoint(client, upstream):
    data = client.get("/api/findings/comparison").json()
    assert set(data) == {"comparison", "repeats"} and upstream.requests == []
    assert data["comparison"] == json.loads(findings.COMPARISON_FILE.read_text())
    assert data["repeats"]["cases"] == REPEATS["cases"]
    assert {clip["audio_url"] for clip in data["repeats"]["bug12_clips"].values()} == {None}  # no files here

    config.STATIC_DIR.mkdir()
    (config.STATIC_DIR / "bug12-before.wav").write_bytes(make_wav(1))
    clips = client.get("/api/findings/comparison").json()["repeats"]["bug12_clips"]
    assert client.get(clips["before"]["audio_url"]).headers["content-type"] == "audio/wav"
    assert clips["after"]["audio_url"] is None and client.get("/bug12-after.wav").status_code == 404
    assert client.get("/bug12-other.wav").status_code == 422


# --- POST /v1/audio/speech ----------------------------------------------------


def speech(client, text="hello there", **extra):
    return client.post("/v1/audio/speech", json={"model": "tts-1", "input": text, "voice": "alloy", **extra})


def sent(upstream) -> dict:
    return json.loads(upstream.requests[-1].content)


def test_speech_cleans_the_script(client, upstream):
    response = speech(client, "## Hi <b>there</b>", response_format="wav")
    assert response.status_code == 200 and response.content == upstream.wav
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["x-sarvam-shield-modified"] == "true"
    changes = json.loads(response.headers["x-sarvam-shield-changes"])
    assert changes[0] == {"rule": "markdown", "before": "##", "after": ""}
    assert response.headers["x-sarvam-shield-change-count"] == str(len(changes)) == "3"
    request = sent(upstream)
    assert (request["text"], request["model"]) == ("Hi there", FAKE_MODEL)
    assert (request["speaker"], request["language_code"]) == ("aparna_en_companion", "en-IN")
    assert request["output_audio_codec"] == "wav" and "pace" not in request


def test_speech_leaves_a_clean_script_alone(client, upstream):
    response = speech(client)  # MP3 is OpenAI's default
    assert response.headers["content-type"] == "audio/mpeg" and sent(upstream)["output_audio_codec"] == "mp3"
    assert response.headers["x-sarvam-shield-modified"] == "false"
    assert response.headers["x-sarvam-shield-changes"] == "[]"
    assert FAKE_MODEL not in str(response.headers)


def test_speech_options(client, upstream):
    response = speech(client, "વર્ષ ૨૦૨૬", speed=1.25)
    assert (sent(upstream)["language_code"], sent(upstream)["pace"]) == ("gu-IN", 1.25)
    assert json.loads(response.headers["x-sarvam-shield-changes"])[0]["before"] == "૨૦૨૬"
    assert "gujarati_year" in response.headers["x-sarvam-shield-warnings"].split(",")
    speech(client, "नमस्ते", language_code="mr-IN", voice="rupali_mr_stories")
    assert (sent(upstream)["language_code"], sent(upstream)["speaker"]) == ("mr-IN", "rupali_mr_stories")
    speech(client, model="bulbul:v3")
    assert (sent(upstream)["model"], sent(upstream)["speaker"]) == ("bulbul:v3", "shubh")


def test_speech_headers_stay_small(client, upstream):
    response = speech(client, "<>" * 240 + "hello")
    changes = response.headers["x-sarvam-shield-changes"]
    assert len(changes) <= 4000 and response.headers["x-sarvam-shield-change-count"] == "240"
    assert 0 < len(json.loads(changes)) < 240


@pytest.mark.parametrize(
    "extra",
    [{"input": ""}, {"input": "a" * 501}, {"input": "<calm>"}, {"model": "nope"}, {"voice": "../x"},
     {"response_format": "opus"}, {"speed": 4}, {"language_code": "fr-FR"}],
)  # fmt: skip
def test_speech_refuses(client, upstream, extra):
    assert speech(client, **extra).status_code == 422 and upstream.requests == []


def test_speech_errors_hide_the_model(client, upstream):
    message = {"error": {"message": f"{FAKE_MODEL} is busy", "code": "x"}}
    upstream.fail["/text-to-speech"] = httpx.Response(429, json=message)
    for model in ("tts-1", "bulbul:v3"):
        response = speech(client, model=model)
        assert response.status_code == 429 and FAKE_MODEL not in response.text
    assert "/v1/audio/speech" in limits.PAID_PATHS


# --- the release gate ---------------------------------------------------------


@pytest.fixture
def heard(monkeypatch):
    """What Saaras hears, by a part of the script. Everything else is heard as written."""
    wrong = {}

    async def synthesize(text, language, speaker, settings, *, model=None):
        return sarvam.Speech(audio=make_wav(0.3), latency_ms=1)  # a longer hum would count as buzz

    async def transcribe(audio, text, language, settings, mode):
        spoken = {"IND-2026-049": "I N D two zero two six zero four nine", "2026": "બે હજાર છવ્વીસ"}
        for written, words in {**spoken, **wrong}.items():
            text = text.replace(written, words)
        return sarvam.Transcript(voice_gate.metrics.strip_tags(text), 1)

    monkeypatch.setattr(sarvam, "synthesize", synthesize)
    monkeypatch.setattr(sarvam, "transcribe", transcribe)
    return wrong


def test_gate_passes(heard, capsys):
    assert voice_gate.main(["--live", "--repeats", "2"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("# Voice gate: PASS") and "| order-code | pass | 0/2 |" in text
    assert FAKE_MODEL not in text


def test_gate_finds_a_regression(heard, capsys, tmp_path):
    heard["IND-2026-049"] = "I D N two zero two six zero four nine"
    card = tmp_path / "card.json"
    assert voice_gate.main(["--live", "--format", "json", "--output", str(card)]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data == json.loads(card.read_text()) and data["passed"] is False
    assert [row["id"] for row in data["probes"] if row["status"] == "fail"] == ["order-code"]
    # The same failure is no regression against that scorecard, but a new one is.
    assert voice_gate.main(["--live", "--baseline", str(card)]) == 0
    heard["What?!"] = "Watt is"
    assert voice_gate.main(["--live", "--baseline", str(card)]) == 1


def test_gate_judges_the_audio():
    probe = {"id": "x", "text": "What?!", "language_code": "en-IN"}
    buzz = {"status": "fail", "leading_buzz_s": 1.38}
    assert voice_gate.judge(probe, "What?!", "What?", buzz) == ["1.38 s of buzz before the first word"]
    assert voice_gate.judge(probe, "What?!", "What?", None) == ["audio could not be read"]
    assert "read aloud: <calm>" in voice_gate.judge(
        probe, "<calm> hello", "less than calm greater than hello", {"status": "pass", "leading_buzz_s": None}
    )


def test_gate_without_live_is_free(upstream, capsys, monkeypatch):
    assert voice_gate.main([]) == 0 and upstream.requests == []
    assert "not tested" in capsys.readouterr().out
    monkeypatch.setattr(voice_gate, "check_shield", lambda: ["some-case"])
    assert voice_gate.main([]) == 1


def test_gate_that_cannot_run(upstream, capsys, tmp_path):
    message = {"error": {"message": f"no access to {FAKE_MODEL}"}}
    upstream.fail["/text-to-speech"] = httpx.Response(400, json=message)
    assert voice_gate.main(["--live"]) == 2
    assert FAKE_MODEL not in "".join(capsys.readouterr())
    assert voice_gate.main(["--baseline", str(tmp_path / "missing.json")]) == 2
    assert voice_gate.main(["--model", FAKE_MODEL]) == 0 and FAKE_MODEL not in capsys.readouterr().out


# --- NDA ----------------------------------------------------------------------

# Works without the real ID, so CI can run it. bulbul:v4-flash is in the public API reference.
UNRELEASED = re.compile(r"bulbul[\W_]{0,3}v[4-9](?!-flash\b)", re.I)


def test_no_unreleased_model_is_named():
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout  # fmt: skip
    fixtures = {"backend/tests/test_comparison_evidence.py"}  # made-up IDs that test the scrubber
    names = {name for name in listed.split("\0") if name and (REPO / name).is_file()} - fixtures
    assert {"backend/app/evidence_repeats.json", "docs/TTS_ENGINEERING_REPORT.md"} <= names
    leaking = [name for name in sorted(names) if UNRELEASED.search((REPO / name).read_text(errors="ignore"))]
    assert leaking == []


def test_repeat_evidence_only_uses_public_labels():
    models = {model for case in CASES.values() for model in case["models"]}
    assert models == {LATEST, "bulbul:v3", "bulbul:v4-flash"} and REPEATS["models"]["latest_tts"] == LATEST
