# headingway

Agentic RAG over markdown files, as a Python library for developers building chatbots. `.claude/DESIGN.md` holds the design decisions and their reasons, `docs/` describes how things work: read the relevant section before changing behaviour, and update it when a decision changes. Don't repeat the docs in `.claude/DESIGN.md`.

## Commands

```sh
source .venv/bin/activate
pip install -e . --group dev        # add --group examples for the Ollama example
pytest
ruff check . && ruff format --check . && mypy
```

CI runs the tests and ruff on Python 3.10 to 3.14 (Windows and macOS: 3.13) and mypy on 3.13, so don't use syntax newer than 3.10.

## Benchmarks

- `benchmarks/questions.py benchmarks/kalvesta` and `benchmarks/needle.py` measure retrieval. Vector and hybrid runs need a local Ollama with `bge-m3` (`--embedder bge-m3`).
- Tune settings with `--split dev`; run `--split test` once to confirm, never to choose.
- Record results that drive a decision in `.claude/DESIGN.md`.
- Ask before any run that costs money (OpenAI, TypeSafe, Claude), with an estimate of price and time.
- Put the date and commit directly below each published table; the home page and `README.md` link to the benchmarks page instead. See `.claude/skills/benchmark/SKILL.md`.

## Docs

- The public docs are `README.md`, `CONTRIBUTING.md` and `docs/`. Follow the writing rules in `.claude/skills/docs-review/SKILL.md`.
- Never mention `.claude/DESIGN.md` or name a personal computer there.
- When a setting or default changes, update its guide, `docs/guides/tuning.md` and `.claude/DESIGN.md`.
- A new page needs a line in both the nav and the `llmstxt` section of `zensical.toml`.
- The demo app [marko](https://github.com/larswaechter/marko) is its own repository and installs a fixed headingway version from PyPI. After a release it should get, update the version in its `requirements.txt`. The screenshots in `docs/assets/marko-*.png` come from there.

## Releases

- Work on `main` and keep it releasable. Larger or risky changes go into a short branch and a pull request.
- Fixes only: 0.1.1. New features, or anything renamed: 0.2.0.
- The docs site follows `main`, users have the last release: mark what they can't install yet with "New in 0.2".
- To release, set `__version__`, turn "Unreleased" in `CHANGELOG.md` into the version and date, commit, and push the tag `v0.2.0`. Test larger releases with `v0.2.0rc1` first, which goes to TestPyPI.
- The user approves the upload to PyPI on GitHub. Never push a tag without a yes; a version number can't be used twice.
- Urgent fix while `main` has unfinished work: branch from the last tag, release from there, and bring the fix into `main`.

## Rules

- Never download models (`ollama pull`, Hugging Face): ask the user to run it.
- Commit or push only when asked. "Commit" does not include pushing.
- Stage only the files you changed; never `git add -A` or `git add .`.
- Add changes that users notice to `CHANGELOG.md`, under "Unreleased": renamed or changed functions, settings and defaults first, then new features and fixes.
- No new runtime dependencies without discussing them first. Optional extras (`local`, `fast`) are the place for heavy ones.
- Separate the steps of longer functions with empty lines: after a block (`if`, `for`, `with`, `try`) and before a comment that starts a new step. Keep short functions, checks in a row and lines that belong together without them.
- API conventions: async methods have an `a` prefix (`search` / `asearch`), settings are keyword arguments, `Index` and `Assistant` stay separate.

# Karpathy Guidelines

Behavioral guidelines to reduce common LLM coding mistakes, derived from [Andrej Karpathy's observations](https://x.com/karpathy/status/2015883857489522876) on LLM coding pitfalls.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:

- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:

```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.
