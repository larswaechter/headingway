"""End-to-end agent evaluation with Claude Code as the agent, through headingway's MCP server.

Same questions, instructions and scoring as ``agent.py``, but the model loop is Claude Code
in headless mode (``claude -p``). Its built-in tools are switched off, so it can only use
headingway's search, outline and read. Runs on your Claude Code login: no API key, but it
counts towards your plan's usage limits.

    pip install -e '.[mcp]' --group examples
    python benchmarks/claude_code.py benchmarks/kalvesta --embedder bge-m3 --model sonnet \\
        --output runs/dev-claude-sonnet.jsonl
    python benchmarks/agent.py --compare runs/dev-default.jsonl runs/dev-claude-sonnet.jsonl

Each question starts a fresh Claude Code process in an empty folder, so no project
CLAUDE.md or earlier conversation is involved.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from agent import CITATION, INSTRUCTIONS, in_split, summarize

from headingway import Index, OpenAICompatibleEmbedder
from headingway.evaluation import RetrievalCase, load_cases
from headingway.evaluation.metrics import contains_evidence

SERVER = "headingway"
TOOLS = [f"mcp__{SERVER}__{name}" for name in ("search", "outline", "read")]


def mcp_config(args: argparse.Namespace, case: RetrievalCase) -> dict:
    server_args = [
        "-c",
        "from headingway.cli import main; raise SystemExit(main())",
        "mcp",
        str((args.corpus / "docs").resolve()),
        "--index",
        str(args.index.resolve()),
        "--no-instructions",
    ]
    if args.embedder:
        server_args += ["--embedder", args.embedder, "--embedder-url", args.embedder_url]
    if case.filters:
        server_args += ["--filter", json.dumps(case.filters)]

    return {"mcpServers": {SERVER: {"command": sys.executable, "args": server_args}}}


def run_case(args: argparse.Namespace, index: Index, case: RetrievalCase, workdir: Path) -> dict:
    config = workdir / "mcp.json"
    config.write_text(json.dumps(mcp_config(args, case)))
    command = [
        args.claude,
        "-p",
        case.question,
        "--model",
        args.model,
        "--system-prompt",
        INSTRUCTIONS[args.instructions],
        "--mcp-config",
        str(config),
        "--strict-mcp-config",
        "--tools",
        "",
        "--allowedTools",
        ",".join(TOOLS),
        "--permission-mode",
        "dontAsk",
        "--no-session-persistence",
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    started = time.perf_counter()
    try:
        process = subprocess.run(
            command, cwd=workdir, capture_output=True, text=True, timeout=args.timeout
        )
        lines, error = process.stdout.splitlines(), process.stderr.strip()[-500:]
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else exc.stdout or ""
        lines, error = out.splitlines(), f"timed out after {args.timeout} s"

    calls: list[str] = []
    other_tools: list[str] = []
    tool_text: list[str] = []
    answer, result_info = "", {}
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue

        kind = event.get("type")
        content = (event.get("message") or {}).get("content") or []
        if kind == "assistant":
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    name = block.get("name", "")
                    short = name.removeprefix(f"mcp__{SERVER}__")
                    calls.append(f"{short}({json.dumps(block.get('input'), ensure_ascii=False)})")
                    if name not in TOOLS:
                        other_tools.append(name)
        elif kind == "user":
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tool_text.append(_text(block.get("content")))
        elif kind == "result":
            answer = event.get("result") or ""
            result_info = event

    cited = list(dict.fromkeys(CITATION.findall(answer)))
    cited_text = "\n".join(c.text for c in index.chunks() if c.section_id in set(cited))
    seen = "\n".join(tool_text)
    scored = bool(case.evidence)
    return {
        "id": case.id,
        "kind": case.labels.get("kind", ""),
        "question": case.question,
        "scored": scored,
        "found": all(contains_evidence(seen, e) for e in case.evidence) if scored else None,
        "found_parts": [contains_evidence(seen, e) for e in case.evidence],
        "cited_ok": all(contains_evidence(cited_text, e) for e in case.evidence)
        if scored
        else None,
        "citations": cited,
        "searches": sum(c.startswith("search(") for c in calls),
        "tool_calls": calls,
        "other_tools": other_tools,
        "model_calls": result_info.get("num_turns"),
        "cost_usd": result_info.get("total_cost_usd"),
        "seconds": round(time.perf_counter() - started, 1),
        "answer": answer,
        "error": None if result_info and not result_info.get("is_error") else error,
    }


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
        )
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpus", type=Path, help="folder with docs/ and questions.yaml")
    parser.add_argument("--model", default="sonnet", help="Claude Code model, e.g. sonnet")
    parser.add_argument("--claude", default="claude", help="path of the claude command")
    parser.add_argument("--embedder", metavar="MODEL", help="e.g. bge-m3; default keyword search")
    parser.add_argument("--embedder-url", default="http://localhost:11434/v1", metavar="URL")
    parser.add_argument(
        "--index", type=Path, required=True, metavar="FILE", help="SQLite index file to reuse"
    )
    parser.add_argument("--instructions", choices=sorted(INSTRUCTIONS), default="default")
    parser.add_argument("--split", choices=["all", "dev", "test"], default="dev")
    parser.add_argument("--only", nargs="*", metavar="ID", help="run only these question ids")
    parser.add_argument("--timeout", type=int, default=300, help="seconds per question")
    parser.add_argument("--output", type=Path, help="write one JSON line per question")
    args = parser.parse_args()

    if shutil.which(args.claude) is None:
        parser.error(f"{args.claude!r} not found; pass --claude with its path")

    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.embedder_url)
        if args.embedder
        else None
    )
    index = Index(args.corpus / "docs", embedder=embedder, index_path=args.index)
    index.refresh()  # builds the index file once, so each MCP server only loads it
    cases = [
        c
        for c in load_cases(args.corpus / "questions.yaml")
        if in_split(c.id, args.split) and (not args.only or c.id in args.only)
    ]
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)

    output = args.output.open("w") if args.output else None
    rows = []
    print(f"{len(cases)} questions, Claude Code --model {args.model}", flush=True)
    with tempfile.TemporaryDirectory(prefix="headingway-cc-") as tmp:
        for n, case in enumerate(cases, start=1):
            row = run_case(args, index, case, Path(tmp))
            rows.append(row)
            mark = (
                "ERR"
                if row["error"]
                else ("-" if row["found"] is None else ("ok" if row["found"] else "MISS"))
            )
            print(
                f"[{n}/{len(cases)}] {mark:<4} {row['searches']}s {row['seconds']:>5}s  {case.id}",
                flush=True,
            )
            if row["error"]:
                print(f"    {row['error']}", flush=True)
            if output:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
                output.flush()

    if output:
        output.close()

    print("\n" + summarize(rows))
    costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    if costs:
        print(f"reported cost: ${sum(costs):.2f} (on a subscription this counts towards limits)")


if __name__ == "__main__":
    sys.exit(main())
