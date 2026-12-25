"""Embedders turn text into vectors for vector and hybrid search.

Any object with ``identifier``, ``max_input_tokens``, ``embed_documents`` and
``embed_query`` works. Two are built in: one for OpenAI-compatible servers (OpenAI,
Ollama, LM Studio, vLLM, Text Embeddings Inference) and one that runs a
``sentence-transformers`` model in this process.
"""

from __future__ import annotations

import functools
import http.client
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable

Vector = list[float]

_RETRY_STATUS = frozenset({408, 429, 500, 502, 503, 504})


class EmbeddingError(RuntimeError):
    """An embedder could not produce vectors.

    Raise it in your own embedder too: hybrid tool searches then fall back to keywords.
    """


@runtime_checkable
class Embedder(Protocol):
    """Turns text into vectors.

    ``identifier`` names the model and anything else that changes the vectors, such as
    prefixes. When it changes, the index embeds everything again, because vectors from
    different models cannot be compared. ``max_input_tokens`` is the longest input the
    model reads in full, or ``None`` if unknown.
    """

    @property
    def identifier(self) -> str:
        """The model's name and anything else that changes its vectors."""
        ...

    @property
    def max_input_tokens(self) -> int | None:
        """The longest input the model reads in full, or ``None`` if unknown."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        """One vector per text, in order. Called when indexing."""
        ...

    def embed_query(self, text: str) -> Vector:
        """The vector of a search query."""
        ...


class OpenAICompatibleEmbedder:
    """Embeddings from any server with an OpenAI-style ``/embeddings`` endpoint.

    For Ollama: ``OpenAICompatibleEmbedder("bge-m3", base_url="http://localhost:11434/v1")``.
    For OpenAI itself, the API key is read from ``OPENAI_API_KEY`` if not given. Other
    servers never get that key: pass ``api_key`` if they need one.

    Rate limits, server errors and dropped connections are retried up to ``max_retries``
    times when indexing, with growing pauses, and once for a search query. ``timeout``
    applies to indexing; a search query gives up after ``query_timeout`` seconds, because
    someone is waiting.
    Some models expect prefixes, e.g. ``query_prefix="query: "`` and
    ``document_prefix="passage: "`` for E5 models.

    Args:
        model: The model's name on the server.
        base_url: The server, up to and including ``/v1``.
        api_key: Sent as a bearer token, without spaces and line breaks around it.
        query_prefix: Put before every search query.
        document_prefix: Put before every chunk.
        max_input_tokens: The longest input the model reads. If set, longer chunks cause a
            warning.
        batch_size: Texts per request.
        timeout: Seconds per request when indexing.
        query_timeout: Seconds per request for a search query.
        max_retries: Retries per request when indexing.
    """

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        query_prefix: str = "",
        document_prefix: str = "",
        max_input_tokens: int | None = None,
        batch_size: int = 32,
        timeout: float = 120.0,
        query_timeout: float = 10.0,
        max_retries: int = 5,
    ) -> None:
        if not model:
            raise ValueError("model must not be empty")
        if batch_size < 1:
            raise ValueError("batch_size must be at least 1")
        if max_retries < 0:
            raise ValueError("max_retries must be at least 0")

        self.model = model
        self.base_url = base_url.rstrip("/")
        if api_key is None and _is_openai(self.base_url):
            api_key = os.environ.get("OPENAI_API_KEY")
        if api_key is not None:
            api_key = api_key.strip()  # e.g. a line break from the file it was read from
            if not (api_key.isascii() and api_key.isprintable()):
                # Python's own error for such a header would show the key.
                raise ValueError("The API key contains a line break or another invalid character")

        self.api_key = api_key
        self.query_prefix = query_prefix
        self.document_prefix = document_prefix
        self.max_input_tokens = max_input_tokens
        self.batch_size = batch_size
        self.timeout = timeout
        self.query_timeout = query_timeout
        self.max_retries = max_retries

    @property
    def identifier(self) -> str:
        """The model and prefixes; when it changes, the index embeds everything again."""
        return _identifier(self.model, self.query_prefix, self.document_prefix)

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        """One vector per text, in batches of ``batch_size``."""
        vectors: list[Vector] = []
        for start in range(0, len(texts), self.batch_size):
            batch = [self.document_prefix + t for t in texts[start : start + self.batch_size]]
            vectors.extend(self._embed(batch, self.max_retries, 60.0, self.timeout))
        return vectors

    def embed_query(self, text: str) -> Vector:
        """The vector of a search query, with ``query_prefix``."""
        # Someone is waiting for the results, so do not retry for long.
        retries = min(self.max_retries, 1)
        return self._embed([self.query_prefix + text], retries, 2.0, self.query_timeout)[0]

    def _embed(
        self, texts: list[str], retries: int, max_pause: float, timeout: float
    ) -> list[Vector]:
        for attempt in range(retries + 1):
            try:
                return self._request(texts, timeout)
            except _TemporaryError as exc:
                if attempt == retries:
                    raise
                pause = exc.retry_after if exc.retry_after is not None else 2.0**attempt
                time.sleep(min(pause, max_pause))
        raise AssertionError("unreachable")

    def _request(self, texts: list[str], timeout: float) -> list[Vector]:
        body = json.dumps({"model": self.model, "input": texts}).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        request = urllib.request.Request(
            f"{self.base_url}/embeddings", data=body, headers=headers, method="POST"
        )
        try:
            with _opener().open(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            hint = f" With Ollama, run: ollama pull {self.model}" if exc.code == 404 else ""
            if 300 <= exc.code < 400:
                hint = f" It redirects to {exc.headers.get('Location')}. Check the base_url."

            message = (
                f"{self.base_url} returned {exc.code} for model {self.model!r}: {detail}{hint}"
            )
            # OpenAI also answers 429 when the account has no credit left.
            if exc.code in _RETRY_STATUS and "insufficient_quota" not in detail:
                raise _TemporaryError(message, _seconds(exc.headers.get("Retry-After"))) from exc
            raise EmbeddingError(message) from exc
        except urllib.error.URLError as exc:
            raise EmbeddingError(
                f"Could not reach {self.base_url} ({exc.reason}). Is the server running?"
            ) from exc
        except TimeoutError as exc:
            raise EmbeddingError(f"{self.base_url} did not answer within {timeout}s") from exc
        except (http.client.HTTPException, ConnectionError) as exc:
            raise _TemporaryError(f"{self.base_url} closed the connection ({exc!r})") from exc

        try:
            items = json.loads(raw)["data"]
            # Gemini leaves out the index of the first item, because it is 0.
            by_index = {i.get("index", 0): [float(x) for x in i["embedding"]] for i in items}
            vectors = [by_index[position] for position in range(len(items))]
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise EmbeddingError(f"Unexpected response from {self.base_url}") from exc

        if len(vectors) != len(texts):
            raise EmbeddingError(
                f"{self.base_url} returned {len(vectors)} vectors for {len(texts)} texts"
            )

        return vectors

    def __repr__(self) -> str:
        return f"OpenAICompatibleEmbedder({self.model!r}, base_url={self.base_url!r})"


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect would send the API key to another address, and the texts would get lost."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


@functools.cache
def _opener() -> urllib.request.OpenerDirector:
    """Built on the first request, so proxy settings made after the import count."""
    return urllib.request.build_opener(_NoRedirects)


class _TemporaryError(EmbeddingError):
    """An error that may go away by itself, such as a rate limit."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _is_openai(base_url: str) -> bool:
    url = urllib.parse.urlsplit(base_url)
    host = url.hostname or ""
    return url.scheme == "https" and (
        host == "api.openai.com" or host.endswith(".api.openai.com")  # regions, e.g. eu.
    )


def _seconds(retry_after: str | None) -> float | None:
    """The ``Retry-After`` header in seconds; ``None`` if missing or a date."""
    return float(retry_after) if retry_after and retry_after.strip().isdecimal() else None


class SentenceTransformerEmbedder:
    """Runs a ``sentence-transformers`` model in this process; text never leaves the machine.

    Needs the ``local`` extra. The model downloads on first use.
    E5 models get their ``query: `` and ``passage: `` prefixes automatically. Models
    that need custom code only load with ``trust_remote_code=True``.
    """

    def __init__(
        self,
        model: str,
        *,
        device: str | None = None,
        query_prefix: str | None = None,
        document_prefix: str | None = None,
        batch_size: int = 32,
        trust_remote_code: bool = False,
    ) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ImportError(
                "SentenceTransformerEmbedder needs sentence-transformers: "
                'pip install "headingway[local]"'
            ) from exc

        e5 = "e5" in model.lower()
        self.model_name = model
        self.query_prefix = query_prefix if query_prefix is not None else ("query: " if e5 else "")
        self.document_prefix = (
            document_prefix if document_prefix is not None else ("passage: " if e5 else "")
        )
        self.batch_size = batch_size
        self._model: Any = SentenceTransformer(
            model, device=device, trust_remote_code=trust_remote_code
        )
        length = getattr(self._model, "max_seq_length", None)
        self.max_input_tokens: int | None = int(length) if length else None

    @property
    def identifier(self) -> str:
        """The model and prefixes; when it changes, the index embeds everything again."""
        return _identifier(self.model_name, self.query_prefix, self.document_prefix)

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        """One vector per text."""
        return self._encode([self.document_prefix + t for t in texts])

    def embed_query(self, text: str) -> Vector:
        """The vector of a search query, with ``query_prefix``."""
        return self._encode([self.query_prefix + text])[0]

    def _encode(self, texts: list[str]) -> list[Vector]:
        if not texts:
            return []
        vectors = self._model.encode(
            texts, batch_size=self.batch_size, normalize_embeddings=True, show_progress_bar=False
        )
        return [[float(x) for x in v] for v in vectors]

    def __repr__(self) -> str:
        return f"SentenceTransformerEmbedder({self.model_name!r})"


def normalize(vector: Sequence[float]) -> Vector:
    """Scale to length 1, so cosine similarity is a dot product."""
    length = math.sqrt(sum(x * x for x in vector))
    if length == 0:
        raise EmbeddingError("The embedder returned a zero vector")
    if not math.isfinite(length):
        raise EmbeddingError("The embedder returned a vector with NaN or infinity")
    if abs(length - 1) < 1e-7:  # a stored vector: scaling again could change the last digit
        return list(vector)
    return [x / length for x in vector]


def _identifier(model: str, query_prefix: str, document_prefix: str) -> str:
    parts = [model]
    if query_prefix or document_prefix:
        parts.append(f"query_prefix={query_prefix!r}")
        parts.append(f"document_prefix={document_prefix!r}")
    return " ".join(parts)
