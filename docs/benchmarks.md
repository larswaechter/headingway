# Benchmarks

Unless noted, the numbers come from scripts in the repository's [`benchmarks/`](https://github.com/larswaechter/headingway/tree/main/benchmarks) folder, with fixed settings, so they can be reproduced. Retrieval is scored by evidence text: a result counts when it contains a short piece of text the answer needs. See [Evaluation](guides/evaluation.md) for the metrics. Below each table is the commit the results belong to; later ones can change them slightly.

!!! note "Your results will differ"
    Accuracy and speed depend heavily on your use case: your docs, how your users ask, and the models you choose. They also depend on settings you can tune, such as the number of results (`top_k` or `limit`, the k in recall@k), `chunk_size`, the search mode, `keyword_weight` and a reranker. Use these numbers as a starting point, [measure on your own docs](guides/evaluation.md) and [tune the settings](guides/tuning.md).

## Test sets

- **Kalvesta:** 17 markdown files about an invented company, so a model cannot answer from training data, and 99 hand-written questions in 11 kinds: lookups, tables, code, deep headings, paraphrases, two files, conflicting pages, cross-language (German and English), internal documents, filtered and unanswerable questions.
- **FastAPI:** 268 questions generated from FastAPI's real, code-heavy docs, about half of them in their own words rather than the docs'.
- **The Turing Way:** 262 questions generated from a prose handbook on research practice, half of them from later parts of long, split sections.
- **WixQA:** 400 questions from Wix's customer support, 200 written by users and 200 condensed from support chats by a model and checked by experts, and 6,221 help articles, from a [public dataset](https://huggingface.co/datasets/Wix/WixQA).
- **Needle test:** generated markdown with invented facts planted at different heading depths and positions, plus facts split over two files. It shows blind spots and regressions, not real-world quality.

Generated questions tend to be easier than those of real users, because each was written from the passage that answers it. The authors of WixQA [measured this too](https://arxiv.org/abs/2505.08643): with keyword search, a model rated how much of the answer was found at 0.95 for generated questions, but 0.73 and 0.55 for real ones. Read the FastAPI and The Turing Way results as a comparison between search methods, not as the score to expect on your own docs.

## Retrieval

Recall@5 / MRR with `bge-m3` through Ollama; a single number is recall@5:

| Test | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| Kalvesta, 91 answerable questions | 0.71 / 0.63 | **0.98 / 0.88** | 0.95 / 0.87 |
| Kalvesta, paraphrased (24) | 0.46 | **0.96** | 0.88 |
| Kalvesta, other language (9) | 0.11 | **1.00** | 0.89 |
| Kalvesta, exact codes (7) | **1.00 / 1.00** | 1.00 / 0.83 | 1.00 / 0.93 |
| FastAPI, 268 questions | 0.85 / 0.70 | 0.78 / 0.64 | **0.90 / 0.77** |
| FastAPI, in their own words (125) | 0.70 / 0.56 | 0.69 / 0.53 | **0.81 / 0.65** |
| The Turing Way, 262 questions | 0.87 / 0.71 | 0.88 / 0.73 | **0.94 / 0.82** |
| The Turing Way, in their own words (114) | 0.75 / 0.53 | 0.86 / 0.70 | **0.92 / 0.75** |
| Needle, 100 files | 0.58 / 0.44 | 0.62 / 0.50 | **0.68 / 0.59** |
| Needle, same wording as the docs | **1.00** | 0.89 | **1.00** |
| Needle, different wording | 0.39 | **0.61** | 0.58 |

*Question sets measured on December 22, 2026, at [`a54d4cc`](https://github.com/larswaechter/headingway/commit/a54d4cc208204d389d2933158b27694a2b153edf), needle test at [`2dc4272`](https://github.com/larswaechter/headingway/commit/2dc4272e01fa7af6c05d803e5503220029fc97ec).*

Hybrid is the default: it is the best on FastAPI, The Turing Way and the larger needle set, and it keeps exact matches that vector search alone loses as folders grow. On [real support questions](#real-support-questions), it was level with vector search with two embedders, and vector search ranked better with the third.

### Real support questions

WixQA, recall@5 / MRR:

| Questions | Embedder | Keyword | Vector | Hybrid |
|---|---|:---:|:---:|:---:|
| All (400) | `bge-m3` | 0.38 / 0.29 | 0.57 / **0.44** | **0.58** / 0.42 |
| | `text-embedding-3-small` | 0.38 / 0.29 | **0.65** / **0.52** | **0.65** / 0.51 |
| | `text-embedding-3-large` | 0.38 / 0.29 | **0.69** / **0.56** | 0.68 / 0.52 |
| From support tickets (200) | `bge-m3` | 0.41 / 0.33 | 0.62 / **0.48** | **0.63** / 0.47 |
| | `text-embedding-3-small` | 0.41 / 0.33 | 0.67 / **0.58** | **0.69** / 0.57 |
| | `text-embedding-3-large` | 0.41 / 0.33 | **0.71** / **0.59** | 0.70 / 0.55 |
| From support chats (200) | `bge-m3` | 0.34 / 0.24 | 0.53 / **0.40** | **0.54** / 0.36 |
| | `text-embedding-3-small` | 0.34 / 0.24 | **0.62** / **0.47** | **0.62** / 0.45 |
| | `text-embedding-3-large` | 0.34 / 0.24 | **0.67** / **0.52** | **0.67** / 0.49 |

*Measured on December 22, 2026, `text-embedding-3-large` at [`b238e9f`](https://github.com/larswaechter/headingway/commit/b238e9f5e98792be8e79ad88764bd264dbff4492), the others at [`869b830`](https://github.com/larswaechter/headingway/commit/869b830e06b91c7e27b8643f3ebe85ffc6d68e9c).*

- **An embedder matters most here.** Users rarely use the words of the docs, so keyword search alone finds far fewer articles.
- **Hybrid and vector search:** with `text-embedding-3-large`, vector search ranked better, beyond chance, and found about as many articles. With the other two embedders, the differences are within chance. If you use a strong embedder, try `search_mode="vector"` on your own docs too.
- **Fusion method:** the default ranked better than [reciprocal rank fusion](guides/search.md#reciprocal-rank-fusion) with all three embedders: 0.58 / 0.42 against 0.57 / 0.38 with `bge-m3`, 0.65 / 0.51 against 0.59 / 0.45 with `text-embedding-3-small`, and 0.68 / 0.52 against 0.61 / 0.44 with `text-embedding-3-large`.
- **Don't compare these numbers with the table above.** WixQA names the right articles, not the passage: a result counts when it comes from one of them, and other articles that answer the question count as misses.

[How it was measured](https://github.com/larswaechter/headingway/tree/main/benchmarks/wixqa), with the script that downloads the articles and converts them to markdown.

### Embedder comparison

Recall@5 / MRR with hybrid search, on all questions of each set:

| Questions | `bge-m3` (local) | `text-embedding-3-small` | `text-embedding-3-large` |
|---|:---:|:---:|:---:|
| Kalvesta (91) | 0.95 / 0.87 | 0.98 / 0.86 | **0.99 / 0.89** |
| FastAPI (268) | 0.90 / 0.77 | 0.93 / 0.81 | **0.94 / 0.83** |
| FastAPI, in their own words (125) | 0.81 / 0.65 | 0.89 / 0.75 | **0.91 / 0.77** |
| The Turing Way (262) | 0.94 / 0.82 | 0.92 / 0.81 | **0.94 / 0.84** |
| The Turing Way, in their own words (114) | 0.92 / 0.75 | 0.89 / 0.75 | **0.93 / 0.79** |

*Measured on December 22, 2026, at [`a54d4cc`](https://github.com/larswaechter/headingway/commit/a54d4cc208204d389d2933158b27694a2b153edf).*

Embedding all three test sets (about 1.3 million tokens) cost about $0.03 with `text-embedding-3-small` and $0.17 with `-large` (December 2026 prices). See [Choose an embedding model](guides/search.md#choose-an-embedding-model).

### Follow-up questions

In a chat, a new question may need the previous one ("And for sensors?") or be about something else. We compared ways to search for it in [classic RAG](guides/context.md#follow-up-questions), with questions from FastAPI and The Turing Way, hybrid search with `text-embedding-3-small`, recall@5.

A **new topic** has nothing to do with the previous question. A **related question** is about the same page, but makes sense on its own. A **follow-up** needs the previous question, and a **return** goes back to an earlier one:

| | New topic (316) | Related question (212) | Follow-up (316) | Return to an earlier topic (316) |
|---|:---:|:---:|:---:|:---:|
| The new question only (`history_limit=0`) | **0.91** | **0.90** | 0.44 | 0.73 |
| With and without the previous question (default) | 0.87 | 0.87 | **0.84** | 0.51 |
| `jev-1.16.0` detects follow-ups | 0.90 | **0.90** | 0.83 | 0.53 |
| `gpt-5.6-luna` rewrites the question | **0.91** | **0.90** | 0.82 | **0.82** |

*Measured on December 24, 2026, at [`7a58cbf`](https://github.com/larswaechter/headingway/commit/7a58cbfc1057a1bca7d4852da09b88d07404896f), with a script that is not in the repository; it combined the two searches the way `context()` does now.*

- **The default** works well for new topics and follow-ups, without another model.
- **Rewriting** is best overall, and also finds most returns to an earlier topic, partly because it got the last three questions and the others at most one. It took about 1.3 seconds per question, Jev about 0.15.
- **Without an embedder,** the default finds only 0.63 on new topics. Rewriting and Jev reach 0.85.
- **Limits:** `gpt-5.6-luna` wrote the follow-ups and returns, so real users may ask differently. We scored the search, not the answers.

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

### Decision models

`jev-1.16.0` by TypeSafe, used as a reranker for the top 20 results as in [our guide](guides/reranking.md#decision-models). Measured with a one-off script that is not in the repository.

**Sorting real support questions:** recall@5 / MRR on 280 WixQA questions that were not used to choose settings, hybrid search with `text-embedding-3-large`, scored [by article](#real-support-questions):

| Search alone | `bge-reranker-v2-m3` | Jev |
|:---:|:---:|:---:|
| 0.69 / 0.52 | 0.69 / 0.50 | **0.78 / 0.67** |

Jev's lead over search alone is beyond chance (95% bootstrap intervals). We have not compared it with newer or hosted rerankers. Sending each candidate inside its own question, instead of all of them together, gave only 0.74 / 0.58.

**Noticing that the docs have no answer:** Kalvesta, hybrid search with `bge-m3`, results rated below the limit dropped:

| Limit | Unanswerable questions with nothing left (36) | Answerable questions with nothing left (91) | recall@5 |
|---|:---:|:---:|:---:|
| none | 0 | 0 | 0.99 |
| 0.3 | 29 | 0 | 0.99 |
| 0.5 | 32 | 0 | 0.99 |
| 0.7 | 33 | 0 | 0.98 |
| 0.9 | **36** | 0 | 0.98 |

*Both decision model tables measured on December 22, 2026, at [`ff4993f`](https://github.com/larswaechter/headingway/commit/ff4993fca39caf4028b8efa286cc15ebbaeb8b65).*

Search alone has a recall@5 of 0.95. Kalvesta is small and its questions are clear, so expect weaker results on your own docs, and choose the limit there. No limit worked for `bge-reranker-v2-m3`: it rated some answerable questions as low as the unanswerable ones.

## Agents

A model answering 70 Kalvesta questions with the `search`, `outline` and `read` tools, hybrid search:

| Model | Evidence found | Cited correctly | Searches per question | Seconds per question |
|---|:---:|:---:|:---:|:---:|
| qwen3:8b (Ollama, local) | 0.85 | 0.80 | 1.0 | 39 |
| Claude Sonnet 5.6 (Claude Code, over MCP) | **1.00** | **1.00** | 1.2 | 7.5 |

*Sonnet 5.6 measured on December 22, 2026, at [`7b8b7b0`](https://github.com/larswaechter/headingway/commit/7b8b7b01ed2eb0fe83af476b62034dbbf20d9a10). `qwen3:8b` measured on December 21, 2026, at [`df51f2d`](https://github.com/larswaechter/headingway/commit/df51f2d9d140fa135eb0c81669f297a4d9dcf2ba), before later changes to the instructions, the tools and search.*

The time per question depends on the hardware for local models, and on the provider's servers for hosted ones. Small models search once with short keyword queries and rarely search again; strong models reword and follow up. Both declined the questions the docs cannot answer.

### Agentic vs. classic RAG

Is it worth letting the model search for itself? `gpt-5.6-luna` answered 100 random [WixQA questions](#real-support-questions) in three ways, with hybrid search and `text-embedding-3-small`:

- **Agentic RAG:** the model uses the tools, with up to five searches.
- **Classic RAG:** one [`context()`](guides/context.md) call with its defaults, the top 5 results.
- **Classic RAG, large:** the same with `limit=20` and `max_tokens=12000`.

**How the answers were evaluated:** `gpt-5.6-luna` also checked all 300 answers against those of Wix's experts, without being told which way an answer was made.

| | Agentic RAG | Classic RAG, large | Classic RAG |
|---|:---:|:---:|:---:|
| Correct | **75%** | 59% | 46% |
| Partly correct | 21% | 29% | 36% |
| Wrong | **4%** | 12% | 17% |
| Said that the docs don't answer it | 0% | 0% | 1% |
| Searches per question | 2.4 | 1 | 1 |
| Median seconds per question | 8.6 | 3.6 | **3.2** |
| Input / output tokens per question | 5,619 / 424 | 3,230 / 263 | **886 / 212** |
| Model cost per 1,000 questions | $1.22 | $0.96 | **$0.43** |

*Measured on December 22, 2026, at [`75cd393`](https://github.com/larswaechter/headingway/commit/75cd3930022af3a4d3fe3b722fd7d083180dde6c), with `benchmarks/wixqa/answers.py`, one answer per question and way. Costs are calculated from the tokens and OpenAI's prices of December 2026.*

The agent answered 29 percentage points more questions correctly than classic RAG (95% interval 18 to 40), for about three times the cost and time. Its cost includes OpenAI's discount for cached input, which applied to 40% of its input tokens; without it, the agent would cost $1.63 per 1,000 questions, almost four times as much as classic RAG. More results alone also helped: large classic RAG gained 13 points (4 to 22).

**The lead over large classic RAG is probably smaller than the 16 points in the table** (6 to 26). The model checked its own answers, and the agent's were longer. A second look at 14 of the 28 questions where only one of the two was marked correct: the agent was ahead in 12, but in 5 of these both answers were about equally good. This is one model on one set of support articles, so [compare both on your own questions](guides/context.md#context-or-tools).

### Unanswerable questions

30 separate Kalvesta questions have no answer in the docs, most with a tempting wrong one nearby: the docs give the colour of the visitor badge for one office, and the question asks about another. `gpt-5.6-luna` answered them with hybrid search, up to twice each, and we read every answer:

| | Tools only | [Preloading](guides/model-loop.md#preload-the-first-results) + tools |
|---|:---:|:---:|
| Said that the docs don't answer it | 54 of 55 | 54 of 54 |
| Tool calls per question | 3.0 | **1.6** |
| Median seconds per question | 7.1 | **5.3** |

*Measured on December 22, 2026, at [`86ea542`](https://github.com/larswaechter/headingway/commit/86ea542192b5a0a0eba9211c32d46cd701944b1a).*

These runs used a separate script that isn't in the repository, and three of the 30 questions have been replaced since. One model on a small, tidy set of docs: test your own model with [questions your docs cannot answer](guides/evaluation.md#unanswerable-questions).

## Indexing speed and memory

Indexed without skipped files (`benchmarks/speed.py`, keyword search, Python 3.14). Search is the average of ten fixed queries. Times depend on the hardware, so read them as a comparison between folder sizes:

| Folder | Files | Chunks | Index in memory | Index file, later starts | Peak memory | Search |
|---|---:|---:|---:|---:|---:|---:|
| FastAPI docs | 159 | 2,222 | 0.3 s | 0.1 s | 81 MB | 0.7 ms |
| The Turing Way | 489 | 4,120 | 0.5 s | 0.3 s | 101 MB | 1.6 ms |
| Kubernetes docs | 1,792 | 18,291 | 2.1 s | 1.3 s | 225 MB | 10 ms |
| MDN (en-US) | 14,824 | 124,759 | 12 s | 7 s | 0.8 GB | 71 ms |

*Measured on December 22, 2026, at [`6f35c74`](https://github.com/larswaechter/headingway/commit/6f35c74d783670601e8c5752fe752287e749d9aa).*

Everything, including document text, stays in memory, about 50 bytes per token. We have not tested larger folders than MDN, or vector search at that size. Peak memory is for an index in memory; opening an index file took 12 to 33% more.

These runs used keyword search only; an embedder adds 4 bytes per dimension for each chunk. With stand-in vectors, The Turing Way peaks at about 160 MB with 1,024 dimensions (as `bge-m3`) and 280 MB with 3,072 (as `text-embedding-3-large`).
