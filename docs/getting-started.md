# Getting started

## Install

headingway needs Python 3.10 or newer. It is not on PyPI yet, so install it from GitHub:

```sh
pip install "git+https://github.com/larswaechter/headingway.git"
```

The core has two dependencies, `markdown-it-py` and `PyYAML`. Optional extras add more:

| Extra | Adds |
|---|---|
| `local` | Embedding models and rerankers running in your own process (`sentence-transformers`) |
| `fast` | numpy, for much faster vector search. Recommended with any embedder |
| `mcp` | The [MCP server](guides/mcp.md) for Claude Code, Cursor and others (Python 3.11+) |
| `otel` | [OpenTelemetry tracing](guides/observability.md) |

```sh
pip install "headingway[local,mcp] @ git+https://github.com/larswaechter/headingway.git"
```

## Run your first search

Point an `Index` at a folder of markdown files. Without an embedder, headingway uses keyword search (BM25), so no model is needed:

```python
from headingway import Index

index = Index("path/to/docs")

for result in index.search("card settings"):
    print(result.rank, result.chunk.id, result.chunk.heading_path)
```

The index reads the folder on first use. Each result holds a `chunk` with its text, document, heading path and line numbers, plus its `score`. See [How it works](how-it-works.md) for what a chunk is.

The same from the command line:

```sh
headingway search path/to/docs "card settings"
```

Then check your docs for problems, such as files that can't be read, broken frontmatter or pages without text:

```sh
headingway check path/to/docs
```

See [`headingway check`](reference/cli.md#headingway-check) for everything it finds.

## Search by meaning

Keyword search only finds the words you type, in the form you type them: "refund" does not find "Refunds". Nor does it know synonyms: "How long is the guarantee?" does not find a section called "Warranty". Add an embedder for **hybrid search**, which combines meaning and exact words:

```python
from headingway import Index, OpenAICompatibleEmbedder

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index("path/to/docs", embedder=embedder)

index.search("how long is the guarantee?")  # finds the "Warranty" section
```

This uses [Ollama](https://ollama.com) with `bge-m3` (`ollama pull bge-m3`). Any server with an OpenAI-style `/embeddings` endpoint works, and so do models running in your own process. See [Search and embedders](guides/search.md).

## Keep the index in a file

By default the index lives in memory and is rebuilt on every start, which means embedding every chunk again. Pass `index_path` to keep it in one SQLite file:

```python
index = Index("path/to/docs", embedder=embedder, index_path="docs.sqlite")
```

Later starts load the file in a fraction of a second, and `index.refresh()` only processes files that changed.

## Connect your model

The main way to use headingway is to hand its tools to the model your app already calls:

```python
session = index.session()
tools = session.openai_responses_tools()  # or openai_tools(), anthropic_tools()

# for each tool call the model makes, run it and send result.content back:
result = session.execute(name, arguments)  # arguments as a JSON string or a dict
```

[Model loop](guides/model-loop.md) shows complete loops for OpenAI, Ollama and Anthropic.

## Next steps

- [How it works](how-it-works.md): chunks, references and the three tools
- [Filters and access control](guides/filters.md): show each user only what they may see
- [Examples](examples.md): complete chats with Ollama and OpenAI
- [Troubleshooting](troubleshooting.md): empty results, embedder errors and index files
- The [tour notebook](https://github.com/larswaechter/headingway/blob/main/examples/notebook/headingway_tour.ipynb) goes from the first search to answers from a local model, with every output saved
