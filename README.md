<div align="center">

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/larswaechter/headingway/main/docs/assets/logo-dark.svg">
    <img src="https://raw.githubusercontent.com/larswaechter/headingway/main/docs/assets/logo-light.svg" alt="headingway" height="64">
  </picture>
</h1>

**Navigate knowledge.**<br>
Agentic RAG over your markdown files: a Python library that gives your AI app tools to search, browse and read your docs, and cite their sources.<br>It works with the model and loop you already have.

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Status: early development](https://img.shields.io/badge/status-early%20development-orange)
[![Docs](https://img.shields.io/badge/docs-website-blue)](https://larswaechter.github.io/headingway/)

</div>

> [!NOTE]
> 🚧 Early development: names may still change until 1.0. The [changelog](https://github.com/larswaechter/headingway/blob/main/CHANGELOG.md) lists such changes.

## 🎯 Who is it for?

Building a chatbot, in-app help or an internal assistant on your own docs? Add headingway to your backend and plug its tools into the model call your app already makes. It takes care of chunking, search, access filters and citations.

- 🔒 **Your app decides what each user may see**, and the model cannot widen it
- 📎 **Answers you can trace:** every result comes with its source, and headingway spots citations to sources the model never received
- 📏 **Measured, not guessed:** `headingway eval` shows how often search finds the right section in your own docs

## 🚀 Quick start

```sh
pip install headingway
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

Or from the command line: `headingway search path/to/docs "card settings"`.

📖 **Documentation:** [larswaechter.github.io/headingway](https://larswaechter.github.io/headingway/) has guides for model loops, filters, sources, MCP and more, plus the API reference.

📓 **New here?** The [tour notebook](https://github.com/larswaechter/headingway/blob/main/examples/tour/headingway_tour.ipynb) goes from the first search to answers with checked sources and measuring quality, with every output saved, so you can read it on GitHub.

## 💬 Example answer

`gpt-5.6-luna` on the docs of [Kalvesta](https://github.com/larswaechter/headingway/tree/main/benchmarks/kalvesta), a company we made up for testing. The first search explains the error, so the model searches again for the limit and reads three sections before it answers:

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

## 💡 What is agentic RAG?

**RAG** (retrieval-augmented generation) lets a language model answer from your documents instead of from memory: find the relevant passages, put them into the prompt, and let the model answer from them. Classic RAG searches **once**, with the user's question, before the model starts. If that one search misses something, the model cannot look again.

**Agentic RAG** gives the model the search itself, as tools. The model decides what to look for, reads the results, and searches again with other words, looks at the table of contents or reads a whole section until it has what it needs. A question like _"Which firmware raised the sensor limit, and which error appears above it?"_ can become two searches in two files, and the answer cites both.

headingway provides those tools for markdown docs: `search`, `outline` and `read`. Your app keeps the model and the loop.

**You can switch between both on the same index:** `index.session()` gives the model the tools, [`index.context()`](https://larswaechter.github.io/headingway/guides/context/) searches once and returns the best results for your prompt.

## ✨ Features

- 📂 **Markdown first:** chunks follow your headings; tables, code blocks and frontmatter stay intact
- 🔤 **Keyword, vector or hybrid search**
- 🏠 **Your choice of model and embedder**, hosted or local; the tools need a model with tool calling
- 🤖 **Tools for your agent:** `search`, `outline` and `read`, for your own model loop or over MCP
- 🪶 **Light:** two dependencies, in memory or one SQLite file

## 🛠️ Use it with your model

You keep your model call and loop; headingway provides the tools and runs the tool calls:

```python
session = index.session()
tools = session.openai_tools()  # or anthropic_tools(), openai_responses_tools()

# for each tool call the model makes:
result = session.execute(call.function.name, call.function.arguments)
messages.append({"role": "tool", "tool_call_id": call.id, "content": result.content})
```

`openai_tools()` fits Ollama, vLLM and other servers with the Chat Completions format; OpenAI's current models take tools only through the Responses API, with `openai_responses_tools()`. The [model loop guide](https://larswaechter.github.io/headingway/guides/model-loop/) has complete loops for each.

To limit what a user may see, pass a [filter](https://larswaechter.github.io/headingway/guides/filters/) on your files' frontmatter, such as `index.session(filters={"audience": "public"})`. Files without that field are then hidden.

No tool loop? `index.context(question)` returns the top results, with sources, ready to add to a prompt.

- 🦙 **Local model:** [examples/ollama_chat](https://github.com/larswaechter/headingway/tree/main/examples/ollama_chat) is a complete chat with Ollama.
- 🤖 **OpenAI:** [examples/openai_responses](https://github.com/larswaechter/headingway/tree/main/examples/openai_responses) is a complete chat with the Responses API.
- **Complete web app:** [marko](https://github.com/larswaechter/marko) is a demo chatbot for your markdown docs, with clickable sources. It runs in Docker with OpenAI or Ollama.
- 🔌 **Claude Code, Cursor and other MCP clients:** `claude mcp add docs -- headingway mcp ./docs --embedder bge-m3 --index docs.sqlite` ([setup](https://larswaechter.github.io/headingway/guides/mcp/)).

## 🏗️ How it works

<details>
<summary>📐 Show the architecture diagram</summary>

```mermaid
%%{init: {"themeVariables": {"fontSize": "13px"}, "flowchart": {"wrappingWidth": 300}}}%%
flowchart TB
    sources["📂 <b>Sources</b><br/>folders · files · text · your own"]
    chunker["⚙️ <b>Markdown chunker</b><br/>frontmatter · heading tree · chunks"]
    embedder["🧠 <b>Embedder</b> (optional)<br/>Ollama · OpenAI · Hugging Face"]
    store["💾 <b>Store</b><br/>in memory or one SQLite file"]
    reranker["🔀 <b>Reranker</b> (optional)<br/>local · decision model · your own"]

    subgraph app["🔎 Your app"]
        direction LR
        search["<b>search()</b><br/>keyword · vector · hybrid"]
        context["<b>context()</b><br/>top results for a prompt"]
        session["<b>session()</b><br/>tools: search · outline · read"]
    end

    model["🤖 <b>Your model</b>"]

    sources --> chunker
    chunker --> store
    chunker -. chunks .-> embedder
    embedder -. vectors .-> store
    store --> app
    store -. top 20 .-> reranker
    reranker -. best 5 .-> app
    context --> model
    session <-->|tool calls| model
```

If you see code instead of a diagram, open it [in the docs](https://larswaechter.github.io/headingway/how-it-works/).

</details>

Every section of a document becomes a chunk that starts with its heading path. This is the `## AirSense A4` section of `products/sensors.md`:

```text
Sensors > AirSense A4

Measures air temperature, relative humidity and CO2.

- **CO2 range:** 400 to 5,000 ppm
- **Battery life:** about 14 months, because the CO2 cell draws more power
```

The heading path adds the context the text itself lacks. The file's frontmatter is kept as metadata for filters, and the chunk's reference `products/sensors.md#airsense-a4` is what the model cites. Long sections are split between paragraphs, list items or table rows.

## 📊 Benchmarks

[Kalvesta](https://github.com/larswaechter/headingway/tree/main/benchmarks/kalvesta) is a made-up company with 17 markdown files and 99 questions a model cannot answer from training. Recall@5 with `bge-m3`:

|                                         | Keyword |  Vector  |  Hybrid  |
| --------------------------------------- | :-----: | :------: | :------: |
| Kalvesta, 91 answerable questions       |  0.77   | **0.98** |   0.95   |
| FastAPI docs, 268 generated questions   | **0.90** |   0.78   |   0.88   |
| The Turing Way, 262 generated questions |  0.87   |   0.88   | **0.95** |
| WixQA, 400 customer support questions   |  0.48   |   0.57   | **0.58** |

WixQA is scored by article instead of by the text that answers the question, so don't compare it with the others. The [benchmarks page](https://larswaechter.github.io/headingway/benchmarks/) has all results with their dates and commits.

Measure your own docs with `headingway eval`, find questions your docs answer badly with `SearchLog`, and trace every search with OpenTelemetry. See [benchmarks/](https://github.com/larswaechter/headingway/tree/main/benchmarks).

## 🧑‍💻 Development

```sh
git clone https://github.com/larswaechter/headingway.git && cd headingway
pip install -e . --group dev
pytest && ruff check . && ruff format --check . && mypy
```

Preview the documentation site with `pip install -e . --group docs && zensical serve`.

Bug reports and pull requests are welcome: see [CONTRIBUTING.md](https://github.com/larswaechter/headingway/blob/main/CONTRIBUTING.md).

## 📄 License

[MIT](https://github.com/larswaechter/headingway/blob/main/LICENSE) © 2026 Lars Wächter
