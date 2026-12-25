# Limits and FAQ

## Limits

- **Markdown only.** HTML, Word and PDF files need [converting to markdown](guides/sources.md#other-file-formats) first.
- **Everything stays in memory**, also with an index file: about 50 bytes per token of docs, plus the vectors if you use an embedder. Those take 4 bytes per dimension for each chunk, so 10,000 chunks with 1,536 dimensions need about 60 MB. The largest folder we tested has 14,824 files, with keyword search only. See [Benchmarks](benchmarks.md#indexing-speed-and-memory).
- **One writer per index file.** Several processes must not refresh the same file. See [Web app](guides/web-app.md#multiple-processes).
- **Keyword search knows few word forms.** It matches most English singulars and plurals, but "cancel" does not find "cancelled". With an [embedder](guides/search.md#embedders), hybrid search finds both.
- **No file watcher.** Call `refresh()` when your content changes; the [MCP server](guides/mcp.md) refreshes by itself.
- **Small local models search less thoroughly.** In our tests, `qwen3:8b` usually searched once and rarely tried again. Hybrid search helps; see [Troubleshooting](troubleshooting.md#wrong-or-incomplete-answers).
- **Early development.** headingway is not on PyPI yet, and names may change before 0.1, the `Store` interface in particular.

## FAQ

### Do I need a vector database?

No. headingway keeps the index in memory or in one SQLite file. For documentation, hundreds to tens of thousands of chunks, comparing every vector takes milliseconds with numpy, which the `fast` extra installs. See [Storage](how-it-works.md#storage).

### Why not just give the agent grep?

For a coding agent that works in its own folder, grep is often enough. headingway is for apps that answer users: it can search by meaning, ranks the results, shows each user only what they may see, and lets you check the sources an answer cites. We have not measured the two against each other.

### How does headingway differ from other RAG tools?

- **Library or platform:** some tools are complete apps with their own chat, user accounts and servers. headingway is a Python library inside your backend, so you build the chat yourself.
- **Headings or fixed sizes:** many tools cut text mainly by length. headingway never mixes two sections in one [chunk](how-it-works.md#chunks), and every result names its section.
- **Search with or without a language model:** in some tools, each search calls a language model to rewrite the question or pick results. headingway's search doesn't. Your own model reads the results and can search again with other words.
- **Embeddings or a graph:** graph tools have a language model read all your docs first. That suits questions about a whole collection, such as "What are the main themes?". headingway only needs embeddings, or nothing for keyword search, and is made for questions that a few sections answer.

**Choose something else** if you want a ready-made chat app, index mostly PDFs, or often ask questions that need all documents at once, such as "What do customers complain about most?".

### Which model can I use?

Any model with tool calling, for the tools; any model at all with [`context()`](guides/context.md). There are tool definitions for OpenAI's Responses API, Chat Completions servers such as Ollama and vLLM, the Anthropic API, and plain JSON Schema for everything else.

### Which embedder should I use?

OpenAI's `text-embedding-3-large` scored best on our test sets, `-small` is close and cheaper, and `bge-m3` runs locally for free. See [Choose an embedding model](guides/search.md#choose-an-embedding-model).

### Does headingway send my docs anywhere?

Only to the embedder and the model you choose. It has no telemetry of its own. With a local embedder such as `bge-m3` in Ollama and a local model, nothing leaves your machine.

### Can one index serve users who may see different docs?

Yes. Give each user's session the [filter](guides/filters.md) for what they may see. The model cannot widen it, and hidden documents are never suggested in error messages.

### How do I know whether it works on my docs?

Write or generate questions with the text that answers them, and run `headingway eval`. See [Evaluation](guides/evaluation.md).

### Why are answers wrong when the right section exists?

Usually the search did not find it, or the model did not search again. Check what the search returned with `headingway search` or a [search log](guides/observability.md#search-log); more results, hybrid search, a better embedder or a [reranker](guides/reranking.md) can help. See [Tuning](guides/tuning.md).
