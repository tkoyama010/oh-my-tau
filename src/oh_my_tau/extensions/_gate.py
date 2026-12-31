"""Shared registry for tools one bundled extension wants another to gate.

Tau's extension loader imports each ``extension.py`` under a synthetic module
name, so two extensions cannot share state through their own module globals: an
import of one from the other resolves to a second copy of that module. This
module is imported through the real package path by both, so its registry is
the single instance they both see.

The approval gate reads it; an extension whose tools change the world registers
them here with a factory that turns a call into an approval key.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from tau_agent.types import JSONValue

KeyFactory = Callable[[Mapping[str, JSONValue]], str | None]

_gated: dict[str, KeyFactory] = {}


def register_gated_tool(tool_name: str, key: KeyFactory) -> None:
    """Put ``tool_name`` behind the approval gate, keyed by ``key``.

    >>> register_gated_tool("demo_write", lambda arguments: "demo")
    >>> gated_key("demo_write", {})
    'demo'
    >>> gated_key("read", {}) is None
    True
    """
    _gated[tool_name] = key


def is_gated_tool(tool_name: str) -> bool:
    """Return whether another extension put ``tool_name`` behind the gate."""
    return tool_name in _gated


def gated_key(tool_name: str, arguments: Mapping[str, JSONValue]) -> str | None:
    """Return the approval key for a registered tool, or ``None`` if it is not one."""
    factory = _gated.get(tool_name)
    return None if factory is None else factory(arguments)


def reset_gated_tools() -> None:
    """Forget every registration; the registry is process-global, so tests reset it."""
    _gated.clear()
