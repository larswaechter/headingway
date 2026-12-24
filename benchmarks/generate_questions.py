"""Generate a question set from any markdown folder with a language model.

Follows the method of the Hugging Face RAG evaluation cookbook: a model writes one
question per sampled chunk, then a critic rates every question for groundedness,
relevance and whether it stands on its own, and only questions rated 4 or 5 on all three
are kept. Two changes make the set usable without a judge model:

- The generator copies the answer's evidence word for word from the chunk, and the
  script checks that it is really there. Search results are later scored by whether
  they contain it, exactly like the hand-written Kalvesta questions.
- Each question records how many of its words appear in the chunk (``overlap``), so
  results can be split into questions worded like the docs and paraphrases.

Half of the chunks are sampled from later parts of sections that were split into
several chunks, where the heading of the section is far away from the answer.

    python benchmarks/generate_questions.py path/to/docs --out runs/questions.yaml -n 150
    python benchmarks/questions.py runs/corpus --split all   # docs/ + questions.yaml

Uses an OpenAI-compatible chat server (Ollama by default), or Claude Code with
``--backend claude-code`` (no API key; counts towards your plan's usage limits). Every
rejected candidate is written to ``--rejected`` with its reason, so the filter can be
checked by hand.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from openai import OpenAI

from headingway import Chunk, FolderSource, Index
from headingway.evaluation.metrics import contains_evidence
from headingway.sources import DEFAULT_EXCLUDE

GENERATE = """\
Below is a passage from the documentation of {project}, from the file {document}, \
section "{heading}".

<passage>
{text}
</passage>

Write one question a user of {project} might ask, which this passage answers with a \
specific fact.
- Ask like a real user would, in your own words. Do not copy phrases from the passage.
- The question must make sense on its own: never refer to "the passage", "the text" or \
"this section".
- Then copy the evidence: the shortest exact quote from the passage, word for word, that \
contains the answer (at most 25 words, from one sentence, list item or table row).

Reply with JSON only: {{"question": "...", "answer": "...", "evidence": "..."}}"""

CRITIQUE = """\
Rate a question written for testing a documentation search of {project}.

<passage>
{text}
</passage>

Question: {question}
Answer: {answer}

Rate from 1 to 5, giving a short reason first for each:
- grounded: can the question be answered clearly and unambiguously from the passage? \
(1 = not at all, 5 = completely)
- relevant: would a real user of {project} plausibly ask this? (1 = never, 5 = very likely)
- standalone: does the question make sense to someone who has not seen the passage? \
Questions that mention "the passage", "the text" or "this section" get 1. \
(1 = needs the passage, 5 = fully clear on its own)

Reply with JSON only: {{"grounded_reason": "...", "grounded": 0, "relevant_reason": "...", \
"relevant": 0, "standalone_reason": "...", "standalone": 0}}"""

WORD = re.compile(r"[a-z0-9_]{4,}")
INCLUDE = re.compile(r"\{\*.*?\*\}|\{!.*?!\}")  # mkdocs include macros, as in FastAPI's docs


def eligible(chunk: Chunk, min_tokens: int) -> bool:
    """Chunks with enough prose to ask about: not macros, not almost only code."""
    text = INCLUDE.sub("", chunk.text)
    prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    return chunk.token_count >= min_tokens and len(WORD.findall(prose.lower())) >= 25


def sample(index: Index, n: int, seed: int, min_tokens: int) -> list[tuple[Chunk, int, int]]:
    """Chunks with their part number and count; half from later parts of split sections."""
    by_section: dict[str, list[Chunk]] = defaultdict(list)
    for chunk in index.chunks():
        by_section[chunk.section_id].append(chunk)

    later, single = [], []
    for chunks in by_section.values():
        for part, chunk in enumerate(chunks, start=1):
            if not eligible(chunk, min_tokens):
                continue
            item = (chunk, part, len(chunks))
            if part > 1:
                later.append(item)
            elif len(chunks) == 1:
                single.append(item)

    rng = random.Random(seed)
    picked = rng.sample(later, min(n // 2, len(later)))
    picked += rng.sample(single, min(n - len(picked), len(single)))
    rng.shuffle(picked)
    return picked


class OpenAIChat:
    """A chat model behind an OpenAI-compatible server, such as Ollama."""

    def __init__(self, model: str, base_url: str) -> None:
        self.model, self.name = model, model
        self.openai = "api.openai.com" in base_url  # else a local server such as Ollama
        self.client = OpenAI(base_url=base_url, api_key=None if self.openai else "ollama")

    def ask(self, prompt: str, temperature: float) -> dict:
        if self.model.startswith("qwen3"):
            prompt += " /no_think"  # qwen3 thinks by default, which only slows this down

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            # OpenAI's reasoning models accept only their default temperature
            **({} if self.openai else {"temperature": temperature}),
            response_format={"type": "json_object"},
        )
        return parse_json(response.choices[0].message.content or "")


class ClaudeCode:
    """Claude Code in headless mode (``claude -p``), on the user's own login.

    Built-in tools and MCP servers are switched off and a short system prompt replaces
    the default one, so each call is a plain question and answer.
    """

    SYSTEM = "You write and rate test questions for documentation search. Reply with JSON only."

    def __init__(self, model: str, command: str, timeout: int) -> None:
        if shutil.which(command) is None:
            raise SystemExit(f"{command!r} not found; pass --claude with its path")
        self.model, self.command, self.timeout = model, command, timeout
        self.name = f"Claude Code ({model})"
        self.workdir = tempfile.mkdtemp(prefix="headingway-gen-")  # no project CLAUDE.md
        self.cost = 0.0
        self._lock = threading.Lock()  # calls run in parallel threads

    def ask(self, prompt: str, temperature: float) -> dict:  # noqa: ARG002 - not supported
        process = subprocess.run(
            [
                self.command,
                "-p",
                prompt,
                "--model",
                self.model,
                "--system-prompt",
                self.SYSTEM,
                "--tools",
                "",
                "--strict-mcp-config",
                "--no-session-persistence",
                "--output-format",
                "json",
            ],
            cwd=self.workdir,
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )
        result = json.loads(process.stdout or "{}")
        if result.get("is_error") or "result" not in result:
            raise ValueError(f"claude failed: {(process.stderr or process.stdout)[-300:]}")

        with self._lock:
            self.cost += result.get("total_cost_usd") or 0.0

        return parse_json(result["result"])


def parse_json(text: str) -> dict:
    """The JSON object in a reply, also when wrapped in thinking tags or a code fence."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match is None:
        raise ValueError("no JSON object in the reply")
    value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("the reply is not a JSON object")
    return value


def overlap(question: str, text: str) -> float:
    """Share of the question's content words that also appear in the chunk."""
    words = set(WORD.findall(question.lower()))
    if not words:
        return 0.0
    return len(words & set(WORD.findall(text.lower()))) / len(words)


def make_question(chat, critic, args, n: int, chunk: Chunk, part: int, parts: int) -> dict:
    """One candidate: generate, check the evidence, critique. Sets ``reason`` if rejected."""
    heading = " > ".join(chunk.heading_path) or chunk.document
    text = INCLUDE.sub("", chunk.text)
    record: dict = {"n": n, "source": chunk.id, "part": f"{part}/{parts}", "reason": ""}
    try:
        generated = chat.ask(
            GENERATE.format(
                project=args.project, document=chunk.document, heading=heading, text=text
            ),
            temperature=0.7,
        )
        question = str(generated.get("question", "")).strip()
        answer = str(generated.get("answer", "")).strip()
        evidence = str(generated.get("evidence", "")).strip()
        record.update(question=question, answer=answer, evidence=evidence)
        if not question or not evidence:
            record["reason"] = "incomplete"
        elif not contains_evidence(chunk.text, evidence):
            record["reason"] = "evidence not verbatim"
        elif len(evidence.split()) > 30:
            record["reason"] = "evidence too long"
        else:
            ratings = critic.ask(
                CRITIQUE.format(project=args.project, text=text, question=question, answer=answer),
                temperature=0,
            )
            scores = {k: int(ratings.get(k, 0)) for k in ("grounded", "relevant", "standalone")}
            record["ratings"] = scores
            low = [k for k, v in scores.items() if v < args.min_rating]
            if low:
                record["reason"] = "low " + "+".join(low)

            record["overlap"] = overlap(question, text)
    except (json.JSONDecodeError, ValueError, TypeError, subprocess.TimeoutExpired) as exc:
        record["reason"] = f"failed ({type(exc).__name__})"
        record["error"] = str(exc)[:300]

    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("docs", type=Path, help="markdown folder")
    parser.add_argument("--out", type=Path, required=True, help="questions YAML to write")
    parser.add_argument("--rejected", type=Path, help="JSON Lines of rejected candidates")
    parser.add_argument("-n", type=int, default=150, help="candidates to generate")
    parser.add_argument("--project", default="this project", help="name used in prompts")
    parser.add_argument("--exclude", action="append", default=[], metavar="PATTERN")
    parser.add_argument("--min-tokens", type=int, default=80)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--min-rating", type=int, default=4)
    parser.add_argument(
        "--backend",
        choices=["openai", "claude-code"],
        default="openai",
        help="openai: any OpenAI-compatible server (default Ollama); claude-code: claude -p",
    )
    parser.add_argument("--model", help="default: qwen3:8b, or sonnet with claude-code")
    parser.add_argument(
        "--critic-model",
        help="another model on the same server to rate the questions (default: the same model)",
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:11434/v1",
        help="https://api.openai.com/v1 uses OPENAI_API_KEY",
    )
    parser.add_argument("--claude", default="claude", help="path of the claude command")
    parser.add_argument("--workers", type=int, default=1, help="candidates in parallel")
    args = parser.parse_args()

    def connect(model: str | None) -> ClaudeCode | OpenAIChat:
        if args.backend == "claude-code":
            return ClaudeCode(model or "sonnet", args.claude, timeout=300)
        return OpenAIChat(model or "qwen3:8b", args.base_url)

    chat = connect(args.model)
    critic = connect(args.critic_model) if args.critic_model else chat
    models = chat.name if critic is chat else f"{chat.name}, rated by {critic.name}"
    exclude = [*DEFAULT_EXCLUDE, "_*", "**/_*", *args.exclude]  # "_" files are drafts
    index = Index(FolderSource(args.docs, exclude=exclude))
    candidates = sample(index, args.n, args.seed, args.min_tokens)
    print(f"{len(candidates)} chunks sampled from {index.info().chunks}, {models}", flush=True)

    for path in (args.out, args.rejected):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    # Every finished candidate is appended to a progress file, so a run that is stopped
    # continues where it left off when started again with the same arguments and models.
    progress = args.out.with_name(args.out.stem + ".progress.jsonl")
    expected = {n: chunk.id for n, (chunk, _, _) in enumerate(candidates, start=1)}
    records: list[dict] = []
    if progress.exists():
        for line in progress.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            same_chunk = expected.get(record.get("n")) == record.get("source")
            if same_chunk and record.get("models") == models:
                records.append(record)
        print(f"Resuming: {len(records)} candidates already done ({progress})", flush=True)

    finished = {r["n"] for r in records}
    started = time.perf_counter()
    with (
        ThreadPoolExecutor(max_workers=max(args.workers, 1)) as pool,
        progress.open("a", encoding="utf-8") as log,
    ):
        futures = [
            pool.submit(make_question, chat, critic, args, n, *item)
            for n, item in enumerate(candidates, start=1)
            if n not in finished
        ]
        for done, future in enumerate(as_completed(futures), start=len(finished) + 1):
            record = {**future.result(), "models": models}
            records.append(record)
            log.write(json.dumps(record, ensure_ascii=False) + "\n")
            log.flush()
            kept_so_far = sum(not r["reason"] for r in records)
            elapsed = time.perf_counter() - started
            print(
                f"[{done}/{len(candidates)}] {record['reason'] or 'keep':<28} "
                f"kept {kept_so_far}, {elapsed:.0f} s",
                flush=True,
            )

    records.sort(key=lambda r: r["n"])

    kept = [
        {
            "id": f"q{r['n']:03d}",
            "question": r["question"],
            "evidence": r["evidence"],
            "labels": {
                "kind": "split-part" if not r["part"].startswith("1/") else "single",
                "wording": "docs" if r["overlap"] >= 0.6 else "own",
                "source": r["source"],
                "part": r["part"],
            },
        }
        for r in records
        if not r["reason"]
    ]
    reasons = Counter(r["reason"] for r in records if r["reason"])
    if args.rejected:
        with args.rejected.open("w") as file:
            for r in records:
                if r["reason"]:
                    file.write(json.dumps(r, ensure_ascii=False) + "\n")

    header = (
        f"# Generated by benchmarks/generate_questions.py with {models}, seed {args.seed}, "
        f"from {args.docs.name}.\n# {len(kept)} of {len(candidates)} candidates kept; "
        f"rejected: {dict(reasons)}\n"
    )
    args.out.write_text(
        header + yaml.safe_dump(kept, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )
    print(f"\nKept {len(kept)} of {len(candidates)}. Rejected: {dict(reasons)}")
    if isinstance(chat, ClaudeCode):
        cost = sum(c.cost for c in {chat, critic})
        print(f"Reported cost: ${cost:.2f} (on a subscription this counts towards limits)")

    print(f"Wrote {args.out}; delete {progress.name} to generate from scratch")


if __name__ == "__main__":
    sys.exit(main())
