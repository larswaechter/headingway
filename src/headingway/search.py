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
    """Lowercased words, the unit of keyword search.

    Chinese and Japanese text has no spaces, so it becomes overlapping pairs of characters:
    a word is then found inside a sentence without needing a dictionary.
    """
    words = _WORD.findall(_fold(text))
    if not _UNSPACED.search(text):
        return words

    tokens: list[str] = []
    for word in words:
        for part in _UNSPACED.split(word):
            if len(part) > 1 and _UNSPACED.fullmatch(part):
                tokens += [part[i : i + 2] for i in range(len(part) - 1)]
            elif part:
                tokens.append(part)

    return tokens


def _fold(text: str) -> str:
    """Lowercase, with one encoding for accents: "ü" may also be stored as "u" plus dots."""
    return unicodedata.normalize("NFC", text.casefold())


def normalize_phrase(text: str) -> str:
    return " ".join(_fold(text).split())


@dataclass(frozen=True, slots=True)
class Query:
    """A parsed search query: its words, and quoted phrases that must match exactly."""

    text: str
    terms: tuple[str, ...]
    phrases: tuple[str, ...]

    @classmethod
    def parse(cls, text: str) -> Query:
        phrases = tuple(p for p in (normalize_phrase(m) for m in _PHRASE.findall(text)) if p)
        return cls(text, tuple(tokenize(text)), phrases)
