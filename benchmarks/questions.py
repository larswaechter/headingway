"""Retrieval quality on a corpus with hand-written questions.

Expects a folder with ``docs/`` (markdown) and ``questions.yaml``. Prints recall@k, hit
rate and MRR overall and by question kind, and with ``--failures`` what was missed.
Needs no language model.

    python benchmarks/questions.py benchmarks/kalvesta --failures
"""

from __future__ import annotations

import argparse
from pathlib import Path

from marksift import Index
from marksift.evaluation import evaluate_retrieval, load_cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpus", type=Path, help="folder with docs/ and questions.yaml")
    parser.add_argument("-k", type=int, default=5, help="results per search")
    parser.add_argument("--chunk-size", type=int, default=500)
    parser.add_argument("--failures", action="store_true", help="list missed questions")
    args = parser.parse_args()

    index = Index(args.corpus / "docs", chunk_size=args.chunk_size)
    cases = load_cases(args.corpus / "questions.yaml")
    report = evaluate_retrieval(index, cases, k=args.k)
    unscored = len(report.results) - len(report.scored)
    print(f"{len(index.chunks())} chunks, {len(cases)} questions ({unscored} without evidence)\n")
    print(report.summary("kind"))
    if args.failures:
        print("\nMissed:")
        for result in report.failures():
            found = ", ".join("yes" if f else "no" for f in result.found)
            top = ", ".join(r.chunk.section_id for r in result.results[:3]) or "nothing"
            print(f"- {result.case.id}: evidence found {found}; top results {top}")


if __name__ == "__main__":
    main()
