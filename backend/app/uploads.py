"""Checks on uploaded files. The type comes from the content, never from the browser."""

import io
import wave

from fastapi import HTTPException, UploadFile
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .audio import split_for_asr
from .config import MAX_DOCUMENT_PAGES, MAX_UPLOAD_BYTES

_MAX_DICTATE_PARTS = 3


async def read(file: UploadFile) -> bytes:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The upload is too large.")
    if not content:
        raise HTTPException(400, "The file is empty.")
    return content


def audio_type(content: bytes) -> tuple[str, str]:
    """(extension, MIME type) of a recording."""
    if content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        return "wav", "audio/wav"
    if content[:4] == b"\x1a\x45\xdf\xa3":
        return "webm", "audio/webm"
    if content[:4] == b"OggS":
        return "ogg", "audio/ogg"
    if content[4:8] == b"ftyp":
        return "mp4", "audio/mp4"
    if content[:3] == b"ID3" or (
        len(content) > 1 and content[0] == 0xFF and content[1] & 0xE0 == 0xE0 and content[1] & 0x06
    ):
        return "mp3", "audio/mpeg"
    raise HTTPException(415, "Upload a WAV, WebM, MP3, OGG or M4A recording.")


def dictation_parts(content: bytes, extension: str) -> list[bytes]:
    """Dictate takes 30 s at most. WAVs can be split here, other formats cannot."""
    if extension != "wav":
        return [content]
    try:
        parts = split_for_asr(content)
    except (wave.Error, EOFError, ValueError, ZeroDivisionError):
        return [content]  # an unusual WAV: let Sarvam judge it
    if len(parts) > _MAX_DICTATE_PARTS:
        raise HTTPException(413, "The recording is too long. Keep it under a minute.")
    return parts


def document_type(content: bytes) -> tuple[str, str]:
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", "image/png"
    if content[:3] == b"\xff\xd8\xff":
        return "jpg", "image/jpeg"
    if b"%PDF-" in content[:1024]:
        return "pdf", "application/pdf"
    raise HTTPException(415, "Upload a PDF, PNG or JPEG file.")


def check_pages(pdf: bytes) -> None:
    """Pages are billed one by one, so long documents are turned away before the upload."""
    try:
        reader = PdfReader(io.BytesIO(pdf))
        pages = 0 if reader.is_encrypted else len(reader.pages)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pages = 0
    if not pages:
        raise HTTPException(400, "The PDF is damaged or password protected.")
    if pages > MAX_DOCUMENT_PAGES:
        raise HTTPException(413, f"The PDF has {pages} pages. The limit is {MAX_DOCUMENT_PAGES}.")
