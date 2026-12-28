"""Tests for the bundled plan mode extension."""

from __future__ import annotations

from typing import Any

import pytest

from oh_my_tau.extensions.plan_mode import extension


class FakeSession:
    """The read-only session context a command handler can reach."""

    def __init__(self, session_id: str) -> None:
        """Remember the session id."""
        self.session_id = session_id


class FakeAPI:
    """Captures what an extension registers and what it disables."""

    def __init__(self, session_id: str = "session-1") -> None:
        """Start with nothing registered and no tool disabled."""
        self.commands: list[tuple[str, Any, str]] = []
        self.sections: list[tuple[str | None, str]] = []
        self.disabled: list[tuple[str, ...]] = []
        self.context = FakeSession(session_id)

    def register_command(
        self,
        name: str,
        handler: Any,
        *,
        description: str = "",
        usage: str | None = None,
    ) -> None:
        """Record one registered slash command."""
        del usage
        self.commands.append((name, handler, description))

    def add_prompt_section(self, title: str | None, body: str) -> None:
        """Record one prompt section."""
        self.sections.append((title, body))

    def set_disabled_tools(self, names: Any) -> None:
        """Record one disabled tool set."""
        self.disabled.append(tuple(names))


class FakeContext:
    """A command context that reaches the fake API."""

    def __init__(self, api: FakeAPI) -> None:
        """Bind the fake API."""
        self.api = api


@pytest.fixture(autouse=True)
def _clear_sessions() -> None:
    """Keep the module-level session state out of the next test."""
    extension._planning.clear()


def handler_for(api: FakeAPI) -> Any:
    """Run setup and return the /plan handler."""
    extension.setup(api)
    return api.commands[0][1]


def test_setup_registers_the_plan_command_and_section() -> None:
    """Test that setup registers /plan and one prompt section."""
    api = FakeAPI()
    extension.setup(api)
    assert [name for name, _handler, _description in api.commands] == ["plan"]
    assert [title for title, _body in api.sections] == [extension.PLAN_SECTION_TITLE]
    assert "Plan mode is on exactly when" in api.sections[0][1]


def test_plan_disables_the_write_tools() -> None:
    """Test that /plan hides write and edit."""
    api = FakeAPI()
    report = handler_for(api)("", FakeContext(api))
    assert api.disabled == [extension.WRITE_TOOLS]
    assert "on" in report


def test_plan_off_restores_the_write_tools() -> None:
    """Test that /plan off clears the disabled set."""
    api = FakeAPI()
    handler = handler_for(api)
    context = FakeContext(api)
    handler("on", context)
    report = handler("off", context)
    assert api.disabled == [extension.WRITE_TOOLS, ()]
    assert "off" in report


def test_status_follows_the_mode() -> None:
    """Test that /plan status reports the current mode without changing it."""
    api = FakeAPI()
    handler = handler_for(api)
    context = FakeContext(api)
    assert "off" in handler("status", context)
    handler("on", context)
    assert "on" in handler("status", context)
    assert api.disabled == [extension.WRITE_TOOLS]


def test_an_unknown_argument_is_usage_only() -> None:
    """Test that an unknown argument changes nothing."""
    api = FakeAPI()
    assert handler_for(api)("tomorrow", FakeContext(api)) == extension.USAGE
    assert api.disabled == []


def test_sessions_do_not_share_the_mode() -> None:
    """Test that plan mode in one session leaves another session alone."""
    first = FakeAPI("session-1")
    handler = handler_for(first)
    handler("on", FakeContext(first))

    second = FakeAPI("session-2")
    assert "off" in handler("status", FakeContext(second))
