# marksift

Agentic RAG over markdown files, as a Python library for chatbots and other applications.

**Status:** early development, nothing usable yet. See [DESIGN.md](DESIGN.md) for the plan.

## Try it

Keyword search over a markdown folder works already, without a language model:

```sh
pip install -e .
marksift info path/to/docs
marksift chunks path/to/docs --document guide.md
marksift search path/to/docs "card settings" --filter tags=billing
```

```python
from marksift import Index

index = Index("path/to/docs")
for result in index.search("card settings", filters={"lang": "en"}):
    print(result.rank, result.chunk.id, result.chunk.heading_path)
```

## Use it in your own model loop

`index.session()` gives the model `search`, `outline` and `read` tools and runs its tool calls. Your code keeps the model call and the loop:

```python
session = index.session(filters={"audience": {"not": "internal"}}, max_searches=5)
tools = session.openai_tools()  # or anthropic_tools(), json_schema_tools()
# for each tool call the model makes:
result = session.execute(call.function.name, call.function.arguments)
messages.append({"role": "tool", "tool_call_id": call.id, "content": result.content})
```

[examples/ollama_chat.py](examples/ollama_chat.py) is a complete chat with a local Ollama model:

```sh
ollama pull qwen3:8b
pip install -e . --group examples
python examples/ollama_chat.py path/to/docs
```

## Measuring retrieval

`marksift.evaluation` scores retrieval by evidence text (recall@k, hit rate, MRR) for your own questions, loaded from YAML, and includes a markdown needle test with planted facts. See [benchmarks/](benchmarks/).

## Development

```sh
python -m venv .venv
source .venv/bin/activate
pip install -e . --group dev
pytest
ruff check . && ruff format --check .
```

## License

MIT
