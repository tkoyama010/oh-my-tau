"""Tests for the bundled rtk extension."""

from __future__ import annotations

import asyncio
import os
import stat
import sys
from typing import TYPE_CHECKING

import pytest
from tau_coding.extensions import ToolCallHookEvent

from oh_my_tau.extensions.rtk import extension

# The fake rtk these tests put on PATH is a POSIX shell script. On Windows the
# extension finds a real rtk.exe, which a shell script cannot stand in for, so
# the stub is what is missing here, not the extension.
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="fake rtk is a shell script")

if TYPE_CHECKING:
    from pathlib import Path


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.hooks: dict[str, object] = {}

    def on(self, event: str, handler: object = None):
        """Register a hook, directly or as a decorator."""
        if handler is None:

            def decorator(function: object) -> object:
                self.hooks[event] = function
                return function

            return decorator
        self.hooks[event] = handler
        return handler


def make_fake_rtk(directory: Path, *, version: str, rewrite_exit: int) -> None:
    """Write an executable `rtk` stub that reports `version` and exits as told."""
    path = directory / "rtk"
    path.write_text(
        f'#!/bin/sh\nif [ "$1" = "--version" ]; then echo "rtk {version}"; exit 0; fi\n'
        f'if [ "$1" = "rewrite" ]; then echo "REWRITTEN"; exit {rewrite_exit}; fi\nexit 1\n',
    )
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def hook_for(monkeypatch: pytest.MonkeyPatch, directory: Path) -> object | None:
    """Run setup() with `directory` first on PATH and return the hook."""
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{os.environ['PATH']}")
    api = FakeAPI()
    extension.setup(api)
    return api.hooks.get("tool_call")


def bash_event(command: str) -> ToolCallHookEvent:
    """Build a bash tool call event."""
    return ToolCallHookEvent(tool_name="bash", arguments={"command": command})


def test_parse_semver() -> None:
    """Test that a version is found in the usual shapes."""
    assert extension.parse_semver("rtk 0.47.0") == (0, 47, 0)
    assert extension.parse_semver("1.2.3-rc4") == (1, 2, 3)
    assert extension.parse_semver("no version here") is None


@pytest.mark.parametrize(
    ("exit_code", "rewritten"),
    [(0, True), (3, True), (1, False), (2, False)],
)
def test_rewrite_depends_on_the_exit_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exit_code: int,
    *,
    rewritten: bool,
) -> None:
    """Test that only exit codes 0 and 3 rewrite the command."""
    make_fake_rtk(tmp_path, version="0.47.0", rewrite_exit=exit_code)
    hook = hook_for(monkeypatch, tmp_path)
    assert hook is not None

    result = asyncio.run(hook(bash_event("rg pattern"), None))
    if rewritten:
        assert result is not None
        assert result.arguments["command"] == "REWRITTEN"
    else:
        assert result is None


def test_other_tools_are_untouched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that only bash calls are considered."""
    make_fake_rtk(tmp_path, version="0.47.0", rewrite_exit=0)
    hook = hook_for(monkeypatch, tmp_path)
    assert hook is not None

    event = ToolCallHookEvent(tool_name="read", arguments={"path": "x"})
    assert asyncio.run(hook(event, None)) is None


@pytest.mark.parametrize("command", ["rtk rg pattern", "   "])
def test_commands_that_are_left_alone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
) -> None:
    """Test that an rtk command and a blank command are passed through."""
    make_fake_rtk(tmp_path, version="0.47.0", rewrite_exit=0)
    hook = hook_for(monkeypatch, tmp_path)
    assert hook is not None

    assert asyncio.run(hook(bash_event(command), None)) is None


def test_the_environment_can_turn_it_off(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that RTK_DISABLED=1 disables the rewrite for a session."""
    make_fake_rtk(tmp_path, version="0.47.0", rewrite_exit=0)
    hook = hook_for(monkeypatch, tmp_path)
    assert hook is not None

    monkeypatch.setenv("RTK_DISABLED", "1")
    assert asyncio.run(hook(bash_event("rg pattern"), None)) is None


def test_an_old_rtk_registers_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a version without `rtk rewrite` leaves the extension off."""
    make_fake_rtk(tmp_path, version="0.22.0", rewrite_exit=0)
    assert hook_for(monkeypatch, tmp_path) is None


def test_a_missing_rtk_registers_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that the extension is a no-op when rtk is not installed."""
    monkeypatch.setenv("PATH", str(tmp_path))
    api = FakeAPI()
    extension.setup(api)
    assert api.hooks == {}
