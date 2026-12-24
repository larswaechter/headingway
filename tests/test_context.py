import asyncio

import pytest

from headingway import Context, Index, TextSource

DOCS = {
    "errors.md": "# Errors\n\n## Sensors\n\nBL-307 means too many sensors are paired.\n\n"
    "## Power\n\nBL-101 means the supply voltage is too low.\n",
    "warranty.md": "---\naudience: internal\n---\n# Warranty\n\nThe hub warranty is 30 months.\n",
    "long.md": "# Sensors guide\n\n" + "Sensors pair over Thread. " * 120 + "\n",
}


@pytest.fixture
def index():
    return Index(TextSource(DOCS))


def test_formats_results_with_sources(index):
    context = index.context("What does BL-307 mean?")
    assert isinstance(context, Context)
    assert str(context) == context.text
    assert context.text.startswith("Reference material from the documentation")
    assert '<source ref="errors.md#sensors" heading="Errors > Sensors"' in context.text
    assert context.refs[0] == "errors.md#sensors"
    assert 0 < context.tokens <= 3000


def test_token_budget_skips_what_does_not_fit(index):
    context = index.context("sensors", max_tokens=150)
    assert context.tokens <= 150
    assert context.left_out >= 1
    assert "long.md" not in context.text
    assert "errors.md#sensors" in context.refs  # a smaller result further down still fits


def test_history_is_added_to_the_query(index):
    history = [
        {"role": "user", "content": "What does BL-307 mean?"},
        {"role": "assistant", "content": "Too many sensors."},
        {"role": "user", "content": [{"type": "text", "text": "And the power codes?"}]},
    ]
    context = index.context("What about voltage?", history=history, history_limit=1)
    assert context.query == "And the power codes?\nWhat about voltage?"
    assert index.context("x", history=history, history_limit=0).query == "x"
    assert index.context("x", history=["a", "b"], history_limit=5).query == "a\nb\nx"


def test_history_does_not_hide_a_new_topic():
    class Embedder:  # the merged query is close to the old topic, like a real one's
        identifier = "fake"
        max_input_tokens = None

        def embed_documents(self, texts):
            return [[1.0, 0.0] if "warranty" in t else [0.0, 1.0] for t in texts]

        def embed_query(self, text):
            return [0.8, 0.6] if "warranty" in text else [0.0, 1.0]

    docs = {"warranty.md": "# A\n\nThe warranty.\n", "plans.md": "# B\n\nPrices of all plans.\n"}
    index = Index(TextSource(docs), embedder=Embedder(), search_mode="vector")
    history = ["How long is the warranty?"]

    context = index.context("What does it cost?", history=history)
    assert context.refs == ["plans.md#b", "warranty.md#a"]
    assert [r.rank for r in context.results] == [1, 2]
    assert [r.score for r in context.results] == pytest.approx([1.0, 0.8])
    assert index.context("What does it cost?", history=history, limit=1).refs == ["plans.md#b"]


def test_equal_scores_with_history_mix_both_searches():
    class FailedReranker:
        identifier = "failed"

        def rerank(self, query, texts):
            return [0.0] * len(texts)

    docs = {f"w{n}.md": "# Warranty\n\nThe warranty covers battery and hub.\n" for n in range(6)}
    docs |= {f"other{n}.md": "# Other\n\nSomething else.\n" for n in range(30)}
    docs["price.md"] = "# Price\n\nThe cost.\n"
    index = Index(TextSource(docs), reranker=FailedReranker(), rerank_candidates=5)
    history = ["Does the warranty cover the battery and the hub?"]
    results = index.search(f"{history[0]}\nWhat does it cost?")
    assert "price.md" not in [r.chunk.document for r in results]
    context = index.context("What does it cost?", history=history)
    assert "price.md#price" in context.refs[:2]


def test_history_searches_twice(index):
    steps = []
    index.on_event(steps.append)
    index.context("And voltage?", history=["What does BL-307 mean?"])
    assert [s.kind for s in steps] == ["search", "search", "context"]
    steps.clear()
    index.context("And voltage?", history=["What does BL-307 mean?"], history_limit=0)
    assert [s.kind for s in steps] == ["search", "context"]


def test_quotes_are_dropped_with_history(index):
    context = index.context('Where is "no such words" on voltage?', history=["Sensors?"])
    assert "errors.md#power" in context.refs
    assert '"' not in context.query


def test_filters_and_min_score(index):
    hidden = index.context("warranty", filters={"audience": {"not": "internal"}})
    assert hidden.results == ()
    assert hidden.text.startswith("No documentation matched")
    assert index.context("BL-307 sensors", min_score=1e9).results == ()


def test_emits_a_step(index):
    steps = []
    index.on_event(steps.append)
    index.context("BL-307")
    assert [s.kind for s in steps] == ["search", "context"]
    assert "query" not in steps[1].details
    assert steps[1].details["results"][0] == "errors.md#sensors"


def test_rejects_bad_arguments(index):
    with pytest.raises(ValueError):
        index.context("  ")
    with pytest.raises(ValueError):
        index.context("x", max_tokens=0)


def test_async(index):
    context = asyncio.run(index.acontext("BL-307", limit=1))
    assert context.refs == ["errors.md#sensors"]


def test_results_that_do_not_fit_are_not_reported_as_missing():
    index = Index(TextSource({"a.md": "# A\n\n" + "warranty word " * 100}))
    with pytest.warns(UserWarning, match="max_tokens"):
        context = index.context("warranty", max_tokens=150)
    assert context.left_out == 1 and context.results == ()
    assert "too long" in context.text
    assert "No documentation matched" not in context.text


def test_quotes_that_match_nothing_are_dropped(index):
    # People quote buttons and messages, not always in the words of the docs.
    question = 'What does the "warranty package" for the hub cover?'
    assert index.search(question) == []
    steps = []
    index.on_event(steps.append)
    expected = index.context(question.replace('"', ""))
    steps.clear()
    context = index.context(question)
    assert context.refs == expected.refs != []
    assert context.query == question.replace('"', "")
    assert [step.kind for step in steps] == ["search", "search", "context"]
    session = index.session()
    assert session.context(question).refs == expected.refs
    assert session.searches == 1


def test_quotes_that_match_still_limit_the_results(index):
    everything = index.context("sensors warranty 30 months", limit=10).refs
    quoted = index.context('sensors warranty "30 months"', limit=10)
    assert 0 < len(quoted.refs) < len(everything)
    assert '"' in quoted.query


def test_without_any_match_quotes_make_no_difference(index):
    assert index.context('"zebra"').results == ()
    assert index.context('Is there a 5" screen?', filters={"path": "none.md"}).results == ()
