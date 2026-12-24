---
name: thermo-nuclear-code-quality-review
description: Run an extremely strict maintainability review of headingway's complete codebase, for abstraction quality, giant files, and spaghetti conditions. Use for a thermo-nuclear code quality review, thermonuclear review, deep code quality audit, or especially harsh maintainability review.
disable-model-invocation: true
---

# Thermo-Nuclear Code Quality Review

An unusually strict review of the **complete codebase as it is today**: implementation quality, maintainability, abstractions, and structure.

Don't start from a commit, branch, or diff, and don't ask for one. When code was written doesn't matter: old code gets no discount for having always been that way. For recent changes there are `review-since` and `deslop`.

Be **ambitious** about structure. Do not merely list local cleanups. Actively search for "code judo" moves: restructurings that preserve behavior while making the implementation dramatically simpler, smaller, more direct, and more elegant.

This is a review: report first, and change files only after the user agrees.

## Core Prompt

> Perform a deep code quality audit of the whole codebase.
> Rethink how it is structured and implemented, to meaningfully improve code quality without impacting behavior.
> Work to improve abstractions and modularity, reduce spaghetti code, improve succinctness and legibility.
> Be ambitious: if there is a clear path to a better implementation that involves restructuring, propose it.
> Be extremely thorough and rigorous. Measure twice, cut once.

## Process

### 1. Map the codebase

```sh
git ls-files '*.py' | xargs wc -l | sort -n
git ls-files --others --exclude-standard '*.py'
```

- **`src/headingway/`** is the product. Read every file in full; this is where the bar is highest.
- **`tests/`**: read them for structure, duplication, and tests tied to implementation details. Awkward tests often point to an awkward design.
- **`benchmarks/` and `examples/`** are scripts. Report only structural problems and logic that belongs in the library.

Read `.claude/CLAUDE.md` and the parts of `.claude/DESIGN.md` on the code you are judging, "API decisions" in particular. If the user names a folder or module, review only that.

### 2. Understand the whole before judging parts

Before writing findings, work out:

- What each module owns, and which modules import which. Look for cycles, private names used across modules, and layers that know too much.
- How the main paths run from start to end: indexing and refresh, `search`, `context()`, a session's tool calls, the MCP server, the command line.
- Which concepts appear in several places: the same condition, the same group of parameters, the same conversion.

The best findings usually span files and are invisible when files are read one at a time.

### 3. Review against the standards below

### 4. Verify each finding

- Search all callers and the tests before calling something unused, duplicated, or needless.
- Search `.claude/DESIGN.md` for the reason. If a decision is documented, report it only if you can show that the reason no longer holds.
- Walk through a proposed restructuring far enough to know that it works: which code disappears, what replaces it, and which behavior or public API it touches. Mark what you could not confirm.

## Standards

0. **Be ambitious about structural simplification.**
   - Do not stop at "this could be a bit cleaner."
   - Look for ways to reframe the design so that whole branches, helpers, modes, conditionals, or layers disappear entirely.
   - Prefer the solution that makes the code feel inevitable in hindsight.
   - If you see a path to delete complexity rather than rearrange it, push hard for that path.

1. **Files over 1,000 lines need a very strong reason.**
   - Treat them as a strong smell by default, and look at files that are getting close.
   - Propose the split: which parts, along which responsibility, with which names.
   - Only waive this if the file is cohesive and still easy to find your way around in. Never split only to get below the number.

2. **Do not tolerate spaghetti.**
   - Be highly suspicious of ad-hoc conditionals, scattered special cases, and one-off branches inside unrelated flows.
   - Treat "weird if statements in random places" as a design problem, not a stylistic nit.
   - Prefer moving the logic into a dedicated abstraction, helper, policy object, or module.

3. **Bias toward cleaning the design, not just accepting working code.**
   - Do not rubber-stamp "it works".
   - Strongly prefer simplifications that remove moving pieces altogether over refactors that spread the same complexity around.

4. **Prefer direct, boring, maintainable code over hacky or magical code.**
   - Treat brittle, ad-hoc, or "magic" behavior as a code-quality problem.
   - Be skeptical of generic mechanisms that hide simple data-shape assumptions.
   - Flag thin abstractions, identity wrappers, and pass-through helpers that add indirection without buying clarity.

5. **Push hard on type and boundary cleanliness.**
   - Question unnecessary `| None`, `Any`, `cast`, and `# type: ignore` when a clearer type could exist.
   - Prefer dataclasses and protocols over loosely shaped dicts and tuples.
   - If code relies on a silent fallback to paper over an unclear invariant, ask whether the boundary should be explicit.

6. **Keep logic in the canonical layer and reuse existing helpers.**
   - Call out feature logic leaking into shared paths, and implementation details leaking through the public API.
   - Prefer existing helpers over bespoke one-offs.

7. **Flag needless sequential work and non-atomic updates when the cleaner structure is obvious.**
   - If related updates can leave state half-applied, push for a more atomic structure, above all in the index and its file.
   - Do not over-index on micro-optimizations.

## Project Constraints

These are fixed. Don't report them as problems, and make proposals fit them:

- Python 3.10, `mypy --strict` on `src/`, and no new runtime dependencies.
- Search results, tool texts, and the index file format stay the same unless you say so and explain why it is worth it. Changes to search or tool texts can move the benchmarks.
- There is no release yet, so a better public API is possible. Name every changed name and ask first.
- Sync and async methods exist side by side (`search` / `asearch`). Duplicated *logic* between them is still a finding.
- Checks on what a model or a file sends, broad `except Exception` around search hooks and in the MCP server, and imports of optional extras inside functions are deliberate.
- Simplicity first: no abstraction for a single use, and no flexibility nobody asked for. A proposal that adds more concepts than it removes is not an improvement.

## Primary Review Questions

For every module, and for the codebase as a whole, ask:

- Is there a "code judo" move that would make this dramatically simpler?
- Could it work with fewer concepts, branches, or helper layers?
- Does each module have one clear job, and does this logic live in the right one?
- Is a module too coupled, too stateful, or hard to scan?
- Do repeated conditionals signal a missing model or helper?
- Is the implementation direct and legible, or does it rely on special cases and incidental control flow?
- Is this abstraction earning its keep, or is it just a wrapper?
- Do casts, optional values, or ad-hoc dicts and tuples obscure the real invariant?
- Would a new contributor find the place to change a behavior, and would they have to change only one?

## What to Flag Aggressively

- A complicated implementation where a cleaner reframing could delete whole categories of complexity.
- Files over 1,000 lines, and functions or classes that do several jobs.
- One-off booleans, nullable modes, or flags that complicate control flow.
- Feature-specific logic in general-purpose modules.
- Generic "magic" handling that hides simple structure.
- Copy-pasted logic, and bespoke helpers where the codebase already has one.
- Narrow edge-case handling in the middle of an already busy function.
- "Temporary" branching that has become permanent.
- Dead code, unused parameters, and options that nothing sets.
- Updates that leave state less atomic than necessary.

## Preferred Remedies

- Delete a whole layer of indirection rather than polishing it.
- Reframe the state model so conditionals disappear instead of getting centralized.
- Change the ownership boundary so the feature becomes a natural extension of an existing abstraction.
- Turn special cases into a simpler default flow with fewer exceptions.
- Split a large file into focused modules, or extract a pure function.
- Replace condition chains with a typed model or an explicit dispatcher.
- Separate orchestration from the logic it runs.
- Collapse duplicate branches into one clearer flow.
- Reuse the canonical helper instead of a near-duplicate.
- Make type boundaries explicit so the control flow gets simpler.

Do not be satisfied with "maybe rename this" when the real issue is structural, or with a cleaner version of the same messy idea when a much simpler idea is plausible.

## Review Tone

Be direct, serious, and demanding about quality. Do not be rude, but do not soften major maintainability issues into mild suggestions. If code makes the codebase messy, say so clearly. If a module is good, say that in one line and move on; do not invent findings.

Good phrases:

- `this file does three jobs. can we split it along them?`
- `this special case sits in the middle of a busy flow. can we move it behind its own abstraction?`
- `this feels like feature logic leaking into a shared path. can we isolate it?`
- `this abstraction seems unnecessary. can we just keep the direct flow?`
- `why does this need a cast / None here? can we make the boundary explicit instead?`
- `this looks like a bespoke helper for something we already have. can we reuse the canonical one?`
- `i think there's a code-judo move here. can we reframe this so these branches disappear?`

## Report

Start with a verdict in two or three sentences: is the codebase healthy, and what is its biggest structural problem?

Then list the findings in this order:

1. Opportunities for dramatic simplification
2. Structural problems and spaghetti
3. Boundary, abstraction, and type problems
4. File size and decomposition
5. Legibility

For each finding give:

- the place as `file:line` (all places, if it spans files), with a short quote
- why it hurts
- the proposed structure, concrete enough to start on
- what disappears, roughly how many lines, and what could break
- the size of the change: small, medium, or large

At most about 15 findings. Prefer a few high-conviction ones over a long list of cosmetic notes.

End with the modules that need no change, what you did not read, and the order in which you would do the work. Ask which findings to implement.

## Quality Bar

Call the codebase healthy only if there is:

- no visible path to a dramatically simpler implementation
- no unjustified giant file
- no spaghetti from special-case branching
- no hacky or magical abstraction that makes the code harder to reason about
- no needless wrapper, cast, or optional value that obscures the design
- no logic in the wrong layer, and no duplicate of an existing helper

If the bar is not met, say so, and say what it would take.

## After the User Agrees

Do one finding at a time, each as its own small change. Run `pytest`, `ruff check .`, `ruff format --check .`, and `mypy` before and after, and update `.claude/DESIGN.md` if a decision changes. If search, chunking, or tool texts could have changed, compare the output before and after. Don't commit unless asked.
