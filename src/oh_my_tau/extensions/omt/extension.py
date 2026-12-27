"""The ``/omt`` slash command: report which distribution is running."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tau_coding.extensions import ExtensionAPI, ExtensionCommandContext


def _version(distribution: str) -> str:
    try:
        return version(distribution)
    except PackageNotFoundError:
        return "unknown"


def _report(_args: str, _context: ExtensionCommandContext) -> str:
    return f"oh-my-tau {_version('oh-my-tau')} on tau {_version('tau')}"


def setup(tau: ExtensionAPI) -> None:
    """Register this extension's commands with the running session."""
    tau.register_command(
        "omt",
        _report,
        description="Show the oh-my-tau and Tau versions.",
    )
