# Benchmarks

Unless noted, the numbers come from scripts in the repository's [`benchmarks/`](https://github.com/larswaechter/marksift/tree/main/benchmarks) folder, with fixed settings, so they can be reproduced. Retrieval is scored by evidence text: a result counts when it contains a short piece of text the answer needs. See [Evaluation](guides/evaluation.md) for the metrics, and [Measured versions](#measured-versions) for the commit behind each result.

## Test sets

- **Kalvesta:** 17 markdown files about an invented company, so a model cannot answer from training data, and 99 hand-written questions in 11 kinds: lookups, tables, code, deep headings, paraphrases, two files, conflicting pages, cross-language (German and English), internal documents, filtered and unanswerable questions.
- **FastAPI:** 268 questions generated from FastAPI's real, code-heavy docs, about half of them in their own words rather than the docs'.
- **The Turing Way:** 262 questions generated from a prose handbook on research practice, half of them from later parts of long, split sections.
- **WixQA:** 400 questions from Wix's customer support, 200 written by users and 200 condensed from support chats by a model and checked by experts, and 6,221 help articles, from a [public dataset](https://huggingface.co/datasets/Wix/WixQA).
- **Needle test:** generated markdown with invented facts planted at different heading depths and positions, plus facts split over two files. It shows blind spots and regressions, not real-world quality.

Generated questions tend to be easier than those of real users, because each was written from the passage that answers it. The authors of WixQA [measured this too](https://arxiv.org/abs/2505.08643): with keyword search, a model rated how much of the answer was found at 0.95 for generated questions, but 0.73 and 0.55 for real ones. Read the FastAPI and The Turing Way results as a comparison between search methods, not as the score to expect on your own docs.

## Retrieval

Recall@5 / MRR with `bge-m3` through Ollama:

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

- **An embedder matters most here.** Users rarely use the words of the docs, so keyword search alone finds far fewer articles.
- **Hybrid and vector search:** with `text-embedding-3-large`, vector search ranked better, beyond chance, and found about as many articles. With the other two embedders, the differences are within chance. If you use a strong embedder, try `search_mode="vector"` on your own docs too.
- **Fusion method:** the default ranked better than [reciprocal rank fusion](guides/search.md#reciprocal-rank-fusion) with all three embedders: 0.58 / 0.42 against 0.57 / 0.38 with `bge-m3`, 0.65 / 0.51 against 0.59 / 0.45 with `text-embedding-3-small`, and 0.68 / 0.52 against 0.61 / 0.44 with `text-embedding-3-large`.
- **Don't compare these numbers with the table above.** WixQA names the right articles, not the passage: a result counts when it comes from one of them, and other articles that answer the question count as misses.

[How it was measured](https://github.com/larswaechter/marksift/tree/main/benchmarks/wixqa), with the script that downloads the articles and converts them to markdown.

### Embedder comparison

| Hybrid search, all questions | `bge-m3` (local) | `text-embedding-3-small` | `text-embedding-3-large` |
|---|:---:|:---:|:---:|
| Kalvesta (91) | 0.95 / 0.87 | 0.98 / 0.86 | **0.99 / 0.89** |
| FastAPI (268) | 0.90 / 0.77 | 0.93 / 0.81 | **0.94 / 0.83** |
| FastAPI, in their own words (125) | 0.81 / 0.65 | 0.89 / 0.75 | **0.91 / 0.77** |
| The Turing Way (262) | 0.94 / 0.82 | 0.92 / 0.81 | **0.94 / 0.84** |
| The Turing Way, in their own words (114) | 0.92 / 0.75 | 0.89 / 0.75 | **0.93 / 0.79** |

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

**On real support questions, the same reranker did not help.** All 400 WixQA questions, with `text-embedding-3-large`, scored [by article](#real-support-questions):

| Search | Without reranker | With reranker |
|---|:---:|:---:|
| Hybrid | 0.68 / **0.52** | 0.68 / 0.50 |
| Vector | 0.69 / **0.56** | 0.69 / 0.51 |

Only the lower MRR with vector search is beyond chance. The embedder is stronger here than in the table above, so the questions are not the only difference. Measure a reranker on your own questions before you turn it on.

Reranking makes each search slower; how much depends on the hardware. See [Reranking](guides/reranking.md).

### Decision models

`jev-1.16.0` by TypeSafe, used as a reranker for the top 20 results as in [our guide](guides/reranking.md#decision-models). Measured in December 2026 with a one-off script that is not in the repository.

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

Search alone has a recall@5 of 0.95. Kalvesta is small and its questions are clear, so expect weaker results on your own docs, and choose the limit there. No limit worked for `bge-reranker-v2-m3`: it rated some answerable questions as low as the unanswerable ones.

## Agents

A model answering 70 Kalvesta questions with the `search`, `outline` and `read` tools, hybrid search:

| Model | Evidence found | Cited correctly | Searches per question | Seconds per question |
|---|:---:|:---:|:---:|:---:|
| qwen3:8b (Ollama, local) | 0.85 | 0.80 | 1.0 | 39 |
| Claude Sonnet 5.6 (Claude Code, over MCP) | **1.00** | **1.00** | 1.2 | 7.5 |

The time per question depends on the hardware for local models, and on the provider's servers for hosted ones. Small models search once with short keyword queries and rarely search again; strong models reword and follow up. Both declined the questions the docs cannot answer. The `qwen3:8b` results are from December 21, 2026, before later changes to the instructions, the tools and search.

### Unanswerable questions

30 separate Kalvesta questions have no answer in the docs, most with a tempting wrong one nearby: the docs give the colour of the visitor badge for one office, and the question asks about another. `gpt-5.6-luna` answered them with hybrid search, up to twice each, and we read every answer:

| | Tools only | [Preloading](guides/model-loop.md#preload-the-first-results) + tools |
|---|:---:|:---:|
| Said that the docs don't answer it | 54 of 55 | 54 of 54 |
| Tool calls per question | 3.0 | **1.6** |
| Median seconds per question | 7.1 | **5.3** |

These runs used a separate script that isn't in the repository, and three of the 30 questions have been replaced since. One model on a small, tidy set of docs: test your own model with [questions your docs cannot answer](guides/evaluation.md#unanswerable-questions).

## Indexing speed and memory

Indexed without errors or skipped files (keyword search, Python 3.14). Times depend on the hardware, so read them as a comparison between folder sizes:

| Folder | Files | Chunks | Index in memory | Index file, later starts | Peak memory | Search |
|---|---:|---:|---:|---:|---:|---:|
| FastAPI docs | 159 | 2,222 | 0.2 s | 0.1 s | 76 MB | 0.1 ms |
| Kubernetes docs | 1,792 | 18,541 | 1.9 s | 1.0 s | 222 MB | 3 ms |
| MDN (en-US) | 14,824 | 124,775 | 10 s | 6 s | 0.8 GB | 9 ms |

Everything, including document text, stays in memory, about 50 bytes per token. That is fine up to tens of thousands of files. These runs used keyword search only; an embedder adds 4 bytes per dimension for each chunk. The Turing Way (4,120 chunks) peaks at 95 MB without an embedder, about 150 MB with `bge-m3` (1,024 dimensions) and 270 MB with `text-embedding-3-large` (3,072).

## Measured versions

The version of marksift each result belongs to. Later commits can change the numbers slightly.

| Result | Commit | Date |
|---|---|---|
| Retrieval: Kalvesta, FastAPI, The Turing Way | [`a54d4cc`](https://github.com/larswaechter/marksift/commit/a54d4cc208204d389d2933158b27694a2b153edf) | 2026-12-22 |
| Retrieval: needle test | [`2dc4272`](https://github.com/larswaechter/marksift/commit/2dc4272e01fa7af6c05d803e5503220029fc97ec) | 2026-12-22 |
| Real support questions: `bge-m3`, `text-embedding-3-small` | [`869b830`](https://github.com/larswaechter/marksift/commit/869b830e06b91c7e27b8643f3ebe85ffc6d68e9c) | 2026-12-22 |
| Real support questions: `text-embedding-3-large` | [`b238e9f`](https://github.com/larswaechter/marksift/commit/b238e9f5e98792be8e79ad88764bd264dbff4492) | 2026-12-22 |
| Embedder comparison | [`a54d4cc`](https://github.com/larswaechter/marksift/commit/a54d4cc208204d389d2933158b27694a2b153edf) | 2026-12-22 |
| Reranking: our own question sets | [`a54d4cc`](https://github.com/larswaechter/marksift/commit/a54d4cc208204d389d2933158b27694a2b153edf) | 2026-12-22 |
| Reranking: real support questions | [`fe2eaf1`](https://github.com/larswaechter/marksift/commit/fe2eaf1f008b15da48c55087e0be3b38f129971a) | 2026-12-22 |
| Decision models | [`ff4993f`](https://github.com/larswaechter/marksift/commit/ff4993fca39caf4028b8efa286cc15ebbaeb8b65) | 2026-12-22 |
| Agents: `qwen3:8b` | [`df51f2d`](https://github.com/larswaechter/marksift/commit/df51f2d9d140fa135eb0c81669f297a4d9dcf2ba) | 2026-12-21 |
| Agents: Claude Sonnet 5.6 | [`7b8b7b0`](https://github.com/larswaechter/marksift/commit/7b8b7b01ed2eb0fe83af476b62034dbbf20d9a10) | 2026-12-22 |
| Unanswerable questions | [`86ea542`](https://github.com/larswaechter/marksift/commit/86ea542192b5a0a0eba9211c32d46cd701944b1a) | 2026-12-22 |
| Indexing speed and memory | [`8571fec`](https://github.com/larswaechter/marksift/commit/8571fec859fe3b82bb412850c12b5b9547d9e3fc) | 2026-12-21 |
| Memory with an embedder | [`545cc89`](https://github.com/larswaechter/marksift/commit/545cc899e01c981db58713cf8b0a6234e57055ee) | 2026-12-21 |

FastAPI's and The Turing Way's chunk counts are from `a54d4cc`.
