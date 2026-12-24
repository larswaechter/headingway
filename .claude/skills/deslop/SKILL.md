---
name: deslop
description: Remove AI-generated slop from headingway's recent code changes, such as needless comments, checks, helpers and options, without changing behaviour. Use when the user asks to deslop or clean up recent changes. For the public docs use docs-review, for a full review use review-since.
---

Clean up the Python code in `src/`, `tests/`, `benchmarks/` and `examples/` that recent changes added or edited. Leave older code alone, but mention what you notice.

## 1. Find the changes

We work directly on `main`, so compare with what is pushed, plus uncommitted and new files:

```sh
git diff --merge-base origin/main
git ls-files --others --exclude-standard
```

If the user names a commit, use it instead of `origin/main`. If there are no changes, ask which commit to start from.

## 2. Look for

- **Comments** that repeat the code or tell the story of the change. Keep those that say why.
- **Docstrings** that only repeat the name, or are longer than those around them. Public ones feed the API reference: keep every parameter, default and limit.
- **Checks and `try` blocks** for cases that cannot happen.
- **`Any`, `cast` and `# type: ignore`** that only silence `mypy --strict`.
- **Speculative code:** options nobody asked for, helpers used once, wrappers that only pass a call on.
- **Deep nesting** that early returns would flatten.
- **Tests** that repeat another test or check a mock instead of behaviour.
- **Missing empty lines** between the steps of longer functions: after a block (`if`, `for`, `with`, `try`) and before a comment that starts a new step. Keep short functions, checks in a row and lines that belong together without them.
- **Style** that differs from the rest of the file.

## 3. Keep

These look like slop but are deliberate:

- Checks on what the model or a file sends. `execute()` never raises because of the model's arguments.
- Broad `except Exception` around the app's own code, such as search hooks, and in the MCP server, which must keep running.
- Imports of optional extras inside functions, with their `ImportError` message.
- Parallel sync and async methods (`search` / `asearch`).
- Anything `.claude/DESIGN.md` gives a reason for. Search it before removing something odd.

## 4. Edit and check

- Behaviour and the public API stay the same. Report a bug instead of fixing it along the way.
- Make small edits, no rewrites. If nothing needs cleaning, say so.
- Then run the checks:

```sh
source .venv/bin/activate
env -u OPENAI_API_KEY pytest -q
ruff check . && ruff format --check . && mypy
```

Don't commit. Tell the user in one to three sentences what you removed, whether the checks passed, and what you left for them to decide.
