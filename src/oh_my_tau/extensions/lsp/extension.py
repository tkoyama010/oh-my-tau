"""LSP-backed tools: hover, definition, references and rename.

Reading code by text search is the weakest part of an agent that can otherwise
edit and run it. These tools ask the language server the editor would ask: one
server per language, started on first use, kept for the session, and shut down
with it.

When no server is installed the tool says which commands it looked for, so the
failure is a next step rather than a hang. Positions are 1-based, the way a
model counts lines, and are converted to LSP's 0-based UTF-16 positions here.

``lsp_rename`` applies the server's ``WorkspaceEdit`` to the files it names and
reports what changed. A server that asks for file creation, renames or deletion
is refused, because that is a decision for the user, not a side effect of a
tool call.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import unquote, urlparse

from tau_agent.messages import TextContent
from tau_agent.tools import AgentTool, AgentToolResult, ToolExecutor

from .client import LanguageServer, LanguageServerError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from tau_agent.tools import ToolCancellationToken, ToolUpdateCallback
    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI, ExtensionContext

SERVER_CANDIDATES: dict[str, tuple[tuple[str, ...], ...]] = {
    ".py": (("pyright-langserver", "--stdio"), ("pylsp",), ("basedpyright-langserver", "--stdio")),
    ".pyi": (("pyright-langserver", "--stdio"), ("pylsp",)),
    ".ts": (("typescript-language-server", "--stdio"),),
    ".tsx": (("typescript-language-server", "--stdio"),),
    ".js": (("typescript-language-server", "--stdio"),),
    ".jsx": (("typescript-language-server", "--stdio"),),
    ".mjs": (("typescript-language-server", "--stdio"),),
    ".rs": (("rust-analyzer",),),
    ".go": (("gopls",),),
    ".c": (("clangd",),),
    ".h": (("clangd",),),
    ".cc": (("clangd",),),
    ".cpp": (("clangd",),),
    ".hpp": (("clangd",),),
}
MAX_RESULT_ITEMS = 20
_MAX_BMP_CODE_POINT = 0xFFFF
# A Windows file URI is `/C:/...`, so the drive letter sits at this offset.
_DRIVE_LETTER_OFFSET = 2

# Servers by the binary that started them, plus the session directory. One
# process hosts one session.
_servers: dict[str, LanguageServer] = {}
_session_cwd: Path | None = None


def active_servers() -> dict[str, LanguageServer]:
    """Return the servers running for this session."""
    return dict(_servers)


def session_root() -> Path:
    """Return the workspace root, falling back to the process directory."""
    return _session_cwd or Path.cwd()


def server_command(path: Path) -> tuple[str, ...]:
    """Return the command for a file's language, or explain what is missing."""
    candidates = SERVER_CANDIDATES.get(path.suffix, ())
    for candidate in candidates:
        if shutil.which(candidate[0]) is not None:
            return candidate
    if not candidates:
        msg = f"no language server is known for {path.suffix or 'this file type'}"
        raise LanguageServerError(msg)
    known = ", ".join(candidate[0] for candidate in candidates)
    msg = (
        f"no language server for {path.suffix} is installed; install one of: {known}. "
        "The tool has nothing to ask until then."
    )
    raise LanguageServerError(msg)


async def server_for(path: Path) -> LanguageServer:
    """Return the running server for a file's language, starting it if needed."""
    command = server_command(path)
    key = command[0]
    server = _servers.get(key)
    if server is not None and server.running:
        return server
    started = LanguageServer(command, session_root())
    await started.start()
    _servers[key] = started
    return started


async def close_servers() -> None:
    """Shut down every server this session started."""
    servers = list(_servers.values())
    _servers.clear()
    for server in servers:
        await server.close()


def _int_argument(arguments: Mapping[str, JSONValue], name: str) -> int:
    """Return a 1-based integer argument."""
    value = arguments.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        msg = f"'{name}' must be a 1-based position, not {value!r}"
        raise LanguageServerError(msg)
    try:
        number = int(value)
    except ValueError as error:
        msg = f"'{name}' must be a 1-based position, not {value!r}"
        raise LanguageServerError(msg) from error
    if number < 1:
        msg = f"'{name}' is 1-based, so {number} is not a position"
        raise LanguageServerError(msg)
    return number


async def _prepare(arguments: Mapping[str, JSONValue]) -> tuple[LanguageServer, dict[str, Any]]:
    """Open the file and build the ``textDocument``/``position`` parameters."""
    raw_path = arguments.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        msg = "'path' must be a non-empty string"
        raise LanguageServerError(msg)
    path = Path(raw_path.strip())
    if not await asyncio.to_thread(path.is_file):
        msg = f"no file to read at {path}"
        raise LanguageServerError(msg)
    position = {
        "line": _int_argument(arguments, "line") - 1,
        "character": _int_argument(arguments, "character") - 1,
    }
    server = await server_for(path)
    uri = await server.open_document(path)
    return server, {"textDocument": {"uri": uri}, "position": position}


def _uri_path(uri: str) -> str:
    """Return a readable path for a ``file://`` URI.

    A Windows file URI is ``file:///C:/dir/file`` and a share is
    ``file://server/share/file``; neither is a POSIX path, so both are put back
    into the shape the platform expects.
    """
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return uri
    path = unquote(parsed.path)
    if parsed.netloc:
        return f"//{parsed.netloc}{path}"
    if (
        len(path) > _DRIVE_LETTER_OFFSET
        and path.startswith("/")
        and path[_DRIVE_LETTER_OFFSET] == ":"
    ):
        return path[1:]
    return path


def format_hover(result: object) -> str:
    """Return hover text from any of the shapes a server may answer with."""
    if result is None:
        return "No hover information."
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        if "contents" in result:
            return format_hover(result["contents"])
        value = result.get("value")
        return value if isinstance(value, str) else json.dumps(result)
    if isinstance(result, list):
        parts = [format_hover(item) for item in result]
        return "\n\n".join(part for part in parts if part)
    return str(result)


def format_locations(result: object) -> str:
    """Return ``path:line:column`` lines for locations, 1-based."""
    if result is None:
        return "No results."
    items = result if isinstance(result, list) else [result]
    lines: list[str] = []
    for item in items[:MAX_RESULT_ITEMS]:
        if not isinstance(item, dict):
            continue
        target = item.get("targetUri") or item.get("uri")
        span = item.get("targetSelectionRange") or item.get("targetRange") or item.get("range")
        if not isinstance(target, str) or not isinstance(span, dict):
            continue
        start = span.get("start", {})
        line = int(start.get("line", 0)) + 1
        column = int(start.get("character", 0)) + 1
        lines.append(f"{_uri_path(target)}:{line}:{column}")
    if not lines:
        return "No results."
    if len(items) > MAX_RESULT_ITEMS:
        lines.append(f"[{len(items) - MAX_RESULT_ITEMS} more result(s) not shown]")
    return "\n".join(lines)


def _offset(text: str, position: Mapping[str, Any]) -> int:
    """Return the string offset of a 0-based LSP position, counting UTF-16 units."""
    lines = text.splitlines(keepends=True)
    line = int(position.get("line", 0))
    if line >= len(lines):
        return len(text)
    start = sum(len(item) for item in lines[:line])
    character = int(position.get("character", 0))
    units = 0
    index = 0
    current = lines[line]
    while index < len(current) and units < character:
        units += 2 if ord(current[index]) > _MAX_BMP_CODE_POINT else 1
        index += 1
    return start + index


def apply_text_edits(path: Path, edits: Sequence[Mapping[str, Any]]) -> int:
    """Apply LSP text edits to one file, from the end so offsets stay valid."""
    text = path.read_text(encoding="utf-8")
    spans = [
        (
            _offset(text, cast("Mapping[str, Any]", edit["range"]["start"])),
            _offset(text, cast("Mapping[str, Any]", edit["range"]["end"])),
            str(edit.get("newText", "")),
        )
        for edit in edits
    ]
    for start, end, replacement in sorted(spans, key=lambda span: span[0], reverse=True):
        text = text[:start] + replacement + text[end:]
    path.write_text(text, encoding="utf-8")
    return len(spans)


def _workspace_changes(edit: object) -> dict[str, list[Mapping[str, Any]]]:
    """Return the ``uri`` to text-edits mapping of a ``WorkspaceEdit``."""
    if not isinstance(edit, dict):
        msg = "the server sent a rename result that is not an object"
        raise LanguageServerError(msg)
    changes: dict[str, list[Mapping[str, Any]]] = {}
    raw_changes = edit.get("changes")
    if isinstance(raw_changes, dict):
        for uri, edits in raw_changes.items():
            if isinstance(edits, list):
                changes[str(uri)] = edits
    raw_documents = edit.get("documentChanges")
    for document in raw_documents if isinstance(raw_documents, list) else []:
        if not isinstance(document, dict):
            continue
        if "kind" in document:
            msg = (
                f"the server asked to {document.get('kind')} files, which this tool does not "
                "do; apply that change by hand"
            )
            raise LanguageServerError(msg)
        target = document.get("textDocument")
        edits = document.get("edits")
        if isinstance(target, dict) and isinstance(edits, list):
            changes[str(target.get("uri"))] = edits
    return changes


def apply_workspace_edit(edit: object) -> list[str]:
    """Apply a server's ``WorkspaceEdit`` and return the files that changed."""
    changed: list[str] = []
    for uri, edits in _workspace_changes(edit).items():
        path = Path(_uri_path(uri))
        if not path.is_file():
            msg = f"the server named a file that is not there: {path}"
            raise LanguageServerError(msg)
        if apply_text_edits(path, edits):
            changed.append(str(path))
    return changed


def _error(message: str) -> AgentToolResult:
    """Return a failed tool result the model can act on."""
    return AgentToolResult(content=[TextContent(text=f"Error: {message}")], is_error=True)


async def _run(
    method: str,
    arguments: Mapping[str, JSONValue],
    extra: Mapping[str, Any],
) -> object:
    """Run one position-based request."""
    server, params = await _prepare(arguments)
    return await server.request(method, {**params, **extra})


async def _run_hover(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``lsp_hover`` tool."""
    del tool_call_id, signal, on_update
    try:
        result = await _run("textDocument/hover", arguments, {})
    except (LanguageServerError, OSError, UnicodeDecodeError) as error:
        return _error(str(error))
    return AgentToolResult(content=[TextContent(text=format_hover(result))])


async def _run_definition(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``lsp_definition`` tool."""
    del tool_call_id, signal, on_update
    try:
        result = await _run("textDocument/definition", arguments, {})
    except (LanguageServerError, OSError, UnicodeDecodeError) as error:
        return _error(str(error))
    return AgentToolResult(content=[TextContent(text=format_locations(result))])


async def _run_references(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``lsp_references`` tool."""
    del tool_call_id, signal, on_update
    include = arguments.get("include_declaration", True)
    try:
        result = await _run(
            "textDocument/references",
            arguments,
            {"context": {"includeDeclaration": bool(include)}},
        )
    except (LanguageServerError, OSError, UnicodeDecodeError) as error:
        return _error(str(error))
    return AgentToolResult(content=[TextContent(text=format_locations(result))])


async def _run_rename(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``lsp_rename`` tool."""
    del tool_call_id, signal, on_update
    new_name = arguments.get("new_name")
    if not isinstance(new_name, str) or not new_name.strip():
        return _error("'new_name' must be a non-empty string.")
    try:
        edit = await _run("textDocument/rename", arguments, {"newName": new_name.strip()})
        changed = apply_workspace_edit(edit)
    except (LanguageServerError, OSError, UnicodeDecodeError) as error:
        return _error(str(error))
    if not changed:
        return AgentToolResult(content=[TextContent(text="The server returned no changes.")])
    return AgentToolResult(
        content=[
            TextContent(
                text=f"Renamed to {new_name.strip()} in {len(changed)} file(s):\n"
                + "\n".join(f"  {path}" for path in changed),
            ),
        ],
        details=cast("JSONValue", {"files": changed}),
    )


def _parameters(extra: Mapping[str, JSONValue] | None = None) -> dict[str, JSONValue]:
    """Return the ``path``/``line``/``character`` schema, plus any extra fields."""
    properties: dict[str, JSONValue] = {
        "path": {
            "type": "string",
            "minLength": 1,
            "description": "Path to the file to ask about.",
        },
        "line": {
            "type": "integer",
            "minimum": 1,
            "description": "Line number, counting from 1.",
        },
        "character": {
            "type": "integer",
            "minimum": 1,
            "description": "Column number, counting from 1.",
        },
    }
    required: list[JSONValue] = ["path", "line", "character"]
    for key, schema in (extra or {}).items():
        properties[key] = schema
        required.append(key)
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def _position_tool(
    *,
    name: str,
    description: str,
    snippet: str,
    execute_fn: ToolExecutor,
    extra: Mapping[str, JSONValue] | None = None,
) -> AgentTool:
    """Build one position-based LSP tool."""
    return AgentTool(
        name=name,
        label=name.removeprefix("lsp_"),
        description=description,
        parameters=_parameters(extra),
        execute_fn=execute_fn,
        prompt_snippet=snippet,
        prompt_guidelines=(
            (
                "Use the lsp_* tools to read code the way an editor does; they answer from the "
                "language server and say so when no server is installed."
            ),
        ),
    )


def _learn_root(_event: object, context: ExtensionContext) -> None:
    """Learn the session workspace root."""
    global _session_cwd  # noqa: PLW0603 - one process hosts one session
    _session_cwd = context.cwd


async def _stop_servers(_event: object, _context: ExtensionContext) -> None:
    """Shut the language servers down with the session."""
    await close_servers()


def setup(tau: ExtensionAPI) -> None:
    """Register the LSP tools and their lifecycle hooks."""
    tau.register_tool(
        _position_tool(
            name="lsp_hover",
            description=(
                "Ask the language server what the symbol at a position is: its type, signature "
                "and documentation."
            ),
            snippet="Ask the language server about a symbol",
            execute_fn=_run_hover,
        ),
    )
    tau.register_tool(
        _position_tool(
            name="lsp_definition",
            description="Ask the language server where the symbol at a position is defined.",
            snippet="Jump to where a symbol is defined",
            execute_fn=_run_definition,
        ),
    )
    tau.register_tool(
        _position_tool(
            name="lsp_references",
            description="Ask the language server where the symbol at a position is used.",
            snippet="Find every use of a symbol",
            execute_fn=_run_references,
            extra={
                "include_declaration": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include the declaration itself (default: true).",
                },
            },
        ),
    )
    tau.register_tool(
        _position_tool(
            name="lsp_rename",
            description=(
                "Rename the symbol at a position across the project, using the language server's "
                "own rename, and apply the files it changes."
            ),
            snippet="Rename a symbol across the project",
            execute_fn=_run_rename,
            extra={
                "new_name": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The new name for the symbol.",
                },
            },
        ),
    )
    tau.on("session_start", _learn_root)
    tau.on("session_shutdown", _stop_servers)
