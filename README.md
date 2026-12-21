<div align="center">

# 🔎 marksift

**Agentic RAG over your markdown files.**<br>
A Python library that lets AI apps and agents search, browse and read your docs, and cite their sources.

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Status: early development](https://img.shields.io/badge/status-early%20development-orange)

</div>

> [!NOTE]
> 🚧 marksift is in early development and not on PyPI yet. Retrieval (search, tools, storage) works today; a built-in `Assistant` that writes full answers comes later. See [DESIGN.md](DESIGN.md) for the plan.

---

## ✨ Features

- 📂 **Markdown first:** splits documents at headings, keeps tables and code blocks whole, and reads YAML frontmatter as metadata
- 🔤 **Keyword, vector or hybrid search:** BM25 out of the box, search by meaning with any embedder, and hybrid by default so exact codes like `BL-307` still win
- 🤖 **Agentic tools:** `search`, `outline` and `read` for your own model loop, in OpenAI, Anthropic and JSON Schema format
- 🏷️ **Metadata filters:** restrict search by tags, language, dates or paths; the model can only narrow what your app allows
- 💾 **In memory or one SQLite file:** the index file keeps vectors too, so restarts only re-embed changed files
- 🏠 **Runs locally:** works with Ollama, LM Studio and vLLM, or Hugging Face models in-process
- 📏 **Measurable:** an evaluation kit with recall@k and MRR, a needle-in-a-haystack test and a synthetic test corpus
- 🪶 **Light:** two runtime dependencies (`markdown-it-py`, `pyyaml`); everything else is optional

## 🏗️ How it works

```mermaid
flowchart TB
    sources["📂 <b>Sources</b><br/>folders · files · text · your own"]
    chunker["⚙️ <b>Markdown chunker</b><br/>frontmatter · heading tree · chunks"]
    embedder["🧠 <b>Embedder</b> (optional)<br/>Ollama · OpenAI · Hugging Face"]
    store["💾 <b>Store</b><br/>in memory or one SQLite file<br/>keyword index · vectors · sections"]

    subgraph app["🔎 Your app"]
        direction LR
        search["<b>search()</b><br/>keyword · vector · hybrid"]
        context["<b>context()</b><br/>top results for a prompt"]
        session["<b>session()</b><br/>tools: search · outline · read"]
    end

    model["🤖 <b>Your model loop</b><br/>OpenAI · Anthropic · Ollama"]
    hooks["📈 <b>Hooks</b><br/>SearchLog · OpenTelemetry"]

    sources --> chunker
    chunker --> store
    chunker -. chunks .-> embedder
    embedder -. vectors .-> store
    store --> app
    context --> model
    session <-->|tool calls| model
    app -.-> hooks
```

1. **Sources** load markdown files and their frontmatter. Only new and changed files are processed again on each refresh.
2. **The chunker** builds a tree from the headings and splits each section into chunks that never cross a heading. Each chunk starts with its heading path, such as `Error codes > Sensors`.
3. **An optional embedder** turns chunks into vectors for search by meaning.
4. **The store** keeps chunks, vectors and the keyword index in memory, or in one SQLite file.
5. **Your app** searches directly, adds `context()` to a prompt, or gives a model the `search`, `outline` and `read` tools through a `session()`, with your filters and limits applied.
6. **Hooks** report every search and tool call, for logging and tracing.

## 🚀 Quick start

```sh
git clone https://github.com/larswaechter/marksift.git
cd marksift
pip install -e .
```

Search a folder from the command line, no model needed:

```sh
marksift info path/to/docs
marksift search path/to/docs "card settings" --filter tags=billing
```

Or from Python:

```python
from marksift import Index

index = Index("path/to/docs")
for result in index.search("card settings", filters={"lang": "en"}):
    print(result.rank, result.chunk.id, result.chunk.heading_path)
```

## 🧠 Search by meaning

Add an embedder and search becomes hybrid: vector similarity plus a weighted keyword score.

```python
from marksift import Index, OpenAICompatibleEmbedder

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index("path/to/docs", embedder=embedder, index_path="docs.sqlite")

index.search("how long is the guarantee?")  # hybrid: finds the "Warranty" section
index.search("BL-307", mode="keyword")  # or "vector"
```

| Embedder | Use it for |
|---|---|
| `OpenAICompatibleEmbedder` | Ollama, OpenAI, LM Studio, vLLM and other `/embeddings` servers |
| `SentenceTransformerEmbedder` | Hugging Face models in-process: `pip install "marksift[local]"` |
| Your own class | anything with `embed_documents()` and `embed_query()` |

💡 `index_path` keeps the whole index in one SQLite file, so the next start takes a fraction of a second instead of re-embedding everything. `pip install "marksift[fast]"` adds numpy for large folders.

## 🛠️ Use it in your own model loop

You keep your model call and your loop. marksift provides the tools and runs the tool calls:

```python
session = index.session(filters={"audience": {"not": "internal"}}, max_searches=5)
tools = session.openai_tools()  # or anthropic_tools(), json_schema_tools()

# for each tool call the model makes:
result = session.execute(call.function.name, call.function.arguments)
messages.append({"role": "tool", "tool_call_id": call.id, "content": result.content})
```

| Tool | What the model can do |
|---|---|
| `search` | find passages by keyword or meaning, within your filters |
| `outline` | see the heading tree of a folder, document or section |
| `read` | read a whole section or document, in parts if it is long |

Prefer a single model call without tools? `index.context()` searches once and formats the top results with their sources, within a token budget:

```python
context = index.context("How long is the warranty?", history=messages, max_tokens=3000)
messages.append({"role": "user", "content": f"{context}\n\nQuestion: How long is the warranty?"})
```

Search and time limits stop runaway loops. Each result carries a source the model can cite, such as `[support/error-codes.md#sensors]`.

### 🦙 Try it with a local model

[examples/ollama_chat](examples/ollama_chat/) is a complete chat in under 130 lines:

```sh
ollama pull qwen3:8b && ollama pull bge-m3
pip install -e . --group examples
python examples/ollama_chat/ollama_chat.py benchmarks/kalvesta/docs --embedder bge-m3
```

### 🔌 Use it from Claude Code, Cursor and other MCP clients

`marksift mcp` serves the same `search`, `outline` and `read` tools over MCP (`pip install "marksift[mcp]"`, Python 3.11+). For Claude Code:

```sh
claude mcp add docs -- marksift mcp ./docs --index docs.sqlite --embedder bge-m3
```

`--filter` hides documents from the model, for example `--filter '{"audience": {"not": "internal"}}'`.

## 📊 Measured, not guessed

[Kalvesta](benchmarks/kalvesta/) is a made-up company with 17 markdown files and 99 questions, so a model can't answer from what it learned in training. Recall@5 with `bge-m3`:

| | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| Kalvesta, 91 answerable questions | 0.71 | **0.98** | 0.95 |
| Needle test, 100 files | 0.58 | 0.62 | **0.68** |
| Needle test, same wording as the docs | **1.00** | 0.89 | **1.00** |

Check retrieval on your own docs with `marksift.evaluation`: write questions with the text a good result must contain, and get recall@k, hit rate and MRR. See [benchmarks/](benchmarks/).

### 🕳️ Find gaps in your docs

`SearchLog` records every search, including the model's, and shows which queries found nothing or only weak matches, and how often each was asked:

```python
log = SearchLog("searches.jsonl")
index = Index("path/to/docs", embedder=embedder, capture_content=True)
index.on_event(log)
...
print(log.report())
```

### 🔭 OpenTelemetry

Send every search and tool call as a span to Langfuse, Arize Phoenix, Grafana or any other OpenTelemetry backend (`pip install "marksift[otel]"`):

```python
from marksift.telemetry import OpenTelemetryHook

index.on_event(OpenTelemetryHook())
```

## 🗺️ Roadmap

- [x] Sources, heading-aware chunking, metadata filters
- [x] Keyword, vector and hybrid search
- [x] In-memory index and SQLite index file
- [x] Tools for your own model loop: `search`, `outline`, `read`
- [x] Evaluation kit, needle test, Kalvesta corpus
- [x] Context helper: top results formatted for your prompt, no agent loop
- [x] Search log and OpenTelemetry export
- [ ] 📦 Release 0.1 on PyPI
- [ ] 🤖 `Assistant` with OpenAI-compatible and Anthropic adapters, conversation history, streaming and a `marksift ask` command (0.2)
- [ ] 🔗 Following links and wikilinks (0.2)
- [ ] 🏎️ Vector index for very large folders, reranking (0.3)

## 🧑‍💻 Development

```sh
python -m venv .venv
source .venv/bin/activate
pip install -e . --group dev
pytest
ruff check . && ruff format --check .
```

## 📄 License

[MIT](LICENSE) © 2026 Lars Wächter
