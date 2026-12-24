"""Sources and documents as the text a model reads."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .models import Chunk, Section, heading_text

if TYPE_CHECKING:
    from .index import Index

# Tags a document could contain to end its own block or to pose as another source. HTML
# such as <source src="a.mp4"> has no ref and is left alone.
_FAKE_TAG = re.compile(
    r"<(?=\s*/\s*(?:source|document)\b|\s*(?:source|document)\b"
    r"(?:[^>]*?|(?:[^>\"']|\"[^\"]*\"|'[^']*')*?)\bref\s*=)",  # a quoted value may contain >
    re.IGNORECASE,
)


def render_source(index: Index, chunk: Chunk, *, read_hint: bool = True) -> str:
    """One chunk as a source block. A chunk of a split section says which part it is,
    so the model knows there is more, and with ``read_hint`` how to get the rest."""
    part, parts = _part(index, chunk)
    attributes = (
        f'ref="{_ref(chunk.section_id)}" heading="{_attr(chunk.heading)}" lines="{chunk.lines}"'
    )
    if parts > 1:
        attributes += f' part="{part}/{parts}"'

    block = f"<source {attributes}>\n{_defused(chunk.body)}\n</source>"
    if parts > 1 and read_hint:
        block += (
            f"\n(Part {part} of {parts} of this section. "
            f'Read "{chunk.section_id}" for the whole section.)'
        )

    return block


def _part(index: Index, chunk: Chunk) -> tuple[int, int]:
    """Position of the chunk within its section, counted from 1, and the number of parts."""
    siblings = [c.id for c in index.chunks(chunk.document) if c.section_id == chunk.section_id]
    if chunk.id not in siblings:
        return 1, 1
    return siblings.index(chunk.id) + 1, len(siblings)


def render_document(section: Section, text: str, part: int, parts: int) -> str:
    """A page of a document or section as a document block."""
    heading = heading_text(section.heading_path, section.document)
    return (
        f'<document ref="{_ref(section.id)}" heading="{_attr(heading)}" '
        f'part="{part}/{parts}">\n'
        f"{_defused(text)}\n</document>"
    )


def _defused(text: str) -> str:
    return _FAKE_TAG.sub("&lt;", text)


def _attr(text: str) -> str:
    return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def _ref(ref: str) -> str:
    """A reference as an attribute. Only quotes are escaped: models copy references, and
    ``R&D.md`` must stay as it is."""
    return ref.replace('"', "&quot;")


def plain_ref(ref: str) -> str:
    return ref.replace("&quot;", '"')
