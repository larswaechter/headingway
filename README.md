# marksift

Agentic RAG over markdown files, as a Python library for chatbots and other applications.

**Status:** early development, nothing usable yet. See [DESIGN.md](DESIGN.md) for the plan.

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
