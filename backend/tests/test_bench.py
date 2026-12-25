import array
import base64
import io
import math
import re
import subprocess
import wave

import httpx
import pytest
from fastapi.testclient import TestClient

from app import audio, catalog, config, metrics, sarvam
from app.main import app

# Stand-ins: tests never need, print or contain the real values.
FAKE_KEY = "sk_test_key"
FAKE_MODEL = "acme:v9-secret"


def make_wav(seconds: float, rate: int = 8000, silences: tuple = ()) -> bytes:
    samples = array.array(
        "h",
        (
            0
            if any(a <= i / rate < b for a, b in silences)
            else int(9000 * math.sin(2 * math.pi * 220 * i / rate))
            for i in range(int(seconds * rate))
        ),
    )
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())
    return buffer.getvalue()


def duration(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as source:
        return source.getnframes() / source.getframerate()


class FakeSarvam:
    """Answers at the HTTP layer, so the real SDK builds and parses every request."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.wav = make_wav(1)
        self.transcripts = ["hello there"]
        self.warnings = None
        self.fail: dict[str, httpx.Response | Exception] = {}

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        failure = self.fail.get(request.url.path)
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        if request.url.path == "/text-to-speech":
            return httpx.Response(
                200,
                json={
                    "request_id": "req-1",
                    "audios": [base64.b64encode(self.wav).decode()],
                    "warnings": self.warnings,
                },
            )
        if request.url.path == "/speech-to-text":
            text = self.transcripts.pop(0)
            return httpx.Response(
                200, json={"request_id": "req-2", "transcript": text, "language_code": "en-IN"}
            )
        raise AssertionError(f"unexpected call to {request.url}")

    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


@pytest.fixture(autouse=True)
def upstream(monkeypatch, tmp_path) -> FakeSarvam:
    """Isolates every test from the real network, credentials and database."""
    fake = FakeSarvam()
    env_file = tmp_path / ".env.local"
    env_file.write_text(f"SARVAM_API_KEY={FAKE_KEY}\nSARVAM_TTS_MODEL={FAKE_MODEL}\n")
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("SARVAM_TTS_MODEL", raising=False)
    monkeypatch.setattr(config, "ENV_FILE", env_file)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(
        sarvam,
        "_http_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle)),
    )
    return fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def body(text="hello there", **extra) -> dict:
    return {"text": text, "language_code": "en-IN", "speaker": "aparna_en_companion", **extra}


# --- WER / CER ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("reference", "hypothesis", "expected"),
    [
        ("the cat sat down", "the cat sat down", 0.0),
        ("the cat sat down", "the dog sat down", 0.25),
        ("the cat sat down", "the cat down", 0.25),
        ("the cat sat down", "the big cat sat down", 0.25),
        ("one", "a b c d", 1.0),  # capped
        ("hello", "", 1.0),
        ("", "", 0.0),
        ("", "hello", 1.0),
    ],
)
def test_wer(reference, hypothesis, expected):
    assert metrics.wer(reference, hypothesis) == expected


def test_cer():
    assert metrics.cer("abcd", "abxd") == 0.25
    assert metrics.cer("abcd", "ab cd") == 0.0  # spacing only costs WER
    assert metrics.cer("ab", "vwxyz") == 1.0


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Hello, World!", "hello world"),
        ("it's", "its"),
        ("नमस्ते, आप कैसे हैं?", "नमस्ते आप कैसे हैं।"),
        ("यहाँ", "यहां"),
        ("ज़रा", "जरा"),
        ("ज\u093cरा", "\u095bरा"),
        ("२५", "25"),
        ("ক্\u200dষ", "ক্ষ"),
    ],
)
def test_normalize_ignores_formatting(a, b):
    assert metrics.normalize(a) == metrics.normalize(b)


def test_normalize_keeps_vowel_signs():
    assert metrics.normalize("கி") != metrics.normalize("கு")


# --- tags --------------------------------------------------------------------


def test_strip_and_extract_tags():
    text = "<happy> Hello [LAUGH], my friend. </happy> [LONG PAUSE] Bye <whisper>!"
    assert metrics.strip_tags(text) == "Hello, my friend. Bye!"
    assert metrics.extract_tags(text) == [
        "<happy>", "[LAUGH]", "</happy>", "[LONG PAUSE]", "<whisper>",
    ]  # fmt: skip


def test_strip_tags_leaves_ordinary_brackets_alone():
    for text in ("if 2 < 5 and 7 > 3", "see note [1]"):
        assert metrics.strip_tags(text) == text
        assert metrics.extract_tags(text) == []


@pytest.mark.parametrize(
    ("raw", "transcript", "leaked"),
    [
        ("<happy> Hi there", "Hi there", []),
        ("<happy> Hi there", "Happy. Hi there", ["<happy>"]),
        ("Hi [LAUGH] there [SIGH]", "Hi laugh there sigh", ["[LAUGH]", "[SIGH]"]),
        # Real words of the script are not leaks, extra occurrences are.
        ("<happy> I am happy", "I am happy", []),
        ("<happy> I am happy", "Happy I am happy", ["<happy>"]),
        ("[LONG PAUSE] Hi", "long pause hi", ["[LONG PAUSE]"]),
        ("[LONG PAUSE] Hi", "a long hi", []),
        # Transcripts seen from the live API.
        ("<calm> F", "Less than calm greater than F", ["<calm>"]),
        ("a banana. [GASP] Then", "a banana. G S P. Then", ["[GASP]"]),
        ("a mango. [CHUCKLE] Next", "a mango. Chakle. Next", ["[CHUCKLE]"]),
        # Brackets read out although the tag word itself was not recognised.
        ("<calm> F", "less than come greater than F", ["less than", "greater than"]),
        ("<calm> 2 is less than 5", "2 is less than 5", []),
        # The ASR writes a leaked tag in the script of the clip.
        ("<happy> नमस्ते दोस्तों", "हैप्पी नमस्ते दोस्तों", ["<happy>"]),
        ("[LAUGH] नमस्ते", "लाफ नमस्ते", ["[LAUGH]"]),
        ("<happy> வணக்கம்", "ஹேப்பி வணக்கம்", ["<happy>"]),
        ("<calm> नमस्ते", "लेस देन काम ग्रेटर देन नमस्ते", ["<calm>"]),
        ("<fear> फिर मिलेंगे", "फिर फिर मिलेंगे", []),
        ("Hi there", "Happy hi there", []),  # no tags, nothing to leak
    ],
)
def test_detect_leaked_tags(raw, transcript, leaked):
    found = metrics.detect_leaked_tags(
        metrics.extract_tags(raw), metrics.strip_tags(raw), transcript
    )
    assert found == leaked


# --- audio -------------------------------------------------------------------


def test_short_clip_is_not_split():
    wav = make_wav(2)
    assert audio.split_for_asr(wav) == [wav]


def test_long_clip_is_split_at_pauses_without_losing_audio():
    parts = audio.split_for_asr(make_wav(60, silences=((22, 22.6), (45, 45.6))))
    lengths = [duration(part) for part in parts]
    assert max(lengths) <= audio.MAX_ASR_SECONDS
    assert sum(lengths) == pytest.approx(60, abs=0.001)
    assert 22 <= lengths[0] <= 22.6
    assert 45 <= lengths[0] + lengths[1] <= 45.6


def test_join_wavs():
    assert duration(audio.join_wavs([make_wav(1), make_wav(2)])) == pytest.approx(3)


# --- catalog -----------------------------------------------------------------


def test_catalog(client):
    data = client.get("/api/catalog").json()
    assert {language["code"] for language in data["languages"]} == set(
        "hi-IN en-IN bn-IN ta-IN te-IN gu-IN kn-IN ml-IN mr-IN pa-IN od-IN".split()
    )
    voices = {voice["id"] for voice in data["voices"]}
    assert "aparna_en_companion" in voices
    assert all(language["default_speaker"] in voices for language in data["languages"])
    assert not set(data["unsupported_tags"]) & set(data["emotion_tags"] + data["sound_tags"])


def test_presets(client):
    presets = client.get("/api/catalog").json()["presets"]
    assert 6 <= len(presets) <= 8
    supported = set(catalog.EMOTION_TAGS + catalog.SOUND_TAGS)
    for preset in presets:
        tags = set(metrics.extract_tags(preset["text"]))
        assert len(preset["text"]) <= config.MAX_TEXT_CHARS
        assert preset["speaker"] in {voice["id"] for voice in catalog.VOICES}
        assert preset["language_code"] in catalog.LANGUAGE_CODES
        if preset["category"] == "expressive":
            assert tags and tags <= supported
        else:
            assert tags and tags <= set(catalog.UNSUPPORTED_TAGS)


# --- API ---------------------------------------------------------------------


def test_health_never_exposes_values(client):
    response = client.get("/api/health")
    assert response.json() == {"ok": True, "model_configured": True, "api_key_configured": True}


def test_missing_configuration(client, upstream):
    config.ENV_FILE.unlink()
    assert client.get("/api/health").json() == {
        "ok": True, "model_configured": False, "api_key_configured": False,
    }  # fmt: skip
    assert client.post("/api/synthesize", json=body()).status_code == 503
    assert upstream.requests == []


def test_cors(client):
    for origin, allowed in {
        "https://bulbul.neekhar.dev": True,
        "http://localhost:5173": True,
        "http://127.0.0.1:4173": True,
        "https://evil.example": False,
        "http://localhost.evil.example": False,
    }.items():
        headers = client.get("/api/health", headers={"Origin": origin}).headers
        assert (headers.get("access-control-allow-origin") == origin) is allowed


@pytest.mark.parametrize("path", ["/api/synthesize", "/api/stress-test"])
@pytest.mark.parametrize(
    "payload",
    [
        body("x" * 501),
        body("<happy> " + "x" * 493),  # tags count towards the limit
        body(""),
        body("<happy> [LAUGH] ..."),
        body(language_code="fr-FR"),
        body(speaker="Not A Voice"),
    ],
)
def test_invalid_input_never_reaches_sarvam(client, upstream, path, payload):
    assert client.post(path, json=payload).status_code == 422
    assert upstream.requests == []


def test_500_characters_are_accepted(client):
    response = client.post("/api/synthesize", json=body("x" * 500))
    assert response.status_code == 200
    assert response.json()["char_count"] == 500


def test_synthesize(client, upstream):
    data = client.post("/api/synthesize", json=body("<happy> hello there")).json()
    assert base64.b64decode(data["audio_base64"]) == upstream.wav
    assert data["mime_type"] == "audio/wav"
    assert data["warnings"] == []
    assert data["request_id"] == "req-1"
    assert isinstance(data["latency_ms"], int)
    assert client.get(f"/api/clips/{data['id']}.wav").content == upstream.wav

    (request,) = upstream.requests
    assert request.headers["api-subscription-key"] == FAKE_KEY
    sent = httpx.Response(200, content=request.content).json()
    assert sent["model"] == FAKE_MODEL
    assert sent["text"] == "<happy> hello there"  # tags must reach the model


def test_stress_test_round_trip(client, upstream):
    upstream.transcripts = ["less than calm greater than hello their"]
    upstream.warnings = ["'excited' tag was resolved to '<happy>'"]
    response = client.post(
        "/api/stress-test", json=body("<calm> hello there", preset_id="en-leak-probe")
    )
    assert response.status_code == 200
    run = response.json()
    assert run["raw_text"] == "<calm> hello there"
    assert run["expected_text"] == "hello there"
    assert run["asr_transcript"] == "less than calm greater than hello their"
    assert run["wer"] == 1.0
    assert run["tag_leak_detected"] is True
    assert run["leaked_tags"] == ["<calm>"]
    assert run["warnings"] == upstream.warnings
    assert run["preset_id"] == "en-leak-probe"
    assert run["audio_url"] == f"/api/clips/{run['id']}.wav"

    clip = client.get(run["audio_url"])
    assert clip.headers["content-type"] == "audio/wav"
    assert clip.content == upstream.wav
    assert upstream.paths() == ["/text-to-speech", "/speech-to-text"]
    assert config.ASR_MODEL.encode() in upstream.requests[1].content
    assert client.get("/api/benchmarks").json()["runs"] == [run]


def test_stress_test_splits_long_audio(client, upstream):
    upstream.wav = make_wav(40)
    upstream.transcripts = ["hello", "there"]
    run = client.post("/api/stress-test", json=body()).json()
    assert run["asr_transcript"] == "hello there"
    assert run["wer"] == 0.0
    assert upstream.paths().count("/speech-to-text") == 2


def test_unknown_preset_is_rejected(client):
    assert client.post("/api/stress-test", json=body(preset_id="nope")).status_code == 422


def test_benchmark_summary(client, upstream):
    empty = client.get("/api/benchmarks").json()
    assert empty == {
        "runs": [],
        "summary": {
            "total_runs": 0, "avg_wer": 0.0, "avg_cer": 0.0, "tag_leak_rate": 0.0,
            "avg_tts_latency_ms": 0.0, "by_language": {},
        },
    }  # fmt: skip

    upstream.transcripts = ["hello there", "happy hello there", "नमस्ते"]
    client.post("/api/stress-test", json=body())
    client.post("/api/stress-test", json=body("<happy> hello there"))
    client.post("/api/stress-test", json=body("नमस्ते", language_code="hi-IN"))

    data = client.get("/api/benchmarks").json()
    assert [run["language_code"] for run in data["runs"]] == ["hi-IN", "en-IN", "en-IN"]
    summary = data["summary"]
    assert summary["total_runs"] == 3
    assert summary["avg_wer"] == pytest.approx(0.5 / 3, abs=1e-4)
    assert summary["tag_leak_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert summary["by_language"]["en-IN"]["total_runs"] == 2
    assert summary["by_language"]["en-IN"]["avg_wer"] == 0.25
    assert summary["by_language"]["en-IN"]["tag_leak_rate"] == 0.5
    assert summary["by_language"]["hi-IN"]["tag_leak_rate"] == 0.0


@pytest.mark.parametrize("clip_id", ["f" * 32, "..%2f..%2fbench", "../bench", "secret"])
def test_clips_only_serve_known_ids(client, clip_id):
    config.DATA_DIR.mkdir(exist_ok=True)
    (config.DATA_DIR / "secret.wav").write_bytes(b"private")
    assert client.get(f"/api/clips/{clip_id}.wav").status_code == 404


# --- upstream failures and confidentiality -----------------------------------


def upstream_error(status: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "code": "x"}})


@pytest.mark.parametrize(
    ("failure", "status"),
    [
        (upstream_error(400, "bad speaker"), 400),
        (upstream_error(402, "no credits"), 402),
        (upstream_error(403, "bad key"), 502),
        (upstream_error(422, "no access"), 400),
        (upstream_error(429, "slow down"), 429),
        (upstream_error(500, "boom"), 502),
        (httpx.Response(200, json={"request_id": "r", "audios": []}), 502),
        (httpx.Response(200, json={"request_id": "r", "audios": ["bm90IGEgd2F2"]}), 502),
        (httpx.ReadTimeout("slow"), 504),
        (httpx.ConnectError("down"), 502),
    ],
)
def test_upstream_failures(client, upstream, failure, status):
    upstream.fail["/text-to-speech"] = failure
    response = client.post("/api/synthesize", json=body())
    assert response.status_code == status
    assert response.json()["detail"].startswith("Speech synthesis")
    assert len(upstream.requests) == 1  # never retried, a retry could bill twice


def test_failed_transcription_is_not_recorded(client, upstream):
    upstream.fail["/speech-to-text"] = upstream_error(500, "boom")
    response = client.post("/api/stress-test", json=body())
    assert response.status_code == 502
    assert response.json()["detail"].startswith("Speech recognition")
    assert client.get("/api/benchmarks").json()["runs"] == []


@pytest.mark.parametrize("spelling", [FAKE_MODEL, "Acme v9 Secret", "acme-v9-secret"])
def test_model_name_and_key_are_scrubbed(client, upstream, caplog, spelling):
    text = f"{spelling} with {FAKE_KEY}: see https://docs.sarvam.ai/hidden/page now"
    clean = f"{config.PUBLIC_MODEL_NAME} with [redacted]: see [link removed] now"

    upstream.warnings = [text]
    assert client.post("/api/stress-test", json=body()).json()["warnings"] == [clean]

    upstream.fail["/text-to-speech"] = upstream_error(400, text)
    detail = client.post("/api/synthesize", json=body()).json()["detail"]
    assert detail == f"Speech synthesis failed: {clean}"
    assert spelling not in caplog.text
    assert FAKE_KEY not in caplog.text


def test_settings_repr_hides_values():
    assert repr(config.get_settings()) == "Settings()"


REPO = config.BACKEND_DIR.parent
REAL_ENV_FILE = REPO / ".env.local"


@pytest.mark.skipif(not REAL_ENV_FILE.exists(), reason="no .env.local on this machine")
def test_no_committable_file_contains_the_real_values(monkeypatch):
    """Scans everything git would accept, the frontend included."""
    monkeypatch.setattr(config, "ENV_FILE", REAL_ENV_FILE)
    settings = config.get_settings()
    parts = re.findall(r"[a-z0-9]+", settings.tts_model.lower())
    model = re.compile(r"[\W_]*".join(map(re.escape, parts)), re.I)
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    leaking = []
    for name in filter(None, listed.split("\0")):
        path = REPO / name
        content = path.read_text(errors="ignore") if path.is_file() else ""
        if (parts and model.search(name + content)) or (
            settings.api_key and settings.api_key in content
        ):
            leaking.append(name)
    assert leaking == []
