"""Approval gate: confirm before the tools that change the world.

A ``tool_call`` hook stops ``bash``, ``write`` and ``edit`` until the user says
yes. Read-only tools are never touched.

Another bundled extension can put its own tools behind the same gate through
``oh_my_tau.extensions._gate``; the ``mcp`` extension does, keyed by server, so
a remote tool call is approved the way a shell command is.

An approval can be given once, for the session, or durably. A durable entry is
a ``tool:subject`` key — ``bash:git status``, ``write:src/app.py`` — kept in
``<Tau home>/approvals.json`` and managed with ``/approve``. A session approval
is the same key held in memory for the life of the process, which is what a
plain "yes" buys.

Without an interactive UI the hook fails closed: it blocks the call and says
which key would allow it. ``OMT_APPROVAL_GATE=off`` is the deliberate escape
hatch for a non-interactive run that is already trusted, such as CI.
"""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

from tau_coding.extensions import ToolCallHookEvent, ToolCallHookResult
from tau_coding.paths import TauPaths

from oh_my_tau.extensions._gate import gated_key, is_gated_tool

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI, ExtensionCommandContext, ExtensionContext

ALLOW_FILE_NAME = "approvals.json"
DISABLE_ENV = "OMT_APPROVAL_GATE"
GATED_TOOLS = ("bash", "write", "edit")
SUBJECT_ARGUMENTS = {"bash": "command", "write": "path", "edit": "path"}
USAGE = "Usage: /approve [add|remove <tool>:<subject> | clear]"

# Approvals given for this process only; a restart asks again.
_approved: set[str] = set()


def allow_path() -> Path:
    """Return the durable allow-list path."""
    return TauPaths().home / ALLOW_FILE_NAME


def load_allow_list(path: Path | None = None) -> set[str]:
    """Return the durable allow-list, or an empty set when it cannot be read."""
    target = allow_path() if path is None else path
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    entries = data.get("allow") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return set()
    return {entry.strip() for entry in entries if isinstance(entry, str) and entry.strip()}


def save_allow_list(entries: Iterable[str], path: Path | None = None) -> Path:
    """Write the durable allow-list and return the file it went to."""
    target = allow_path() if path is None else path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps({"allow": sorted(set(entries))}, indent=2) + "\n",
        encoding="utf-8",
    )
    return target


def approval_key(tool_name: str, arguments: Mapping[str, JSONValue]) -> str | None:
    """Return the allow-list key for a gated call, or ``None`` without a subject.

    A tool another extension registered with the shared registry brings its own
    key, because only that extension knows what its call is about.
    """
    argument = SUBJECT_ARGUMENTS.get(tool_name)
    if argument is None:
        return gated_key(tool_name, arguments)
    subject = arguments.get(argument)
    if not isinstance(subject, str) or not subject.strip():
        return None
    return f"{tool_name}:{subject.strip()}"


def _is_gated(event: ToolCallHookEvent) -> bool:
    """Return whether this call needs an approval."""
    if os.environ.get(DISABLE_ENV) == "off":
        return False
    return event.tool_name in GATED_TOOLS or is_gated_tool(event.tool_name)


def _refuse(reason: str) -> ToolCallHookResult:
    """Return the refusal the hook reports."""
    return ToolCallHookResult(block=True, reason=reason)


def _no_key_reason(tool_name: str) -> str:
    """Explain a gated call that gave the gate nothing to key on."""
    subject = SUBJECT_ARGUMENTS.get(tool_name)
    if subject is None:
        return f"{tool_name} was blocked: it gave no approval key."
    return f"{tool_name} was blocked: the call has no `{subject}` to approve."


async def gate(event: object, context: ExtensionContext) -> ToolCallHookResult | None:
    """Ask before a gated tool runs; ``None`` lets the call through."""
    if not isinstance(event, ToolCallHookEvent) or not _is_gated(event):
        return None
    key = approval_key(event.tool_name, event.arguments)
    if key is None:
        return _refuse(_no_key_reason(event.tool_name))
    if key in _approved or key in load_allow_list():
        return None
    if not context.ui.has_ui:
        return _refuse(
            f"{key} was blocked: this run has no interactive UI to confirm it. "
            f"Add it to {allow_path()} or run with {DISABLE_ENV}=off.",
        )
    if await context.ui.confirm("Approve tool call", f"Allow this call?\n\n{key}"):
        _approved.add(key)
        return None
    return _refuse(f"{key} was not approved.")


def _handle_approve(args: str, _context: ExtensionCommandContext) -> str:
    """List, extend or clear the durable allow-list."""
    entries = load_allow_list()
    action, _, subject = args.strip().partition(" ")
    subject = subject.strip()
    if not action:
        if not entries:
            return f"No approved calls yet; they are stored in {allow_path()}."
        return "Approved calls:\n" + "\n".join(f"  {entry}" for entry in sorted(entries))
    if action == "add" and subject:
        entries.add(subject)
        save_allow_list(entries)
        return f"Approved: {subject}"
    if action == "remove" and subject:
        entries.discard(subject)
        save_allow_list(entries)
        return f"Removed: {subject}"
    if action == "clear":
        save_allow_list(set())
        return "Allow-list cleared."
    return USAGE


def setup(tau: ExtensionAPI) -> None:
    """Subscribe the approval hook and register ``/approve``."""
    tau.register_command(
        "approve",
        _handle_approve,
        description="List or change the approval gate's allow-list.",
        usage="[add|remove <tool>:<subject> | clear]",
    )
    tau.on("tool_call", gate)
