# Contributing to headingway

Bug reports, ideas and pull requests are welcome. headingway is in early development, so its API can still change.

## Report a bug or suggest a feature

[Open an issue](https://github.com/larswaechter/headingway/issues). For a bug, include:

- what you did, what you expected and what happened instead
- a small markdown file and a few lines of code that show it
- your Python version, and the embedder and model if they matter

Is a search result wrong? Add the query and the section you expected.

**Before you build something bigger, open an issue first.** This saves you work if it doesn't fit: headingway is a small library for searching markdown, not a framework.

## Set up the project

You need Python 3.10 or newer and pip 25.1 or newer.

```sh
git clone https://github.com/larswaechter/headingway.git
cd headingway
python -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e . --group dev
```

## Run the checks

```sh
pytest
ruff check .
ruff format --check .
mypy
```

The tests need no API key and no model. CI runs them on Linux with Python 3.10 to 3.14, and on Windows and macOS with 3.13.

## Make a change

- **Keep it small:** one topic per pull request, without unrelated cleanups.
- **Add a test.** For a bug, write one that fails without your fix.
- **Update the docs** in `docs/` when a setting, a default or behavior changes.
- **Ask before adding a dependency.** The core needs only two small packages; heavy ones belong in an optional extra.
- **Follow the API's style:** settings are keyword arguments, and async methods start with `a`, such as `search()` and `asearch()`.

To preview the docs:

```sh
pip install -e . --group docs
zensical serve
```

## Changes to search

A change to chunking, scoring, the tools or their texts can make results better for some questions and worse for others. Measure it before and after:

```sh
python benchmarks/questions.py benchmarks/kalvesta --split dev
```

This runs keyword search, without a model. Add `--embedder bge-m3` to include vector and hybrid search, with [Ollama](https://ollama.com) running and the model downloaded. Use the `dev` questions while you work and `--split test` once at the end, and put both results in the pull request. The [benchmarks README](benchmarks/README.md) explains the numbers.

## License

Contributions are released under the [MIT license](LICENSE), like the rest of the project.
