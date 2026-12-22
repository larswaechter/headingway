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

headingway is a library, not a framework: your app keeps the model, the prompt and the loop. headingway indexes the docs, provides the tools and runs the tool calls.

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

This uses keyword search, which needs no model but only finds the exact words: "refund" does not find "Refunds", and "guarantee" does not find "Warranty". Add an embedder to search by meaning too:

```python
from headingway import OpenAICompatibleEmbedder

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")  # Ollama
index = Index("path/to/docs", embedder=embedder, index_path="docs.sqlite")
```

To limit what a user may see, give their session a [filter](guides/filters.md) on your files' frontmatter, such as `index.session(filters={"audience": "public"})`. Files without that field are then hidden.

## Example answer

`gpt-5.6-luna` on the docs of [Kalvesta](benchmarks.md#test-sets), a company we made up for testing. The answer needs two files and cites both:

```text
Question:  How many API requests per minute can I make on the free plan, and what status
           code do I get above that?

Search:    free plan API requests per minute status code rate limit exceeded

Answer:    The free Seedling plan allows 60 API requests per minute. Requests above that
           limit receive an HTTP 429 status code, along with a Retry-After header indicating
           how many seconds to wait. [cloud/plans.md#plan-overview] [cloud/api.md#rate-limits]
```

Your app can [check these sources and turn them into links](guides/citations.md). The [example chats](examples.md) show the whole loop.

## What is agentic RAG?

**RAG** (retrieval-augmented generation) lets a language model answer from your documents instead of from memory: find the relevant passages, put them into the prompt, and let the model answer from them. Classic RAG searches **once**, with the user's question, before the model starts. If that one search misses, the answer is wrong.

**Agentic RAG** gives the model the search itself, as tools. The model decides what to look for, reads the results, and searches again with other words, looks at the table of contents or reads a whole section until it has what it needs. A question like *"Which firmware raised the sensor limit, and which error appears above it?"* can become two searches in two files, and the answer cites both.

headingway provides those tools for markdown docs: `search`, `outline` and `read`.

## Search quality

How much of the text that answers a question is in the top 5 results (recall@5), with `bge-m3` as the embedder:

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| Kalvesta, 91 hand-written questions | 0.71 | **0.98** | 0.95 |
| FastAPI docs, 268 generated questions | 0.85 | 0.78 | **0.90** |
| The Turing Way, 262 generated questions | 0.87 | 0.88 | **0.94** |
| WixQA, 400 customer support questions | 0.38 | 0.57 | **0.58** |

WixQA is scored differently, by article, so don't compare it with the others. [Benchmarks](benchmarks.md) has all results with their dates and commits, and `headingway eval` [measures your own docs](guides/evaluation.md).

## Features

- **Markdown first:** chunks follow your headings; tables, code blocks and frontmatter stay intact.
- **Keyword, vector or hybrid search**, with optional reranking.
- **Any model and embedder**, including local ones.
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
