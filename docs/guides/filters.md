# Filters and access control

Filters restrict which chunks a search, `context()` or a tool call can see. They are plain dictionaries:

```python
from marksift import Index

index = Index("docs")
index.search("refunds", filters={"tags": {"any": ["billing", "cards"]}, "lang": "de"})
session = index.session(filters={"audience": "public"})
```

## Fields

- **Frontmatter:** any field, such as `tags`, `lang`, `product` or `audience`. Every chunk inherits its document's metadata.
- **From a source:** metadata passed to `TextSource` or yielded by your own source.
- **Built-in:** `path` (the document name), `folder` and `heading_path`, so you can filter by location without frontmatter.

`index.info().metadata` lists the fields in your docs and their most common values.

## Operators

| Kind | Example |
|---|---|
| Equals | `"lang": "de"`; on a list field, the list contains the value |
| Any of | `{"any": ["billing", "cards"]}` |
| All of | `{"all": ["cards", "api"]}` |
| Not | `{"not": "internal"}` or `{"not": ["internal", "draft"]}` |
| Range | `{"gte": 2}`, `{"lt": 5}`, `{"after": "2026-01-01"}`, `{"before": "2027-01-01"}` |
| Path pattern | `{"glob": "guides/**"}` |
| Exists | `{"exists": True}` |

- Conditions on different fields are combined with AND.
- A missing field does not match, except under `not` and `{"exists": False}`. For access control, prefer `"audience": "public"` over `{"not": "internal"}`, so a file someone forgot to label stays hidden.
- If a file's frontmatter cannot be read, marksift warns and gives it a `frontmatter_error` field instead of its metadata. Filters on fields it lacks then never match, not even with `not`, so a typo in the frontmatter does not expose a file. List such files with `{"frontmatter_error": {"exists": True}}`.
- `tags` compare case-insensitively, and `tags: a, b` in frontmatter equals a list.
- Unknown operators raise a `ValueError`, so a typo never silently shows everything.
- Filters apply before ranking, so the top results always come from the allowed chunks.

## Application filters and model filters

- **Application filters** are set in code on `search()`, `context()` and `session()`. The model never sees them and cannot change them, so use them for access control: one index, and each user gets the filter for what they may see.
- **Model filters** are optional: with `session(model_filters=...)` you choose which fields the `search` tool accepts. See [Letting the model filter](model-loop.md#letting-the-model-filter).

The effective filter is application filter AND model filter: the model can narrow, never widen. The same filters apply to `search`, `outline` and `read`, and references to hidden documents are never suggested in error messages.

On the command line: `marksift search docs "refunds" --filter lang=de --filter '{"tags": {"any": ["billing"]}}'`.
