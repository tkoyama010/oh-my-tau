"""The ``mcp`` extension: tools from external Model Context Protocol servers.

Servers are declared in ``<Tau home>/mcp.json`` and ``<project>/.tau/mcp.json``,
the project file overriding the user file by server name:

```json
{
  "servers": {
    "github": { "command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"] },
    "design": { "url": "https://mcp.example.com/mcp", "headers": { "Authorization": "Bearer ..." } }
  }
}
```

Each server's own tool list becomes agent tools named ``mcp_<server>_<tool>``,
with the server's JSON schema as the tool's parameters. The prefix is not
decoration: Tau merges an extension tool over a built-in of the same name, so a
server that offers a tool called ``bash`` would otherwise replace the built-in
one.

The servers are connected while the extensions load, not from a later session
hook. Tau composes the tool list once, right after that, and never recomposes
it, so a tool registered from a lifecycle hook would never reach the model.

Tool calls are execute-level, so every one of them goes through the approval
gate as the key ``mcp:<server>``. ``/mcp`` reports each server, its transport,
whether it is connected, and the tools it contributed. ``OMT_MCP=off`` turns
the extension off for one run.
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from tau_agent.messages import TextContent
from tau_agent.tools import AgentTool, AgentToolResult
from tau_coding.paths import TauPaths

from oh_my_tau.extensions._gate import KeyFactory, register_gated_tool
from oh_my_tau.extensions.mcp.client import McpClient, McpError
from oh_my_tau.extensions.mcp.config import ServerConfig, config_paths, load_servers, tool_schema

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from tau_agent.tools import ToolCancellationToken, ToolExecutor, ToolUpdateCallback
    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI, ExtensionCommandContext, ExtensionContext

DISABLE_ENV = "OMT_MCP"
TIMEOUT_ENV = "OMT_MCP_TIMEOUT"
DEFAULT_TIMEOUT_SECONDS = 60.0
TOOL_PREFIX = "mcp"
MAX_NAME_LENGTH = 40
UNNAMED = "unnamed"

# One entry per session; a process can host several sessions.
# ``DEFAULT_SESSION`` holds the servers connected during setup, before the
# session that owns them has an id.
_sessions: dict[str, Session] = {}
_api: ExtensionAPI | None = None
DEFAULT_SESSION = "default"


def slug(value: str) -> str:
    """Return ``value`` as a tool-name fragment.

    >>> slug("GitHub Search")
    'github_search'
    >>> slug("srv/../weird  name")
    'srv_weird_name'
    >>> slug("")
    'unnamed'
    """
    fragment = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
    if not fragment:
        return UNNAMED
    return fragment[:MAX_NAME_LENGTH].strip("_") or UNNAMED


def tool_name(server: str, tool: str) -> str:
    """Return the agent tool name for one of a server's tools.

    >>> tool_name("github", "search")
    'mcp_github_search'
    >>> tool_name("design tools", "export/svg")
    'mcp_design_tools_export_svg'
    """
    return f"{TOOL_PREFIX}_{slug(server)}_{slug(tool)}"


@dataclass
class ServerState:
    """What one session knows about one server."""

    config: ServerConfig
    client: McpClient | None = None
    tools: dict[str, str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    @property
    def connected(self) -> bool:
        """Return whether the session has a working connection to the server."""
        return self.client is not None and self.client.alive


@dataclass
class Session:
    """The servers one session is talking to."""

    servers: dict[str, ServerState] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    registered: set[str] = field(default_factory=set)


def load_session(home: Path, cwd: Path) -> Session:
    """Return a session whose servers come from the user and project config files."""
    configs, problems = load_servers(config_paths(home, cwd))
    return Session(
        servers={name: ServerState(config) for name, config in configs.items()},
        problems=problems,
    )


def _executor(state: ServerState, remote_name: str) -> ToolExecutor:
    """Return the executor that calls one remote tool."""

    async def execute(
        tool_call_id: str,
        arguments: Mapping[str, JSONValue],
        signal: ToolCancellationToken | None = None,
        on_update: ToolUpdateCallback | None = None,
    ) -> AgentToolResult:
        del tool_call_id, signal, on_update
        client = state.client
        if client is None or not client.alive:
            return AgentToolResult(
                content=[
                    TextContent(
                        text=(
                            f"Error: the `{state.config.name}` MCP server is not connected "
                            f"({state.config.origin})."
                        ),
                    ),
                ],
                is_error=True,
            )
        try:
            text, failed = await client.call_tool(remote_name, arguments)
        except McpError as error:
            return AgentToolResult(
                content=[TextContent(text=f"Error: {error}")],
                is_error=True,
            )
        return AgentToolResult(content=[TextContent(text=text)], is_error=failed)

    return execute


def _approval_key(server: str) -> KeyFactory:
    """Return the key factory that puts one server's tools behind the gate."""

    def key(_arguments: Mapping[str, JSONValue]) -> str | None:
        return f"{TOOL_PREFIX}:{server}"

    return key


def register_tools(
    tau: ExtensionAPI,
    session: Session,
    state: ServerState,
    tools: Sequence[Mapping[str, object]],
) -> None:
    """Register one server's tools with the session, skipping names already taken."""
    for tool in tools:
        remote_name = tool.get("name")
        if not isinstance(remote_name, str) or not remote_name.strip():
            state.problems.append("a tool arrived without a name")
            continue
        name = tool_name(state.config.name, remote_name)
        if name in session.registered:
            state.problems.append(
                f"`{remote_name}` would register as `{name}`, which another tool already uses",
            )
            continue
        description = tool.get("description")
        state.tools[remote_name] = name
        session.registered.add(name)
        register_gated_tool(name, _approval_key(state.config.name))
        tau.register_tool(
            AgentTool(
                name=name,
                label=f"{state.config.name}: {remote_name}",
                description=(
                    description if isinstance(description, str) and description.strip() else name
                ),
                parameters=dict(tool_schema(tool)),
                execute_fn=_executor(state, remote_name),
                prompt_snippet=f"Call `{remote_name}` on the {state.config.name} MCP server.",
            ),
        )


def timeout_from_environment() -> float:
    """Return the per-request timeout, so a slow server can be given more room."""
    raw = os.environ.get(TIMEOUT_ENV, "")
    try:
        return float(raw) if raw else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def connect(tau: ExtensionAPI, session: Session) -> None:
    """Connect to every declared server and register the tools each one offers."""
    for name, state in session.servers.items():
        if state.client is not None:
            # A second session_start for the same session, such as a resume,
            # must not replace a live connection with a second one.
            continue
        client = McpClient(state.config, timeout=timeout_from_environment())
        try:
            client.connect()
            tools = client.tools()
        except McpError as error:
            client.close()
            state.problems.append(f"{state.config.origin}: {error}")
            tau.notify(f"mcp: {name}: {error}", "warning")
            continue
        state.client = client
        register_tools(tau, session, state, tools)


async def disconnect(session: Session) -> None:
    """Close every connection this session opened."""
    for state in session.servers.values():
        client, state.client = state.client, None
        if client is not None:
            # Closing joins the client's own loop, so keep it off this one.
            await asyncio.to_thread(client.close)


def _on_session_start(_event: object, context: ExtensionContext) -> None:
    """Hand the connections setup opened to the session that owns them."""
    session = _sessions.pop(DEFAULT_SESSION, None) or Session()
    _sessions.setdefault(context.session_id or DEFAULT_SESSION, session)
    _note_a_different_project_directory(session, context)


def _note_a_different_project_directory(session: Session, context: ExtensionContext) -> None:
    """Report a project config the setup pass could not have read.

    Servers are connected before the session exists, so the project file comes
    from the directory Tau was started in. A session that runs somewhere else
    would need its own file, which is too late to register tools from.
    """
    project = config_paths(context.paths.home, context.cwd)[1]
    if context.cwd != Path.cwd() and project.exists():
        session.problems.append(
            f"{project} was not read: MCP servers are connected before the session "
            f"working directory is known",
        )


async def _on_session_shutdown(_event: object, context: ExtensionContext) -> None:
    """Close every connection this session opened."""
    session = _sessions.pop(context.session_id or DEFAULT_SESSION, None)
    if session is not None:
        await disconnect(session)


def _session_for_id(session_id: str | None) -> Session | None:
    """Return the session's state, wherever setup or the hooks filed it."""
    return _sessions.get(session_id or DEFAULT_SESSION) or _sessions.get(DEFAULT_SESSION)


def _handle_mcp(_args: str, context: ExtensionCommandContext) -> str:
    """Report every declared server, its transport, its state and its tools."""
    session = _session_for_id(context.api.context.session_id)
    if session is None or not session.servers:
        home, project = config_paths(context.api.context.paths.home, context.api.context.cwd)
        return f"No MCP servers are declared. Add them to {home} or {project}."
    lines = []
    for name, state in session.servers.items():
        status = "connected" if state.connected else "not connected"
        lines.append(f"{name} ({state.config.transport}, {status}): {state.config.origin}")
        for remote_name, name_registered in sorted(state.tools.items()):
            lines.append(f"  {remote_name} -> {name_registered}")
        lines.extend(f"  ! {problem}" for problem in state.problems)
    lines.extend(f"! {problem}" for problem in session.problems)
    return "\n".join(lines)


def setup(tau: ExtensionAPI) -> None:
    """Register ``/mcp``, connect every declared server, and register its tools.

    The connection belongs here rather than in a session hook: Tau composes the
    tool list once, right after the extensions load, so a tool registered later
    never reaches the model.
    """
    global _api  # noqa: PLW0603
    if os.environ.get(DISABLE_ENV) == "off":
        return
    _api = tau
    tau.register_command(
        "mcp",
        _handle_mcp,
        description="Report the MCP servers this session uses and the tools they gave it.",
    )
    tau.on("session_start", _on_session_start)
    tau.on("session_shutdown", _on_session_shutdown)
    session = load_session(TauPaths().home, Path.cwd())
    _sessions[DEFAULT_SESSION] = session
    connect(tau, session)
