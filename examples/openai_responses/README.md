# Chat with your docs through OpenAI

A complete chat over a markdown folder with OpenAI's current models, in about 120 lines.

It shows the main way to use marksift: **your code keeps the model call and the loop**, and marksift provides the tools and runs the model's tool calls. OpenAI's current models accept tools only through the **Responses API**, so the tool definitions come from `session.openai_responses_tools()`. For Ollama and other servers with the older Chat Completions format, see [ollama_chat](../ollama_chat/).

## Requirements

- An OpenAI API key in `OPENAI_API_KEY`
- The `openai` package

```sh
export OPENAI_API_KEY=...
pip install -e . --group examples
```

## Run it

Try it on the Kalvesta test corpus, an invented company whose facts no model knows:

```sh
python examples/openai_responses/openai_responses.py benchmarks/kalvesta/docs \
    --embedder text-embedding-3-small --index kalvesta.sqlite
```

Or point it at your own folder:

```sh
python examples/openai_responses/openai_responses.py path/to/docs
```

Ask questions at the `>` prompt. Follow-up questions work, since earlier questions and answers stay in the conversation. An empty line quits.

```text
Indexed 17 documents (0 unchanged), 79 chunks, hybrid search.
Model: gpt-5.6-luna. Empty line to quit.

>   -> search(query='free plan API requests per minute status code rate limit exceeded', li...)

The free **Seedling** plan allows **60 API requests per minute**. Requests above that limit
receive an **HTTP 429** status code, along with a `Retry-After` header indicating how many
seconds to wait. [cloud/plans.md#plan-overview] [cloud/api.md#rate-limits]

(7.6s)

>   -> search(query='Grower plan API requests per minute rate limit status code')

The **Grower** plan allows **600 API requests per minute**. Above that limit, you receive an
**HTTP 429** status code with a `Retry-After` header indicating how many seconds to wait.
[cloud/plans.md#plan-overview] [cloud/api.md#rate-limits]

(3.7s)
```

Each `->` line is a tool call the model made. The references in square brackets are the sections the answer came from. A line starting with `!!` warns that the answer cites a source the tools did not return for this question. The second question is a follow-up: the model understood "the Grower plan" from the conversation.

## Options

| Option | Default | What it does |
|---|---|---|
| `docs` | `.` | The markdown folder |
| `--model` | `gpt-5.6-luna` | OpenAI model; any model that supports function tools |
| `--embedder` | none | OpenAI embedding model for hybrid search, e.g. `text-embedding-3-small`. Without it, search is keyword only |
| `--index` | none | Keep the index in this SQLite file, so restarts only embed changed files |
| `--max-steps` | `6` | Model calls per question. The last one gets no tools, so the model has to answer |
| `--max-searches` | `5` | Searches per question |
| `--preload N` | `0` | Search once before the first model call and give the model the top N results. Faster and cheaper, but not better answers; see [Preloading the first results](https://larswaechter.github.io/marksift/guides/model-loop/#preloading-the-first-results) |
| `-v`, `--verbose` | off | Print what each tool returned |

## How it works

For each question, `ask()`:

1. Starts a `RetrievalSession` with `index.session()`. It holds the limits for this question.
2. Sends the question with marksift's `DEFAULT_INSTRUCTIONS` as `instructions` and the tool definitions from `session.openai_responses_tools()`.
3. Appends the model's output to the input as it is (its reasoning and its tool calls), runs every tool call with `session.execute()`, and adds each result as a `function_call_output`.
4. Repeats until the model answers without a tool call, or the step limit is reached.
5. Checks the citations in the answer with `session.unknown()`. In a real app, you would remove such sources and link the others; see [Checking and linking citations](https://larswaechter.github.io/marksift/guides/model-loop/#checking-and-linking-citations).

Only questions and answers are kept in the history; the model searches again when it needs the docs.

## Tips

- **Costs:** a question takes one to three model calls. With `gpt-5.6-luna` that is a fraction of a cent. Embedding a folder with `text-embedding-3-small` costs a few cents per million tokens, and with `--index` it happens only once.
- **Follow-up questions:** each question has its own session. If the model repeats a source from an earlier answer without looking it up again, you get the `!!` warning too.
- **Restricting what users see:** pass `filters` to `index.session()`, for example `{"audience": "public"}`. The model cannot change them. See [Filters and access control](https://larswaechter.github.io/marksift/guides/filters/).
- **Where your docs go:** the sections the model finds are sent to OpenAI as part of the conversation, and with `--embedder` every chunk is sent once for embedding. For docs that must not leave your machine, use [ollama_chat](../ollama_chat/).
