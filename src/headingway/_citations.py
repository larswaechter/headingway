"""Find the references an answer cites, and tell known ones from others."""

from __future__ import annotations

import re

from ._render import plain_ref

# Text in square brackets, as DEFAULT_INSTRUCTIONS asks for citations. File names may
# contain brackets themselves: [app/[slug].md#setup].
_BRACKETS = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]")
# What makes a word in brackets a reference rather than a note like [1] or [sic]: a markdown
# file name, or an anchor (not in quotes, as in the code x["a#b"]).
_WORD = r"[^\s\[\]\"'`*,;#()<>]"
_LOOKS_LIKE_REF = re.compile(
    rf"(?<!{_WORD})(?:{_WORD}|\[{_WORD}*\])+"
    rf"(?:(?<=\.md)|(?<=\.mdx)|(?<=\.markdown))(?![\w/-]|\.\w)"
    rf"(?:#(?:{_WORD}|#)*(?<![.:!?]))?"
    rf"|(?<!{_WORD})(?<![\"'])(?:{_WORD}|\[{_WORD}*\])+#(?:{_WORD}|#)+(?<![.:!?])",
    re.IGNORECASE,
)
# Where _emphasis_ or __emphasis__ can start and end.
_EMPHASIS = (
    r"(?<![^\s,;(*`])(?P<start>__?)(?=[^\s_])"
    r"|(?<=[^\s_])(?P<end>__?)(?=[.:!?]*(?:[\s,;)*`]|\Z))"
)
# No reference is that long, and searching it for one would take seconds.
_TOO_LONG = re.compile(r"[^\s,;]{1000,}")
# A comma ends a web address, so that a reference after it is still checked.
_URL = re.compile(r"(?:\b\w+://|(?<![\w/.-])www\.(?=[\w-]+\.))[^\s,]+")


def find_citations(answer: str, returned: set[str]) -> tuple[list[str], list[str]]:
    """The references in square brackets that are in ``returned``, and the others.

    Looks for returned references first, so any document name is recognized, and then for
    words that look like a reference. Markup and words around them do not matter.
    """
    names = "|".join(re.escape(ref) for ref in sorted(returned, key=len, reverse=True))

    # Not inside a longer reference: a.md is not cited by docs/a.md, a.md#x or a.md.txt.
    known_ref = re.compile(rf"(?<![\w/.#-])(?:{names})(?![\w/#-]|\.\w)") if names else None

    # Returned references first, so that underscores in their names are not emphasis.
    emphasis = re.compile(f"{known_ref.pattern}|{_EMPHASIS}" if known_ref else _EMPHASIS)
    known: list[str] = []
    unknown: list[str] = []
    for text in _BRACKETS.findall(plain_ref(answer)):
        text = _without_emphasis(text, emphasis)
        if known_ref:
            alone = {part.strip(" `*") for part in [text, *re.split("[,;]", text)]}
            for ref in known_ref.findall(text):
                # A name such as "faq" is also an ordinary word, so it must stand alone.
                if _LOOKS_LIKE_REF.search(ref) or ref in alone:
                    known.append(ref)
            text = known_ref.sub(" ", text)
        unknown += _LOOKS_LIKE_REF.findall(_TOO_LONG.sub(" ", _URL.sub(" ", text)))

    return list(dict.fromkeys(known)), list(dict.fromkeys(unknown))


def _without_emphasis(text: str, pattern: re.Pattern[str]) -> str:
    """The text without pairs of underscores that ``pattern`` finds around words."""
    remove: list[tuple[int, int]] = []
    opened: dict[str, tuple[int, int]] = {}
    for match in pattern.finditer(text):
        if match["start"]:
            opened.setdefault(match["start"], match.span())
        elif match["end"] and (start := opened.pop(match["end"], None)):
            remove += [start, match.span()]

    for left, right in sorted(remove, reverse=True):
        text = text[:left] + text[right:]

    return text
