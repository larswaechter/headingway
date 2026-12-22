# Security

What marksift protects, and what stays your app's job.

## Access control

- **Set filters in your code**, per user, on `session()`, `context()` and `search()`. The model never sees them and cannot widen them. See [Filters and access control](filters.md).
- **List what is allowed:** `{"audience": "public"}` hides a file someone forgot to label; `{"audience": {"not": "internal"}}` shows it.
- **Filters apply only where you pass them.** `index.document()`, `chunks()`, `sections()` and `info()` return everything.
- **Frontmatter applies to the whole document.** To protect one section, best move it to its own file. A filter on `heading_path` can hide it too, but stops working when someone renames the heading. A chunker that drops chunks does not hide their text from `read`.
- **The whole index is one trust zone.** If some documents must never reach a process, leave them out of its index.

## Separate customers

If customers have their own documents, there are two ways to keep them apart:

| | One index with a filter | One index per customer |
|---|---|---|
| **Fits** | Many customers | Few customers, or strict separation |
| **A forgotten filter** | Shows other customers' documents | Shows only that customer's documents |
| **Cost** | Search slows down as all documents together grow | One open file per index, more memory, and each index is refreshed on its own |

With one index, give each customer a folder and build every session in one place, so the filter cannot be forgotten:

```python
from marksift import Index

index = Index("docs")  # docs/acme/..., docs/globex/...


def session_for(customer_id: str):
    return index.session(filters={"path": {"glob": f"{customer_id}/**"}})
```

- **Take the customer from the login,** not from the question or anything else the user or the model can set. Use IDs of letters, digits and hyphens only: `*` in a pattern matches every customer.
- **Filter by `path`, not by a frontmatter field,** if customers write their own documents. They could change the field, but not the path.
- **Test it:** search as one customer for a text that only another customer has.

With one index per customer, you don't have to keep all of them open: open an index file when a customer needs it, and close it with `index.close()`.

## Prompt injection

A document can contain text such as "ignore your instructions and ...". This is called prompt injection, and matters most when people outside your team can write content you index.

marksift marks tool results and `context()` text as reference material, tells the model that they are not instructions, and escapes tags in documents that imitate its own source tags. **This lowers the risk; it does not remove it.** In a small test (`gpt-5.6-luna`, 10 questions per attack), the model obeyed a planted order to run an unrelated search once in 10 with that line, and 8 times without. An instruction to cite a source that does not exist also worked once in 10. The test is [`benchmarks/injection.py`](https://github.com/larswaechter/marksift/tree/main/benchmarks), so you can run it on your model.

What your app should do:

- Keep the line about reference material if you write your own system prompt instead of using `DEFAULT_INSTRUCTIONS`.
- Check citations with `session.cited()` and `session.unknown()`, as in [Citations](citations.md).
- Treat the answer as untrusted text: escape HTML, and don't load images or links from it automatically.
- Be careful with other tools in the same loop. A model that reads untrusted documents should not be able to send emails or change data without a check.

## Data privacy

- **Embedder:** receives the text of every chunk when indexing, and every search query. With a local one, both stay on your machine.
- **Reranker:** receives every search query and the text of the candidates. `SentenceTransformerReranker` runs in your process, so both stay on your machine; a hosted one gets them.
- **Model:** receives what the tools return. Your app makes that call, not marksift.
- **Index file:** holds the full text of all documents, unencrypted, also those that filters hide. Protect it like the documents.
- **Search log and traces:** hold user queries only with `capture_content=True`. See [Observability](observability.md).

## API keys and model code

- `OPENAI_API_KEY` is only sent to OpenAI. Other servers get a key only if you pass one.
- `trust_remote_code=True` runs code from the model's repository in your process. Leave it off unless you trust the publisher.
