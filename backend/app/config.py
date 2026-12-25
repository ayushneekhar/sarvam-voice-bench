"""Settings, read from the gitignored `.env.local`. Never log or return these values."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR.parent / ".env.local"
DATA_DIR = BACKEND_DIR / "data"

PUBLIC_MODEL_NAME = "Sarvam's latest TTS model"
ASR_MODEL = "saaras:v4"
MAX_TEXT_CHARS = 500
UPSTREAM_TIMEOUT_S = 90


@dataclass(frozen=True)
class Settings:
    # repr=False keeps both values out of tracebacks and logs.
    api_key: str = field(default="", repr=False)
    tts_model: str = field(default="", repr=False)

    def scrub(self, text: str) -> str:
        """Remove the key, the model ID and Sarvam links from upstream text.

        Sarvam's error messages and warnings can name the model, so everything
        that came from upstream passes through here before it is returned or stored.
        """
        text = re.sub(r"https?://\S*sarvam\S*", "[link removed]", text, flags=re.I)
        if self.api_key:
            text = text.replace(self.api_key, "[redacted]")
        # Match the ID however it is punctuated: "a:b1-c", "A b1 c", "a_b1_c".
        parts = re.findall(r"[a-z0-9]+", self.tts_model.lower())
        if parts:
            pattern = r"[\W_]*".join(map(re.escape, parts))
            text = re.sub(pattern, PUBLIC_MODEL_NAME, text, flags=re.I)
        return text


def get_settings() -> Settings:
    values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}

    def read(name: str) -> str:
        return (values.get(name) or os.environ.get(name) or "").strip()

    return Settings(api_key=read("SARVAM_API_KEY"), tts_model=read("SARVAM_TTS_MODEL"))
