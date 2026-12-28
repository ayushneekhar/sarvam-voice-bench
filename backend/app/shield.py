"""Preflight Shield: take out the markup that the voice would read aloud, and warn about the rest.

Plain regular expressions, no model and no network, so it takes well under 0.5 ms for a full
script. Every edit is listed in `fixes`, and a script that needs none comes back unchanged.

The frontend has the same rules. Both are tested against shared/shield_cases.json, so change
that file first. Two things to know when porting a pattern: Python's `\\w` leaves out the vowel
signs of Indic scripts, which is why _WORD adds them, and `[^\\W\\d_]` is `\\p{L}` in JavaScript.
"""

import re
import time

from .catalog import EMOTION_TAGS, SOUND_TAGS

_SUPPORTED = {tag.lower() for tag in EMOTION_TAGS + SOUND_TAGS}  # the voice accepts any case
_HTML = set(
    "a abbr b big blockquote body br center code dd del div dl dt em font footer h1 h2 h3 h4 h5 h6 "
    "head header hr html i img ins kbd li mark ol p pre q s section small span strike strong sub "
    "sup table tbody td th thead tr tt u ul".split()
)
_BREAKS = set("br div dd dl dt h1 h2 h3 h4 h5 h6 hr li ol p td th tr ul".split())  # these end a word
_WORD = r"\w\u0900-\u0963\u0966-\u0D7F"  # letters, digits and Indic vowel signs, without danda
_NAME = r"[^\W\d_][^\s<>\[\]/=,;@.()\"'\\]{0,30}"
_CUT = "\ue000"  # stands where something was removed, until the spaces around it are tidied

# A tag has no space after "<", and holds one or two words, or a name with attributes. That is
# what tells it from a comparison such as "a < b and c > d".
_ANGLE = re.compile(
    rf"<(?P<close>/?)(?P<name>{_NAME})"
    r"(?:(?:\s+[\w:-]+\s*=\s*(?:\"[^\"<>]*\"|'[^'<>]*'|[^\s\"'<>/]+))+|\s+[^\W\d_]{2,30})?\s*/?>"
)
# One to three words. "[1]", "[a, b]" and "items[key]" are not tags.
_BRACKET = re.compile(
    rf"(?<![{_WORD}\]])\[\s*(?P<close>/?)\s*"
    r"[^\W\d_][^\s<>\[\]/=,;@.()\"'\\]{1,30}(?:[ \t]+[^\s\d<>\[\]/=,;@.()\"'\\]{1,30}){0,2}\s*\]"
)
_MARKDOWN = [
    (re.compile(r"^[ \t]*(?:```|~~~)[ \t]*\w*[ \t]*$", re.M), ""),
    (re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$", re.M), ""),
    (re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(?=\S)", re.M), ""),
    (re.compile(r"^[ \t]*[-*+•][ \t]+(?=\S)", re.M), ""),
    (re.compile(r"!?\[([^\[\]\n]{1,200})\]\([^()\s]{1,300}\)"), r"\1"),
    (re.compile(rf"(?<![{_WORD}*])\*\*(?=[^\s*]|\*[^\s*])((?:[^*\n]|\*(?!\*)|\*(?=\*\*(?!\*)))+?)(?<=\S)\*\*(?!\*)"),
     r"\1"),
    (re.compile(rf"(?<![{_WORD}])__(?=[^\s_]|_[^\s_])((?:[^_\n]|_(?!_)|_(?=__(?!_)))+?)(?<=\S)__(?![{_WORD}])"),
     r"\1"),
    (re.compile(rf"(?<![{_WORD}*])\*(?=[^\s*])([^*\n]*?)(?<=\S)\*(?![{_WORD}*])"), r"\1"),
    (re.compile(rf"(?<![{_WORD}])_(?=[^\s_])([^_\n]*?)(?<=\S)_(?![{_WORD}])"), r"\1"),
    (re.compile(r"~~(?=[^\s~])([^~\n]+?)(?<=\S)~~"), r"\1"),
    (re.compile(r"`([^`\n]+)`"), r"\1"),
]
_EMPTY = re.compile(r"<\s*/?\s*>")
_WORD_CHAR = re.compile(f"[{_WORD}]")
_GAP = re.compile(rf"([ \t]*)((?:{_CUT}[ \t]*)*{_CUT})([ \t]*)(?=(\Z|[\n,.!?;:।॥])?)")

_EMOTION = "|".join(tag[1:-1] for tag in EMOTION_TAGS)
_STACKED = re.compile(rf"<(?:{_EMOTION})>(?:\s*<(?:{_EMOTION})>)+", re.I)
# "#A1", "IND-2026-049", "TRX-4471" and "ABC12345", but not "COVID-19", "GPT-4" or "2 BHK".
_CODE = re.compile(
    r"(?<![A-Za-z0-9-])(?:#(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*\d)[A-Z0-9]+(?:-[A-Z0-9]+)*"
    r"|(?=[A-Z0-9-]*\d[A-Z0-9-]*\d[A-Z0-9-]*\d)[A-Z]{2,}[A-Z0-9]*(?:-[A-Z0-9]+)*)(?![A-Za-z0-9])"
)
_UPI = re.compile(
    r"(?<![A-Za-z0-9._-])[A-Za-z0-9][A-Za-z0-9._-]{1,60}@[A-Za-z]{2,30}(?![A-Za-z0-9]|[.@-][A-Za-z0-9])"
)
# Each supported script has ten consecutive decimal digits starting at its zero.
_DIGIT_MAP = {ord(zero) + n: str(n) for zero in "०০੦૦୦௦౦೦൦" for n in range(10)}
_NATIVE_DIGITS = re.compile("[" + "".join(map(chr, _DIGIT_MAP)) + "]+")
_YEAR = re.compile(r"(?<![\d.,/:-])(?:19|20)\d\d(?![\d/:-]|[.,]\d)")
# The frontend does not have these two yet, and shared/shield_cases.json does not list them.
BACKEND_ONLY_WARNINGS = {"native_numerals", "gujarati_year"}

_SCRIPTS = {
    "hi-IN": ("Hindi", "\u0900-\u0963\u0966-\u097f"), "mr-IN": ("Marathi", "\u0900-\u0963\u0966-\u097f"),
    "bn-IN": ("Bengali", "\u0980-\u09ff"), "pa-IN": ("Punjabi", "\u0a00-\u0a7f"),
    "gu-IN": ("Gujarati", "\u0a80-\u0aff"), "od-IN": ("Odia", "\u0b00-\u0b7f"),
    "ta-IN": ("Tamil", "\u0b80-\u0bff"), "te-IN": ("Telugu", "\u0c00-\u0c7f"),
    "kn-IN": ("Kannada", "\u0c80-\u0cff"), "ml-IN": ("Malayalam", "\u0d00-\u0d7f"),
}  # fmt: skip
_NATIVE = {code: re.compile(f"[{letters}]") for code, (_, letters) in _SCRIPTS.items()}
_INDIC = re.compile("[\u0900-\u0963\u0966-\u0d7f]")
_LETTER = re.compile(r"[^\W\d_]")
_ANY_TAG = re.compile(r"<[^<>\n]*>|\[[^\[\]\n]*\]")


def normalize_native_numerals(text: str) -> str:
    """Convert only decimal digits from the nine supported Indic scripts."""
    return text.translate(_DIGIT_MAP)


def _tidy(match: re.Match) -> str:
    before, _, after, end = match.groups()
    start = match.start() == 0 or match.string[match.start() - 1] == "\n"
    return " " if (before or after) and end is None and not start else ""


def _warnings(text: str, language_code: str, numerals: list[dict]) -> list[dict]:
    found = []

    def warn(rule: str, message: str) -> None:
        found.append({"rule": rule, "message": message})

    if numerals:
        pairs = dict.fromkeys(f"{fix['before']} → {fix['after']}" for fix in numerals)
        warn("native_numerals", f"Native digits were converted: {', '.join(pairs)}. Check how they are read.")
    # Converting the digits is not enough: see bug 12 in evidence_repeats.json.
    if language_code == "gu-IN":
        for year in dict.fromkeys(_YEAR.findall(text)):
            warn("gujarati_year", f"{year}: the voice reads Gujarati years digit by digit, also in these "
                 "digits. Write the year in words.")  # fmt: skip
    for match in _STACKED.finditer(text):
        tags = re.findall(r"<[^>]+>", match.group())
        warn("stacked_emotions", f"Only the last of {' '.join(tags)} is performed. Keep one per sentence.")
    for code in dict.fromkeys(_CODE.findall(text)):
        warn("order_code", f"{code}: letters in codes can be swapped or added. Check the audio, or show it.")
    for upi in dict.fromkeys(_UPI.findall(text)):
        warn("upi_id", f"{upi}: letters in UPI IDs can be added. Check the audio, or show it.")

    words = _ANY_TAG.sub(" ", text)
    if language_code == "en-IN":
        if _INDIC.search(words):
            warn("language_mismatch", "This has Indic script but is sent as en-IN, so its numbers are "
                 "read in English.")  # fmt: skip
    elif language_code in _SCRIPTS and _LETTER.search(words) and not _NATIVE[language_code].search(words):
        name = _SCRIPTS[language_code][0]
        warn("language_mismatch", f"This has no {name} script but is sent as {language_code}, so its "
             f"numbers are read in {name}.")  # fmt: skip
    return found


def shield_text(text: str, language_code: str = "en-IN") -> dict:
    """The script without the markup that would be spoken, with every edit and every risk listed."""
    started = time.perf_counter()
    fixes: list[dict] = []

    def fix(rule: str, before: str, after: str = "") -> str:
        fixes.append({"rule": rule, "before": before.strip(), "after": after})
        return after or _CUT

    def angle(match: re.Match) -> str:
        tag, name = match.group(), match["name"].lower()
        if tag.lower() in _SUPPORTED:
            return tag
        if name in _HTML:
            # "a<b>c" can be maths. "<b>" counts if it is closed, or stands apart from the word before.
            glued = match.start() > 0 and _WORD_CHAR.match(match.string[match.start() - 1])
            if len(name) == 1 and glued and not match["close"] and f"</{name}>" not in lowered:
                return tag
            removed = fix("html", tag)
            return f" {removed} " if name in _BREAKS else removed
        return fix("closing_tag" if match["close"] else "unsupported_tag", tag)

    def bracket(match: re.Match) -> str:
        tag = match.group()
        if tag.lower() in _SUPPORTED:
            return tag
        return fix("closing_tag" if match["close"] else "unsupported_tag", tag)

    cleaned = text
    for pattern, kept in _MARKDOWN:
        cleaned = pattern.sub(lambda m: fix("markdown", m.group(), m.expand(kept)), cleaned)
    lowered = cleaned.lower()
    cleaned = _ANGLE.sub(angle, cleaned)
    cleaned = _EMPTY.sub(lambda m: fix("html", m.group()), cleaned)
    cleaned = _BRACKET.sub(bracket, cleaned)
    if fixes:
        cleaned = _GAP.sub(_tidy, cleaned).strip()
    cleaned = _NATIVE_DIGITS.sub(
        lambda m: fix("normalized_native_numerals", m.group(), normalize_native_numerals(m.group())), cleaned
    )
    numerals = [entry for entry in fixes if entry["rule"] == "normalized_native_numerals"]
    warnings = _warnings(cleaned, language_code, numerals)
    return {
        "original": text,
        "cleaned": cleaned,
        "changed": cleaned != text,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 4),
        "fixes": fixes,
        "warnings": warnings,
    }


# Python parses the replacement templates on first use. Doing that here keeps the first request fast.
shield_text("# a\n**a** `a` <b>a</b> <> [/a]")
