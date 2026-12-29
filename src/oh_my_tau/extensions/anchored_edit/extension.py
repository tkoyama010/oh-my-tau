"""``edit_anchored``: edit a file against the content the model expects to find.

The built-in ``edit`` matches text exactly, which makes a stale line number or
a reformatted file the usual way an edit lands in the wrong place. This tool
takes the opposite stance: the model supplies the lines it expects to find, the
tool refuses the edit when they are not there, and it refuses when they are
there more than once. Refusal is an error result with the anchor quoted back,
so the next attempt can be a correct one.

Matching ignores leading and trailing whitespace on every line, so a
re-indented file does not break an edit. The replacement is written verbatim,
except that a replacement whose first line carries no indentation inherits the
indentation of the line it replaces.

The built-in ``edit`` stays registered. Disable it with
``set_disabled_tools({"edit"})`` to make this the only way to edit a file.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, cast

from tau_agent.messages import TextContent
from tau_agent.tools import AgentTool, AgentToolResult

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from tau_agent.tools import ToolCancellationToken, ToolUpdateCallback
    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI

TOOL_NAME = "edit_anchored"


class AnchorError(ValueError):
    """Raised when an anchor does not identify exactly one place to edit."""


def _indent_of(line: str) -> str:
    """Return the leading whitespace of a line."""
    return line[: len(line) - len(line.lstrip())]


def _stripped(lines: Sequence[str]) -> list[str]:
    """Return the lines with surrounding whitespace removed."""
    return [line.strip() for line in lines]


def find_anchor(lines: Sequence[str], anchor: Sequence[str]) -> int:
    """Return the index where ``anchor`` matches ``lines`` exactly once."""
    target = _stripped(anchor)
    if not target or not any(target):
        msg = "the anchor is empty; include the line or lines you expect to find"
        raise AnchorError(msg)
    hits = [
        index
        for index in range(len(lines) - len(target) + 1)
        if _stripped(lines[index : index + len(target)]) == target
    ]
    if not hits:
        msg = f"anchor not found: {target[0]!r} (matching ignores surrounding whitespace)"
        raise AnchorError(msg)
    if len(hits) > 1:
        msg = f"anchor matches {len(hits)} places: {target[0]!r}; include more lines to pin it down"
        raise AnchorError(msg)
    return hits[0]


def apply_anchor(lines: list[str], anchor: str, replacement: str) -> list[str]:
    """Return ``lines`` with one anchored block replaced."""
    anchor_lines = anchor.splitlines()
    replacement_lines = replacement.splitlines()
    index = find_anchor(lines, anchor_lines)
    indent = _indent_of(lines[index])
    if indent and replacement_lines and not replacement_lines[0][:1].isspace():
        replacement_lines = [indent + line if line.strip() else line for line in replacement_lines]
    return [*lines[:index], *replacement_lines, *lines[index + len(anchor_lines) :]]


def _edits(arguments: Mapping[str, JSONValue]) -> list[tuple[str, str]]:
    """Return the ``(anchor, replacement)`` pairs of a call."""
    raw = arguments.get("edits")
    if not isinstance(raw, list) or not raw:
        msg = "`edits` must be a non-empty list of {anchor, replacement} objects"
        raise AnchorError(msg)
    edits: list[tuple[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            msg = "each edit must be an object with `anchor` and `replacement`"
            raise AnchorError(msg)
        anchor, replacement = item.get("anchor"), item.get("replacement")
        if not isinstance(anchor, str) or not anchor.strip():
            msg = "each edit needs a non-empty string `anchor`"
            raise AnchorError(msg)
        if not isinstance(replacement, str):
            msg = "each edit needs a string `replacement`"
            raise AnchorError(msg)
        edits.append((anchor, replacement))
    return edits


def edit_file(path: Path, edits: Sequence[tuple[str, str]]) -> list[int]:
    """Apply every anchored edit in memory and return the lines that changed."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    changed: list[int] = []
    for anchor, replacement in edits:
        changed.append(find_anchor(lines, anchor.splitlines()) + 1)
        lines = apply_anchor(lines, anchor, replacement)
    path.write_text("\n".join(lines) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    return changed


def _error(message: str) -> AgentToolResult:
    """Return a failed tool result the model can act on."""
    return AgentToolResult(content=[TextContent(text=f"Error: {message}")], is_error=True)


async def _run_edit_anchored(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``edit_anchored`` tool."""
    del tool_call_id, signal, on_update
    raw_path = arguments.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return _error("'path' must be a non-empty string.")
    try:
        edits = _edits(arguments)
    except AnchorError as error:
        return _error(str(error))

    path = Path(raw_path.strip())
    try:
        changed = await asyncio.to_thread(edit_file, path, edits)
    except AnchorError as error:
        return _error(f"{path} was not changed: {error}")
    except FileNotFoundError:
        return _error(f"no file to edit at {path}.")
    except (OSError, UnicodeDecodeError) as error:
        return _error(f"{path} was not changed: {error}")

    lines = ", ".join(str(line) for line in changed)
    return AgentToolResult(
        content=[
            TextContent(
                text=(f"Edited {path}: {len(edits)} anchored replacement(s) at line(s) {lines}."),
            ),
        ],
        details=cast("JSONValue", {"path": str(path), "lines": changed}),
    )


def setup(tau: ExtensionAPI) -> None:
    """Register the ``edit_anchored`` tool."""
    tau.register_tool(
        AgentTool(
            name=TOOL_NAME,
            label="anchored edit",
            description=(
                "Edit a file by replacing the lines you expect to find with new content. "
                "Every edits[].anchor must match exactly one place in the file, ignoring "
                "surrounding whitespace; otherwise the edit is refused with the anchor quoted "
                "back and the file is left unchanged. Use this instead of `edit` when you want "
                "a stale or reformatted file to be an error rather than a wrong edit."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "minLength": 1,
                        "description": "Path to the file to edit.",
                    },
                    "edits": {
                        "type": "array",
                        "minItems": 1,
                        "description": "Anchored replacements, applied in order.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "anchor": {
                                    "type": "string",
                                    "minLength": 1,
                                    "description": (
                                        "The line or lines you expect to find. Surrounding "
                                        "whitespace is ignored when matching."
                                    ),
                                },
                                "replacement": {
                                    "type": "string",
                                    "description": (
                                        "The content that takes the anchor's place, written "
                                        "verbatim."
                                    ),
                                },
                            },
                            "required": ["anchor", "replacement"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["path", "edits"],
                "additionalProperties": False,
            },
            execute_fn=_run_edit_anchored,
            prompt_snippet="Replace lines you expect to find, or be refused",
            prompt_guidelines=(
                (
                    "Use edit_anchored when an edit must not land in the wrong place: the "
                    "anchor is checked against the file first, and a mismatch is an error "
                    "rather than a change."
                ),
            ),
        ),
    )
