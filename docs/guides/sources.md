# Sources and chunking

## Markdown files

A path is the simplest source. A folder includes every `.md` file in it and its subfolders; a file path indexes that one file:

```python
index = Index("docs")
index = Index("docs", "handbook", "CHANGELOG.md")  # several sources
```

With several folders, each folder's name becomes the prefix of its documents' names (`docs/setup.md`, `handbook/travel.md`), so names stay unique.

For more control, use the source classes:

```python
from headingway import FileSource, FolderSource, Index

index = Index(
    FolderSource(
        "docs",
        include=["**/*.md", "**/*.markdown"],
        # The last three are the defaults, which your own list replaces.
        exclude=["drafts/**", "**/.*", "**/.*/**", "**/node_modules/**"],
        prefix="docs",
    ),
    FileSource(["README.md", "CHANGELOG.md"]),
)
```

- `FolderSource(path, include=..., exclude=..., prefix=None)`. With `prefix`, names start with it (`docs/setup.md`). Use one when you combine sources: two documents with the same name, such as `README.md` in both, raise a `ValueError`. Hidden files and folders and `node_modules` are excluded by default; passing `exclude` replaces those defaults, so repeat them as above. Links to files outside the folder are skipped, and links to folders are not followed.
- `FileSource(paths, root=None)`. Names are relative to `root`, or by default to the closest folder that contains all the files.

Document names are used in references and citations, so keep them stable.

## Text in memory

`TextSource` indexes markdown held in memory:

```python
from headingway import TextSource

source = TextSource(
    {"faq/cards.md": "# Cards\n\n...", "faq/refunds.md": "# Refunds\n\n..."},
    metadata={"faq/cards.md": {"audience": "public", "product": "cards"}},
)

index = Index(source)
```

Frontmatter in the text works too; metadata you pass wins over frontmatter with the same key.

`TextSource` keeps the texts it was given, so `refresh()` finds nothing new in it. For content that changes while your app runs, write a [custom source](#custom-sources), which loads the current content on every refresh.

## Custom sources

To load content from a database, CMS or API, write your own source: any object with a `documents()` method that yields `Document` objects. Yield a `SkippedDocument` for content that cannot be loaded, so it is reported instead of failing the whole index:

```python
from headingway import Document, SkippedDocument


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

- `documents()` runs on every refresh and must yield **all** documents, not only the changed ones. A document that is missing is removed from the index, so raise an error when the system behind it cannot be reached, rather than yielding nothing: a failed refresh leaves the index as it was.
- A `SkippedDocument` also removes the version indexed earlier. If it should stay searchable while a page cannot be loaded, raise instead.
- Names must be unique within the source.
- Frontmatter in the text is read here too; metadata you set wins over frontmatter with the same key. Leaving a field out of `metadata` does not remove it: set another value, or remove it from the text.

## Other file formats

headingway reads only markdown, so convert HTML, Word or PDF files first and index the result. Any converter works, as long as it keeps the **headings**: they decide where chunks start, what `outline` shows and what an answer can cite.

Convert into a folder rather than on every refresh. It runs once, you can check and correct the result, and headingway only processes files that changed. When you delete an original file, delete its converted copy too, or it stays in the index.

### HTML and Word

[MarkItDown](https://github.com/microsoft/markitdown) keeps headings, lists and tables:

```sh
pip install "markitdown[docx]"
```

```python
from pathlib import Path

from markitdown import MarkItDown

from headingway import Index

source, target = Path("website"), Path("docs/website")
converter = MarkItDown()

for path in source.rglob("*.html"):  # or "*.docx"
    markdown = converter.convert_local(path).markdown

    file = target / path.relative_to(source).with_suffix(".md")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(markdown, encoding="utf-8")

index = Index("docs")
```

Menus and footers of a web page end up in the text too, and then match searches on every page. If you can, convert only the main content, or use the files your site is built from: they are often markdown already.

### PDF

A PDF stores how a page looks, not what is a heading, so use a converter that recognizes headings from the layout. [Docling](https://github.com/docling-project/docling) does this with models that run on your machine and download on first use:

```sh
pip install docling
```

```python
from pathlib import Path

from docling.document_converter import DocumentConverter

converter = DocumentConverter()
markdown = converter.convert("manual.pdf").document.export_to_markdown()

Path("docs/manual.md").write_text(markdown, encoding="utf-8")
```

- **Plain text extraction is not enough.** In our test, MarkItDown turned the headings of a PDF into normal text, so the whole file became one section.
- **Check the result** with `headingway chunks docs --document manual.md`, above all the headings and tables.
- **Check all files at once** with [`headingway check docs`](../reference/cli.md#headingway-check). It lists files without text and very long sections, where the conversion may have lost the headings.
- **Citations name a heading, not a page,** because page numbers are lost.

## Obsidian

An Obsidian vault is a folder of markdown files, so index it like any other folder. The `.obsidian` and `.trash` folders are skipped, because they are hidden:

```python
from headingway import Index

index = Index("vault")
index.search("watering")
```

To leave out private notes, exclude their folder:

```python
from headingway import FolderSource, Index

index = Index(
    FolderSource(
        "vault",
        # The last three are the defaults, which your own list replaces.
        exclude=["Private/**", "**/.*", "**/.*/**", "**/node_modules/**"],
    )
)
```

- **Tags and other properties** at the top of a note are frontmatter, so you can [filter](filters.md) by them, for example with `filters={"tags": "garden"}`. Tags inside the text, such as `#garden`, are only text.
- **Links are not followed.** `[[Tomatoes]]` and embedded notes such as `![[Tomatoes]]` stay as they are written.
- **Comments are indexed.** Text between `%%` is hidden in Obsidian's reading view, but search finds it and the model can read it. Exclude notes that must stay private.

To search the vault from Claude Code, Cursor and similar apps, use the [MCP server](mcp.md).

## Refresh the index

The index loads its sources on first use. Call `refresh()` after documents change:

```python
report = index.refresh()
print(report.added, report.changed, report.removed)

for skipped in report.skipped:
    print(skipped.name, skipped.reason)
```

Refresh compares content hashes: only new and changed documents are chunked again, and removed ones are deleted. Within a changed document, only new text is embedded. With an [index file](../how-it-works.md#storage), this makes restarts and refreshes fast. A refresh without changes takes 0.02 s for FastAPI's docs (159 files) and 2 s for MDN (14,824 files).

Files that are not valid UTF-8, files and folders that cannot be read, and links that lead outside the folder are skipped and listed in `report.skipped`. If the main folder itself cannot be read, or the sources suddenly have no documents at all, `refresh()` raises an error and the index stays as it was.

There is no file watcher: call `refresh()` when your content changes, for example on a schedule or after a deploy. The [MCP server](mcp.md) refreshes by itself.

## Chunking

### Chunk settings

| Option | Default | Meaning |
|---|---|---|
| `chunk_size` | 500 | Maximum tokens per chunk |
| `chunk_overlap` | 50 | Tokens that may be repeated when a section is split. Only whole blocks that fit are repeated |
| `include_headings` | `True` | Start every chunk with its heading path |
| `count_tokens` | estimate | A function counting tokens, e.g. from your model's tokenizer |
| `chunker` | `MarkdownChunker` | Your own chunker; the settings above are then ignored, except that `count_tokens` still measures the budgets of `context()` and the tools |

Changing them rebuilds the index on the next refresh and embeds every chunk whose text changed. [Tuning](tuning.md) says when a change is worth trying.

### Token counting

Chunk sizes and token budgets use `estimate_tokens()`, about four characters per token. That is close enough for sizing. Where the exact count matters, for example to stay within an embedding model's input limit, pass your model's tokenizer:

```python
import tiktoken

encoding = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(encoding.encode(text))


index = Index("docs", count_tokens=count_tokens)
```

Use a named function: the index notices a different counter by its name, so swapping one lambda for another does not rebuild it.

### Custom chunkers

A chunker turns a `Document` into a `ChunkResult`: its sections (the heading tree) and its chunks. Writing one from scratch is rarely needed; wrapping `MarkdownChunker` covers most cases. This one drops chunks that only hold a template placeholder, such as MDN's `{{Compat}}`:

```python
import dataclasses

from headingway import Chunk, ChunkResult, Document, Index, MarkdownChunker


class SkipBoilerplate:
    def __init__(self) -> None:
        self.inner = MarkdownChunker(chunk_size=500)
        # Change v1 when the rules change.
        self.fingerprint = f"skip-boilerplate:v1:{self.inner.fingerprint}"

    def chunk(self, document: Document) -> ChunkResult:
        result = self.inner.chunk(document)
        kept = tuple(c for c in result.chunks if not self.is_boilerplate(c))
        return dataclasses.replace(result, chunks=kept)

    def is_boilerplate(self, chunk: Chunk) -> bool:
        return chunk.body.strip() == "{{Compat}}"  # the text without the heading path


index = Index("docs", chunker=SkipBoilerplate())
```

- Dropped chunks disappear from `search`. A section without any chunks left, in itself or its subsections, also disappears from `outline` and `read`. Otherwise `read` still shows the dropped text, because it returns the original document: don't use a chunker to hide confidential text.
- `fingerprint` tells the index when the chunking changed, so it rebuilds. Without one, the class name is used, and changes to your rules are not noticed.
- Every chunk must belong to the document being chunked; the index checks this.
