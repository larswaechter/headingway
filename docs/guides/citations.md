# Citations

`DEFAULT_INSTRUCTIONS` asks the model to cite its sources in square brackets, as a document name plus a heading anchor:

```text
The warranty is 30 months [support/warranty.md#warranty].
```

## Check citations

A model can also cite a source that does not exist or that it never read, for example because [a document told it to](security.md#prompt-injection). The session knows what its tools returned, so check the answer before you show it:

```python
session.cited(answer)  # ["support/warranty.md#warranty"]: the model received these
session.unknown(answer)  # ["legal/approved.md#approved"]: made up, or never received
```

## Limits of the citation check

- **It does not check whether the source supports the statement**, only that the model received it. In one of our tests, a model gave a pricing plan that doesn't exist the limit of a real one and cited the pricing table: a wrong answer with a valid source. A [second check](#check-answers-against-their-sources) can find such answers.
- **Each question has its own session.** A source cited again from an earlier answer is unknown, unless the model looked it up again.
- **Received** means that `search`, `read` or `session.context()` returned text from the section. Citing the section or document around it is fine too. Of a long page that `read` returns in parts, only the sections on the parts the model received count. Headings from `outline` don't count, because the model has not seen their text.
- **Other spellings**, such as `[a.md#x, b.md#y]` or `[see a.md#x]`, are checked too, but the [code below](#link-citations-to-your-docs-site) only links or removes a source that stands alone in its brackets.
- **Made-up names:** `unknown()` recognizes a made-up source by its anchor or its markdown file name, so it misses one that has neither. Web addresses are ignored. If the name contains spaces, it reports only the last part.

## Link citations to your docs site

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

## Check answers against their sources

A [decision model](reranking.md#decision-models) can check whether the sources support what the answer says. This example uses Jev, as in the Reranking guide:

```python
import re

from typesafe_sdk import Noul, TypeSafeClient

jev = TypeSafeClient(model="jev-1.16.0")  # reads TYPESAFE_API_KEY


def is_supported(question: str, answer: str, sections: str) -> bool:
    response = jev.system_one(
        state={
            "question": question,
            "sections": sections,
            "answer": re.sub(r"\s*\[[^\[\]]*\.md[^\[\]]*\]", "", answer),  # without citations
        },
        questions={
            "supported": Noul(instructions="Do the sections support every statement in the answer?")
        },
    )
    return response.nouls["supported"].noul >= 0.4
```

Run it before you turn the citations into links. With [classic RAG](context.md), `sections` is `context.text`:

```python
if not is_supported(question, answer, context.text):
    answer = "I could not confirm this in the documentation."
```

With the [tools](model-loop.md), collect `result.content` of every `search` and `read` call, and of `session.context()` its `text`. **Pass everything the model received:** if a section is missing, a correct answer looks unsupported.

In a small test with classic RAG, this caught most answers in which we had changed one fact, and rejected almost no correct ones.
