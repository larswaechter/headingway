# marksift

**Agentic RAG over your markdown files.** A Python library that lets AI apps and agents search, browse and read your docs, and cite their sources, so you don't have to build your own RAG.

!!! note "Early development"
    marksift is not on PyPI yet. Install it from GitHub, as shown in [Getting started](getting-started.md). Names may still change before 0.1.

## Who is it for?

Building a chatbot, in-app help or an internal assistant on your own docs? Instead of building your own RAG, add marksift to your backend and plug its tools into the model call your app already makes.

- **Your app decides what each user may see**, and the model cannot widen it.
- **Every answer comes with sources** your app can link to.
- **Any model and embedder**, including local ones.

marksift is a library, not a framework: your app keeps the model, the prompt and the loop. marksift indexes the docs, provides the tools and runs the tool calls.

## What is agentic RAG?

**RAG** (retrieval-augmented generation) lets a language model answer from your documents instead of from memory: find the relevant passages, put them into the prompt, and let the model answer from them. Classic RAG searches **once**, with the user's question, before the model starts. If that one search misses, the answer is wrong.

**Agentic RAG** gives the model the search itself, as tools. The model decides what to look for, reads the results, and searches again with other words, looks at the table of contents or reads a whole section until it has what it needs. A question like *"Which firmware raised the sensor limit, and which error appears above it?"* can become two searches in two files, and the answer cites both.

marksift provides those tools for markdown docs: `search`, `outline` and `read`.

## Features

- **Markdown first:** chunks follow your headings; tables, code blocks and frontmatter stay intact.
- **Keyword, vector or hybrid search** with any embedder, local or hosted.
- **Tools for your agent:** `search`, `outline` and `read`, for your own model loop or over MCP.
- **Access control with filters** on frontmatter and paths, which the model can narrow but never widen.
- **Light:** two dependencies, in memory or one SQLite file.
- **Measurable:** retrieval metrics, a search log for questions your docs answer badly, and OpenTelemetry tracing.

## A first look

```python
from marksift import Index

index = Index("path/to/docs")
session = index.session(filters={"audience": "public"})

tools = session.openai_tools()  # pass these with your model call
# for each tool call the model makes:
result = session.execute(call.function.name, call.function.arguments)
```

## Where to go next

<div class="grid cards" markdown>

- **[Getting started](getting-started.md)**

    Install marksift and run your first search in a few minutes.

- **[Use it in your model loop](guides/model-loop.md)**

    The main way to use marksift: tools for OpenAI-compatible or Anthropic models.

- **[How it works](how-it-works.md)**

    Chunks, heading paths, references and what the tools return.

- **[MCP server](guides/mcp.md)**

    Give Claude Code, Cursor and other MCP clients your docs.

</div>
