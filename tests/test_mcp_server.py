"""The MCP server, tested end to end over stdio with the MCP client."""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from headingway import __version__

pytest.importorskip("mcp")

import anyio  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402


async def _talk(folder: str, *args: str):
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-c",
            "from headingway.cli import run; raise SystemExit(run())",
            "mcp",
            folder,
            *args,
        ],
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        init = await client.initialize()
        tools = await client.list_tools()
        found = await client.call_tool("search", {"query": "valve pressure"})
        bad = await client.call_tool("read", {"path": "missing.md#nothing"})
        return init, tools, found, bad


def test_mcp_server_serves_the_tools(tmp_path):
    (tmp_path / "guide.md").write_text(
        "# Guide\n\n## Valves\n\nKeep the valve pressure between 2 and 3 bar.\n"
    )
    init, tools, found, bad = anyio.run(_talk, str(tmp_path))

    assert [t.name for t in tools.tools] == ["search", "outline", "read"]
    assert "markdown documentation" in (init.instructions or "")
    assert init.server_info.version == __version__
    assert not found.is_error
    assert 'ref="guide.md#valves"' in found.content[0].text
    assert "between 2 and 3 bar" in found.content[0].text
    assert bad.is_error


def test_mcp_server_options(tmp_path):
    (tmp_path / "guide.md").write_text("# Guide\n\nText.\n")
    init, tools, _, _ = anyio.run(_talk, str(tmp_path), "--no-outline", "--no-instructions")
    assert [t.name for t in tools.tools] == ["search", "read"]
    assert not init.instructions


def test_mcp_server_applies_filters(tmp_path):
    (tmp_path / "public.md").write_text("# Public\n\nThe valve pressure is 2 bar.\n")
    (tmp_path / "internal.md").write_text(
        "---\naudience: internal\n---\n# Internal\n\nThe valve pressure is secret.\n"
    )
    _, _, found, _ = anyio.run(
        _talk, str(tmp_path), "--filter", '{"audience": {"not": "internal"}}'
    )
    text = found.content[0].text
    assert "public.md" in text and "internal.md" not in text


async def _edit_between_searches(folder, *args: str):
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-c",
            "from headingway.cli import run; raise SystemExit(run())",
            "mcp",
            folder,
            *args,
        ],
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        before = await client.call_tool("search", {"query": "valve pressure"})
        (Path(folder) / "guide.md").write_text(
            "# Guide\n\n## Valves\n\nKeep the valve pressure between 4 and 5 bar.\n"
        )
        after = await client.call_tool("search", {"query": "valve pressure"})
        return before.content[0].text, after.content[0].text


def test_mcp_server_picks_up_edits(tmp_path):
    (tmp_path / "guide.md").write_text(
        "# Guide\n\n## Valves\n\nKeep the valve pressure between 2 and 3 bar.\n"
    )
    before, after = anyio.run(_edit_between_searches, str(tmp_path), "--refresh-interval", "0")
    assert "between 2 and 3 bar" in before
    assert "between 4 and 5 bar" in after


def test_mcp_server_without_refresh_keeps_the_start_state(tmp_path):
    (tmp_path / "guide.md").write_text(
        "# Guide\n\n## Valves\n\nKeep the valve pressure between 2 and 3 bar.\n"
    )
    _, after = anyio.run(_edit_between_searches, str(tmp_path), "--refresh-interval", "3600")
    assert "between 2 and 3 bar" in after


SLOW_SERVER = """
import sys, time
from headingway import Index, TextSource
from headingway.mcp_server import serve

class Embedder:
    identifier = "slow"
    max_input_tokens = None
    failures = int(sys.argv[1])

    def embed_documents(self, texts):
        time.sleep(float(sys.argv[2]))
        if self.failures:
            self.failures -= 1
            raise RuntimeError("embedder is down")
        return [[1.0, 1.0] for _ in texts]

    def embed_query(self, text):
        return [1.0, 1.0]

serve(Index(TextSource({"a.md": "# A\\n\\nvalve\\n"}), embedder=Embedder()))
"""


async def _talk_to_slow_server(failures: int, delay: float):
    params = StdioServerParameters(
        command=sys.executable, args=["-c", SLOW_SERVER, str(failures), str(delay)]
    )
    started = anyio.current_time()
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        await client.list_tools()
        listed = anyio.current_time() - started
        return listed, [await client.call_tool("search", {"query": "valve"}) for _ in range(2)]


def test_mcp_server_answers_while_the_index_is_built():
    listed, results = anyio.run(_talk_to_slow_server, 0, 3)
    assert listed < 3  # does not wait for the embedder
    assert [r.is_error for r in results] == [False, False]
    assert "valve" in results[0].content[0].text


def test_mcp_server_recovers_when_the_first_index_fails():
    _, results = anyio.run(_talk_to_slow_server, 1, 0.2)
    assert [r.is_error for r in results][-1] is False


def _start(*command: str) -> subprocess.Popen[bytes]:
    """A server that has answered the first request, without a client that would kill it."""
    server = subprocess.Popen(
        [sys.executable, "-c", *command], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    params = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    }
    request = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}
    server.stdin.write(json.dumps(request).encode() + b"\n")
    server.stdin.flush()
    assert b"result" in server.stdout.readline()
    return server


def test_mcp_server_stops_when_the_client_leaves_during_indexing():
    server = _start(SLOW_SERVER, "0", "20")
    started = time.monotonic()
    server.stdin.close()
    assert server.wait(30) == 0
    assert time.monotonic() - started < 10


@pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX signals")
def test_mcp_server_stops_on_ctrl_c(tmp_path):
    (tmp_path / "guide.md").write_text("# Guide\n\nText.\n")
    command = (
        "import signal; signal.signal(signal.SIGINT, signal.default_int_handler)\n"
        "from headingway.cli import run; raise SystemExit(run())"
    )
    server = _start(command, "mcp", str(tmp_path))
    server.send_signal(signal.SIGINT)
    try:
        assert server.wait(10) == -signal.SIGINT
    finally:
        server.kill()


OFFLINE_SERVER = """
import sys
from headingway import EmbeddingError, Index, TextSource
from headingway.mcp_server import serve

class Embedder:
    identifier = "test"
    max_input_tokens = None

    def embed_documents(self, texts):
        if len(sys.argv) == 3:
            raise EmbeddingError("server is down")
        return [[1.0, 1.0] for _ in texts]

    embed_query = embed_documents

docs = {"a.md": "# A\\n\\nvalve\\n"}
if len(sys.argv) == 3:
    docs["new.md"] = "# New\\n\\nvalve\\n"

index = Index(TextSource(docs), embedder=Embedder(), index_path=sys.argv[1])
if len(sys.argv) == 3:
    serve(index)
else:
    index.refresh()
"""


def test_mcp_server_starts_with_an_index_file_while_the_embedder_is_down(tmp_path):
    path = str(tmp_path / "docs.sqlite")
    subprocess.run([sys.executable, "-c", OFFLINE_SERVER, path], check=True)

    async def search():
        params = StdioServerParameters(
            command=sys.executable, args=["-c", OFFLINE_SERVER, path, "offline"]
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            return await client.call_tool("search", {"query": "valve"})

    result = anyio.run(search)
    assert not result.is_error
    assert "a.md#a" in result.content[0].text
    assert "new.md" not in result.content[0].text
