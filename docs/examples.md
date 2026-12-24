# Examples

Complete, runnable programs in the repository's [`examples/`](https://github.com/larswaechter/headingway/tree/main/examples) folder. All of them work on the Kalvesta test docs out of the box, an invented company whose facts no model knows, so every correct answer had to come from the docs.

| Example | Shows | Needs |
|---|---|---|
| [Tour notebook](https://github.com/larswaechter/headingway/blob/main/examples/tour/headingway_tour.ipynb) | Indexing, search, filters, the tools, answers with `context()` and with a tool loop, checking citations, measuring retrieval. Every output is saved, so you can read it on GitHub | Nothing to read it; Jupyter to run it, and an OpenAI API key or [Ollama](https://ollama.com) for the model parts |
| [ollama_chat](https://github.com/larswaechter/headingway/tree/main/examples/ollama_chat) | A chat with a local model through the Chat Completions format, with follow-up questions. Nothing leaves your machine | Ollama with a tool-calling model such as `qwen3:8b` |
| [openai_responses](https://github.com/larswaechter/headingway/tree/main/examples/openai_responses) | A chat with OpenAI's current models through the Responses API, with OpenAI embeddings and an index file | An OpenAI API key |

```sh
git clone https://github.com/larswaechter/headingway.git
cd headingway
pip install -e . --group examples

python examples/ollama_chat/ollama_chat.py benchmarks/kalvesta/docs --embedder bge-m3
python examples/openai_responses/openai_responses.py benchmarks/kalvesta/docs \
    --embedder text-embedding-3-small --index kalvesta.sqlite
```

Each example's README lists its options and what to expect.

## marko

[marko](https://github.com/larswaechter/marko) is a chatbot for a folder of markdown files, built with headingway. It has its own repository and runs in Docker, with OpenAI or a local model through Ollama. Each answer links to its sources, and a click opens the document at the cited section.

![marko answers a question and shows the cited section beside the chat](assets/marko-light.png#only-light)
![marko answers a question and shows the cited section beside the chat](assets/marko-dark.png#only-dark)

Two files show how it uses headingway:

- [`app/chat.py`](https://github.com/larswaechter/marko/blob/main/app/chat.py): the loop in which the model calls the tools
- [`app/sources.py`](https://github.com/larswaechter/marko/blob/main/app/sources.py): turns citations into links and finds the cited section in its document

It is meant for your own computer: it has no login, so don't put it online as it is.

## Code in the guides

- [Complete examples](guides/model-loop.md#complete-examples) for OpenAI, Ollama, Gemini and Anthropic
- [A FastAPI backend](guides/web-app.md#fastapi-example) with per-user filters and background refreshes
- [Agent frameworks](guides/frameworks.md): Pydantic AI and LangChain with headingway's tools
- [Checking citations and linking them](guides/citations.md) to your docs site
