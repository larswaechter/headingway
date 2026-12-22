# 🦙 Chat with your docs through Ollama

A complete chat over a markdown folder with a local model, in about 140 lines. Nothing leaves your machine.

It shows the main way to use marksift: **your code keeps the model call and the loop**, and marksift provides the tools and runs the model's tool calls. Ollama speaks the OpenAI Chat Completions format, so the example uses the `openai` package; LM Studio, vLLM and other OpenAI-compatible servers work the same way.

## ✅ Requirements

- [Ollama](https://ollama.com) running locally
- A chat model with tool calling, for example `qwen3:8b` (about 5 GB)
- Optional: an embedding model for hybrid search, for example `bge-m3` (about 1.2 GB)

```sh
ollama pull qwen3:8b
ollama pull bge-m3          # optional
pip install -e . --group examples
```

## 🚀 Run it

Try it on the Kalvesta test corpus, an invented company whose facts no model knows:

```sh
python examples/ollama_chat/ollama_chat.py benchmarks/kalvesta/docs --embedder bge-m3
```

Or point it at your own folder:

```sh
python examples/ollama_chat/ollama_chat.py path/to/docs
```

Ask questions at the `>` prompt. Follow-up questions work, since earlier questions and answers stay in the conversation. An empty line quits.

```text
Indexed 17 documents, 79 chunks, hybrid search.
Model: qwen3:8b. Empty line to quit.

>   -> search(query='returns phone number', limit=5)

The team that handles returns is the **Customer support** team based in Porto. Their
phone number is **+44 1632 960 418** [support/contact.md#support-teams].

(38.7s)
```

Each `->` line is a tool call the model made. The reference in square brackets is the section the answer came from. A line starting with `!!` warns that the answer cites a source the tools did not return for this question.

## ⚙️ Options

| Option | Default | What it does |
|---|---|---|
| `docs` | `.` | The markdown folder |
| `--model` | `qwen3:8b` | Chat model in Ollama |
| `--embedder` | none | Embedding model for hybrid search, e.g. `bge-m3`. Without it, search is keyword only |
| `--base-url` | `http://localhost:11434/v1` | OpenAI-compatible server for both models |
| `--max-steps` | `6` | Model calls per question. The last one gets no tools, so the model has to answer |
| `--max-searches` | `5` | Searches per question |
| `--preload N` | `0` | Search once before the first model call and give the model the top N results. Faster and cheaper, but not better answers; see [Preloading the first results](https://larswaechter.github.io/marksift/guides/model-loop/#preloading-the-first-results) |
| `--no-outline` | off | Offer only the `search` and `read` tools |
| `-v`, `--verbose` | off | Print what each tool returned |

## 🔍 How it works

For each question, `ask()`:

1. Starts a `RetrievalSession` with `index.session()`. It holds the limits for this question.
2. Sends the question with marksift's `DEFAULT_INSTRUCTIONS` and the tool definitions from `session.openai_tools()`.
3. Runs every tool call the model makes with `session.execute()` and sends back the result.
4. Repeats until the model answers without a tool call, or the step limit is reached.
5. Checks the citations in the answer with `session.unknown()`. In a real app, you would remove such sources and link the others; see [Checking and linking citations](https://larswaechter.github.io/marksift/guides/model-loop/#checking-and-linking-citations).

`<think>` blocks from reasoning models are removed from the answer. Only questions and answers are kept in the history; the model searches again when it needs the docs.

## 💡 Tips

- **Slow answers:** how long a local model takes depends on the hardware; most of the time goes into thinking. Smaller models are faster but call tools less reliably.
- **Questions with two parts** ("What does BL-307 mean, and which firmware raised the limit?") sometimes get only one search, and the model then says the second part is missing. Larger models search more thoroughly. Run with `-v` to see what the tools returned.
- **Preloading with small models:** with `--preload`, a small model may say the docs don't cover a question instead of searching again. If that happens, leave it off.
- **Follow-up questions:** each question has its own session. If the model repeats a source from an earlier answer without looking it up again, you get the `!!` warning too.
- **Restarts re-embed everything:** the example keeps the index in memory. For large folders, pass `index_path="docs.sqlite"` to `Index` in the script, so restarts only embed changed files.
- **Other servers:** set `--base-url`, for example `http://localhost:1234/v1` for LM Studio. For the OpenAI API, also change the `api_key` in the script.
