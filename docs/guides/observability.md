# Observability

## Hooks

Register a function to receive a `Step` for every search, context build and tool call:

```python
from headingway import Index

index = Index("docs")


@index.on_event
def log_step(step):
    print(step.kind, step.name, f"{step.duration * 1000:.0f} ms", step.details)
```

`step.details` depends on `step.kind`:

| Kind | Details | With `capture_content=True` also |
|---|---|---|
| `search` | `mode`, `limit`, `filtered` (whether a filter was set), `results` (chunk ids), `scores`; for hybrid search `fusion`; with a [reranker](reranking.md) `reranked` (number of candidates) and `rerank_seconds` | `query` |
| `context` | `results` (section references), `tokens`, `left_out`, `below_min_score` (results dropped by `min_score`); for `session.context()` also `fallback`, `error` | `query` |
| `tool_call` | `ok`, `results` (chunk ids, if a search found any), `below_min_score`, `fallback`, `error` | `arguments`, `content` |

Queries, tool arguments and text are left out by default, because they are user content.

**One request can give several steps.** A `search` tool call gives a `search` step and then a `tool_call` step, and `context()` gives a `search` and a `context` step. `context()` can also give more than one `search` step: with [`history`](context.md#follow-up-questions), it also searches for the new question alone, and if the question quotes words that no section contains, it searches again without the quotes. To count questions and tool calls, use the `context` and `tool_call` steps. Hooks run in the thread of the search, so keep them fast; one that raises only causes a warning.

### Detect embedder outages

When the embedder fails, the search tool keeps answering with keyword search. The step of the tool call then has `fallback`, so you can raise an alarm:

```python
@index.on_event
def alert(step):
    if step.details.get("fallback"):
        print("embedder failed, searched by keywords only")
    if step.details.get("error"):
        print(f"{step.name} failed: {step.details['error']}")
```

`ok` is `False` when a tool call returned an error message to the model. `error` is set only for unexpected errors, which `execute()` also raises, and holds the name of the exception. On a `context` step, it means that `session.context()` could not search and returned an empty text.

## Search log

`SearchLog` records every search, including the model's tool searches, to find questions your docs answer badly. It needs `capture_content=True`:

```python
from headingway import Index, OpenAICompatibleEmbedder, SearchLog

embedder = OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")
index = Index("docs", embedder=embedder, capture_content=True)

log = SearchLog("searches.jsonl")  # optional file, in JSON Lines
index.on_event(log)

# later
print(log.report(10))
```

```text
2 searches, 2 different queries. Weakest:
  no results  'CFO salary'  -> -
       5.413  'warranty'  -> support/warranty-and-returns.md#repairs-outside-warranty:0
```

`headingway log searches.jsonl` prints the same report from the file, and with `--yaml` a draft of [questions for the evaluation](evaluation.md#draft-questions-from-a-search-log).

`weakest(n)` returns the searches with no results first, then the lowest top scores, and `report()` shows how often each query was asked.

- **Several modes:** scores of different modes do not compare. If the log has more than one, for example keyword searches from an embedder outage, `report()` lists each mode separately, and `weakest()` needs `mode="hybrid"`. Hybrid searches with [`fusion="rrf"`](search.md#reciprocal-rank-fusion) are logged as `hybrid-rrf`, because their scores are on another scale.
- **Questions with quotes:** if no section contains the quoted words, `context()` searches again without the quotes. The log then holds both searches, the first with no results, even if the second one found the answer.
- **Follow-up questions:** with [`history`](context.md#follow-up-questions), `context()` logs two searches, one with the previous question and one without. A follow-up such as "And for sensors?" can then look weak on its own, even if the other search found the answer.
- **After a restart:** `SearchLog("searches.jsonl")` starts empty and appends to the file. `SearchLog.load("searches.jsonl")` reads the earlier searches back first.
- **The file** holds what users typed and grows without limit; rotating and deleting it is up to you. In memory, the last 10,000 searches are kept (`max_entries`).

A low score is a hint, not proof: it reliably finds wording mismatches ("How heavy is the controller?" when the docs say "Weight") and answers hidden by filters. Questions your docs cannot answer at all often still score well, because they are close to related sections.

## OpenTelemetry

The `otel` extra turns every step into a span, for Langfuse, Arize Phoenix, Grafana, Datadog or any other OpenTelemetry backend:

```python
from headingway.telemetry import OpenTelemetryHook

index.on_event(OpenTelemetryHook())
```

Spans go to the tracer provider your app configured, and attach to the trace that is current when the step finishes, such as the span around your model loop. Tool calls follow the GenAI semantic conventions (`execute_tool search`, `gen_ai.tool.name`); searches and context builds are `headingway.search` and `headingway.context`. Queries and text are recorded only with `capture_content=True`.

## Inspect the index

When a search does not find what you expect, look at what is in the index and how a query scores. [Troubleshooting](../troubleshooting.md) shows how from the command line. In Python:

```python
info = index.info()
print(info.documents, info.chunks, info.metadata)  # metadata: fields and common values

doc = index.document("setup.md")  # text and metadata, or None

for section in index.sections("setup.md"):  # the heading tree
    print("  " * section.level, section.title, section.id)

for chunk in index.chunks("setup.md"):  # exactly what search sees
    print(chunk.id, chunk.token_count, chunk.heading_path)

for result in index.search("reset the hub"):
    print(result.rank, result.chunk.id, result.keyword_score, result.vector_score)
```
