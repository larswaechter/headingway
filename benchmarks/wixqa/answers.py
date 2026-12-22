"""Classic RAG against the agent on WixQA: who answers real support questions better?

The same model answers each question in up to three ways:

- rag: one search with ``index.context()`` and its defaults, one model call
- rag-large: the same with up to 20 results and 12,000 tokens
- agent: marksift's tools and ``DEFAULT_INSTRUCTIONS``

A model then checks each answer against the reference answer by Wix's experts and the articles
it is based on. It is not told which way an answer was made. "cited" is the share of answers
that cite an article WixQA names; other articles may answer a question too. Paid: every
question needs several calls.

    python benchmarks/wixqa/fetch.py
    python benchmarks/wixqa/answers.py --count 100 --embedder bge-m3 --index wixqa.sqlite \\
        --model gpt-5.6-luna --workers 4 --output runs/wixqa.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import mean, median

from openai import OpenAI

from marksift import DEFAULT_INSTRUCTIONS, Index, OpenAICompatibleEmbedder

HERE = Path(__file__).parent
WAYS = ("rag", "rag-large", "agent")
VERDICTS = ("correct", "partly", "wrong", "declined")
CITATION = re.compile(r"\[[^\[\]]*\.md[^\[\]]*\]")
DOCUMENT = re.compile(r"[\w./-]+\.md")

RAG_INSTRUCTIONS = "You answer questions using the documentation."
JUDGE = """\
You check answers of a support assistant for Wix, a website builder. You get the reference \
answer, which an expert wrote, and the help articles it is based on.
- correct: a user who follows the answer solves the problem. Other wording, extra details and \
missing side notes or obvious steps are fine. So is a different solution that the articles give.
- partly: helps, but misses something without which the problem may stay unsolved.
- wrong: contradicts the reference or the articles, or does not address the problem.
- declined: says that the documentation does not contain the answer, and gives none.
Length does not matter: a short answer with the needed information is correct. Give a short \
reason first, then the verdict."""
SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "verdict": {"type": "string", "enum": list(VERDICTS)},
    },
    "required": ["reason", "verdict"],
    "additionalProperties": False,
}


class Usage(Counter):
    def add(self, usage) -> None:
        self["input"] += usage.input_tokens
        self["cached"] += usage.input_tokens_details.cached_tokens
        self["output"] += usage.output_tokens


def rag(client: OpenAI, model: str, index: Index, question: str, usage: Usage, **options) -> dict:
    context = index.context(question, **options)
    response = client.responses.create(
        model=model,
        instructions=RAG_INSTRUCTIONS,
        input=f"{context.text}\n\nQuestion: {question}",
    )
    usage.add(response.usage)
    seen = {ref.partition("#")[0] for ref in context.refs}
    return {"answer": response.output_text, "seen": seen, "searches": 1, "calls": 1}


def agent(
    client: OpenAI, model: str, index: Index, question: str, usage: Usage, max_steps: int = 8
) -> dict:
    session = index.session(max_searches=5)
    tools = session.openai_responses_tools()
    items: list = [{"role": "user", "content": question}]
    seen: set[str] = set()
    answer = ""
    for step in range(1, max_steps + 1):
        response = client.responses.create(
            model=model,
            instructions=DEFAULT_INSTRUCTIONS,
            input=items,
            **({} if step == max_steps else {"tools": tools}),
        )
        usage.add(response.usage)
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            answer = response.output_text
            break
        items += response.output
        for call in calls:
            content = session.execute(call.name, call.arguments).content
            if call.name != "outline":  # an outline shows titles, not text
                seen.update(re.findall(r'<(?:source|document) ref="([^"#]+)', content))
            items.append(
                {"type": "function_call_output", "call_id": call.call_id, "output": content}
            )
    return {"answer": answer, "seen": seen, "searches": session.searches, "calls": step}


def judge(client: OpenAI, model: str, question: dict, answer: str, usage: Usage) -> dict:
    articles = "\n\n".join(
        (HERE / "docs" / name).read_text(encoding="utf-8")[:20_000] for name in question["articles"]
    )
    response = client.responses.create(
        model=model,
        instructions=JUDGE,
        input=f"<question>\n{question['question']}\n</question>\n\n"
        f"<reference>\n{question['answer']}\n</reference>\n\n"
        f"<articles>\n{articles}\n</articles>\n\n"
        f"<answer>\n{CITATION.sub('', answer).strip() or '(empty)'}\n</answer>",
        text={
            "format": {"type": "json_schema", "name": "verdict", "schema": SCHEMA, "strict": True}
        },
    )
    usage.add(response.usage)
    return json.loads(response.output_text)


def run(client: OpenAI, args: argparse.Namespace, index: Index, question: dict, way: str) -> dict:
    usage, judge_usage = Usage(), Usage()
    start = time.perf_counter()
    if way == "agent":
        result = agent(client, args.model, index, question["question"], usage)
    else:
        options = {"limit": 20, "max_tokens": 12_000} if way == "rag-large" else {}
        result = rag(client, args.model, index, question["question"], usage, **options)
    seconds = time.perf_counter() - start
    cited = {
        name for group in CITATION.findall(result["answer"]) for name in DOCUMENT.findall(group)
    }
    articles = set(question["articles"])
    return {
        "id": question["id"],
        "way": way,
        "source": question["source"],
        "question": question["question"],
        "reference": question["answer"],
        "articles": question["articles"],
        **result,
        **judge(client, args.judge or args.model, question, result["answer"], judge_usage),
        "seen": sorted(result["seen"]),
        "found": bool(articles & result["seen"]),
        "cited": bool(articles & cited),
        "seconds": round(seconds, 1),
        "usage": dict(usage),
        "judge_usage": dict(judge_usage),
    }


def interval(differences: list[int], samples: int = 10_000) -> tuple[float, float]:
    """95% bootstrap interval of the mean."""
    rng = random.Random(0)
    n = len(differences)
    means = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(samples))
    return means[int(samples * 0.025)], means[int(samples * 0.975)]


def summarize(rows: list[dict]) -> str:
    lines = [
        f"{'':<10}{'n':>4}"
        + "".join(f"{v:>10}" for v in VERDICTS)
        + f"{'found':>8}{'cited':>8}{'searches':>10}{'calls':>7}{'input':>9}{'cached':>8}"
        + f"{'output':>8}{'median s':>10}"
    ]
    for way in dict.fromkeys(r["way"] for r in rows):
        group = [r for r in rows if r["way"] == way]
        verdicts = Counter(r["verdict"] for r in group)
        lines.append(
            f"{way:<10}{len(group):>4}"
            + "".join(f"{verdicts[v] / len(group):>10.2f}" for v in VERDICTS)
            + f"{mean(r['found'] for r in group):>8.2f}{mean(r['cited'] for r in group):>8.2f}"
            + f"{mean(r['searches'] for r in group):>10.1f}{mean(r['calls'] for r in group):>7.1f}"
            + "".join(
                f"{mean(r['usage'][k] for r in group):>{w}.0f}"
                for k, w in (("input", 9), ("cached", 8), ("output", 8))
            )
            + f"{median(r['seconds'] for r in group):>10.1f}"
        )
    correct: dict[str, dict[str, bool]] = {}
    for row in rows:
        correct.setdefault(row["way"], {})[row["id"]] = row["verdict"] == "correct"
    for a, b in combinations(reversed(correct), 2):
        differences = [correct[a][i] - correct[b][i] for i in correct[a]]
        low, high = interval(differences)
        lines.append(f"correct, {a} minus {b}: {mean(differences):+.2f} [{low:+.2f}, {high:+.2f}]")
    total = Counter()
    for row in rows:
        total.update(row["usage"])
        total.update({f"judge {k}": v for k, v in row["judge_usage"].items()})
    lines.append("tokens in total: " + ", ".join(f"{k} {v:,}" for k, v in total.items()))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--count", type=int, default=100, help="questions, picked at random")
    parser.add_argument("--start", type=int, default=0, help="skip this many of the shuffled ones")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--ways", nargs="+", choices=WAYS, default=list(WAYS))
    parser.add_argument("--model", default="gpt-5.6-luna")
    parser.add_argument("--judge", metavar="MODEL", help="default: the same as --model")
    parser.add_argument("--embedder", metavar="MODEL", help="e.g. bge-m3 in Ollama")
    parser.add_argument("--embedder-url", default="http://localhost:11434/v1", metavar="URL")
    parser.add_argument("--index", metavar="FILE", help="cache the index in a SQLite file")
    parser.add_argument("--workers", type=int, default=1, help="questions at the same time")
    parser.add_argument("--output", type=Path, help="write one JSON line per answer")
    args = parser.parse_args()

    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    questions = [{"id": f"w{i}", **q} for i, q in enumerate(questions)]
    random.Random(args.seed).shuffle(questions)
    questions = questions[args.start : args.start + args.count]
    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.embedder_url)
        if args.embedder
        else None
    )
    index = Index(HERE / "docs", embedder=embedder, index_path=args.index)
    index.refresh()
    client = OpenAI(max_retries=5)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text("")
    rows = []
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [(q, way) for q in questions for way in args.ways]
        for n, row in enumerate(pool.map(lambda job: run(client, args, index, *job), jobs), 1):
            rows.append(row)
            print(
                f"[{n}/{len(jobs)}] {row['id']:<5}{row['way']:<10}{row['verdict']:<9}"
                f"{row['seconds']:>5} s",
                flush=True,
            )
            if args.output:
                with args.output.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("\n" + summarize(rows))


if __name__ == "__main__":
    main()
