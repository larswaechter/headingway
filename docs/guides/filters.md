# Filters and access control

Filters restrict which chunks a search, `context()` or a tool call can see. They are plain dictionaries:

```python
from headingway import Index

index = Index("docs")
index.search("refunds", filters={"tags": {"any": ["billing", "cards"]}, "lang": "de"})

session = index.session(filters={"audience": "public"})
```

## Fields

- **Frontmatter:** any field, such as `tags`, `lang`, `product` or `audience`. Every chunk inherits its document's metadata.
- **From a source:** metadata passed to `TextSource` or yielded by your own source.
- **Built-in:** `path` (the document name), `folder` and `heading_path`, so you can filter by location without frontmatter. They win over metadata fields with the same name.

`index.info().metadata` lists the fields in your docs and their most common values.

## Operators

| Kind | Example |
|---|---|
| Equals | `"lang": "de"` or `{"eq": "de"}`; on a list field, the list contains the value |
| Any of | `{"any": ["billing", "cards"]}` |
| All of | `{"all": ["cards", "api"]}` |
| Not | `{"not": "internal"}` or `{"not": ["internal", "draft"]}` |
| Range | `gt`, `gte`, `lt`, `lte`, such as `{"gte": 2, "lt": 5}`; for dates also `{"after": "2026-01-01"}` and `{"before": "2027-01-01"}`, both without the day itself |
| Path pattern | `{"glob": "guides/**"}` |
| Exists | `{"exists": True}` |

- Conditions on different fields, and several operators on one field, are combined with AND.
- A plain list raises a `ValueError`: say whether you mean `any` or `all`.
- Types count: `version: 2` in frontmatter is a number, so `{"version": 2}` matches and `{"version": "2"}` does not. Dates may be written as text.
- A missing field does not match, except under `not` and `{"exists": False}`. For access control, prefer `"audience": "public"` over `{"not": "internal"}`, so a file someone forgot to label stays hidden.
- If a file's frontmatter cannot be read, because the YAML is invalid, the closing `---` is missing or the first `---` is not at the very start, headingway warns and gives it a `frontmatter_error` field instead of its metadata. Filters on fields it lacks then never match, not even with `not`, so a typo in the frontmatter does not expose a file. [`headingway check`](../reference/cli.md#headingway-check) lists such files, and so does the filter `{"frontmatter_error": {"exists": True}}`.
- `not` compares whole values and knows no patterns: `{"path": {"not": "internal/**"}}` hides nothing, and `{"folder": {"not": "internal"}}` still shows `internal/hr/`. To limit a search to folders, name the allowed ones: `{"path": {"glob": "guides/**"}}`.
- `tags` compare case-insensitively, and `tags: a, b` in frontmatter equals a list.
- Unknown operators raise a `ValueError`, so a typo never silently shows everything.
- Filters apply before ranking, so the top results always come from the allowed chunks.

## Document versions

To keep the docs of several product versions in one index, name the versions in the frontmatter:

```markdown
---
versions: ["4.9", "4.10"]
---
```

Then filter by the version the user has:

```python
session = index.session(filters={"versions": {"any": ["4.10", "all"]}})
```

- **Write versions in quotes.** Without them, YAML reads `4.10` as the number 4.1.
- **Mark pages that apply to every version** with `versions: ["all"]`. A page without the field does not match.
- **Without a filter, search mixes the versions,** and the model may answer from the wrong one.

headingway keeps no history: when a file changes, the old text is gone from the index. To answer questions about an earlier state, keep the old version as its own file.

## Application filters and model filters

- **Application filters** are set in code on `search()`, `context()` and `session()`. The model never sees them and cannot change them, so use them for access control: one index, and each user gets the filter for what they may see.
- **Model filters** are optional: with `session(model_filters=...)` you choose which fields the `search` tool accepts. See [Model filters](model-loop.md#model-filters).

The effective filter is application filter AND model filter: the model can narrow, never widen. The same filters apply to `search`, `outline` and `read`, and references to hidden documents are never suggested in error messages.

Filters apply only where you pass them. `index.document()`, `chunks()`, `sections()` and `info()` show everything, so don't return their results to users unchecked. More in [Security](security.md).

On the command line: `headingway search docs "refunds" --filter lang=de --filter '{"tags": {"any": ["billing"]}}'`. `KEY=VALUE` always compares with text; for numbers and booleans, use JSON: `--filter '{"version": 2}'`.
