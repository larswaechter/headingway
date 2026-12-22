import pytest

pytest.importorskip("opentelemetry.sdk")

from opentelemetry import trace  # noqa: E402
from opentelemetry.sdk.trace import TracerProvider  # noqa: E402
from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (  # noqa: E402
    InMemorySpanExporter,
)
from opentelemetry.trace import StatusCode  # noqa: E402

from headingway import Index, TextSource  # noqa: E402
from headingway.telemetry import OpenTelemetryHook  # noqa: E402

DOCS = {"errors.md": "# Errors\n\n## Sensors\n\nBL-307 means too many sensors are paired.\n"}


@pytest.fixture
def spans():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    hook = OpenTelemetryHook(provider.get_tracer("test"))
    return exporter, hook, provider


def make_index(hook, **kwargs):
    index = Index(TextSource(DOCS), **kwargs)
    index.on_event(hook)
    return index


def test_search_span(spans):
    exporter, hook, _ = spans
    make_index(hook).search("BL-307")
    (span,) = exporter.get_finished_spans()
    assert span.name == "headingway.search"
    assert span.attributes["headingway.search.mode"] == "keyword"
    assert span.attributes["headingway.search.results"] == ("errors.md#sensors:0",)
    assert isinstance(span.attributes["headingway.search.scores"][0], float)
    assert "headingway.search.query" not in span.attributes  # privacy by default
    assert span.end_time >= span.start_time


def test_tool_call_spans_follow_genai_conventions(spans):
    exporter, hook, _ = spans
    session = make_index(hook, capture_content=True).session()
    session.execute("search", {"query": "BL-307"})
    session.execute("read", {"path": "missing.md"})
    names = [s.name for s in exporter.get_finished_spans()]
    assert names == ["headingway.search", "execute_tool search", "execute_tool read"]
    search, tool, failed = exporter.get_finished_spans()
    assert search.attributes["headingway.search.query"] == "BL-307"
    assert tool.attributes["gen_ai.tool.name"] == "search"
    assert tool.attributes["headingway.tool_call.arguments"] == '{"query": "BL-307"}'
    assert failed.status.status_code == StatusCode.ERROR


def test_spans_join_the_current_trace(spans):
    exporter, hook, provider = spans
    index = make_index(hook)
    with provider.get_tracer("app").start_as_current_span("chat turn") as parent:
        index.context("BL-307")
    *children, root = exporter.get_finished_spans()
    assert root.name == "chat turn"
    assert [c.name for c in children] == ["headingway.search", "headingway.context"]
    assert all(c.parent.span_id == parent.get_span_context().span_id for c in children)
    assert all(c.context.trace_id == root.context.trace_id for c in children)


def test_default_tracer_uses_the_global_provider():
    assert OpenTelemetryHook().tracer is not None
    assert trace.get_tracer_provider() is not None
