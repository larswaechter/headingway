"""Metadata filters: plain dictionaries that restrict which chunks are searched.

Example::

    {"tags": {"any": ["billing", "cards"]}, "lang": "de", "path": {"glob": "guides/**"}}

Conditions on different fields are combined with AND. A field that is missing does not
match, except under ``not`` and ``{"exists": False}``. If a document's frontmatter could not
be read (it then has a ``frontmatter_error`` field), a missing field never matches, because
its real value is unknown. Built-in fields: ``path`` (document name), ``folder`` and
``heading_path``; they take precedence over metadata fields with the same name.
"""

from __future__ import annotations

import datetime as dt
import posixpath
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from ._text import glob_to_regex
from .models import Chunk

FilterSpec = Mapping[str, Any]
"""A filter as a plain mapping, such as ``{"lang": "de", "tags": {"any": ["a", "b"]}}``."""

OPERATORS = (
    "eq",
    "any",
    "all",
    "not",
    "gt",
    "gte",
    "lt",
    "lte",
    "after",
    "before",
    "glob",
    "exists",
)
FRONTMATTER_ERROR = "frontmatter_error"
"""Metadata field with the reason why a document's frontmatter could not be read."""

CASE_INSENSITIVE_FIELDS = frozenset({"tags"})

_MISSING = object()
_Check = Callable[[Any], bool]


class Filter:
    """A compiled filter. Combine filters with ``&``: both must match."""

    __slots__ = ("_checks", "spec")

    def __init__(self, spec: FilterSpec | None = None) -> None:
        if spec is not None and not isinstance(spec, Mapping):
            raise TypeError(f"A filter must be a dictionary, not {type(spec).__name__}")

        self.spec: tuple[FilterSpec, ...] = (dict(spec),) if spec else ()
        self._checks: list[tuple[str, _Check]] = []
        if spec is None:
            return

        for field, condition in spec.items():
            if not isinstance(field, str) or not field:
                raise ValueError(f"Filter field names must be non-empty strings, got {field!r}")
            self._checks.extend((field, check) for check in _compile(field, condition))

    @classmethod
    def of(cls, value: Filter | FilterSpec | None) -> Filter:
        return value if isinstance(value, Filter) else cls(value)

    def __and__(self, other: Filter | FilterSpec | None) -> Filter:
        other = Filter.of(other)
        combined = Filter()
        combined.spec = self.spec + other.spec
        combined._checks = self._checks + other._checks
        return combined

    def __bool__(self) -> bool:
        return bool(self._checks)

    def matches(self, fields: Mapping[str, Any]) -> bool:
        """Whether a mapping of field values passes the filter."""
        if FRONTMATTER_ERROR in fields and any(field not in fields for field, _ in self._checks):
            return False
        return all(check(fields.get(field, _MISSING)) for field, check in self._checks)

    def matches_chunk(self, chunk: Chunk) -> bool:
        """Whether a chunk passes, using its metadata and built-in fields such as ``path``."""
        return not self._checks or self.matches(chunk_fields(chunk))

    def __repr__(self) -> str:
        return f"Filter({' & '.join(map(repr, self.spec)) or '{}'})"


def chunk_fields(chunk: Chunk) -> dict[str, Any]:
    """The fields a filter sees for a chunk: its metadata plus built-in fields."""
    return {
        **chunk.metadata,
        "path": chunk.document,
        "folder": posixpath.dirname(chunk.document),
        "heading_path": list(chunk.heading_path),
    }


def _compile(field: str, condition: Any) -> list[_Check]:
    ci = field in CASE_INSENSITIVE_FIELDS
    if not isinstance(condition, Mapping):
        if isinstance(condition, (list, tuple, set)):
            raise ValueError(
                f"Filter for {field!r} is a list. Use {{'any': [...]}} or {{'all': [...]}}."
            )
        return [_eq(condition, ci)]

    if not condition:
        raise ValueError(f"Empty condition for filter field {field!r}")

    checks = []
    for op, value in condition.items():
        if op not in OPERATORS:
            raise ValueError(
                f"Unknown filter operator {op!r} for field {field!r}. "
                f"Use one of: {', '.join(OPERATORS)}."
            )
        checks.append(_operator(field, op, value, ci))

    return checks


def _operator(field: str, op: str, value: Any, ci: bool) -> _Check:
    if op == "eq":
        return _eq(value, ci)

    if op in ("any", "all"):
        values = _as_list(field, op, value)
        if op == "any":
            return lambda v: v is not _MISSING and any(_contains(v, e, ci) for e in values)
        return lambda v: v is not _MISSING and all(_contains(v, e, ci) for e in values)

    if op == "not":
        values = list(value) if isinstance(value, (list, tuple, set)) else [value]
        return lambda v: v is _MISSING or not any(_contains(v, e, ci) for e in values)

    if op in ("gt", "gte", "lt", "lte", "after", "before"):
        if isinstance(value, bool) or not isinstance(value, (int, float, str, dt.date)):
            raise ValueError(f"{op!r} for {field!r} needs a number, date or string")
        compare = _COMPARISONS[op]
        return lambda v: v is not _MISSING and any(compare(x, value) for x in _elements(v))

    if op == "glob":
        if not isinstance(value, str):
            raise ValueError(f"'glob' for {field!r} needs a string pattern")
        pattern = glob_to_regex(value)
        return lambda v: (
            v is not _MISSING
            and any(isinstance(x, str) and pattern.match(x) is not None for x in _elements(v))
        )

    # exists
    if not isinstance(value, bool):
        raise ValueError(f"'exists' for {field!r} needs true or false")

    return lambda v: (v is not _MISSING and v is not None) == value


def _eq(expected: Any, ci: bool) -> _Check:
    return lambda v: v is not _MISSING and _contains(v, expected, ci)


def _as_list(field: str, op: str, value: Any) -> list[Any]:
    if not isinstance(value, (list, tuple, set)) or not value:
        raise ValueError(f"{op!r} for {field!r} needs a non-empty list")
    return list(value)


def _elements(value: Any) -> Iterable[Any]:
    return value if isinstance(value, (list, tuple, set)) else (value,)


def _contains(value: Any, expected: Any, ci: bool) -> bool:
    """Equality; for list fields, whether the list contains the value."""
    return any(_scalar_equal(x, expected, ci) for x in _elements(value))


def _scalar_equal(a: Any, b: Any, ci: bool) -> bool:
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold() if ci else a == b
    pair = _comparable(a, b)
    return pair is not None and pair[0] == pair[1]


def _comparable(a: Any, b: Any) -> tuple[Any, Any] | None:
    """Bring two values into a comparable form, or None if they are not comparable."""
    if isinstance(a, bool) or isinstance(b, bool):
        return (a, b) if isinstance(a, bool) and isinstance(b, bool) else None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a, b

    if isinstance(a, dt.date) or isinstance(b, dt.date):
        a, b = _to_date(a), _to_date(b)
        if a is None or b is None:
            return None
        if isinstance(a, dt.datetime) != isinstance(b, dt.datetime):
            a = a.date() if isinstance(a, dt.datetime) else a
            b = b.date() if isinstance(b, dt.datetime) else b
        if isinstance(a, dt.datetime) and (a.tzinfo is None) != (b.tzinfo is None):
            return None
        return a, b

    if isinstance(a, str) and isinstance(b, str):
        return a, b

    return None


def _to_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            parsed = dt.datetime.fromisoformat(value)
        except ValueError:
            return None
        return parsed.date() if len(value) == 10 else parsed  # "2026-01-01" is a date
    return None


def _ordered(op: Callable[[Any, Any], bool]) -> Callable[[Any, Any], bool]:
    def compare(a: Any, b: Any) -> bool:
        pair = _comparable(a, b)
        return pair is not None and op(*pair)

    return compare


_COMPARISONS: dict[str, Callable[[Any, Any], bool]] = {
    "gt": _ordered(lambda a, b: a > b),
    "gte": _ordered(lambda a, b: a >= b),
    "lt": _ordered(lambda a, b: a < b),
    "lte": _ordered(lambda a, b: a <= b),
    "after": _ordered(lambda a, b: a > b),
    "before": _ordered(lambda a, b: a < b),
}
