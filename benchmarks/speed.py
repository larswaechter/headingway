"""Indexing speed, search time and peak memory for folders of markdown files.

Every measurement runs in a fresh process, and the table shows the median. Times depend on
the hardware, so compare them only with other runs on the same computer. Needs no model:
with ``--dimensions``, stand-in vectors of that size show what an embedder adds in memory.

    python benchmarks/speed.py benchmarks/fastapi/docs path/to/other/docs
    python benchmarks/speed.py benchmarks/turing-way/docs --dimensions 1024
"""

from __future__ import annotations

import argparse
import json
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

from headingway import Index

QUERIES = [
    "install",
    "how to configure security",
    "error handling in requests",
    "default value of a parameter",
    "create a new object",
    "what is the difference between a list and a map",
    "run a command in the background",
    "limit memory and cpu usage",
    "update an existing resource without downtime",
    "read a file and send its content to the browser",
]


class StandInEmbedder:
    """Vectors of the right size without a model. They say nothing about the text."""

    max_input_tokens = None

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions
        self.identifier = f"stand-in-{dimensions}"

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [(len(text) * 31 + i) % 997 / 997 + 0.001 for i in range(self.dimensions)]


def measure(folder: str, index_path: str | None, dimensions: int | None) -> dict[str, float]:
    embedder = StandInEmbedder(dimensions) if dimensions else None
    start = time.perf_counter()
    index = Index(folder, index_path=index_path, embedder=embedder)
    index.refresh()
    seconds = time.perf_counter() - start
    index.search("warm up")
    start = time.perf_counter()
    for query in QUERIES:
        index.search(query)

    search_ms = (time.perf_counter() - start) / len(QUERIES) * 1000
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    info = index.info()
    return {
        "files": info.documents,
        "chunks": info.chunks,
        "tokens": info.tokens,
        "skipped": len(info.skipped),
        "seconds": seconds,
        "search_ms": search_ms,
        "peak_mb": peak / (1e6 if sys.platform == "darwin" else 1e3),  # macOS: bytes, Linux: KB
    }


def run(
    folder: Path, index_path: Path | None, dimensions: int | None, repeat: int, *, fresh: bool
) -> dict[str, float]:
    """Median of ``repeat`` runs, each in its own process."""
    runs = []
    for _ in range(repeat):
        if index_path and fresh:
            index_path.unlink(missing_ok=True)
        job = json.dumps([str(folder), str(index_path) if index_path else None, dimensions])
        done = subprocess.run(
            [sys.executable, __file__, "--job", job], stdout=subprocess.PIPE, text=True, check=True
        )
        runs.append(json.loads(done.stdout))

    return {key: statistics.median(r[key] for r in runs) for key in runs[0]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", type=Path, nargs="*", help="folders of markdown files")
    parser.add_argument("--repeat", type=int, default=3, help="runs per measurement")
    parser.add_argument("--dimensions", type=int, help="add stand-in vectors of this size")
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.job:
        print(json.dumps(measure(*json.loads(args.job))))
        return
    if not args.folders:
        parser.error("name at least one folder")

    print(
        f"{'files':>7}{'chunks':>9}{'tokens':>12}{'memory':>9}{'file':>9}{'later':>9}"
        f"{'peak':>9}{'reopen':>9}{'search':>10}{'skipped':>9}  folder"
    )
    for folder in args.folders:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "index.sqlite"
            memory = run(folder, None, args.dimensions, args.repeat, fresh=True)
            first = run(folder, path, args.dimensions, args.repeat, fresh=True)
            later = run(folder, path, args.dimensions, args.repeat, fresh=False)

        print(
            f"{memory['files']:>7.0f}{memory['chunks']:>9.0f}{memory['tokens']:>12.0f}"
            f"{memory['seconds']:>7.2f} s{first['seconds']:>7.2f} s{later['seconds']:>7.2f} s"
            f"{memory['peak_mb']:>6.0f} MB{later['peak_mb']:>6.0f} MB"
            f"{memory['search_ms']:>7.2f} ms{memory['skipped']:>9.0f}  {folder}",
            flush=True,
        )

    print(
        "memory: index in memory; file: first start with an index file; later: next starts;\n"
        "peak: peak memory of the index in memory; reopen: of later starts with an index file"
    )


if __name__ == "__main__":
    main()
