"""Small text helpers shared by sources, filters, the chunker and the tools."""

from __future__ import annotations

import re

from markdown_it import MarkdownIt
from markdown_it.token import Token

from .tokens import TokenCounter

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_WHITESPACE = re.compile(r"\s+")
_BLOCKS = MarkdownIt("commonmark").disable("inline")
# Code spans are matched too, so that a comment shown as code is skipped over. They cannot
# contain a blank line.
_CODE_OR_COMMENT = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n)[\s\S])*?(?<!`)(?P=ticks)(?!`)"
    r"|(?P<comment><!--[\s\S]*?-->)"
)
# Every code block has one of these: a fence, or an indentation of four columns.
_MAYBE_CODE = re.compile(r"```|~~~| {4}|\t")


def split_lines(text: str) -> list[str]:
    """Split text into lines the same way the markdown parser counts them."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Compile a path glob: ``*`` and ``?`` stay within one folder, ``**`` crosses folders."""
    pattern = pattern.removeprefix("./").lstrip("/")
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1

    return re.compile("".join(out) + r"\Z")


def parse_blocks(text: str) -> list[Token]:
    """The markdown blocks of a text, without parsing the text inside them."""
    return _BLOCKS.parse(text)


def without_comments(lines: list[str], start: int = 0) -> list[str]:
    """The lines from ``start`` on without HTML comments, which readers never see.

    Comments in code stay. Lines keep their numbers: a removed comment leaves blank lines.
    A comment that is never closed stays, so a typo cannot hide the rest of a document.
    """
    text = "\n".join(lines[start:])
    if "<!--" not in text or "-->" not in text:
        return lines

    # The lines after the last comment do not decide whether an earlier one is code.
    end = text.find("\n", text.rfind("-->"))
    text = text if end < 0 else text[:end]
    code: set[int] = set()
    if _MAYBE_CODE.search(text):
        for token in _BLOCKS.parse(text):
            if token.type in ("fence", "code_block") and token.map:
                code.update(range(start + token.map[0], start + token.map[1]))

    result = lines[:start]
    prose: list[str] = []
    for number in range(start, len(lines)):
        if number not in code:
            prose.append(lines[number])
            continue
        result += _drop_comments(prose)
        result.append(lines[number])
        prose = []

    return result + _drop_comments(prose)


def _drop_comments(lines: list[str]) -> list[str]:
    text = "\n".join(lines)
    last = text.rfind("-->")
    if last < 0:
        return lines

    end = text.find("\n", last)
    end = len(text) if end < 0 else end

    def replace(match: re.Match[str]) -> str:
        comment = match.group("comment")
        return match.group() if comment is None else "\n" * comment.count("\n")

    # No comment can end after this line; stopping here keeps unclosed ones fast.
    return (_CODE_OR_COMMENT.sub(replace, text[:end]) + text[end:]).split("\n")


def split_long(text: str, budget: int, count: TokenCounter) -> list[str]:
    """Split one oversized line by sentences, then words, then characters."""
    budget = max(budget, 1)
    if count(text) <= budget:
        return [text]

    for pattern in (_SENTENCE_END, _WHITESPACE):
        parts = [p for p in pattern.split(text) if p]
        if len(parts) < 2:
            continue

        pieces: list[str] = []
        current = ""
        for part in parts:
            candidate = f"{current} {part}" if current else part
            if count(candidate) <= budget:
                current = candidate
                continue
            if current:
                pieces.append(current)

            if count(part) <= budget:
                current = part
            else:
                pieces.extend(split_long(part, budget, count))
                current = ""

        if current:
            pieces.append(current)

        return pieces

    step = max(1, len(text) * budget // max(count(text), 1))
    while step > 1 and any(count(text[i : i + step]) > budget for i in range(0, len(text), step)):
        step = step * 3 // 4

    return [text[i : i + step] for i in range(0, len(text), step)]
