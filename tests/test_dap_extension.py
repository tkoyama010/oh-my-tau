"""Tests for the bundled debugger extension, against a fake adapter.

The fake is a Python script that speaks just enough DAP: the initialize/launch
handshake, breakpoints, the stop events, stepping, stack and evaluate. Nothing
here needs a real debug adapter installed.

An adapter's pipes belong to the event loop that opened them, so each test
drives one loop rather than calling ``asyncio.run`` per request.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING, Any

import pytest

from oh_my_tau.extensions.dap import client, extension

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

FAKE_ADAPTER = r"""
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

seq = 0

def send(payload):
    global seq
    seq += 1
    payload["seq"] = seq
    body = json.dumps(payload).encode()
    sys.stdout.buffer.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
    sys.stdout.buffer.flush()

def respond(request, body=None, success=True):
    send({"type": "response", "request_seq": request["seq"], "success": success,
          "command": request["command"], "body": body or {}})

def event(name, body=None):
    send({"type": "event", "event": name, "body": body or {}})

log = os.environ.get("FAKE_DAP_LOG")
if log:
    with open(log, "a", encoding="utf-8") as stream:
        stream.write("start\n")

hang = os.environ.get("FAKE_DAP_HANG", "")
while True:
    message = read_message()
    if message is None:
        break
    if message.get("type") != "request":
        continue
    command = message["command"]
    if command == "initialize":
        if hang == "initialize":
            continue
        respond(message, {"supportsConfigurationDoneRequest": True})
    elif command == "launch":
        respond(message)
        event("initialized")
    elif command == "setBreakpoints":
        lines = [item["line"] for item in message["arguments"].get("breakpoints", [])]
        respond(message, {"breakpoints": [{"verified": True, "line": line} for line in lines]})
    elif command == "configurationDone":
        respond(message)
        if hang != "stopped":
            event("stopped", {"threadId": 1, "reason": "breakpoint"})
    elif command in ("continue", "next", "stepIn", "stepOut"):
        respond(message, {"allThreadsContinued": True})
        if hang != "stopped":
            event("stopped", {"threadId": 1, "reason": "step"})
    elif command == "stackTrace":
        respond(message, {"stackFrames": [
            {"id": 7, "name": "main", "line": 3, "source": {"path": "/repo/app.py"}},
            {"id": 8, "name": "helper", "line": 9, "source": {"path": "/repo/lib.py"}},
        ]})
    elif command == "evaluate":
        respond(message, {"result": "42", "type": "int"})
    elif command == "disconnect":
        respond(message)
        event("terminated")
        break
    else:
        respond(message)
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
    """Point the extension at a temporary project with a fake adapter."""
    project = tmp_path / "project"
    project.mkdir()
    script = tmp_path / "fake_dap.py"
    script.write_text(FAKE_ADAPTER, encoding="utf-8")
    monkeypatch.setitem(extension.ADAPTER_COMMANDS, "fake", (sys.executable, str(script)))
    monkeypatch.setattr(extension, "_session_cwd", project)


@pytest.fixture
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    """Give each test one event loop and stop its adapter afterwards."""
    running = asyncio.new_event_loop()
    try:
        yield running
    finally:
        running.run_until_complete(extension.terminate())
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


def launch(loop: asyncio.AbstractEventLoop, **extra: object) -> Any:
    """Launch the fake program."""
    return run(loop, "debug_launch", language="fake", program="/repo/app.py", **extra)


def test_setup_registers_the_tools_and_both_hooks() -> None:
    """Test that setup registers the debugger tools and the lifecycle hooks."""
    api = FakeAPI()
    extension.setup(api)
    assert [tool.name for tool in api.tools] == [
        "debug_launch",
        "debug_breakpoint",
        "debug_continue",
        "debug_step",
        "debug_stack",
        "debug_evaluate",
        "debug_terminate",
    ]
    assert sorted(api.hooks) == ["session_shutdown", "session_start"]


def test_launch_stops_where_the_adapter_says(loop: asyncio.AbstractEventLoop) -> None:
    """Test that a launch reports the first stop and its location."""
    result = launch(loop)
    assert not result.is_error
    assert result.text == "Stopped (breakpoint) at /repo/app.py:3 in main."


def test_launch_sets_the_breakpoints_it_was_given(loop: asyncio.AbstractEventLoop) -> None:
    """Test that breakpoints passed to the launch are placed before it runs."""
    result = launch(loop, breakpoints=[{"path": "/repo/app.py", "line": 3}])
    assert "1 breakpoint(s) set." in result.text


def test_breakpoints_accumulate_per_file(loop: asyncio.AbstractEventLoop) -> None:
    """Test that a later breakpoint keeps the earlier ones."""
    launch(loop)
    result = run(loop, "debug_breakpoint", path="/repo/app.py", line=7)
    assert result.text == "/repo/app.py now has 1 breakpoint(s), 1 verified."
    result = run(loop, "debug_breakpoint", path="/repo/app.py", line=9)
    assert "now has 2 breakpoint(s)" in result.text


def test_continue_and_step_report_the_next_stop(loop: asyncio.AbstractEventLoop) -> None:
    """Test that resuming and stepping both come back with a stop."""
    launch(loop)
    assert run(loop, "debug_continue").text.startswith("Stopped (step)")
    assert run(loop, "debug_step", kind="next").text.startswith("Stopped (step)")
    assert run(loop, "debug_step", kind="step_in").text.startswith("Stopped (step)")
    assert run(loop, "debug_step", kind="step_out").text.startswith("Stopped (step)")


def test_stack_lists_frames_with_ids(loop: asyncio.AbstractEventLoop) -> None:
    """Test that the stack lists frames and the ids evaluate can use."""
    launch(loop)
    result = run(loop, "debug_stack")
    assert result.text == (
        "#0 /repo/app.py:3 in main (frameId=7)\n#1 /repo/lib.py:9 in helper (frameId=8)"
    )


def test_evaluate_returns_a_value(loop: asyncio.AbstractEventLoop) -> None:
    """Test that evaluate reports the value and its type."""
    launch(loop)
    result = run(loop, "debug_evaluate", expression="6 * 7", frame_id=7)
    assert result.text == "6 * 7 = 42 (int)"


def test_terminate_stops_the_adapter(loop: asyncio.AbstractEventLoop) -> None:
    """Test that the terminate tool leaves no adapter behind."""
    launch(loop)
    adapter = extension.active_session().adapter
    assert adapter.running
    assert run(loop, "debug_terminate").text == "The debug session was stopped."
    assert extension.active_session() is None
    assert not adapter.running
    assert run(loop, "debug_terminate").text == "No debug session was running."


def test_a_second_launch_stops_the_first_adapter(
    loop: asyncio.AbstractEventLoop,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that launching again does not leak the previous adapter."""
    log = tmp_path / "starts.log"
    monkeypatch.setenv("FAKE_DAP_LOG", str(log))
    launch(loop)
    first = extension.active_session().adapter
    launch(loop)
    assert log.read_text(encoding="utf-8") == "start\nstart\n"
    assert not first.running
    assert extension.active_session().adapter is not first


def test_the_session_end_stops_the_adapter(loop: asyncio.AbstractEventLoop) -> None:
    """Test that the shutdown hook terminates the adapter."""
    launch(loop)
    adapter = extension.active_session().adapter
    loop.run_until_complete(extension.terminate())
    assert extension.active_session() is None
    assert not adapter.running


def test_an_unknown_language_says_what_is_known(loop: asyncio.AbstractEventLoop) -> None:
    """Test that a language without an adapter is refused with the list."""
    result = run(loop, "debug_launch", language="cobol", program="/repo/app.cob")
    assert result.is_error
    assert "no debug adapter is known" in result.text
    assert "python" in result.text


def test_an_adapter_that_cannot_start_is_an_error(
    loop: asyncio.AbstractEventLoop,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that a missing adapter binary is a clear error, not a hang."""
    monkeypatch.setitem(extension.ADAPTER_COMMANDS, "fake", ("definitely-not-installed",))
    result = launch(loop)
    assert result.is_error
    assert "could not start" in result.text
    assert extension.active_session() is None


def test_a_hanging_adapter_is_stopped(
    loop: asyncio.AbstractEventLoop,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that an adapter that never stops is stopped by us instead."""
    monkeypatch.setenv("FAKE_DAP_HANG", "stopped")
    monkeypatch.setattr(client, "DEFAULT_TIMEOUT_SECONDS", 0.5)
    result = launch(loop)
    assert result.is_error
    assert "timed out" in result.text
    assert extension.active_session() is None


def test_an_adapter_that_never_answers_initialize_is_stopped(
    loop: asyncio.AbstractEventLoop,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that a silent adapter does not hold the launch forever."""
    monkeypatch.setenv("FAKE_DAP_HANG", "initialize")
    monkeypatch.setattr(client, "DEFAULT_TIMEOUT_SECONDS", 0.5)
    result = launch(loop)
    assert result.is_error
    assert "timed out" in result.text
    assert extension.active_session() is None


def test_a_failed_request_stops_the_session(loop: asyncio.AbstractEventLoop) -> None:
    """Test that an adapter that dies mid-session does not leak."""
    launch(loop)
    adapter = extension.active_session().adapter
    loop.run_until_complete(adapter._kill())
    result = run(loop, "debug_stack")
    assert result.is_error
    assert extension.active_session() is None


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"language": "fake"},
        {"language": "fake", "program": ""},
        {"language": "fake", "program": "x", "breakpoints": "nope"},
        {"language": "fake", "program": "x", "breakpoints": [{"path": "x"}]},
        {"language": "fake", "program": "x", "breakpoints": [{"path": "x", "line": 0}]},
    ],
)
def test_a_malformed_launch_is_an_error(
    loop: asyncio.AbstractEventLoop,
    arguments: dict[str, object],
) -> None:
    """Test that a launch without a usable language, program or breakpoint is refused."""
    result = run(loop, "debug_launch", **arguments)
    assert result.is_error
    assert result.text.startswith("Error:")


def test_the_tools_need_a_session(loop: asyncio.AbstractEventLoop) -> None:
    """Test that the session tools explain themselves before a launch."""
    for name, arguments in [
        ("debug_breakpoint", {"path": "/repo/app.py", "line": 1}),
        ("debug_continue", {}),
        ("debug_stack", {}),
        ("debug_evaluate", {"expression": "1"}),
    ]:
        result = run(loop, name, **arguments)
        assert result.is_error
        assert "call debug_launch first" in result.text


def test_a_bad_step_kind_is_an_error(loop: asyncio.AbstractEventLoop) -> None:
    """Test that an unknown step kind is refused before the adapter is asked."""
    launch(loop)
    result = run(loop, "debug_step", kind="sideways")
    assert result.is_error
    assert "step_in" in result.text


def test_the_adapter_command_can_be_overridden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that a language's adapter command can come from the environment."""
    monkeypatch.setenv("OMT_DAP_ADAPTER_PYTHON", "custom-adapter --stdio")
    assert extension.adapter_command("python") == ("custom-adapter", "--stdio")
    monkeypatch.delenv("OMT_DAP_ADAPTER_PYTHON")
    assert extension.adapter_command("python") == ("python", "-m", "debugpy.adapter")
    assert extension.adapter_command("RUST") == ("lldb-dap",)
