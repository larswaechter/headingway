# Search, embedders and reranking

## Search modes

| Mode | Finds | Needs |
|---|---|---|
| `keyword` | Sections containing the query's words (BM25); for Chinese and Japanese, pairs of characters | Nothing |
| `vector` | Sections with the same meaning, in other words or another language | An embedder |
| `hybrid` | Both: meaning first, with exact words and codes still counting | An embedder |

Without an embedder, search is keyword only. With one, hybrid is the default. Override it per index with `search_mode` or per call with `mode`:

```python
index.search("ERR_402", mode="keyword")
```

**Quoted phrases must match exactly**, in every mode: `index.search('"ERR_402" retry')` only returns sections containing `ERR_402`.

### Results

`search()` returns up to `limit` results (default `top_k`, 5), best first. Each `SearchResult` holds the `chunk` (text, document, heading path, lines, metadata), its `rank` and `score`, and the parts of the score: `keyword_score`, `vector_score` and, with a [reranker](#reranking), `rerank_score`. Scores only compare within one query.

### Which mode?

Recall@5 with `bge-m3`:

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| FastAPI docs (268) | 0.86 | 0.77 | **0.88** |
| The Turing Way (262) | 0.87 | 0.88 | **0.92** |
| Needle test, 100 files | 0.58 | 0.62 | **0.68** |
| Kalvesta (91) | 0.71 | **0.98** | 0.95 |
| Kalvesta, in another language (9) | 0.11 | **1.00** | 0.89 |
| Kalvesta, exact codes (7) | 1.00 | 1.00 | 1.00 |

Hybrid is the default: it was the best on both real documentation sets and on the larger needle test, and it keeps exact matches that vector search alone loses as folders grow. On a small set like Kalvesta, vector search alone was slightly ahead. Keyword search needs no embedder and is still good when users type the docs' own words. See [Benchmarks](../benchmarks.md).

## How hybrid scores

Hybrid search adds a keyword bonus to the vector score:

```text
score = cosine similarity + keyword_weight × min(BM25 / reference score, 1)
```

The reference score is what a chunk containing every query word once would get, so the bonus says how much of the question's rare words a chunk contains. `keyword_weight` defaults to 0.3; 0 means vector only. This beat reciprocal rank fusion on our test sets, because rank fusion rewards weak keyword matches on words like "how long is the".

## Embedders

### A server with an OpenAI-style API

`OpenAICompatibleEmbedder` works with OpenAI and with local servers such as Ollama, vLLM, LM Studio or Text Embeddings Inference:

```python
from marksift import OpenAICompatibleEmbedder

# Ollama, on this machine
embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")

# OpenAI (reads OPENAI_API_KEY unless you pass api_key)
embedder = OpenAICompatibleEmbedder("text-embedding-3-small")
```

Options: `api_key`, `query_prefix` and `document_prefix` for models that need them, `max_input_tokens`, `batch_size` (32), `timeout` when indexing (120 s), `query_timeout` for a search (10 s) and `max_retries` (5).

- **API keys:** `OPENAI_API_KEY` is only sent to OpenAI. If another server needs a key, pass it as `api_key`.
- **Retries:** rate limits, server errors and dropped connections are retried with growing pauses while indexing, and once for a search query. If a refresh still fails, calling `refresh()` again in the same process does not embed the finished texts again.

### In your own process

`SentenceTransformerEmbedder` runs a model from Hugging Face inside your Python process, so text never leaves the machine. Install the `local` extra, which pulls in `sentence-transformers` and PyTorch:

```python
from marksift import SentenceTransformerEmbedder

embedder = SentenceTransformerEmbedder("BAAI/bge-m3")
```

The model downloads on first use. E5 models get their `query: ` and `passage: ` prefixes automatically. Models that need custom code only load with `trust_remote_code=True`.

### Your own

An embedder is any object with:

- `identifier`: names the model and anything else that changes the vectors, such as prefixes. When it changes, the index embeds everything again.
- `max_input_tokens`: the longest input the model reads in full, or `None`.
- `embed_documents(texts)` and `embed_query(text)`: return lists of floats.

### Choosing a model

Measured on marksift's test sets, recall@5 / MRR:

| Hybrid search, all questions | `bge-m3` (local) | `text-embedding-3-small` | `text-embedding-3-large` |
|---|:---:|:---:|:---:|
| Kalvesta (91) | 0.95 / 0.87 | 0.98 / 0.86 | **0.99 / 0.89** |
| FastAPI (268) | 0.88 / 0.75 | 0.92 / 0.80 | **0.95 / 0.84** |
| FastAPI, in their own words (125) | 0.80 / 0.64 | 0.89 / 0.76 | **0.92 / 0.79** |
| The Turing Way (262) | 0.92 / 0.81 | 0.91 / 0.81 | **0.94 / 0.83** |
| The Turing Way, in their own words (114) | 0.89 / 0.73 | 0.88 / 0.74 | **0.91 / 0.76** |

- **OpenAI's `text-embedding-3-large` was the best on every set in hybrid search**; `-small` beat `bge-m3` on FastAPI's code-heavy docs and tied on the others.
- **Hosted embedding is fast and cheap:** all three test sets (about 1.3 million tokens) cost about $0.03 with `text-embedding-3-small` and $0.17 with `-large` (December 2026 prices), and took under two minutes per model.
- **`bge-m3` runs locally** and is free; nothing leaves your machine. It is about as good on prose.
- `-large` vectors have 3,072 dimensions, twice those of `-small`; the index file was about 1.5 times as big.
- For docs in several languages, or questions in another language than the docs, use a multilingual model such as `bge-m3` or `intfloat/multilingual-e5-base`. Many small models are mainly English.
- Embedding happens once per chunk; with an index file, only changed chunks are embedded again.
- `pip install "marksift[fast]"` adds numpy, which speeds up vector search in large folders.

## Reranking

Search scores each chunk without reading it together with the question. A **reranker** (a cross-encoder) does: it reads the question and one chunk at a time and scores how well the chunk answers it. That is too slow for every chunk, so marksift reranks only the best candidates of the normal search:

```text
question -> hybrid search -> top 20 candidates -> reranker -> best 5
```

```python
from marksift import Index, SentenceTransformerReranker

index = Index(
    "docs",
    embedder=embedder,
    reranker=SentenceTransformerReranker("BAAI/bge-reranker-v2-m3"),
    rerank_candidates=20,  # default
)
```

- Everything uses it: `search()`, `context()`, the `search` tool and the MCP server (`--reranker`).
- Filters and quoted phrases apply before reranking.
- `SearchResult.score` becomes the reranker's score; `keyword_score` and `vector_score` keep the search's own.
- `SentenceTransformerReranker` runs in your process and needs the `local` extra. `BAAI/bge-reranker-v2-m3` is multilingual and about 2.3 GB; it downloads on first use.
- For a hosted reranker, implement the `Reranker` protocol: an `identifier` and `rerank(query, texts)`, returning one score per text.

Measured with `bge-m3` and `BAAI/bge-reranker-v2-m3`, 20 candidates, on the third of each question set that was not used to choose settings (recall@5 / MRR):

| Held-back questions | Hybrid | Hybrid + reranker |
|---|:---:|:---:|
| Kalvesta (26) | 0.94 / 0.89 | **1.00 / 0.93** |
| FastAPI (91) | 0.89 / 0.75 | **0.92 / 0.81** |
| FastAPI, in their own words (43) | 0.84 / 0.66 | **0.88 / 0.77** |
| The Turing Way (87) | 0.92 / 0.81 | **0.97 / 0.90** |
| The Turing Way, in their own words (34) | 0.88 / 0.71 | **0.97 / 0.93** |

The reranker mainly moves the right section to the top, and helps most with questions in other words than the docs. The cost is time: on a MacBook Air (Apple GPU), reranking 20 candidates took 1 s per search on short chunks and about 4 s on FastAPI's and The Turing Way's longer ones. A server GPU is much faster. Use it where answers matter more than milliseconds, and measure on your own hardware.
