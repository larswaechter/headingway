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

The reranker asks one yes/no question (`Noul` in the SDK) per candidate, all in one request:

```python
from typesafe_sdk import Noul, TypeSafeClient

from marksift import Index, OpenAICompatibleEmbedder

QUESTION = "Does this passage state information usable in a direct answer?"


class JevReranker:
    identifier = "jev-1.16.0"

    def __init__(self):
        self.client = TypeSafeClient(model=self.identifier)  # reads TYPESAFE_API_KEY

    def rerank(self, query, texts):
        response = self.client.system_one(
            state={"query": query},
            questions={
                str(i): Noul(instructions={"question": QUESTION, "passage": text})
                for i, text in enumerate(texts)
            },
        )
        return [response.nouls[str(i)].noul for i in range(len(texts))]


embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index("docs", embedder=embedder, reranker=JevReranker())
```

Each answer is the probability of yes. Name a fixed model version, as here: with an alias such as `jev-latest`, the model can change, and your limit may no longer fit. For another provider, only `__init__()` and the request in `rerank()` change.

## Dropping weak results

Sorting works right away. To drop results too, set `min_score`:

```python
session = index.session(min_score=0.5)  # the search tool and session.context()
context = index.context(question, min_score=0.5)  # classic RAG
```

0.5 is only a starting point. [Noticing that the docs have no answer](search.md#noticing-that-the-docs-have-no-answer) explains how to choose the limit and how to see what was dropped.

## What we measured

With `jev-1.16.0` and the question from the example, on the top 20 results of each search ([details](../benchmarks.md#decision-models)):

- **Sorting:** on real support questions, it found 5 to 7 percentage points more of the right articles in the top 5 than search alone. `bge-reranker-v2-m3` did not improve these searches.
- **Noticing missing answers:** with a limit of 0.5, nothing was left for 31 of 36 questions our test docs can't answer, and for 4 of 91 they can.
- **Dropping is not free:** a limit also removes some right sections. If you only want better results, sort without one.

## Before you use one

- **Measure it on your own questions,** with and without the model, and in the languages of your docs and users. See [Measuring quality](evaluation.md).
- **Errors:** if `rerank()` raises, the search fails, so catch the error where you call marksift. Don't return equal scores instead when you use `min_score`: below the limit, an outage would look like "not in the docs".
- **Speed and cost:** every search sends all candidates to the model. Lower `rerank_candidates` (20 by default) to send fewer.
- **Privacy:** a hosted model receives every search query and the text of the candidates. See [Security](security.md).
