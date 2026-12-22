"""Measure search on WixQA: real questions to Wix's customer support.

WixQA names the articles that answer a question, not the passage, so a result counts when
it comes from one of them. Quotation marks are removed from the questions, because
``search()`` would only return sections with exactly those words.

    python benchmarks/wixqa/fetch.py
    python benchmarks/wixqa/evaluate.py --embedder bge-m3 --index wixqa.sqlite
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from headingway import Index, OpenAICompatibleEmbedder, SentenceTransformerReranker
from headingway.index import FUSIONS

HERE = Path(__file__).parent


def score(index: Index, question: dict, k: int, mode: str) -> tuple[float, float]:
    """Share of the question's articles in the top ``k``, and 1 / rank of the first."""
    results = index.search(question["question"].replace('"', ""), limit=k, mode=mode)
    found = [r.chunk.document for r in results]
    articles = set(question["articles"])
    first = next((1 / rank for rank, name in enumerate(found, start=1) if name in articles), 0.0)
    return len(articles & set(found)) / len(articles), first


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-k", type=int, default=5, help="results per search")
    parser.add_argument("--embedder", metavar="MODEL", help="e.g. bge-m3 in Ollama")
    parser.add_argument("--embedder-url", default="http://localhost:11434/v1", metavar="URL")
    parser.add_argument("--reranker", metavar="MODEL", help="rerank the top 20 with this model")
    parser.add_argument("--index", metavar="FILE", help="cache the index in a SQLite file")
    parser.add_argument("--fusion", choices=list(FUSIONS), default="score")
    args = parser.parse_args()

    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.embedder_url)
        if args.embedder
        else None
    )
    index = Index(
        HERE / "docs",
        embedder=embedder,
        reranker=SentenceTransformerReranker(args.reranker) if args.reranker else None,
        index_path=args.index,
        fusion=args.fusion,
    )
    index.refresh()
    print(f"{len(index.chunks())} chunks, {len(questions)} questions")
    print(f"\n{f'recall@{args.k} / MRR':<10} {'all':>13} {'tickets':>15} {'chats':>15}")
    for mode in ["keyword", "vector", "hybrid"] if embedder else ["keyword"]:
        scores = [(q["source"], *score(index, q, args.k, mode)) for q in questions]
        cells = []
        for source in (None, "ticket", "chat"):
            part = [s for s in scores if source in (None, s[0])]
            recall, mrr = (sum(s[i] for s in part) / len(part) for i in (1, 2))
            cells.append(f"{recall:.3f} / {mrr:.3f}")
        print(f"{mode:<12}" + "".join(f"{c:>16}" for c in cells))


if __name__ == "__main__":
    main()
