---
name: docs-review
description: Review headingway's public docs (README.md, CONTRIBUTING.md, docs/ and the example READMEs) for correctness, clear headings, developer-friendly wording and the project's writing rules. Use when the user wants the docs checked or improved, asks whether a heading or section works, or after a feature changed.
---

Review the docs as a developer who sees headingway for the first time. The user may name pages or a commit; otherwise review everything in `README.md`, `CONTRIBUTING.md`, `docs/` and `examples/*/README.md`.

This is a review: report first, and change files only after the user agrees.

## 1. Read

Read the pages in full, with `zensical.toml` for the navigation, and list all headings:

```sh
for f in README.md CONTRIBUTING.md docs/*.md docs/guides/*.md docs/reference/*.md; do echo "== $f"; awk '/^ *```/{c=!c} !c && /^#+ /' "$f"; done
```

## 2. Check that it is true

The most useful findings are wrong statements, not style.

- **Against the code:** options, defaults, names, error messages and what falls back to what.
- **`DEFAULT_INSTRUCTIONS`:** the text under "System prompt" in `docs/guides/model-loop.md` must be the same as in `src/headingway/tools.py`, apart from line breaks.
- **Run the examples,** also as a reader would copy them: is every variable defined on the page, or does the text say where it comes from? Use `benchmarks/kalvesta/docs` and stand-ins for embedders and models. Paid calls need the user's yes; never download a model.
- **Against each other:** the same fact on two pages, and advice that contradicts our benchmarks.
- **Coverage:** features, parameters and limits that no page mentions, and results that speak against our advice but are only on the benchmarks page.

## 3. Check headings

A heading must make sense alone, in the sidebar and in search results.

- **Concepts are nouns:** "Hybrid scoring", not "How hybrid scores".
- **Tasks start with a verb:** "Refresh the index", not "Refreshing".
- **Questions only in the FAQ and on the home page.** Troubleshooting may use symptoms: "Search finds nothing".
- Use the word a developer would search for: "Prompt injection", not "Instructions hidden in documents".
- Short, without repeating the page title or the headings below it. One name per concept on all pages.
- Say of what: "Custom embedders", not "Your own"; "Startup, refresh and limits", not "How it behaves".
- The sidebar shows the first heading of each page.

## 4. Check the writing

- Simple, short sentences. The first one of a section says what the reader gets; details and exceptions follow.
- One place explains a thing, the others link to it. Break dense paragraphs into bullets, and bullets into fewer bullets.
- Show the common case first. A first example must not depend on the reader's docs having a certain field.
- Say plainly what does not work, what was not tested and what a number does not show.

## 5. Project rules

- headingway is a library for companies building apps, not a framework. "It works with the model and loop you already have."
- Not in the intros: "so you don't have to build your own RAG" and "needs no vector database".
- Never mention `.claude/DESIGN.md` in public docs.
- Never name a personal computer. Times depend on the hardware.
- Publish our own numbers. For decision models such as Jev, cite no other studies. The comparison with LlamaIndex and LangChain stays in `.claude/DESIGN.md`.
- Recommend weighted score fusion, the default; RRF is an option.
- Preloading buys speed and lower cost, not better answers.
- Rerankers and settings can help; the advice is to measure them on one's own docs.
- Don't add emojis or new sections to the README without asking.

## 6. Report

Start with what matters most:

1. **Wrong or misleading,** with file and line, and how you checked it
2. **Missing**
3. **Headings,** as a table: page, now, better
4. **Wording,** only where a reader would stumble

Say what is good and can stay. Give your own recommendation instead of a list of options, and end by asking whether to make the changes.

## 7. After the user agrees

Renaming a heading changes its link. Update links in `docs/`, `README.md`, `examples/`, `benchmarks/` and `.claude/DESIGN.md`, then check them all:

```sh
.venv/bin/zensical build --clean --strict
.venv/bin/python .claude/skills/docs-review/check_links.py
```

If the build fails while the user runs `zensical serve`, try once more: they share a cache. Leave their server alone. Then run the other checks from `.claude/CLAUDE.md` (ruff also formats code in the docs), show the result and ask before committing.
