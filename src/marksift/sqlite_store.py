"""An index file: documents, sections, chunks and vectors in one SQLite database.

On open, the file's contents are loaded into a ``MemoryStore``, which runs all searches,
so results are identical to the in-memory index. Changes are written to the file as well
and committed at the end of each refresh. One process should write to a file at a time.
"""

from __future__ import annotations

import json
import os
import sqlite3
from array import array
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .chunking import ChunkResult
from .embeddings import Vector
from .models import Chunk, Document, Section, valid_unicode
from .search import Query
from .stores import ChunkPredicate, MemoryStore

SCHEMA_VERSION = 1  # bump when the tables change; older files are rebuilt

_TABLES = ("chunks", "sections", "documents", "meta")
_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE documents (
    name TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    metadata TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE TABLE sections (
    id TEXT PRIMARY KEY,
    document TEXT NOT NULL REFERENCES documents(name) ON DELETE CASCADE,
    level INTEGER NOT NULL,
    title TEXT NOT NULL,
    parent_id TEXT,
    position INTEGER NOT NULL,
    heading_path TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL
);
CREATE TABLE chunks (
    id TEXT PRIMARY KEY,
    document TEXT NOT NULL REFERENCES documents(name) ON DELETE CASCADE,
    section_id TEXT NOT NULL,
    heading_path TEXT NOT NULL,
    text TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    token_count INTEGER NOT NULL,
    metadata TEXT NOT NULL,
    position INTEGER NOT NULL,
    vector BLOB
);
CREATE INDEX sections_document ON sections(document);
CREATE INDEX chunks_document ON chunks(document);
"""


class SQLiteStore:
    """Keeps the index in a SQLite file. Create it with ``Index(index_path=...)``.

    A file written by an incompatible version of marksift is emptied and rebuilt on the
    next refresh. Any other existing file is refused with a ``ValueError`` and not changed.
    """

    name = "sqlite"

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        if self.path.parent and not self.path.parent.exists():
            raise FileNotFoundError(f"Folder for the index file does not exist: {self.path.parent}")
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._memory = MemoryStore()
        try:
            self._db.execute("PRAGMA foreign_keys = ON")
            self._prepare()
            self._load()
        except BaseException:
            self._db.close()
            raise
        row = self._db.execute("SELECT COALESCE(MAX(position), 0) FROM documents").fetchone()
        self._next_position: int = row[0]

    # Setup

    def _prepare(self) -> None:
        refused = ValueError(
            f"{self.path} exists but is not a marksift index file, or is damaged. "
            "Choose another path, or delete the file if it is an old index."
        )
        try:
            tables = {
                row[0]
                for row in self._db.execute(
                    "SELECT name FROM sqlite_master WHERE type != 'index' "
                    "AND name NOT LIKE 'sqlite~_%' ESCAPE '~'"
                )
            }
        except sqlite3.OperationalError:  # e.g. locked by another process
            raise
        except sqlite3.DatabaseError as exc:
            raise refused from exc
        if tables:
            version = self._stored_version(tables)
            if version is None:
                raise refused
            if version == json.dumps(SCHEMA_VERSION):
                return
        # One transaction, so a crash cannot leave a file without its schema version.
        drops = "".join(f"DROP TABLE IF EXISTS {table};\n" for table in _TABLES)
        self._db.executescript(
            f"BEGIN;\n{drops}{_SCHEMA}"
            f"INSERT INTO meta (key, value) VALUES ('schema', '{SCHEMA_VERSION}');\nCOMMIT;"
        )

    def _stored_version(self, tables: set[str]) -> str | None:
        """The schema version of a marksift file, or ``None`` if another program wrote it."""
        if "meta" not in tables or not tables <= set(_TABLES):
            return None
        columns = [row[1] for row in self._db.execute("PRAGMA table_info(meta)")]
        if columns != ["key", "value"]:
            return None
        row = self._db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
        return str(row[0]) if row else None

    def _load(self) -> None:
        sections: dict[str, list[Section]] = {}
        for row in self._db.execute("SELECT * FROM sections ORDER BY document, position"):
            sections.setdefault(row[1], []).append(
                Section(
                    id=row[0],
                    document=row[1],
                    level=row[2],
                    title=row[3],
                    parent_id=row[4],
                    position=row[5],
                    heading_path=tuple(json.loads(row[6])),
                    start_line=row[7],
                    end_line=row[8],
                )
            )
        chunks: dict[str, list[tuple[Chunk, array[float] | None]]] = {}
        for row in self._db.execute("SELECT * FROM chunks ORDER BY document, position"):
            chunk = Chunk(
                id=row[0],
                document=row[1],
                section_id=row[2],
                heading_path=tuple(json.loads(row[3])),
                text=row[4],
                start_line=row[5],
                end_line=row[6],
                token_count=row[7],
                metadata=_load_json(row[8]),
            )
            vector = array("f", row[10]) if row[10] is not None else None
            chunks.setdefault(row[1], []).append((chunk, vector))
        for name, text, metadata, content_hash in self._db.execute(
            "SELECT name, text, metadata, content_hash FROM documents ORDER BY position"
        ):
            document = Document(name, text, _load_json(metadata))
            if document.content_hash != content_hash:  # metadata that JSON cannot keep exactly
                object.__setattr__(document, "content_hash", content_hash)
            pairs = chunks.get(name, [])
            vectors = [v for _, v in pairs]
            result = ChunkResult(
                document, tuple(sections.get(name, [])), tuple(c for c, _ in pairs)
            )
            has_vectors = bool(vectors) and all(v is not None for v in vectors)
            # As stored: normalizing again could change the last digit.
            self._memory._insert(result, vectors if has_vectors else None)
        for key, value in self._db.execute("SELECT key, value FROM meta WHERE key != 'schema'"):
            self._memory.set_meta(key, _load_json(value))
        self._memory.commit()

    # Writing

    def add(self, result: ChunkResult, vectors: Sequence[Sequence[float]] | None = None) -> None:
        self._memory.add(result, vectors)
        document = result.document
        self._db.execute("DELETE FROM documents WHERE name = ?", (document.name,))
        # Counted here: MAX(position) per document scanned the whole table, which made
        # indexing 15,000 files take minutes instead of seconds.
        self._next_position += 1
        self._db.execute(
            "INSERT INTO documents (name, text, metadata, content_hash, position) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                document.name,
                document.text,
                _json(document.metadata),
                document.content_hash,
                self._next_position,
            ),
        )
        self._db.executemany(
            "INSERT INTO sections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    s.id,
                    s.document,
                    s.level,
                    s.title,
                    s.parent_id,
                    s.position,
                    json.dumps(list(s.heading_path), ensure_ascii=False),
                    s.start_line,
                    s.end_line,
                )
                for s in result.sections
            ],
        )
        blobs = (
            [self._memory._vectors[c.id].tobytes() for c in result.chunks]
            if vectors is not None
            else [None] * len(result.chunks)
        )
        self._db.executemany(
            "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    c.id,
                    c.document,
                    c.section_id,
                    json.dumps(list(c.heading_path), ensure_ascii=False),
                    c.text,
                    c.start_line,
                    c.end_line,
                    c.token_count,
                    _json(c.metadata),
                    i,
                    blob,
                )
                for i, (c, blob) in enumerate(zip(result.chunks, blobs, strict=True))
            ],
        )

    def remove(self, document: str) -> None:
        self._memory.remove(document)
        self._db.execute("DELETE FROM documents WHERE name = ?", (document,))

    def clear(self) -> None:
        self._memory.clear()
        self._db.execute("DELETE FROM documents")
        self._db.execute("DELETE FROM meta WHERE key != 'schema'")

    def set_meta(self, key: str, value: Any) -> None:
        if key == "schema":
            raise ValueError("'schema' is reserved")
        self._memory.set_meta(key, value)
        self._db.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, _json(value)),
        )

    def commit(self) -> None:
        self._db.commit()
        self._memory.commit()

    def rollback(self) -> None:
        """Undo uncommitted changes in the file and reload, so memory matches the file."""
        self._db.rollback()
        self._memory = MemoryStore()
        self._load()

    def close(self) -> None:
        self._db.close()

    # Reading: served from memory

    def get_meta(self, key: str) -> Any:
        return self._memory.get_meta(key)

    def document_hashes(self) -> dict[str, str]:
        return self._memory.document_hashes()

    def document(self, name: str) -> Document | None:
        return self._memory.document(name)

    def sections(self, document: str | None = None) -> list[Section]:
        return self._memory.sections(document)

    def chunks(self, document: str | None = None) -> list[Chunk]:
        return self._memory.chunks(document)

    def keyword_search(
        self, query: Query, limit: int, predicate: ChunkPredicate | None = None
    ) -> list[tuple[Chunk, float]]:
        return self._memory.keyword_search(query, limit, predicate)

    def keyword_score_scale(self, query: Query) -> float:
        return self._memory.keyword_score_scale(query)

    def vector_search(
        self, vector: Vector, limit: int, predicate: ChunkPredicate | None = None
    ) -> list[tuple[Chunk, float]]:
        return self._memory.vector_search(vector, limit, predicate)

    def size_bytes(self) -> int | None:
        return self.path.stat().st_size if self.path.exists() else None

    def __repr__(self) -> str:
        return f"SQLiteStore({str(self.path)!r})"


def _json(value: Any) -> str:
    return valid_unicode(json.dumps(value, ensure_ascii=False, default=_encode))


def _encode(value: Any) -> Any:
    # Frontmatter dates must come back as dates, or filters and equality would change.
    if isinstance(value, datetime):
        return {"$datetime": value.isoformat()}
    if isinstance(value, date):
        return {"$date": value.isoformat()}
    if isinstance(value, (set, tuple)):
        return list(value)
    return str(value)


def _decode(obj: dict[str, Any]) -> Any:
    if len(obj) == 1:
        if "$datetime" in obj:
            return datetime.fromisoformat(obj["$datetime"])
        if "$date" in obj:
            return date.fromisoformat(obj["$date"])
    return obj


def _load_json(text: str) -> Any:
    return json.loads(text, object_hook=_decode)
