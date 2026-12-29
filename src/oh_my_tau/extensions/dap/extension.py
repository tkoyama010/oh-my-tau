"""Debugger tools over DAP: launch, breakpoints, stepping, stack and evaluate.

One adapter per session, started by ``debug_launch`` and terminated by
``debug_terminate``, by the next launch, or by the session ending. Every tool
that talks to a broken or hung adapter stops it before reporting the failure,
so an adapter is never left running behind an error.

The adapter command is a table keyed by language, overridable per language with
``OMT_DAP_ADAPTER_<LANGUAGE>``, for the adapters this distribution cannot guess
the path of.
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, cast

from tau_agent.messages import TextContent
from tau_agent.tools import AgentTool, AgentToolResult, ToolExecutor

from .client import DebugAdapter, DebugAdapterError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from tau_agent.tools import ToolCancellationToken, ToolUpdateCallback
    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI, ExtensionContext

ADAPTER_COMMANDS: dict[str, tuple[str, ...]] = {
    "python": ("python", "-m", "debugpy.adapter"),
    "go": ("dlv", "dap"),
    "rust": ("lldb-dap",),
    "c": ("lldb-dap",),
    "cpp": ("lldb-dap",),
}
ADAPTER_ENV_PREFIX = "OMT_DAP_ADAPTER_"
STEP_COMMANDS = {"next": "next", "step_in": "stepIn", "step_out": "stepOut"}
MAX_FRAMES = 20

# The running debug session, and the directory it was started from. One process
# hosts one session.
_session: DebugSession | None = None
_session_cwd: Path | None = None


class DebugSession:
    """A running adapter and what this extension has told it."""

    def __init__(self, adapter: DebugAdapter, root: Path) -> None:
        """Bind the adapter and the workspace root."""
        self.adapter = adapter
        self.root = root
        self.breakpoints: dict[str, list[int]] = {}
        self.thread_id: int | None = None


def session_root() -> Path:
    """Return the workspace root, falling back to the process directory."""
    return _session_cwd or Path.cwd()


def active_session() -> DebugSession | None:
    """Return the running debug session, if there is one."""
    return _session


def adapter_command(language: str) -> tuple[str, ...]:
    """Return the adapter command for a language, or explain what is missing."""
    key = language.strip().lower()
    override = os.environ.get(f"{ADAPTER_ENV_PREFIX}{key.upper().replace('-', '_')}")
    if override and override.strip():
        return tuple(shlex.split(override))
    command = ADAPTER_COMMANDS.get(key)
    if command is None:
        known = ", ".join(sorted(ADAPTER_COMMANDS))
        msg = f"no debug adapter is known for {language!r}; known languages: {known}"
        raise DebugAdapterError(msg)
    return command


async def terminate() -> None:
    """Stop the adapter, if one is running."""
    global _session
    session, _session = _session, None
    if session is not None:
        await session.adapter.close()


def _error(message: str) -> AgentToolResult:
    """Return a failed tool result the model can act on."""
    return AgentToolResult(content=[TextContent(text=f"Error: {message}")], is_error=True)


async def _fail(error: Exception) -> AgentToolResult:
    """Stop the session and report why."""
    await terminate()
    return _error(f"{error} The debug session was stopped.")


def _require_session() -> DebugSession:
    """Return the running session, or explain that there is none."""
    if _session is None:
        msg = "no debug session is running; call debug_launch first"
        raise DebugAdapterError(msg)
    return _session


def _thread_id(session: DebugSession) -> int:
    """Return the thread the debugger stopped in."""
    if session.thread_id is None:
        msg = "the debugger has not stopped in a thread yet"
        raise DebugAdapterError(msg)
    return session.thread_id


async def set_breakpoints(
    session: DebugSession,
    path: str,
    lines: Sequence[int],
) -> tuple[int, int]:
    """Set the breakpoints of one file and return how many were verified."""
    wanted = sorted({*session.breakpoints.get(path, []), *lines})
    session.breakpoints[path] = wanted
    body = await session.adapter.request(
        "setBreakpoints",
        {
            "source": {"path": path},
            "breakpoints": [{"line": line} for line in wanted],
            "lines": wanted,
        },
    )
    placed = body.get("breakpoints")
    verified = (
        sum(1 for item in placed if isinstance(item, dict) and item.get("verified"))
        if isinstance(placed, list)
        else 0
    )
    return len(wanted), verified


async def top_frame(session: DebugSession) -> str | None:
    """Return the location of the innermost stack frame, if there is one."""
    body = await session.adapter.request(
        "stackTrace",
        {"threadId": _thread_id(session), "startFrame": 0, "levels": 1},
    )
    frames = body.get("stackFrames")
    if not isinstance(frames, list) or not frames:
        return None
    return _format_frame(frames[0])


def _frame_id(frame: object) -> str:
    """Return the frame id a later evaluate call can use."""
    return f"(frameId={frame.get('id')})" if isinstance(frame, dict) else "(no frame id)"


def _format_frame(frame: object) -> str:
    """Render one stack frame."""
    if not isinstance(frame, dict):
        return "(unreadable frame)"
    source = frame.get("source")
    path = source.get("path") if isinstance(source, dict) else None
    line = frame.get("line")
    name = frame.get("name") or "?"
    where = f"{path}:{line}" if path else "?"
    return f"{where} in {name}"


async def wait_for_stop(session: DebugSession) -> str:
    """Wait for the program to stop or finish, and describe what happened."""
    event = await session.adapter.wait_for_event(("stopped", "terminated", "exited"))
    if event.get("event") != "stopped":
        return "The program finished."
    body = event.get("body")
    reason = body.get("reason", "unknown") if isinstance(body, dict) else "unknown"
    thread = body.get("threadId") if isinstance(body, dict) else None
    if isinstance(thread, int):
        session.thread_id = thread
    location = await top_frame(session)
    return f"Stopped ({reason}) at {location}." if location else f"Stopped ({reason})."


async def _run_launch(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_launch`` tool."""
    del tool_call_id, signal, on_update
    language = arguments.get("language")
    program = arguments.get("program")
    if not isinstance(language, str) or not language.strip():
        return _error("'language' must be a non-empty string.")
    if not isinstance(program, str) or not program.strip():
        return _error("'program' must be a non-empty string.")
    raw_args = arguments.get("args", [])
    program_args = (
        [item for item in raw_args if isinstance(item, str)] if isinstance(raw_args, list) else []
    )
    try:
        breakpoints = _breakpoint_arguments(arguments.get("breakpoints", []))
        command = adapter_command(language)
    except DebugAdapterError as error:
        return _error(str(error))

    await terminate()
    root = session_root()
    adapter = DebugAdapter(command, root)
    try:
        await adapter.start()
        await adapter.request(
            "launch",
            {
                "program": program.strip(),
                "args": program_args,
                "cwd": str(root),
                "noDebug": False,
            },
        )
        await adapter.wait_for_event(("initialized",))
    except (DebugAdapterError, OSError) as error:
        await adapter.close()
        return _error(f"{error} No debug session was started.")

    session = DebugSession(adapter, root)
    global _session  # noqa: PLW0603 - one process hosts one session
    _session = session
    try:
        placed = 0
        for path, line in breakpoints:
            total, _verified = await set_breakpoints(session, path, [line])
            placed = total
        await adapter.request("configurationDone", {})
        report = await wait_for_stop(session)
    except (DebugAdapterError, OSError) as error:
        return await _fail(error)
    note = f" {placed} breakpoint(s) set." if breakpoints else ""
    return AgentToolResult(content=[TextContent(text=f"{report}{note}")])


def _breakpoint_arguments(raw: object) -> list[tuple[str, int]]:
    """Return the ``(path, line)`` pairs of a launch request."""
    if not isinstance(raw, list):
        msg = "'breakpoints' must be a list of {path, line} objects"
        raise DebugAdapterError(msg)
    pairs: list[tuple[str, int]] = []
    for item in raw:
        if not isinstance(item, dict):
            msg = "each breakpoint must be an object with 'path' and 'line'"
            raise DebugAdapterError(msg)
        path, line = item.get("path"), item.get("line")
        if not isinstance(path, str) or not path.strip():
            msg = "each breakpoint needs a non-empty string 'path'"
            raise DebugAdapterError(msg)
        if isinstance(line, bool) or not isinstance(line, (int, float, str)):
            msg = "each breakpoint needs a 1-based integer 'line'"
            raise DebugAdapterError(msg)
        try:
            number = int(line)
        except ValueError as error:
            msg = "each breakpoint needs a 1-based integer 'line'"
            raise DebugAdapterError(msg) from error
        if number < 1:
            msg = f"'line' is 1-based, so {number} is not a line"
            raise DebugAdapterError(msg)
        pairs.append((path.strip(), number))
    return pairs


async def _run_breakpoint(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_breakpoint`` tool."""
    del tool_call_id, signal, on_update
    try:
        session = _require_session()
        pairs = _breakpoint_arguments([arguments])
    except DebugAdapterError as error:
        return _error(str(error))
    path, line = pairs[0]
    try:
        total, verified = await set_breakpoints(session, path, [line])
    except (DebugAdapterError, OSError) as error:
        return await _fail(error)
    return AgentToolResult(
        content=[TextContent(text=f"{path} now has {total} breakpoint(s), {verified} verified.")],
    )


async def _run_continue(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_continue`` tool."""
    del tool_call_id, arguments, signal, on_update
    try:
        session = _require_session()
        await session.adapter.request("continue", {"threadId": _thread_id(session)})
        report = await wait_for_stop(session)
    except (DebugAdapterError, OSError) as error:
        return await _fail(error)
    return AgentToolResult(content=[TextContent(text=report)])


async def _run_step(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_step`` tool."""
    del tool_call_id, signal, on_update
    kind = arguments.get("kind")
    if not isinstance(kind, str) or kind not in STEP_COMMANDS:
        return _error(f"'kind' must be one of: {', '.join(STEP_COMMANDS)}")
    try:
        session = _require_session()
        await session.adapter.request(STEP_COMMANDS[kind], {"threadId": _thread_id(session)})
        report = await wait_for_stop(session)
    except (DebugAdapterError, OSError) as error:
        return await _fail(error)
    return AgentToolResult(content=[TextContent(text=report)])


async def _run_stack(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_stack`` tool."""
    del tool_call_id, arguments, signal, on_update
    try:
        session = _require_session()
        body = await session.adapter.request(
            "stackTrace",
            {"threadId": _thread_id(session), "startFrame": 0, "levels": MAX_FRAMES},
        )
    except (DebugAdapterError, OSError) as error:
        return await _fail(error)
    frames = body.get("stackFrames")
    if not isinstance(frames, list) or not frames:
        return AgentToolResult(content=[TextContent(text="The stack is empty.")])
    lines = [
        f"#{index} {_format_frame(frame)} {_frame_id(frame)}" for index, frame in enumerate(frames)
    ]
    return AgentToolResult(content=[TextContent(text="\n".join(lines))])


async def _run_evaluate(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_evaluate`` tool."""
    del tool_call_id, signal, on_update
    expression = arguments.get("expression")
    if not isinstance(expression, str) or not expression.strip():
        return _error("'expression' must be a non-empty string.")
    request: dict[str, JSONValue] = {"expression": expression.strip(), "context": "repl"}
    frame_id = arguments.get("frame_id")
    if isinstance(frame_id, int) and not isinstance(frame_id, bool):
        request["frameId"] = frame_id
    try:
        session = _require_session()
        body = await session.adapter.request("evaluate", request)
    except (DebugAdapterError, OSError) as error:
        return await _fail(error)
    value = body.get("result", "(no value)")
    kind = body.get("type")
    suffix = f" ({kind})" if isinstance(kind, str) and kind else ""
    return AgentToolResult(content=[TextContent(text=f"{expression.strip()} = {value}{suffix}")])


async def _run_terminate(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``debug_terminate`` tool."""
    del tool_call_id, arguments, signal, on_update
    if _session is None:
        return AgentToolResult(content=[TextContent(text="No debug session was running.")])
    await terminate()
    return AgentToolResult(content=[TextContent(text="The debug session was stopped.")])


def _tool(
    *,
    name: str,
    description: str,
    snippet: str,
    execute_fn: ToolExecutor,
    parameters: Mapping[str, JSONValue],
) -> AgentTool:
    """Build one debugger tool."""
    return AgentTool(
        name=name,
        label=name.removeprefix("debug_"),
        description=description,
        parameters=parameters,
        execute_fn=execute_fn,
        prompt_snippet=snippet,
        prompt_guidelines=(
            (
                "Use the debug_* tools when reading the code is not enough: they run the program "
                "under an adapter and report what actually happened."
            ),
        ),
    )


def _launch_parameters() -> dict[str, JSONValue]:
    """Return the schema of ``debug_launch``."""
    return {
        "type": "object",
        "properties": {
            "language": {
                "type": "string",
                "minLength": 1,
                "description": f"Debug adapter language: {', '.join(sorted(ADAPTER_COMMANDS))}.",
            },
            "program": {
                "type": "string",
                "minLength": 1,
                "description": "Path to the program to debug.",
            },
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Command-line arguments for the program.",
            },
            "breakpoints": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "minLength": 1},
                        "line": {"type": "integer", "minimum": 1},
                    },
                    "required": ["path", "line"],
                    "additionalProperties": False,
                },
                "description": "Breakpoints to set before the program starts.",
            },
        },
        "required": ["language", "program"],
        "additionalProperties": False,
    }


def _location_parameters() -> dict[str, JSONValue]:
    """Return the schema shared by the tools that need a breakpoint."""
    return {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "minLength": 1,
                "description": "Path to the file.",
            },
            "line": {
                "type": "integer",
                "minimum": 1,
                "description": "Line number, counting from 1.",
            },
        },
        "required": ["path", "line"],
        "additionalProperties": False,
    }


def _learn_root(_event: object, context: ExtensionContext) -> None:
    """Learn the session workspace root."""
    global _session_cwd  # noqa: PLW0603 - one process hosts one session
    _session_cwd = context.cwd


async def _stop_session(_event: object, _context: ExtensionContext) -> None:
    """Terminate the adapter with the session."""
    await terminate()


def setup(tau: ExtensionAPI) -> None:
    """Register the debugger tools and their lifecycle hooks."""
    tau.register_tool(
        _tool(
            name="debug_launch",
            description=(
                "Start the debug adapter for a language and run a program under it. Returns "
                "where the program stopped, or that it finished. Any session already running is "
                "stopped first."
            ),
            snippet="Run a program under the debugger",
            execute_fn=_run_launch,
            parameters=_launch_parameters(),
        ),
    )
    tau.register_tool(
        _tool(
            name="debug_breakpoint",
            description=(
                "Add a breakpoint to the running session. Set breakpoints before the program "
                "reaches the line; a breakpoint on a line that has already run does nothing."
            ),
            snippet="Add a breakpoint",
            execute_fn=_run_breakpoint,
            parameters=_location_parameters(),
        ),
    )
    tau.register_tool(
        _tool(
            name="debug_continue",
            description="Resume the program and report the next stop, or that it finished.",
            snippet="Resume until the next stop",
            execute_fn=_run_continue,
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
        ),
    )
    tau.register_tool(
        _tool(
            name="debug_step",
            description="Step the stopped thread and report the next stop.",
            snippet="Step one line or one call",
            execute_fn=_run_step,
            parameters={
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": cast("JSONValue", sorted(STEP_COMMANDS)),
                        "description": "next steps over, step_in steps into, step_out steps out.",
                    },
                },
                "required": ["kind"],
                "additionalProperties": False,
            },
        ),
    )
    tau.register_tool(
        _tool(
            name="debug_stack",
            description="List the stack frames of the stopped thread, with their frame ids.",
            snippet="Show the call stack",
            execute_fn=_run_stack,
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
        ),
    )
    tau.register_tool(
        _tool(
            name="debug_evaluate",
            description=(
                "Evaluate an expression in the stopped frame. Pass a frameId from debug_stack "
                "to evaluate in that frame rather than the innermost one."
            ),
            snippet="Evaluate an expression in the debuggee",
            execute_fn=_run_evaluate,
            parameters={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "minLength": 1,
                        "description": "The expression to evaluate.",
                    },
                    "frame_id": {
                        "type": "integer",
                        "description": "A frameId from debug_stack.",
                    },
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
        ),
    )
    tau.register_tool(
        _tool(
            name="debug_terminate",
            description="Stop the debug adapter and end the session.",
            snippet="Stop debugging",
            execute_fn=_run_terminate,
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
        ),
    )
    tau.on("session_start", _learn_root)
    tau.on("session_shutdown", _stop_session)


__all__ = ["active_session", "setup"]
