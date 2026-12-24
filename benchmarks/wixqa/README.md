# WixQA

400 questions from [Wix](https://www.wix.com)'s customer support and the 6,221 help articles that answer them, from [WixQA](https://huggingface.co/datasets/Wix/WixQA) ([paper](https://arxiv.org/abs/2505.08643)). FastAPI and The Turing Way have generated questions; this set shows how search does with what users really ask.

```sh
python benchmarks/wixqa/fetch.py  # downloads about 54 MB and converts the articles to markdown
python benchmarks/wixqa/evaluate.py --embedder bge-m3 --index wixqa.sqlite
```

Embedding the 32,761 chunks takes a while with a local model, depending on the hardware. With `--index`, later runs reuse them. For OpenAI's models, add `--embedder-url https://api.openai.com/v1`; `text-embedding-3-small` costs about $0.08 and `text-embedding-3-large` about $0.54 (about 4 million tokens, December 2026 prices). Without `--embedder`, only keyword search is measured.

## Questions

- **Tickets (200):** questions users sent to support, answered by Wix's experts.
- **Chats (200):** questions a model condensed from support chats, checked by experts.

About one in five needs two or three articles. WixQA's 6,221 generated questions are not used.

## Scoring

WixQA names the articles that answer a question, not the passage. A result counts when it comes from one of them, so the numbers do not compare with the other sets, which look for the evidence text. Other articles may answer a question too, but count as misses.

Two things differ from the original data: links keep only their text and images are left out, and quotation marks are removed from the questions, because `search()` would only return sections with exactly those words.

The converter covers the HTML the articles normally use. It does not keep the outer table around a nested one, or the first number of a list that does not start at 1, and text after a list item outside any list can end up in that item. How many articles this affects has not been counted.

## Results

recall@5 / MRR. With `bge-m3`:

| Questions | Keyword | Vector | Hybrid | Hybrid, `--fusion rrf` |
|---|:---:|:---:|:---:|:---:|
| All (400) | 0.48 / 0.36 | 0.57 / **0.44** | **0.58** / **0.44** | **0.58** / 0.43 |
| Tickets (200) | 0.49 / 0.39 | **0.62** / **0.48** | **0.62** / 0.47 | 0.61 / 0.47 |
| Chats (200) | 0.46 / 0.32 | 0.53 / **0.40** | 0.53 / **0.40** | **0.55** / 0.38 |

With `text-embedding-3-small`:

| Questions | Keyword | Vector | Hybrid | Hybrid, `--fusion rrf` |
|---|:---:|:---:|:---:|:---:|
| All (400) | 0.48 / 0.36 | 0.65 / **0.52** | **0.68** / **0.52** | 0.63 / 0.50 |
| Tickets (200) | 0.49 / 0.39 | 0.67 / **0.58** | **0.71** / **0.58** | 0.67 / 0.52 |
| Chats (200) | 0.46 / 0.32 | 0.62 / 0.46 | **0.65** / 0.47 | 0.60 / **0.48** |

With `text-embedding-3-large`:

| Questions | Keyword | Vector | Hybrid | Hybrid, `--fusion rrf` |
|---|:---:|:---:|:---:|:---:|
| All (400) | 0.48 / 0.36 | **0.69** / **0.56** | 0.68 / 0.53 | 0.65 / 0.49 |
| Tickets (200) | 0.49 / 0.39 | **0.71** / **0.59** | **0.71** / 0.57 | 0.66 / 0.51 |
| Chats (200) | 0.46 / 0.32 | **0.67** / **0.52** | 0.64 / 0.48 | 0.63 / 0.48 |

Over all questions, with 95% bootstrap intervals:

- **Keyword search:** hybrid search is clearly better with every embedder.
- **Vector search:** ranks better than hybrid search with `text-embedding-3-large` and finds about as many articles. With the other two embedders, the differences are within chance.
- **Reciprocal rank fusion:** the default finds more articles with the two OpenAI models, and ranks better with `text-embedding-3-large`. The other differences are within chance.

### Reranking

`--reranker BAAI/bge-reranker-v2-m3` reranks the top 20 (needs the `local` extra). With `text-embedding-3-large`, all 400 questions:

| Search | Without | With reranker | Difference in recall@5 | Difference in MRR |
|---|:---:|:---:|:---:|:---:|
| Vector | 0.69 / **0.56** | 0.69 / 0.51 | +0.003 [-0.030, +0.033] | -0.042 [-0.077, -0.010] |
| Hybrid | 0.68 / **0.53** | **0.69** / 0.50 | +0.010 [-0.024, +0.043] | -0.024 [-0.057, +0.009] |

The reranker does not help here: it finds no more articles, and with vector search it ranks them worse.

## Answers

`answers.py` lets a model answer the questions with the tools and with one `context()` call, and checks the answers against those of Wix's experts:

```sh
python benchmarks/wixqa/answers.py --count 100 --workers 4 --index wixqa.sqlite \
    --embedder text-embedding-3-small --embedder-url https://api.openai.com/v1
```

It uses `gpt-5.6-luna` and needs `OPENAI_API_KEY`. 100 questions cost about $0.45, checking included, once the articles are embedded. The results are on the [benchmarks page](https://larswaechter.github.io/headingway/benchmarks/#agentic-vs-classic-rag).

The model that checks sees the expert's answer and its articles, but is not told which way an answer was made. With only the expert's answer, it marked answers as wrong that the articles support. Asked twice about the same 15 answers, it gave the same verdict for 13.

## License

WixQA is by Wix.com AI Research, under the MIT license. The articles and questions are not in this repository.
