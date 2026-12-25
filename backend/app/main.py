"""Voice bench API. Run from backend/: uvicorn app.main:app --host 127.0.0.1 --port 8787"""

import base64
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from . import metrics, sarvam, store
from .catalog import CATALOG, LANGUAGE_CODES, PRESET_IDS
from .config import MAX_TEXT_CHARS, get_settings

app = FastAPI(title="Sarvam Voice Bench", description="Stress tests for Sarvam's latest TTS model")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://bulbul.neekhar.dev"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class SynthesizeRequest(BaseModel):
    text: str = Field(max_length=MAX_TEXT_CHARS)  # tags count towards the limit
    language_code: str
    speaker: str = Field(pattern=r"^[a-z0-9_]{1,64}$")

    @field_validator("text")
    @classmethod
    def has_spoken_words(cls, value: str) -> str:
        if not metrics.normalize(metrics.strip_tags(value)):
            raise ValueError("text must contain words to speak, not only tags")
        return value

    @field_validator("language_code")
    @classmethod
    def is_supported(cls, value: str) -> str:
        if value not in LANGUAGE_CODES:
            raise ValueError("unsupported language_code")
        return value


class StressTestRequest(SynthesizeRequest):
    preset_id: str | None = None

    @field_validator("preset_id")
    @classmethod
    def is_known(cls, value: str | None) -> str | None:
        if value is not None and value not in PRESET_IDS:
            raise ValueError("unknown preset_id")
        return value


class SynthesizeResponse(BaseModel):
    id: str
    audio_base64: str
    mime_type: str = "audio/wav"
    latency_ms: int
    char_count: int
    warnings: list[str]
    request_id: str | None


class BenchmarkRun(BaseModel):
    id: str
    created_at: str
    language_code: str
    speaker: str
    preset_id: str | None
    raw_text: str
    expected_text: str
    asr_transcript: str
    wer: float
    cer: float
    tag_leak_detected: bool
    leaked_tags: list[str]
    tts_latency_ms: int
    asr_latency_ms: int
    warnings: list[str]
    request_id: str | None
    audio_url: str


class Aggregate(BaseModel):
    total_runs: int
    avg_wer: float
    avg_cer: float
    tag_leak_rate: float
    avg_tts_latency_ms: float


class Summary(Aggregate):
    by_language: dict[str, Aggregate]


class Benchmarks(BaseModel):
    runs: list[BenchmarkRun]
    summary: Summary


@app.exception_handler(sarvam.SarvamError)
async def sarvam_error(_: Request, error: sarvam.SarvamError) -> JSONResponse:
    return JSONResponse({"detail": error.message}, status_code=error.status_code)


@app.get("/api/health")
def health() -> dict:
    settings = get_settings()
    return {
        "ok": True,
        "model_configured": bool(settings.tts_model),
        "api_key_configured": bool(settings.api_key),
    }


@app.get("/api/catalog")
def catalog() -> dict:
    return CATALOG


@app.post("/api/synthesize")
async def synthesize(body: SynthesizeRequest) -> SynthesizeResponse:
    speech = await sarvam.synthesize(body.text, body.language_code, body.speaker, get_settings())
    clip_id = uuid.uuid4().hex
    store.save_clip(clip_id, speech.audio)
    return SynthesizeResponse(
        id=clip_id,
        audio_base64=base64.b64encode(speech.audio).decode(),
        latency_ms=speech.latency_ms,
        char_count=len(body.text),
        warnings=speech.warnings,
        request_id=speech.request_id,
    )


@app.post("/api/stress-test")
async def stress_test(body: StressTestRequest) -> BenchmarkRun:
    settings = get_settings()
    expected = metrics.strip_tags(body.text)
    speech = await sarvam.synthesize(body.text, body.language_code, body.speaker, settings)
    run_id = uuid.uuid4().hex
    store.save_clip(run_id, speech.audio)
    heard = await sarvam.transcribe(speech.audio, expected, body.language_code, settings)

    leaked = metrics.detect_leaked_tags(metrics.extract_tags(body.text), expected, heard.text)
    run = BenchmarkRun(
        id=run_id,
        created_at=datetime.now(UTC).isoformat(),
        language_code=body.language_code,
        speaker=body.speaker,
        preset_id=body.preset_id,
        raw_text=body.text,
        expected_text=expected,
        asr_transcript=heard.text,
        wer=metrics.wer(expected, heard.text),
        cer=metrics.cer(expected, heard.text),
        tag_leak_detected=bool(leaked),
        leaked_tags=leaked,
        tts_latency_ms=speech.latency_ms,
        asr_latency_ms=heard.latency_ms,
        warnings=speech.warnings,
        request_id=speech.request_id,
        audio_url=f"/api/clips/{run_id}.wav",
    )
    store.save_run(run.model_dump())
    return run


@app.get("/api/benchmarks")
def benchmarks() -> Benchmarks:
    runs = store.list_runs()
    return Benchmarks(runs=runs, summary=store.summarize(runs))


@app.get("/api/clips/{clip_id}.wav")
def clip(clip_id: str) -> FileResponse:
    path = store.clip_path(clip_id)
    if path is None:
        raise HTTPException(404, "Clip not found")
    return FileResponse(path, media_type="audio/wav")
