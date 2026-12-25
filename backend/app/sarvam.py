"""The only module that talks to Sarvam. Everything it returns or raises is scrubbed."""

import asyncio
import base64
import re
import time
import wave
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from .audio import join_wavs, split_for_asr
from .catalog import LANGUAGE_CODES
from .config import (
    ASR_MODEL,
    CHAT_MAX_TOKENS,
    CHAT_MODEL,
    DOCUMENT_TIMEOUT_S,
    TRANSLATE_MODEL,
    UPSTREAM_TIMEOUT_S,
    Settings,
)
from .metrics import TAG_RE, normalize, strip_tags
from .script import protect_tags, restore_tags, table_text

# No automatic retries: they would hide in the latency numbers and can bill twice.
_REQUEST_OPTIONS = {"timeout_in_seconds": UPSTREAM_TIMEOUT_S, "max_retries": 0}


class SarvamError(Exception):
    """An upstream failure whose message is safe to show to the client."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass
class Speech:
    audio: bytes
    latency_ms: int
    warnings: list[str] = field(default_factory=list)
    request_id: str | None = None


@dataclass
class Transcript:
    text: str
    latency_ms: int


def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT_S)


def _translate(error: Exception, settings: Settings, step: str) -> SarvamError:
    if isinstance(error, httpx.TimeoutException):
        return SarvamError(504, f"{step} timed out after {UPSTREAM_TIMEOUT_S} seconds.")
    if not isinstance(error, ApiError):
        return SarvamError(502, f"{step} failed: could not reach Sarvam.")

    status = error.status_code or 502
    if status in (401, 403):
        return SarvamError(502, f"{step} failed: Sarvam rejected the server's API key.")

    # Typed SDK errors carry a model in `body`; untyped ones carry the raw JSON.
    body = error.body
    if hasattr(body, "model_dump"):
        body = body.model_dump()
    detail = body.get("error") if isinstance(body, dict) else None
    message = detail.get("message") if isinstance(detail, dict) else None
    # A bad speaker is answered with every valid speaker, so cut long messages.
    message = settings.scrub(str(message or "no details given"))
    if len(message) > 300:
        message = message[:300].rstrip() + "…"
    passthrough = {400: 400, 402: 402, 422: 400, 429: 429}
    return SarvamError(passthrough.get(status, 502), f"{step} failed: {message}")


async def synthesize(text: str, language_code: str, speaker: str, settings: Settings) -> Speech:
    step = "Speech synthesis"
    if not settings.api_key or not settings.tts_model:
        raise SarvamError(503, "The server is missing its Sarvam API key or model setting.")

    async with _http_client() as http:
        client = AsyncSarvamAI(api_subscription_key=settings.api_key, httpx_client=http)
        started = time.perf_counter()
        try:
            response = await client.text_to_speech.convert(
                text=text,
                language_code=language_code,
                speaker=speaker,
                model=settings.tts_model,
                output_audio_codec="wav",
                request_options=_REQUEST_OPTIONS,
            )
        except (ApiError, httpx.HTTPError) as error:
            # `from None`: the original error text can name the model in a traceback.
            raise _translate(error, settings, step) from None
        latency_ms = round((time.perf_counter() - started) * 1000)

    try:
        audio = join_wavs([base64.b64decode(part) for part in response.audios or []])
    except (ValueError, EOFError, wave.Error):
        raise SarvamError(502, f"{step} returned unreadable audio.") from None
    if not audio:
        raise SarvamError(502, f"{step} returned no audio.")
    return Speech(
        audio=audio,
        latency_ms=latency_ms,
        warnings=[settings.scrub(str(w)) for w in response.warnings or []],
        request_id=response.request_id,
    )


def asr_mode(expected_text: str, language_code: str) -> str:
    """Pick the output style that is written the way the reference is written.

    A mismatch would count as word errors although the speech was right: "phone"
    against "फोन", or "5" against "five".
    """
    if language_code != "en-IN" and re.search(r"[A-Za-z]", expected_text):
        return "codemix"
    if re.search(r"\d", expected_text):
        return "transcribe"
    return "verbatim"


async def transcribe(
    wav: bytes, expected_text: str, language_code: str, settings: Settings
) -> Transcript:
    step = "Speech recognition"
    texts = []
    async with _http_client() as http:
        client = AsyncSarvamAI(api_subscription_key=settings.api_key, httpx_client=http)
        started = time.perf_counter()
        try:
            for part in split_for_asr(wav):
                response = await client.speech_to_text.transcribe(
                    file=("clip.wav", part, "audio/wav"),
                    model=ASR_MODEL,
                    mode=asr_mode(expected_text, language_code),
                    language_code=language_code,
                    request_options=_REQUEST_OPTIONS,
                )
                texts.append((response.transcript or "").strip())
        except (ApiError, httpx.HTTPError) as error:
            raise _translate(error, settings, step) from None
        latency_ms = round((time.perf_counter() - started) * 1000)
    return Transcript(text=" ".join(t for t in texts if t), latency_ms=latency_ms)


@asynccontextmanager
async def _session(settings: Settings, step: str):
    """An SDK client whose failures come out as scrubbed SarvamErrors."""
    if not settings.api_key:
        raise SarvamError(503, "The server is missing its Sarvam API key.")
    async with _http_client() as http:
        try:
            yield AsyncSarvamAI(api_subscription_key=settings.api_key, httpx_client=http)
        except (ApiError, httpx.HTTPError) as error:
            raise _translate(error, settings, step) from None


# --- Mayura ------------------------------------------------------------------


@dataclass
class Translation:
    text: str
    source_language_code: str
    latency_ms: int


async def identify_language(text: str, settings: Settings) -> str | None:
    """The language of a text, or None if it is unclear or not one we can speak."""
    async with _session(settings, "Language detection") as client:
        response = await client.text.identify_language(
            input=strip_tags(text)[:1000], request_options=_REQUEST_OPTIONS
        )
    return response.language_code if response.language_code in LANGUAGE_CODES else None


async def translate(text: str, source: str, target: str, settings: Settings) -> Translation:
    """Translate the spoken words. Tags come back unchanged and in the same order."""
    started = time.perf_counter()
    if source == "auto":
        source = await identify_language(text, settings) or "auto"
    if source == target:
        raise SarvamError(400, "The script is already in that language.")

    async with _session(settings, "Translation") as client:

        async def call(words: str) -> str:
            response = await client.text.translate(
                input=words,
                source_language_code=source,
                target_language_code=target,
                model=TRANSLATE_MODEL,
                mode="classic-colloquial",  # spoken style, with fewer English words than "modern"
                output_script="fully-native",
                request_options=_REQUEST_OPTIONS,
            )
            return settings.scrub(response.translated_text.strip())

        # One call keeps the context of the whole script. If the translator damaged a
        # marker, translate between the tags instead, which cannot lose any.
        marked, tags = protect_tags(text)
        translated = restore_tags(await call(marked), tags)
        if translated is None:
            pieces = [piece.strip() for piece in TAG_RE.split(text)]
            spoken = await asyncio.gather(*(call(p) if normalize(p) else _same(p) for p in pieces))
            translated = " ".join(
                part for pair in zip(spoken, [*tags, ""]) for part in pair if part
            )
    if not normalize(strip_tags(translated)):
        raise SarvamError(502, "Translation returned no text.")
    return Translation(translated, source, round((time.perf_counter() - started) * 1000))


async def _same(text: str) -> str:
    return text


# --- Sarvam 105B -------------------------------------------------------------


async def chat(system: str, user: str, settings: Settings, schema: dict | None = None) -> str:
    """The answer, or "" if the model used up its token budget on reasoning.

    With a JSON schema the model skips its reasoning: a quick answer that is always
    complete, but less careful.
    """
    options = {"reasoning_effort": "low"}
    if schema:
        json_schema = {"name": "answer", "schema": schema, "strict": True}
        options = {"response_format": {"type": "json_schema", "json_schema": json_schema}}
    async with _session(settings, "Sarvam 105B") as client:
        response = await client.chat.completions(
            model=CHAT_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_tokens=CHAT_MAX_TOKENS,
            temperature=0.4,
            request_options=_REQUEST_OPTIONS,
            **options,
        )
    # `reasoning_content` is not an answer, so it is never used in place of one.
    content = response.choices[0].message.content if response.choices else None
    return settings.scrub((content or "").strip())


# --- Dictate -----------------------------------------------------------------


@dataclass
class Dictation:
    text: str
    transcript: str
    language_code: str | None
    latency_ms: int


async def dictate(
    parts: list[bytes], extension: str, mime_type: str, language_code: str, settings: Settings
) -> Dictation:
    # Dictate and the other APIs use different codes for Odia.
    language = {"od-IN": "or-IN"}.get(language_code, language_code)
    texts, transcripts, detected = [], [], None
    started = time.perf_counter()
    async with _session(settings, "Dictation") as client:
        for part in parts:
            response = await client.dictate.transcribe(
                file=(f"recording.{extension}", part, mime_type),
                language_code=language,
                request_options=_REQUEST_OPTIONS,
            )
            texts.append(response.text.strip())
            transcripts.append(response.transcript.strip())
            detected = detected or response.language_code
    detected = {"or-IN": "od-IN"}.get(detected, detected)
    return Dictation(
        text=settings.scrub(" ".join(filter(None, texts))),
        transcript=settings.scrub(" ".join(filter(None, transcripts))),
        language_code=detected if detected in LANGUAGE_CODES else None,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )


# --- Document AI -------------------------------------------------------------


@dataclass
class Document:
    text: str
    page_count: int
    latency_ms: int


async def extract_document(
    content: bytes, extension: str, mime_type: str, settings: Settings
) -> Document:
    step = "Document extraction"
    started = time.perf_counter()
    async with _session(settings, step) as client:
        job = await client.doc_ai.parse(
            file=[(f"document.{extension}", content, mime_type)],
            output_format="md",
            request_options=_REQUEST_OPTIONS,
        )
        while True:
            status = await client.doc_ai.get_status(job.job_id, request_options=_REQUEST_OPTIONS)
            if status.status not in ("pending", "accepted", "running"):
                break
            if time.perf_counter() - started > DOCUMENT_TIMEOUT_S:
                raise SarvamError(504, f"{step} is taking too long. Try fewer pages.")
            await asyncio.sleep(1)
        if status.status not in ("completed", "partially_completed"):
            reason = status.error.message if status.error else "the document could not be read."
            raise SarvamError(502, f"{step} failed: {settings.scrub(reason)[:300]}")
        results = await client.doc_ai.get_results(job.job_id, request_options=_REQUEST_OPTIONS)

    pages = [page for document in results.documents for page in document.pages or []]
    lines = []
    for page in pages:
        for block in sorted(page.blocks or [], key=lambda b: b.reading_order or 0):
            text = (block.text or "").strip()
            # Only tables hold markup. Elsewhere "<happy>" is part of the script.
            lines.append(table_text(text) if block.layout_tag == "table" else text)
    return Document(
        text=settings.scrub("\n".join(filter(None, lines))),
        page_count=len(pages),
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
