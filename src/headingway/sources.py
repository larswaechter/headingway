"""Sources provide documents to index: folders, file lists, text in memory, or your own."""

from __future__ import annotations

import os
import warnings
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from ._frontmatter import split_frontmatter
from ._text import glob_to_regex, split_lines
from .filters import FRONTMATTER_ERROR
from .models import Document, SkippedDocument, valid_unicode

DEFAULT_INCLUDE: tuple[str, ...] = ("**/*.md",)
DEFAULT_EXCLUDE: tuple[str, ...] = ("**/.*", "**/.*/**", "**/node_modules/**")


@runtime_checkable
class Source(Protocol):
    """Anything that yields documents.

    Implement ``documents()`` to index content from other systems. Yield a
    ``SkippedDocument`` for content that cannot be loaded, so it is reported instead of
    failing the whole index. Names must be unique within the source.
    """

    def documents(self) -> Iterable[Document | SkippedDocument]:
        """Yield every document, or a ``SkippedDocument`` for one that cannot be loaded."""
        ...


class FolderSource:
    """Markdown files in a folder and its subfolders.

    Names are paths relative to the folder, with ``/`` as separator, optionally behind a
    ``prefix`` (useful with several folders). Hidden files and folders and
    ``node_modules`` are excluded by default. Links that lead outside the folder or
    to an excluded file are skipped, and links to folders are not followed.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        include: Sequence[str] = DEFAULT_INCLUDE,
        exclude: Sequence[str] = DEFAULT_EXCLUDE,
        prefix: str | None = None,
    ) -> None:
        if isinstance(include, str) or isinstance(exclude, str):
            raise TypeError("include and exclude must be sequences of patterns, not strings")

        self.path = Path(path)
        self.include = tuple(include)
        self.exclude = tuple(exclude)
        self.prefix = prefix.strip("/") if prefix else None
        self._include = [glob_to_regex(p) for p in self.include]
        self._exclude = [glob_to_regex(p) for p in self.exclude]

        # Patterns ending in "/**" exclude whole folders, which can be skipped entirely.
        self._exclude_dirs = [glob_to_regex(p[:-3]) for p in self.exclude if p.endswith("/**")]

    def documents(self) -> Iterator[Document | SkippedDocument]:
        """Read the matching files; unreadable files and folders come back as
        ``SkippedDocument``."""
        root = self.path.resolve()
        if not root.is_dir():
            raise NotADirectoryError(f"Not a folder: {self.path}")

        unreadable: list[SkippedDocument] = []

        def on_error(exc: OSError) -> None:
            rel = Path(exc.filename).relative_to(root).as_posix()
            if rel == ".":
                raise exc  # not an empty folder: that would empty the index
            reason = f"could not read folder: {exc.strerror or exc}"
            unreadable.append(SkippedDocument(valid_unicode(self._name(rel)), reason))

        for dirpath, dirnames, filenames in os.walk(root, onerror=on_error):
            here = Path(dirpath)
            rel_dir = here.relative_to(root).as_posix()
            dirnames[:] = sorted(
                d for d in dirnames if not self._is_excluded_dir(_join(rel_dir, d))
            )
            for dirname in dirnames:
                folder = here / dirname
                if folder.is_symlink() and not folder.resolve().is_relative_to(root):
                    name = self._name(_join(rel_dir, dirname))
                    yield SkippedDocument(valid_unicode(name), "linked folder, not followed")

            for filename in sorted(filenames):
                rel = _join(rel_dir, filename)
                if not self._is_included(rel):
                    continue

                name = self._name(rel)
                file = here / filename
                try:
                    real = file.resolve(strict=True)
                except OSError:
                    yield SkippedDocument(name, "broken link")
                    continue

                if not real.is_relative_to(root):
                    yield SkippedDocument(name, "link points outside the folder")
                    continue
                if self._is_excluded(real.relative_to(root).as_posix()):
                    yield SkippedDocument(name, "link points to an excluded file")
                    continue
                if real.is_file():
                    yield _read_file(real, name)

        yield from unreadable

    def _name(self, rel: str) -> str:
        return f"{self.prefix}/{rel}" if self.prefix else rel

    def _is_included(self, rel: str) -> bool:
        return any(p.match(rel) for p in self._include) and not self._is_excluded(rel)

    def _is_excluded(self, rel: str) -> bool:
        return any(p.match(rel) for p in self._exclude)

    def _is_excluded_dir(self, rel: str) -> bool:
        return any(p.match(rel) for p in self._exclude_dirs)

    def __repr__(self) -> str:
        return f"FolderSource({str(self.path)!r})"


class FileSource:
    """A list of markdown files.

    Names are paths relative to ``root``, or by default to the closest folder that
    contains all files.
    """

    def __init__(
        self,
        paths: Iterable[str | os.PathLike[str]],
        *,
        root: str | os.PathLike[str] | None = None,
    ) -> None:
        if isinstance(paths, (str, os.PathLike)):
            raise TypeError("paths must be a list of paths, not a single path")
        self.paths = tuple(Path(p) for p in paths)
        self.root = Path(root) if root is not None else None

    def documents(self) -> Iterator[Document | SkippedDocument]:
        """Read the matching files; unreadable ones come back as ``SkippedDocument``."""
        files = list(dict.fromkeys(p.resolve() for p in self.paths))
        if not files:
            return

        if self.root is not None:
            base = self.root.resolve()
        else:
            base = Path(os.path.commonpath([f.parent for f in files]))

        for file in files:
            if not file.is_relative_to(base):
                yield SkippedDocument(file.as_posix(), f"outside the root folder {base}")
                continue
            name = file.relative_to(base).as_posix()
            if not file.is_file():
                yield SkippedDocument(name, "file not found")
                continue
            yield _read_file(file, name)

    def __repr__(self) -> str:
        return f"FileSource({len(self.paths)} files)"


class TextSource:
    """Markdown text held in memory, for content from a database, CMS or API.

    Pass a mapping of names to text, or ``Document`` objects. ``metadata`` maps names to
    extra metadata, which takes precedence over frontmatter.
    """

    def __init__(
        self,
        documents: Mapping[str, str] | Iterable[Document],
        *,
        metadata: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        extra = metadata or {}
        items: list[tuple[str, str, Mapping[str, Any]]]
        if isinstance(documents, Mapping):
            items = [(name, text, {}) for name, text in documents.items()]
        else:
            items = [(d.name, d.text, d.metadata) for d in documents]

        self._documents: list[Document] = []
        seen: set[str] = set()
        for name, text, own in items:
            if name in seen:
                raise ValueError(f"Duplicate document name: {name!r}")
            seen.add(name)
            self._documents.append(_make_document(name, text, {**own, **extra.get(name, {})}))

        unknown = set(extra) - seen
        if unknown:
            raise ValueError(f"Metadata for unknown documents: {sorted(unknown)}")

    def documents(self) -> Iterator[Document]:
        """The given texts as documents, with their metadata."""
        return iter(self._documents)

    def __repr__(self) -> str:
        return f"TextSource({len(self._documents)} documents)"


def _read_file(path: Path, name: str) -> Document | SkippedDocument:
    if name != valid_unicode(name):  # possible on Linux
        return SkippedDocument(valid_unicode(name), "file name is not valid UTF-8")

    try:
        raw = path.read_bytes()
    except OSError as exc:
        return SkippedDocument(name, f"could not read file: {exc.strerror or exc}")

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return SkippedDocument(name, "not valid UTF-8")

    return _make_document(name, text, {})


def _make_document(name: str, text: str, metadata: Mapping[str, Any]) -> Document:
    text = text.removeprefix("\ufeff")  # a byte order mark would hide the frontmatter
    frontmatter = split_frontmatter(split_lines(text))
    if frontmatter.error:
        warnings.warn(f"{name}: {frontmatter.error}; metadata ignored", stacklevel=3)
        metadata = {FRONTMATTER_ERROR: frontmatter.error, **metadata}
    return Document(name, text, {**frontmatter.metadata, **metadata})


def with_frontmatter(document: Document) -> Document:
    """A custom source's document with the metadata from its frontmatter added.

    Metadata the source set itself wins. Without this, a page marked ``audience: internal``
    only in its text would pass a filter that hides internal pages.
    """
    if FRONTMATTER_ERROR in document.metadata:  # already read, e.g. by a wrapped FolderSource
        return document
    return _make_document(document.name, document.text, document.metadata)


def _join(folder: str, name: str) -> str:
    return name if folder in ("", ".") else f"{folder}/{name}"
