"""The markdown needle test: plant made-up facts in documents and ask about them.

Facts are invented, so a model cannot answer from training, and their location is known,
so retrieval can be scored automatically. Placement varies by heading depth and position
in the file; each fact gets a question in the same words and one in different words.
Chains spread a fact over two documents, which one search cannot answer.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .._text import split_lines
from ..chunking import MarkdownChunker
from ..models import Document, Section
from .metrics import RetrievalCase

POSITIONS = ("start", "middle", "end")
DEPTHS = (1, 2, 3, 4)

_CITIES = ["Lisbon", "Oslo", "Porto", "Graz", "Tallinn", "Valencia", "Leipzig", "Bergen"]
_TEAMS = ["Atlas", "Nimbus", "Quartz", "Harbor", "Ember", "Willow", "Cobalt", "Juniper"]
_PRODUCTS = ["Pathfinder", "Lumen", "Driftwood", "Kestrel", "Orbit", "Sable"]
_PLANS = ["Starter", "Growth", "Premier", "Campus", "Nonprofit"]
_PROJECTS = ["Falcon", "Heron", "Marlin", "Osprey", "Puffin", "Condor"]
_REGIONS = ["Nordic", "Iberian", "Alpine", "Baltic", "Danube"]
_PEOPLE = ["Mira Holt", "Tomas Brandt", "Ines Varga", "Jonah Pike", "Leni Sauer", "Arvid Lund"]

_FACTS: list[dict[str, str]] = [
    {
        "fact": "The approval code for travel above {amount} euros is {code}.",
        "exact": "What is the approval code for travel above {amount} euros?",
        "paraphrase": "Which reference signs off trips costing more than {amount} euros?",
    },
    {
        "fact": "The backup server for the {city} office is called {name}.",
        "exact": "What is the backup server for the {city} office called?",
        "paraphrase": "Which machine keeps copies of the data from our {city} location?",
    },
    {
        "fact": "Visitors to the {city} office check in at gate {number}.",
        "exact": "At which gate do visitors to the {city} office check in?",
        "paraphrase": "Where should guests sign in when they come to our {city} site?",
    },
    {
        "fact": "The {product} license key starts with {code}.",
        "exact": "What does the {product} license key start with?",
        "paraphrase": "How does the activation string for {product} begin?",
    },
    {
        "fact": "The on-call phone number for the {team} team is {phone}.",
        "exact": "What is the on-call phone number for the {team} team?",
        "paraphrase": "Whom do I ring when {team} has an emergency outside business hours?",
    },
    {
        "fact": "Refunds for the {plan} plan are processed within {days} days.",
        "exact": "Within how many days are refunds for the {plan} plan processed?",
        "paraphrase": "How long does it take to get money back on {plan}?",
    },
    {
        "fact": "The Wi-Fi password in the {city} meeting room is {code}.",
        "exact": "What is the Wi-Fi password in the {city} meeting room?",
        "paraphrase": "How do I get online in the {city} conference space?",
    },
    {
        "fact": "The {team} team stores its design files in the folder {folder}.",
        "exact": "In which folder does the {team} team store its design files?",
        "paraphrase": "Where does {team} keep its mockups?",
    },
]

_CHAINS: list[dict[str, str]] = [
    {
        "hop1": "Project {project} is run by the {city} team.",
        "hop2": "The {city} team's budget code is {code}.",
        "question": "What is the budget code for Project {project}?",
    },
    {
        "hop1": "The {product} service is hosted in the {region} data center.",
        "hop2": "The emergency contact for the {region} data center is {person}.",
        "question": "Who is the emergency contact for the {product} service?",
    },
    {
        "hop1": "{person} mentors the {team} team.",
        "hop2": "{person} can be reached at extension {number}.",
        "question": "At which extension can I reach the mentor of the {team} team?",
    },
]

_SUBJECTS = [
    "The project lead",
    "Each department",
    "Our staff",
    "The committee",
    "Every new hire",
    "The support desk",
    "The finance group",
    "Management",
    "The review board",
    "The editors",
]
_VERBS = [
    "reviews",
    "updates",
    "documents",
    "approves",
    "schedules",
    "discusses",
    "tracks",
    "prepares",
    "shares",
    "archives",
]
_OBJECTS = [
    "the quarterly report",
    "the onboarding checklist",
    "meeting notes",
    "the roadmap",
    "customer feedback",
    "the style guide",
    "release notes",
    "the hiring plan",
    "incident summaries",
    "training material",
]
_TAILS = [
    "every week",
    "before each release",
    "at the end of the month",
    "in the shared drive",
    "during the planning session",
    "after every incident",
    "when priorities change",
    "with the whole group",
    "as part of the process",
    "on request",
]
_TOPICS = [
    "Overview",
    "Process",
    "Responsibilities",
    "Tools",
    "Timeline",
    "Communication",
    "Reporting",
    "Onboarding",
    "Security",
    "Budget",
    "Quality",
    "Support",
]
_FOLDERS = ["handbook", "engineering", "sales", "operations", "finance"]


@dataclass(frozen=True, slots=True)
class Needle:
    """A planted fact and where it went."""

    fact: str
    document: str
    section_id: str
    depth: int
    position: str


@dataclass(frozen=True, slots=True)
class NeedleSet:
    """Documents with planted facts, and the questions about them."""

    documents: tuple[Document, ...]
    needles: tuple[Needle, ...]
    cases: tuple[RetrievalCase, ...]


def synthetic_haystack(files: int, *, seed: int = 0) -> list[Document]:
    """Generate plausible but meaningless markdown documents with headings down to level 4."""
    if files < 1:
        raise ValueError("files must be at least 1")

    rng = random.Random(seed)
    documents = []
    for i in range(files):
        folder = _FOLDERS[i % len(_FOLDERS)]
        topic = rng.choice(_TOPICS)
        lines = [f"# {topic} guide {i}", "", _paragraph(rng), ""]
        for h2 in rng.sample(_TOPICS, 3):
            lines += [f"## {h2}", "", _paragraph(rng), ""]
            for j, h3 in enumerate(rng.sample(_TOPICS, 2)):
                lines += [f"### {h3} details", "", _paragraph(rng), ""]
                if j == 0:
                    lines += ["#### Notes", "", _paragraph(rng), ""]

        documents.append(Document(f"{folder}/{topic.lower()}-{i}.md", "\n".join(lines)))

    return documents


def plant_needles(
    documents: Sequence[Document],
    *,
    depths: Iterable[int] = DEPTHS,
    positions: Iterable[str] = POSITIONS,
    repeat: int = 1,
    seed: int = 0,
) -> NeedleSet:
    """Plant one fact for every combination of depth and position (times ``repeat``).

    Each fact yields two cases, labelled ``wording: exact`` and ``wording: paraphrase``,
    plus ``depth`` and ``position`` labels.
    """
    rng = random.Random(seed)
    planter = _Planter(documents)
    values = _Values(rng)
    needles, cases = [], []
    n = 0
    for _ in range(repeat):
        for depth in depths:
            for position in positions:
                if position not in POSITIONS:
                    raise ValueError(f"position must be one of {POSITIONS}")

                template = _FACTS[n % len(_FACTS)]
                filled = values.fill(template)
                needle = planter.plant(filled["fact"], depth, position, rng)
                needles.append(needle)
                labels = {"depth": depth, "position": position}
                for wording in ("exact", "paraphrase"):
                    cases.append(
                        RetrievalCase(
                            question=filled[wording],
                            evidence=(filled["fact"],),
                            id=f"needle-{n}-{wording}",
                            labels={**labels, "wording": wording, "type": "needle"},
                        )
                    )

                n += 1

    return NeedleSet(planter.documents(), tuple(needles), tuple(cases))


def plant_chains(documents: Sequence[Document], count: int, *, seed: int = 0) -> NeedleSet:
    """Plant ``count`` two-step facts, each split over two different documents.

    The question names only the first step, so one search finds at most half of the
    evidence unless both steps happen to match. Following the chain is the agent's job.
    """
    if len({d.name for d in documents}) < 2:
        raise ValueError("Chains need at least two documents")

    rng = random.Random(seed)
    planter = _Planter(documents)
    values = _Values(rng)
    needles, cases = [], []
    for n in range(count):
        filled = values.fill(_CHAINS[n % len(_CHAINS)])
        first = planter.plant(filled["hop1"], rng.choice(DEPTHS), rng.choice(POSITIONS), rng)
        second = planter.plant(
            filled["hop2"], rng.choice(DEPTHS), rng.choice(POSITIONS), rng, avoid=first.document
        )
        needles += [first, second]
        cases.append(
            RetrievalCase(
                question=filled["question"],
                evidence=(filled["hop1"], filled["hop2"]),
                id=f"chain-{n}",
                labels={"type": "chain"},
            )
        )

    return NeedleSet(planter.documents(), tuple(needles), tuple(cases))


class _Planter:
    """Inserts paragraphs after a section's own text, keeping the original documents intact."""

    def __init__(self, documents: Sequence[Document]) -> None:
        if not documents:
            raise ValueError("Need at least one document to plant facts in")
        self._documents = {d.name: d for d in documents}
        chunker = MarkdownChunker()
        self._sections = {d.name: chunker.chunk(d).sections for d in documents}
        self._inserts: dict[str, list[tuple[int, str]]] = {}

    def plant(
        self, fact: str, depth: int, position: str, rng: random.Random, avoid: str | None = None
    ) -> Needle:
        candidates = [
            name
            for name, sections in self._sections.items()
            if name != avoid and any(s.level == depth for s in sections)
        ]
        if not candidates:
            raise ValueError(f"No document has a heading at level {depth}")

        name = rng.choice(candidates)
        at_depth = [s for s in self._sections[name] if s.level == depth]
        section: Section = at_depth[{"start": 0, "middle": len(at_depth) // 2, "end": -1}[position]]
        self._inserts.setdefault(name, []).append((section.end_line, fact))
        return Needle(fact, name, section.id, depth, position)

    def documents(self) -> tuple[Document, ...]:
        result = []
        for name, document in self._documents.items():
            inserts = self._inserts.get(name)
            if not inserts:
                result.append(document)
                continue
            lines = split_lines(document.text)
            for line, fact in sorted(inserts, key=lambda item: item[0], reverse=True):
                lines[line:line] = ["", fact]
            result.append(Document(name, "\n".join(lines), document.metadata))

        return tuple(result)


class _Values:
    """Fills templates with invented values, never reusing a code."""

    def __init__(self, rng: random.Random) -> None:
        self._rng = rng
        self._codes: set[str] = set()

    def fill(self, template: dict[str, str]) -> dict[str, str]:
        rng = self._rng
        values: dict[str, Any] = {
            "amount": rng.choice([250, 400, 600, 800, 1200, 2500]),
            "code": self._code(),
            "city": rng.choice(_CITIES),
            "name": f"{rng.choice(['vault', 'mirror', 'keep', 'store'])}-{rng.randint(10, 99)}",
            "number": rng.randint(2, 48),
            "product": rng.choice(_PRODUCTS),
            "team": rng.choice(_TEAMS),
            "phone": f"+49 30 {rng.randint(1000, 9999)} {rng.randint(1000, 9999)}",
            "plan": rng.choice(_PLANS),
            "days": rng.choice([3, 5, 7, 10, 14, 21]),
            "folder": f"/design/{rng.choice(['assets', 'drafts', 'final'])}-{rng.randint(10, 99)}",
            "project": rng.choice(_PROJECTS),
            "region": rng.choice(_REGIONS),
            "person": rng.choice(_PEOPLE),
        }
        return {key: text.format(**values) for key, text in template.items()}

    def _code(self) -> str:
        while True:
            letters = "".join(self._rng.choice("BCDFGHJKLMNPQRSTVWXZ") for _ in range(2))
            code = f"{letters}-{self._rng.randint(1000, 9999)}"
            if code not in self._codes:
                self._codes.add(code)
                return code


def _paragraph(rng: random.Random) -> str:
    return " ".join(_sentence(rng) for _ in range(rng.randint(2, 4)))


def _sentence(rng: random.Random) -> str:
    # Filler mentions the same cities, teams and products as the facts, so a question
    # cannot be answered by matching a name alone.
    subject = rng.choice(
        [
            rng.choice(_SUBJECTS),
            f"The {rng.choice(_CITIES)} office",
            f"The {rng.choice(_TEAMS)} team",
            f"The {rng.choice(_PRODUCTS)} group",
            f"Customers on the {rng.choice(_PLANS)} plan",
        ]
    )
    return f"{subject} {rng.choice(_VERBS)} {rng.choice(_OBJECTS)} {rng.choice(_TAILS)}."
