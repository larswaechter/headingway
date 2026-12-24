"""Command line: inspect an index and try searches. Needs no language model."""

from __future__ import annotations

import argparse
import io
import json
import os
import signal
import sqlite3
import sys
import warnings
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

import yaml

from . import __version__
from .embeddings import EmbeddingError, OpenAICompatibleEmbedder
from .evaluation import RetrievalReport, evaluate_retrieval, load_cases
from .evaluation.metrics import _unfindable
from .filters import FRONTMATTER_ERROR, Filter
from .index import FUSIONS, Index
from .models import Chunk
from .rerankers import SentenceTransformerReranker
from .search import SEARCH_MODES
from .search_log import LoggedSearch, SearchLog, query_key
from .sources import DEFAULT_EXCLUDE, DEFAULT_INCLUDE, FileSource, FolderSource

PREVIEW_LINES = 3
CHECK_LINES = 10  # findings listed per problem
LONG_SECTION_CHUNKS = 4
SERVERS = {"openai": "https://api.openai.com/v1", "ollama": "http://localhost:11434/v1"}


def run() -> int:
    """The ``headingway`` command: ``main()``, plus what changes the whole process."""
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:  # not ignored
        # Ends at once. Python's own handler shows a traceback, and the MCP server would
        # wait for the thread that reads stdin.
        signal.signal(signal.SIGINT, signal.SIG_DFL)

    warnings.formatwarning = _format_warning
    if isinstance(sys.stdout, io.TextIOWrapper):
        # Redirected output on Windows is not UTF-8 and lacks many characters.
        sys.stdout.reconfigure(errors="backslashreplace")

    try:
        try:
            return main()
        finally:  # also after --help, which exits
            if sys.stdout is not None:
                sys.stdout.flush()
    except BrokenPipeError:  # e.g. `| head` has read enough
        # Python flushes both once more when it exits, which would fail again.
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, 1)
        os.dup2(nowhere, 2)
        return 141  # as if ended by SIGPIPE, like other commands


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args, sys.stdout))
    except BrokenPipeError:
        raise  # not a problem with the docs or options
    except (OSError, ValueError, TypeError, ImportError, EmbeddingError) as exc:
        print(f"headingway: error: {exc}", file=sys.stderr)
        return 2
    except sqlite3.Error as exc:  # e.g. another process is writing to the file
        print(f"headingway: error: index file {args.index}: {exc}", file=sys.stderr)
        return 2


def _format_warning(message: Warning | str, *_: object, **__: object) -> str:
    return f"headingway: warning: {message}\n"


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
        choices=list(FUSIONS),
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
        '(needs "headingway[local]")',
    )

    parser = argparse.ArgumentParser(
        prog="headingway", description="Inspect and search markdown with headingway."
    )
    parser.add_argument("--version", action="version", version=f"headingway {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    info = commands.add_parser(
        "info", parents=[common], help="documents, chunks and metadata in the index"
    )
    info.set_defaults(handler=_info)

    chunks = commands.add_parser("chunks", parents=[common], help="list the stored chunks")
    chunks.add_argument("--document", metavar="NAME", help="only chunks of this document")
    chunks.add_argument("--full", action="store_true", help="show full chunk text")
    chunks.set_defaults(handler=_chunks)

    check = commands.add_parser(
        "check", parents=[common], help="find problems in your docs, such as broken frontmatter"
    )
    check.add_argument(
        "--all",
        action="store_true",
        help=f"list everything found, not only the first {CHECK_LINES} per problem",
    )
    check.set_defaults(handler=_check)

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
    search.add_argument("--mode", choices=SEARCH_MODES, help="default: hybrid with --embedder")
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
        choices=SEARCH_MODES,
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

    log = commands.add_parser(
        "log", help="show the weakest searches in a SearchLog file, or turn them into questions"
    )
    log.add_argument("file", help="JSON Lines file written by SearchLog")
    log.add_argument(
        "-n", type=int, default=10, metavar="N", help="searches per search mode (default 10)"
    )
    log.add_argument(
        "--yaml",
        action="store_true",
        help="print them as a draft of a questions file for headingway eval",
    )
    log.set_defaults(handler=_log)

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
        print(f"{chunk.id}  lines {chunk.lines}  {chunk.token_count} tokens", file=out)
        _print_body(chunk, out, full=args.full)

    return 0


def _check(args: argparse.Namespace, out: TextIO) -> int:
    index = _index(args)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="(?s:.*); metadata ignored")  # listed below
        index.refresh()

    sections = index.sections()
    chunks = Counter(c.section_id for c in index.chunks())
    names = [s.document for s in sections if s.level == 0]  # each document starts with one
    if not names and not index.info().skipped:
        raise ValueError(f"No markdown files found in {args.path}")

    skipped = [f"{item.name}: {item.reason}" for item in index.info().skipped]
    documents = [d for name in names if (d := index.document(name))]
    broken = [
        f"{d.name}: {d.metadata[FRONTMATTER_ERROR]}"
        for d in documents
        if FRONTMATTER_ERROR in d.metadata
    ]
    with_text = {s.document for s in sections if chunks[s.id]}
    empty = [name for name in names if name not in with_text]
    long = [
        f"{s.id}: {chunks[s.id]} chunks, lines {s.start_line}-{s.end_line}"
        for s in sorted(sections, key=lambda s: -chunks[s.id])
        if chunks[s.id] > LONG_SECTION_CHUNKS
    ]
    same: dict[tuple[str, tuple[str, ...]], list[str]] = {}
    for s in sections:
        if s.level > 0:
            same.setdefault((s.document, s.heading_path), []).append(str(s.start_line))

    repeated = [
        f"{document}: {' > '.join(path)}, lines {', '.join(lines)}"
        for (document, path), lines in same.items()
        if len(lines) > 1
    ]

    print(f"Documents checked: {len(names)}", file=out)
    problems = [
        ("Files and folders not indexed", "Search cannot find them.", skipped),
        (
            "Broken frontmatter",
            "It is ignored, and filters on its fields hide the document.",
            broken,
        ),
        ("Documents without text", "Search cannot find them.", empty),
        (
            f"Sections of more than {LONG_SECTION_CHUNKS} chunks",
            "A citation points to the whole section. Subheadings make it more precise.",
            long,
        ),
        (
            "Repeated headings in a document",
            "Readers and models cannot tell these sections apart by their headings.",
            repeated,
        ),
    ]
    for title, advice, found in problems:
        if not found:
            continue
        print(f"\n{title}: {len(found)}\n{advice}", file=out)
        shown = found if args.all else found[:CHECK_LINES]
        for line in shown:
            print(f"  {line}", file=out)
        if len(shown) < len(found):
            print(f"  ... {len(found) - len(shown)} more, see --all", file=out)

    if not any(found for _, _, found in problems):
        print("No problems found.", file=out)

    return 1 if skipped or broken else 0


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
        print(f"{result.rank}. {result.score:.3f}  {chunk.id}  lines {chunk.lines}", file=out)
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
    available = SEARCH_MODES if index.embedder else ("keyword",)
    modes = [args.mode] if args.mode else available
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
            f"headingway: warning: question {case.id}: no {where} contains the "
            f"evidence {evidence!r}, so no search can find it",
            file=sys.stderr,
        )

    recall = reports[modes[-1]].recall_at_k
    if args.min_recall is not None and recall < args.min_recall - 1e-9:  # rounding errors
        print(
            f"headingway: recall@{args.k} of {modes[-1]} search is {recall:.3f}, "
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


def _log(args: argparse.Namespace, out: TextIO) -> int:
    if args.n < 1:
        raise ValueError("-n must be at least 1")

    log = SearchLog.load(args.file, max_entries=sys.maxsize)
    if not args.yaml:
        print(log.report(args.n), file=out)
        return 0

    entries = [e for e in log.entries if e.query.strip()]  # eval needs a question
    if not entries:
        raise ValueError(f"{args.file}: no searches logged")

    asked = Counter(query_key(e.query) for e in entries)
    filtered = Counter(query_key(e.query) for e in entries if e.filtered)
    weakest: dict[str, LoggedSearch] = {}
    for mode in sorted({e.mode for e in entries}):  # their scores do not compare
        ranked = {query_key(e.query): e for e in log.weakest(len(log), mode=mode)}
        new = [key for key in ranked if key and key not in weakest]
        weakest.update((key, ranked[key]) for key in new[: args.n])

    draft = "# Add the text that answers each question as evidence.\n"
    draft += "# Leave it empty if the docs do not answer the question.\n"
    for key, entry in weakest.items():
        note = f"asked {asked[key]}x"
        if filtered[key]:
            note += f" ({filtered[key]}x with a filter)"
        note += ", "

        if entry.top_score is None:
            note += f"{entry.mode} search found nothing"
        else:
            section = entry.results[0].rsplit(":", 1)[0]
            note += f"{entry.mode} score {entry.top_score:.3f}, found: {section}"

        # A line break in a file name would end the comment.
        note = "".join(c if c.isprintable() else " " for c in note)
        case = [{"question": entry.query, "evidence": []}]
        text = yaml.safe_dump(case, sort_keys=False, allow_unicode=True, width=sys.maxsize)
        draft += f"\n# {note}\n{text}"

    if isinstance(out, io.TextIOWrapper):
        out.flush()
        out.buffer.write(draft.encode())  # UTF-8 on every system, because eval reads that
    else:
        print(draft, end="", file=out)

    return 0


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


def _print_body(chunk: Chunk, out: TextIO, *, full: bool) -> None:
    print(f"   {chunk.heading}", file=out)
    lines = chunk.body.splitlines()
    shown = lines if full else lines[:PREVIEW_LINES]
    for line in shown:
        print(f"   | {line}", file=out)
    if len(shown) < len(lines):
        print(f"   | ... {len(lines) - len(shown)} more lines", file=out)
    print(file=out)


if __name__ == "__main__":
    raise SystemExit(main())
