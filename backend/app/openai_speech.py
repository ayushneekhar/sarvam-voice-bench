"""POST /v1/audio/speech: OpenAI's speech request, with the Preflight Shield in front of the voice.

An OpenAI client only needs another base URL. What the Shield did is in the response headers,
because the body is the audio.
"""

import json
import re
from collections import Counter
from typing import Annotated, Literal

from fastapi import HTTPException
from fastapi.responses import Response
from pydantic import AfterValidator, BaseModel, Field, field_validator

from . import config, metrics, sarvam
from .catalog import LANGUAGE_CODES, LANGUAGES
from .shield import shield_text

HEADERS = [
    "X-Sarvam-Shield-Modified", "X-Sarvam-Shield-Changes", "X-Sarvam-Shield-Change-Count",
    "X-Sarvam-Shield-Warnings", "X-Sarvam-Request-Id",
]  # fmt: skip
# Proxies often refuse more than 8 KB of headers in total.
MAX_CHANGES_BYTES = 4000

# Names that OpenAI clients send by default. They all mean the configured voice model.
_ALIASES = {"latest", "tts-1", "tts-1-hd", "gpt-4o-mini-tts"}
_OPENAI_VOICES = {
    "alloy", "ash", "ballad", "cedar", "coral", "echo", "fable", "marin", "nova", "onyx", "sage",
    "shimmer", "verse",
}  # fmt: skip
_SPEAKERS = {language["code"]: language["default_speaker"] for language in LANGUAGES}
_V3_SPEAKER = "shubh"  # bulbul:v3 has voices of its own, and this is its default
_MIME = {"mp3": "audio/mpeg", "wav": "audio/wav"}
_BLOCKS = {  # Unicode blocks of 128 characters, from U+0900
    0: "hi-IN", 1: "bn-IN", 2: "pa-IN", 3: "gu-IN", 4: "od-IN", 5: "ta-IN", 6: "te-IN", 7: "kn-IN",
    8: "ml-IN",
}  # fmt: skip


def _known_language(value: str) -> str:
    if value not in LANGUAGE_CODES:
        raise ValueError("unsupported language_code")
    return value


class SpeechRequest(BaseModel):
    model: str = Field(max_length=64)
    input: str = Field(min_length=1, max_length=config.MAX_TEXT_CHARS)
    voice: str = Field(default="alloy", pattern=r"^[a-z0-9_]{1,64}$")
    response_format: Literal["mp3", "wav"] = "mp3"
    speed: float | None = Field(default=None, ge=0.5, le=2.0)  # the range that the voice has
    language_code: Annotated[str, AfterValidator(_known_language)] | None = None

    @field_validator("model")
    @classmethod
    def is_known(cls, value: str) -> str:
        if value not in _ALIASES and value not in config.PUBLIC_TTS_MODELS:
            names = ", ".join(sorted(_ALIASES | set(config.PUBLIC_TTS_MODELS)))
            raise ValueError(f"unknown model, use one of: {names}")
        return value


def guess_language(text: str) -> str:
    """By script, for clients that cannot send a language. Devanagari counts as Hindi."""
    letters = re.findall("[\u0900-\u0963\u0966-\u0d7f]", metrics.strip_tags(text))
    blocks = Counter((ord(letter) - 0x0900) // 0x80 for letter in letters)
    return _BLOCKS[blocks.most_common(1)[0][0]] if blocks else "en-IN"


def _changes(fixes: list[dict]) -> str:
    """ASCII JSON, so any script survives in a header. Cut at a whole entry if it is too long."""
    kept = list(fixes)
    while len(line := json.dumps(kept, separators=(",", ":"))) > MAX_CHANGES_BYTES:
        kept.pop()
    return line


async def speak(body: SpeechRequest, settings: config.Settings) -> Response:
    language = body.language_code or guess_language(body.input)
    shield = shield_text(body.input, language)
    if not metrics.normalize(metrics.strip_tags(shield["cleaned"])):
        raise HTTPException(422, "Nothing is left to speak once the markup is removed.")
    speaker = body.voice
    if speaker in _OPENAI_VOICES:
        speaker = _V3_SPEAKER if body.model == "bulbul:v3" else _SPEAKERS[language]
    speech = await sarvam.synthesize(
        shield["cleaned"], language, speaker, settings,
        model=body.model if body.model in config.PUBLIC_TTS_MODELS else None,
        codec=body.response_format, pace=body.speed,
    )  # fmt: skip
    rules = dict.fromkeys(warning["rule"] for warning in shield["warnings"])
    values = [
        "true" if shield["changed"] else "false", _changes(shield["fixes"]), str(len(shield["fixes"])),
        ",".join(rules), speech.request_id or "",
    ]  # fmt: skip
    return Response(speech.audio, media_type=_MIME[body.response_format], headers=dict(zip(HEADERS, values)))
