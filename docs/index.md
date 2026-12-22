# marksift

**Agentic RAG over your markdown files.** A Python library that gives your AI app tools to search, browse and read your docs, and cite their sources. It works with the model and loop you already have.

!!! note "Early development"
    marksift is not on PyPI yet. Install it from GitHub, as shown in [Getting started](getting-started.md). Names may still change before 0.1.

## Who is it for?

Building a chatbot, in-app help or an internal assistant on your own docs? Add marksift to your backend and plug its tools into the model call your app already makes. It takes care of chunking, search, access filters and citations.

- **Your app decides what each user may see**, and the model cannot widen it.
- **Answers you can trace:** every result comes with its source, and marksift spots citations to sources the model never received.
- **Measured, not guessed:** `marksift eval` shows how often search finds the right section in your own docs.

marksift is a library, not a framework: your app keeps the model, the prompt and the loop. marksift indexes the docs, provides the tools and runs the tool calls.

## What is agentic RAG?

**RAG** (retrieval-augmented generation) lets a language model answer from your documents instead of from memory: find the relevant passages, put them into the prompt, and let the model answer from them. Classic RAG searches **once**, with the user's question, before the model starts. If that one search misses, the answer is wrong.

**Agentic RAG** gives the model the search itself, as tools. The model decides what to look for, reads the results, and searches again with other words, looks at the table of contents or reads a whole section until it has what it needs. A question like *"Which firmware raised the sensor limit, and which error appears above it?"* can become two searches in two files, and the answer cites both.

marksift provides those tools for markdown docs: `search`, `outline` and `read`.

## Features

- **Markdown first:** chunks follow your headings; tables, code blocks and frontmatter stay intact.
- **Keyword, vector or hybrid search**, with optional reranking.
- **Any model and embedder**, including local ones.
- **Citations:** every result carries a reference to its section, so answers can link to their sources.
- **Tools for your agent:** `search`, `outline` and `read`, for your own model loop or over MCP.
- **Access control with filters** on frontmatter and paths, which the model can narrow but never widen.
- **Light:** two dependencies, in memory or one SQLite file.
- **Measurable:** retrieval metrics, a search log for questions your docs answer badly, and OpenTelemetry tracing.

## A first look

```python
from marksift import Index

index = Index("path/to/docs")  # a folder of markdown files

# Search it yourself:
for result in index.search("reset the hub"):
    print(result.chunk.id, round(result.score, 2))

# Or give your model the tools, limited to what this user may see
# (here: files with `audience: public` in their frontmatter):
session = index.session(filters={"audience": "public"})
tools = session.openai_responses_tools()  # or openai_tools(), anthropic_tools()

# When the model calls a tool, run it and send result.content back:
result = session.execute("search", {"query": "reset the hub"})
print(result.content)
```

## Where to go next

<div class="grid cards" markdown>

- **[Getting started](getting-started.md)**

    Install marksift and run your first search in a few minutes.

- **[Model loop](guides/model-loop.md)**

    The main way to use marksift: tools for OpenAI-compatible or Anthropic models.

- **[How it works](how-it-works.md)**

    Chunks, heading paths, references and what the tools return.

- **[Web app](guides/web-app.md)**

    One index for all requests, filters per user, refreshes in the background.

- **[MCP server](guides/mcp.md)**

    Give Claude Code, Cursor and other MCP clients your docs.

</div>
