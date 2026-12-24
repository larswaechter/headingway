# The Turing Way questions

262 questions about [The Turing Way](https://book.the-turing-way.org), a community handbook for reproducible, ethical and collaborative research. Mostly prose about how people work together, with long chapters: half the questions come from later parts of sections split into several chunks, where the answer is far from its heading.

```sh
sh benchmarks/turing-way/fetch.sh  # the book's markdown at the pinned commit, about 5 MB
python benchmarks/questions.py benchmarks/turing-way --embedder bge-m3 --by kind --by wording
```

## How they were made

Generated with `benchmarks/generate_questions.py` and `gpt-5.6-luna` from commit [`abfcc28`](https://github.com/the-turing-way/the-turing-way/tree/abfcc286b9b66694695a81002b88ae1a7b574f39/book/website) (2026-12-16), seed 1. Contributor lists and the bibliography were left out of sampling but stay in the index. 300 candidates; 262 kept after the critic and the verbatim evidence check. The run cost about $0.19.

```sh
python benchmarks/generate_questions.py benchmarks/turing-way/docs \
    --project "The Turing Way, a handbook for reproducible, ethical and collaborative research" \
    --exclude "afterword/contributors/**" --exclude afterword/bibliography.md \
    --exclude afterword/contributors-record.md -n 300 \
    --base-url https://api.openai.com/v1 --model gpt-5.6-luna --workers 6 \
    --out benchmarks/turing-way/questions.yaml
```

Labels:

- `kind`: `single` (136) for a section that fits in one chunk, `split-part` (126) for a later part of a split section.
- `wording`: `docs` (148) if most of the question's words appear in the chunk, otherwise `own` (114).
- `source` and `part`: the chunk the question was written from.

The questions were filtered by a small model and read by sample, not one by one. Treat differences of a few points as noise.

## Results

recall@5 / MRR with `bge-m3`, 4,120 chunks. The keyword results are newer than the others: see the [benchmarks page](https://larswaechter.github.io/headingway/benchmarks/#retrieval).

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| All (262) | 0.87 / 0.70 | 0.88 / 0.73 | **0.94 / 0.82** |
| Later part of a split section (126) | 0.87 / 0.68 | 0.86 / 0.69 | **0.94 / 0.81** |
| In the docs' words (148) | 0.93 / 0.79 | 0.89 / 0.74 | **0.95 / 0.88** |
| In their own words (114) | 0.80 / 0.58 | 0.86 / 0.70 | **0.92 / 0.75** |

Hybrid search is best in every group. On prose, vector search alone does well on questions in their own words, unlike on FastAPI's code-heavy docs, and hybrid keeps the exact matches keyword search finds.

## License

The Turing Way's book content is © The Turing Way Community, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([TURING_WAY_LICENSE.md](TURING_WAY_LICENSE.md)). The `evidence` fields quote short passages from it, unchanged. The book itself is not in this repository.
