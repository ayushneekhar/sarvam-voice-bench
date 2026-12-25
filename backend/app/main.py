"""Voice bench API. Run from backend/: uvicorn app.main:app --host 127.0.0.1 --port 8787"""

import asyncio
import base64
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from . import config, director, metrics, sarvam, store, uploads
from .catalog import CATALOG, LANGUAGE_CODES, PRESET_IDS
from .config import MAX_TEXT_CHARS, get_settings
from .limits import PaidEndpointGuard
from .script import split_parts

app = FastAPI(title="Sarvam Voice Bench", description="Stress tests for Sarvam's latest TTS model")
# Added before CORS, so that a 429 still carries the CORS headers.
app.add_middleware(PaidEndpointGuard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://bulbul.neekhar.dev"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def _spoken(value: str) -> str:
    if not metrics.normalize(metrics.strip_tags(value)):
        raise ValueError("text must contain words to speak, not only tags")
    return value


def _supported(value: str) -> str:
    if value not in LANGUAGE_CODES:
        raise ValueError("unsupported language_code")
    return value


def _supported_or_auto(value: str) -> str:
    return value if value == "auto" else _supported(value)


# Tags count towards the length limit.
ScriptText = Annotated[str, Field(max_length=MAX_TEXT_CHARS), AfterValidator(_spoken)]
Language = Annotated[str, AfterValidator(_supported)]
LanguageOrAuto = Annotated[str, AfterValidator(_supported_or_auto)]


class SynthesizeRequest(BaseModel):
    text: ScriptText
    language_code: Language
    speaker: str = Field(pattern=r"^[a-z0-9_]{1,64}$")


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
    wer: float  # can exceed 1.0 when the transcript has extra words
    adjusted_wer: float  # without contraction and compound spelling differences
    cer: float
    tag_leak_detected: bool
    leaked_tags: list[str]
    tts_latency_ms: int
    asr_latency_ms: int
    warnings: list[str]
    request_id: str | None
    suite: Literal["benchmark", "probe", "community"]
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
    summary: Summary  # the benchmark suite, or every run while that suite is empty
    all_summary: Summary
    suite_counts: dict[str, int]
    featured_leak_run: BenchmarkRun | None


class TranslateRequest(BaseModel):
    text: ScriptText
    target_language_code: Language
    source_language_code: LanguageOrAuto = "auto"


class TranslateResponse(BaseModel):
    text: str  # can be longer than the synthesis limit
    source_language_code: str
    target_language_code: str
    latency_ms: int


class DirectRequest(BaseModel):
    prompt: str = Field(default="", max_length=MAX_TEXT_CHARS)
    text: str = Field(default="", max_length=MAX_TEXT_CHARS)  # a draft to improve
    language_code: Language

    @model_validator(mode="after")
    def has_material(self) -> "DirectRequest":
        if not self.prompt.strip() and not metrics.normalize(metrics.strip_tags(self.text)):
            raise ValueError("give a prompt or a draft text")
        return self


class DirectResponse(BaseModel):
    text: str
    language_code: str


class WordChange(BaseModel):
    expected: str
    heard: str


class Analysis(BaseModel):
    run_id: str
    summary: str
    causes: list[str]
    tag_notes: str
    suggested_script: str
    word_changes: list[WordChange]


class DictateResponse(BaseModel):
    text: str  # finished prose
    transcript: str  # the words as heard
    language_code: str | None
    latency_ms: int


class DocumentResponse(BaseModel):
    parts: list[str]  # the text, split at sentences to fit the editor
    char_count: int
    page_count: int
    language_code: str | None
    latency_ms: int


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

    run = BenchmarkRun(
        id=run_id,
        created_at=datetime.now(UTC).isoformat(),
        language_code=body.language_code,
        speaker=body.speaker,
        preset_id=body.preset_id,
        raw_text=body.text,
        expected_text=expected,
        asr_transcript=heard.text,
        **store.score(body.text, heard.text),
        tts_latency_ms=speech.latency_ms,
        asr_latency_ms=heard.latency_ms,
        warnings=speech.warnings,
        request_id=speech.request_id,
        suite=store.suite_of(body.text),  # decided here, never by the request
        audio_url=f"/api/clips/{run_id}.wav",
    )
    store.save_run(run.model_dump())
    return run


@app.post("/api/translate")
async def translate(body: TranslateRequest) -> TranslateResponse:
    result = await sarvam.translate(
        body.text, body.source_language_code, body.target_language_code, get_settings()
    )
    return TranslateResponse(
        text=result.text,
        source_language_code=result.source_language_code,
        target_language_code=body.target_language_code,
        latency_ms=result.latency_ms,
    )


@app.post("/api/direct-script")
async def direct_script(body: DirectRequest) -> DirectResponse:
    text = await director.direct(
        body.prompt.strip(), body.text.strip(), body.language_code, get_settings()
    )
    return DirectResponse(text=text, language_code=body.language_code)


@app.post("/api/analyze-run/{run_id}")
async def analyze_run(run_id: str) -> Analysis:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return Analysis(run_id=run_id, **await director.analyze(run, get_settings()))


@app.post("/api/dictate")
async def dictate(
    file: Annotated[UploadFile | None, File()] = None,
    clip_id: Annotated[str | None, Form()] = None,
    language_code: Annotated[LanguageOrAuto, Form()] = "auto",
) -> DictateResponse:
    if (file is None) == (clip_id is None):
        raise HTTPException(400, "Send either a file or a clip_id.")
    if file is not None:
        content = await uploads.read(file)
    else:
        path = store.clip_path(clip_id)
        if path is None:
            raise HTTPException(404, "Clip not found")
        content = path.read_bytes()
    extension, mime_type = uploads.audio_type(content)
    parts = uploads.dictation_parts(content, extension)
    result = await sarvam.dictate(parts, extension, mime_type, language_code, get_settings())
    if not result.text:
        raise HTTPException(422, "No speech was heard in the recording.")
    return DictateResponse(**vars(result))


@app.post("/api/extract-document")
async def extract_document(file: Annotated[UploadFile, File()]) -> DocumentResponse:
    settings = get_settings()
    content = await uploads.read(file)
    extension, mime_type = uploads.document_type(content)
    if extension == "pdf":
        await asyncio.to_thread(uploads.check_pages, content)
    document = await sarvam.extract_document(content, extension, mime_type, settings)
    if not metrics.normalize(metrics.strip_tags(document.text)):
        raise HTTPException(422, "No text was found in the document.")
    parts = split_parts(document.text)
    try:
        language = await sarvam.identify_language(parts[0], settings)
    except sarvam.SarvamError:
        language = None  # the text is still worth returning
    return DocumentResponse(
        parts=parts,
        char_count=len(document.text),
        page_count=document.page_count,
        language_code=language,
        latency_ms=document.latency_ms,
    )


@app.get("/api/benchmarks")
def benchmarks() -> Benchmarks:
    runs = store.list_runs()
    return Benchmarks(runs=runs, **store.overview(runs))


@app.get("/api/clips/{clip_id}.wav")
def clip(clip_id: str) -> FileResponse:
    path = store.clip_path(clip_id)
    if path is None:
        raise HTTPException(404, "Clip not found")
    return FileResponse(path, media_type="audio/wav")


@app.api_route("/demo.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def demo_video() -> FileResponse:
    path = config.STATIC_DIR / "demo.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4")


@app.api_route("/demo-v2.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def demo_video_v2() -> FileResponse:
    path = config.STATIC_DIR / "demo-v2.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4")


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def frontend(path: str) -> FileResponse:
    """The built frontend. Must stay the last route: it matches everything."""
    root = config.FRONTEND_DIST.resolve()
    index = root / "index.html"
    if path == "api" or path.startswith("api/") or not index.is_file():
        raise HTTPException(404, "Not found")
    asset = (root / path).resolve()
    if asset.is_relative_to(root) and asset.is_file() and asset != index:
        # Vite puts a content hash in the names under assets/.
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(asset, headers={"Cache-Control": cache})
    if path.startswith("assets/"):
        raise HTTPException(404, "Not found")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
