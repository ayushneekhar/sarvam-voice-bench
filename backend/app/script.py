"""Text operations on tagged scripts: protect, clean and split."""

import html
import re

from .catalog import EMOTION_TAGS, SOUND_TAGS
from .config import MAX_TEXT_CHARS
from .metrics import TAG_RE

_SUPPORTED = {tag.lower(): tag for tag in EMOTION_TAGS + SOUND_TAGS}
_MARKER = re.compile(r"⟦\s*(\d+)\s*⟧")
_SENTENCE_END = re.compile(r"[.!?।॥]\s+|\n+")


def protect_tags(text: str) -> tuple[str, list[str]]:
    """Swap every tag for a numbered marker that a translator leaves alone."""
    tags: list[str] = []

    def swap(match: re.Match) -> str:
        tags.append(match.group())
        return f"⟦{len(tags) - 1}⟧"

    return TAG_RE.sub(swap, text), tags


def restore_tags(text: str, tags: list[str]) -> str | None:
    """Put the tags back, or None if a marker was lost, repeated, moved or altered."""
    if [int(n) for n in _MARKER.findall(text)] != list(range(len(tags))):
        return None
    restored = _tidy(_MARKER.sub(lambda m: f" {tags[int(m.group(1))]} ", text))
    return None if "⟦" in restored or "⟧" in restored else restored


def _tidy(text: str) -> str:
    """Single spaces, and no blank lines."""
    text = re.sub(r"[^\S\n]+", " ", text)
    return re.sub(r" ?\n\s*", "\n", text).strip()


def clean_script(text: str) -> str:
    """Make model output safe to load: supported tags only, no wrapping, within the limit."""
    text = re.sub(r"^\s*```\w*\s*\n?|\n?\s*```\s*$", "", text).strip().strip('"“”').strip()
    text = TAG_RE.sub(
        lambda m: f" {_SUPPORTED.get(re.sub(r'\s', '', m.group()).lower(), '')} ", text
    )
    text = re.sub(r" +([,.!?;:।])", r"\1", _tidy(text))
    return split_parts(text)[0] if text else ""


def split_parts(text: str, limit: int = MAX_TEXT_CHARS) -> list[str]:
    """Split at sentence ends so that every part fits in the editor."""
    parts, rest = [], text.strip()
    while len(rest) > limit:
        window = rest[: limit + 1]
        ends = [m.end() for m in _SENTENCE_END.finditer(window)]
        cut = ends[-1] if ends else window.rfind(" ")
        if cut <= 0:
            cut = limit
        parts.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    return [*parts, rest] if rest else parts


def table_text(markup: str) -> str:
    """Document AI returns tables as HTML. Rows become lines, cells are comma separated."""
    rows = re.split(r"</tr\s*>", markup, flags=re.I)
    lines = []
    for row in rows:
        cells = [re.sub(r"<[^>]*>", " ", c) for c in re.split(r"</t[dh]\s*>", row, flags=re.I)]
        cells = [" ".join(html.unescape(c).split()) for c in cells]
        if line := ", ".join(c for c in cells if c):
            lines.append(line)
    return "\n".join(lines)
