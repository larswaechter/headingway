"""YAML frontmatter at the start of a markdown document."""

from __future__ import annotations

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
    metadata is ignored and ``error`` says why.
    """
    if not lines or lines[0].rstrip() != "---":
        return Frontmatter()
    for i in range(1, len(lines)):
        if lines[i].rstrip() in ("---", "..."):
            try:
                data = yaml.safe_load("\n".join(lines[1:i]))
            except yaml.YAMLError as exc:
                first = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
                return Frontmatter(body_start=i + 1, error=f"invalid YAML frontmatter ({first})")
            if data is None:
                data = {}
            if not isinstance(data, dict):
                return Frontmatter(body_start=i + 1, error="frontmatter is not a mapping")
            return Frontmatter(normalize_metadata(data), body_start=i + 1)
    return Frontmatter()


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
