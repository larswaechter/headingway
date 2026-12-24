# How it works

```mermaid
flowchart TB
    sources["<b>Sources</b><br/>folders · files · text · your own"]
    chunker["<b>Markdown chunker</b><br/>frontmatter · heading tree · chunks"]
    embedder["<b>Embedder</b> (optional)<br/>Ollama · OpenAI · Hugging Face"]
    store["<b>Store</b><br/>in memory or one SQLite file"]
    reranker["<b>Reranker</b> (optional)<br/>local · decision model · your own"]

    subgraph app["Your app"]
        direction LR
        search["<b>search()</b><br/>keyword · vector · hybrid"]
        context["<b>context()</b><br/>top results for a prompt"]
        session["<b>session()</b><br/>tools: search · outline · read"]
    end

    model["<b>Your model</b>"]

    sources --> chunker
    chunker --> store
    chunker -. chunks .-> embedder
    embedder -. vectors .-> store
    store --> app
    store -. top 20 .-> reranker
    reranker -. best 5 .-> app
    context --> model
    session <-->|tool calls| model
```

1. **Sources** yield documents: markdown files from a folder, or text from a database or API.
2. The **chunker** reads each document's frontmatter as metadata, builds its tree of headings and cuts it into chunks.
3. An optional **embedder** turns each chunk, and later each search query, into a vector, for search by meaning.
4. The **store** keeps documents, sections, chunks and vectors, in memory or in one SQLite file.
5. An optional **[reranker](guides/reranking.md)** reads the best search results together with the query and sorts them again.
6. Your app searches directly, builds a prompt with `context()`, or gives the model tools with `session()`.

## Chunks

Every heading starts a section, and every section becomes one or more chunks. A chunk never crosses a section boundary, and it starts with its heading path. This is the `## AirSense A4` section of `products/sensors.md`:

```text
Sensors > AirSense A4

Measures air temperature, relative humidity and CO2.

- **CO2 range:** 400 to 5,000 ppm
- **Battery life:** about 14 months, because the CO2 cell draws more power
```

The heading path adds the context the text itself lacks: "Battery life: about 14 months" alone does not say which device it is about. The path is part of the indexed and embedded text, so a search for "AirSense battery" finds it.

The rules:

- For `# A`, `## B`, `### C`, `## D`, each with text, the chunks are `A`, `A > B`, `A > B > C` and `A > D`.
- A heading with no text of its own gets no chunk, but appears in its children's paths.
- Text before the first heading becomes its own chunk, labelled with the file name.
- `#` lines inside code blocks are not headings. Headings underlined with `===` or `---` count.
- HTML comments (`<!-- ... -->`) are left out of chunks and of what `read` returns, because readers of the page don't see them either. Comments shown in code stay.
- Sections longer than `chunk_size` (500 tokens by default) are split between paragraphs and list items. The end of one chunk is repeated at the start of the next only if it is a whole block of at most 50 tokens (`chunk_overlap`), such as a short paragraph; longer paragraphs are not repeated. Code blocks and tables stay whole where they fit. An oversized table is split between rows, with its header repeated in every part; an oversized code block is split by lines and keeps its fences.

Each chunk records its document, heading path, start and end line, token count and metadata. Line numbers refer to the original file.

## Metadata

YAML frontmatter becomes the document's metadata, and every chunk inherits it:

```markdown
---
title: Sensors
tags: [hardware, sensors]
lang: en
audience: public
---
# Sensors
```

[Filters](guides/filters.md) use these fields, plus the built-in fields `path`, `folder` and `heading_path`, so you can filter by location without any frontmatter.

## References

Every section has a reference: the document name plus an anchor made from its heading, such as `products/sensors.md#airsense-a4`. The model uses it to read a section and to cite it, and your app can [turn it into a link](guides/citations.md#link-citations-to-your-docs-site).

The anchors follow GitHub's rules, so duplicate headings get a number at the end. If a heading sets its own ID, as in `## Install FastAPI { #install }`, the reference uses that: `guide.md#install`.

## Tools

A session offers the model three tools. Only `search` counts towards the search limit.

| Tool | Arguments | Returns |
|---|---|---|
| `search` | `query`; optional `limit` and the filter fields you allow | The best matching sections, with references and text |
| `outline` | optional `path` (folder, document or section) and `depth` | The table of contents, with references |
| `read` | `path` (document or section reference); optional `include_subsections`, `part` | The whole text, cut to a token budget, with a note on how to read the rest |

A search result looks like this:

```xml
Found 1 section:

<source ref="support/warranty-and-returns.md#warranty" heading="Warranty and returns > Warranty" lines="11-13">
The Brimloop Hub has a warranty of 30 months from delivery. Sensors have a warranty of 18 months. Batteries are not covered.
</source>
```

Some details that make the tools work well with models:

- **Quoted phrases must appear in the text**, in every search mode: `"ERR_402"` only finds sections containing that code.
- **Split sections say so.** A result from a section that was split into several chunks carries `part="2/4"` and a line telling the model to `read` the whole section, so it does not answer from half a list or table.
- **Mistakes come back as messages the model can act on.** An unknown reference such as `products/sensor.md` returns `No document 'products/sensor.md'. Did you mean: products/sensors.md?`. Documents hidden by filters are never suggested.

The outline looks like this:

```text
products/brimloop-hub.md
  Brimloop Hub [products/brimloop-hub.md#brimloop-hub]
    Specifications [products/brimloop-hub.md#specifications]
    Buttons [products/brimloop-hub.md#buttons]
      Pairing button [products/brimloop-hub.md#pairing-button]
```

## Storage

By default everything is kept in memory and rebuilt on each start. With `index_path`, the index is kept in one SQLite file: documents, the section tree, chunks, metadata and vectors. On open, the file is loaded into memory and searched there, so results are identical either way.

- **Refresh** compares content hashes. Only new and changed documents are chunked again, and only text that is new in them is embedded; removed ones are deleted.
- **Changing the embedder or chunk settings** rebuilds the index on the next refresh. Vectors from different models cannot be compared, so another embedder embeds all docs again. With new chunk settings, unchanged chunks keep their vectors.
- **Writes are atomic:** a failed refresh leaves the index as it was, in memory and in the file. If the embedder is down when your app starts, an index file from an earlier run [still answers](guides/web-app.md#keep-the-index-up-to-date). One process should write to an index file at a time.
- **Other files are safe:** if `index_path` points to a file headingway did not create, it raises a `ValueError` and leaves the file alone.

Why not a vector database? headingway is built for documentation: hundreds to tens of thousands of chunks. At that size, comparing every vector takes milliseconds with numpy (the `fast` extra; without it, a search over thousands of chunks can take a noticeable part of a second), and SQLite ships with Python, so there is no server to run. The `outline` and `read` tools also need the section tree, which vector databases do not hold. If you need another backend, implement the [`Store` protocol](reference/api.md#storage); it may still change before 0.1.
