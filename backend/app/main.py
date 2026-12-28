"""Voice bench API. Run from backend/: uvicorn app.main:app --host 127.0.0.1 --port 8787"""

import asyncio
import base64
import mimetypes
import uuid
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from . import (
    config, cowork, director, dubbing, findings, limits, metrics, openai_speech, postflight, quality,
    sarvam, showcase, store, uploads, voice_agent,
)  # fmt: skip
from .catalog import CATALOG, LANGUAGE_CODES, LANGUAGES, PRESET_IDS
from .config import MAX_TEXT_CHARS, get_settings
from .limits import PaidEndpointGuard
from .script import split_parts
from .shield import shield_text

mimetypes.add_type("application/manifest+json", ".webmanifest")  # Python does not know it

app = FastAPI(title="Sarvam Voice Bench", description="Stress tests for Sarvam's latest TTS model")
# Added before CORS, so that a 429 still carries the CORS headers.
app.add_middleware(PaidEndpointGuard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://bulbul.neekhar.dev"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=openai_speech.HEADERS,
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
# Transcripts and translations can be longer than the script they came from.
ComparedText = Annotated[str, Field(max_length=4 * MAX_TEXT_CHARS), AfterValidator(_spoken)]
Language = Annotated[str, AfterValidator(_supported)]
LanguageOrAuto = Annotated[str, AfterValidator(_supported_or_auto)]


class SynthesizeRequest(BaseModel):
    text: ScriptText
    language_code: Language
    speaker: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    shield: bool = True  # clean the script first. Turn it off to hear what the markup does


class StressTestRequest(SynthesizeRequest):
    preset_id: str | None = None

    @field_validator("preset_id")
    @classmethod
    def is_known(cls, value: str | None) -> str | None:
        if value is not None and value not in PRESET_IDS:
            raise ValueError("unknown preset_id")
        return value


class ShieldFix(BaseModel):
    rule: str  # markdown, html, closing_tag or unsupported_tag; too_long for a voice agent
    before: str
    after: str


class ShieldWarning(BaseModel):
    rule: str
    message: str


class ShieldResult(BaseModel):
    original: str
    cleaned: str  # what the voice was given
    changed: bool
    elapsed_ms: float
    fixes: list[ShieldFix]
    warnings: list[ShieldWarning]


class ShieldPreviewRequest(BaseModel):
    text: str = Field(max_length=4 * MAX_TEXT_CHARS)
    language_code: Language = "en-IN"


class DeadAirGap(BaseModel):
    start_s: float
    end_s: float
    duration_ms: int


class Region(BaseModel):
    start_s: float
    end_s: float
    label: str
    kind: Literal["buzz", "dead_air", "clip", "leak"]


class Postflight(BaseModel):
    status: Literal["pass", "warn", "fail"]
    duration_s: float
    rms_dbfs: float
    peak_dbfs: float
    clipped_samples: int
    dead_air_gaps: list[DeadAirGap]
    leading_buzz_s: float | None
    regions: list[Region]


class SynthesizeResponse(BaseModel):
    id: str
    audio_base64: str
    mime_type: str = "audio/wav"
    latency_ms: int
    char_count: int
    warnings: list[str]
    request_id: str | None
    shield_result: ShieldResult | None  # null if the Shield was turned off
    postflight: Postflight | None  # null if the audio could not be read


class BenchmarkRun(BaseModel):
    id: str
    created_at: str
    language_code: str
    speaker: str
    preset_id: str | None
    raw_text: str  # as the voice got it, so after the Shield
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


class StressTestResponse(BenchmarkRun):
    shield_result: ShieldResult | None
    postflight: Postflight | None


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


class EvaluateRequest(BaseModel):
    text: ComparedText
    language_code: Language
    source_text: ComparedText | None = None  # `text` is a translation of this
    transcript: str | None = Field(default=None, max_length=4 * MAX_TEXT_CHARS)  # heard

    @model_validator(mode="after")
    def compares_one_thing(self) -> "EvaluateRequest":
        if self.source_text is not None and self.transcript is not None:
            raise ValueError("send source_text or transcript, not both")
        return self


class Check(BaseModel):
    id: str
    label: str
    probability: float
    verdict: Literal["pass", "review", "fail"]


class Evaluation(BaseModel):
    model: str = config.PRISM_MODEL
    verdict: Literal["pass", "review", "fail"]  # the worst of the checks
    checks: list[Check]
    latency_ms: int


class SimilarityRequest(BaseModel):
    text: ComparedText
    other: ComparedText


class SimilarityResponse(BaseModel):
    model: str = config.EMBEDDING_MODEL
    similarity: float  # cosine; unrelated sentences still score about 0.7
    latency_ms: int


class CompareRequest(BaseModel):
    run_id: str = Field(max_length=64)
    model: Literal[config.JUDGE_MODELS] = config.JUDGE_MODELS[0]


class Verdict(BaseModel):
    model: str
    category: Literal[tuple(quality.CATEGORIES)]
    severity: Literal["none", "low", "medium", "high"]
    reason: str
    latency_ms: int
    request_id: str | None


class Comparison(BaseModel):
    run_id: str
    agree: bool  # both name the same category
    primary: Verdict  # Sarvam 105B
    second_opinion: Verdict  # the open-weight model


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2 * MAX_TEXT_CHARS)


class VoiceAgentRequest(BaseModel):
    persona_id: Literal[tuple(voice_agent.PERSONAS)]
    language: Language
    message: str = Field(max_length=MAX_TEXT_CHARS)
    history: list[Turn] = Field(default=[], max_length=20)  # oldest first, without `message`
    engine: Literal["pipeline", "hosted"] = "pipeline"
    shield: bool = True

    @field_validator("message")
    @classmethod
    def has_words(cls, value: str) -> str:
        return _spoken(value.strip())


class VoiceAgentTurn(BaseModel):
    run_id: str  # the reply is saved as a community run, so it can be diagnosed like one
    persona_id: str
    engine: Literal["pipeline", "hosted"]
    language: str
    speaker: str
    reply_script: str  # send it back as `content` of the assistant's turn
    dropped_tags: list[str]  # tags that the agent wrote and the voice cannot perform
    audio_url: str
    expected_text: str
    transcript: str
    wer: float
    adjusted_wer: float
    cer: float
    tag_leaks: list[str]
    warnings: list[str]
    latencies_ms: dict[Literal["llm", "tts", "asr", "caller_wait", "total"], int]
    request_ids: dict[Literal["llm", "tts", "asr"], str | None]
    shield_result: ShieldResult | None  # `original` is what the agent wrote
    postflight: Postflight | None


class DubResponse(BaseModel):
    id: str
    status: Literal["running", "completed", "failed"]
    progress: int
    step: str  # what is happening, or why it failed
    audio_url: str | None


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


@app.post("/api/shield/preview")
def shield_preview(body: ShieldPreviewRequest) -> ShieldResult:
    """What the Shield would do to a script. Free: nothing leaves this server."""
    return ShieldResult(**shield_text(body.text, body.language_code))


@app.get("/api/shield/examples")
def shield_examples() -> dict:
    """Saved clips of the same script before and after the Shield."""
    return showcase.shield_examples()


def _shielded(body: SynthesizeRequest) -> tuple[str, ShieldResult | None]:
    """The script for the voice, and what was done to it."""
    if not body.shield:
        return body.text, None
    result = ShieldResult(**shield_text(body.text, body.language_code))
    if not metrics.normalize(metrics.strip_tags(result.cleaned)):
        raise HTTPException(422, "Nothing is left to speak once the markup is removed.")
    return result.cleaned, result


async def _postflight(wav: bytes) -> Postflight | None:
    report = await asyncio.to_thread(postflight.check, wav)
    return Postflight(**report) if report else None


@app.post("/api/synthesize")
async def synthesize(body: SynthesizeRequest) -> SynthesizeResponse:
    text, shield_result = _shielded(body)
    speech = await sarvam.synthesize(text, body.language_code, body.speaker, get_settings())
    clip_id = uuid.uuid4().hex
    store.save_clip(clip_id, speech.audio)
    return SynthesizeResponse(
        id=clip_id,
        audio_base64=base64.b64encode(speech.audio).decode(),
        latency_ms=speech.latency_ms,
        char_count=len(text),
        warnings=speech.warnings,
        request_id=speech.request_id,
        shield_result=shield_result,
        postflight=await _postflight(speech.audio),
    )


@app.post(
    "/v1/audio/speech",
    response_class=Response,
    responses={200: {"content": {"audio/mpeg": {}, "audio/wav": {}}}},
)
async def openai_compatible_speech(body: openai_speech.SpeechRequest) -> Response:
    """Drop-in for OpenAI's speech endpoint, with the Shield in front of the voice."""
    return await openai_speech.speak(body, get_settings())


async def round_trip(body: StressTestRequest) -> tuple[StressTestResponse, sarvam.Transcript]:
    """Clean it, say it, hear it, score it and save it."""
    settings = get_settings()
    text, shield_result = _shielded(body)
    expected = metrics.strip_tags(text)
    speech = await sarvam.synthesize(text, body.language_code, body.speaker, settings)
    run_id = uuid.uuid4().hex
    store.save_clip(run_id, speech.audio)
    heard = await sarvam.transcribe(speech.audio, expected, body.language_code, settings)

    run = BenchmarkRun(
        id=run_id,
        created_at=datetime.now(UTC).isoformat(),
        language_code=body.language_code,
        speaker=body.speaker,
        preset_id=body.preset_id,
        raw_text=text,
        expected_text=expected,
        asr_transcript=heard.text,
        **store.score(text, heard.text),
        tts_latency_ms=speech.latency_ms,
        asr_latency_ms=heard.latency_ms,
        warnings=speech.warnings,
        request_id=speech.request_id,
        suite=store.suite_of(text),  # decided here, never by the request
        audio_url=f"/api/clips/{run_id}.wav",
    )
    store.save_run(run.model_dump())
    checked = await _postflight(speech.audio)
    return StressTestResponse(
        **run.model_dump(), shield_result=shield_result, postflight=checked
    ), heard


@app.post("/api/stress-test")
async def stress_test(body: StressTestRequest) -> StressTestResponse:
    run, _ = await round_trip(body)
    return run


@app.get("/api/voice-agent/personas")
def voice_agent_personas() -> dict:
    return {
        "personas": voice_agent.personas(),
        "languages": LANGUAGES,
        "model": config.AGENT_MODEL,
        "engines": {"pipeline": True, "hosted": get_settings().hosted_agent_configured},
    }


@app.get("/api/voice-agent/seeded")
def voice_agent_seeded() -> dict:
    """A saved conversation, so that the tab can open with one. Free."""
    return showcase.seeded_conversation()


@app.post("/api/voice-agent/turn")
async def voice_agent_turn(body: VoiceAgentRequest) -> VoiceAgentTurn:
    persona = voice_agent.PERSONAS[body.persona_id]
    history = [turn.model_dump() for turn in body.history]
    script, dropped, answer, shield_result = await voice_agent.reply(
        persona, body.language, body.message, history, body.engine, get_settings(), body.shield
    )
    speaker = voice_agent.speaker_for(persona, body.language)
    run, heard = await round_trip(
        # The Shield has already seen the reply, with everything that the agent wrote.
        StressTestRequest(text=script, language_code=body.language, speaker=speaker, shield=False)
    )
    wait = answer.latency_ms + run.tts_latency_ms
    return VoiceAgentTurn(
        run_id=run.id,
        persona_id=body.persona_id,
        engine=body.engine,
        language=body.language,
        speaker=speaker,
        reply_script=script,
        dropped_tags=dropped,
        audio_url=run.audio_url,
        expected_text=run.expected_text,
        transcript=run.asr_transcript,
        wer=run.wer,
        adjusted_wer=run.adjusted_wer,
        cer=run.cer,
        tag_leaks=run.leaked_tags,
        warnings=run.warnings,
        latencies_ms={
            "llm": answer.latency_ms,
            "tts": run.tts_latency_ms,
            "asr": run.asr_latency_ms,
            "caller_wait": wait,
            "total": wait + run.asr_latency_ms,
        },
        request_ids={"llm": answer.request_id, "tts": run.request_id, "asr": heard.request_id},
        shield_result=shield_result,
        postflight=run.postflight,
    )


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


async def _clip_content(file: UploadFile | None, clip_id: str | None) -> bytes:
    """An upload, or a clip that this app made."""
    if (file is None) == (clip_id is None):
        raise HTTPException(400, "Send either a file or a clip_id.")
    if file is not None:
        return await uploads.read(file)
    path = store.clip_path(clip_id)
    if path is None:
        raise HTTPException(404, "Clip not found")
    return path.read_bytes()


@app.post("/api/dictate")
async def dictate(
    file: Annotated[UploadFile | None, File()] = None,
    clip_id: Annotated[str | None, Form()] = None,
    language_code: Annotated[LanguageOrAuto, Form()] = "auto",
) -> DictateResponse:
    content = await _clip_content(file, clip_id)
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


@app.post("/api/prism/evaluate")
async def evaluate(body: EvaluateRequest) -> Evaluation:
    name = next(l["name"] for l in LANGUAGES if l["code"] == body.language_code)
    return Evaluation(
        **await quality.evaluate(
            body.text, name, body.source_text, body.transcript, get_settings()
        )
    )


@app.post("/api/semantic-similarity")
async def semantic_similarity(body: SimilarityRequest) -> SimilarityResponse:
    return SimilarityResponse(**await quality.similarity(body.text, body.other, get_settings()))


@app.post("/api/token-factory/compare")
async def token_factory_compare(body: CompareRequest) -> Comparison:
    run = store.get_run(body.run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return Comparison(
        run_id=body.run_id, **await quality.second_opinion(run, body.model, get_settings())
    )


@app.get("/api/findings/matrix")
def findings_matrix() -> dict:
    return findings.matrix()


@app.get("/api/findings/bugs")
def findings_bugs() -> dict:
    """The numbered bug list, with clips, waveform markers and disagreement chains."""
    return findings.bugs()


@app.get("/api/findings/comparison")
def findings_comparison() -> dict:
    """The latest voice against bulbul:v3, the streaming tests, and the repeat study."""
    return findings.comparison()


@app.get("/api/findings/languages")
def findings_languages() -> dict:
    return findings.languages()


class Markdown(Response):
    media_type = "text/markdown"


@app.get("/api/findings/export.md", response_class=Markdown)
def findings_export() -> Markdown:
    name = 'attachment; filename="sarvam-voice-lab-bugs.md"'
    return Markdown(findings.dossier(), headers={"Content-Disposition": name})


@app.get("/api/cowork/manifest", operation_id="get_manifest")
def cowork_manifest() -> dict:
    """The connector URL, skill, knowledge base and schedule for a Cowork agent."""
    return cowork.manifest()


@app.get("/api/cowork/skill", operation_id="get_skill", response_class=Markdown)
def cowork_skill() -> Markdown:
    """The SKILL.md file to upload to Cowork."""
    return Markdown(cowork.skill())


@app.get("/api/cowork/openapi.json", include_in_schema=False)
def cowork_openapi() -> FileResponse:
    return FileResponse(config.COWORK_DIR / "openapi.json", media_type="application/json")


@app.get("/api/cowork/knowledge", operation_id="get_findings", response_class=Markdown)
def cowork_knowledge() -> Markdown:
    """The full findings report, for a knowledge base."""
    return Markdown(cowork.knowledge())


@app.post("/api/cowork/audit", operation_id="run_voice_qa_audit")
async def cowork_audit(request: Request, body: cowork.AuditRequest | None = None) -> cowork.Audit:
    """Benchmark health, open bugs, tag-leak counts and recommended checks.

    Free by default, because it reads saved evidence. With `live`, it also runs one regression
    probe against the live voice, which uses paid credits.
    """
    body = body or cowork.AuditRequest()
    result = cowork.audit()
    if body.live:
        limits.charge(request.scope)
        probe = next(c for c in result.recommended_checks if c.probe_id == body.probe_id)
        run, _ = await round_trip(
            StressTestRequest(
                text=probe.script,
                language_code=probe.language_code,
                speaker=probe.speaker,
                preset_id=probe.probe_id,
                shield=False,  # the point is to see whether the voice still reads the tag
            )
        )
        result.live_check = cowork.live_check(probe.probe_id, run.model_dump())
    return result


@app.post("/api/cowork/mcp", include_in_schema=False)
async def cowork_mcp(request: Request) -> Response:
    """The MCP server behind the Cowork connector."""
    try:
        message = await request.json()
    except ValueError:
        error = {"code": -32700, "message": "The body is not JSON."}
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": error}, status_code=400)
    answer = cowork.mcp(message)
    return Response(status_code=202) if answer is None else JSONResponse(answer)


@app.get("/api/cowork/mcp", include_in_schema=False)
def cowork_mcp_stream() -> None:
    """MCP clients ask for a stream here. 405 tells them that there is none."""
    raise HTTPException(405, "Send MCP messages with POST.", headers={"Allow": "POST"})


@app.post("/api/dub")
async def dub(
    target_language_code: Annotated[Language, Form()],
    source_language_code: Annotated[LanguageOrAuto, Form()] = "auto",
    file: Annotated[UploadFile | None, File()] = None,
    clip_id: Annotated[str | None, Form()] = None,
) -> DubResponse:
    if source_language_code == target_language_code:
        raise HTTPException(400, "The clip is already in that language.")
    content = await _clip_content(file, clip_id)
    wav = await asyncio.to_thread(uploads.dubbing_audio, content)
    return DubResponse(
        **await dubbing.start(wav, source_language_code, target_language_code, get_settings())
    )


@app.get("/api/dub/{dub_id}")
async def dub_status(dub_id: str) -> DubResponse:
    return DubResponse(**await dubbing.status(dub_id, get_settings()))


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


VIDEO_CACHE = {"Cache-Control": "public, max-age=3600"}


@app.api_route("/demo.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def demo_video() -> FileResponse:
    path = config.STATIC_DIR / "demo.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4", headers=VIDEO_CACHE)


@app.api_route("/demo-v2.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def demo_video_v2() -> FileResponse:
    path = config.STATIC_DIR / "demo-v2.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4", headers=VIDEO_CACHE)


@app.api_route("/demo-v3.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def demo_video_v3() -> FileResponse:
    path = config.STATIC_DIR / "demo-v3.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4", headers=VIDEO_CACHE)


@app.api_route("/checkpoint2.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def checkpoint2_video() -> FileResponse:
    path = config.STATIC_DIR / "checkpoint2.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4", headers=VIDEO_CACHE)


@app.api_route("/bug12-{half}.wav", methods=["GET", "HEAD"], include_in_schema=False)
def bug12_clip(half: Literal["before", "after", "words"]) -> FileResponse:
    path = config.STATIC_DIR / f"bug12-{half}.wav"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="audio/wav", headers=VIDEO_CACHE)


@app.api_route("/checkpoint3.mp4", methods=["GET", "HEAD"], include_in_schema=False)
def checkpoint3_video() -> FileResponse:
    path = config.STATIC_DIR / "checkpoint3.mp4"
    if not path.is_file():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="video/mp4", headers=VIDEO_CACHE)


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
        if path.startswith("assets/"):
            cache = "public, max-age=31536000, immutable"
        else:
            # Icons, the social card, robots.txt and recordings keep their names when they change.
            cache = "public, max-age=3600"
        return FileResponse(asset, headers={"Cache-Control": cache})
    if path != "index.html" and (path.startswith("assets/") or PurePosixPath(path).suffix):
        raise HTTPException(404, "Not found")  # a missing file, not a page of the app
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
