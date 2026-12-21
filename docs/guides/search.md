# Search and embedders

## Search modes

| Mode | Finds | Needs |
|---|---|---|
| `keyword` | Sections containing the query's words (BM25) | Nothing |
| `vector` | Sections with the same meaning, in other words or another language | An embedder |
| `hybrid` | Both: meaning first, with exact words and codes still counting | An embedder |

Without an embedder, search is keyword only. With one, hybrid is the default. Override it per index with `search_mode` or per call with `mode`:

```python
index.search("ERR_402", mode="keyword")
```

**Quoted phrases must match exactly**, in every mode: `index.search('"ERR_402" retry')` only returns sections containing `ERR_402`.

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

# OpenAI (reads the key from the api_key argument or OPENAI_API_KEY)
embedder = OpenAICompatibleEmbedder("text-embedding-3-small")
```

Options: `api_key`, `query_prefix` and `document_prefix` for models that need them, `max_input_tokens`, `batch_size` (32) and `timeout` (120 s).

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

- For docs in several languages, or questions in another language than the docs, use a multilingual model such as `bge-m3` or `intfloat/multilingual-e5-base`. Many small models are mainly English.
- Embedding happens once per chunk; with an index file, only changed chunks are embedded again.
- `pip install "marksift[fast]"` adds numpy, which speeds up vector search in large folders.

## Measured

Recall@5 with `bge-m3` on the Kalvesta test set (91 answerable questions):

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| All | 0.71 | 0.98 | 0.95 |
| Paraphrased | 0.46 | 0.96 | 0.88 |
| Another language | 0.11 | 1.00 | 0.89 |
| Exact codes | 1.00 | 1.00 | 1.00 |

Hybrid is the default because it keeps exact matches that vector search alone loses as folders grow: on a larger generated set (100 files) it beats both, 0.68 against 0.62 and 0.58. See [Benchmarks](../benchmarks.md).
