# Web app

How to run headingway inside a backend that answers many users at once: one index for the whole process, a session per request, and refreshes that don't interrupt anyone.

## One index, a session per request

- **Create the `Index` once**, when the app starts, and share it between all requests. It holds the whole index in memory; loading it per request would be slow.
- **Create a session for every question.** It is cheap, and it holds that user's filters and limits.
- **Searches and tool calls on one index are safe to run at the same time**, from threads or with the `a`-prefixed async methods.

## FastAPI example

```python
import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from openai import AsyncOpenAI
from pydantic import BaseModel

from headingway import DEFAULT_INSTRUCTIONS, EmbeddingError, Index, OpenAICompatibleEmbedder

index = Index(
    "docs",
    embedder=OpenAICompatibleEmbedder("text-embedding-3-small"),
    index_path="docs.sqlite",
)
client = AsyncOpenAI()


async def refresh_every(seconds: float) -> None:
    while True:
        await asyncio.sleep(seconds)
        try:
            await index.arefresh()  # searches keep working meanwhile
        except Exception as exc:  # e.g. the embedder is down: keep the old index
            print(f"refresh failed: {exc!r}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await index.arefresh()  # load before the first request
    except EmbeddingError as exc:  # an index file from an earlier run still answers
        print(f"refresh failed: {exc!r}")

    task = asyncio.create_task(refresh_every(300))
    yield
    task.cancel()
    index.close()


app = FastAPI(lifespan=lifespan)


class Question(BaseModel):
    text: str


def current_user() -> dict:
    return {"role": "customer"}  # replace with your authentication


def filters_for(user: dict) -> dict:
    if user["role"] == "employee":
        return {}
    return {"audience": "public"}  # only files marked `audience: public`


@app.post("/ask")
async def ask(question: Question, user: dict = Depends(current_user)) -> dict:
    session = index.session(filters=filters_for(user), timeout=30)
    tools = session.openai_responses_tools()
    items: list = [{"role": "user", "content": question.text}]

    for step in range(6):
        response = await client.responses.create(
            model="gpt-5.6-luna",
            instructions=DEFAULT_INSTRUCTIONS,
            input=items,
            **({} if step == 5 else {"tools": tools}),
        )

        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return {"answer": response.output_text}

        items += response.output
        for call in calls:
            result = await session.aexecute(call.name, call.arguments)
            items.append(
                {"type": "function_call_output", "call_id": call.call_id, "output": result.content}
            )

    return {"answer": "No answer within the step limit."}
```

What it shows:

- **Access control lives in your code.** `filters_for()` maps the logged-in user to a filter; the model cannot change it. It lists what customers may see (`"audience": "public"`) rather than what they may not: with `{"not": "internal"}`, a file without an `audience` field would be visible. See [Filters and access control](filters.md).
- **`timeout`** bounds how long one question may keep calling tools. After it, tool calls tell the model to answer with what it has.
- **`aexecute()`** runs the tool call in a worker thread, so a search never blocks the event loop.

To check the citations in the answer and link them to your docs site, see [Citations](citations.md).

For a complete app with a chat page, see the demo [marko](../examples.md#marko).

## Keep the index up to date

There is no file watcher. Call `refresh()` when the content changes:

- **On a schedule**, as in the example above. A refresh without changes takes milliseconds for typical docs, because only changed documents are processed.
- **After a deploy or a CMS webhook**, if your docs change at known times.

Searches keep answering from the current index while a refresh embeds new chunks; the new content appears when the refresh finishes. If a refresh fails, for example because the embedder is unreachable, the index stays as it was. If the embedder is unreachable when your app starts, an index file from an earlier run answers until a refresh succeeds. Until then, a page you have since deleted or marked as internal can still be found as before. Other errors at the start, such as an empty docs folder, are raised. Within one process, refreshes wait for each other.

## Multiple processes

- **One process should write to an index file at a time.** With several worker processes (for example `uvicorn --workers 4`), give each worker its own index file, or build the file once in your deploy step and give each worker a copy.

    Building the file needs no code; use the same embedder and chunk settings as your app, or it is rebuilt on the first refresh:

    ```sh
    headingway info docs --embedder text-embedding-3-small --embedder-url openai --index docs.sqlite
    ```

    Then let each worker copy it when it starts:

    ```python
    import shutil
    import tempfile
    from pathlib import Path

    index_file = Path(tempfile.mkdtemp()) / "docs.sqlite"
    shutil.copy("docs.sqlite", index_file)

    index = Index("docs", embedder=embedder, index_path=index_file)
    ```

    Each worker then refreshes by itself, and embeds later changes itself.

- **Each process holds its own copy of the index in memory**, about 50 bytes per token of docs, plus 4 bytes per embedding dimension for each chunk. See [Benchmarks](../benchmarks.md#indexing-speed-and-memory).
- `with Index(...) as index:` or `index.close()` releases the index file when you are done, for example in tests.

## Upgrade headingway

A new version may split documents differently. The index file is then rebuilt on the first refresh, which can embed all your docs again. With a hosted embedder that costs money, and with large docs it takes time, so build the file in your deploy step rather than when the app starts. Another embedder also embeds all docs again; new chunk settings embed only the chunks that change.

## Monitoring

- **Read [Security](security.md)** before users outside your team get access.
- **Watch for `fallback`** in the tool call steps: it means the embedder failed and the search used keywords only. See [Detect embedder outages](observability.md#detect-embedder-outages).
- Register hooks with `index.on_event()` to log every search and tool call, or send them to OpenTelemetry. See [Observability](observability.md).
- A [search log](observability.md#search-log) collects the questions your docs answer badly, so you know which pages to improve.
