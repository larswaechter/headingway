"""Retrieval quality on a corpus with hand-written questions.

Expects a folder with ``docs/`` (markdown) and ``questions.yaml``. Prints recall@k, hit
rate and MRR overall and by question kind, and with ``--failures`` what was missed.
Needs no language model.

    python benchmarks/questions.py benchmarks/kalvesta --failures
    python benchmarks/questions.py benchmarks/kalvesta --embedder bge-m3

With an embedder (served by Ollama or another OpenAI-compatible server), it compares
keyword, vector and hybrid search side by side.
"""

from __future__ import annotations

import argparse
import hashlib
import time
from pathlib import Path

from headingway import Index, OpenAICompatibleEmbedder, SentenceTransformerReranker
from headingway.evaluation import RetrievalReport, evaluate_retrieval, load_cases
from headingway.index import FUSIONS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpus", type=Path, help="folder with docs/ and questions.yaml")
    parser.add_argument("-k", type=int, default=5, help="results per search")
    parser.add_argument("--chunk-size", type=int, default=500)
    parser.add_argument("--failures", action="store_true", help="list missed questions")
    parser.add_argument("--embedder", metavar="MODEL", help="e.g. bge-m3 in Ollama")
    parser.add_argument("--embedder-url", default="http://localhost:11434/v1", metavar="URL")
    parser.add_argument("--fusion", choices=list(FUSIONS), default="score")
    parser.add_argument("--keyword-weight", type=float, help="weight of keyword matches in hybrid")
    parser.add_argument("--index", metavar="FILE", help="cache the index in a SQLite file")
    parser.add_argument(
        "--reranker", metavar="MODEL", help="also rerank, e.g. BAAI/bge-reranker-v2-m3"
    )
    parser.add_argument("--rerank-candidates", type=int, default=20, metavar="N")
    parser.add_argument(
        "--by",
        action="append",
        metavar="LABEL",
        help="group results by this label (repeatable; default: kind)",
    )
    parser.add_argument(
        "--split",
        choices=["all", "dev", "test"],
        default="all",
        help="tune settings on dev; check the result once on test",
    )
    args = parser.parse_args()

    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.embedder_url)
        if args.embedder
        else None
    )
    index = Index(
        args.corpus / "docs",
        chunk_size=args.chunk_size,
        embedder=embedder,
        fusion=args.fusion,
        keyword_weight=args.keyword_weight,
        index_path=args.index,
    )
    started = time.perf_counter()
    index.refresh()
    indexed = time.perf_counter() - started
    cases = [c for c in load_cases(args.corpus / "questions.yaml") if in_split(c.id, args.split)]
    modes = ["keyword", "vector", "hybrid"] if embedder else ["keyword"]
    reports = {mode: evaluate_retrieval(index, cases, k=args.k, mode=mode) for mode in modes}
    timing = ""
    if args.reranker:
        index.reranker = SentenceTransformerReranker(args.reranker)
        index.rerank_candidates = args.rerank_candidates
        index.search("warm up")  # load the model before timing
        clock = time.perf_counter()
        reports[f"{modes[-1]}+rerank"] = evaluate_retrieval(index, cases, k=args.k, mode=modes[-1])
        per_search = (time.perf_counter() - clock) / max(len(cases), 1)
        timing = f", reranked {args.rerank_candidates} candidates in {per_search:.2f}s per search"

    first = reports[modes[0]]
    unscored = len(first.results) - len(first.scored)
    print(f"{len(index.chunks())} chunks, {len(cases)} questions ({unscored} without evidence)")
    print(
        f"embedder: {embedder.identifier if embedder else 'none'}, indexed in {indexed:.1f}s"
        f"{timing}\n"
    )
    for label in args.by or ["kind"]:
        print(compare(reports, args.k, label) + "\n")

    if args.failures:
        for mode, report in reports.items():
            print(f"\nMissed ({mode}):")
            for result in report.failures():
                found = ", ".join("yes" if f else "no" for f in result.found)
                top = ", ".join(r.chunk.section_id for r in result.results[:3]) or "nothing"
                print(f"- {result.case.id}: evidence found {found}; top results {top}")


def in_split(case_id: str, split: str) -> bool:
    """A fixed third of the questions, chosen by id, is held back as the test split."""
    if split == "all":
        return True
    test = int(hashlib.sha1(case_id.encode()).hexdigest(), 16) % 3 == 0
    return test == (split == "test")


def compare(reports: dict[str, RetrievalReport], k: int, label: str = "kind") -> str:
    """recall@k / MRR per value of a label, one column per search mode."""
    first = next(iter(reports.values()))
    kinds = ["all", *(key for key, r in first.by(label).items() if key and r.scored)]
    width = max(len(kind) for kind in kinds)
    header = f"{'':<{width}}  {'cases':>5}" + "".join(f"  {mode:>13}" for mode in reports)
    lines = [f"recall@{k} / MRR by {label}", header]
    for kind in kinds:
        row = [r if kind == "all" else r.by(label)[kind] for r in reports.values()]
        cells = "".join(f"  {r.recall_at_k:>6.2f} / {r.mrr:.2f}" for r in row)
        lines.append(f"{kind:<{width}}  {len(row[0].scored):>5}{cells}")

    return "\n".join(lines)


if __name__ == "__main__":
    main()
