"""The part of an index one session may see: its documents, sections and their text."""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ._frontmatter import body_start
from ._text import parse_blocks, split_lines, without_comments
from .chunking import ChunkResult
from .filters import Filter
from .models import Section

if TYPE_CHECKING:
    from .index import Index

Line = tuple[str, str | None]
"""A line, and the section whose text it is: ``None`` for headings and lines in between."""


class ToolError(Exception):
    """A problem the model can act on. Its text is the tool's answer."""


class Tree:
    """Sections and chunks of the index, as far as the filters allow.

    Each document is fetched once, with its text, sections and chunks: a refresh during a
    tool call must not mix two versions, or old line numbers could point at hidden text.
    """

    def __init__(self, index: Index, filters: Filter) -> None:
        self.index = index
        self.filters = filters
        self._results: dict[str, ChunkResult | None] = {}
        self._visible: dict[str, set[str]] = {}

    def documents_under(self, path: str) -> list[str]:
        for r in self.index._results():
            self._results.setdefault(r.document.name, r)

        names = sorted(
            name
            for name, r in self._results.items()
            if r is not None and any(self.filters.matches_chunk(c) for c in r.chunks)
        )
        if not path:
            return names

        return [n for n in names if n == path or n.startswith(path + "/")]

    def section(self, ref: str) -> Section:
        document = self._document_of(ref)
        sections = self.sections(document)
        match = next((s for s in sections if s.id == ref), None)
        if match is None or match.id not in self.visible(document):
            visible = self.visible(document) if sections else set()
            if visible:
                ids = [s.id for s in sections if s.id in visible]
                raise ToolError(
                    f"No section {ref!r}.{did_you_mean(ref, ids)} "
                    f"Use outline with path={document!r} to see its sections."
                )

            names = self.documents_under("")
            hints = ((name, did_you_mean(name, names)) for name in reversed(_prefixes(ref)))
            document, hint = next((h for h in hints if h[1]), (document, ""))
            raise ToolError(
                f"No document {document!r}.{hint} Use search or outline to find references."
            )

        return match

    def _document_of(self, ref: str) -> str:
        """The document part of a reference. Names may contain ``#`` too: ``C#/intro.md#setup``."""
        names = _prefixes(ref)
        return next((name for name in names if self.visible(name)), names[-1])

    def result(self, document: str) -> ChunkResult | None:
        if document not in self._results:
            self._results[document] = next(iter(self.index._results(document)), None)
        return self._results[document]

    def sections(self, document: str) -> tuple[Section, ...]:
        result = self.result(document)
        return result.sections if result else ()

    def own(self, document: str) -> set[str]:
        """Sections with a matching chunk of their own."""
        result = self.result(document)
        chunks = result.chunks if result else ()
        return {c.section_id for c in chunks if self.filters.matches_chunk(c)}

    def visible(self, document: str) -> set[str]:
        """Sections with a matching chunk in their subtree."""
        if document not in self._visible:
            self._visible[document] = self.with_parents(document, self.own(document))
        return self._visible[document]

    def with_parents(self, document: str, section_ids: set[str]) -> set[str]:
        """The sections of a document with all sections around them, up to the document."""
        parents = {s.id: s.parent_id for s in self.sections(document)}
        found: set[str] = set()
        for section_id in section_ids:
            current: str | None = section_id
            while current is not None and current not in found:
                found.add(current)
                current = parents.get(current)
        return found

    def subtree(self, section: Section) -> list[Section]:
        sections = self.sections(section.document)
        ids = {section.id}
        result = []
        for s in sections:  # document order: parents come before children
            if s.id == section.id or s.parent_id in ids:
                ids.add(s.id)
                result.append(s)
        return result

    def render_outline(self, document: str, root: Section | None, depth: int) -> list[str]:
        visible = self.visible(document)
        sections = self.subtree(root) if root else self.sections(document)
        base = root.level if root else 0
        lines = (
            [document]
            if root is None or root.level == 0
            else [f"{document} > {' > '.join(root.heading_path)}"]
        )
        for s in sections:
            if s.level == 0 or s.id not in visible or s is root:
                continue
            if s.level - base > depth:
                continue
            indent = "  " * (s.level - base)
            lines.append(f"{indent}{s.title} [{s.id}]")

        return lines

    def lines(self, section: Section, *, include_subsections: bool) -> list[Line]:
        """The lines of a section to show, each with the section whose text it is."""
        result = self.result(section.document)
        assert result is not None  # the section came from it
        source = split_lines(result.document.text)
        source = without_comments(source, body_start(source))
        visible = self.visible(section.document)
        own_ok = self.own(section.document)
        has_chunks = {c.section_id for c in result.chunks}
        targets = self.subtree(section) if include_subsections else [section]
        lines: list[Line] = []
        for s in targets:
            if s.id not in visible:
                continue

            start, end = s.start_line, s.end_line
            if s.id in has_chunks and s.id not in own_ok:
                end = start if s.level > 0 else start - 1  # heading only

            text = "\n".join(source[start - 1 : end]).strip("\n") if end >= start else ""
            if not text:
                continue
            if lines:
                lines.append(("", None))

            # A heading alone is not text from its section.
            heading = _heading_lines(text) if s.level > 0 else 0
            lines += [
                (line, s.id if number >= heading else None)
                for number, line in enumerate(text.split("\n"))
            ]

        return lines


def _prefixes(ref: str) -> list[str]:
    """What could be the document's name in a reference, longest first."""
    parts = ref.split("#", 5)  # a limit, because the model may send anything
    return ["#".join(parts[:n]) for n in range(len(parts), 0, -1)]


def did_you_mean(wrong: str, candidates: Sequence[str], n: int = 3) -> str:
    """Up to ``n`` close references, so a model can correct a mistyped or guessed one.

    Candidates must be references the session may see, so nothing hidden is revealed.
    Compares whole references and their last part (the anchor, or the file name), so
    ``sensors.md`` finds ``products/sensors.md`` and ``guide.md#set-up`` finds
    ``guide.md#setup``.
    """
    wrong = wrong.strip().strip("/").lower()
    if not wrong or not candidates:
        return ""

    def key(ref: str) -> str:
        return ref.rsplit("#", 1)[1] if "#" in ref else ref.rsplit("/", 1)[-1]

    by_full = {c.lower(): c for c in candidates}
    by_key: dict[str, list[str]] = {}
    for c in candidates:
        by_key.setdefault(key(c.lower()), []).append(c)

    # References in one document share a long prefix, so whole references must be very
    # close; the last part carries the difference.
    found = [by_full[c] for c in difflib.get_close_matches(wrong, list(by_full), n=n, cutoff=0.9)]
    for k in difflib.get_close_matches(key(wrong), list(by_key), n=n, cutoff=0.7):
        found += by_key[k]

    found = list(dict.fromkeys(found))[:n]
    return f" Did you mean: {', '.join(found)}?" if found else ""


def _heading_lines(text: str) -> int:
    """How many lines at the start of a section are not yet its text: the heading, which can
    take several lines if it is underlined, and the opening line of a code block."""
    tokens = parse_blocks(text.split("\n\n", 1)[0])
    count = tokens[0].map[1] if tokens and tokens[0].map else 1
    lines = text.split("\n")
    following = next((i for i in range(count, len(lines)) if lines[i].strip()), None)
    if following is not None and re.match(r" {0,3}(```|~~~)", lines[following]):
        return following + 1
    return count
