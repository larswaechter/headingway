# Search and embedders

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

**Quoted phrases must appear in the text**, in every mode: `index.search('"ERR_402" retry')` only returns sections containing `ERR_402`. Upper and lower case and line breaks don't matter, and with an embedder a phrase also matches inside a longer word: `"ERR_40"` finds `ERR_402`. Only straight double quotes count. If a user's question contains quotes, they apply too, so remove them first if you don't want that. [`context()`](context.md#when-something-goes-wrong) searches again without them when nothing matches.

### Results

`search()` returns up to `limit` results (default `top_k`, 5), best first. Each `SearchResult` holds the `chunk` (text, document, heading path, lines, metadata), its `rank` and `score`, and the parts of the score: `keyword_score`, `vector_score` and, with a [reranker](#reranking), `rerank_score`. Scores only compare within one query.

### Which mode?

Recall@5 with `bge-m3`:

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| FastAPI docs (268) | 0.85 | 0.78 | **0.90** |
| The Turing Way (262) | 0.87 | 0.88 | **0.94** |
| Needle test, 100 files | 0.58 | 0.62 | **0.68** |
| Kalvesta (91) | 0.71 | **0.98** | 0.95 |
| Kalvesta, in another language (9) | 0.11 | **1.00** | 0.89 |
| Kalvesta, exact codes (7) | 1.00 | 1.00 | 1.00 |

Hybrid is the default: it was the best on both real documentation sets and on the larger needle test, and it keeps exact matches that vector search alone loses as folders grow. On a small set like Kalvesta, vector search alone was slightly ahead. Keyword search needs no embedder and is still good when users type the docs' own words. See [Benchmarks](../benchmarks.md).

## How hybrid scores

Hybrid search combines both searches with **weighted score fusion**: it adds a keyword bonus to the vector score.

```text
score = cosine similarity + keyword_weight × min(BM25 / reference score, 1)
```

The reference score is what a chunk containing every query word once would get, so the bonus says how much of the question's rare words a chunk contains. `keyword_weight` defaults to 0.3; 0 means vector only.

### Reciprocal rank fusion

If you prefer reciprocal rank fusion (RRF), the method many other search tools use, turn it on with `fusion`:

```python
index = Index("docs", embedder=embedder, fusion="rrf")
```

It adds up `1 / (60 + rank)` from the keyword and the vector results. `keyword_weight` then weighs the keyword part and defaults to 1, equal weights.

**We recommend the default, weighted score fusion (`fusion="score"`).** It ranked the right section higher on all our test sets (recall@5 / MRR, `bge-m3`):

| Questions | `score` (default) | `rrf` |
|---|:---:|:---:|
| Kalvesta (91) | **0.95 / 0.87** | 0.86 / 0.76 |
| FastAPI docs (268) | **0.90 / 0.77** | 0.86 / 0.72 |
| The Turing Way (262) | **0.94 / 0.82** | 0.91 / 0.78 |

RRF only looks at ranks, so a section that merely shares words like "how long is the" with the question counts as much as a real match. With OpenAI's `text-embedding-3-small`, the default was ahead too, except for recall on The Turing Way, where the two were level. To compare them on your own docs, run [`marksift eval`](evaluation.md) once with `--fusion rrf` and once without.

**RRF scores are small:** at most about 0.033 with equal weights. They follow from the ranks alone, so they say little about how well a section matches: don't use them for `min_score` or to look for weak searches in the [search log](observability.md#search-log). `keyword_score` and `vector_score` still hold the scores of both searches.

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

- **API keys:** `OPENAI_API_KEY` is only sent to OpenAI. If another server needs a key, pass it as `api_key`, or on the command line with `--embedder-key-env`.
- **Retries:** rate limits, server errors and dropped connections are retried with growing pauses while indexing, and once for a search query. A server that cannot be reached or does not answer in time fails at once. If a refresh still fails, calling `refresh()` again in the same process does not embed the finished texts again.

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
- `embed_documents(texts)`: returns one list of floats per text, in order.
- `embed_query(text)`: returns one list of floats.

```python
from marksift import EmbeddingError


class MyEmbedder:
    identifier = "my-model-v1"
    max_input_tokens = 8000

    def __init__(self, client):
        self.client = client  # your provider's client

    def embed_documents(self, texts):
        return self._embed(texts, "document")

    def embed_query(self, text):
        return self._embed([text], "query")[0]

    def _embed(self, texts, kind):
        try:
            return self.client.embed(list(texts), kind)
        except Exception as exc:
            raise EmbeddingError(str(exc)) from exc
```

Raise `EmbeddingError` when it fails: the `search` tool falls back to keywords only for that error. Retries are up to you.

### Choosing a model

In short, from tests on three sets of docs ([all numbers](../benchmarks.md#other-embedders)):

- **OpenAI's `text-embedding-3-large` was the best on every set in hybrid search**; `-small` beat `bge-m3` on FastAPI's code-heavy docs and tied on the others.
- **Hosted embedding is fast and cheap:** all three test sets (about 1.3 million tokens) cost about $0.03 with `text-embedding-3-small` and $0.17 with `-large` (December 2026 prices), and took under two minutes per model.
- **`bge-m3` runs locally** and is free; nothing leaves your machine. It is about as good on prose.
- `-large` vectors have 3,072 dimensions, twice those of `-small`; the index file was about 1.5 times as big.
- For docs in several languages, or questions in another language than the docs, use a multilingual model such as `bge-m3` or `intfloat/multilingual-e5-base`. Many small models are mainly English.
- Embedding happens once per chunk; with an index file, only changed chunks are embedded again.
- Install the `fast` extra with any embedder. It adds numpy, which makes vector search many times faster:

    ```sh
    pip install "marksift[fast] @ git+https://github.com/larswaechter/marksift.git"
    ```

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
- For a hosted reranker, implement the `Reranker` protocol: an `identifier` and `rerank(query, texts)`, returning one score per text, higher for better:

    ```python
    class HostedReranker:
        identifier = "my-reranker"

        def __init__(self, client):
            self.client = client  # your provider's client

        def rerank(self, query, texts):
            try:
                return self.client.scores(query, list(texts))
            except Exception:
                return [0.0] * len(texts)  # equal scores keep the search's order
    ```

    An error raised in `rerank()` makes the search fail; there is no fallback as for embedders.

**Does it help?** That depends on your docs and questions, so measure it before you turn it on ([all numbers](../benchmarks.md#reranking)). With `BAAI/bge-reranker-v2-m3`:

- **On our own three test sets,** it raised recall@5 by 0.03 to 0.09 and MRR by 0.04 to 0.22. It mainly moved the right section to the top, and helped most with questions in other words than the docs.
- **On 400 real support questions,** with a stronger embedder, it found no more of the right articles, and with vector search it ranked them worse.

The cost is time: every search also runs the reranker on all candidates. How long that takes depends on the hardware, the model and the length of the chunks; a GPU helps a lot. Use it where answers matter more than speed, and measure it on the hardware you will run it on.

### Noticing that the docs have no answer

Search always returns its best matches, even when the docs don't cover the question. If your reranker's scores mean the same for every question, such as the probabilities of a [decision model](decision-models.md), `min_score` can drop the weak ones:

```python
session = index.session(min_score=0.5)  # the search tool and session.context()
context = index.context(question, min_score=0.5)  # classic RAG
```

If nothing is left, the model is told that nothing was found, instead of getting sections that don't answer the question.

- **Choose the limit on your own questions,** including some your docs can't answer. A limit that is too high hides good sections, and the right one differs between models and docs.
- **Not every reranker suits this.** In our tests, `bge-reranker-v2-m3` sorted well but scored some right sections close to 0, so no limit worked.
- **Watch what is dropped:** steps report it as [`below_min_score`](observability.md).
- **Returning equal scores when the reranker fails,** as in the example above, can fall below the limit and look like "not in the docs". Raise the error instead.
- **Without a reranker,** leave it off: the search's own scores don't compare across questions. If the embedder fails, a session ignores the limit, because keyword scores are on another scale.
