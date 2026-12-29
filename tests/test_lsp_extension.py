"""Tests for the bundled LSP extension, against a fake language server.

The fake is a Python script that speaks just enough of the protocol. Nothing
here needs a real language server installed, which is the point: the extension
has to work when one is missing, and fail well when it is.

A language server's pipes belong to the event loop that opened them, so each
test drives one loop rather than calling ``asyncio.run`` per request.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING, Any

import pytest

from oh_my_tau.extensions.lsp import client, extension
from oh_my_tau.extensions.lsp.client import LanguageServerError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

FAKE_SERVER = r"""
import json
import os
import sys

def read_message():
    length = None
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        name, _, value = line.decode().partition(":")
        if name.strip().lower() == "content-length":
            length = int(value.strip())
    return json.loads(sys.stdin.buffer.read(length))

def send(payload):
    body = json.dumps(payload).encode()
    sys.stdout.buffer.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
    sys.stdout.buffer.flush()

log = os.environ.get("FAKE_LSP_LOG")
if log:
    with open(log, "a", encoding="utf-8") as stream:
        stream.write("start\n")

hang = os.environ.get("FAKE_LSP_HANG", "")
while True:
    message = read_message()
    if message is None:
        break
    method = message.get("method", "")
    if method == "exit":
        break
    if method == "shutdown":
        send({"jsonrpc": "2.0", "id": message["id"], "result": None})
        continue
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": message["id"], "result": {"capabilities": {}}})
        continue
    if method == "textDocument/hover":
        if hang == "hover":
            continue
        send({"jsonrpc": "2.0", "id": message["id"],
              "result": {"contents": {"kind": "plaintext", "value": "HOVER TEXT"}}})
        continue
    if method == "textDocument/definition":
        send({"jsonrpc": "2.0", "id": message["id"], "result": [{
            "uri": "file:///repo/other.py",
            "range": {"start": {"line": 4, "character": 2}, "end": {"line": 4, "character": 5}},
        }]})
        continue
    if method == "textDocument/references":
        send({"jsonrpc": "2.0", "id": message["id"], "result": [
            {"uri": "file:///repo/other.py",
             "range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 3}}},
            {"uri": "file:///repo/second.py",
             "range": {"start": {"line": 2, "character": 1}, "end": {"line": 2, "character": 4}}},
        ]})
        continue
    if method == "textDocument/rename":
        uri = message["params"]["textDocument"]["uri"]
        send({"jsonrpc": "2.0", "id": message["id"], "result": {"changes": {uri: [{
            "range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 3}},
            "newText": "renamed",
        }]}}})
        continue
    if "id" in message:
        send({"jsonrpc": "2.0", "id": message["id"], "result": None})
"""


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.tools: list[Any] = []
        self.hooks: dict[str, Any] = {}

    def register_tool(self, tool: Any) -> None:
        """Record a registered tool."""
        self.tools.append(tool)

    def on(self, event: str, handler: Any) -> None:
        """Record one event subscription."""
        self.hooks[event] = handler


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the extension at a temporary project with a fake server."""
    project = tmp_path / "project"
    project.mkdir()
    script = tmp_path / "fake_lsp.py"
    script.write_text(FAKE_SERVER, encoding="utf-8")
    monkeypatch.setitem(extension.SERVER_CANDIDATES, ".fake", ((sys.executable, str(script)),))
    monkeypatch.setattr(extension, "_session_cwd", project)


@pytest.fixture
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    """Give each test one event loop and shut its servers down afterwards."""
    running = asyncio.new_event_loop()
    try:
        yield running
    finally:
        running.run_until_complete(extension.close_servers())
        running.run_until_complete(running.shutdown_asyncgens())
        running.close()


def tools() -> dict[str, Any]:
    """Return the tools the extension registers."""
    api = FakeAPI()
    extension.setup(api)
    return {tool.name: tool for tool in api.tools}


def run(loop: asyncio.AbstractEventLoop, name: str, **arguments: object) -> Any:
    """Run one tool to completion on the test's loop."""
    return loop.run_until_complete(tools()[name].execute("id", arguments))


def source(project: Path) -> Path:
    """Write the file the tests ask about."""
    path = project / "app.fake"
    path.write_text("abc\ndef\n", encoding="utf-8")
    return path


def test_setup_registers_four_tools_and_both_hooks() -> None:
    """Test that setup registers the tools and the lifecycle hooks."""
    api = FakeAPI()
    extension.setup(api)
    assert [tool.name for tool in api.tools] == [
        "lsp_hover",
        "lsp_definition",
        "lsp_references",
        "lsp_rename",
    ]
    assert sorted(api.hooks) == ["session_shutdown", "session_start"]


def test_hover_returns_the_server_text(loop: asyncio.AbstractEventLoop, tmp_path: Path) -> None:
    """Test that a hover answer reaches the model."""
    result = run(loop, "lsp_hover", path=str(source(tmp_path / "project")), line=1, character=1)
    assert not result.is_error
    assert result.text == "HOVER TEXT"


def test_definition_and_references_are_one_based(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
) -> None:
    """Test that locations come back as 1-based path:line:column."""
    path = str(source(tmp_path / "project"))
    definition = run(loop, "lsp_definition", path=path, line=1, character=1)
    assert definition.text == "/repo/other.py:5:3"
    references = run(loop, "lsp_references", path=path, line=1, character=1)
    assert references.text == "/repo/other.py:1:1\n/repo/second.py:3:2"


def test_rename_applies_the_workspace_edit(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
) -> None:
    """Test that a rename writes the server's edit and reports the file."""
    path = source(tmp_path / "project")
    result = run(loop, "lsp_rename", path=str(path), line=1, character=1, new_name="renamed")
    assert not result.is_error
    assert path.read_text(encoding="utf-8") == "renamed\ndef\n"
    assert result.details["files"] == [str(path)]


def test_a_server_starts_once_per_session(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that two calls to the same language share one server."""
    log = tmp_path / "starts.log"
    monkeypatch.setenv("FAKE_LSP_LOG", str(log))
    path = str(source(tmp_path / "project"))
    run(loop, "lsp_hover", path=path, line=1, character=1)
    run(loop, "lsp_hover", path=path, line=1, character=1)
    assert log.read_text(encoding="utf-8") == "start\n"
    assert list(extension.active_servers()) == [sys.executable]


def test_the_session_end_stops_the_servers(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
) -> None:
    """Test that a shutdown hook leaves no server behind."""
    run(loop, "lsp_hover", path=str(source(tmp_path / "project")), line=1, character=1)
    server = next(iter(extension.active_servers().values()))
    assert server.running
    loop.run_until_complete(extension.close_servers())
    assert extension.active_servers() == {}
    assert not server.running


def test_a_hanging_request_times_out(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that a server that never answers is stopped, not waited on forever."""
    monkeypatch.setenv("FAKE_LSP_HANG", "hover")
    monkeypatch.setattr(client, "DEFAULT_TIMEOUT_SECONDS", 0.5)
    path = str(source(tmp_path / "project"))
    result = run(loop, "lsp_hover", path=path, line=1, character=1)
    assert result.is_error
    assert "timed out" in result.text
    assert not next(iter(extension.active_servers().values())).running


def test_a_missing_server_says_what_to_install(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that no installed server is a clear next step, not a hang."""
    monkeypatch.setitem(extension.SERVER_CANDIDATES, ".fake", (("definitely-not-installed",),))
    result = run(loop, "lsp_hover", path=str(source(tmp_path / "project")), line=1, character=1)
    assert result.is_error
    assert "definitely-not-installed" in result.text
    assert "install one of" in result.text


def test_an_unknown_file_type_says_so(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
) -> None:
    """Test that a suffix with no known server is refused."""
    path = tmp_path / "project" / "app.unknown"
    path.write_text("x\n", encoding="utf-8")
    result = run(loop, "lsp_hover", path=str(path), line=1, character=1)
    assert result.is_error
    assert "no language server is known" in result.text


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"path": ""},
        {"path": "x.fake", "line": 0, "character": 1},
        {"path": "x.fake", "line": 1, "character": "nonsense"},
        {"path": "x.fake", "line": True, "character": 1},
    ],
)
def test_a_bad_position_is_an_error(
    loop: asyncio.AbstractEventLoop,
    arguments: dict[str, object],
) -> None:
    """Test that a missing or unusable position is refused."""
    result = run(loop, "lsp_hover", **arguments)
    assert result.is_error
    assert result.text.startswith("Error:")


def test_a_missing_file_is_an_error(loop: asyncio.AbstractEventLoop, tmp_path: Path) -> None:
    """Test that a path that is not a file is refused."""
    missing = tmp_path / "project" / "absent.fake"
    result = run(loop, "lsp_hover", path=str(missing), line=1, character=1)
    assert result.is_error
    assert "no file to read" in result.text


def test_rename_without_a_name_is_an_error(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
) -> None:
    """Test that a rename without a new name is refused."""
    result = run(loop, "lsp_rename", path=str(source(tmp_path / "project")), line=1, character=1)
    assert result.is_error
    assert "new_name" in result.text


def test_a_resource_operation_is_refused() -> None:
    """Test that a rename asking for file creation is not applied."""
    edit = {"documentChanges": [{"kind": "create", "uri": "file:///repo/new.py"}]}
    with pytest.raises(LanguageServerError, match="create"):
        extension.apply_workspace_edit(edit)


def test_edits_apply_from_the_end(tmp_path: Path) -> None:
    """Test that two edits in one file do not corrupt each other."""
    path = tmp_path / "edits.txt"
    path.write_text("abcdef\n", encoding="utf-8")
    edits = [
        {
            "range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 1}},
            "newText": "X",
        },
        {
            "range": {"start": {"line": 0, "character": 3}, "end": {"line": 0, "character": 4}},
            "newText": "Y",
        },
    ]
    assert extension.apply_text_edits(path, edits) == 2
    assert path.read_text(encoding="utf-8") == "XbcYef\n"


@pytest.mark.parametrize(
    ("uri", "expected"),
    [
        ("file:///repo/other.py", "/repo/other.py"),
        ("file:///C:/code/app.py", "C:/code/app.py"),
        ("file://server/share/app.py", "//server/share/app.py"),
        ("https://example.com/app.py", "https://example.com/app.py"),
        ("file:///repo/a%20b.py", "/repo/a b.py"),
    ],
)
def test_uri_paths_are_readable(uri: str, expected: str) -> None:
    """Test that a file URI becomes a path, on Windows and on POSIX."""
    assert extension._uri_path(uri) == expected


def test_hover_shapes_are_all_readable() -> None:
    """Test the hover formatting for the shapes a server may use."""
    assert extension.format_hover(None) == "No hover information."
    assert extension.format_hover("plain") == "plain"
    assert extension.format_hover({"kind": "plaintext", "value": "value"}) == "value"
    assert extension.format_hover({"contents": "nested"}) == "nested"
    assert extension.format_hover([{"value": "one"}, {"value": "two"}]) == "one\n\ntwo"
