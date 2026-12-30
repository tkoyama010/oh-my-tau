"""The ``mcp`` extension: tools from external Model Context Protocol servers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from tau_agent.types import JSONValue

HOME_CONFIG_NAME = "mcp.json"
PROJECT_CONFIG_DIR = ".tau"
SERVER_KEYS = frozenset({"servers", "mcpServers"})
STDIO_TRANSPORT = "stdio"
HTTP_TRANSPORT = "http"
KNOWN_KEYS = frozenset({"command", "args", "env", "url", "headers"})


@dataclass(frozen=True, slots=True)
class ServerConfig:
    """One MCP server, as the user declared it.

    >>> ServerConfig(name="github", command="npx", args=("-y", "server")).transport
    'stdio'
    >>> ServerConfig(name="design", url="https://mcp.example.com/mcp").transport
    'http'
    """

    name: str
    command: str = ""
    args: tuple[str, ...] = ()
    env: Mapping[str, str] = field(default_factory=dict)
    url: str = ""
    headers: Mapping[str, str] = field(default_factory=dict)

    @property
    def transport(self) -> str:
        """Return ``stdio`` for a command and ``http`` for a URL."""
        return STDIO_TRANSPORT if self.command else HTTP_TRANSPORT

    @property
    def origin(self) -> str:
        """Return the command line or the URL this server runs from."""
        if self.command:
            return " ".join((self.command, *self.args))
        return self.url


def config_paths(home: Path, cwd: Path) -> tuple[Path, Path]:
    """Return the user config path and the project config path, in that order."""
    return home / HOME_CONFIG_NAME, cwd / PROJECT_CONFIG_DIR / HOME_CONFIG_NAME


def _string_map(value: object) -> dict[str, str] | None:
    """Return a mapping of string to string, or ``None`` when it is not one."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        return None
    pairs = {str(key): item for key, item in value.items() if isinstance(item, str)}
    return pairs if len(pairs) == len(value) else None


def _check_keys(name: str, spec: Mapping[str, object]) -> str | None:
    """Return the problem with an entry's keys, or ``None``."""
    unknown = sorted(str(key) for key in spec if key not in KNOWN_KEYS)
    if unknown:
        return f"{name}: unknown key(s) {', '.join(unknown)}"
    return None


def _check_transport(name: str, spec: Mapping[str, object]) -> str | None:
    """Return the problem with an entry's transport, or ``None``."""
    command, url = spec.get("command"), spec.get("url")
    if isinstance(command, str) and isinstance(url, str):
        return f"{name}: declare either `command` or `url`, not both"
    if not isinstance(command, str) and not isinstance(url, str):
        return f"{name}: needs a `command` to run or a `url` to reach"
    return None


def _check_lists(name: str, spec: Mapping[str, object]) -> str | None:
    """Return the problem with an entry's lists and maps, or ``None``."""
    raw_args = spec.get("args") or []
    if not isinstance(raw_args, list) or not all(isinstance(item, str) for item in raw_args):
        return f"{name}: `args` must be a list of strings"
    for key in ("env", "headers"):
        if _string_map(spec.get(key)) is None:
            return f"{name}: `{key}` must be an object of strings"
    return None


def check_server(name: str, spec: object) -> str | None:
    """Return the first thing wrong with one server entry, or ``None``."""
    if not isinstance(spec, dict):
        return f"{name}: the server entry must be an object"
    for problem in (
        _check_keys(name, spec),
        _check_transport(name, spec),
        _check_lists(name, spec),
    ):
        if problem is not None:
            return problem
    return None


def parse_server(name: str, spec: object) -> tuple[ServerConfig | None, str | None]:
    """Turn one server entry into a config, or explain why it cannot be used."""
    problem = check_server(name, spec)
    if problem is not None:
        return None, problem
    assert isinstance(spec, dict)  # noqa: S101 - check_server proved it
    command, url = spec.get("command"), spec.get("url")
    args = spec.get("args") or []
    return (
        ServerConfig(
            name=name,
            command=command if isinstance(command, str) else "",
            args=tuple(args),
            env=_string_map(spec.get("env")) or {},
            url=url if isinstance(url, str) else "",
            headers=_string_map(spec.get("headers")) or {},
        ),
        None,
    )


def parse_servers(data: object) -> tuple[dict[str, ServerConfig], list[str]]:
    """Return the servers in one config document, and what was wrong with it.

    The document is either an object with a ``servers`` (or ``mcpServers``)
    member, or a bare object of server name to server entry.
    """
    if not isinstance(data, dict):
        return {}, ["the config must be a JSON object"]
    block: object = data
    for key in SERVER_KEYS:
        if key in data:
            block = data[key]
            break
    if not isinstance(block, dict):
        return {}, ["`servers` must be an object of server name to server entry"]

    servers: dict[str, ServerConfig] = {}
    problems: list[str] = []
    for name in sorted(block):
        config, problem = parse_server(str(name), block[name])
        if problem is not None:
            problems.append(problem)
        elif config is not None:
            servers[config.name] = config
    return servers, problems


def load_servers(paths: Sequence[Path]) -> tuple[dict[str, ServerConfig], list[str]]:
    """Load server definitions in order; a later file overrides an earlier one."""
    servers: dict[str, ServerConfig] = {}
    problems: list[str] = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        try:
            data = json.loads(text)
        except ValueError as error:
            problems.append(f"{path}: not valid JSON ({error})")
            continue
        parsed, file_problems = parse_servers(data)
        problems.extend(f"{path}: {problem}" for problem in file_problems)
        servers.update(parsed)
    return servers, problems


def tool_schema(tool: Mapping[str, object]) -> Mapping[str, JSONValue]:
    """Return a tool's input schema, or an empty object schema when it has none.

    >>> tool_schema({"name": "search"})
    {'type': 'object', 'properties': {}}
    """
    schema = tool.get("inputSchema")
    if isinstance(schema, dict) and schema.get("type") == "object":
        return schema
    return {"type": "object", "properties": {}}
