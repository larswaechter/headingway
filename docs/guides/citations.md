# Citations

`DEFAULT_INSTRUCTIONS` asks the model to cite its sources in square brackets, as a document name plus a heading anchor:

```text
The warranty is 30 months [support/warranty.md#warranty].
```

## Checking an answer

A model can also cite a source that does not exist or that it never read, for example because [a document told it to](security.md#instructions-hidden-in-documents). The session knows what its tools returned, so check the answer before you show it:

```python
session.cited(answer)  # ["support/warranty.md#warranty"]: the model received these
session.unknown(answer)  # ["legal/approved.md#approved"]: made up, or never received
```

## Linking to your docs site

Turn the sources the model received into links, and remove the others. `to_url()` depends on your site, so adapt it:

```python
DOCS_URL = "https://docs.example.com"


def to_url(ref: str) -> str:
    """support/warranty.md#warranty -> https://docs.example.com/support/warranty/#warranty"""
    path, _, anchor = ref.partition("#")
    page = path.removesuffix(".md")
    page = "" if page == "index" else page.removesuffix("/index")
    url = f"{DOCS_URL}/{page}/" if page else f"{DOCS_URL}/"
    return f"{url}#{anchor}" if anchor else url


def link_citations(answer: str, session) -> str:
    cited, unknown = session.cited(answer), session.unknown(answer)

    for ref in cited:
        answer = answer.replace(f"[{ref}]", f"[{ref}]({to_url(ref)})")
    for ref in unknown:
        answer = answer.replace(f"[{ref}]", "[source not found]")

    return answer
```

Call `link_citations(answer, session)` on the model's final text, at the end of `ask()`. The answer from above becomes:

```text
The warranty is 30 months [support/warranty.md#warranty](https://docs.example.com/support/warranty/#warranty).
```

The anchors are the IDs you set in headings, such as `{ #install }`, and otherwise follow GitHub's rules (`github_slug()`). Most static site generators create the same ones for simple headings; check a few of yours with punctuation or non-English characters.

## What the check covers

- **It does not check whether the source supports the statement**, only that the model received it. In one of our tests, a model gave a pricing plan that doesn't exist the limit of a real one and cited the pricing table: a wrong answer with a valid source.
- **Each question has its own session.** A source cited again from an earlier answer is unknown, unless the model looked it up again.
- **Received** means that `search`, `read` or `session.context()` returned text from the section. Citing the section or document around it is fine too. Of a long page that `read` returns in parts, only the sections on the parts the model received count. Headings from `outline` don't count, because the model has not seen their text.
- **Other spellings**, such as `[a.md#x, b.md#y]` or `[see a.md#x]`, are checked too, but the code above only links or removes a source that stands alone in its brackets.
- **Made-up names:** `unknown()` recognizes a made-up source by its anchor or its markdown file name, so it misses one that has neither. Web addresses are ignored. If the name contains spaces, it reports only the last part.
