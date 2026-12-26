"""Check every internal link and anchor of the built docs, and links to the docs from READMEs.

zensical build --clean --strict && python .claude/skills/docs-review/check_links.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[3]
SITE = ROOT / "site"
BASE = "https://larswaechter.github.io/headingway/"
# The README links to files with full addresses, because PyPI shows it too.
REPO = re.compile(r"https://github\.com/larswaechter/headingway/(?:blob|tree)/main/")
ids: dict[Path, set[str]] = {}


def exists(url: str) -> bool:
    parts = urlsplit(url)
    page = SITE / unquote(parts.path.removeprefix(urlsplit(BASE).path))
    if page.is_dir():
        page /= "index.html"
    if not page.is_file():
        return False
    if not parts.fragment or page.suffix != ".html":
        return True
    if page not in ids:
        ids[page] = set(re.findall(r'\bid="?([^"\s>]+)', page.read_text(encoding="utf-8")))
    return unquote(parts.fragment) in ids[page]


def main() -> int:
    if not (SITE / "index.html").is_file():
        print("Build the docs first: zensical build --clean --strict")
        return 2
    links: set[tuple[str, str]] = set()
    broken: list[tuple[str, str]] = []
    for page in SITE.rglob("*.html"):
        if page.name == "404.html":
            continue
        name = page.relative_to(SITE).as_posix()
        here = BASE + name.removesuffix("index.html")
        for href in re.findall(r'<a\b[^>]*?href="?([^"\s>]+)', page.read_text(encoding="utf-8")):
            links.add((name, urljoin(here, href)))
    readmes = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *ROOT.glob("examples/*/README.md")]
    readmes += [ROOT / "benchmarks/README.md", *ROOT.glob("benchmarks/*/README.md")]
    for file in readmes:
        for target in re.findall(r"\]\(([^)\s]+)\)", file.read_text(encoding="utf-8")):
            name = file.relative_to(ROOT).as_posix()
            if in_repo := REPO.match(target):
                links.add((name, target.removeprefix(in_repo[0])))
                if not (ROOT / target.removeprefix(in_repo[0]).partition("#")[0]).exists():
                    broken.append((name, target))
                continue
            if target.startswith(BASE):
                links.add((name, target))
            elif not re.match(r"[a-z]+:|#", target):
                links.add((name, target))
                if not (file.parent / target.partition("#")[0]).exists():
                    broken.append((name, target))
    links = {link for link in links if link[1].startswith(BASE) or "://" not in link[1]}
    broken += [link for link in links if link[1].startswith(BASE) and not exists(link[1])]
    for name, url in sorted(broken):
        print(f"{name}: {url}")
    print(f"{len(links)} links checked, {len(broken)} broken")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
