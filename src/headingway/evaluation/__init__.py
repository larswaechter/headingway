"""Measure retrieval quality: evidence recall@k and MRR over a set of questions."""

from .metrics import (
    CaseResult,
    RetrievalCase,
    RetrievalReport,
    contains_evidence,
    evaluate_retrieval,
    load_cases,
)
from .needles import Needle, NeedleSet, plant_chains, plant_needles, synthetic_haystack

__all__ = [
    "CaseResult",
    "Needle",
    "NeedleSet",
    "RetrievalCase",
    "RetrievalReport",
    "contains_evidence",
    "evaluate_retrieval",
    "load_cases",
    "plant_chains",
    "plant_needles",
    "synthetic_haystack",
]
