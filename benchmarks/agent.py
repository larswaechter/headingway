"""End-to-end agent evaluation: a model answers each question with headingway's tools.

Single searches are measured by ``questions.py``. This measures the whole loop: the model
decides what to search, how often, and what to read. Needs no judge model; per question:

- found: every evidence piece appeared in some tool result during the loop
- cited: the sections the answer cites contain every evidence piece
- searches, tool calls, model calls and time

Unanswerable questions count how many searches the model spent before giving up.

    ollama pull qwen3:8b && ollama pull bge-m3
    pip install -e . --group examples
    python benchmarks/agent.py benchmarks/kalvesta --split dev --embedder bge-m3 \\
        --output runs/dev-default.jsonl

With OpenAI (reads ``OPENAI_API_KEY``; uses the Responses API, with bge-m3 still in Ollama)::

    python benchmarks/agent.py benchmarks/kalvesta --base-url https://api.openai.com/v1 \\
        --model gpt-6.1-terra --embedder bge-m3 --output runs/dev-terra.jsonl

``--instructions`` picks a system prompt variant from ``INSTRUCTIONS`` below. Results are
written as JSON Lines, so runs can be compared afterwards with ``--compare``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

from openai import OpenAI

from headingway import DEFAULT_INSTRUCTIONS, Index, OpenAICompatibleEmbedder
from headingway.evaluation import RetrievalCase, load_cases
from headingway.evaluation.metrics import contains_evidence

INSTRUCTIONS = {
    "default": DEFAULT_INSTRUCTIONS,
    "parts": DEFAULT_INSTRUCTIONS
    + """
- If the question has several parts, search for each part separately.
- Before answering, check that the results cover every part of the question. If one \
is missing, search again with other words before saying it is not documented.""",
}

THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)
CITATION = re.compile(r"\[([^\[\]\s]+#[^\[\]\s]+)\]")


def run_case(client: OpenAI, args: argparse.Namespace, index: Index, case: RetrievalCase) -> dict:
    session = index.session(filters=case.filters, max_searches=args.max_searches)
    tool_text: list[str] = []
    calls: list[str] = []

    def execute(name: str, arguments: str) -> str:
        result = session.execute(name, arguments)
        calls.append(f"{name}({arguments})")
        tool_text.append(result.content)
        return result.content

    started = time.perf_counter()
    loop = responses_loop if args.api == "responses" else chat_loop
    answer, model_calls = loop(client, args, session, case.question, execute)

    cited = list(dict.fromkeys(CITATION.findall(answer)))
    cited_text = "\n".join(c.text for c in index.chunks() if c.section_id in set(cited))
    seen = "\n".join(tool_text)
    return {
        "id": case.id,
        "kind": case.labels.get("kind", ""),
        "question": case.question,
        "scored": bool(case.evidence),
        "found": all(contains_evidence(seen, e) for e in case.evidence) if case.evidence else None,
        "found_parts": [contains_evidence(seen, e) for e in case.evidence],
        "cited_ok": all(contains_evidence(cited_text, e) for e in case.evidence)
        if case.evidence
        else None,
        "citations": cited,
        "searches": session.searches,
        "tool_calls": calls,
        "model_calls": model_calls,
        "seconds": round(time.perf_counter() - started, 1),
        "answer": answer,
    }


def chat_loop(client, args, session, question, execute) -> tuple[str, int]:
    """Chat Completions: Ollama, vLLM and older OpenAI models."""
    tools = session.openai_tools()
    messages: list[dict] = [
        {"role": "system", "content": INSTRUCTIONS[args.instructions]},
        {"role": "user", "content": question},
    ]
    for step in range(args.max_steps):
        last = step == args.max_steps - 1
        response = client.chat.completions.create(
            model=args.model,
            messages=messages,
            # OpenAI's reasoning models accept only their default temperature
            **({} if is_openai(args.base_url) else {"temperature": 0}),
            **({} if last else {"tools": tools}),
        )
        message = response.choices[0].message
        if not message.tool_calls:
            return THINKING.sub("", message.content or "").strip(), step + 1

        messages.append(
            {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.function.name, "arguments": c.function.arguments},
                    }
                    for c in message.tool_calls
                ],
            }
        )
        for call in message.tool_calls:
            content = execute(call.function.name, call.function.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    return "", args.max_steps


def responses_loop(client, args, session, question, execute) -> tuple[str, int]:
    """The OpenAI Responses API, which OpenAI's current models need for tools."""
    tools = session.openai_responses_tools()
    items: list = [{"role": "user", "content": question}]
    for step in range(args.max_steps):
        last = step == args.max_steps - 1
        response = client.responses.create(
            model=args.model,
            instructions=INSTRUCTIONS[args.instructions],
            input=items,
            **({} if last else {"tools": tools}),
        )
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return response.output_text.strip(), step + 1

        items += response.output  # keeps the model's reasoning and its tool calls
        for call in calls:
            content = execute(call.name, call.arguments)
            items.append(
                {"type": "function_call_output", "call_id": call.call_id, "output": content}
            )

    return "", args.max_steps


def summarize(rows: list[dict]) -> str:
    def line(label: str, group: list[dict]) -> str:
        scored = [r for r in group if r["scored"]]
        found = sum(r["found"] for r in scored) / len(scored) if scored else float("nan")
        cited = sum(r["cited_ok"] for r in scored) / len(scored) if scored else float("nan")
        searches = statistics.mean(r["searches"] for r in group)
        seconds = statistics.mean(r["seconds"] for r in group)
        return (
            f"{label:<16}{len(group):>5}  {found:>5.2f}  {cited:>5.2f}  "
            f"{searches:>8.1f}  {seconds:>6.1f}"
        )

    lines = [f"{'':<16}{'cases':>5}  {'found':>5}  {'cited':>5}  {'searches':>8}  {'sec':>6}"]
    lines.append(line("all", rows))
    by_kind: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_kind[row["kind"]].append(row)

    for kind, group in by_kind.items():
        lines.append(line(kind, group))

    counts = defaultdict(int)
    for row in rows:
        counts[row["searches"]] += 1

    lines.append("searches per question: " + ", ".join(f"{k}: {counts[k]}" for k in sorted(counts)))
    return "\n".join(lines)


def is_openai(base_url: str) -> bool:
    """OpenAI itself, as opposed to a local OpenAI-compatible server such as Ollama."""
    return "api.openai.com" in base_url


def in_split(case_id: str, split: str) -> bool:
    if split == "all":
        return True
    test = int(hashlib.sha1(case_id.encode()).hexdigest(), 16) % 3 == 0
    return test == (split == "test")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpus", type=Path, nargs="?", help="folder with docs/ and questions.yaml")
    parser.add_argument(
        "--questions", default="questions.yaml", metavar="FILE", help="question file in the corpus"
    )
    parser.add_argument("--model", default="qwen3:8b")
    parser.add_argument(
        "--base-url",
        default="http://localhost:11434/v1",
        help="chat server; https://api.openai.com/v1 uses OPENAI_API_KEY",
    )
    parser.add_argument(
        "--api",
        choices=["chat", "responses"],
        help="chat: Chat Completions; responses: OpenAI Responses API (default with OpenAI)",
    )
    parser.add_argument("--embedder", metavar="MODEL", help="e.g. bge-m3; default keyword search")
    parser.add_argument(
        "--embedder-url", default="http://localhost:11434/v1", help="embedding server"
    )
    parser.add_argument("--index", metavar="FILE", help="cache the index in a SQLite file")
    parser.add_argument("--instructions", choices=sorted(INSTRUCTIONS), default="default")
    parser.add_argument("--split", choices=["all", "dev", "test"], default="dev")
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--max-searches", type=int, default=5)
    parser.add_argument("--only", nargs="*", metavar="ID", help="run only these question ids")
    parser.add_argument("--output", type=Path, help="write one JSON line per question")
    parser.add_argument("--compare", nargs="+", type=Path, metavar="JSONL", help="summarize runs")
    args = parser.parse_args()

    if args.compare:
        for path in args.compare:
            rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
            print(f"== {path} ({len(rows)} questions)\n{summarize(rows)}\n")
        return

    if args.corpus is None:
        parser.error("corpus is required unless --compare is given")

    args.api = args.api or ("responses" if is_openai(args.base_url) else "chat")

    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.embedder_url)
        if args.embedder
        else None
    )
    index = Index(args.corpus / "docs", embedder=embedder, index_path=args.index)
    index.refresh()
    cases = [
        c
        for c in load_cases(args.corpus / args.questions)
        if in_split(c.id, args.split) and (not args.only or c.id in args.only)
    ]
    client = OpenAI(base_url=args.base_url, api_key=None if is_openai(args.base_url) else "ollama")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)

    output = args.output.open("w") if args.output else None
    rows = []
    print(f"{len(cases)} questions, {args.model}, instructions={args.instructions}", flush=True)
    for n, case in enumerate(cases, start=1):
        row = run_case(client, args, index, case)
        rows.append(row)
        mark = "-" if row["found"] is None else ("ok" if row["found"] else "MISS")
        print(
            f"[{n}/{len(cases)}] {mark:<4} {row['searches']}s {row['seconds']:>5}s  {case.id}",
            flush=True,
        )
        if output:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()

    if output:
        output.close()

    print("\n" + summarize(rows))


if __name__ == "__main__":
    sys.exit(main())
