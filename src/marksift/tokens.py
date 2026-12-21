"""Token counting."""

from __future__ import annotations

from collections.abc import Callable

TokenCounter = Callable[[str], int]


def estimate_tokens(text: str) -> int:
    """Estimate tokens at about four characters each.

    Good enough for sizing chunks and context. Pass a real tokenizer where the exact
    count matters, for example to stay within an embedding model's limit.
    """
    return (len(text) + 3) // 4
