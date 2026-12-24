# Reranking

Search scores each chunk without reading it together with the question. A **reranker** does: it reads the question and a chunk, and scores how well the chunk answers it. That is too slow for every chunk, so headingway reranks only the best candidates of the normal search:

```text
question -> hybrid search -> top 20 candidates -> reranker -> best 5
```

Reranking is off by default. headingway works with three kinds of rerankers:

| | Runs | Good for |
|---|---|---|
| [Local reranker](#local-reranker) | In your process | Keeping all data on your machine |
| [Decision models](#decision-models) | Hosted, or your own | Sorting, and [noticing that the docs have no answer](#drop-weak-results-with-min_score) |
| [Custom and hosted rerankers](#custom-and-hosted-rerankers) | Anywhere | Any other provider or model |

All of them work the same way:

- Everything uses the reranker: `search()`, `context()`, the `search` tool and the MCP server. On the command line, `--reranker` takes a local one; from Python, [`serve()`](mcp.md#start-from-python) works with any.
- Filters and quoted phrases apply before reranking.
- `SearchResult.score` becomes the reranker's score; `keyword_score` and `vector_score` keep the search's own.
- `rerank_candidates` sets how many results it reads, 20 by default.

## Quality and cost

How much reranking helps depends on your docs, your questions and the model, so [measure it](evaluation.md) before you turn it on, in the languages of your docs and users. What we found ([all numbers](../benchmarks.md#reranking)):

| | Our own three test sets | 400 real support questions |
|---|---|---|
| `BAAI/bge-reranker-v2-m3`, local | recall@5 up by 0.03 to 0.06, MRR by 0.08 to 0.18 | No more right articles found, and ranked worse with vector search |
| `jev-1.16.0`, a hosted decision model | Sorting measured on one: recall@5 up from 0.95 to 0.99 | recall@5 up by 0.08, MRR by 0.15 (280 of the questions) |

The real questions were searched with a stronger embedder than our own test sets. We have not tested newer or other hosted rerankers.

Every search also runs the reranker on all candidates, which takes time and, with a hosted one, money. How long a local one takes depends on the hardware, the model and the length of the chunks; a GPU helps a lot.

## Local reranker

`SentenceTransformerReranker` runs a cross-encoder in your process and needs the `local` extra. `BAAI/bge-reranker-v2-m3` is multilingual and about 2.3 GB; it downloads on first use:

```python
from headingway import Index, OpenAICompatibleEmbedder, SentenceTransformerReranker

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index(
    "docs",
    embedder=embedder,
    reranker=SentenceTransformerReranker("BAAI/bge-reranker-v2-m3"),
    rerank_candidates=20,  # default
)
```

Two options of `SentenceTransformerReranker` affect speed: `device`, such as `"cuda"` or `"mps"` (chosen automatically by default), and `max_length` (1024), after which the question and chunk together are cut off.

## Decision models

A **decision model** answers a question with a probability instead of text, such as "Does this passage help answer the question?" → 0.92. headingway ships none and doesn't depend on one, but you can plug one in as a reranker.

This example uses [Jev by TypeSafe](https://docs.typesafe.ai/), a hosted decision model, through its [Python SDK](https://docs.typesafe.ai/sdk/python), which needs Python 3.11 or newer:

```sh
pip install typesafe-sdk
export TYPESAFE_API_KEY="..."
```

It sends all candidates together and asks one yes/no question (`Noul` in the SDK) about each:

```python
from typesafe_sdk import Noul, TypeSafeClient

from headingway import Index, OpenAICompatibleEmbedder

QUESTION = "Does passage P{} state information usable in a direct answer to the query?"


class JevReranker:
    identifier = "jev-1.16.0"

    def __init__(self):
        self.client = TypeSafeClient(model=self.identifier)  # reads TYPESAFE_API_KEY

    def rerank(self, query, texts):
        response = self.client.system_one(
            state={
                "query": query,
                "passages": {f"P{i}": text for i, text in enumerate(texts)},
            },
            questions={f"P{i}": Noul(instructions=QUESTION.format(i)) for i in range(len(texts))},
        )
        return [response.nouls[f"P{i}"].noul for i in range(len(texts))]


embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index("docs", embedder=embedder, reranker=JevReranker())
```

Each answer is the probability of yes. Put the candidates in the shared `state`, not into the questions: in our tests that sorted clearly better. Name a fixed model version: with an alias such as `jev-latest`, the model can change, and your limit may no longer fit. For another provider, only `__init__()` and the request in `rerank()` change.

## Custom and hosted rerankers

Implement the `Reranker` protocol: an `identifier` and `rerank(query, texts)`, returning one score per text, higher for better:

```python
class HostedReranker:
    identifier = "my-reranker"

    def __init__(self, client):
        self.client = client  # your provider's client

    def rerank(self, query, texts):
        try:
            return self.client.scores(query, list(texts))
        except Exception:
            return [0.0] * len(texts)  # equal scores keep the search's order
```

- **Errors:** an error raised in `rerank()` makes the search fail; there is no fallback as for embedders. Catch it where you call headingway, or return equal scores as above, but not together with `min_score` (see below).
- **Follow-up questions:** if you pass [`history`](context.md#follow-up-questions), `context()` searches twice and compares the scores of both. They must mean the same in every call. If they don't, pass a [rewritten question](context.md#question-rewriting) without `history`.
- **Privacy:** a hosted reranker receives every search query and the text of the candidates. See [Security](security.md#data-privacy).

## Drop weak results with `min_score`

Search always returns its best matches, even when the docs don't cover the question. If your reranker's scores mean the same for every question, such as the probabilities of a decision model, `min_score` can drop the weak ones:

```python
session = index.session(min_score=0.5)  # the search tool and session.context()
context = index.context(question, min_score=0.5)  # classic RAG
```

If nothing is left, the model is told that nothing was found, instead of getting sections that don't answer the question. With the Jev example and this limit, that happened for 32 of 36 questions our test docs can't answer, and for none of the 91 they can ([details](../benchmarks.md#smaller-tests)).

- **Choose the limit on your own questions,** including some your docs can't answer. A limit that is too high hides good sections, and the right one differs between models and docs. If you only want better results, sort without a limit.
- **Not every reranker suits this.** In our tests, `bge-reranker-v2-m3` sorted well on these docs but scored some right sections close to 0, so no limit worked.
- **Watch what is dropped:** steps report it as [`below_min_score`](observability.md).
- **Don't return equal scores when the reranker fails.** They can fall below the limit, and an outage would look like "not in the docs". Raise the error instead.
- **Python only:** the MCP server and the command line don't have this option.
- **Without a reranker,** leave it off: the search's own scores don't compare across questions. If the embedder fails, a session ignores the limit, because keyword scores are on another scale.
