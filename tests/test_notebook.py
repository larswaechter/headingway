"""The tour notebook runs from start to end, without a model."""

import json
from pathlib import Path

NOTEBOOK = Path(__file__).parent.parent / "examples" / "tour" / "headingway_tour.ipynb"


def test_the_tour_runs_without_a_model(monkeypatch, capsys):
    monkeypatch.chdir(NOTEBOOK.parent)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    code = "\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")

    ollama = "http://localhost:11434"
    assert ollama in code
    exec(code.replace(ollama, "http://127.0.0.1:9"), {})  # nothing answers there

    output = capsys.readouterr().out
    assert "Embedder: None, model: None" in output
    assert "17 documents" in output
    assert "recall@5" in output
