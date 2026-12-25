"""Search modes, and query parsing for keyword search."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, get_args

SearchMode = Literal["keyword", "vector", "hybrid"]
"""How to search: by words, by meaning, or both."""

Fusion = Literal["score", "rrf"]
"""How hybrid search combines both searches: by score or by rank."""

SEARCH_MODES: tuple[SearchMode, ...] = get_args(SearchMode)

_WORD = re.compile(r"\w+")
# Chinese characters and Japanese kana: written without spaces between words.
_UNSPACED = re.compile(
    "([\u3005-\u3007\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
    "\uf900-\ufaff\U00020000-\U0003ffff]+)"
)
_PHRASE = re.compile(r'"([^"]+)"')


def tokenize(text: str) -> list[str]:
    """Lowercased words, the unit of keyword search. Most English plurals become singulars.

    Chinese and Japanese text has no spaces, so it becomes overlapping pairs of characters:
    a word is then found inside a sentence without needing a dictionary.
    """
    words = _WORD.findall(_fold(text))
    if not _UNSPACED.search(text):
        return [_singular(word) for word in words]

    tokens: list[str] = []
    for word in words:
        for part in _UNSPACED.split(word):
            if len(part) > 1 and _UNSPACED.fullmatch(part):
                tokens += [part[i : i + 2] for i in range(len(part) - 1)]
            elif part:
                tokens.append(_singular(part))

    return tokens


def _singular(word: str) -> str:
    """One form for an English singular and its plural: "refunds" and "refund" become the same.

    The form need not be a word: "cookie" and "cookies" both become "cooky".
    """
    if len(word) < 4 or not (word.isascii() and word.isalpha()):
        return word
    if word.endswith(("ie", "ies")) and len(word) > 4:
        return word.removesuffix("s")[:-2] + "y"
    if word.endswith("che"):
        return word[:-1]
    if word.endswith(("sses", "xes", "ches", "shes", "zzes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _fold(text: str) -> str:
    """Lowercase, with one encoding for accents: "ü" may also be stored as "u" plus dots."""
    return unicodedata.normalize("NFC", text.casefold())


def normalize_phrase(text: str) -> str:
    return " ".join(_fold(text).split())


# English words that say nothing about the topic of a question.
_FILLER_WORDS = frozenset(
    _WORD.findall(
        "a about am an and are as at be been but by can could did do does for from had has have "
        "he her here his how i if in into is it its just may me might must my no not of on or our "
        "she should so than that the their them then there these they this those to too us very "
        "was we were what when where which while who whom why will with would you your"
    )
)


@dataclass(frozen=True, slots=True)
class Query:
    """A parsed search query: its words, and quoted phrases that must match exactly.

    Filler words such as "how" and "the" are left out, unless they are quoted, written in
    capitals like "US" and "IT", or there are no other words.
    """

    text: str
    terms: tuple[str, ...]
    phrases: tuple[str, ...]

    @classmethod
    def parse(cls, text: str) -> Query:
        phrases = tuple(p for p in (normalize_phrase(m) for m in _PHRASE.findall(text)) if p)
        unquoted = _WORD.findall(unicodedata.normalize("NFC", _PHRASE.sub(" ", text)))
        shouted = text.isupper()
        words = [w for w in unquoted if not _is_filler(w, shouted)]
        terms = tokenize(" ".join([*phrases, *words])) or tokenize(text)
        return cls(text, tuple(terms), phrases)


def _is_filler(word: str, shouted: bool) -> bool:
    """In a query that is not all capitals ("shouted"), "US" is the country, not "us"."""
    if len(word) > 1 and word.isupper() and not shouted:
        return False
    return _fold(word) in _FILLER_WORDS
