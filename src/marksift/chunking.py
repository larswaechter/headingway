"""Split markdown documents into a section tree and heading-based chunks."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from markdown_it import MarkdownIt
from markdown_it.token import Token

from ._frontmatter import body_start as frontmatter_end
from ._text import split_lines, without_comments
from .models import Chunk, Document, Section
from .tokens import TokenCounter, estimate_tokens

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_WHITESPACE = re.compile(r"\s+")
_SLUG_DROP = re.compile(r"[^\w\- ]")
# An id set by the author: "Install { #install }" or "Install {#install}". The space before
# it is required, so "/users/{#id}" stays text.
_HEADING_ID = re.compile(r"\s+\{\s*#([\w.:-]+)\s*\}\Z")
_CHUNK_SEPARATOR = "\n\n"


@dataclass(frozen=True, slots=True)
class ChunkResult:
    """The sections and chunks of one document."""

    document: Document
    sections: tuple[Section, ...]
    chunks: tuple[Chunk, ...]


@runtime_checkable
class Chunker(Protocol):
    """Turns a document into sections and chunks. Implement it to replace the default."""

    def chunk(self, document: Document) -> ChunkResult:
        """Split one document into its sections and chunks."""
        ...


class MarkdownChunker:
    """Heading-based chunker.

    Every heading starts a new section, and a chunk never crosses a section boundary.
    Long sections are split between blocks (paragraphs, lists, tables, code blocks);
    oversized tables are split by rows with the header repeated, oversized code blocks
    by lines with the fences repeated. ``chunk_overlap`` repeats trailing blocks of the
    previous chunk when a section is split, as long as they fit within it. HTML comments
    are left out, except in code.
    """

    def __init__(
        self,
        *,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        include_headings: bool = True,
        count_tokens: TokenCounter = estimate_tokens,
    ) -> None:
        if chunk_size < 1:
            raise ValueError("chunk_size must be at least 1")
        if not 0 <= chunk_overlap < chunk_size:
            raise ValueError("chunk_overlap must be at least 0 and smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.include_headings = include_headings
        self.count_tokens = count_tokens
        # Only block structure is needed; inline markup is parsed for headings alone.
        self._parser = MarkdownIt("commonmark").enable("table").disable("inline")
        self._inline_parser = MarkdownIt("commonmark")

    @property
    def fingerprint(self) -> str:
        """Identifies settings that change chunk contents. A change rebuilds the index."""
        counter = getattr(self.count_tokens, "__qualname__", repr(self.count_tokens))
        return (
            f"markdown:v3:size={self.chunk_size}:overlap={self.chunk_overlap}"
            f":headings={self.include_headings}:counter={counter}"
        )

    def chunk(self, document: Document) -> ChunkResult:
        """Split one document at its headings into sections and chunks."""
        lines = split_lines(document.text)
        body_start = frontmatter_end(lines)
        lines = without_comments(lines, body_start)
        blocks = self._blocks(lines, body_start)
        builders = _build_sections(document, lines, body_start, blocks)

        sections = tuple(b.freeze() for b in builders)
        chunks: list[Chunk] = []
        for builder, section in zip(builders, sections, strict=True):
            chunks.extend(self._chunk_section(document, section, builder.blocks, lines))
        return ChunkResult(document, sections, tuple(chunks))

    # Parsing

    def _blocks(self, lines: list[str], body_start: int) -> list[_Block]:
        tokens = self._parser.parse("\n".join(lines[body_start:]))
        blocks = []
        for i, token in enumerate(tokens):
            if token.level != 0 or token.map is None or token.nesting < 0:
                continue
            start, end = token.map[0] + body_start, token.map[1] + body_start
            while end > start and not lines[end - 1].strip():
                end -= 1
            if end <= start:  # only characters Python counts as whitespace, e.g. \x1f
                continue
            kind = token.type.removesuffix("_open")
            block = _Block(kind, start, end, token.markup)
            if kind == "heading":
                block.level = int(token.tag[1:])
                content = tokens[i + 1].content
                # Matched before parsing, so an id shown as `code` stays part of the title.
                if match := _HEADING_ID.search(content):
                    content, block.anchor = content[: match.start()], match.group(1)
                block.title = _inline_text(self._inline_parser.parseInline(content)[0])
            blocks.append(block)
        return blocks

    # Chunking

    def _chunk_section(
        self, document: Document, section: Section, blocks: list[_Block], lines: list[str]
    ) -> list[Chunk]:
        if not blocks:
            return []
        prefix = ""
        if self.include_headings:
            prefix = " > ".join(section.heading_path or (document.name,)) + _CHUNK_SEPARATOR
        budget = max(self.chunk_size - self.count_tokens(prefix), max(1, self.chunk_size // 4))

        units = [
            unit
            for block in blocks
            for unit in self._units(block, lines, budget)
            if unit.text.strip()  # a split block can leave a piece of blank lines
        ]
        groups: list[list[_Unit]] = []
        current: list[_Unit] = []
        for unit in units:
            if current and self.count_tokens(_join_units([*current, unit])) > budget:
                groups.append(current)
                current = [*self._overlap(current, unit, budget), unit]
            else:
                current.append(unit)
        if current:
            groups.append(current)

        chunks = []
        for n, group in enumerate(groups):
            text = prefix + _join_units(group)
            chunks.append(
                Chunk(
                    id=f"{section.id}:{n}",
                    document=document.name,
                    section_id=section.id,
                    heading_path=section.heading_path,
                    text=text,
                    start_line=min(u.start_line for u in group),
                    end_line=max(u.end_line for u in group),
                    token_count=self.count_tokens(text),
                    metadata=dict(document.metadata),
                )
            )
        return chunks

    def _overlap(self, previous: list[_Unit], next_unit: _Unit, budget: int) -> list[_Unit]:
        """Trailing units of the previous chunk to repeat, never all of them."""
        carry: list[_Unit] = []
        if self.chunk_overlap == 0:
            return carry
        for unit in reversed(previous[1:]):
            candidate = [unit, *carry]
            if self.count_tokens(_join_units(candidate)) > self.chunk_overlap:
                break
            if self.count_tokens(_join_units([*candidate, next_unit])) > budget:
                break
            carry = candidate
        return carry

    def _units(self, block: _Block, lines: list[str], budget: int) -> list[_Unit]:
        """Split one block into pieces that each fit the budget."""
        block_lines = lines[block.start : block.end]
        text = "\n".join(block_lines)
        if self.count_tokens(text) <= budget:
            return [_Unit(text, block.start + 1, block.end)]
        numbered = [(line, block.start + 1 + i) for i, line in enumerate(block_lines)]
        if block.kind == "table" and len(block_lines) >= 3:
            header = block_lines[:2]
            if self._fits_repeated(header, budget):
                return self._group(numbered[2:], budget, lambda rows: [*header, *rows])
        if block.kind == "fence" and len(block_lines) >= 2:
            opening, closing = block_lines[0], block_lines[-1]
            if _is_closing_fence(closing, block.markup):
                inner = numbered[1:-1]
            else:  # unclosed fence: close each piece anyway
                closing, inner = block.markup, numbered[1:]
            if self._fits_repeated([opening, closing], budget):
                return self._group(inner, budget, lambda rows: [opening, *rows, closing])
        # Plain lines; also tables and code blocks whose repeated lines would not fit.
        return self._group(numbered, budget, lambda rows: list(rows))

    def _fits_repeated(self, repeated: list[str], budget: int) -> bool:
        """Whether lines repeated in every piece leave at least half the budget for content."""
        return self.count_tokens("\n".join([*repeated, ""])) <= budget // 2

    def _group(
        self,
        numbered: Sequence[tuple[str, int]],
        budget: int,
        wrap: Callable[[Sequence[str]], list[str]],
    ) -> list[_Unit]:
        """Group lines greedily; ``wrap`` adds repeated lines such as table headers."""

        def render(rows: Sequence[str]) -> str:
            return "\n".join(wrap(rows))

        units: list[_Unit] = []
        current: list[tuple[str, int]] = []

        def flush() -> None:
            if current:
                units.append(_Unit(render([t for t, _ in current]), current[0][1], current[-1][1]))
                current.clear()

        for line, number in numbered:
            if self.count_tokens(render([*(t for t, _ in current), line])) <= budget:
                current.append((line, number))
                continue
            flush()
            if self.count_tokens(render([line])) <= budget:
                current.append((line, number))
                continue
            room = budget - self.count_tokens(render([""]))
            for piece in _split_long(line, room, self.count_tokens):
                units.append(_Unit(render([piece]), number, number))
        flush()
        return units


@dataclass(slots=True)
class _Block:
    kind: str
    start: int  # 0-based, inclusive
    end: int  # 0-based, exclusive
    markup: str = ""
    level: int = 0
    title: str = ""
    anchor: str = ""  # a heading id set by the author


@dataclass(frozen=True, slots=True)
class _Unit:
    text: str
    start_line: int
    end_line: int


@dataclass(slots=True)
class _SectionBuilder:
    id: str
    document: str
    level: int
    title: str
    parent_id: str | None
    position: int
    heading_path: tuple[str, ...]
    start_line: int
    end_line: int = 0
    blocks: list[_Block] = field(default_factory=list)

    def freeze(self) -> Section:
        return Section(
            id=self.id,
            document=self.document,
            level=self.level,
            title=self.title,
            parent_id=self.parent_id,
            position=self.position,
            heading_path=self.heading_path,
            start_line=self.start_line,
            end_line=self.end_line,
        )


def _build_sections(
    document: Document, lines: list[str], body_start: int, blocks: list[_Block]
) -> list[_SectionBuilder]:
    root = _SectionBuilder(
        id=document.name,
        document=document.name,
        level=0,
        title=document.name,
        parent_id=None,
        position=0,
        heading_path=(),
        start_line=body_start + 1,
    )
    sections = [root]
    stack = [root]
    used: set[str] = set()
    # Generated anchors avoid the authors' ids, also those further down.
    reserved = {block.anchor for block in blocks if block.anchor}
    for block in blocks:
        if block.kind != "heading":
            stack[-1].blocks.append(block)
            continue
        while stack[-1].level >= block.level:
            stack.pop()
        parent = stack[-1]
        section = _SectionBuilder(
            id=f"{document.name}#{_unique_anchor(block, used, reserved)}",
            document=document.name,
            level=block.level,
            title=block.title,
            parent_id=parent.id,
            position=len(sections),
            heading_path=(*parent.heading_path, block.title),
            start_line=block.start + 1,
        )
        sections.append(section)
        stack.append(section)

    last_line = len(lines)
    while last_line > body_start and not lines[last_line - 1].strip():
        last_line -= 1
    for current, following in zip(sections, sections[1:], strict=False):
        end = following.start_line - 1
        while end >= current.start_line and not lines[end - 1].strip():
            end -= 1
        current.end_line = end
    sections[-1].end_line = last_line
    return sections


def _is_closing_fence(line: str, fence: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= len(fence) and stripped == fence[0] * len(stripped)


def github_slug(title: str) -> str:
    """Heading anchor as GitHub creates it: lowercase, punctuation removed, spaces to hyphens."""
    return _SLUG_DROP.sub("", title.strip().lower()).replace(" ", "-")


def _unique_anchor(heading: _Block, used: set[str], reserved: set[str]) -> str:
    """The author's id or a slug of the title, with a number if it is already taken."""
    base = heading.anchor or github_slug(heading.title) or "section"
    anchor, n = base, 0
    while anchor in used or (anchor in reserved and anchor != heading.anchor):
        n += 1
        anchor = f"{base}-{n}"
    used.add(anchor)
    return anchor


def _inline_text(token: Token) -> str:
    """Plain text of a heading, without markdown formatting."""
    parts = []
    for child in token.children or []:
        if child.type in ("text", "code_inline", "image"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
    return " ".join("".join(parts).split())


def _join_units(units: Sequence[_Unit]) -> str:
    return _CHUNK_SEPARATOR.join(u.text for u in units)


def _split_long(text: str, budget: int, count: TokenCounter) -> list[str]:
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
                pieces.extend(_split_long(part, budget, count))
                current = ""
        if current:
            pieces.append(current)
        return pieces
    step = max(1, len(text) * budget // max(count(text), 1))
    while step > 1 and any(count(text[i : i + step]) > budget for i in range(0, len(text), step)):
        step = step * 3 // 4
    return [text[i : i + step] for i in range(0, len(text), step)]
