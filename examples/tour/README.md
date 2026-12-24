# 📓 A tour of headingway in a notebook

[headingway_tour.ipynb](headingway_tour.ipynb) walks through headingway step by step on the Kalvesta test docs, with the output of every cell saved, so you can read it on GitHub without running anything.

1. **Index a folder** and look at a chunk: heading path, lines and frontmatter metadata
2. **Search:** keyword search, filters, and hybrid search by meaning
3. **The tools a model gets** (`search`, `outline`, `read`), called by hand to see exactly what the model sees
4. **Answer with a model:** a single call with `context()`, then a tool loop, and a check of the cited sources
5. **Measure retrieval:** recall@5 and MRR for keyword, vector and hybrid search, by question kind, and a look at a missed question

## ✅ Requirements

Parts 1 and 3 need nothing but headingway. Hybrid search and the model examples use OpenAI if `OPENAI_API_KEY` is set, for about a cent, and otherwise [Ollama](https://ollama.com). Without either, those cells say they were skipped, and part 5 measures keyword search only. The saved outputs come from OpenAI.

```sh
pip install -e . --group notebook

# Without an OpenAI key, optional:
ollama pull bge-m3      # hybrid search
ollama pull qwen3:8b    # answers from a local model
```

## 🚀 Run it

```sh
jupyter lab examples/tour/headingway_tour.ipynb
```

The notebook creates `kalvesta.sqlite` next to itself, the index file with the embeddings, so later runs start instantly. Delete it to index from scratch; another embedder does that by itself.
