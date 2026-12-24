import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from headingway import LoggedSearch, SearchLog
from headingway.cli import main
from headingway.evaluation import load_cases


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


def test_check_lists_problems_in_the_docs(docs, capsys):
    (docs / "broken.md").write_text("---\ntags: [\n---\n# Broken\n\nText.\n")
    (docs / "title.md").write_text("---\nlang: en\n---\n# Only a title\n")
    words = "\n\n".join(f"Sentence number {n} about the hub." for n in range(400))
    (docs / "long.md").write_text(f"# Long\n\n{words}\n\n## Short\n\nText.\n")
    (docs / "twice.md").write_text("# A\n\n## Limits\n\nOne.\n\n## Limits\n\nTwo.\n")
    code, out, err = run(capsys, "check", docs)
    assert (code, err) == (1, "")  # no second report of the frontmatter as a warning
    assert out.startswith("Documents checked: 6\n")
    assert "Files and folders not indexed: 1\n" in out and "  bad.md: not valid UTF-8\n" in out
    assert "Broken frontmatter: 1\n" in out and "  broken.md: invalid YAML" in out
    assert "Documents without text: 1\n" in out and "  title.md\n" in out
    assert "Sections of more than 4 chunks: 1\n" in out and "  long.md#long: " in out
    assert "Repeated headings in a document: 1\n" in out
    assert "  twice.md: A > Limits, lines 3, 7\n" in out


def test_check_exit_code_and_length(tmp_path, capsys):
    (tmp_path / "good.md").write_text("# Good\n\nText.\n")
    assert run(capsys, "check", tmp_path) == (0, "Documents checked: 1\nNo problems found.\n", "")
    for n in range(12):
        (tmp_path / f"title{n:02}.md").write_text("# Only a title\n")
    code, out, _ = run(capsys, "check", tmp_path)
    assert code == 0  # hints do not fail a CI run
    assert "title09.md\n  ... 2 more, see --all\n" in out and "title10.md" not in out
    assert "title11.md" in run(capsys, "check", tmp_path, "--all")[1]


def test_check_without_markdown_files_is_an_error(tmp_path, capsys):
    code, _, err = run(capsys, "check", tmp_path)
    assert code == 2 and "No markdown files found" in err


def test_log_shows_the_weakest_searches(tmp_path, capsys):
    path = tmp_path / "searches.jsonl"
    log = SearchLog(path)
    log.add(LoggedSearch("Hub weight?", "hybrid", 1.0, ("hub.md#size:2",), (0.412,)))
    log.add(LoggedSearch("hub  weight?", "hybrid", 2.0, ("hub.md#size:2",), (0.5,)))
    log.add(LoggedSearch("warranty", "hybrid", 3.0, ("a.md#b:0",), (0.9,)))
    assert run(capsys, "log", path) == (0, log.report() + "\n", "")
    assert "'warranty'" not in run(capsys, "log", path, "-n", "1")[1]
    assert run(capsys, "log", path, "-n", "0")[0] == 2


def test_log_as_a_draft_for_eval(tmp_path, capsys):
    path = tmp_path / "searches.jsonl"
    log = SearchLog(path)
    tricky = 'error: "ERR_402"\n- # yes: [no] \u2028 🙂 ' + "long " * 40
    log.add(LoggedSearch("Hub weight?", "hybrid", 1.0, ("hub.md#size:2",), (0.412,)))
    log.add(LoggedSearch("hub  weight?", "keyword", 2.0, (), (), filtered=True))
    log.add(LoggedSearch(tricky, "hybrid", 3.0, ("a\nb.md:0",), (0.9,)))
    code, out, err = run(capsys, "log", path, "--yaml")
    assert (code, err) == (0, "")
    assert (
        "# asked 2x (1x with a filter), hybrid score 0.412, found: hub.md#size\n- question: Hub"
        in out
    )
    assert "found: a b.md\n" in out
    draft = tmp_path / "new.yaml"
    draft.write_text(out, encoding="utf-8")
    cases = load_cases(draft)
    assert [c.question for c in cases] == ["Hub weight?", tricky]  # once, despite two modes
    assert all(c.evidence == () for c in cases)

    log.add(LoggedSearch("CFO salary", "keyword", 4.0, (), (), filtered=True))
    log.add(LoggedSearch(" ", "keyword", 5.0, (), ()))  # an empty search box
    out = run(capsys, "log", path, "--yaml", "-n", "1")[1]

    # "hub weight" is the weakest in both modes, but takes only one place.
    assert out.count("- question:") == 2
    assert "# asked 1x (1x with a filter), keyword search found nothing\n- question: CFO" in out


def test_log_problems_are_errors(tmp_path, capsys):
    path = tmp_path / "searches.jsonl"
    path.write_text("")
    assert run(capsys, "log", path) == (0, "No searches logged.\n", "")
    assert "no searches logged" in run(capsys, "log", path, "--yaml")[2]
    path.write_text("{}\n")
    code, _, err = run(capsys, "log", path)
    assert code == 2 and "Line 1 is not a logged search" in err


@pytest.mark.parametrize(
    "change",
    [
        {"query": 5},
        {"mode": None},
        {"started_at": "now"},
        {"results": "a.md#a:0"},
        {"results": []},  # but a score
        {"scores": ["high"]},
        {"scores": [None]},
        {"scores": [10**400]},
    ],
)
@pytest.mark.parametrize("options", [(), ("--yaml",)])
def test_log_with_a_wrong_type_is_an_error(tmp_path, capsys, change, options):
    entry = {"query": "a", "mode": "keyword", "started_at": 1.5, "results": ["a.md#a:0"]}
    path = tmp_path / "searches.jsonl"
    path.write_text(json.dumps({**entry, "scores": [0.5], **change}))
    code, _, err = run(capsys, "log", path, *options)
    assert code == 2 and "Line 1 is not a logged search" in err


def start(*argv, **env):
    """The command in its own process, for what depends on the terminal or a pipe."""
    return subprocess.Popen(
        [sys.executable, "-c", "from headingway.cli import run; raise SystemExit(run())"]
        + [str(a) for a in argv],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, **env},
    )


def test_output_survives_characters_the_encoding_lacks(tmp_path):
    (tmp_path / "a.md").write_text("# Größe →\n\nText 🙂\n", encoding="utf-8")
    process = start("chunks", tmp_path, PYTHONIOENCODING="cp1252")
    out, err = process.communicate(timeout=30)
    assert (process.returncode, err) == (0, b"")
    assert "Größe \\u2192" in out.decode("cp1252")


def test_draft_for_eval_is_always_utf_8(tmp_path):
    path = tmp_path / "searches.jsonl"
    SearchLog(path).add(LoggedSearch("Größe →", "keyword", 1.0, (), ()))
    out, _ = start("log", path, "--yaml", PYTHONIOENCODING="cp1252").communicate(timeout=30)
    draft = tmp_path / "new.yaml"
    draft.write_bytes(out)
    assert [c.question for c in load_cases(draft)] == ["Größe →"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows reports closed pipes differently")
def test_closed_pipe_is_not_an_error(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\n" + "Some words here.\n\n" * 50_000)
    process = start("chunks", tmp_path, "--full")
    process.stdout.readline()
    process.stdout.close()  # like `| head -1`
    assert process.stderr.read() == b""
    assert process.wait(30) == 141


@pytest.mark.skipif(sys.platform == "win32", reason="Windows reports closed pipes differently")
def test_closed_pipe_during_help(tmp_path):
    reader, writer = os.pipe()
    os.close(reader)
    code = "from headingway.cli import run; raise SystemExit(run())"
    done = subprocess.run(
        [sys.executable, "-c", code, "--help"], stdout=writer, stderr=subprocess.PIPE, timeout=30
    )
    os.close(writer)
    assert (done.returncode, done.stderr) == (141, b"")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX shell")
def test_closed_output_is_not_an_error(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\nText.\n")
    code = "from headingway.cli import run; raise SystemExit(run())"
    done = subprocess.run(
        ["sh", "-c", '"$@" >&-', "sh", sys.executable, "-c", code, "info", str(tmp_path)],
        stderr=subprocess.PIPE,
        timeout=30,
    )
    assert (done.returncode, done.stderr) == (0, b"")


def test_main_leaves_the_calling_program_alone(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("headingway.mcp_server.serve", lambda *args, **options: None)
    path = tmp_path / "searches.jsonl"
    SearchLog(path).add(LoggedSearch("a", "keyword", 1.0, (), ()))

    def state():
        return (
            signal.getsignal(signal.SIGINT),
            warnings.formatwarning,
            sys.stdout.encoding,
            sys.stdout.errors,
        )

    before = state()
    assert run(capsys, "log", path, "--yaml")[0] == 0
    assert run(capsys, "mcp", tmp_path)[0] == 0
    assert state() == before
    with ThreadPoolExecutor(1) as pool:  # signals can only be set in the main thread
        assert pool.submit(main, ["mcp", str(tmp_path)]).result() == 0


@pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX signals")
def test_ctrl_c_ends_without_a_traceback(tmp_path):
    code = (
        "import signal, time, headingway.cli as cli\n"
        "signal.signal(signal.SIGINT, signal.default_int_handler)\n"  # ignored in background jobs
        "cli.main = lambda: (signal.raise_signal(signal.SIGINT), time.sleep(9))\n"
        "raise SystemExit(cli.run())"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=30)
    assert (done.returncode, done.stderr) == (-signal.SIGINT, b"")


def test_warnings_do_not_show_source_code(tmp_path):
    (tmp_path / "a.md").write_text("---\ntags: [a\n---\n# A\n\nText.\n")
    _, err = start("info", tmp_path).communicate(timeout=30)
    assert err.decode().startswith("headingway: warning: a.md: invalid YAML frontmatter")
    assert len(err.splitlines()) == 1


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
    import headingway.cli

    seen = []

    class Recorder:
        def __init__(self, model, *, base_url, api_key):
            seen.append(base_url)
            raise ValueError("stop here")

    monkeypatch.setattr(headingway.cli, "OpenAICompatibleEmbedder", Recorder)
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


QUESTIONS = """\
- id: settings
  question: Where do I change card settings?
  evidence: Change settings in the app
  labels: {kind: lookup}
- id: limit
  question: What does ERR_402 mean?
  evidence: [the limit was reached, 402]
  labels: {kind: code, team: app}
- id: hidden
  question: profile settings
  evidence: [under your profile, no such text]
  labels: {kind: lookup}
- id: unanswerable
  question: Who is the CEO?
"""


@pytest.fixture
def questions(tmp_path_factory):
    file = tmp_path_factory.mktemp("eval") / "questions.yaml"
    file.write_text(QUESTIONS, encoding="utf-8")
    return file


def test_eval_scores_and_splits_by_label(docs, questions, capsys):
    code, out, err = run(capsys, "eval", docs, questions, "--by", "kind")
    assert code == 0
    lines = out.splitlines()
    assert lines[0].endswith("4 questions, 1 without evidence not scored")
    assert lines[2].split() == ["recall@5", "/", "MRR", "questions", "keyword"]
    assert lines[3].split() == ["all", "3", "0.83", "/", "1.00"]
    assert lines[4].split() == ["kind:", "lookup", "2", "0.75", "/", "1.00"]
    assert lines[5].split() == ["kind:", "code", "1", "1.00", "/", "1.00"]
    assert "Not found" not in out
    _, out, _ = run(capsys, "eval", docs, questions, "--by", "team")
    assert [line.split()[:3] for line in out.splitlines()[4:]] == [
        ["team:", "app", "1"],
        ["team:", "(none)", "2"],
    ]

    # evidence that no search can find is a mistake in the questions
    assert "question hidden" in err and "'no such text'" in err and err.count("warning") == 1


def test_eval_lists_failures(docs, questions, capsys):
    code, out, _ = run(capsys, "eval", docs, questions, "--failures")
    assert code == 0 and "Not found by keyword search: 1" in out
    assert "hidden: profile settings\n  missing  no such text\n  found    faq.md#faq" in out


class FakeEmbedder:
    identifier = "fake"
    max_input_tokens = None

    def __init__(self, model, **options):
        pass

    def embed_documents(self, texts):
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text):
        return [1.0, float("ERR_402" in text)]


def test_fusion_option(docs, capsys, monkeypatch):
    monkeypatch.setattr("headingway.cli.OpenAICompatibleEmbedder", FakeEmbedder)
    search = ["search", docs, "ERR_402", "--embedder", "m"]
    assert "0.033" in run(capsys, *search, "--fusion", "rrf")[1]  # 2 / 61: first in both lists
    assert "0.033" not in run(capsys, *search)[1]


def test_eval_compares_all_modes_with_an_embedder(docs, questions, capsys, monkeypatch):
    monkeypatch.setattr("headingway.cli.OpenAICompatibleEmbedder", FakeEmbedder)
    _, out, _ = run(capsys, "eval", docs, questions, "--embedder", "m")
    assert out.splitlines()[2].split()[-3:] == ["keyword", "vector", "hybrid"]
    _, out, _ = run(capsys, "eval", docs, questions, "--embedder", "m", "--mode", "hybrid")
    assert out.splitlines()[2].split()[-2:] == ["questions", "hybrid"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("- question: [", "not valid YAML or JSON"),
        ("question: x", "expected a list"),
        ("- question: x", "no question has evidence"),
        ("- {question: , evidence: y}", "case 1 needs a 'question'"),
        ("- {question: ' ', evidence: y}", "case 1 needs a 'question'"),
        ("- {question: x, evidence: y, labels: 3}", "case 1: labels"),
        ("- {question: x, evidence: y, labels: {a: [b]}}", "case 1: labels"),
        ("- {question: x, evidence: y, 1: 1, z: 2}", "case 1 has unknown keys"),
        ("- {question: x, evidence: [y, null]}", "Empty evidence for 'x'"),
        ("- {question: x, evidence: ' '}", "Empty evidence for 'x'"),
        ("- {question: x, evidence: y, filters: {a: {bad: 1}}}", "Unknown filter operator"),
    ],
)
def test_eval_reports_mistakes_in_the_questions(docs, questions, capsys, text, message):
    questions.write_text(text)
    code, _, err = run(capsys, "eval", docs, questions)
    assert code == 2 and message in err


def test_eval_with_an_unknown_label_or_missing_file(docs, questions, capsys):
    code, _, err = run(capsys, "eval", docs, questions, "--by", "topic")
    assert code == 2 and "'topic'" in err
    assert run(capsys, "eval", docs, docs / "none.yaml")[0] == 2


def test_eval_warns_when_a_questions_filters_hide_the_evidence(docs, questions, capsys):
    questions.write_text(
        "- {question: 'What does ERR_402 mean?', evidence: 402, filters: {path: faq.md}}"
    )
    _, _, err = run(capsys, "eval", docs, questions)
    assert "no chunk that its filters allow contains the evidence '402'" in err


def test_eval_fails_below_the_minimum_recall(docs, questions, capsys):
    code, out, err = run(capsys, "eval", docs, questions, "--min-recall", "0.9")
    assert code == 1 and "0.83 / 1.00" in out  # the scores are still printed
    assert "recall@5 of keyword search is 0.833, below --min-recall 0.9" in err
    assert run(capsys, "eval", docs, questions, "--min-recall", "0.8")[0] == 0
    code, _, err = run(capsys, "eval", docs, questions, "--min-recall", "90")
    assert code == 2 and "between 0 and 1" in err


def test_eval_minimum_recall_ignores_rounding_errors(docs, questions, capsys):
    # recalls of 1/5, 1 and 0 average to 0.39999999999999997
    questions.write_text(
        "- {question: '\"ERR_402\"', evidence: [402, no1, no2, no3, no4]}\n"
        "- {question: '\"ERR_402\"', evidence: 402}\n"
        "- {question: '\"ERR_402\"', evidence: no5}\n"
    )
    assert run(capsys, "eval", docs, questions, "--min-recall", "0.4")[0] == 0
    assert run(capsys, "eval", docs, questions, "--min-recall", "0.41")[0] == 1
