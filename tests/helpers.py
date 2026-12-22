"""Sources and embedders that several test files share."""

from headingway import Document

# Each dimension is a concept, and synonyms share a dimension.
CONCEPTS = [
    {"warranty", "guarantee", "covered"},
    {"refund", "money", "back"},
    {"price", "cost", "costs", "euros"},
    {"phone", "call", "ring", "number"},
    {"error", "code", "fault"},
]


class DictSource:
    """Documents from a dict of name to text, or to text and metadata. Change ``docs``
    between refreshes to change the files."""

    def __init__(self, docs):
        self.docs = docs

    def documents(self):
        for name, value in self.docs.items():
            text, metadata = value if isinstance(value, tuple) else (value, {})
            yield Document(name, text, metadata)


class ToyEmbedder:
    """Compares texts by the concepts they mention; records what it embedded."""

    def __init__(self, identifier="toy-v1", max_input_tokens=None):
        self.identifier = identifier
        self.max_input_tokens = max_input_tokens
        self.embedded: list[str] = []

    def _vector(self, text):
        words = {w.strip(".,?!:|").lower() for w in text.split()}
        return [float(len(words & group)) for group in CONCEPTS] + [0.01]

    def embed_documents(self, texts):
        self.embedded.extend(texts)
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        return self._vector(text)


class DownEmbedder:
    """Embeds documents, but fails with ``error`` on every query."""

    identifier = "down"
    max_input_tokens = None

    def __init__(self, error):
        self.error = error

    def embed_documents(self, texts):
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text):
        raise self.error
