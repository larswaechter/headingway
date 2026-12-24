"""YAML frontmatter at the start of a markdown document."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class Frontmatter:
    metadata: dict[str, Any] = field(default_factory=dict)
    body_start: int = 0  # index of the first line after the frontmatter
    error: str | None = None


def split_frontmatter(lines: list[str]) -> Frontmatter:
    """Find frontmatter delimited by ``---`` lines (closing ``...`` also accepted).

    Invalid YAML still counts as frontmatter, so it is not indexed as text, but its
    metadata is ignored and ``error`` says why. So does a missing closing line, or one that
    is not at the very start, but only if a field follows the first ``---``: otherwise that
    is a divider.
    """
    end = body_start(lines)
    if not end:
        return Frontmatter(error=_misplaced(lines))

    try:
        data = yaml.load("\n".join(lines[1 : end - 1]), Loader=_LOADER)
    except Exception as exc:  # PyYAML raises all kinds, such as KeyError for "!!bool foo"
        first = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        return Frontmatter(body_start=end, error=f"invalid YAML frontmatter ({first})")

    if data is None:
        data = {}
    if not isinstance(data, dict):
        return Frontmatter(body_start=end, error="frontmatter is not a mapping")
    if _too_large(data):  # YAML aliases can expand a few lines into millions of values
        return Frontmatter(body_start=end, error=f"frontmatter has more than {MAX_VALUES:,} values")

    return Frontmatter(normalize_metadata(data), body_start=end)


def body_start(lines: list[str]) -> int:
    """Index of the first line after the frontmatter, or 0 if there is none.

    Only finds the delimiters, without parsing YAML, so the chunker can skip
    frontmatter cheaply.
    """
    if not lines or lines[0].rstrip() != "---":
        return 0

    for i in range(1, len(lines)):
        if lines[i].rstrip() in ("---", "..."):
            return i + 1

    return 0


def _misplaced(lines: list[str]) -> str | None:
    """What is wrong if the text seems to start with frontmatter that ``body_start`` does not
    accept, or ``None``."""
    start = _skip_blank(lines, 0)
    if start == len(lines) or lines[start].strip() != "---":
        return None

    first = _skip_blank(lines, start + 1)
    while first < len(lines) and lines[first].startswith("#"):  # YAML comments
        first += 1
    if first == len(lines) or not _FIELD.match(lines[first]):
        return None

    if lines[0].rstrip() != "---":
        return "frontmatter must start with --- on the first line, without spaces before it"
    return "frontmatter has no closing ---"


def _skip_blank(lines: list[str], i: int) -> int:
    while i < len(lines) and not lines[i].strip():
        i += 1
    return i


# The C loader, when PyYAML was built with libyaml, is many times faster.
_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


MAX_VALUES = 10_000
_FIELD = re.compile(r"([\"']?)[\w.-]+\1\s*:(?:\s|$)")


def _too_large(data: Any) -> bool:
    """Count values, following shared references again each time, up to ``MAX_VALUES``."""
    stack, seen = [data], 0
    while stack:
        value = stack.pop()
        seen += 1
        if seen > MAX_VALUES:
            return True
        if isinstance(value, dict):
            stack.extend(value.keys())
            stack.extend(value.values())
        elif isinstance(value, (list, tuple, set, frozenset)):
            stack.extend(value)

    return False


def normalize_metadata(data: dict[Any, Any]) -> dict[str, Any]:
    """Use string keys, and turn ``tags`` into a list of strings."""
    metadata = {str(key): value for key, value in data.items()}
    if "tags" in metadata:
        metadata["tags"] = normalize_tags(metadata["tags"])
    return metadata


def normalize_tags(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items: list[Any] = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        items = [value]
    return [str(item).strip() for item in items if item is not None and str(item).strip()]
