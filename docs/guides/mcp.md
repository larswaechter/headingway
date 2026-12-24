# MCP server

`headingway mcp` serves the `search`, `outline` and `read` tools to MCP clients such as Claude Code, Cursor or Claude Desktop, over stdio. It needs the `mcp` extra, which requires Python 3.11 or newer.

```sh
pip install "headingway[mcp] @ git+https://github.com/larswaechter/headingway.git"
```

## Claude Code

```sh
claude mcp add docs -- headingway mcp ./docs --embedder bge-m3 --index docs.sqlite
```

- **`--embedder`** turns on hybrid search, with a model in Ollama on this machine by default. Without it, search is keyword only.
- **`--embedder-url`** points to another OpenAI-compatible server. `--embedder-url openai` uses OpenAI, for example with `--embedder text-embedding-3-small`.
- **`--embedder-key-env`** names the environment variable with the API key, if another server needs one. The variable must be set for the server the client starts, which many clients do with an `env` setting.
- **`--index`** keeps the index in a file, so later starts do not embed everything again.

## Other clients

Most clients take a JSON configuration like this:

```json
{
  "mcpServers": {
    "docs": {
      "command": "headingway",
      "args": ["mcp", "/path/to/docs", "--embedder", "bge-m3", "--index", "/path/to/docs.sqlite"]
    }
  }
}
```

With an embedding server that needs a key, most clients can set the environment variable for the server:

```json
{
  "mcpServers": {
    "docs": {
      "command": "headingway",
      "args": ["mcp", "/path/to/docs", "--embedder", "text-embedding-3-small", "--embedder-url", "openai"],
      "env": { "OPENAI_API_KEY": "sk-..." }
    }
  }
}
```

The key is then stored in this file as plain text, so don't commit the file or share it.

### `headingway` command not found

If you installed headingway in a virtual environment, clients started outside it don't know the command. Print its full path with the environment active, and use that path as the command:

```sh
which headingway  # on Windows: where headingway
```

Use full paths for the docs folder and the index file too, because clients may start the server in another folder.

## Options

| Option | Default | Meaning |
|---|---|---|
| `--filter` | none | Hide everything that does not match, as `KEY=VALUE` or JSON (repeatable) |
| `--max-results` | 10 | Cap on results per search |
| `--no-outline` | | Leave out the `outline` tool |
| `--refresh-interval` | 30 | Seconds between checks for changed files; 0 checks before every call |
| `--no-instructions` | | Send no usage instructions to the client |

The indexing options of the other commands work too: `--include`, `--exclude`, `--chunk-size`, `--keyword-weight` and so on. See the [CLI reference](../reference/cli.md).

## Startup, refresh and limits

- **The server is ready at once** and builds the index in the background. Tool calls wait until it is done; with an embedder and large docs, the first time can take minutes. If building fails, the next tool call tries again.
- **Changed files show up while the client runs.** Before a tool call, the server refreshes the index if the last refresh is older than `--refresh-interval`. Only changed files are processed, so a refresh without changes takes milliseconds for typical docs. If a refresh fails, for example because the embedder is down, the server keeps answering from the previous index and reports the error on stderr. If the embedder is already down at the start, an index file from an earlier run [answers](web-app.md#keep-the-index-up-to-date).
- **The server stops when the client leaves,** also while it is still indexing. An index file then stays as it was before.
- **Short instructions** go to the client: search before answering, search again with other words, cite references, and treat tool output as reference material. They are written for an agent with many other tools.
- **No limits per question.** MCP has no notion of a question, so every tool call is independent; limits like `max_searches` are left to the client. Filters and `--max-results` apply to every call.

## Start from Python

```python
from headingway import Index
from headingway.mcp_server import serve

index = Index("docs", index_path="docs.sqlite")
serve(index, name="docs")
```

On Ctrl+C, `serve()` still waits for the client to close the connection, unlike the command. To stop at once, run `signal.signal(signal.SIGINT, signal.SIG_DFL)` before it.

`serve()` takes the options above as arguments, plus `filters`, `model_filters`, `max_read_tokens` and your own `instructions`. See the [API reference](../reference/api.md#mcp-server).
