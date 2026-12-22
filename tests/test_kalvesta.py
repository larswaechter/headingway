"""Integrity checks for the synthetic Kalvesta corpus in benchmarks/kalvesta."""

from pathlib import Path

import pytest

from headingway import Index
from headingway.evaluation import contains_evidence, load_cases

CORPUS = Path(__file__).parent.parent / "benchmarks" / "kalvesta"


@pytest.fixture(scope="module")
def index():
    return Index(CORPUS / "docs")


@pytest.fixture(scope="module")
def cases():
    return load_cases(CORPUS / "questions.yaml")


def test_every_evidence_piece_is_inside_one_chunk(index, cases):
    chunks = index.chunks()
    for case in cases:
        for evidence in case.evidence:
            assert any(contains_evidence(c.text, evidence) for c in chunks), (case.id, evidence)


def test_case_ids_are_unique(cases):
    ids = [c.id for c in cases]
    assert len(ids) == len(set(ids))


def test_filtered_cases_hide_their_answer(index, cases):
    for case in cases:
        if case.labels.get("kind") == "filtered":
            results = index.search(case.question, limit=20, filters=case.filters)
            assert all(not r.chunk.document.startswith("internal/") for r in results)


def test_all_documents_load(index):
    assert index.info().skipped == ()
    assert index.info().documents == 17
