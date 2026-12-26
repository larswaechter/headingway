import re
from pathlib import Path

import headingway


def test_version_is_set() -> None:
    assert headingway.__version__


def test_readme_links_work_on_pypi() -> None:
    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)\s]+)\)|(?:src|srcset|href)=\"([^\"]+)\"", readme)
    assert [a or b for a, b in links if not (a or b).startswith(("https://", "#"))] == []
