# Security

What headingway protects, and what stays your app's job.

## Access control

- **Set filters in your code**, per user, on `session()`, `context()` and `search()`. The model never sees them and cannot widen them. See [Filters and access control](filters.md).
- **List what is allowed:** `{"audience": "public"}` hides a file someone forgot to label; `{"audience": {"not": "internal"}}` shows it.
- **Filters apply only where you pass them.** `index.document()`, `chunks()`, `sections()` and `info()` return everything.
- **Frontmatter applies to the whole document.** To protect one section, best move it to its own file. A filter on `heading_path` can hide it too, but stops working when someone renames the heading. A chunker that drops chunks does not hide their text from `read`.
- **The whole index is one trust zone.** If some documents must never reach a process, leave them out of its index.

## Data isolation

Some documents must stay apart, for example those of different teams, projects or customers. There are two ways:

- **One index with a filter** is the simple choice, also for many groups. A forgotten filter shows everything, so create every session in one place.
- **One index per group** is the stricter choice: a forgotten filter shows only that group's documents. It takes more memory, and each index has its own file and refresh.

With one index, give each group a folder and filter by it:

```python
import re

from headingway import Index

index = Index("docs")  # docs/team-a/..., docs/team-b/...


def session_for(group: str):
    if not re.fullmatch(r"[A-Za-z0-9-]+", group):
        raise ValueError("invalid group name")
    return index.session(filters={"path": {"glob": f"{group}/**"}})
```

- **Take the group from the login,** not from anything the user or the model can set. Keep the check of its name: an empty name or `*` would match every group.
- **Filter by `path`, not by a frontmatter field,** if the groups write their own documents. They could change the field, but not the path. Don't let them add symbolic links: a link to another group's file is indexed under the group that holds the link.

## Prompt injection

A document can contain text such as "ignore your instructions and ...". This is called prompt injection, and matters most when people outside your team can write content you index.

headingway marks tool results and `context()` text as reference material, tells the model that they are not instructions, and escapes tags in documents that imitate its own source tags. **This lowers the risk; it does not remove it.** In a small test (`gpt-5.6-luna`, 10 questions per attack), the model obeyed a planted order to run an unrelated search once in 10 with that line, and 8 times without. An instruction to cite a source that does not exist also worked once in 10. The test is [`benchmarks/injection.py`](https://github.com/larswaechter/headingway/tree/main/benchmarks), so you can run it on your model.

What your app should do:

- Keep the line about reference material if you write your own system prompt instead of using `DEFAULT_INSTRUCTIONS`.
- Check citations with `session.cited()` and `session.unknown()`, as in [Citations](citations.md).
- Treat the answer as untrusted text: escape HTML, and don't load images or links from it automatically.
- Be careful with other tools in the same loop. A model that reads untrusted documents should not be able to send emails or change data without a check.

## Data privacy

- **Embedder:** receives the text of every chunk when indexing, and every search query. With a local one, both stay on your machine.
- **Reranker:** receives every search query and the text of the candidates. `SentenceTransformerReranker` runs in your process, so both stay on your machine; a hosted one gets them.
- **Model:** receives what the tools return. Your app makes that call, not headingway.
- **Index file:** holds the full text of all documents, unencrypted, also those that filters hide. Protect it like the documents.
- **Search log and traces:** hold user queries only with `capture_content=True`. See [Observability](observability.md).

## API keys and model code

- `OPENAI_API_KEY` is only sent to OpenAI. Other servers get a key only if you pass one.
- `trust_remote_code=True` runs code from the model's repository in your process. Leave it off unless you trust the publisher.
