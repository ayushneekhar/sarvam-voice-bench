"""Tag stripping, WER/CER and tag-leak detection."""

import re
import unicodedata
from collections.abc import Callable, Sequence
from difflib import SequenceMatcher
from functools import lru_cache

from .catalog import EMOTION_TAGS, SOUND_TAGS

# `<happy>`, `</happy>`, `[LAUGH]`, `[/LAUGH]`. A tag starts with a letter, so "x < 5" and "[1]" survive.
# With a space after "<" it is a single word, so "a < b and c > d" survives too.
TAG_RE = re.compile(r"</?[^\W\d_][^<>\n]{0,39}>|<\s*/?\s*[^\W\d_][^<>\s]{0,39}\s*>|\[\s*/?\s*[^\W\d_][^\[\]\n]{0,39}\]")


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
    # Not capped: extra words, such as leaked tags, can push the rate past 1.0 (100%).
    return round(edit_distance(reference, hypothesis) / len(reference), 4)


def wer(reference: str, hypothesis: str) -> float:
    return _error_rate(normalize(reference).split(), normalize(hypothesis).split())


def cer(reference: str, hypothesis: str) -> float:
    """Spaces are ignored, so joining or splitting a compound only costs WER."""
    return _error_rate(
        normalize(reference).replace(" ", ""), normalize(hypothesis).replace(" ", "")
    )


def missed_entities(entities: dict[str, list[str]], spoken: str) -> list[str]:
    """The numbers, dates and abbreviations that were not said in any accepted form."""
    heard = f" {normalize(spoken)} "
    return [
        written
        for written, forms in entities.items()
        if not any(f" {normalize(form)} " in heard for form in forms)
    ]


# --- adjusted WER ------------------------------------------------------------

# Forms with one reading only. "he'd" (had, would) and "neighbour's" (is, possessive)
# are left alone, and so are "well" and "were", which are words without the apostrophe.
_CONTRACTIONS = [
    (re.compile(pattern), expansion)
    for pattern, expansion in (
        (r"\b(?:won't|wont)\b", "will not"),
        (r"\b(?:can't|cant|cannot)\b", "can not"),
        (r"\blet's\b", "let us"),
        (r"\b(do|does|did|is|are|was|were|has|have|had|could|would|should)n'?t\b", r"\1 not"),
        (r"\b(i)'?m\b", r"\1 am"),
        (r"\b(\w+)'ll\b", r"\1 will"),
        (r"\b(\w+)'re\b", r"\1 are"),
        (r"\b(\w+)'ve\b", r"\1 have"),
        (r"\b(it|he|she|that|what|there|here)'s\b", r"\1 is"),
    )
]


def _adjusted_tokens(text: str) -> list[str]:
    text = text.casefold().replace("’", "'")
    for pattern, expansion in _CONTRACTIONS:
        text = pattern.sub(expansion, text)
    return normalize(text).split()


def _align(
    reference: list[str], hypothesis: list[str], cost: Callable[[str, str], float]
) -> tuple[float, list[tuple[int, str]]]:
    """Cheapest alignment in which up to three words may join into one, or one may split.

    Returns its cost, and each inserted word with the number of reference words before it.
    """
    rows, columns = len(reference) + 1, len(hypothesis) + 1
    best = [[0.0] * columns for _ in range(rows)]
    steps = [[(0, 0)] * columns for _ in range(rows)]
    for i in range(rows):
        for j in range(columns):
            options = []
            if i and j:
                options.append((best[i - 1][j - 1] + cost(reference[i - 1], hypothesis[j - 1]), (1, 1)))
            if i:
                options.append((best[i - 1][j] + 1, (1, 0)))
            if j:
                options.append((best[i][j - 1] + 1, (0, 1)))
            for di, dj in ((1, 2), (1, 3), (2, 1), (3, 1)):
                if i >= di and j >= dj:
                    left, right = reference[i - di : i], hypothesis[j - dj : j]
                    # "asleep" against "asleep by la" is a word and an insertion, not a split.
                    if left[0] == right[0]:
                        continue
                    joined = "".join(left), "".join(right)
                    if joined[0][0] == joined[1][0] and (price := cost(*joined)) <= 0.25:
                        options.append((best[i - di][j - dj] + price, (di, dj)))
            if options:
                best[i][j], steps[i][j] = min(options, key=lambda option: option[0])

    inserted = []
    i, j = rows - 1, columns - 1
    while i or j:
        di, dj = steps[i][j]
        if di == 0:
            inserted.append((i, hypothesis[j - 1]))
        i, j = i - di, j - dj
    return best[-1][-1], inserted[::-1]


def adjusted_wer(reference: str, hypothesis: str) -> float:
    """WER without the differences that sound the same: "we'll" against "we will", and
    "juke box" against "jukebox". Never above the raw WER."""
    raw = wer(reference, hypothesis)
    expected, heard = _adjusted_tokens(reference), _adjusted_tokens(hypothesis)
    if not raw or not expected:
        return raw
    errors, _ = _align(expected, heard, lambda a, b: float(a != b))
    return min(raw, round(errors / len(expected), 4))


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


_SUPPORTED = {normalize(tag) for tag in EMOTION_TAGS + SOUND_TAGS}


def _is_supported(tag: str) -> bool:
    # No closing tag is: the voice reads [/LAUGH] out loud, as "by LA".
    return normalize(tag) in _SUPPORTED and "/" not in tag


# Sounds rather than words: an unsupported [GASP] heard as "ah" was not read out loud.
_INTERJECTIONS = {"a", "ah", "ha", "haha", "hahaha", "hm", "huh", "m", "o", "oh", "uh", "um"}


@lru_cache(maxsize=4096)
def _difference(a: str, b: str) -> float:
    """0 for the same word, up to 1 for unrelated ones."""
    if a == b:
        return 0.0
    # Bounds the ratio from above, so clearly different words skip the slow comparison.
    if 2 * min(len(a), len(b)) / (len(a) + len(b)) < 0.5:
        return 1.0
    ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
    return 1 - ratio if ratio >= 0.5 else 1.0


def _take(tokens: list[str], words: list[str]) -> bool:
    """Remove the first occurrence of `words` from `tokens`."""
    for i in range(len(tokens) - len(words) + 1):
        if _count(tokens[i : i + len(words)], words):
            del tokens[i : i + len(words)]
            return True
    return False


def _leaked_by_position(raw_text: str, transcript: str) -> set[str]:
    """Unsupported tags with extra words in the transcript exactly where the tag stood.

    This finds tags that the ASR garbled beyond recognition, such as "H S P" for [GASP].
    """
    expected: list[str] = []
    slots: dict[int, list[str]] = {}  # tags by the number of spoken words before them
    end = 0
    for match in TAG_RE.finditer(raw_text):
        expected += _adjusted_tokens(raw_text[end : match.start()])
        slots.setdefault(len(expected), []).append(match.group())
        end = match.end()
    expected += _adjusted_tokens(raw_text[end:])
    if all(_is_supported(tag) for tags in slots.values() for tag in tags):
        return set()

    _, inserted = _align(expected, _adjusted_tokens(transcript), _difference)
    leaked = set()
    for slot, tags in slots.items():
        extra = _join_spelled_letters([word for position, word in inserted if position == slot])
        # Recognisable tags claim their words first. What is left belongs to the others.
        unclaimed = [tag for tag in tags if not _take(extra, normalize(tag).split())]
        leaked.update(tag for tag in tags if tag not in unclaimed)
        brackets = 0
        while _take(extra, ["less", "than"]):
            brackets += 1
        while _take(extra, ["greater", "than"]):
            pass
        brackets -= sum(tag.startswith("<") for tag in tags if tag not in unclaimed)
        extra = [word for word in extra if _phonetic(word) not in _INTERJECTIONS]
        for tag in unclaimed:
            if _is_supported(tag):
                continue
            if extra:
                extra.pop(0)
            elif tag.startswith("<") and brackets > 0:
                brackets -= 1
            else:
                continue
            leaked.add(tag)
    return {tag for tag in leaked if not _is_supported(tag)}


def detect_leaked_tags(raw_text: str, transcript: str) -> list[str]:
    """Tags of a script that were read aloud instead of performed, in script order.

    Any tag counts if its words occur more often in the transcript than in the script,
    so a script that really says "happy" is not flagged. The voice reads unsupported tags
    out loud, so for those any extra words in the tag's place count as well.
    Angle brackets can be read out too, as "less than ... greater than".
    """
    tags = extract_tags(raw_text)
    expected = _join_spelled_letters(normalize(strip_tags(raw_text)).split())
    heard = _join_spelled_letters(normalize(transcript).split())

    def leaked(words: list[str]) -> bool:
        return _count(heard, words) > _count(expected, words)

    by_position = _leaked_by_position(raw_text, transcript)
    result = [
        tag for tag in dict.fromkeys(tags) if tag in by_position or leaked(normalize(tag).split())
    ]
    if any(tag.startswith("<") for tag in tags) and not any(t.startswith("<") for t in result):
        result += [phrase for phrase in ("less than", "greater than") if leaked(phrase.split())]
    return result
