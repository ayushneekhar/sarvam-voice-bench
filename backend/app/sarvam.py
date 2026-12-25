"""The only module that talks to Sarvam. Everything it returns or raises is scrubbed."""

import base64
import re
import time
import wave
from dataclasses import dataclass, field

import httpx
from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from .audio import join_wavs, split_for_asr
from .config import ASR_MODEL, UPSTREAM_TIMEOUT_S, Settings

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
