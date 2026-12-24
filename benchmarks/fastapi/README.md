# FastAPI questions

268 questions about [FastAPI's documentation](https://fastapi.tiangolo.com), for measuring retrieval on real, code-heavy docs. Kalvesta tests hand-picked hard cases on a small invented corpus; this set tests a real one at scale.

```sh
sh benchmarks/fastapi/fetch.sh  # FastAPI's English docs at the pinned commit, about 2 MB
python benchmarks/questions.py benchmarks/fastapi --embedder bge-m3 --by kind --by wording
```

## How they were made

Generated with `benchmarks/generate_questions.py` and `gpt-5.6-luna` from FastAPI commit [`2d6a884`](https://github.com/fastapi/fastapi/tree/2d6a88492474311028f2e5d98b7995a6b3b7f114/docs/en/docs) (2026-12-21), seed 1, excluding the release notes. 300 candidates; 268 kept after the critic and the verbatim evidence check. The run cost about $0.17.

```sh
python benchmarks/generate_questions.py benchmarks/fastapi/docs --project FastAPI \
    --exclude release-notes.md -n 300 --base-url https://api.openai.com/v1 \
    --model gpt-5.6-luna --workers 6 --out benchmarks/fastapi/questions.yaml
```

Labels:

- `kind`: `single` (238) for a section that fits in one chunk, `split-part` (30) for a later part of a split section. FastAPI has only 40 later parts with enough prose; most are code.
- `wording`: `docs` (143) if most of the question's words appear in the chunk, otherwise `own` (125). Questions in their own words are the harder, more realistic half.
- `source` and `part`: the chunk the question was written from.

The questions were filtered by a small model and read by sample, not one by one. Expect some that are oddly specific; treat differences of a few points as noise.

## Results

recall@5 / MRR with `bge-m3`, 2,222 chunks:

| Questions | Keyword | Vector | Hybrid |
|---|:---:|:---:|:---:|
| All (268) | **0.90** / 0.73 | 0.78 / 0.64 | 0.88 / **0.76** |
| In the docs' words (143) | **0.97 / 0.83** | 0.85 / 0.73 | 0.93 / **0.83** |
| In their own words (125) | **0.82** / 0.63 | 0.69 / 0.53 | **0.82 / 0.68** |
| Later part of a split section (30) | 0.83 / 0.64 | 0.70 / 0.52 | **0.87 / 0.66** |

Unlike Kalvesta, vector search alone is the weakest here: the questions name code such as `media_type` or `--forwarded-allow-ips`, which embeddings match poorly.

## License

The FastAPI docs are © Sebastián Ramírez, under the MIT license ([FASTAPI_LICENSE](FASTAPI_LICENSE)). The `evidence` fields quote short passages from them. The docs themselves are not in this repository.
