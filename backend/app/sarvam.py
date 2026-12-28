"""The only module that talks to Sarvam. Everything it returns or raises is scrubbed."""

import asyncio
import base64
import io
import re
import time
import wave
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field

import httpx
from pydantic import SecretStr, ValidationError
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from .audio import join_wavs, split_for_asr
from .catalog import LANGUAGE_CODES
from .config import (
    AGENT_GREETING_S,
    AGENT_MAX_TOKENS,
    AGENT_MODEL,
    AGENT_TIMEOUT_S,
    ASR_MODEL,
    CHAT_MAX_TOKENS,
    CHAT_MODEL,
    DOCUMENT_TIMEOUT_S,
    EMBEDDING_MODEL,
    PRISM_MODEL,
    TOKEN_FACTORY_URL,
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
    request_id: str | None = None  # of the first part, if the clip had to be split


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
    if not isinstance(detail, dict):  # the dubbing API puts the message at the top level
        detail = body if isinstance(body, dict) else {}
    message = detail.get("message")
    # A bad speaker is answered with every valid speaker, so cut long messages.
    message = settings.scrub(str(message or "no details given"))
    if len(message) > 300:
        message = message[:300].rstrip() + "…"
    passthrough = {400: 400, 402: 402, 422: 400, 429: 429}
    return SarvamError(passthrough.get(status, 502), f"{step} failed: {message}")


async def synthesize(
    text: str,
    language_code: str,
    speaker: str,
    settings: Settings,
    *,
    model: str | None = None,  # a public model instead of the configured one
    codec: str = "wav",
    pace: float | None = None,
) -> Speech:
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
                model=model or settings.tts_model,
                output_audio_codec=codec,
                request_options=_REQUEST_OPTIONS,
                **({} if pace is None else {"pace": pace}),
            )
        except (ApiError, httpx.HTTPError) as error:
            # `from None`: the original error text can name the model in a traceback.
            raise _translate(error, settings, step) from None
        latency_ms = round((time.perf_counter() - started) * 1000)

    try:
        parts = [base64.b64decode(part) for part in response.audios or []]
        audio = join_wavs(parts) if codec == "wav" else b"".join(parts)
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
    wav: bytes,
    expected_text: str,
    language_code: str,
    settings: Settings,
    mode: str | None = None,
) -> Transcript:
    step = "Speech recognition"
    texts = []
    request_id = None
    async with _http_client() as http:
        client = AsyncSarvamAI(api_subscription_key=settings.api_key, httpx_client=http)
        started = time.perf_counter()
        try:
            for part in split_for_asr(wav):
                response = await client.speech_to_text.transcribe(
                    file=("clip.wav", part, "audio/wav"),
                    model=ASR_MODEL,
                    mode=mode or asr_mode(expected_text, language_code),
                    language_code=language_code,
                    request_options=_REQUEST_OPTIONS,
                )
                texts.append((response.transcript or "").strip())
                request_id = request_id or response.request_id
        except (ApiError, httpx.HTTPError) as error:
            raise _translate(error, settings, step) from None
        latency_ms = round((time.perf_counter() - started) * 1000)
    return Transcript(" ".join(t for t in texts if t), latency_ms, request_id)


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
        except ValidationError:  # an answer that the SDK's models do not expect
            raise SarvamError(502, f"{step} returned an unexpected answer.") from None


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


# --- Sarvam Prism ------------------------------------------------------------


@dataclass
class Decisions:
    probabilities: dict[str, float]
    latency_ms: int


async def decide(state: dict, questions: dict[str, dict], settings: Settings) -> Decisions:
    """The probability of "yes" for every question, from one forward pass of Prism."""
    started = time.perf_counter()
    async with _session(settings, "Sarvam Prism") as client:
        response = await client.decisions.create(
            model=PRISM_MODEL,
            state=state,
            questions={key: {"type": "noul", **question} for key, question in questions.items()},
            request_options=_REQUEST_OPTIONS,
        )
    answers = {key: getattr(answer, "noul", None) for key, answer in response.answers.items()}
    if any(answers.get(key) is None for key in questions):
        raise SarvamError(502, "Sarvam Prism left a question unanswered. Please try again.")
    return Decisions(
        probabilities={key: round(answers[key], 4) for key in questions},
        latency_ms=round((time.perf_counter() - started) * 1000),
    )


# --- Token Factory: open-weight chat models and embeddings ---------------------


@dataclass
class Completion:
    text: str
    model: str
    latency_ms: int
    request_id: str | None


async def _token_factory_chat(
    model: str, messages: list[dict], max_tokens: int, settings: Settings, step: str, **options
) -> Completion:
    """One answer from Token Factory's OpenAI-compatible /v2/chat/completions."""
    started = time.perf_counter()
    async with _session(settings, step) as client:
        response = await client.chat.completions_v2(
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            request_options=_REQUEST_OPTIONS,
            **options,
        )
    content = response.choices[0].message.content if response.choices else None
    return Completion(
        text=settings.scrub((content or "").strip()),
        model=model,
        latency_ms=round((time.perf_counter() - started) * 1000),
        request_id=response.id,
    )


async def token_factory_judge(
    model: str, system: str, user: str, schema: dict, settings: Settings
) -> Completion:
    """A JSON answer from any Token Factory chat model, such as Gemma, Qwen or DeepSeek."""
    json_schema = {"name": "verdict", "schema": schema, "strict": True}
    return await _token_factory_chat(
        model,
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        # DeepSeek reasons before it answers, even with a schema.
        max_tokens=4_000,
        settings=settings,
        step=f"Token Factory ({model})",
        temperature=0,
        response_format={"type": "json_schema", "json_schema": json_schema},
    )


@dataclass
class Embeddings:
    vectors: list[list[float]]
    latency_ms: int


async def embed(texts: list[str], settings: Settings) -> Embeddings:
    """One unit vector per text, from Token Factory's OpenAI-compatible /v2/embeddings.

    The SDK has no method for this endpoint, so the request is written out.
    """
    step = "Token Factory"
    started = time.perf_counter()
    async with _session(settings, step):
        async with _http_client() as http:
            response = await http.post(
                f"{TOKEN_FACTORY_URL}/embeddings",
                headers={"api-subscription-key": settings.api_key},
                # The model expects its task in front of every text; the API does not add it.
                json={
                    "model": EMBEDDING_MODEL,
                    "input": [f"task: sentence similarity | query: {text}" for text in texts],
                },
            )
        try:
            body = response.json()
        except ValueError:
            body = None
        if not response.is_success:
            raise ApiError(status_code=response.status_code, body=body)
    try:
        items = sorted(body["data"], key=lambda item: item["index"])
        vectors = [[float(x) for x in item["embedding"]] for item in items]
    except (KeyError, TypeError, ValueError):
        vectors = []
    if len(vectors) != len(texts) or len({len(v) for v in vectors}) != 1 or not vectors[0]:
        raise SarvamError(502, f"{step} returned no usable embeddings.")
    return Embeddings(vectors, round((time.perf_counter() - started) * 1000))


# --- Voice Agents ------------------------------------------------------------


async def agent_reply(messages: list[dict], settings: Settings) -> Completion:
    """The next line of an agent that this app runs itself, from the dialogue model that
    Voice Agents documents. It is served by Token Factory's chat endpoint."""
    return await _token_factory_chat(
        AGENT_MODEL, messages, AGENT_MAX_TOKENS, settings, "Voice agent", temperature=0.7
    )


async def hosted_agent_reply(message: str, settings: Settings) -> Completion:
    """The reply of an agent hosted on Sarvam's Voice Agents platform (Samvaad), over its
    WebSocket text channel. One session per call. The agent must have a committed version.
    """
    step = "Voice Agents"
    if not settings.hosted_agent_configured:
        raise SarvamError(
            503,
            "No hosted Voice Agent is configured on this server. Use the pipeline engine, or set "
            "the SARVAM_VOICE_AGENT_* values.",
        )
    try:
        from sarvam_conv_ai_sdk import AsyncSamvaadAgent, InteractionConfig, InteractionType
        from sarvam_conv_ai_sdk.messages.types import UserIdentifierType
    except ImportError:
        raise SarvamError(503, "The server is missing the sarvam-conv-ai-sdk package.") from None

    replies: asyncio.Queue[str] = asyncio.Queue()
    chunks: list[str] = []

    async def on_text(message) -> None:
        chunks.append(message.text)
        if getattr(message, "status", "completed") == "completed":
            replies.put_nowait("".join(chunks).strip())
            chunks.clear()

    agent = AsyncSamvaadAgent(
        api_key=SecretStr(settings.agent_key),
        config=InteractionConfig(
            user_identifier_type=UserIdentifierType.CUSTOM,
            user_identifier="voice-lab",
            org_id=settings.agent_org,
            workspace_id=settings.agent_workspace,
            app_id=settings.agent_app,
            interaction_type=InteractionType.CHAT,
            sample_rate=16000,
        ),
        text_callback=on_text,
    )
    try:
        async with asyncio.timeout(AGENT_TIMEOUT_S):
            await agent.start()
            if not await agent.wait_for_connect(timeout=AGENT_TIMEOUT_S):
                raise SarvamError(502, f"{step} failed: the agent did not connect.")
            # An agent may greet first. That line is not the answer to our message.
            with suppress(TimeoutError):
                await asyncio.wait_for(replies.get(), AGENT_GREETING_S)
            started = time.perf_counter()
            await agent.send_text(message)
            text = ""
            while not text:
                text = await replies.get()
            latency_ms = round((time.perf_counter() - started) * 1000)
            interaction_id = agent.get_interaction_id()
    except TimeoutError:
        raise SarvamError(504, f"{step} timed out after {AGENT_TIMEOUT_S} seconds.") from None
    except SarvamError:
        raise
    except Exception:  # the SDK raises bare Exceptions, which can quote a signed URL
        raise SarvamError(502, f"{step} failed: the hosted agent could not be reached.") from None
    finally:
        await agent.stop()
    return Completion(settings.scrub(text), "voice-agents", latency_ms, interaction_id)


# --- Content Studio (dubbing) ------------------------------------------------


@dataclass
class DubProgress:
    state: str  # "running", "completed" or "failed"
    percent: int
    step: str
    audio: bytes | None = None


def _dubbing_code(language_code: str) -> str:
    return {"od-IN": "or-IN"}.get(language_code, language_code)


async def start_dub(wav: bytes, source: str, target: str, settings: Settings) -> str:
    """Create a dubbing job in the speaker's own voice, upload the clip and start it."""
    step = "Dubbing"
    async with _session(settings, step) as client:
        created = await client.dubbing.create(
            source_language_code=_dubbing_code(source),
            target_language_codes=[_dubbing_code(target)],
            export_options=["audio"],
            voice_cloning=True,
            num_speakers=1,
            editor_flow=False,  # true doubles the price and turns the export off
            job_name="voice-lab",
            request_options=_REQUEST_OPTIONS,
        )
        job_id = created.data.job_id
        if not created.data.upload_url:
            raise SarvamError(502, f"{step} failed: Sarvam gave no place to upload the clip.")
        await client.dubbing.upload(
            created.data.upload_url,
            io.BytesIO(wav),
            content_type="audio/wav",
            timeout=UPSTREAM_TIMEOUT_S,
        )
        try:
            await client.dubbing.start(job_id, request_options=_REQUEST_OPTIONS)
        except ValidationError:
            # The live API leaves `job_id` out of a successful answer, which the SDK (0.1.54a1)
            # refuses to parse. The job has started, and its status shows the rest.
            pass
    return job_id


async def dub_progress(job_id: str, settings: Settings) -> DubProgress:
    """Where a job stands, with the dubbed audio once it is ready."""
    step = "Dubbing"
    async with _session(settings, step) as client:
        live = await client.dubbing.get_live_status(job_id, request_options=_REQUEST_OPTIONS)
        job = live.data
        label = settings.scrub(job.current_step_label or "")[:80]
        if job.status in ("failed", "deleted"):
            # An error can quote a signed storage link.
            reason = re.sub(r"https?://\S+", "[link removed]", job.error_message or "")
            reason = settings.scrub(reason).strip()[:300] or "the clip could not be dubbed."
            return DubProgress("failed", job.progress, f"{step} failed: {reason}")
        if job.status not in ("completed", "partial_failure"):
            return DubProgress("running", job.progress, label or "Working")

        # A completed job is still rendering its export, and the list is empty until then.
        exports = await client.dubbing.get_export_status(
            job_id, limit=20, request_options=_REQUEST_OPTIONS
        )
        audio = [export for export in exports.data.exports if export.export_type == "audio"]
        ready = next((e for e in audio if e.status == "completed" and e.download_url), None)
        if ready is None:
            if job.status == "partial_failure" or any(e.status == "failed" for e in audio):
                return DubProgress("failed", job.progress, f"{step} failed: no audio was made.")
            return DubProgress("running", min(job.progress, 99), "Rendering audio")
        # A signed storage link: it must not be sent the API key.
        async with _http_client() as http:
            download = await http.get(ready.download_url)
            download.raise_for_status()
    if download.content[:4] != b"RIFF":
        raise SarvamError(502, f"{step} returned unreadable audio.")
    return DubProgress("completed", 100, "Completed", download.content)
