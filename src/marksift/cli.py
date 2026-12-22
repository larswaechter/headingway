"""Command line: inspect an index and try searches. Needs no language model."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from . import __version__
from .embeddings import EmbeddingError, OpenAICompatibleEmbedder
from .evaluation import RetrievalReport, evaluate_retrieval, load_cases
from .evaluation.metrics import _unfindable
from .filters import Filter
from .index import KEYWORD_WEIGHTS, Index
from .models import Chunk
from .rerankers import SentenceTransformerReranker
from .sources import DEFAULT_EXCLUDE, DEFAULT_INCLUDE, FileSource, FolderSource

PREVIEW_LINES = 3
SERVERS = {"openai": "https://api.openai.com/v1", "ollama": "http://localhost:11434/v1"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args, sys.stdout))
    except (OSError, ValueError, TypeError, ImportError, EmbeddingError) as exc:
        print(f"marksift: error: {exc}", file=sys.stderr)
        return 2
    except sqlite3.Error as exc:  # e.g. another process is writing to the file
        print(f"marksift: error: index file {args.index}: {exc}", file=sys.stderr)
        return 2


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("path", help="markdown folder or file")
    common.add_argument(
        "--include", action="append", metavar="PATTERN", help="files to index (repeatable)"
    )
    common.add_argument(
        "--exclude", action="append", metavar="PATTERN", help="files to skip (repeatable)"
    )
    common.add_argument("--chunk-size", type=int, default=500, metavar="TOKENS")
    common.add_argument("--chunk-overlap", type=int, default=50, metavar="TOKENS")
    common.add_argument(
        "--no-headings", action="store_true", help="do not start chunks with their heading path"
    )
    common.add_argument(
        "--index",
        metavar="FILE",
        help="keep the index in this SQLite file, so later runs only process changed files",
    )
    common.add_argument(
        "--fusion",
        choices=list(KEYWORD_WEIGHTS),
        default="score",
        help="how hybrid search combines keywords and vectors: by score (default, recommended) "
        "or by rank (reciprocal rank fusion)",
    )
    common.add_argument(
        "--keyword-weight",
        type=float,
        metavar="W",
        help="weight of keyword matches in hybrid search (default: 0.3, with rrf 1)",
    )
    common.add_argument(
        "--embedder",
        metavar="MODEL",
        help="embedding model for vector and hybrid search, e.g. bge-m3 in Ollama",
    )
    common.add_argument(
        "--embedder-url",
        default="http://localhost:11434/v1",
        metavar="URL",
        help="OpenAI-compatible server for --embedder: a URL, or openai or ollama "
        "(default: local Ollama; openai reads OPENAI_API_KEY)",
    )
    common.add_argument(
        "--embedder-key-env",
        metavar="NAME",
        help="environment variable with the API key for --embedder-url, if the server needs one",
    )
    common.add_argument(
        "--reranker",
        metavar="MODEL",
        help="rerank results with this cross-encoder, e.g. BAAI/bge-reranker-v2-m3 "
        '(needs "marksift[local]")',
    )

    parser = argparse.ArgumentParser(
        prog="marksift", description="Inspect and search markdown with marksift."
    )
    parser.add_argument("--version", action="version", version=f"marksift {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    info = commands.add_parser(
        "info", parents=[common], help="documents, chunks and metadata in the index"
    )
    info.set_defaults(handler=_info)

    chunks = commands.add_parser("chunks", parents=[common], help="list the stored chunks")
    chunks.add_argument("--document", metavar="NAME", help="only chunks of this document")
    chunks.add_argument("--full", action="store_true", help="show full chunk text")
    chunks.set_defaults(handler=_chunks)

    search = commands.add_parser(
        "search", parents=[common], help="show what a query finds, with scores"
    )
    search.add_argument(
        "query", help="search query; quote phrases for exact matches: '\"ERR_402\"'"
    )
    search.add_argument(
        "-k", "--limit", type=int, default=5, metavar="N", help="results (default 5)"
    )
    search.add_argument(
        "--filter",
        action="append",
        metavar="FILTER",
        help='KEY=VALUE or a JSON object, e.g. \'{"tags": {"any": ["a", "b"]}}\' (repeatable)',
    )
    search.add_argument(
        "--mode", choices=["keyword", "vector", "hybrid"], help="default: hybrid with --embedder"
    )
    search.add_argument("--full", action="store_true", help="show full chunk text")
    search.set_defaults(handler=_search)

    evaluate = commands.add_parser(
        "eval", parents=[common], help="measure how often search finds the answers to questions"
    )
    evaluate.add_argument("questions", help="YAML or JSON file with questions and evidence")
    evaluate.add_argument(
        "-k", type=int, default=5, metavar="N", help="results per question (default 5)"
    )
    evaluate.add_argument(
        "--mode",
        choices=["keyword", "vector", "hybrid"],
        help="measure only this mode (default: all three with --embedder)",
    )
    evaluate.add_argument(
        "--by", action="append", metavar="LABEL", help="also split by this label (repeatable)"
    )
    evaluate.add_argument(
        "--failures", action="store_true", help="list the questions whose evidence was not found"
    )
    evaluate.add_argument(
        "--min-recall",
        type=float,
        metavar="R",
        help="exit with 1 if recall is below this, from 0 to 1, e.g. to fail a CI run",
    )
    evaluate.set_defaults(handler=_eval)

    mcp = commands.add_parser(
        "mcp",
        parents=[common],
        help="serve search, outline and read tools to MCP clients over stdio",
    )
    mcp.add_argument(
        "--max-results", type=int, default=10, metavar="N", help="cap on results per search"
    )
    mcp.add_argument(
        "--filter",
        action="append",
        metavar="FILTER",
        help="hide everything that does not match, as for search (repeatable)",
    )
    mcp.add_argument("--no-outline", action="store_true", help="leave out the outline tool")
    mcp.add_argument(
        "--refresh-interval",
        type=float,
        default=30.0,
        metavar="SECONDS",
        help="pick up changed files before a tool call at most this often "
        "(default 30; 0 checks before every call)",
    )
    mcp.add_argument(
        "--no-instructions",
        action="store_true",
        help="send no usage instructions to the client",
    )
    mcp.set_defaults(handler=_mcp)
    return parser


def _index(args: argparse.Namespace) -> Index:
    path = Path(args.path)
    if path.is_dir():
        source: FolderSource | FileSource = FolderSource(
            path,
            include=args.include or DEFAULT_INCLUDE,
            exclude=args.exclude or DEFAULT_EXCLUDE,
        )
    elif path.is_file():
        source = FileSource([path])
    else:
        raise FileNotFoundError(f"No such file or folder: {path}")
    return Index(
        source,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        include_headings=not args.no_headings,
        index_path=args.index,
        fusion=args.fusion,
        keyword_weight=args.keyword_weight,
        embedder=(
            OpenAICompatibleEmbedder(
                args.embedder,
                base_url=SERVERS.get(args.embedder_url, args.embedder_url),
                api_key=_embedder_key(args.embedder_key_env),
            )
            if args.embedder
            else None
        ),
        reranker=SentenceTransformerReranker(args.reranker) if args.reranker else None,
    )


def _embedder_key(variable: str | None) -> str | None:
    if variable is None:
        return None
    key = os.environ.get(variable)
    if not key:
        # Does not repeat the value: it may be the key itself, given by mistake.
        raise ValueError(
            "--embedder-key-env: no such environment variable, or it is empty. "
            "Pass the variable's name, not the key."
        )
    return key


def _info(args: argparse.Namespace, out: TextIO) -> int:
    info = _index(args).info()
    rows = [
        ("Documents", f"{info.documents}"),
        ("Sections", f"{info.sections}"),
        ("Chunks", f"{info.chunks} (about {info.tokens:,} tokens)"),
        ("Store", info.store),
        ("Embedder", info.embedder or "none (keyword search only)"),
    ]
    if info.size_bytes is not None:
        rows.append(("Size", f"{info.size_bytes:,} bytes"))
    for label, value in rows:
        print(f"{label:<10} {value}", file=out)
    if info.metadata:
        print("Metadata", file=out)
        width = max(map(len, info.metadata))
        for key, values in info.metadata.items():
            listed = ", ".join(f"{v} ({n})" for v, n in values.items())
            print(f"  {key:<{width}}  {listed}", file=out)
    if info.skipped:
        print(f"Skipped    {len(info.skipped)}", file=out)
        for item in info.skipped:
            print(f"  {item.name}: {item.reason}", file=out)
    return 0


def _chunks(args: argparse.Namespace, out: TextIO) -> int:
    chunks = _index(args).chunks(args.document)
    if not chunks:
        print(
            "No chunks." if args.document is None else f"No chunks for {args.document}.", file=out
        )
        return 0
    for chunk in chunks:
        print(f"{chunk.id}  lines {_lines(chunk)}  {chunk.token_count} tokens", file=out)
        _print_body(chunk, out, full=args.full)
    return 0


def _search(args: argparse.Namespace, out: TextIO) -> int:
    filters = Filter()
    for raw in args.filter or []:
        filters = filters & _parse_filter(raw)
    results = _index(args).search(args.query, limit=args.limit, filters=filters, mode=args.mode)
    if not results:
        print("No matches.", file=out)
        return 0
    for result in results:
        chunk = result.chunk
        print(f"{result.rank}. {result.score:.3f}  {chunk.id}  lines {_lines(chunk)}", file=out)
        _print_body(chunk, out, full=args.full)
    return 0


def _eval(args: argparse.Namespace, out: TextIO) -> int:
    if args.min_recall is not None and not 0 <= args.min_recall <= 1:
        raise ValueError("--min-recall must be between 0 and 1")
    cases = load_cases(args.questions)
    scored = sum(bool(case.evidence) for case in cases)
    if not scored:
        raise ValueError(f"{args.questions}: no question has evidence, so nothing can be scored")
    index = _index(args)
    if args.mode:
        modes = [args.mode]
    else:
        modes = ["keyword", "vector", "hybrid"] if index.embedder else ["keyword"]
    reports = {m: evaluate_retrieval(index, cases, k=args.k, mode=m) for m in modes}

    unscored = f", {len(cases) - scored} without evidence not scored" if scored < len(cases) else ""
    print(f"{len(index.chunks())} chunks, {len(cases)} questions{unscored}", file=out)
    print(file=out)
    _print_scores(reports, args.k, args.by or [], out)
    if args.failures:
        _print_failures(reports[modes[-1]], modes[-1], out)

    # A typo in the evidence looks like a failed search, so always point it out.
    failed = dict.fromkeys(r.case for report in reports.values() for r in report.failures())
    for case, evidence in _unfindable(index, failed):
        where = "chunk that its filters allow" if case.filters else "chunk"
        print(
            f"marksift: warning: question {case.id}: no {where} contains the "
            f"evidence {evidence!r}, so no search can find it",
            file=sys.stderr,
        )

    recall = reports[modes[-1]].recall_at_k
    if args.min_recall is not None and recall < args.min_recall - 1e-9:  # rounding errors
        print(
            f"marksift: recall@{args.k} of {modes[-1]} search is {recall:.3f}, "
            f"below --min-recall {args.min_recall:g}",
            file=sys.stderr,
        )
        return 1
    return 0


def _print_scores(
    reports: dict[str, RetrievalReport], k: int, labels: Sequence[str], out: TextIO
) -> None:
    """recall@k / MRR with one column per search mode, overall and by label."""
    rows = [("all", list(reports.values()))]
    for label in labels:
        split = [report.by(label) for report in reports.values()]
        values = [v for v, part in split[0].items() if part.scored]
        if not any(v is not None for v in values):
            raise ValueError(f"No scored question has the label {label!r}")
        values.sort(key=lambda v: v is None)  # questions without the label come last
        rows += [
            (f"{label}: {'(none)' if v is None else v}", [parts[v] for parts in split])
            for v in values
        ]
    title = f"recall@{k} / MRR"
    width = max(len(title), *(len(name) for name, _ in rows))
    print(f"{title:<{width}}  questions" + "".join(f"  {m:>11}" for m in reports), file=out)
    for name, row in rows:
        cells = "".join(f"  {r.recall_at_k:.2f} / {r.mrr:.2f}" for r in row)
        print(f"{name:<{width}}  {len(row[0].scored):>9}{cells}", file=out)


def _print_failures(report: RetrievalReport, mode: str, out: TextIO) -> None:
    failures = report.failures()
    print(f"\nNot found by {mode} search: {len(failures)}", file=out)
    for result in failures:
        print(f"\n{result.case.id}: {result.case.question}", file=out)
        for evidence, found in zip(result.case.evidence, result.found, strict=True):
            if not found:
                print(f"  missing  {evidence}", file=out)
        top = ", ".join(r.chunk.section_id for r in result.results[:3]) or "nothing"
        print(f"  found    {top}", file=out)


def _mcp(args: argparse.Namespace, out: TextIO) -> int:
    from .mcp_server import MCP_INSTRUCTIONS, serve

    filters = Filter()
    for raw in args.filter or []:
        filters = filters & _parse_filter(raw)
    serve(
        _index(args),
        filters=filters,
        max_results=args.max_results,
        outline_tool=not args.no_outline,
        instructions=None if args.no_instructions else MCP_INSTRUCTIONS,
        refresh_interval=args.refresh_interval,
    )
    return 0


def _parse_filter(raw: str) -> dict[str, object]:
    raw = raw.strip()
    if raw.startswith("{"):
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON filter: {exc.msg}") from exc
        if not isinstance(value, dict):
            raise ValueError("A JSON filter must be an object")
        return value
    key, sep, value = raw.partition("=")
    if not sep or not key.strip():
        raise ValueError(f"Filter must be KEY=VALUE or a JSON object, got {raw!r}")
    return {key.strip(): value.strip()}


def _lines(chunk: Chunk) -> str:
    if chunk.start_line == chunk.end_line:
        return str(chunk.start_line)
    return f"{chunk.start_line}-{chunk.end_line}"


def _print_body(chunk: Chunk, out: TextIO, *, full: bool) -> None:
    label = " > ".join(chunk.heading_path) or chunk.document
    print(f"   {label}", file=out)
    body = chunk.text.removeprefix(label + "\n\n")
    lines = body.splitlines()
    shown = lines if full else lines[:PREVIEW_LINES]
    for line in shown:
        print(f"   | {line}", file=out)
    if len(shown) < len(lines):
        print(f"   | ... {len(lines) - len(shown)} more lines", file=out)
    print(file=out)


if __name__ == "__main__":
    raise SystemExit(main())
