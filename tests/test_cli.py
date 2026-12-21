import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from marksift.cli import main


@pytest.fixture
def docs(tmp_path):
    (tmp_path / "cards.md").write_text(
        "---\ntags: [cards]\n---\n# Cards\n\n## Card settings\n\nChange settings in the app.\n\n"
        "## Limits\n\nError ERR_402 means the limit was reached.\n",
        encoding="utf-8",
    )
    (tmp_path / "faq.md").write_text("# FAQ\n\nSettings are under your profile.\n")
    (tmp_path / "bad.md").write_bytes(b"\xff\xfe\x00")
    return tmp_path


def run(capsys, *argv):
    code = main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def test_info(docs, capsys):
    code, out, _ = run(capsys, "info", docs)
    assert code == 0
    assert "Documents  2" in out
    assert "Chunks     3" in out
    assert "tags  cards (1)" in out
    assert "bad.md: not valid UTF-8" in out


def test_chunks(docs, capsys):
    code, out, _ = run(capsys, "chunks", docs, "--document", "cards.md")
    assert code == 0
    assert "cards.md#card-settings:0  lines 8" in out
    assert "   Cards > Card settings" in out
    assert "   | Change settings in the app." in out
    assert "faq.md" not in out


def test_search_with_scores_and_filter(docs, capsys):
    code, out, _ = run(capsys, "search", docs, "settings", "--filter", "tags=cards")
    assert code == 0
    assert out.startswith("1. ")
    assert "cards.md#card-settings:0" in out
    assert "faq.md" not in out


def test_search_json_filter_and_phrase(docs, capsys):
    code, out, _ = run(
        capsys, "search", docs, '"ERR_402"', "--filter", '{"path": {"glob": "*.md"}}'
    )
    assert code == 0
    assert "cards.md#limits:0" in out


def test_search_without_matches(docs, capsys):
    assert run(capsys, "search", docs, "zebra")[1] == "No matches.\n"


def test_errors_exit_with_2(docs, capsys):
    code, _, err = run(capsys, "info", docs / "missing")
    assert code == 2 and "No such file or folder" in err
    code, _, err = run(capsys, "search", docs, "x", "--filter", "nonsense")
    assert code == 2 and "KEY=VALUE" in err
    code, _, err = run(capsys, "search", docs, "x", "--filter", '{"tags": {"bad": 1}}')
    assert code == 2 and "Unknown filter operator" in err


@pytest.mark.parametrize(
    ("server", "url"),
    [
        ("openai", "https://api.openai.com/v1"),
        ("ollama", "http://localhost:11434/v1"),
        ("http://gpu:8080/v1", "http://gpu:8080/v1"),
    ],
)
def test_embedder_url_shortcuts(docs, capsys, monkeypatch, server, url):
    import marksift.cli

    seen = []

    class Recorder:
        def __init__(self, model, *, base_url, api_key):
            seen.append(base_url)
            raise ValueError("stop here")

    monkeypatch.setattr(marksift.cli, "OpenAICompatibleEmbedder", Recorder)
    code, _, _ = run(capsys, "info", docs, "--embedder", "m", "--embedder-url", server)
    assert seen == [url] and code == 2


def test_embedder_key_comes_from_the_named_variable(docs, capsys, monkeypatch):
    seen = []

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.headers["Authorization"])
            texts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["input"]
            data = [{"index": i, "embedding": [1.0, 0.5]} for i in range(len(texts))]
            body = json.dumps({"data": data}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("GPU_KEY", "gpu-key")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/v1"
        args = ["search", docs, "settings", "--embedder", "m", "--embedder-url", url]
        assert run(capsys, *args)[0] == 0
        assert set(seen) == {None}  # the OpenAI key stays private
        seen.clear()
        assert run(capsys, *args, "--embedder-key-env", "GPU_KEY")[0] == 0
        assert set(seen) == {"Bearer gpu-key"}
    finally:
        server.shutdown()
        server.server_close()


def test_missing_embedder_key_is_an_error_without_repeating_the_value(docs, capsys):
    code, _, err = run(
        capsys, "info", docs, "--embedder", "m", "--embedder-key-env", "sk-given-by-mistake"
    )
    assert code == 2 and "--embedder-key-env" in err
    assert "sk-given-by-mistake" not in err


def test_locked_index_file_is_an_error_without_traceback(
    docs, tmp_path_factory, capsys, monkeypatch
):
    file = tmp_path_factory.mktemp("index") / "docs.sqlite"
    assert run(capsys, "info", docs, "--index", file)[0] == 0
    (docs / "new.md").write_text("# New\n\ntext\n")
    connect = sqlite3.connect
    other = connect(file)
    # Do not wait the usual 5 seconds for the lock.
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **{**kw, "timeout": 0}))
    try:
        other.execute("BEGIN IMMEDIATE")
        code, _, err = run(capsys, "info", docs, "--index", file)
    finally:
        other.close()
    assert code == 2 and "docs.sqlite" in err and "locked" in err
