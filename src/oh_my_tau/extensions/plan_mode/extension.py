"""Plan mode: ``/plan`` hides the write tools until the user leaves the mode.

The mode is enforced by the tool list, not by asking the model to behave:
``set_disabled_tools`` removes ``write`` and ``edit`` from the next run's tools,
and ``/plan off`` restores them.

Tau's extension API can register a prompt section but not remove one, so the
section is registered once at setup and written to describe both states: it
names the mode and the tool set that reveals which state the session is in.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tau_coding.extensions import ExtensionAPI, ExtensionCommandContext

WRITE_TOOLS = ("edit", "write")

PLAN_SECTION_TITLE = "Plan mode"
PLAN_SECTION_BODY = (
    "The `/plan` command toggles plan mode. While plan mode is on, the `edit` "
    "and `write` tools are hidden, so the working tree cannot be changed: "
    "investigate with the read-only tools, then answer with a plan and the "
    "changes it would make, and wait for approval. `/plan off` leaves the mode "
    "and the write tools return. Plan mode is on exactly when `edit` and "
    "`write` are missing from the tool list."
)

USAGE = "Usage: /plan [on|off|status]"

# Plan mode is a property of one session, and one process can host several.
_planning: set[str] = set()


def _session_key(context: ExtensionCommandContext) -> str:
    """Return the key that scopes plan mode to one session."""
    return context.api.context.session_id or "default"


def _set_mode(context: ExtensionCommandContext, *, planning: bool) -> str:
    """Turn plan mode on or off and report the new tool set."""
    key = _session_key(context)
    if planning:
        _planning.add(key)
    else:
        _planning.discard(key)
    context.api.set_disabled_tools(WRITE_TOOLS if planning else ())
    if planning:
        return (
            "Plan mode on: `edit` and `write` are disabled. "
            "Run /plan off to approve the plan and restore them."
        )
    return "Plan mode off: `edit` and `write` are available again."


def _handle_plan(args: str, context: ExtensionCommandContext) -> str:
    """Handle ``/plan``, ``/plan off`` and ``/plan status``."""
    argument = args.strip().lower()
    if argument in {"on", ""}:
        return _set_mode(context, planning=True)
    if argument in {"off", "exit", "done"}:
        return _set_mode(context, planning=False)
    if argument == "status":
        state = "on" if _session_key(context) in _planning else "off"
        return f"Plan mode is {state}."
    return USAGE


def setup(tau: ExtensionAPI) -> None:
    """Register the ``/plan`` command and the plan mode prompt section."""
    tau.register_command(
        "plan",
        _handle_plan,
        description="Toggle plan mode: propose a plan before touching the working tree.",
        usage="[on|off|status]",
    )
    tau.add_prompt_section(PLAN_SECTION_TITLE, PLAN_SECTION_BODY)
