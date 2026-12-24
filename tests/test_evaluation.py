import pytest

from headingway import Index, TextSource
from headingway.evaluation import (
    RetrievalCase,
    contains_evidence,
    evaluate_retrieval,
    load_cases,
    plant_chains,
    plant_needles,
    synthetic_haystack,
)

DOCS = {
    "cards.md": "# Cards\n\n## Card settings\n\nChange **settings** in the app.\n\n"
    "## Limits\n\nError ERR_402 means the daily limit was reached.\n",
    "faq.md": "# FAQ\n\nSettings are under your profile.\n",
}


def index():
    return Index(TextSource(DOCS))


def test_contains_evidence_ignores_case_whitespace_and_markup():
    assert contains_evidence("Change **settings**  in\nthe app.", "change settings in the app")
    assert contains_evidence("use `ERR_402`", "ERR_402")
    assert not contains_evidence("ERR402", "ERR_402")


def test_metrics_rank_recall_and_mrr():
    cases = [
        RetrievalCase("daily limit error", "ERR_402 means the daily limit"),  # rank 1
        RetrievalCase("settings", "Settings are under your profile"),  # rank 2
        RetrievalCase("zebra", "not in the docs"),  # not found
        RetrievalCase("settings", ["Change settings in the app", "under your profile"]),
        RetrievalCase("Is there a dark mode?"),  # unanswerable: not scored
    ]
    report = evaluate_retrieval(index(), cases, k=5)
    ranks = [r.rank for r in report.results]
    assert ranks == [1, 2, None, 1, None]
    assert len(report.scored) == 4
    assert report.hit_rate == pytest.approx(3 / 4)
    assert report.recall_at_k == pytest.approx(3 / 4)
    assert report.mrr == pytest.approx((1 + 0.5 + 0 + 1) / 4)
    assert [r.case.question for r in report.failures()] == ["zebra"]


def test_k_limits_what_counts():
    case = RetrievalCase("settings", "Settings are under your profile")
    assert evaluate_retrieval(index(), [case], k=1).recall_at_k == 0.0
    with pytest.raises(ValueError):
        evaluate_retrieval(index(), [case], k=0)


def test_case_filters_are_applied():
    case = RetrievalCase("settings", "under your profile", filters={"path": "cards.md"})
    assert evaluate_retrieval(index(), [case]).hit_rate == 0.0


def test_report_by_label_and_summary():
    cases = [
        RetrievalCase("daily limit error", "ERR_402", labels={"kind": "exact"}),
        RetrievalCase("zebra", "ERR_402", labels={"kind": "other"}),
    ]
    report = evaluate_retrieval(index(), cases)
    groups = report.by("kind")
    assert groups["exact"].hit_rate == 1.0 and groups["other"].hit_rate == 0.0
    summary = report.summary("kind")
    assert "kind exact" in summary and "recall@5" in summary


def test_load_cases(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(
        "- question: What does ERR_402 mean?\n"
        "  evidence: daily limit was reached\n"
        "  labels: {kind: lookup}\n"
        "- question: Is there a dark mode?\n"
        "- id: two-files\n"
        "  question: Where are settings?\n"
        "  evidence: [Change settings, under your profile]\n"
        "  filters: {lang: en}\n",
        encoding="utf-8",
    )
    cases = load_cases(path)
    assert [c.id for c in cases] == ["1", "2", "two-files"]
    assert cases[0].evidence == ("daily limit was reached",)
    assert cases[1].evidence == ()
    assert cases[2].filters == {"lang": "en"}
    path.write_text("- question: x\n  answer: y\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown keys"):
        load_cases(path)


def test_synthetic_haystack_is_deterministic_and_deep():
    first, again = synthetic_haystack(5, seed=3), synthetic_haystack(5, seed=3)
    assert [d.text for d in first] == [d.text for d in again]
    assert all("\n#### " in d.text for d in first)
    assert len({d.name for d in first}) == 5


def test_plant_needles_places_facts_where_reported():
    hay = synthetic_haystack(20)
    planted = plant_needles(hay, depths=(1, 4), positions=("start", "end"))
    assert len(planted.needles) == 4 and len(planted.cases) == 8
    docs = {d.name: d for d in planted.documents}
    index = Index(TextSource(planted.documents))
    for needle in planted.needles:
        assert needle.fact in docs[needle.document].text
        sections = {s.id: s for s in index.sections(needle.document)}
        assert sections[needle.section_id].level == needle.depth
        holders = [c for c in index.chunks(needle.document) if needle.fact in c.text]
        assert any(c.section_id == needle.section_id for c in holders)

    assert {c.labels["wording"] for c in planted.cases} == {"exact", "paraphrase"}
    assert sum(len(d.text) for d in planted.documents) > sum(len(d.text) for d in hay)


def test_plant_chains_uses_two_documents():
    planted = plant_chains(synthetic_haystack(10), 3)
    assert len(planted.cases) == 3
    for first, second in zip(planted.needles[::2], planted.needles[1::2], strict=True):
        assert first.document != second.document
    assert all(len(c.evidence) == 2 for c in planted.cases)


def test_keyword_search_finds_needles_asked_in_the_same_words():
    """Regression test: exact-wording needles must stay findable as the haystack grows."""
    planted = plant_needles(synthetic_haystack(200), repeat=2)
    report = evaluate_retrieval(Index(TextSource(planted.documents)), planted.cases)
    assert report.by("wording")["exact"].hit_rate == 1.0


def test_evidence_ignores_link_targets():
    from headingway.evaluation.metrics import contains_evidence

    text = "You get better performance with a [Response Model](../tutorial/response-model.md)."
    assert contains_evidence(text, "with a Response Model.")
    assert contains_evidence(text, "with a [Response Model](../tutorial/response-model.md)")
    assert not contains_evidence(text, "with a Response Type")
