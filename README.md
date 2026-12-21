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
