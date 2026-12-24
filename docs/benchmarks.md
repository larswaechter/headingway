# Benchmarks

Unless noted, the numbers come from scripts in the repository's [`benchmarks/`](https://github.com/larswaechter/headingway/tree/main/benchmarks) folder, with fixed settings, so they can be reproduced. Retrieval is scored by evidence text: a result counts when it contains a short piece of text the answer needs. See [Evaluation](guides/evaluation.md) for the metrics. Below each table is the commit the results belong to; later changes to headingway can move them.

!!! note "Your results will differ"
    Accuracy and speed depend heavily on your use case: your docs, how your users ask, and the models you choose. They also depend on settings you can tune, such as the number of results (`top_k` or `limit`, the k in recall@k), `chunk_size`, the search mode, `keyword_weight` and a reranker. Use these numbers as a starting point, [measure on your own docs](guides/evaluation.md) and [tune the settings](guides/tuning.md).

## Test sets

- **Kalvesta:** 17 markdown files about an invented company, so a model cannot answer from training data, and 99 hand-written questions in 11 kinds: lookups, tables, code, deep headings, paraphrases, two files, conflicting pages, cross-language (German and English), internal documents, filtered and unanswerable questions.
- **FastAPI:** 268 questions generated from FastAPI's real, code-heavy docs, about half of them in their own words rather than the docs'.
- **The Turing Way:** 262 questions generated from a prose handbook on research practice, half of them from later parts of long, split sections.
- **WixQA:** 400 questions from Wix's customer support, 200 written by users and 200 condensed from support chats by a model and checked by experts, and 6,221 help articles, from a [public dataset](https://huggingface.co/datasets/Wix/WixQA).

Generated questions tend to be easier than those of real users, because each was written from the passage that answers it. The authors of WixQA [measured this too](https://arxiv.org/abs/2505.08643): with keyword search, a model rated how much of the answer was found at 0.95 for generated questions, but 0.73 and 0.55 for real ones. Read the FastAPI and The Turing Way results as a comparison between search methods, not as the score to expect on your own docs.

## Retrieval

Recall@5 / MRR with `bge-m3` through Ollama; a single number is recall@5:

| Test | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| Kalvesta, 91 answerable questions | 0.77 / 0.70 | **0.98 / 0.88** | 0.95 / 0.87 |
| Kalvesta, paraphrased (24) | 0.54 | **0.96** | 0.88 |
| Kalvesta, other language (9) | 0.11 | **1.00** | 0.89 |
| Kalvesta, exact codes (7) | **1.00 / 1.00** | 1.00 / 0.83 | 1.00 / 0.93 |
| FastAPI, 268 questions | **0.90** / 0.73 | 0.78 / 0.64 | **0.90 / 0.77** |
| FastAPI, in their own words (125) | **0.82** / 0.63 | 0.69 / 0.53 | 0.81 / **0.65** |
| The Turing Way, 262 questions | 0.87 / 0.70 | 0.88 / 0.73 | **0.94 / 0.82** |
| The Turing Way, in their own words (114) | 0.80 / 0.58 | 0.86 / 0.70 | **0.92 / 0.75** |

*Keyword search and all of Kalvesta measured on December 24, 2026, at [`5205e0a`](https://github.com/larswaechter/headingway/commit/5205e0a7f6fe3b3dfb3c426ccfa8e3d8fccafffc). Vector and hybrid search on FastAPI and The Turing Way measured on December 22, 2026, at [`a54d4cc`](https://github.com/larswaechter/headingway/commit/a54d4cc208204d389d2933158b27694a2b153edf).*

Between these commits, keyword search learned to match singular and plural and to ignore filler words. Hybrid search uses it too, so its older results can still move a little; vector search is not affected.

Hybrid is the default: it finds the most on The Turing Way, ranks best there and on FastAPI, and keeps exact matches that vector search alone can miss. On [real support questions](#real-support-questions), it was within chance of vector search with two embedders, and vector search ranked better with the third.

### Real support questions

WixQA, recall@5 / MRR:

| Questions | Embedder | Keyword | Vector | Hybrid |
|---|---|:---:|:---:|:---:|
| All (400) | `bge-m3` | 0.48 / 0.36 | 0.57 / **0.44** | **0.58** / **0.44** |
| | `text-embedding-3-small` | 0.48 / 0.36 | 0.65 / **0.52** | **0.68** / **0.52** |
| | `text-embedding-3-large` | 0.48 / 0.36 | **0.69** / **0.56** | 0.68 / 0.53 |
| From support tickets (200) | `bge-m3` | 0.49 / 0.39 | **0.62** / **0.48** | **0.62** / 0.47 |
| | `text-embedding-3-small` | 0.49 / 0.39 | 0.67 / **0.58** | **0.71** / **0.58** |
| | `text-embedding-3-large` | 0.49 / 0.39 | **0.71** / **0.59** | **0.71** / 0.57 |
| From support chats (200) | `bge-m3` | 0.46 / 0.32 | **0.53** / **0.40** | **0.53** / **0.40** |
| | `text-embedding-3-small` | 0.46 / 0.32 | 0.62 / 0.46 | **0.65** / **0.47** |
| | `text-embedding-3-large` | 0.46 / 0.32 | **0.67** / **0.52** | 0.64 / 0.48 |

*Measured on December 24, 2026, at [`5205e0a`](https://github.com/larswaechter/headingway/commit/5205e0a7f6fe3b3dfb3c426ccfa8e3d8fccafffc).*

- **An embedder matters most here.** Users rarely use the words of the docs, so keyword search alone finds far fewer articles.
- **Hybrid and vector search:** with `text-embedding-3-large`, vector search ranked better, beyond chance, and found about as many articles. With the other two embedders, the differences are within chance. If you use a strong embedder, try `search_mode="vector"` on your own docs too.
- **Fusion method:** compared with [reciprocal rank fusion](guides/search.md#reciprocal-rank-fusion), the default found more articles with both OpenAI models, beyond chance: 0.68 / 0.52 against 0.63 / 0.50 with `text-embedding-3-small`, and 0.68 / 0.53 against 0.65 / 0.49 with `text-embedding-3-large`. With `bge-m3`, the two were within chance (0.58 / 0.44 against 0.58 / 0.43).
- **Don't compare these numbers with the table above.** WixQA names the right articles, not the passage: a result counts when it comes from one of them, and other articles that answer the question count as misses.

[How it was measured](https://github.com/larswaechter/headingway/tree/main/benchmarks/wixqa), with the script that downloads the articles and converts them to markdown.

### Embedder comparison

Recall@5 / MRR with hybrid search, on all questions of each set:

| Questions | `bge-m3` (local) | `text-embedding-3-small` | `text-embedding-3-large` |
|---|:---:|:---:|:---:|
| Kalvesta (91) | 0.95 / 0.87 | 0.98 / 0.88 | **0.99 / 0.90** |
| FastAPI (268) | 0.90 / 0.77 | 0.92 / 0.81 | **0.95 / 0.84** |
| FastAPI, in their own words (125) | 0.81 / 0.65 | 0.90 / 0.78 | **0.93 / 0.81** |
| The Turing Way (262) | 0.94 / 0.82 | 0.93 / 0.82 | **0.95 / 0.83** |
| The Turing Way, in their own words (114) | 0.92 / 0.75 | 0.92 / 0.78 | **0.94 / 0.79** |

*OpenAI's models and all of Kalvesta measured on December 24, 2026, at [`5205e0a`](https://github.com/larswaechter/headingway/commit/5205e0a7f6fe3b3dfb3c426ccfa8e3d8fccafffc). `bge-m3` on FastAPI and The Turing Way measured on December 22, 2026, at [`a54d4cc`](https://github.com/larswaechter/headingway/commit/a54d4cc208204d389d2933158b27694a2b153edf), before keyword search changed.*

Embedding all three test sets (about 1.3 million tokens) cost about $0.03 with `text-embedding-3-small` and $0.17 with `-large` (December 2026 prices). See [Choose an embedding model](guides/search.md#choose-an-embedding-model).

## Reranking

With `bge-m3` as the embedder and `BAAI/bge-reranker-v2-m3` reranking the top 20 hybrid results, on the third of each question set that was not used to choose settings (recall@5 / MRR):

| Held-back questions | Hybrid | Hybrid + reranker |
|---|:---:|:---:|
| Kalvesta (26) | 0.94 / 0.89 | **1.00 / 0.93** |
| FastAPI (91) | 0.90 / 0.77 | **0.91 / 0.82** |
| FastAPI, in their own words (43) | 0.86 / 0.68 | 0.86 / **0.77** |
| The Turing Way (87) | 0.94 / 0.82 | **0.98 / 0.91** |
| The Turing Way, in their own words (34) | 0.94 / 0.73 | **0.97 / 0.93** |

*Measured on December 22, 2026, at [`a54d4cc`](https://github.com/larswaechter/headingway/commit/a54d4cc208204d389d2933158b27694a2b153edf).*

**On real support questions, the same reranker did not help.** Recall@5 / MRR on all 400 WixQA questions, with `text-embedding-3-large`, scored [by article](#real-support-questions):

| Search | Without reranker | With reranker |
|---|:---:|:---:|
| Hybrid | 0.68 / **0.52** | 0.68 / 0.50 |
| Vector | 0.69 / **0.56** | 0.69 / 0.51 |

*Measured on December 22, 2026, at [`fe2eaf1`](https://github.com/larswaechter/headingway/commit/fe2eaf1f008b15da48c55087e0be3b38f129971a).*

Only the lower MRR with vector search is beyond chance. The embedder is stronger here than in the table above, so the questions are not the only difference. Measure a reranker on your own questions before you turn it on.

Reranking makes each search slower; how much depends on the hardware. See [Reranking](guides/reranking.md).

## Agentic vs. classic RAG

Is it worth letting the model search for itself? `gpt-5.6-luna` answered 100 random [WixQA questions](#real-support-questions) in three ways, with hybrid search and `text-embedding-3-small`:

- **Agentic RAG:** the model uses the tools, with up to five searches.
- **Classic RAG:** one [`context()`](guides/context.md) call with its defaults, the top 5 results.
- **Classic RAG, large:** the same with `limit=20` and `max_tokens=12000`.

**How the answers were evaluated:** `gpt-5.6-luna` also checked all 300 answers against those of Wix's experts, without being told which way an answer was made.

| | Agentic RAG | Classic RAG, large | Classic RAG |
|---|:---:|:---:|:---:|
| Correct | **75%** | 59% | 55% |
| Partly correct | 23% | 30% | 26% |
| Wrong | **2%** | 11% | 19% |
| Searches per question | 2.5 | 1 | 1 |
| Median seconds per question | 8.4 | 3.1 | **2.8** |
| Input / output tokens per question | 6,408 / 447 | 3,240 / 267 | **917 / 217** |
| Model cost per 1,000 questions | $1.31 | $0.97 | **$0.44** |

*Measured on December 24, 2026, at [`5205e0a`](https://github.com/larswaechter/headingway/commit/5205e0a7f6fe3b3dfb3c426ccfa8e3d8fccafffc), with `benchmarks/wixqa/answers.py`, one answer per question and way. Costs are calculated from the tokens and OpenAI's prices of December 2026.*

The agent answered 20 percentage points more questions correctly than classic RAG (95% interval 9 to 31), for about three times the cost and time. Its cost includes OpenAI's discount for cached input, which applied to 44% of its input tokens; without it, the agent would cost $1.82 per 1,000 questions, about four times as much as classic RAG. More results alone gained 4 points, which can be chance (-5 to 13).

**Answers vary between runs.** Two days earlier, before the change to keyword search, the same questions gave 75%, 59% and 46%. We can't say how much of classic RAG's gain comes from that change.

**The lead over large classic RAG is probably smaller than the 16 points in the table** (6 to 26). The model checked its own answers, and the agent's were longer. In the earlier run, we took a second look at 14 of the 28 questions where only one of the two was marked correct: the agent was ahead in 12, but in 5 of these both answers were about equally good. This is one model on one set of support articles, so [compare both on your own questions](guides/context.md#context-or-tools).

## Smaller tests

We measured these with one-off scripts that are not in the repository, so you can't repeat them as they are:

- **[Follow-up questions](guides/context.md#follow-up-questions) in classic RAG:** searching with and without the previous question, the default, found 0.84 of the evidence for follow-ups, against 0.44 with the new question alone. A model that rewrites the question did about as well there (0.82), as did `jev-1.16.0` detecting follow-ups (0.83). Rewriting found more when the user returned to an earlier topic (0.82 against 0.51 with the default).
- **[Decision model](guides/reranking.md#decision-models) as a reranker:** `jev-1.16.0` raised recall@5 / MRR from 0.69 / 0.52 to 0.78 / 0.67 on 280 support questions. With a limit of 0.5 on Kalvesta, it left no results for 32 of 36 unanswerable questions, and for none of the 91 answerable ones.
- **[Unanswerable questions](guides/evaluation.md#unanswerable-questions):** `gpt-5.6-luna` with the tools said that the docs don't answer them in 54 of 55 answers. Kalvesta is small and tidy, so expect more mistakes on your own docs.

*Measured between December 22 and 24, 2026, at [`7a58cbf`](https://github.com/larswaechter/headingway/commit/7a58cbfc1057a1bca7d4852da09b88d07404896f), [`ff4993f`](https://github.com/larswaechter/headingway/commit/ff4993fca39caf4028b8efa286cc15ebbaeb8b65) and [`86ea542`](https://github.com/larswaechter/headingway/commit/86ea542192b5a0a0eba9211c32d46cd701944b1a), in this order.*

## Indexing speed and memory

Indexed without skipped files (`benchmarks/speed.py`, keyword search, Python 3.14). Search is the average of ten fixed queries. Times depend on the hardware, so read them as a comparison between folder sizes:

| Folder | Files | Chunks | Index in memory | Index file, later starts | Peak memory | Search |
|---|---:|---:|---:|---:|---:|---:|
| FastAPI docs | 159 | 2,222 | 0.3 s | 0.1 s | 81 MB | 0.1 ms |
| The Turing Way | 489 | 4,120 | 0.6 s | 0.3 s | 99 MB | 0.2 ms |
| Kubernetes docs | 1,792 | 18,292 | 2.3 s | 1.5 s | 217 MB | 1.7 ms |
| MDN (en-US) | 14,824 | 124,759 | 12 s | 8 s | 0.8 GB | 6.9 ms |

*Measured on December 24, 2026, at [`5205e0a`](https://github.com/larswaechter/headingway/commit/5205e0a7f6fe3b3dfb3c426ccfa8e3d8fccafffc).*

Everything, including document text, stays in memory, about 50 bytes per token. We have not tested larger folders than MDN, or vector search at that size. Peak memory is for an index in memory; opening an index file took 13 to 37% more.

These runs used keyword search only; an embedder adds 4 bytes per dimension for each chunk. With stand-in vectors, The Turing Way peaks at about 160 MB with 1,024 dimensions (as `bge-m3`) and 280 MB with 3,072 (as `text-embedding-3-large`).
