"""Searches and tool calls while documents, their sections and their metadata change."""

import random
import re
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest
from helpers import DictSource, ToyEmbedder

from headingway import Index

REFRESHES = 60
NAMES = [f"{name}.md" for name in "abcdef"]
FILTERS = {"audience": "public", "heading_path": {"not": "Hidden plans"}}
CALLS = [
    ("search", {"query": "warranty plans"}),
    ("search", {"query": '"open text" refund'}),
    ("outline", {}),
    ("outline", {"path": "a.md"}),
    ("read", {"path": "a.md"}),
    ("read", {"path": "b.md#open"}),
    ("read", {"path": "c.md#hidden-plans"}),
    ("read", {"path": "d.md", "part": 2}),
    ("context", {}),
]


def corpus(version):
    """Documents that are public, internal, partly hidden or missing, at random. Each text and
    heading a session may see names the version."""
    pick = random.Random(version)
    docs = {}
    for name in NAMES:
        hidden = f"## Hidden plans\n\nclassified warranty plans v{version}\n\n"
        filler = f"open text about the warranty and refund v{version}\n\n" * pick.randint(1, 12)
        visible = f"## Open\n\n{filler}## News v{version}\n\nopen text v{version}\n"
        kind = pick.choice(["public", "internal", "partly hidden", "missing"])
        if kind == "public":
            docs[name] = (f"# Guide\n\n{visible}", {"audience": "public"})
        elif kind == "internal":
            docs[name] = (f"# Hidden\n\nclassified v{version}\n\n{hidden}", {"audience": "staff"})
        elif kind == "partly hidden":
            docs[name] = (f"# Guide\n\n{hidden}{visible}", {"audience": "public"})

    return docs


@pytest.mark.parametrize("stored", ["memory", "sqlite"])
@pytest.mark.parametrize("fusion", [None, "score", "rrf"], ids=["keyword", "score", "rrf"])
def test_calls_during_refreshes_see_one_version_and_nothing_hidden(tmp_path, stored, fusion):
    source = DictSource(corpus(0))
    index = Index(
        source,
        embedder=ToyEmbedder() if fusion else None,
        fusion=fusion or "score",
        index_path=tmp_path / "docs.sqlite" if stored == "sqlite" else None,
        chunk_size=60,
    )
    index.refresh()
    done = threading.Event()

    def refresh():
        try:
            for version in range(1, REFRESHES + 1):
                source.docs = corpus(version)
                index.refresh()
        finally:
            done.set()

    def call(seed):
        pick = random.Random(seed)
        seen = Counter()
        while not done.is_set():
            name, args = pick.choice(CALLS)
            session = index.session(filters=FILTERS, max_read_tokens=100)
            if name == "context":
                text = session.context("warranty plans", limit=20).text
            else:
                text = session.execute(name, args).content

            assert "classified" not in text, (name, args, text)
            if args.get("path") != "c.md#hidden-plans":  # an error repeats the reference
                assert "hidden" not in text.lower(), (name, args, text)

            versions = set(re.findall(r"\bv\d+", text))
            assert len(versions) <= 1, (name, args, text)
            seen.update((name, version) for version in versions)

        return seen

    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    try:
        with ThreadPoolExecutor(5) as pool:
            calls = [pool.submit(call, seed) for seed in range(4)]
            pool.submit(refresh).result()
            seen = sum((c.result() for c in calls), Counter())
    finally:
        sys.setswitchinterval(interval)

    # Otherwise the calls did not run during the refreshes, and this proves nothing.
    for name in ("search", "outline", "read", "context"):
        assert len({version for tool, version in seen if tool == name}) >= 5, seen

    index.close()
