---
name: benchmark
description: Rerun headingway's benchmarks, compare the results with the published numbers and update every place that shows them. Use when the user wants to run, repeat or update a benchmark, asks whether published numbers are outdated, or after a change to chunking, search, reranking, the tools or the instructions.
---

Rerun a benchmark and keep the published numbers right. The user may name one ("reranking", "agents"); otherwise find out which are outdated and ask which to run.

`benchmarks/README.md` explains the scripts, metrics and question sets. In `docs/benchmarks.md`, a line below each table names the date and the commit the results belong to (`grep -rn "easured on" docs`, which also finds the table in `docs/guides/tuning.md`).

## 1. Find what is outdated

For each of these commits, look for later changes that can move the result:

```sh
git log --oneline <commit>..HEAD -- src/headingway benchmarks ':!benchmarks/**/README.md'
```

A commit alone proves nothing: read what it changed. Tools and instructions matter only for agent runs, chunking and search for everything. Report which results are outdated, probably fine or current, and why.

## 2. Agree on the run

Free, local runs with models that are already installed can start once the user asked for them. Get a yes first, with an estimate, for:

- **Paid APIs** (OpenAI, a hosted reranker): tokens and price. One approval covers one run.
- **Claude Code** (`claude_code.py`): it counts towards the user's plan limits. If `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set, it may be billed there instead, so say so.
- **Long local runs** (reranker, local chat models): the time, and that they keep the computer busy.

Never download a model: ask the user to run `ollama pull` or the Hugging Face download. Never print API keys. Remove keys a run does not need: `env -u OPENAI_API_KEY ...`.

## 3. Run

| Result | Command |
|---|---|
| Retrieval, embedders | `python benchmarks/questions.py benchmarks/<set> --embedder bge-m3 --index FILE --by wording` (Kalvesta: `--by kind`) |
| OpenAI embedders | the same with `--embedder text-embedding-3-small --embedder-url https://api.openai.com/v1` (the script takes no `openai` shortcut) |
| Reranking | add `--reranker BAAI/bge-reranker-v2-m3 --split test`, with `HF_HUB_OFFLINE=1` |
| Fusion | add `--fusion rrf` |
| Needle test | `python benchmarks/needle.py --sizes 100 --embedder bge-m3` |
| Real support questions | `python benchmarks/wixqa/evaluate.py --embedder bge-m3 --index FILE` |
| Agentic vs. classic RAG | `python benchmarks/wixqa/answers.py --count 100 --workers 4 --embedder text-embedding-3-small --embedder-url https://api.openai.com/v1 --index FILE --output FILE` (paid, about $0.45) |
| Speed and memory | `python benchmarks/speed.py <docs folders>`, with nothing else running; `--dimensions 1024` for the memory of vectors |
| Agents | `python benchmarks/agent.py benchmarks/kalvesta --embedder bge-m3 --output FILE`, `python benchmarks/claude_code.py benchmarks/kalvesta --embedder bge-m3 --index FILE --output FILE` |

Sets are `kalvesta`, `fastapi` and `turing-way`; the last two and WixQA need their fetch script first. Decision models, follow-up questions and the unanswerable questions were measured with one-off scripts that are not in the repository.

- Try agent runs with `--only <id>` first. Run long ones in the background, and nothing else heavy next to a run whose time is reported.
- Keep index files and output outside the repository, and work on a copy of a cached index: a refresh changes it.
- **Tune on `--split dev`. Run `--split test` once to confirm, never to choose.** Repeating a published test run without changing settings is fine.
- Note the commit (`git rev-parse HEAD`) and whether `git status` is clean before starting. Results from uncommitted code belong to no commit.
- For agents, read the answers to the unanswerable questions and every miss. The score does not cover them.

## 4. Compare

Show old and new side by side, recall@5 / MRR with two decimals. Then say what it means:

- One question is about 0.01 on a set of 91. Don't call a small difference better or worse without a bootstrap interval over the questions.
- If a number got worse, say so and look for the cause before publishing it. Never leave out a result because it looks bad.
- Only compare like with like: WixQA is scored by article, the others by evidence text.
- Check whether the advice still follows from the numbers, not only the tables.

## 5. Update

Search for the old numbers, because they appear in several files:

```sh
grep -rnF "0.90 / 0.77" README.md .claude/DESIGN.md docs benchmarks --include='*.md'
```

Tables: `docs/benchmarks.md`, `README.md` and `docs/index.md` (recall only), `docs/guides/search.md` (fusion), `docs/guides/tuning.md`, `docs/guides/evaluation.md` (sample output), and the README of each question set. The needle test and the agents table are only in `.claude/DESIGN.md`. Text: `docs/guides/context.md`, `docs/guides/reranking.md`, `docs/guides/model-loop.md`, `docs/guides/evaluation.md`, `docs/limits.md`.

- Update a table completely or not at all. If part of it was not rerun, say so next to it.
- Leave numbers in `.claude/DESIGN.md` that describe an earlier decision, and add the new ones with a date.
- Check ranges in the text ("up by 0.04 to 0.20") and which value is bold.
- Update the date and commit below a table **only for results that were rerun**, with the commit the code ran on. If only part of a table was rerun, name both. The home page and `README.md` link to the benchmarks page instead.
- Times depend on the hardware. Say that, and never name a personal computer.

Run the checks from `.claude/CLAUDE.md`, `mypy` and `zensical build --clean --strict`. Show the user the new tables and ask before committing. Pushing publishes the numbers.
