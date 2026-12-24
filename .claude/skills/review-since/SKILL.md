---
name: review-since
description: Find real bugs in the changes since a fixed point (commit, branch, tag, or merge-base), such as crashes, wrong results, regressions, data loss, leaks past filters, and docs that promise something the code does not do. Two parallel sub-agents look for them, and each finding is reproduced before it is reported. No style, naming, structure or far-fetched edge cases. Use when the user wants to review a branch, a PR, work-in-progress changes, or asks to "review since X".
---

Find real bugs in the changes since a fixed point the user supplies. "No bugs found" is a good result: never fill the report with smaller things.

This is a review: report first, and change files only after the user agrees.

## What counts

Report a finding only if someone using headingway in a normal way would run into it:

- A crash, a hang or a wrong result
- Something that worked before the change and no longer does
- Lost or damaged data, or an index that no longer matches the docs
- A document shown to someone whose filters hide it, or a key sent to the wrong server
- Needless cost, such as embedding everything again
- Docs, help or error messages that are wrong, so that following them fails
- A decision in `.claude/DESIGN.md` that the code now breaks, if users notice it

**Rare cases count only when the damage is serious:** lost data, leaked documents or keys, or a server that stops for everyone.

## What does not count

- Style, naming, structure, duplicated code, comments, the size of a commit. `deslop` and `thermo-nuclear-code-quality-review` are for those.
- Missing tests, docs or options, unless something is broken without them
- Input nobody would write, such as a score with hundreds of digits in a log file that headingway writes itself
- Unusual ways to run it, such as a closed stdout
- "Could be a problem if ..." without a way to trigger it
- Bugs that are older than the change. Mention a serious one in one line.
- What ruff, mypy and pytest already report

## Process

### 1. Pin the fixed point

Whatever the user said is the fixed point (a commit, branch, tag, `HEAD~5`, etc.). If they didn't name one, ask.

The diff is `git diff --merge-base <fixed-point>` plus the untracked files (`git ls-files --others --exclude-standard`), without the user's private `reports/` and `research_notes/`. List the commits with `git log <fixed-point>..HEAD --oneline`.

Check that the fixed point resolves (`git rev-parse <fixed-point>`) and that the diff is not empty before starting any sub-agent.

### 2. Start two sub-agents in parallel

Issue both calls together, each with a fresh context. Give both the diff commands, the commit list, and the sections "What counts" and "What does not count" in full, because they can't see this file.

- **Code:** "Look for bugs in the changed code. Read the callers and what the code calls, not only the diff. Compare with the old version: what worked before and doesn't now?"
- **Promises:** "Compare the changed behaviour with what `docs/`, `README.md`, the command's help and `.claude/DESIGN.md` say. If the commits name an issue or the user named a spec, compare with that too. Report where following the text fails or gives another result. Quote the text."

Add for both: "Reproduce each finding with a short script or command in a temporary folder outside the repository, and return it with its output. Leave out what you can't reproduce, unless the damage would be serious; then say that it is not confirmed. Don't change the repository, call paid APIs or download models. An empty report is fine."

### 3. Check the findings

- Run each reproduction yourself, on the old version too if it should be a regression.
- Ask of each: who runs into this, and doing what? Without a plausible answer, drop it.
- Search `.claude/DESIGN.md` for a reason. Deliberate behaviour is not a bug.
- Merge findings with the same cause.

### 4. Report

List the bugs, worst first. For each:

- what goes wrong, and for whom
- the place as `file:line`
- how to reproduce it, with the output
- the smallest fix. If handling the case costs more than it is worth, say so.

Mark clearly what is not confirmed. If there are no bugs, say that in one sentence, with what was checked. Say in one line how many findings you dropped as too rare or not real, without listing them.

End by asking whether to fix them.
