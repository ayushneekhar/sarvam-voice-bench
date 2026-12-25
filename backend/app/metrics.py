"""Tag stripping, WER/CER and tag-leak detection."""

import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher

# `<happy>`, `</happy>`, `[LAUGH]`. A tag starts with a letter, so "x < 5" and "[1]" survive.
TAG_RE = re.compile(r"<\s*/?\s*[^\W\d_][^<>\n]{0,39}>|\[\s*[^\W\d_][^\[\]\n]{0,39}\]")


def extract_tags(text: str) -> list[str]:
    return TAG_RE.findall(text)


def strip_tags(text: str) -> str:
    """The words a listener should hear."""
    text = re.sub(r"\s+", " ", TAG_RE.sub(" ", text)).strip()
    return re.sub(r"\s+([,.!?;:।])", r"\1", text)


def normalize(text: str) -> str:
    """Drop differences that are spelling or formatting rather than speech."""
    text = unicodedata.normalize("NFC", text).casefold()
    text = text.replace("ँ", "ं").replace("\u093c", "")  # chandrabindu, Devanagari nukta
    out = []
    for ch in text:
        if ch in "'’\u200b\u200c\u200d":
            continue
        category = unicodedata.category(ch)
        if category == "Nd":
            out.append(str(unicodedata.digit(ch)))
        elif category[0] in "LMN":
            out.append(ch)
        else:
            out.append(" ")
    return " ".join("".join(out).split())


def edit_distance(a: Sequence, b: Sequence) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def _error_rate(reference: Sequence, hypothesis: Sequence) -> float:
    if not reference:
        return 1.0 if hypothesis else 0.0
    # Insertions can push the raw ratio past 1; the API contract is 0.0-1.0.
    return round(min(1.0, edit_distance(reference, hypothesis) / len(reference)), 4)


def wer(reference: str, hypothesis: str) -> float:
    return _error_rate(normalize(reference).split(), normalize(hypothesis).split())


def cer(reference: str, hypothesis: str) -> float:
    """Spaces are ignored, so joining or splitting a compound only costs WER."""
    return _error_rate(
        normalize(reference).replace(" ", ""), normalize(hypothesis).replace(" ", "")
    )


# --- tag leaks ---------------------------------------------------------------
# The ASR may write a leaked English tag in Latin ("happy") or in the script of
# the clip ("हैप्पी"), so words are compared by a rough phonetic key.

# The Indic blocks U+0900-U+0D7F share one layout, so one offset table covers all.
_CONSONANTS = dict(
    zip(
        range(0x15, 0x3A),
        "k k g g n c c j j n t t d d n t t d d n n p f b b m y r r l l l v s s s h".split(),
    )
)
_VOWELS = {
    0x05: "a", 0x06: "a", 0x07: "i", 0x08: "i", 0x09: "u", 0x0A: "u", 0x0B: "ri",
    0x0D: "e", 0x0E: "e", 0x0F: "e", 0x10: "a", 0x11: "o", 0x12: "o", 0x13: "o", 0x14: "o",
}  # fmt: skip
_SIGNS = {
    0x3E: "a", 0x3F: "i", 0x40: "i", 0x41: "u", 0x42: "u", 0x43: "ri",
    0x45: "a", 0x46: "e", 0x47: "e", 0x48: "a", 0x49: "o", 0x4A: "o", 0x4B: "o", 0x4C: "o",
}  # fmt: skip
_VIRAMA = 0x4D

# How tag words sound, where the English spelling does not say so.
_SOUNDS_LIKE = {
    "angry": ["angri", "engri"], "breath": ["bret"], "calm": ["kam"], "chuckle": ["cakl", "cakal", "chakl"],
    "cough": ["kaf", "kof"], "cry": ["krai"], "excited": ["eksaited"], "fear": ["fiar", "fiyar"],
    "gasp": ["gasp"], "giggle": ["gigl"], "happy": ["hapi", "hepi"], "laugh": ["laf"],
    "pause": ["poz", "pos", "poj"], "sad": ["sad", "sed"], "scream": ["skrim"],
    "shout": ["saut"], "sigh": ["sai"], "whisper": ["visper", "vispar"],
    "less": ["les"], "than": ["den", "dan"], "greater": ["gretar", "greter"],
}  # fmt: skip


def _phonetic(word: str) -> str:
    out: list[str] = []
    pending = False  # a consonant whose inherent "a" is still undecided
    for ch in word:
        code = ord(ch)
        if not 0x0900 <= code <= 0x0D7F:
            if pending:
                out.append("a")
            pending = False
            out.append(ch)
            continue
        offset = (code - 0x0900) % 0x80
        if offset in _CONSONANTS:
            if pending:
                out.append("a")
            out.append(_CONSONANTS[offset])
            pending = True
        elif offset in _SIGNS:
            out.append(_SIGNS[offset])
            pending = False
        elif offset == _VIRAMA:
            pending = False
        else:
            if pending:
                out.append("a")
            pending = False
            if offset in _VOWELS:
                out.append(_VOWELS[offset])
            elif offset in (0x01, 0x02):
                out.append("n")
    # A final inherent "a" is silent, so it is dropped. Doubled letters collapse.
    return re.sub(r"(.)\1+", r"\1", "".join(out))


def _matches(token: str, tag_word: str) -> bool:
    if token == tag_word:
        return True
    keys = _SOUNDS_LIKE.get(tag_word, [_phonetic(tag_word)])
    sound = _phonetic(token)
    for key in keys:
        if sound == key:
            return True
        # Short keys collide with ordinary words, so only longer ones match loosely.
        if min(len(key), len(sound)) >= 5 and SequenceMatcher(None, sound, key).ratio() >= 0.85:
            return True
    return False


def _join_spelled_letters(tokens: list[str]) -> list[str]:
    """["g","s","p"] -> ["gsp"]: the model sometimes spells an unknown tag out."""
    out: list[str] = []
    run = ""
    for token in [*tokens, ""]:
        if len(token) == 1 and token.isascii() and token.isalpha():
            run += token
            continue
        if run:
            out.append(f"spelled:{run}" if len(run) > 1 else run)
            run = ""
        if token:
            out.append(token)
    return out


def _is_spelling_of(token: str, word: str) -> bool:
    letters = token.removeprefix("spelled:")
    if letters == token or len(letters) < 3 or letters[0] != word[0]:
        return False
    rest = iter(word)
    return all(c in rest for c in letters) and len(letters) >= 0.6 * len(word)


def _count(tokens: list[str], tag_words: list[str]) -> int:
    """How many times the words of a tag appear in a row."""
    hits = 0
    for i in range(len(tokens) - len(tag_words) + 1):
        if all(
            _matches(token, word) or _is_spelling_of(token, word)
            for token, word in zip(tokens[i:], tag_words)
        ):
            hits += 1
    return hits


def detect_leaked_tags(tags: list[str], expected_text: str, transcript: str) -> list[str]:
    """Tags that were read aloud instead of performed.

    A tag counts only if its words occur more often in the transcript than in the
    expected text, so a script that really says "happy" is not flagged. Angle
    brackets can be read out too, as "less than ... greater than".
    """
    expected = _join_spelled_letters(normalize(expected_text).split())
    heard = _join_spelled_letters(normalize(transcript).split())

    def leaked(words: list[str]) -> bool:
        return _count(heard, words) > _count(expected, words)

    result = [tag for tag in dict.fromkeys(tags) if (w := normalize(tag).split()) and leaked(w)]
    if any(tag.startswith("<") for tag in tags) and not any(t.startswith("<") for t in result):
        result += [phrase for phrase in ("less than", "greater than") if leaked(phrase.split())]
    return result
