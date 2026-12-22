"""Markdown needle test: how well retrieval finds planted facts.

Plants invented facts in a synthetic markdown haystack, at different heading depths and
positions, plus facts split over two files. Prints recall@k, hit rate and MRR, overall and
split by question wording, depth and fact type. Needs no language model.

    python benchmarks/needle.py --sizes 10 100 1000
    python benchmarks/needle.py --sizes 100 --embedder bge-m3
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from headingway import Index, OpenAICompatibleEmbedder, TextSource
from headingway.evaluation import (
    evaluate_retrieval,
    plant_chains,
    plant_needles,
    synthetic_haystack,
)
from headingway.index import FUSIONS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sizes", type=int, nargs="+", default=[10, 100, 1000], help="files")
    parser.add_argument("--repeat", type=int, default=3, help="needles per depth and position")
    parser.add_argument("--chains", type=int, default=30, help="facts split over two files")
    parser.add_argument("-k", type=int, default=5, help="results per search")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--embedder", metavar="MODEL", help="e.g. bge-m3 in Ollama")
    parser.add_argument("--embedder-url", default="http://localhost:11434/v1", metavar="URL")
    parser.add_argument("--fusion", choices=list(FUSIONS), default="score")
    parser.add_argument("--keyword-weight", type=float, help="weight of keyword matches in hybrid")
    parser.add_argument(
        "--index-dir", type=Path, metavar="DIR", help="cache each index as a SQLite file here"
    )
    args = parser.parse_args()
    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.embedder_url)
        if args.embedder
        else None
    )
    modes = ["keyword", "vector", "hybrid"] if embedder else ["keyword"]

    for size in args.sizes:
        needles = plant_needles(synthetic_haystack(size, seed=args.seed), repeat=args.repeat)
        chains = plant_chains(needles.documents, args.chains, seed=args.seed + 1)
        started = time.perf_counter()
        index_path = (
            args.index_dir / f"needle-{size}-{args.seed}.sqlite" if args.index_dir else None
        )
        index = Index(
            TextSource(chains.documents),
            embedder=embedder,
            fusion=args.fusion,
            keyword_weight=args.keyword_weight,
            index_path=index_path,
        )
        index.refresh()
        indexed = time.perf_counter() - started
        print(f"\n{size} files, {len(index.chunks())} chunks, indexed in {indexed:.2f}s")
        for mode in modes:
            started = time.perf_counter()
            report = evaluate_retrieval(index, needles.cases + chains.cases, k=args.k, mode=mode)
            searched = time.perf_counter() - started
            print(f"\n{mode}: {len(report.results)} searches in {searched:.2f}s")
            print(report.summary("type", "wording", "depth", "position"))


if __name__ == "__main__":
    main()
