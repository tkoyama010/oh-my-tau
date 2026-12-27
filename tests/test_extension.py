"""Tests for the bundled ``/omt`` extension."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from typing import Any

import pytest

from oh_my_tau.extensions.omt import extension


class Registrar:
    """Records what an extension registers, like Tau's runtime does."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.commands: list[tuple[str, Any, str]] = []

    def register_command(
        self,
        name: str,
        handler: Any,
        *,
        description: str = "",
    ) -> None:
        """Record one registered slash command."""
        self.commands.append((name, handler, description))


def test_setup_registers_the_omt_command() -> None:
    """Test that setup registers the /omt command and nothing else."""
    registrar = Registrar()
    extension.setup(registrar)
    assert [name for name, _handler, _description in registrar.commands] == ["omt"]


def test_registered_handler_returns_a_report() -> None:
    """Test that the registered handler reports both versions."""
    registrar = Registrar()
    extension.setup(registrar)
    _name, handler, description = registrar.commands[0]
    report = handler("", None)
    assert report.startswith("oh-my-tau ")
    assert " on tau " in report
    assert description


def test_missing_distribution_is_reported_as_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a distribution without metadata is reported as unknown."""

    def missing(_distribution: str) -> str:
        raise PackageNotFoundError

    monkeypatch.setattr(extension, "version", missing)
    assert extension._version("oh-my-tau") == "unknown"


@pytest.mark.parametrize("distribution", ["oh-my-tau", "tau"])
def test_installed_distributions_report_a_version(distribution: str) -> None:
    """Test that the installed distributions resolve to a real version."""
    assert extension._version(distribution) != "unknown"
