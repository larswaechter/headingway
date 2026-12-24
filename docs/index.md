# headingway

**Navigate knowledge.**

Agentic RAG over your markdown files: a Python library that gives your AI app tools to search, browse and read your docs, and cite their sources. It works with the model and loop you already have.

!!! note "Early development"
    headingway is not on PyPI yet. Install it from GitHub, as shown in [Getting started](getting-started.md). Names may still change before 0.1.

## Who is it for?

Building a chatbot, in-app help or an internal assistant on your own docs? Add headingway to your backend and plug its tools into the model call your app already makes. It takes care of chunking, search, access filters and citations.

- **Your app decides what each user may see**, and the model cannot widen it.
- **Answers you can trace:** every result comes with its source, and headingway spots citations to sources the model never received.
- **Measured, not guessed:** `headingway eval` shows how often search finds the right section in your own docs.

headingway is a library, not a framework: your app keeps the model, the prompt and the loop. headingway indexes the docs, provides the tools and runs the tool calls. See [how it differs from other RAG tools](limits.md#how-does-headingway-differ-from-other-rag-tools).

## Quick start

```sh
pip install "git+https://github.com/larswaechter/headingway.git"
```

```python
from headingway import Index

index = Index("path/to/docs")  # a folder of markdown files

# Search it yourself:
for result in index.search("reset the hub"):
    print(result.chunk.id, round(result.score, 2))

# Or give your model the tools:
session = index.session()
tools = session.openai_responses_tools()  # or openai_tools(), anthropic_tools()

# When the model calls a tool, run it and send result.content back:
result = session.execute("search", {"query": "reset the hub"})
print(result.content)
```

This uses keyword search, which needs no model but only finds the words you type, in singular or plural: "refund" finds "Refunds", but "guarantee" does not find "Warranty". Add an embedder to search by meaning too:

```python
from headingway import OpenAICompatibleEmbedder

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")  # Ollama
index = Index("path/to/docs", embedder=embedder, index_path="docs.sqlite")
```

To limit what a user may see, give their session a [filter](guides/filters.md) on your files' frontmatter, such as `index.session(filters={"audience": "public"})`. Files without that field are then hidden.

## Example answer

`gpt-5.6-luna` on the docs of [Kalvesta](benchmarks.md#test-sets), a company we made up for testing. The first search explains the error, so the model searches again for the limit and reads three sections before it answers:

```text
Question:  My app shows error BL-307. Which hub and firmware let me keep all my 22 sensors?

Search:    "BL-307" 22 sensors hub firmware
           → support/error-codes.md#sensors
Search:    22 sensors hub firmware sensor limit
           → products/firmware.md#current-release-513 and 9 more
Read:      products/firmware.md#current-release-513
           products/brimloop-hub.md#specifications
           support/error-codes.md#sensors

Answer:    To keep all 22 sensors, use:
           - Hub: Brimloop BH-3
           - Firmware: 5.1.3 or later—this raises the BH-3 limit from 20 to 24 sensors.
             [products/firmware.md#current-release-513]
           The BH-3 supports up to 24 sensors, while BL-307 indicates that the sensor limit
           has been exceeded. [products/brimloop-hub.md#specifications]
           [support/error-codes.md#sensors]
```

Your app can [check these sources and turn them into links](guides/citations.md). The [example chats](examples.md) show the whole loop.

## What is agentic RAG?

**RAG** (retrieval-augmented generation) lets a language model answer from your documents instead of from memory: find the relevant passages, put them into the prompt, and let the model answer from them. Classic RAG searches **once**, with the user's question, before the model starts. If that one search misses something, the model cannot look again.

**Agentic RAG** gives the model the search itself, as tools. The model decides what to look for, reads the results, and searches again with other words, looks at the table of contents or reads a whole section until it has what it needs. A question like *"Which firmware raised the sensor limit, and which error appears above it?"* can become two searches in two files, and the answer cites both.

headingway provides those tools for markdown docs: `search`, `outline` and `read`.

**You can switch between both on the same index:** `index.session()` gives the model the tools, [`index.context()`](guides/context.md) searches once and returns the best results for your prompt.

**Is it worth it?** `gpt-5.6-luna` answered 100 customer support questions (WixQA) both ways:

| | Agentic RAG | Classic RAG |
|---|:---:|:---:|
| Correct answers | **75%** | 55% |
| Wrong answers | **2%** | 19% |
| Median seconds per question | 8.4 | **2.8** |
| Model cost per 1,000 questions | $1.31 | **$0.44** |

More correct answers, for about three times the cost and time. This is one model on one set of articles, and it checked the answers itself. Giving classic RAG more text narrows the gap a little: see [the full comparison](benchmarks.md#agentic-vs-classic-rag). For simple questions, classic RAG can be enough.

## Search quality

How much of the text that answers a question is in the top 5 results (recall@5), with `bge-m3` as the embedder:

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| Kalvesta, 91 hand-written questions | 0.77 | **0.98** | 0.95 |
| FastAPI docs, 268 generated questions | **0.90** | 0.78 | 0.88 |
| The Turing Way, 262 generated questions | 0.87 | 0.88 | **0.95** |
| WixQA, 400 customer support questions | 0.48 | 0.57 | **0.58** |

WixQA is scored differently, by article, so don't compare it with the others. [Benchmarks](benchmarks.md) has all results with their dates and commits, and `headingway eval` [measures your own docs](guides/evaluation.md).

## Features

- **Markdown first:** chunks follow your headings; tables, code blocks and frontmatter stay intact.
- **Keyword, vector or hybrid search**, with optional reranking.
- **Your choice of model and embedder**, hosted or local. The tools need a model with tool calling.
- **Citations:** every result carries a reference to its section, so answers can link to their sources.
- **Tools for your agent:** `search`, `outline` and `read`, for your own model loop or over MCP.
- **Access control with filters** on frontmatter and paths, which the model can narrow but never widen.
- **Light:** two dependencies, in memory or one SQLite file.
- **Measurable:** retrieval metrics, a search log for questions your docs answer badly, and OpenTelemetry tracing.

## Next steps

<div class="grid cards" markdown>

- **[Getting started](getting-started.md)**

    Install headingway and run your first search in a few minutes.

- **[Model loop](guides/model-loop.md)**

    The main way to use headingway: tools for OpenAI-compatible or Anthropic models.

- **[How it works](how-it-works.md)**

    Chunks, heading paths, references and what the tools return.

- **[Web app](guides/web-app.md)**

    One index for all requests, filters per user, refreshes in the background.

- **[MCP server](guides/mcp.md)**

    Give Claude Code, Cursor and other MCP clients your docs.

</div>
