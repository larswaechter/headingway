"""Query parsing for keyword search."""

from __future__ import annotations

import re
from dataclasses import dataclass

_WORD = re.compile(r"\w+")
_PHRASE = re.compile(r'"([^"]+)"')


def tokenize(text: str) -> list[str]:
    """Lowercased words, the unit of keyword search."""
    return _WORD.findall(text.casefold())


def normalize_phrase(text: str) -> str:
    return " ".join(text.casefold().split())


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
