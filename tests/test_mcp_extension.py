"""Tests for the bundled MCP extension.

The servers are fakes: a small Python script that speaks JSON-RPC over stdio,
and an HTTP handler that answers the same protocol. The suite therefore needs
no real MCP server and no network.

A server's pipes belong to the event loop that opened them, so each test drives
one loop rather than calling ``asyncio.run`` per request.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from tau_coding.extensions.loader import load_extensions
from tau_coding.extensions.runtime import ExtensionRuntime
from tau_coding.resources import TauResourcePaths

from oh_my_tau.cli import BUNDLED_EXTENSIONS
from oh_my_tau.extensions import _gate
from oh_my_tau.extensions.mcp import client as mcp_client
from oh_my_tau.extensions.mcp import config as mcp_config
from oh_my_tau.extensions.mcp import extension as mcp

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

HOME_DIR = "tau-home"
PROJECT_DIR = "project"

FAKE_SERVER = """
import json
import sys

TOOLS = [
    {
        "name": "search",
        "description": "Search the tracker.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {"name": "no schema"},
]


def reply(request_id, result):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}) + "\\n")
    sys.stdout.flush()


for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    method = message.get("method")
    if method == "initialize":
        reply(message["id"], {"protocolVersion": "2025-06-18", "capabilities": {}})
    elif method == "tools/list":
        reply(message["id"], {"tools": TOOLS})
    elif method == "tools/call":
        arguments = message["params"].get("arguments") or {}
        if arguments.get("fail"):
            reply(message["id"], {"content": [{"type": "text", "text": "boom"}], "isError": True})
        else:
            reply(message["id"], {"content": [{"type": "text", "text": json.dumps(arguments)}]})
    else:
        reply(message["id"], {})
"""


class FakeAPI:
    """Captures what the extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.tools: list[Any] = []
        self.commands: list[str] = []
        self.handlers: dict[str, Any] = {}
        self.notices: list[tuple[str, str]] = []
        self.background: list[asyncio.Task[Any]] = []

    def register_tool(self, tool: Any) -> None:
        """Remember a registered tool."""
        self.tools.append(tool)

    def register_command(self, name: str, handler: Any, **_kwargs: Any) -> None:
        """Remember a registered command."""
        self.commands.append(name)

    def on(self, event: str, handler: Any) -> None:
        """Remember a subscribed handler."""
        self.handlers[event] = handler

    def notify(self, message: str, level: str = "info") -> None:
        """Remember a notification."""
        self.notices.append((message, level))

    def run_in_background(self, coroutine: Any) -> asyncio.Task[Any]:
        """Run the coroutine the way the host would, and keep the task."""
        task = asyncio.get_running_loop().create_task(coroutine)
        self.background.append(task)
        return task


class FakeContext:
    """The read-only context a session hook receives."""

    def __init__(self, home: Path, cwd: Path, session_id: str = "session-1") -> None:
        """Remember where the config files would be."""
        self.session_id = session_id
        self.cwd = cwd
        self.paths = type("Paths", (), {"home": home})()


class FakeCommandContext:
    """The context a slash command receives."""

    def __init__(self, context: FakeContext) -> None:
        """Carry the API shape the command reads."""
        self.api = type("API", (), {"context": context})()


def write_config(path: Path, servers: Mapping[str, object]) -> Path:
    """Write one mcp.json and return it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"servers": servers}), encoding="utf-8")
    return path


def write_project_config(tmp_path: Path, servers: Mapping[str, object]) -> Path:
    """Write the project mcp.json the setup pass reads."""
    return write_config(tmp_path / PROJECT_DIR / ".tau" / "mcp.json", servers)


def stdio_server(tmp_path: Path) -> dict[str, object]:
    """Return a server entry that runs the fake stdio server."""
    script = tmp_path / "fake_server.py"
    script.write_text(FAKE_SERVER, encoding="utf-8")
    return {"command": sys.executable, "args": [str(script)]}


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate each test: empty registry, no sessions, an empty home and cwd.

    ``setup`` reads the user file from ``<Tau home>`` and the project file from
    the working directory, so both have to point somewhere disposable.
    """
    monkeypatch.setenv("TAU_HOME", str(tmp_path / HOME_DIR))
    (tmp_path / PROJECT_DIR).mkdir()
    monkeypatch.chdir(tmp_path / PROJECT_DIR)
    _gate.reset_gated_tools()
    mcp._sessions.clear()
    yield
    _gate.reset_gated_tools()
    mcp._sessions.clear()


@pytest.fixture
def context(tmp_path: Path) -> FakeContext:
    """Return the context the session hooks receive for the isolated project."""
    return FakeContext(tmp_path / HOME_DIR, tmp_path / PROJECT_DIR)


@pytest.fixture
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    """Give each test one event loop."""
    running = asyncio.new_event_loop()
    try:
        yield running
    finally:
        running.run_until_complete(running.shutdown_asyncgens())
        running.close()


def connect_servers(api: FakeAPI, context: FakeContext) -> None:
    """Run setup, which is where Tau registers tools, and the session start hook."""
    mcp.setup(api)
    mcp._on_session_start(object(), context)


def test_slug_and_tool_name() -> None:
    """Tool names are namespaced and safe."""
    assert mcp.tool_name("github", "search") == "mcp_github_search"
    assert mcp.tool_name("design tools", "export/svg") == "mcp_design_tools_export_svg"


def test_a_server_name_never_collides_with_a_builtin() -> None:
    """Every name carries the mcp prefix, so no built-in can be shadowed."""
    assert mcp.tool_name("", "bash").startswith("mcp_")
    assert mcp.tool_name("", "bash") != "bash"


def test_config_parsing_reads_both_transports() -> None:
    """A command and a URL both parse, and the transport follows."""
    servers, problems = mcp_config.parse_servers(
        {
            "servers": {
                "github": {"command": "npx", "args": ["-y", "server"], "env": {"TOKEN": "x"}},
                "design": {"url": "https://mcp.example.com/mcp", "headers": {"X": "y"}},
            },
        },
    )
    assert problems == []
    assert servers["github"].transport == "stdio"
    assert servers["github"].env == {"TOKEN": "x"}
    assert servers["design"].transport == "http"
    assert servers["design"].headers == {"X": "y"}


def test_config_rejects_what_it_cannot_run() -> None:
    """An entry with no transport, both transports or an unknown key is a problem."""
    _servers, problems = mcp_config.parse_servers(
        {
            "servers": {
                "nothing": {},
                "both": {"command": "x", "url": "https://example.com"},
                "unknown": {"command": "x", "extra": 1},
            },
        },
    )
    assert len(problems) == 3
    assert {problem.split(":")[0] for problem in problems} == {"nothing", "both", "unknown"}


def test_the_project_file_overrides_the_user_file(tmp_path: Path) -> None:
    """A later config file wins by server name."""
    home = write_config(tmp_path / "home" / "mcp.json", {"github": {"command": "old"}})
    project = write_config(
        tmp_path / ".tau" / "mcp.json",
        {"github": {"command": "new"}, "design": {"url": "https://example.com"}},
    )
    servers, problems = mcp_config.load_servers([home, project])
    assert problems == []
    assert servers["github"].command == "new"
    assert sorted(servers) == ["design", "github"]


def test_a_broken_config_file_is_reported_not_fatal(tmp_path: Path) -> None:
    """Invalid JSON names the file and leaves the other file's servers alone."""
    broken = tmp_path / "mcp.json"
    broken.write_text("{not json", encoding="utf-8")
    servers, problems = mcp_config.load_servers([broken])
    assert servers == {}
    assert len(problems) == 1
    assert str(broken) in problems[0]


def test_a_stdio_server_becomes_tools(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """Connecting registers one tool per server tool, with the server's schema."""
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    connect_servers(api, context)

    assert [tool.name for tool in api.tools] == ["mcp_fake_search", "mcp_fake_no_schema"]
    assert api.tools[0].parameters["properties"] == {"query": {"type": "string"}}
    assert api.tools[0].parameters["required"] == ["query"]
    assert api.tools[1].parameters == {"type": "object", "properties": {}}

    loop.run_until_complete(mcp.disconnect(mcp._sessions["session-1"]))


def test_setup_registers_tools_before_any_hook_runs(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """The tools exist when setup returns.

    Tau composes the tool list once, right after the extensions load, so a tool
    registered from a session hook would never reach the model.
    """
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})

    mcp.setup(api)

    assert [tool.name for tool in api.tools] == ["mcp_fake_search", "mcp_fake_no_schema"]
    assert api.background == []
    loop.run_until_complete(mcp.disconnect(mcp._sessions[mcp.DEFAULT_SESSION]))


def test_a_registered_tool_calls_the_server(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """A tool call reaches the server and returns its text."""
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    connect_servers(api, context)

    tool = api.tools[0]
    result = loop.run_until_complete(tool.execute("call-1", {"query": "hello"}))
    assert result.text == json.dumps({"query": "hello"})
    assert result.is_error is False

    failed = loop.run_until_complete(tool.execute("call-2", {"fail": True}))
    assert failed.is_error is True
    assert failed.text == "boom"

    loop.run_until_complete(mcp.disconnect(mcp._sessions["session-1"]))


def test_a_server_that_does_not_start_is_reported(
    tmp_path: Path,
    context: FakeContext,
) -> None:
    """An unreachable server names its command and leaves the session usable."""
    api = FakeAPI()
    write_project_config(
        tmp_path,
        {"missing": {"command": "definitely-not-a-real-command-xyz"}},
    )
    connect_servers(api, context)

    state = mcp._sessions["session-1"].servers["missing"]
    assert state.connected is False
    assert "definitely-not-a-real-command-xyz" in state.problems[0]
    assert api.notices
    assert api.notices[0][1] == "warning"
    assert api.tools == []


def test_a_server_that_hangs_times_out(
    tmp_path: Path,
    context: FakeContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A request that is never answered fails on the timeout."""
    monkeypatch.setenv(mcp.TIMEOUT_ENV, "0.2")
    script = tmp_path / "silent.py"
    script.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    api = FakeAPI()
    write_project_config(
        tmp_path,
        {"slow": {"command": sys.executable, "args": [str(script)]}},
    )
    connect_servers(api, context)

    state = mcp._sessions["session-1"].servers["slow"]
    assert state.connected is False
    assert "timed out" in state.problems[0]
    assert state.client is None


def test_a_dead_server_is_reported_by_its_tool(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """A tool of a server that died fails with a message, not a hang."""
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    connect_servers(api, context)

    state = mcp._sessions["session-1"].servers["fake"]
    assert state.client is not None
    state.client.close()
    result = loop.run_until_complete(api.tools[0].execute("call-1", {}))
    assert result.is_error is True
    assert "not connected" in result.text


def test_shutdown_closes_every_connection(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """The session shutdown hook terminates the servers it started."""
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    connect_servers(api, context)
    client = mcp._sessions["session-1"].servers["fake"].client
    assert client is not None

    loop.run_until_complete(mcp._on_session_shutdown(object(), context))
    assert client.alive is False
    assert "session-1" not in mcp._sessions


def test_a_second_session_start_does_not_reconnect(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """Starting the same session twice keeps one connection and one tool set."""
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    connect_servers(api, context)
    first = mcp._sessions["session-1"].servers["fake"].client

    mcp._on_session_start(object(), context)

    state = mcp._sessions["session-1"].servers["fake"]
    assert state.client is first
    assert state.problems == []
    assert len(api.tools) == 2
    loop.run_until_complete(mcp.disconnect(mcp._sessions["session-1"]))


def test_setup_registers_the_command_and_the_hooks() -> None:
    """Setup wires the slash command and both session hooks."""
    api = FakeAPI()
    mcp.setup(api)
    assert api.commands == ["mcp"]
    assert sorted(api.handlers) == ["session_shutdown", "session_start"]


def test_the_escape_hatch_turns_the_extension_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """OMT_MCP=off registers nothing at all."""
    monkeypatch.setenv("OMT_MCP", "off")
    api = FakeAPI()
    mcp.setup(api)
    assert api.commands == []
    assert api.handlers == {}


def test_the_timeout_setting_is_read_and_ignored_when_unusable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OMT_MCP_TIMEOUT is seconds, and a value that is not a number is ignored."""
    monkeypatch.setenv(mcp.TIMEOUT_ENV, "2.5")
    assert mcp.timeout_from_environment() == 2.5
    monkeypatch.setenv(mcp.TIMEOUT_ENV, "soon")
    assert mcp.timeout_from_environment() == mcp.DEFAULT_TIMEOUT_SECONDS


def test_the_command_reports_servers_and_tools(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """`/mcp` names each server, its transport and the tools it contributed."""
    api = FakeAPI()
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    connect_servers(api, context)

    report = mcp._handle_mcp("", FakeCommandContext(context))
    assert "fake (stdio, connected)" in report
    assert "search -> mcp_fake_search" in report
    loop.run_until_complete(mcp.disconnect(mcp._sessions["session-1"]))


def test_the_command_explains_an_empty_config(context: FakeContext) -> None:
    """With nothing declared, `/mcp` names the files it read."""
    report = mcp._handle_mcp("", FakeCommandContext(context))
    assert "No MCP servers are declared" in report
    assert "mcp.json" in report


def test_two_servers_that_share_a_name_are_reported(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """Two servers whose names slug to the same prefix are reported, not doubled."""
    api = FakeAPI()
    write_project_config(
        tmp_path,
        {"fake": stdio_server(tmp_path), "FAKE!": stdio_server(tmp_path)},
    )
    connect_servers(api, context)

    assert [tool.name for tool in api.tools] == ["mcp_fake_search", "mcp_fake_no_schema"]
    problems = [p for state in mcp._sessions["session-1"].servers.values() for p in state.problems]
    assert problems == [
        "`search` would register as `mcp_fake_search`, which another tool already uses",
        "`no schema` would register as `mcp_fake_no_schema`, which another tool already uses",
    ]
    loop.run_until_complete(mcp.disconnect(mcp._sessions["session-1"]))


def test_an_mcp_tool_is_gated_by_its_server() -> None:
    """A registered tool is put behind the approval gate, keyed by server."""
    api = FakeAPI()
    session = mcp.Session()
    state = mcp.ServerState(mcp_config.ServerConfig(name="github", command="x"))
    mcp.register_tools(api, session, state, [{"name": "search"}])

    assert _gate.is_gated_tool("mcp_github_search")
    assert _gate.gated_key("mcp_github_search", {}) == "mcp:github"


def test_format_tool_result_keeps_text_and_failure() -> None:
    """A result becomes text, and a failed call stays failed."""
    text, failed = mcp_client.format_tool_result(
        {"content": [{"type": "text", "text": "one"}, {"type": "image", "data": "x"}]},
    )
    assert text.startswith("one\n")
    assert failed is False
    assert mcp_client.format_tool_result({"content": [], "isError": True})[1] is True


def test_an_error_reply_becomes_an_error() -> None:
    """A JSON-RPC error is raised with the server's own message."""
    with pytest.raises(mcp_client.McpError, match="tools/list failed: -32601"):
        mcp_client._unwrap(
            {"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "nope"}},
            "tools/list",
        )


def test_an_sse_body_is_read() -> None:
    """A streamable-HTTP server may answer with an event stream."""
    response = httpx.Response(
        200,
        headers={"content-type": "text/event-stream"},
        text='event: message\ndata: {"jsonrpc": "2.0", "id": 1, "result": {"ok": true}}\n\n',
    )
    assert mcp_client.decode_http_body(response) == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"ok": True},
    }


class _Handler(BaseHTTPRequestHandler):
    """A minimal streamable-HTTP MCP server."""

    def do_POST(self) -> None:
        """Answer the handshake, the tool list and a tool call."""
        length = int(self.headers["content-length"])
        message = json.loads(self.rfile.read(length))
        if "id" not in message:
            self.send_response(202)
            self.end_headers()
            return
        if message["method"] == "initialize":
            result: dict[str, Any] = {"protocolVersion": "2025-06-18"}
        elif message["method"] == "tools/list":
            result = {"tools": [{"name": "ping", "inputSchema": {"type": "object"}}]}
        else:
            result = {"content": [{"type": "text", "text": "pong"}]}
        body = json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("mcp-session-id", "abc")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: Any) -> None:
        """Stay quiet during the test run."""


def test_an_http_server_becomes_tools(
    tmp_path: Path,
    context: FakeContext,
    loop: asyncio.AbstractEventLoop,
) -> None:
    """The HTTP transport registers the same tools as the stdio one."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        api = FakeAPI()
        write_project_config(
            tmp_path,
            {"remote": {"url": f"http://127.0.0.1:{server.server_port}/mcp"}},
        )
        connect_servers(api, context)

        assert [tool.name for tool in api.tools] == ["mcp_remote_ping"]
        result = loop.run_until_complete(api.tools[0].execute("call-1", {}))
        assert result.text == "pong"
        loop.run_until_complete(mcp.disconnect(mcp._sessions["session-1"]))
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_tau_composes_the_tools_setup_registered(tmp_path: Path) -> None:
    """Tau's own runtime composes the MCP tools, right after it loads the extensions.

    This is the seam the extension has to hit, and the bug this test guards:
    Tau builds the session's tool list once, right after the extensions load,
    and never rebuilds it. Registering a tool from a later lifecycle hook
    reaches the runtime but never the model.
    """
    write_project_config(tmp_path, {"fake": stdio_server(tmp_path)})
    loaded_before = set(sys.modules)
    runtime = ExtensionRuntime()
    runtime.load(
        TauResourcePaths(root=tmp_path / HOME_DIR, cwd=tmp_path / PROJECT_DIR),
        extra_paths=[BUNDLED_EXTENSIONS],
        include_resource_dirs=False,
        include_project_dir=False,
        include_user_dir=False,
    )
    try:
        names = [tool.name for tool in runtime.compose_tools([])]
        assert "mcp_fake_search" in names
    finally:
        _close_the_loaded_copy_of_the_extension(loaded_before)


def _close_the_loaded_copy_of_the_extension(loaded_before: set[str]) -> None:
    """Close the servers the loader's own copy of the extension connected.

    The loader imports each ``extension.py`` under a synthetic module name, so
    the copy it ran is not the module this test imported.
    """
    for name, module in sys.modules.items():
        if name in loaded_before or not name.startswith("tau_extension_mcp"):
            continue
        for session in module._sessions.values():
            asyncio.run(module.disconnect(session))


def test_the_extension_loads_through_tau(tmp_path: Path) -> None:
    """Tau's own loader imports this extension, and the registry it shares with it."""
    result = load_extensions(
        TauResourcePaths(root=tmp_path / "home", cwd=tmp_path),
        extra_paths=[BUNDLED_EXTENSIONS],
        include_resource_dirs=False,
        include_user_dir=False,
    )
    names = {extension.name for extension in result.extensions}
    assert {"mcp", "approval_gate"} <= names
    assert result.failed == ()
    assert [item for item in result.diagnostics if item.severity == "error"] == []

    # The loader imports each extension under a synthetic module name, so the
    # registry is only shared when both import it through the real package path.
    setup = next(extension.setup for extension in result.extensions if extension.name == "mcp")
    assert setup.__globals__["register_gated_tool"] is _gate.register_gated_tool
