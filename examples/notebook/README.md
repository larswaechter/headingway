# 📓 A tour of headingway in a notebook

[headingway_tour.ipynb](headingway_tour.ipynb) walks through headingway step by step on the Kalvesta test docs, with the output of every cell saved, so you can read it on GitHub without running anything.

1. **Index a folder** and look at a chunk: heading path, lines and frontmatter metadata
2. **Search:** keyword search, filters, and hybrid search by meaning
3. **The tools a model gets** (`search`, `outline`, `read`), called by hand to see exactly what the model sees
4. **Answer with a local model:** a single call with `context()`, then a tool loop
5. **Measure retrieval:** recall@5 and MRR for keyword, vector and hybrid search, by question kind

## ✅ Requirements

Parts 1, 3 and 5 need nothing but headingway. Hybrid search and the model examples use [Ollama](https://ollama.com); without it, those cells say they were skipped.

```sh
pip install -e . --group notebook
ollama pull bge-m3      # optional: hybrid search
ollama pull qwen3:8b    # optional: answers from a local model
```

## 🚀 Run it

```sh
jupyter lab examples/notebook/headingway_tour.ipynb
```

The notebook creates `kalvesta.sqlite` next to itself, the index file with the embeddings, so later runs start instantly. Delete it to index from scratch.
