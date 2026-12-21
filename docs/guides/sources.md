# Sources and refreshing

## Folders and files

A path is the simplest source. A folder includes every `.md` file in it and its subfolders; a file path indexes that one file:

```python
index = Index("docs")
index = Index("docs", "handbook", "CHANGELOG.md")  # several sources
```

With several folders, each folder's name becomes the prefix of its documents' names (`docs/setup.md`, `handbook/travel.md`), so names stay unique.

For more control, use the source classes:

```python
from marksift import FileSource, FolderSource, Index

index = Index(
    FolderSource(
        "docs", include=["**/*.md", "**/*.markdown"], exclude=["drafts/**"], prefix="docs"
    ),
    FileSource(["README.md", "CHANGELOG.md"]),
)
```

- `FolderSource(path, include=..., exclude=..., prefix=None)`. With `prefix`, names start with it (`docs/setup.md`). Use one when you combine sources: two documents with the same name, such as `README.md` in both, raise a `ValueError`. Hidden files and folders and `node_modules` are excluded by default; passing `exclude` replaces those defaults. Links that lead outside the folder are skipped.
- `FileSource(paths, root=None)`. Names are relative to `root`, or by default to the closest folder that contains all the files.

Document names are used in references and citations, so keep them stable.

## Text from a database, CMS or API

`TextSource` indexes markdown held in memory:

```python
from marksift import TextSource

source = TextSource(
    {"faq/cards.md": "# Cards\n\n...", "faq/refunds.md": "# Refunds\n\n..."},
    metadata={"faq/cards.md": {"audience": "public", "product": "cards"}},
)
index = Index(source)
```

Frontmatter in the text works too; metadata you pass wins over frontmatter with the same key.

## Your own source

Anything with a `documents()` method that yields `Document` objects is a source. Yield a `SkippedDocument` for content that cannot be loaded, so it is reported instead of failing the whole index:

```python
from marksift import Document, SkippedDocument


class HelpCenterSource:
    def __init__(self, client):
        self.client = client

    def documents(self):
        for article in self.client.articles():
            if article.body is None:
                yield SkippedDocument(article.slug, "no body")
                continue
            yield Document(
                name=f"help/{article.slug}.md",
                text=article.body,
                metadata={"audience": article.audience, "updated": article.updated_at},
            )
```

Names must be unique within the source.

## Refreshing

The index loads its sources on first use. Call `refresh()` after documents change:

```python
report = index.refresh()
print(report.added, report.changed, report.removed)
for skipped in report.skipped:
    print(skipped.name, skipped.reason)
```

Refresh compares content hashes: only new and changed documents are chunked and embedded again, and removed ones are deleted. With an [index file](../how-it-works.md#storage), this makes restarts and refreshes fast. A refresh without changes takes 0.02 s for FastAPI's docs (159 files) and 2 s for MDN (14,824 files).

Files that are not valid UTF-8 or cannot be read are skipped and listed in `report.skipped`. There is no file watcher: call `refresh()` when your content changes, for example on a schedule or after a deploy. The [MCP server](mcp.md) refreshes by itself.

## Chunk settings

| Option | Default | Meaning |
|---|---|---|
| `chunk_size` | 500 | Maximum tokens per chunk |
| `chunk_overlap` | 50 | Overlap when a section is split |
| `include_headings` | `True` | Start every chunk with its heading path |
| `count_tokens` | estimate | A function counting tokens, e.g. from your model's tokenizer |
| `chunker` | `MarkdownChunker` | Your own chunker; the settings above are then ignored |

Changing them rebuilds the index on the next refresh.

### Counting tokens

Chunk sizes and token budgets use `estimate_tokens()`, about four characters per token. That is close enough for sizing. Where the exact count matters, for example to stay within an embedding model's input limit, pass your model's tokenizer:

```python
import tiktoken

encoding = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(encoding.encode(text))


index = Index("docs", count_tokens=count_tokens)
```

Use a named function: the index notices a different counter by its name, so swapping one lambda for another does not rebuild it.

## Your own chunker

A chunker turns a `Document` into a `ChunkResult`: its sections (the heading tree) and its chunks. Writing one from scratch is rarely needed; wrapping `MarkdownChunker` covers most cases. This one drops chunks that only hold a template placeholder, such as MDN's `{{Compat}}`:

```python
import dataclasses

from marksift import ChunkResult, Document, Index, MarkdownChunker


class SkipBoilerplate:
    def __init__(self) -> None:
        self.inner = MarkdownChunker(chunk_size=500)
        # Change v1 when the rules change.
        self.fingerprint = f"skip-boilerplate:v1:{self.inner.fingerprint}"

    def chunk(self, document: Document) -> ChunkResult:
        result = self.inner.chunk(document)
        kept = tuple(c for c in result.chunks if not self.is_boilerplate(c.text))
        return dataclasses.replace(result, chunks=kept)

    def is_boilerplate(self, text: str) -> bool:
        body = text.split("\n\n", 1)[-1]  # without the heading path
        return body.strip() == "{{Compat}}"


index = Index("docs", chunker=SkipBoilerplate())
```

- Dropped chunks disappear from `search` and `read`; a section without any chunks left also disappears from the outline.
- `fingerprint` tells the index when the chunking changed, so it rebuilds. Without one, the class name is used, and changes to your rules are not noticed.
- Every chunk must belong to the document being chunked; the index checks this.
