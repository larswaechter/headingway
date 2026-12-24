"""OpenTelemetry export: one span per search, context build and tool call.

Install with ``pip install "headingway[otel]"`` and register the hook::

    from headingway.telemetry import OpenTelemetryHook

    index.on_event(OpenTelemetryHook())

Spans go to whatever tracer provider your application configured, so any OpenTelemetry
backend works: Langfuse, Arize Phoenix, Grafana, Datadog and others. Spans attach to the
trace that is current when the step finishes, such as the span around your model loop.
Queries, tool arguments and tool output are attributes only with
``Index(capture_content=True)``.
"""

from __future__ import annotations

import json
from typing import Any

from .models import Step

try:
    from opentelemetry import trace
    from opentelemetry.trace import Status, StatusCode
except ImportError as exc:  # pragma: no cover - depends on the environment
    raise ImportError(
        'OpenTelemetry export needs opentelemetry-api: pip install "headingway[otel]"'
    ) from exc

TRACER_NAME = "headingway"

_SPAN_NAMES = {"search": "headingway.search", "context": "headingway.context"}


class OpenTelemetryHook:
    """A hook that turns each headingway ``Step`` into an OpenTelemetry span.

    Tool calls follow the GenAI semantic conventions (``execute_tool {name}``, with
    ``gen_ai.tool.name``); searches and context builds use ``headingway.*`` attributes.
    """

    def __init__(self, tracer: trace.Tracer | None = None) -> None:
        if tracer is None:
            from . import __version__

            tracer = trace.get_tracer(TRACER_NAME, __version__)
        self.tracer = tracer

    def __call__(self, step: Step) -> None:
        start = int(step.started_at * 1e9)
        end = start + int(step.duration * 1e9)
        if step.kind == "tool_call":
            name = f"execute_tool {step.name}"
            attributes = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": step.name}
        else:
            name = _SPAN_NAMES.get(step.kind, f"headingway.{step.kind}")
            attributes = {}

        attributes.update(_attributes(step))
        span = self.tracer.start_span(name, start_time=start, attributes=attributes)
        if step.details.get("ok") is False:
            span.set_status(Status(StatusCode.ERROR))

        span.end(end_time=end)


def _attributes(step: Step) -> dict[str, Any]:
    prefix = f"headingway.{step.kind}."
    attributes: dict[str, Any] = {}
    for key, value in step.details.items():
        converted = _value(value)
        if converted is not None:
            attributes[prefix + key] = converted
    return attributes


def _value(value: Any) -> Any:
    """OpenTelemetry accepts str, bool, int, float and lists of one of them."""
    if value is None:
        return None
    if isinstance(value, (str, bool, int, float)):
        return value

    if isinstance(value, (list, tuple)):
        if all(isinstance(v, str) for v in value):
            return list(value)
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
            return [float(v) for v in value]

    return json.dumps(value, ensure_ascii=False, default=str)
