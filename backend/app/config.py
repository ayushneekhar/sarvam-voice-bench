"""Settings, read from the gitignored `.env.local`. Never log or return these values."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR.parent / ".env.local"
DATA_DIR = BACKEND_DIR / "data"
STATIC_DIR = BACKEND_DIR / "static"
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"
COWORK_DIR = BACKEND_DIR.parent / "cowork"
FINDINGS_FILE = BACKEND_DIR.parent / "FINDINGS.md"
PUBLIC_URL = "https://bulbul.neekhar.dev"

PUBLIC_MODEL_NAME = "Sarvam's latest TTS model"
ASR_MODEL = "saaras:v4"
PUBLIC_TTS_MODELS = ("bulbul:v3", "bulbul:v4-flash")  # both are in Sarvam's public API reference
TRANSLATE_MODEL = "mayura:v1"
CHAT_MODEL = "sarvam-105b"
PRISM_MODEL = "sarvam-prism"
TOKEN_FACTORY_URL = "https://api.sarvam.ai/v2"  # the OpenAI-compatible gateway
EMBEDDING_MODEL = "embeddinggemma-2"
# Open-weight chat models that may judge a run next to Sarvam 105B. The first is the default.
JUDGE_MODELS = ("gemma4", "qwen38-27b", "deepseekv4.1-flash-1214")
# The variant for live dialogue, and the one that Sarvam's own Voice Agents reason with.
AGENT_MODEL = "sarvam-105b-conversations"
AGENT_MAX_TOKENS = 1_000
AGENT_TIMEOUT_S = 30
AGENT_GREETING_S = 2  # how long a hosted agent gets to greet before it is spoken to
# Reasoning tokens count too. Scripts used up to 1,800 and diagnoses up to 7,700, and
# a budget of 800 always ended before the answer started.
CHAT_MAX_TOKENS = 10_000
MAX_TEXT_CHARS = 500
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_PAGES = 10
DOCUMENT_TIMEOUT_S = 75
# Dubbing is billed per second of audio: 30 s cost about 20 rupees.
MAX_DUB_SECONDS = 30
DUB_TIMEOUT_S = 15 * 60
DUB_KEEP_HOURS = 24
UPSTREAM_TIMEOUT_S = 90


@dataclass(frozen=True)
class Settings:
    # repr=False keeps both values out of tracebacks and logs.
    api_key: str = field(default="", repr=False)
    tts_model: str = field(default="", repr=False)
    # An agent built on Sarvam's Voice Agents platform. It has its own key and is optional.
    agent_key: str = field(default="", repr=False)
    agent_org: str = field(default="", repr=False)
    agent_workspace: str = field(default="", repr=False)
    agent_app: str = field(default="", repr=False)

    @property
    def live_configured(self) -> bool:
        return bool(self.api_key and self.tts_model)

    @property
    def hosted_agent_configured(self) -> bool:
        return all((self.agent_key, self.agent_org, self.agent_workspace, self.agent_app))

    def scrub(self, text: str) -> str:
        """Remove the key, the model ID and Sarvam links from upstream text.

        Sarvam's error messages and warnings can name the model, so everything
        that came from upstream passes through here before it is returned or stored.
        """
        text = re.sub(r"https?://\S*sarvam\S*", "[link removed]", text, flags=re.I)
        for secret in (self.api_key, self.agent_key):
            if secret:
                text = text.replace(secret, "[redacted]")
        # Match the ID however it is punctuated: "a:b1-c", "A b1 c", "a_b1_c".
        parts = re.findall(r"[a-z0-9]+", self.tts_model.lower())
        if parts:
            pattern = r"[\W_]*".join(map(re.escape, parts))
            text = re.sub(pattern, PUBLIC_MODEL_NAME, text, flags=re.I)
        return text


def _read(*names: str) -> list[str]:
    values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
    return [(values.get(name) or os.environ.get(name) or "").strip() for name in names]


def get_settings() -> Settings:
    return Settings(
        *_read(
            "SARVAM_API_KEY", "SARVAM_TTS_MODEL", "SARVAM_VOICE_AGENT_API_KEY",
            "SARVAM_VOICE_AGENT_ORG_ID", "SARVAM_VOICE_AGENT_WORKSPACE_ID",
            "SARVAM_VOICE_AGENT_APP_ID",
        )
    )  # fmt: skip


def rate_limits() -> tuple[int, int]:
    """Paid calls allowed per IP, per minute and per hour. 0 turns a limit off."""
    minute, hour = _read("RATE_LIMIT_PER_MINUTE", "RATE_LIMIT_PER_HOUR")
    return (int(minute) if minute.isdigit() else 20, int(hour) if hour.isdigit() else 60)


def global_daily_limit() -> int:
    """Paid calls allowed per UTC day for all visitors together. 0 turns the cap off."""
    (limit,) = _read("GLOBAL_DAILY_LIMIT")
    return int(limit) if limit.isdigit() else 250


def dubbing_daily_limit() -> int:
    """Dubbing jobs allowed per UTC day, within the global cap. 0 turns this cap off."""
    (limit,) = _read("DUBBING_DAILY_LIMIT")
    return int(limit) if limit.isdigit() else 10
