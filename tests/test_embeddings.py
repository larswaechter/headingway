import json
import socketserver
import subprocess
import sys
import threading
import time
import types
from array import array
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from helpers import DictSource, ToyEmbedder

from headingway import (
    EmbeddingError,
    Index,
    OpenAICompatibleEmbedder,
    TextSource,
)
from headingway.embeddings import Embedder, normalize
from headingway.search import Query

DOCS = {
    "warranty.md": "---\nlang: en\n---\n# Warranty\n\nThe hub has a warranty of 30 months.\n",
    "refunds.md": "---\nlang: en\n---\n# Refunds\n\nRefunds are paid within 9 days.\n",
    "preise.md": "---\nlang: de\n---\n# Preise\n\nGrower price 19 euros.\n",
    "errors.md": "---\nlang: en\n---\n# Errors\n\nError BL-307 means too many sensors.\n",
}


def make_index(embedder=None, **kwargs):
    return Index(TextSource(DOCS), embedder=embedder or ToyEmbedder(), **kwargs)


def top(results):
    return results[0].chunk.document if results else None


def test_toy_embedder_satisfies_protocol():
    assert isinstance(ToyEmbedder(), Embedder)


def test_vector_search_finds_synonyms_keyword_misses():
    index = make_index()
    assert index.search("covered by guarantee", mode="keyword") == []
    assert top(index.search("covered by guarantee", mode="vector")) == "warranty.md"


def test_hybrid_is_default_with_embedder():
    index = make_index()
    assert index.search_mode == "hybrid"
    results = index.search("guarantee")
    assert results[0].mode == "hybrid"
    assert top(results) == "warranty.md"
    assert results[0].vector_score is not None


def test_hybrid_combines_scores_from_both():
    results = make_index().search("error BL-307")
    first = results[0]
    assert first.chunk.document == "errors.md"
    assert first.keyword_score is not None and first.vector_score is not None
    assert first.vector_score < first.score <= first.vector_score + 0.3


class FixedEmbedder(ToyEmbedder):
    """A text containing ``near`` is a little closer to every query than one without."""

    def _vector(self, text):
        return [1.0, 0.0] if "near" in text or text.startswith("find") else [0.95, 0.3122]


@pytest.mark.parametrize("limit", [1, 5, 20])
def test_hybrid_compares_every_candidate_by_both_scores(limit):
    # 60 chunks are closer in meaning, so the exact match is not in the best 50 by vector.
    docs = {f"n{i:02}.md": f"# N{i}\n\nnear text\n" for i in range(60)}
    docs["match.md"] = "# Code\n\nfind BL-307\n"
    first = Index(TextSource(docs), embedder=FixedEmbedder()).search("find BL-307", limit=limit)[0]
    assert first.chunk.document == "match.md"
    assert first.vector_score == pytest.approx(0.95, abs=0.001)

    # 60 chunks repeat the word, so the closest one is not in the best 50 by keyword.
    docs = {f"k{i:02}.md": f"# K{i}\n\nhub hub hub hub\n" for i in range(60)}
    docs["close.md"] = "# Close\n\nnear the hub, with some more words than the others have\n"
    results = Index(TextSource(docs), embedder=FixedEmbedder()).search("find hub", limit=limit)
    close = next(r for r in results if r.chunk.document == "close.md")
    assert close.keyword_score is not None


def test_rrf_ranks_by_position_in_both_lists():
    docs = {
        "both.md": "# Guarantee\n\nThe warranty is long.\n",
        "vector.md": "# Cover\n\nwarranty guarantee covered\n",
        "none.md": "# Phone\n\nRing us.\n",
    }
    index = Index(TextSource(docs), embedder=ToyEmbedder(), fusion="rrf")
    vector = {r.chunk.id: r.rank for r in index.search("guarantee long", mode="vector")}
    keyword = {r.chunk.id: r.rank for r in index.search("guarantee long", mode="keyword")}
    assert len(keyword) == 2 and len(vector) == 3
    results = index.search("guarantee long")
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)
    for r in results:
        by_keyword = 1 / (60 + keyword[r.chunk.id]) if r.chunk.id in keyword else 0
        assert r.score == pytest.approx(1 / (60 + vector[r.chunk.id]) + by_keyword)

    assert results[0].keyword_score and results[0].vector_score


def test_rrf_top_results_do_not_depend_on_the_limit():
    # The match is first by keyword and 61st by meaning: longer lists would include both ranks.
    docs = {f"n{i:02}.md": f"# N{i}\n\nnear text\n" for i in range(60)}
    docs["match.md"] = "# Code\n\nfind BL-307\n"
    index = Index(TextSource(docs), embedder=FixedEmbedder(), fusion="rrf")
    runs = [index.search("find BL-307", limit=limit)[:5] for limit in (5, 20, 50)]
    assert runs[0] == runs[1] == runs[2]
    assert len(index.search("find BL-307", limit=61)) == 61


def test_fusion_settings():
    assert make_index().fusion == "score" and make_index().keyword_weight == 0.3
    assert make_index(fusion="rrf").keyword_weight == 1
    assert make_index(fusion="rrf", keyword_weight=0.5).keyword_weight == 0.5
    with pytest.raises(ValueError, match="fusion must be one of score, rrf"):
        make_index(fusion="sum")


def test_weak_keyword_matches_do_not_outrank_meaning():
    # "is the" occurs in other chunks; "guarantee" occurs nowhere. Keyword search alone
    # ranks the wrong chunks, but they must not push the warranty chunk down in hybrid.
    docs = {
        "warranty.md": "# Warranty\n\nThe hub has a warranty of 30 months.\n",
        "probation.md": "# Probation\n\nThe probation period is 4 months.\n",
        "vents.md": "# Vents\n\nThe vent rule is paused for 4 hours.\n",
    }
    index = Index(TextSource(docs), embedder=ToyEmbedder())
    assert top(index.search("how long is the guarantee", mode="keyword")) != "warranty.md"
    assert top(index.search("how long is the guarantee")) == "warranty.md"


def test_keyword_only_without_embedder():
    index = Index(TextSource(DOCS))
    assert index.search_mode == "keyword"
    with pytest.raises(ValueError, match="needs an embedder"):
        index.search("x", mode="vector")
    with pytest.raises(ValueError, match="search mode"):
        Index(TextSource(DOCS), search_mode="fuzzy")


def test_filters_and_phrases_apply_to_vector_search():
    index = make_index()
    results = index.search("price", mode="vector", filters={"lang": "en"}, limit=10)
    assert "preise.md" not in [r.chunk.document for r in results]
    results = index.search('"too many sensors" guarantee', mode="vector", limit=10)
    assert [r.chunk.document for r in results] == ["errors.md"]


def test_refresh_embeds_only_changed_documents():
    docs = dict(DOCS)

    embedder = ToyEmbedder()
    index = Index(DictSource(docs), embedder=embedder)
    index.refresh()
    assert len(embedder.embedded) == 4
    docs["refunds.md"] = "# Refunds\n\nMoney back within 5 days.\n"
    index.refresh()
    assert len(embedder.embedded) == 5
    assert top(index.search("money back", mode="vector")) == "refunds.md"


def test_changing_the_embedder_rebuilds():
    index = make_index()
    index.refresh()
    index.embedder = ToyEmbedder("toy-v2")
    report = index.refresh()
    assert len(report.changed) == 4
    assert index.info().embedder == "toy-v2"


def test_dimension_mismatch_is_explained():
    index = make_index()
    index.refresh()
    index.embedder.embed_query = lambda text: [1.0, 0.0]
    with pytest.raises(EmbeddingError, match="dimensions"):
        index.search("guarantee", mode="vector")


def test_long_chunks_warn():
    with pytest.warns(UserWarning, match="longer than the embedder reads"):
        make_index(ToyEmbedder(max_input_tokens=3)).refresh()


def test_normalize_rejects_zero_vectors():
    assert normalize([3.0, 4.0]) == [0.6, 0.8]
    with pytest.raises(EmbeddingError):
        normalize([0.0, 0.0])


@pytest.fixture
def server():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(
                {"path": self.path, "body": body, "auth": self.headers.get("Authorization")}
            )
            if body["model"].startswith("busy-"):  # busy-CODE-N: fail N times with CODE
                _, code, times = body["model"].split("-")
                if len(requests) <= int(times):
                    self.send_response(int(code))
                    self.send_header("Retry-After", "0")
                    self.end_headers()
                    self.wfile.write(b"slow down")
                    return

            if body["model"] == "quota":
                self.send_response(429)
                self.end_headers()
                self.wfile.write(b'{"error": {"code": "insufficient_quota"}}')
                return

            if body["model"] == "dropped" and len(requests) == 1:
                self.close_connection = True
                return

            if body["model"] == "slow":
                time.sleep(0.6)

            if body["model"] == "garbage":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"<html>")
                return

            if body["model"] == "missing":
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b'{"error": "model not found"}')
                return

            data = [
                {"index": i, "embedding": [float(len(t)), 1.0]} for i, t in enumerate(body["input"])
            ]
            if body["model"] == "gemini":
                del data[0]["index"]  # Gemini leaves out a zero
            if body["model"] == "no-indexes":
                for item in data:
                    del item["index"]

            payload = json.dumps({"data": list(reversed(data))}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    class LocalServer(HTTPServer):
        def server_bind(self):  # skip the slow host name lookup in HTTPServer
            socketserver.TCPServer.server_bind(self)
            self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    httpd = LocalServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}/v1", requests
    httpd.shutdown()


def test_openai_compatible_embedder(server):
    url, requests = server
    embedder = OpenAICompatibleEmbedder(
        "bge-m3", base_url=url, api_key="secret", batch_size=2, document_prefix="passage: "
    )
    vectors = embedder.embed_documents(["a", "bb", "ccc"])
    assert vectors == [[10.0, 1.0], [11.0, 1.0], [12.0, 1.0]]  # sorted by index, prefixed
    assert [len(r["body"]["input"]) for r in requests] == [2, 1]
    assert requests[0]["path"] == "/v1/embeddings"
    assert requests[0]["auth"] == "Bearer secret"
    assert embedder.embed_query("hi") == [2.0, 1.0]
    assert "passage" in embedder.identifier


def test_openai_compatible_embedder_errors(server):
    url, _ = server
    with pytest.raises(EmbeddingError, match="404"):
        OpenAICompatibleEmbedder("missing", base_url=url, api_key="").embed_query("x")
    with pytest.raises(EmbeddingError, match="Could not reach"):
        OpenAICompatibleEmbedder("m", base_url="http://127.0.0.1:9/v1", api_key="").embed_query("x")


@pytest.mark.parametrize("model", ["busy-429-2", "busy-503-1", "dropped"])
def test_temporary_errors_are_retried(server, model):
    url, _ = server
    assert OpenAICompatibleEmbedder(model, base_url=url).embed_documents(["a"]) == [[1.0, 1.0]]


@pytest.mark.parametrize(
    ("model", "retries", "requests_made"),
    [("busy-429-9", 2, 3), ("busy-500-9", 0, 1), ("quota", 5, 1), ("missing", 5, 1)],
)
def test_other_errors_and_the_last_retry_are_raised(server, model, retries, requests_made):
    url, requests = server
    embedder = OpenAICompatibleEmbedder(model, base_url=url, max_retries=retries)
    with pytest.raises(EmbeddingError, match="returned"):
        embedder.embed_documents(["a"])
    assert len(requests) == requests_made


def test_queries_are_retried_only_once(server):
    url, requests = server
    with pytest.raises(EmbeddingError, match="429"):
        OpenAICompatibleEmbedder("busy-429-9", base_url=url).embed_query("a")
    assert len(requests) == 2  # a user is waiting


def test_queries_time_out_sooner_than_indexing(server):
    url, requests = server
    embedder = OpenAICompatibleEmbedder("slow", base_url=url, query_timeout=0.2)
    with pytest.raises(EmbeddingError, match="within 0.2s"):
        embedder.embed_query("a")
    assert len(requests) == 1  # not retried
    assert embedder.embed_documents(["a"]) == [[1.0, 1.0]]


def test_a_missing_index_means_the_first_text(server):
    url, _ = server
    embedder = OpenAICompatibleEmbedder("gemini", base_url=url)
    assert embedder.embed_documents(["a", "bb", "ccc"]) == [[1.0, 1.0], [2.0, 1.0], [3.0, 1.0]]


def test_invalid_response_is_an_embedding_error(server):
    url, _ = server
    with pytest.raises(EmbeddingError, match="Unexpected response"):
        OpenAICompatibleEmbedder("garbage", base_url=url).embed_query("a")


def test_vectors_that_cannot_be_matched_to_their_texts_are_an_error(server):
    url, _ = server
    with pytest.raises(EmbeddingError, match="Unexpected response"):
        OpenAICompatibleEmbedder("no-indexes", base_url=url).embed_documents(["a", "bb"])


def test_openai_key_from_the_environment_goes_only_to_openai(server, monkeypatch):
    url, requests = server
    monkeypatch.setenv("OPENAI_API_KEY", "openai-secret")
    OpenAICompatibleEmbedder("m", base_url=url).embed_query("a")
    assert requests[0]["auth"] is None
    assert OpenAICompatibleEmbedder("m").api_key == "openai-secret"
    for other in [
        "http://api.openai.com/v1",  # not encrypted
        "https://api.openai.com.example.org/v1",
        "https://example.org/api.openai.com",
    ]:
        assert OpenAICompatibleEmbedder("m", base_url=other).api_key is None

    assert OpenAICompatibleEmbedder("m", base_url="https://eu.api.openai.com/v1").api_key
    assert OpenAICompatibleEmbedder("m", base_url=url, api_key="mine").api_key == "mine"


def test_an_invalid_api_key_is_not_shown(server):
    url, requests = server
    OpenAICompatibleEmbedder("m", base_url=url, api_key=" mine\r\n").embed_query("a")
    assert requests[0]["auth"] == "Bearer mine"

    for key in ["top\nsecret", "top\rsecret", "top-sécret"]:
        with pytest.raises(ValueError, match="API key") as error:
            OpenAICompatibleEmbedder("m", base_url=url, api_key=key)
        assert "cret" not in str(error.value)


def test_sentence_transformer_embedder_with_fake_module(monkeypatch):
    class FakeModel:
        max_seq_length = 512

        def __init__(self, name, device=None, trust_remote_code=False):
            self.trust_remote_code = trust_remote_code
            self.seen = []

        def encode(self, texts, **kwargs):
            self.seen.extend(texts)
            assert kwargs["normalize_embeddings"] is True
            return [[1.0, 0.0] for _ in texts]

    monkeypatch.setitem(
        sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeModel)
    )
    from headingway import SentenceTransformerEmbedder

    embedder = SentenceTransformerEmbedder("intfloat/multilingual-e5-small")
    assert embedder.max_input_tokens == 512
    assert embedder._model.trust_remote_code is False
    embedder.embed_documents(["text"])
    embedder.embed_query("question")
    assert embedder._model.seen == ["passage: text", "query: question"]
    assert embedder.embed_documents([]) == []


def test_sentence_transformer_embedder_explains_missing_package(monkeypatch):
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    from headingway import SentenceTransformerEmbedder

    with pytest.raises(ImportError, match="headingway\\[local\\]"):
        SentenceTransformerEmbedder("all-MiniLM-L6-v2")


@pytest.mark.parametrize("number", [float("nan"), float("inf")])
def test_invalid_numbers_are_rejected(number):
    with pytest.raises(EmbeddingError, match="NaN or infinity"):
        normalize([1.0, number])


def test_normalizing_a_stored_vector_does_not_change_it():
    stored = list(array("f", normalize([0.1, 0.7, 0.3])))
    assert normalize(stored) == stored


@pytest.mark.parametrize("with_numpy", [True, False])
def test_searching_some_ids_gives_the_same_scores(monkeypatch, with_numpy):
    if not with_numpy:
        monkeypatch.setattr("headingway.stores._np", None)
    index = make_index()
    index.refresh()
    ids = {c.id for c in index.chunks()[:2]} | {"unknown.md#x:0"}
    query, vector = Query.parse("the guarantee price"), index.embedder.embed_query("guarantee")

    for search, wanted in (
        (index.store.keyword_search, query),
        (index.store.vector_search, vector),
    ):
        everything = search(wanted, 10)
        some = search(wanted, 10, ids=ids)
        assert some == [hit for hit in everything if hit[0].id in ids]
        nothing = search(wanted, 10, lambda chunk: False, ids=ids)
        assert nothing == []


def test_vectors_of_another_length_do_not_get_into_the_index():
    class Changing(ToyEmbedder):
        extra: list[float] = []

        def _vector(self, text):
            return super()._vector(text) + self.extra

    docs = {"a.md": "# A\n\nwarranty\n", "b.md": "# B\n\nrefund\n"}
    embedder = Changing()
    index = Index(DictSource(docs), embedder=embedder)
    index.refresh()
    docs["b.md"] = "# B\n\nnew refund\n"
    embedder.extra = [1.0]
    with pytest.raises(EmbeddingError, match="6, 7 dimensions"):
        index.refresh()

    embedder.extra = []  # the old model is back
    assert index.search("warranty", mode="vector")
    assert index.refresh().changed == ("b.md",)
    assert index.search("new refund", mode="vector")[0].chunk.document == "b.md"


def test_the_api_key_does_not_follow_a_redirect():
    received = []

    class Other(BaseHTTPRequestHandler):
        def do_GET(self):
            received.append(self.headers.get("Authorization"))
            self.send_response(500)
            self.end_headers()

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_port}/x")
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        embedder = OpenAICompatibleEmbedder(
            "m", base_url=f"http://127.0.0.1:{httpd.server_port}/v1", api_key="secret"
        )
        with pytest.raises(EmbeddingError, match="redirects to http://localhost"):
            embedder.embed_query("a")
    finally:
        httpd.shutdown()

    assert received == []


def test_a_proxy_set_after_the_import_is_used(server, monkeypatch):
    url, requests = server
    for name in ("no_proxy", "NO_PROXY", "http_proxy", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    code = (
        "import os, headingway\n"
        f"os.environ['http_proxy'] = {url.removesuffix('/v1')!r}\n"
        "url = 'http://embedder.invalid/v1'\n"
        "print(headingway.OpenAICompatibleEmbedder('m', base_url=url).embed_query('a'))\n"
    )
    # Another process: this one may already have sent a request, without the proxy.
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "[1.0, 1.0]", done.stderr
    assert requests[0]["path"] == "http://embedder.invalid/v1/embeddings"
