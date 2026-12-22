"""Fetch WixQA from Hugging Face and convert its help articles to markdown.

Writes 6,221 articles to benchmarks/wixqa/docs and 400 questions to questions.json next to
it (neither is committed). Downloads about 54 MB at a pinned revision. Links keep only their
text, and images are left out.

    python benchmarks/wixqa/fetch.py
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

REVISION = "d662dc42479c14e202eccd832f8c4b66a035c4cc"
URL = f"https://huggingface.co/datasets/Wix/WixQA/resolve/{REVISION}"
HERE = Path(__file__).parent
BOLD, BOLD_END = "\x01", "\x02"  # replaced by ** once the text between them is known


class Markdown(HTMLParser):
    """Turns the few HTML elements the articles use into markdown."""

    def __init__(self) -> None:
        super().__init__()
        self.out: list[str] = []
        self.lists: list[list] = []  # open lists: tag and number of items so far
        self.rows: list[list[str]] | None = None
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.in_pre = False
        self.skip = 0

    def put(self, text: str) -> None:
        (self.out if self.cell is None else self.cell).append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("svg", "style", "script"):
            self.skip += 1
        elif re.fullmatch("h[1-6]", tag):  # level 1 is the article's title
            self.put("\n\n" + "#" * max(int(tag[1]), 2) + " ")
        elif tag in ("div", "p", "figure", "figcaption"):
            self.put(" " if self.lists else "\n\n")
        elif tag in ("ul", "ol"):
            self.put("\n" if self.lists else "\n\n")
            self.lists.append([tag, 0])
        elif tag == "li":
            if not self.lists:
                self.lists.append(["ul", 0])
            self.lists[-1][1] += 1
            kind, number = self.lists[-1]
            marker = "- " if kind == "ul" else f"{number}. "
            self.put("\n" + "   " * (len(self.lists) - 1) + marker)
        elif tag == "br":
            self.put("\n" + "   " * len(self.lists) if self.cell is None else " ")
        elif tag in ("strong", "b"):
            self.put(BOLD)
        elif tag == "table":
            self.rows = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag == "pre":
            self.in_pre = True
            self.put("\n\n```\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("svg", "style", "script"):
            self.skip = max(0, self.skip - 1)
        elif re.fullmatch("h[1-6]", tag):
            self.put("\n\n")
        elif tag in ("ul", "ol") and self.lists:
            self.lists.pop()
            self.put("\n" if self.lists else "\n\n")
        elif tag in ("strong", "b"):
            self.put(BOLD_END)
        elif tag in ("td", "th") and self.cell is not None:
            text = re.sub(r"\s+", " ", "".join(self.cell)).strip().replace("|", "\\|")
            self.cell = None
            self.row = [*(self.row or []), text]
        elif tag == "tr" and self.rows is not None and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table" and self.rows:
            width = max(map(len, self.rows))
            lines = ["| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in self.rows]
            lines.insert(1, "|" + "---|" * width)
            self.rows = None
            self.put("\n\n" + "\n".join(lines) + "\n\n")
        elif tag == "pre":
            self.in_pre = False
            self.put("\n```\n\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            data = data if self.in_pre else re.sub(r"\s+", " ", data.replace("\u200b", ""))
            self.put(data)


def to_markdown(html: str) -> str:
    parser = Markdown()
    parser.feed(html)
    parser.close()

    def bold(match: re.Match[str]) -> str:
        before, text, after = match.groups()
        return before + (f"**{text}**" if text.strip() else "") + after

    text = "".join(parser.out)
    text = re.sub(rf"{BOLD}(\s*)(.*?)(\s*){BOLD_END}", bold, text, flags=re.DOTALL)
    text = re.sub(f"[{BOLD}{BOLD_END}]", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"^ (?=\S)", "", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def rows(path: str) -> list[dict]:
    with urllib.request.urlopen(f"{URL}/{path}", timeout=60) as response:
        return [json.loads(line) for line in response]


def main() -> None:
    articles = rows("wix_kb_corpus/wix_kb_corpus.jsonl")
    docs = HERE / "docs"
    shutil.rmtree(docs, ignore_errors=True)
    docs.mkdir()
    names: dict[str, str] = {}
    used: set[str] = set()
    for article in articles:
        address = article["url"].rstrip("/").rsplit("/", 1)[-1].lower()
        slug = name = re.sub(r"[^a-z0-9-]+", "-", address)[:120]
        number = 2
        while name in used:
            name, number = f"{slug}-{number}", number + 1
        used.add(name)
        names[article["id"]] = f"{name}.md"
        text = f"# {article['title'].strip()}\n\n{to_markdown(article['html_content'])}\n"
        (docs / f"{name}.md").write_text(text, encoding="utf-8")

    questions = [
        {
            "source": source,
            "question": row["question"],
            "answer": row["answer"],
            "articles": [names[i] for i in row["article_ids"]],
        }
        for source, folder in (("ticket", "wixqa_expertwritten"), ("chat", "wixqa_simulated"))
        for row in rows(f"{folder}/test.jsonl")
    ]
    (HERE / "questions.json").write_text(
        json.dumps(questions, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(names)} articles and {len(questions)} questions in {HERE}")


if __name__ == "__main__":
    main()
