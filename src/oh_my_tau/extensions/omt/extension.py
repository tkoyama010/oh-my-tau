"""The ``/omt`` slash command: report which distribution is running."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version


def _version(distribution: str) -> str:
    try:
        return version(distribution)
    except PackageNotFoundError:
        return "unknown"


def _report(args: str, context: object) -> str:
    return f"oh-my-tau {_version('oh-my-tau')} on tau {_version('tau')}"


def setup(tau: object) -> None:
    """Register this extension's commands with the running session."""
    tau.register_command(
        "omt",
        _report,
        description="Show the oh-my-tau and Tau versions.",
    )
