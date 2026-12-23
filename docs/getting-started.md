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

Create a folder `docs` with one file, `support.md`:

```markdown
# Customer support

## Shipping

Orders are dispatched within two business days.

## Refunds

Customers can request a refund within 30 days of receiving their order.

## Warranty

All devices come with a two-year warranty.
```

Then point an `Index` at the folder. Without an embedder, headingway uses keyword search (BM25), so no model is needed:

```python
from headingway import Index

index = Index("docs")

for result in index.search("request refund"):
    print(result.rank, result.chunk.section_id, result.chunk.heading_path)
```

```text
1 support.md#refunds ('Customer support', 'Refunds')
```

The index reads the folder on first use. Each result holds a `chunk` with its text, document, heading path and line numbers, plus its `score`. See [How it works](how-it-works.md) for what a chunk is.

The same from the command line:

```sh
headingway search docs "request refund"
```

When you switch to your own docs, check them for problems first, such as files that can't be read, broken frontmatter or pages without text:

```sh
headingway check docs
```

See [`headingway check`](reference/cli.md#headingway-check) for everything it finds.

## Search by meaning

Keyword search only finds the words you type, in the form you type them: "refund" does not find "Refunds". Nor does it know synonyms: "How long is the guarantee?" does not find a section called "Warranty". Add an embedder for **hybrid search**, which combines meaning and exact words:

```python
from headingway import Index, OpenAICompatibleEmbedder

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index("docs", embedder=embedder)

index.search("how long is the guarantee?")  # finds the "Warranty" section
```

This uses [Ollama](https://ollama.com) with `bge-m3` (`ollama pull bge-m3`). Any server with an OpenAI-style `/embeddings` endpoint works, and so do models running in your own process. See [Search and embedders](guides/search.md).

## Keep the index in a file

By default the index lives in memory and is rebuilt on every start, which means embedding every chunk again. Pass `index_path` to keep it in one SQLite file:

```python
index = Index("docs", embedder=embedder, index_path="docs.sqlite")
```

Later starts load the file instead of embedding everything again, and `index.refresh()` only processes files that changed.

## Choose how to use it

| Call | Use it to | Your model |
|---|---|---|
| `index.search()` | Build a search page or your own logic | None needed |
| [`index.context()`](guides/context.md) | Add the best results to a prompt (classic RAG) | Any |
| [`index.session()`](guides/model-loop.md) | Let the model search and read by itself (agentic RAG) | Needs tool calling |

To use headingway from Claude Code, Cursor and similar apps, set up the [MCP server](guides/mcp.md).

## Try the tools

A session gives the model three tools: `search`, `outline` and `read`. You can call them yourself to see what the model gets:

```python
session = index.session()

print(session.execute("outline", {}).content)
print(session.execute("read", {"path": "support.md#refunds"}).content)
```

```text
support.md
  Customer support [support.md#customer-support]
    Shipping [support.md#shipping]
    Refunds [support.md#refunds]
    Warranty [support.md#warranty]
<document ref="support.md#refunds" heading="Customer support > Refunds" part="1/1">
## Refunds

Customers can request a refund within 30 days of receiving their order.
</document>
```

## Connect your model

The main way to use headingway is to hand these tools to the model your app already calls:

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
