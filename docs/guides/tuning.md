# Tuning

The defaults are a good start, but the best settings depend on your docs, your users' questions and your models. This page lists what you can change, in the order we would try it.

**Measure before and after each change.** Write some [questions with the text that answers them](evaluation.md#write-questions), then change one setting at a time.

## Search settings

| Setting | What it does | Default | When to change it |
|---|---|---|---|
| `embedder` | Turns text into vectors, so search finds the same meaning in other words | none | Add one if you use keyword search only, or try [a better model](search.md#choose-an-embedding-model) |
| `top_k` | Number of results per search | 5 | 10 or 20, if the right section is often just missed. The model then reads more tokens |
| `search_mode` | Searches by words, by meaning or both | `hybrid` with an embedder, otherwise `keyword` | `vector` with a strong embedder |
| `keyword_weight` | How much exact words count in hybrid search | 0.3 | Lower if shared words push wrong sections up; higher if exact names and codes matter |
| `reranker` | A second model that sorts the best results again | none | [Add one](reranking.md) if the right section is found but ranked too low. Every search gets slower |
| `rerank_candidates` | Number of results the reranker reads | 20 | More if the right section is not among them, fewer for speed |
| `chunk_size` | Most tokens per chunk; longer sections are split | 500 | Smaller for single facts in long sections, larger to keep long sections in one piece |

Changing the `embedder` or `include_headings` embeds all docs again. Changing `chunk_size` or `chunk_overlap` embeds the chunks that come out differently. The other settings need no new embeddings.

`chunk_overlap` (50), `include_headings` (on) and `fusion` (`score`) rarely need a change. See [Chunk settings](sources.md#chunk-settings) and [Reciprocal rank fusion](search.md#reciprocal-rank-fusion).

All of them are arguments of `Index`. This one returns more results and counts exact words a little less:

```python
from headingway import Index, OpenAICompatibleEmbedder

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")

index = Index(
    "docs",
    embedder=embedder,
    top_k=10,
    keyword_weight=0.2,
)
```

## Agent settings

These are arguments of `index.session()`. [Model loop](model-loop.md) lists the others.

| Setting | What it does | Default | When to change it |
|---|---|---|---|
| `max_results` | Most results the `search` tool returns | 10 | Raise it together with `top_k`, which it also caps there |
| `max_searches` | Searches the model may run per question | 5 | More for questions that need several pages, fewer to limit time and cost |
| `max_read_tokens` | Most text `read` and `outline` return at once | 2000 | More if the model often has to read long sections in parts |
| `outline_tool` | Offers the model the table of contents | on | Off for small local models |

This session lets the model search more often and read longer texts at once:

```python
session = index.session(
    max_searches=8,
    max_read_tokens=4000,
)
```

For a single call with [`context()`](context.md), raise `limit` and `max_tokens` (3000) together, or the extra results may not fit:

```python
context = index.context("How do I reset the hub?", limit=20, max_tokens=12000)
```

If you pass `history`, `context()` also searches with the previous question. `history_limit` (1) sets how many earlier ones it uses; see [Follow-up questions](context.md#follow-up-questions).

## Measured effects

Two settings on our [test sets](../benchmarks.md#test-sets), hybrid search with `bge-m3`, recall@5 unless another number of results is given:

| | Kalvesta (65) | FastAPI (177) | The Turing Way (175) |
|---|:---:|:---:|:---:|
| 5 results (default) | 0.95 | 0.88 | 0.95 |
| 10 results | **0.98** | 0.95 | 0.97 |
| 20 results | **0.98** | **0.97** | **0.99** |
| `keyword_weight=0.1` | **0.97** | 0.86 | 0.92 |
| `keyword_weight=0.3` (default) | 0.95 | 0.88 | **0.95** |
| `keyword_weight=0.8` | 0.92 | **0.90** | 0.94 |

*Measured on December 25, 2026, at [`5205e0a`](https://github.com/larswaechter/headingway/commit/5205e0a7f6fe3b3dfb3c426ccfa8e3d8fccafffc), on the questions we use for tuning (`--split dev`).*

- **More results found more on every set.** Whether that leads to better answers is less clear: with up to 20 results, classic RAG answered [59% instead of 55%](../benchmarks.md#agentic-vs-classic-rag) of real support questions correctly, which can be chance. The model reads more tokens for it.
- **The best `keyword_weight` differs between docs.** FastAPI gained from more weight on exact words, Kalvesta from less. A few hundredths can be chance.
- **We have not measured `chunk_size`,** so treat it as an experiment.

[Benchmarks](../benchmarks.md) compares embedders, search modes and rerankers.

## Compare with `headingway eval`

`headingway eval` takes most search settings as options:

```sh
headingway eval docs questions.yaml --embedder bge-m3 --index tuning.sqlite
headingway eval docs questions.yaml --embedder bge-m3 --index tuning.sqlite -k 10
headingway eval docs questions.yaml --embedder bge-m3 --index tuning.sqlite --keyword-weight 0.1
headingway eval docs questions.yaml --embedder bge-m3 --index small.sqlite --chunk-size 250
```

- **Use another index file for each embedder and chunk size.** Otherwise every switch rebuilds the index and embeds docs again.
- **Keep a third of your questions aside,** in a second file, and check them once at the end. Settings chosen on a few questions can fit just those.
- **Ignore small differences.** With 50 questions, one question is 0.02.
- **Read some answers too.** `headingway eval` measures search, not what your model makes of it.

Without a command: [Run from Python](evaluation.md#run-from-python).

## Tune with a coding agent

The repository has a [skill](https://github.com/larswaechter/headingway/blob/main/skills/tune-headingway/SKILL.md) that helps a coding agent tune the search settings on this page. It drafts questions from your docs for you to check, measures one setting at a time and suggests a change.

Copy it into the folder where your agent looks for skills. For example, for Claude Code:

```sh
mkdir -p .claude/skills/tune-headingway
curl -fsSL -o .claude/skills/tune-headingway/SKILL.md \
    https://raw.githubusercontent.com/larswaechter/headingway/main/skills/tune-headingway/SKILL.md
```

Then type `/tune-headingway`. The agent is told to ask before anything that costs extra money or downloads a model. That is an instruction, not a guarantee, so check the commands before you allow them. It reads your docs and questions for this, so they go to the provider of its model.
