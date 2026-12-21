# Observability

## Hooks

Register a function to receive a `Step` for every search, context build and tool call:

```python
from marksift import Index

index = Index("docs")


@index.on_event
def log_step(step):
    print(step.kind, step.name, f"{step.duration * 1000:.0f} ms", step.details)
```

`step.kind` is `search`, `context` or `tool_call`. `details` holds counts, timings, scores and section references; with a [reranker](search.md#reranking), searches also report how many candidates were `reranked` and the `rerank_seconds`. Queries, tool arguments and text are included only with `Index(capture_content=True)`, because they are user content.

### Spotting an embedder outage

When the embedder fails, the search tool keeps answering with keyword search. The step of the tool call then has `fallback`, so you can raise an alarm:

```python
@index.on_event
def alert(step):
    if step.details.get("fallback"):
        print("embedder failed, searched by keywords only")
    if step.details.get("error"):
        print(f"{step.name} failed: {step.details['error']}")
```

`ok` is `False` when a tool call returned an error message to the model. `error` is set only for unexpected errors, which `execute()` also raises, and holds the name of the exception.

## Search log

`SearchLog` records every search, including the model's tool searches, to find questions your docs answer badly. It needs `capture_content=True`:

```python
from marksift import Index, OpenAICompatibleEmbedder, SearchLog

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

`weakest(n)` returns the searches with no results first, then the lowest top scores, and `report()` shows how often each query was asked.

A low score is a hint, not proof: it reliably finds wording mismatches ("How heavy is the controller?" when the docs say "Weight") and answers hidden by filters. Questions your docs cannot answer at all often still score well, because they are close to related sections.

## OpenTelemetry

The `otel` extra turns every step into a span, for Langfuse, Arize Phoenix, Grafana, Datadog or any other OpenTelemetry backend:

```python
from marksift.telemetry import OpenTelemetryHook

index.on_event(OpenTelemetryHook())
```

Spans go to the tracer provider your app configured, and attach to the trace that is current when the step finishes, such as the span around your model loop. Tool calls follow the GenAI semantic conventions (`execute_tool search`, `gen_ai.tool.name`); searches and context builds are `marksift.search` and `marksift.context`. Queries and text are recorded only with `capture_content=True`.

## Inspecting the index

When a search does not find what you expect, the CLI shows what is in the index and how a query scores, without a model:

```sh
marksift info docs                        # documents, chunks, metadata fields
marksift chunks docs --document setup.md  # how a file was chunked
marksift search docs "reset the hub" --full
```

The same in Python:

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
