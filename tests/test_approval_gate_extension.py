"""Tests for the bundled approval gate extension."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING, Any

import pytest
from tau_coding.extensions import ToolCallHookEvent

from oh_my_tau.extensions.approval_gate import extension

if TYPE_CHECKING:
    from pathlib import Path


class FakeUI:
    """Stands in for the interactive UI bridge."""

    def __init__(self, *, has_ui: bool = True, answer: bool = True) -> None:
        """Record the answers and whether a UI is attached."""
        self.has_ui = has_ui
        self.answer = answer
        self.prompts: list[str] = []

    async def confirm(self, title: str, message: str, *, timeout: float | None = None) -> bool:
        """Record one prompt and answer with the configured value."""
        del timeout
        self.prompts.append(f"{title}: {message}")
        return self.answer


class FakeContext:
    """A hook context whose UI records prompts."""

    def __init__(self, ui: FakeUI) -> None:
        """Bind the fake UI."""
        self.ui = ui


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.commands: list[tuple[str, Any, str]] = []
        self.hooks: dict[str, Any] = {}

    def register_command(self, name: str, handler: Any, *, description: str = "", usage=None):
        """Record one registered slash command."""
        del usage
        self.commands.append((name, handler, description))

    def on(self, event: str, handler: Any) -> None:
        """Record one event subscription."""
        self.hooks[event] = handler


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the allow-list file and the process approvals out of the next test."""
    monkeypatch.setenv("TAU_HOME", str(tmp_path))
    extension._approved.clear()


def hook_for(api: FakeAPI) -> Any:
    """Run setup and return the tool_call hook."""
    extension.setup(api)
    return api.hooks["tool_call"]


def call(tool_name: str, **arguments: object) -> ToolCallHookEvent:
    """Build a tool call event."""
    return ToolCallHookEvent(tool_name=tool_name, arguments=dict(arguments))


def test_setup_registers_the_command_and_the_hook() -> None:
    """Test that setup registers /approve and one tool_call hook."""
    api = FakeAPI()
    extension.setup(api)
    assert [name for name, _handler, _description in api.commands] == ["approve"]
    assert api.hooks["tool_call"] is extension.gate


def test_read_only_tools_are_never_gated() -> None:
    """Test that a read-only tool passes without a UI to prompt."""
    hook = hook_for(FakeAPI())
    context = FakeContext(FakeUI(has_ui=False))
    assert asyncio.run(hook(call("read", path="x"), context)) is None
    assert context.ui.prompts == []


def test_a_confirmed_call_runs_once() -> None:
    """Test that a confirmed call is not asked again in this session."""
    hook = hook_for(FakeAPI())
    context = FakeContext(FakeUI())
    assert asyncio.run(hook(call("bash", command="git status"), context)) is None
    assert asyncio.run(hook(call("bash", command="git status"), context)) is None
    assert len(context.ui.prompts) == 1
    assert "bash:git status" in context.ui.prompts[0]


def test_a_denied_call_is_blocked() -> None:
    """Test that saying no blocks the call with a reason."""
    hook = hook_for(FakeAPI())
    context = FakeContext(FakeUI(answer=False))
    result = asyncio.run(hook(call("bash", command="rm -rf /"), context))
    assert result is not None
    assert result.block
    assert "not approved" in result.reason


def test_a_non_interactive_run_fails_closed() -> None:
    """Test that no UI blocks the call and names the key that would allow it."""
    hook = hook_for(FakeAPI())
    context = FakeContext(FakeUI(has_ui=False))
    result = asyncio.run(hook(call("write", path="src/app.py"), context))
    assert result is not None
    assert result.block
    assert "write:src/app.py" in result.reason
    assert extension.ALLOW_FILE_NAME in result.reason


def test_a_durable_approval_skips_the_prompt() -> None:
    """Test that an allow-list entry lets a call through without a UI."""
    extension.save_allow_list(["edit:src/app.py"])
    hook = hook_for(FakeAPI())
    context = FakeContext(FakeUI(has_ui=False))
    assert asyncio.run(hook(call("edit", path="src/app.py"), context)) is None
    assert context.ui.prompts == []


@pytest.mark.parametrize("tool_name", ["bash", "write", "edit"])
def test_a_call_without_a_subject_fails_closed(tool_name: str) -> None:
    """Test that a gated call without its subject argument is blocked."""
    hook = hook_for(FakeAPI())
    result = asyncio.run(hook(call(tool_name), FakeContext(FakeUI())))
    assert result is not None
    assert result.block


def test_the_escape_hatch_turns_the_gate_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that OMT_APPROVAL_GATE=off passes everything through."""
    monkeypatch.setenv(extension.DISABLE_ENV, "off")
    hook = hook_for(FakeAPI())
    context = FakeContext(FakeUI(has_ui=False))
    assert asyncio.run(hook(call("bash", command="rm -rf /"), context)) is None
    assert context.ui.prompts == []


def test_the_allow_list_round_trips() -> None:
    """Test that the allow-list survives being written and read."""
    extension.save_allow_list(["bash:git status", "edit:a.py"])
    assert extension.load_allow_list() == {"bash:git status", "edit:a.py"}


@pytest.mark.parametrize("content", ["not json", "[]", '{"allow": [1, "  "]}', ""])
def test_a_broken_allow_list_reads_as_empty(content: str) -> None:
    """Test that an unreadable allow-list fails closed."""
    path = extension.allow_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    assert extension.load_allow_list() == set()


def test_the_command_manages_the_allow_list() -> None:
    """Test that /approve lists, adds, removes and clears entries."""
    api = FakeAPI()
    extension.setup(api)
    handler = api.commands[0][1]
    assert "No approved calls" in handler("", None)
    assert handler("add bash:ls", None) == "Approved: bash:ls"
    assert extension.load_allow_list() == {"bash:ls"}
    assert "bash:ls" in handler("", None)
    assert handler("remove bash:ls", None) == "Removed: bash:ls"
    assert extension.load_allow_list() == set()
    handler("add bash:ls", None)
    assert handler("clear", None) == "Allow-list cleared."
    assert extension.load_allow_list() == set()


@pytest.mark.parametrize("args", ["add", "remove", "wat bash:ls", "add  "])
def test_the_command_rejects_an_unusable_argument(args: str) -> None:
    """Test that a command without an entry reports its usage."""
    api = FakeAPI()
    extension.setup(api)
    assert api.commands[0][1](args, None) == extension.USAGE


def test_the_allow_list_file_is_json() -> None:
    """Test the shape of the durable file the command writes."""
    extension.save_allow_list(["bash:ls"])
    data = json.loads(extension.allow_path().read_text(encoding="utf-8"))
    assert data == {"allow": ["bash:ls"]}
