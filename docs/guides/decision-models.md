# Decision models

A **decision model** answers a question with a probability instead of text, such as "Does this passage help answer the question?" → 0.92. You can plug one in as a [reranker](search.md#reranking), and use it for two things:

- **Sort:** the sections it finds most useful come first.
- **Drop:** sections below a limit are left out. If none is left, the model is told that nothing was found, instead of getting sections that don't answer the question.

```text
question -> hybrid search -> top 20 candidates -> decision model -> best 5 above the limit
```

marksift ships no decision model and doesn't depend on one. Any model that gives one score per text works, hosted or your own.

## Example

This one uses [Jev by TypeSafe](https://docs.typesafe.ai/), a hosted decision model, through its [Python SDK](https://docs.typesafe.ai/sdk/python), which needs Python 3.11 or newer:

```sh
pip install typesafe-sdk
export TYPESAFE_API_KEY="..."
```

The reranker sends all candidates together and asks one yes/no question (`Noul` in the SDK) about each:

```python
from typesafe_sdk import Noul, TypeSafeClient

from marksift import Index, OpenAICompatibleEmbedder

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

## Dropping weak results

Sorting works right away. To drop results too, set `min_score`:

```python
session = index.session(min_score=0.5)  # the search tool and session.context()
context = index.context(question, min_score=0.5)  # classic RAG
```

0.5 is only a starting point. [Noticing that the docs have no answer](search.md#noticing-that-the-docs-have-no-answer) explains how to choose the limit and how to see what was dropped.

## What we measured

With this example and `jev-1.16.0`, on the top 20 results of each search ([details](../benchmarks.md#decision-models)):

- **Sorting:** on real support questions, it found 8 percentage points more of the right articles in the top 5 than search alone. `bge-reranker-v2-m3` did not improve these searches. We have not compared it with newer or hosted rerankers.
- **Noticing missing answers:** with a limit of 0.5, nothing was left for 32 of 36 questions our test docs can't answer, and something was left for all 91 they can.
- **Dropping has a risk:** a limit that is too high also removes right sections. If you only want better results, sort without one.

## Before you use one

- **Measure it on your own questions,** with and without the model, and in the languages of your docs and users. See [Measuring quality](evaluation.md).
- **Errors:** if `rerank()` raises, the search fails, so catch the error where you call marksift. Don't return equal scores instead when you use `min_score`: below the limit, an outage would look like "not in the docs".
- **Speed and cost:** every search sends all candidates to the model. Lower `rerank_candidates` (20 by default) to send fewer.
- **Privacy:** a hosted model receives every search query and the text of the candidates. See [Security](security.md).
