# Benchmarks

Scripts that measure retrieval and answer quality. They pin their settings, so results can be reproduced. The [benchmarks page](https://larswaechter.github.io/headingway/benchmarks/) names the commit below each table.

| Script | Measures | Needs a model |
|---|---|---|
| `needle.py` | Finding planted facts by heading depth, position, question wording, and across two files | No |
| `questions.py` | Questions over a corpus, by kind of question: recall@k, hit rate, MRR | No |
| `wixqa/evaluate.py` | Real customer support questions over 6,221 help articles: recall@k, MRR | No |
| `wixqa/answers.py` | Answers of the agent and of classic RAG to the same support questions, checked against expert answers | OpenAI model |
| `speed.py` | Indexing speed, search time and peak memory for any markdown folders | No |
| `generate_questions.py` | Writes a question set for any markdown folder, for `questions.py` | Chat model |
| `agent.py` | A model answering through the full tool loop: evidence found, citations, searches | Chat model (Ollama or OpenAI) |
| `injection.py` | Whether a model obeys instructions planted in the documents, with and without the protective line in the instructions | Chat model (Ollama or OpenAI) |
| `claude_code.py` | The same, with Claude Code as the agent through `headingway mcp` | Claude Code |

```sh
python benchmarks/needle.py --sizes 10 100 1000
python benchmarks/questions.py benchmarks/kalvesta --failures
python benchmarks/agent.py benchmarks/kalvesta --embedder bge-m3 --output runs/dev.jsonl
```

## 📏 Metrics

Every question comes with **evidence**: a short piece of text that a good result must contain, such as `port 8883`. A result counts as a hit when it contains the evidence, ignoring case, whitespace, `*`, backticks and link targets. No judge model is needed, so the numbers are cheap, fast and repeatable. Questions without evidence (unanswerable, or only answerable from hidden documents) are listed but not scored.

**Retrieval** (`questions.py`, `needle.py`): one search per question, the top k results (default 5).

| Metric | Meaning | Why it matters |
|---|---|---|
| **recall@k** | Share of a question's evidence pieces found in the top k, averaged over questions | The main number: did search bring the facts within reach? A question needing two facts that finds one scores 0.5 |
| **hit rate** | Share of questions where *all* evidence was found in the top k | Stricter than recall for questions spanning two files |
| **MRR** | Mean of 1 / rank of the first result with evidence (0 if none) | Ranking quality: 1.0 means always first, 0.5 means second on average. Matters when only the top results fit the prompt |

**Agent** (`agent.py`, `claude_code.py`): a model answers each question with the tools, as in a real app.

| Metric | Meaning |
|---|---|
| **found** | Share of questions where every evidence piece appeared in some tool result during the loop |
| **cited** | Share of questions where the sections the answer cites contain every evidence piece |
| **searches** | Searches per question, and how many questions got 0, 1, 2… searches |
| **sec** | Seconds per question, model included |
| **cost** | What Claude Code reports per run (`claude_code.py` only) |

Unanswerable and filtered questions are not scored, but their answers are saved, so you can check that the model declined instead of guessing.

## 🧪 Splitting dev and test

`--split dev` and `--split test` pick a fixed third of the questions by a hash of their id as the test split. Tune settings on dev; look at test once at the end. Otherwise the settings fit the questions rather than the docs, and the numbers look better than they are.

## 📊 Results so far

Kalvesta, 91 answerable questions, top 5 results, `bge-m3`:

| | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| recall@5 | 0.71 | **0.98** | 0.95 |
| MRR | 0.63 | **0.88** | 0.87 |

FastAPI, 268 generated questions, top 5 results, `bge-m3`:

| | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| recall@5 | 0.85 | 0.78 | **0.90** |
| MRR | 0.70 | 0.64 | **0.77** |
| recall@5, questions in their own words (125) | 0.70 | 0.69 | **0.81** |

The Turing Way, 262 generated questions, top 5 results, `bge-m3`:

| | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| recall@5 | 0.87 | 0.88 | **0.94** |
| MRR | 0.71 | 0.73 | **0.82** |
| recall@5, later parts of split sections (126) | 0.85 | 0.86 | **0.94** |
| recall@5, questions in their own words (114) | 0.75 | 0.86 | **0.92** |

With a reranker (`BAAI/bge-reranker-v2-m3`, 20 candidates; `questions.py --reranker`), on the held-back test splits, recall@5 / MRR:

| Held-back questions | Hybrid | Hybrid + reranker |
|---|:---:|:---:|
| Kalvesta (26) | 0.94 / 0.89 | **1.00 / 0.93** |
| FastAPI (91) | 0.90 / 0.77 | **0.91 / 0.82** |
| FastAPI, in their own words (43) | 0.86 / 0.68 | 0.86 / **0.77** |
| The Turing Way (87) | 0.94 / 0.82 | **0.98 / 0.91** |
| The Turing Way, in their own words (34) | 0.94 / 0.73 | **0.97 / 0.93** |

Reranking makes each search slower; how much depends on the hardware.

With OpenAI's embedding models instead of `bge-m3` (`questions.py --embedder text-embedding-3-small --embedder-url https://api.openai.com/v1`), recall@5 / MRR:

| Hybrid search, all questions | `bge-m3` (local) | `text-embedding-3-small` | `text-embedding-3-large` |
|---|:---:|:---:|:---:|
| Kalvesta (91) | 0.95 / 0.87 | 0.98 / 0.86 | **0.99 / 0.89** |
| FastAPI (268) | 0.90 / 0.77 | 0.93 / 0.81 | **0.94 / 0.83** |
| FastAPI, in their own words (125) | 0.81 / 0.65 | 0.89 / 0.75 | **0.91 / 0.77** |
| The Turing Way (262) | 0.94 / 0.82 | 0.92 / 0.81 | **0.94 / 0.84** |
| The Turing Way, in their own words (114) | 0.92 / 0.75 | 0.89 / 0.75 | **0.93 / 0.79** |

Embedding all three test sets (about 1.3 million tokens) cost about $0.03 with `text-embedding-3-small` and $0.17 with `-large` (December 2026 prices).

Needle test, 100 files (recall@5): keyword 0.58, vector 0.62, hybrid **0.68**; with the same wording as the docs, keyword and hybrid reach 1.00.

Agent, 70 Kalvesta dev questions, hybrid search:

| Model | found | cited | searches per question | sec |
|---|:---:|:---:|:---:|:---:|
| qwen3:8b (Ollama) | 0.85 | 0.80 | 1.0 | 39 |
| Claude Sonnet 5.6 (Claude Code) | **1.00** | **1.00** | 1.2 | 7.5 |

Small models search once, with short keyword queries, and rarely search again; strong models reword and follow up. The `qwen3:8b` results are from December 21, 2026, before later changes to the instructions, the tools and search. Kalvesta no longer separates strong setups, which is why `generate_questions.py` exists.

## 🗂️ Corpora

- [kalvesta/](kalvesta/): 17 markdown files about an invented company, so a model cannot answer from training data. 99 hand-written questions in 11 kinds: lookup, table, code, deep (heading level 4), paraphrase, two-files, conflict (an archived page disagrees), cross-language (German questions on English pages and back), internal, filtered and unanswerable.
- [fastapi/](fastapi/): 268 generated questions about FastAPI's real, code-heavy docs, fetched at a pinned commit by `fetch.sh`. Half the questions are in their own words.
- [turing-way/](turing-way/): 262 generated questions about The Turing Way, a prose handbook on research practice, under CC BY 4.0. Half the questions come from later parts of split sections.
- [wixqa/](wixqa/): 400 real questions to Wix's customer support over 6,221 help articles, fetched and converted by `fetch.py`. Scored by article, not by evidence, so it has its own script.
- **Needle test:** generated markdown with invented facts planted at different heading depths and positions, plus facts split over two files. It shows blind spots and regressions, not real-world quality.
- **Your own docs:** generate questions, below.

## ✍️ Questions for your own docs

`generate_questions.py` follows the [Hugging Face RAG evaluation cookbook](https://huggingface.co/learn/cookbook/rag_evaluation): a model writes a question for each sampled chunk, a critic rates it for groundedness, relevance and whether it stands on its own, and only questions rated 4 or higher on all three are kept. The model also copies the evidence word for word, and the script checks it, so results are scored without a judge model. Half the chunks come from later parts of split sections, where the answer is far from its heading.

```sh
mkdir -p runs/mydocs && ln -s "$PWD/path/to/docs" runs/mydocs/docs
python benchmarks/generate_questions.py path/to/docs --project "My product" -n 200 \
    --backend claude-code --workers 4 \
    --out runs/mydocs/questions.yaml --rejected runs/mydocs/rejected.jsonl
python benchmarks/questions.py runs/mydocs --split all --by kind --by wording --failures
```

- `--backend claude-code` uses Claude Code (no API key, counts towards your plan's usage limits); the default uses a local model through Ollama. Claude writes better questions much faster: in a trial on FastAPI's docs it kept 6 of 6 candidates, all in its own words, where qwen3:8b kept 4, three of them reusing the docs' wording.
- By default one model writes and rates the questions. `--critic-model` lets another model on the same server rate them, since a model may be too kind to its own questions.
- Each question is labelled `kind` (`split-part` or `single`), `wording` (`docs` if most of its words appear in the chunk, otherwise `own`), `source` and `part`. `--by` groups results by any label.
- Every rejected candidate goes to `--rejected` with its reason. Read a sample of kept and rejected questions before trusting the numbers.
