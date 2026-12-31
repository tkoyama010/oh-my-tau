"""A small MCP client: JSON-RPC 2.0 over stdio or over streamable HTTP.

Only what a tool call needs: ``initialize``, ``tools/list`` and ``tools/call``.
A server that asks the client for something is answered with "method not
found" rather than ignored, so a server that requires a capability this client
does not have fails with a message instead of waiting forever.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any, TypeVar

import httpx

if TYPE_CHECKING:
    from collections.abc import Coroutine, Mapping
    from concurrent.futures import Future

    from oh_my_tau.extensions.mcp.config import ServerConfig

JSONRPC_VERSION = "2.0"
PROTOCOL_VERSION = "2025-06-18"
CLIENT_NAME = "oh-my-tau"
INITIALIZE_TIMEOUT_SECONDS = 20.0
REQUEST_TIMEOUT_SECONDS = 60.0
SHUTDOWN_TIMEOUT_SECONDS = 5.0
STDERR_TAIL_LINES = 20
METHOD_NOT_FOUND = -32601
SSE_CONTENT_TYPE = "text/event-stream"

_Result = TypeVar("_Result")


class McpError(RuntimeError):
    """A server refused a request, or the connection cannot carry one."""


def format_tool_result(result: object) -> tuple[str, bool]:
    """Return the text of a ``tools/call`` result and whether the server failed it."""
    if not isinstance(result, dict):
        return json.dumps(result, ensure_ascii=False), False
    blocks = result.get("content")
    parts: list[str] = []
    if isinstance(blocks, list):
        for block in blocks:
            if not isinstance(block, dict):
                continue
            text = block.get("text")
            if block.get("type") == "text" and isinstance(text, str):
                parts.append(text)
            else:
                parts.append(json.dumps(block, ensure_ascii=False))
    if not parts:
        parts.append(json.dumps(result, ensure_ascii=False))
    return "\n".join(parts), bool(result.get("isError"))


def _unwrap(reply: object, method: str) -> object:
    """Return the result of a JSON-RPC reply, or raise what the server reported."""
    if not isinstance(reply, dict):
        raise McpError(f"{method} returned a reply that is not an object")
    error = reply.get("error")
    if isinstance(error, dict):
        message = error.get("message", "no message")
        raise McpError(f"{method} failed: {error.get('code')} {message}")
    if "result" not in reply:
        raise McpError(f"{method} returned no result")
    return reply["result"]


def decode_http_body(response: httpx.Response) -> object:
    """Return the JSON-RPC reply in an HTTP response, reading SSE when it is used."""
    if SSE_CONTENT_TYPE in response.headers.get("content-type", ""):
        reply: object = None
        for line in response.text.splitlines():
            if not line.startswith("data:"):
                continue
            try:
                reply = json.loads(line.removeprefix("data:").strip())
            except ValueError:
                continue
        if reply is None:
            raise McpError("the server sent an event stream with no JSON-RPC reply")
        return reply
    try:
        return response.json()
    except ValueError as error:
        raise McpError(f"the server sent a body that is not JSON ({error})") from error


class McpClient:
    """One connection to one MCP server, on a private event loop.

    The connection runs on its own loop in its own thread because of when Tau
    lets an extension register a tool: ``setup()`` is called synchronously,
    while Tau's own loop is already running, and the tool list is composed
    once, right after the extensions load. So the handshake has to be callable
    without a running loop -- ``connect``, ``tools`` and ``close`` block --
    while ``call_tool`` awaits the same connection from the session's loop.

    ``connect`` performs the handshake; ``close`` always leaves nothing
    running, whatever state the connection is in.
    """

    def __init__(self, config: ServerConfig, *, timeout: float = REQUEST_TIMEOUT_SECONDS) -> None:
        """Remember the server and start with no connection."""
        self._config = config
        self._timeout = timeout
        self._next_id = 0
        self._process: asyncio.subprocess.Process | None = None
        self._http: httpx.AsyncClient | None = None
        self._session_id: str | None = None
        self._stderr: list[str] = []
        self._stderr_task: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        # ponytail: one request at a time per server, so a stdio pipe cannot
        # interleave replies; demultiplex by id if throughput ever matters.
        self._lock = asyncio.Lock()

    @property
    def alive(self) -> bool:
        """Return whether the connection is still usable."""
        if self._http is not None:
            return True
        return self._process is not None and self._process.returncode is None

    def connect(self) -> None:
        """Connect and perform the MCP handshake, blocking for the answer."""
        self._run(self._connect())

    def tools(self) -> list[dict[str, object]]:
        """Return the tools the server offers, blocking for the answer."""
        return self._run(self._list_tools())

    async def call_tool(self, name: str, arguments: Mapping[str, object]) -> tuple[str, bool]:
        """Call one tool and return its text and whether the server failed it."""
        return await asyncio.wrap_future(self._submit(self._call_tool(name, arguments)))

    def close(self) -> None:
        """Stop the process, the HTTP client and the private loop; safe to repeat."""
        loop, thread = self._loop, self._thread
        self._loop, self._thread = None, None
        if loop is None:
            return
        try:
            with contextlib.suppress(FutureTimeoutError, RuntimeError):
                # A loop that died with its connection is already gone; nothing to stop.
                asyncio.run_coroutine_threadsafe(self._shutdown(), loop).result(
                    SHUTDOWN_TIMEOUT_SECONDS * 2,
                )
        finally:
            loop.call_soon_threadsafe(loop.stop)
            if thread is not None:
                thread.join(SHUTDOWN_TIMEOUT_SECONDS)
            if not loop.is_running():
                loop.close()

    # -- the private loop --------------------------------------------------

    def _submit(self, coroutine: Coroutine[Any, Any, Any]) -> Future[Any]:
        """Hand a coroutine to this client's loop, starting the loop if needed."""
        if self._loop is None:
            self._loop = asyncio.new_event_loop()
            self._thread = threading.Thread(
                target=self._loop.run_forever,
                name="mcp-client",
                daemon=True,
            )
            self._thread.start()
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop)

    def _run(self, coroutine: Coroutine[Any, Any, _Result]) -> _Result:
        """Run a coroutine on the private loop and block until it returns."""
        budget = self._timeout + SHUTDOWN_TIMEOUT_SECONDS
        try:
            return self._submit(coroutine).result(budget)
        except FutureTimeoutError as error:
            raise McpError(f"the server did not answer within {budget:.0f}s") from error

    # -- the protocol ------------------------------------------------------

    async def _connect(self) -> None:
        """Connect and perform the MCP handshake."""
        if self._config.command:
            await self._start_stdio()
        else:
            self._start_http()
        await self._request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": CLIENT_NAME, "version": _version()},
            },
            timeout=min(INITIALIZE_TIMEOUT_SECONDS, self._timeout),
        )
        await self._notify("notifications/initialized", {})

    async def _list_tools(self) -> list[dict[str, object]]:
        """Return the tools the server offers."""
        result = await self._request("tools/list", {})
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(tools, list):
            return []
        return [tool for tool in tools if isinstance(tool, dict)]

    async def _call_tool(self, name: str, arguments: Mapping[str, object]) -> tuple[str, bool]:
        """Call one tool and return its text and whether the server failed it."""
        result = await self._request("tools/call", {"name": name, "arguments": dict(arguments)})
        return format_tool_result(result)

    async def _shutdown(self) -> None:
        """Stop the process or the HTTP client; safe to call more than once."""
        process, self._process = self._process, None
        if process is not None and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), SHUTDOWN_TIMEOUT_SECONDS)
            except TimeoutError:
                process.kill()
                await process.wait()
        if self._stderr_task is not None:
            self._stderr_task.cancel()
            self._stderr_task = None
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    # -- transport ---------------------------------------------------------

    async def _start_stdio(self) -> None:
        environment = dict(os.environ)
        environment.update(self._config.env)
        try:
            self._process = await asyncio.create_subprocess_exec(
                self._config.command,
                *self._config.args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=environment,
            )
        except OSError as error:
            raise McpError(f"could not start `{self._config.command}`: {error}") from error
        self._stderr_task = asyncio.create_task(self._drain_stderr())

    def _start_http(self) -> None:
        self._http = httpx.AsyncClient(timeout=self._timeout, follow_redirects=True)

    async def _drain_stderr(self) -> None:
        """Keep the tail of the server's stderr, so a failure can quote it."""
        process = self._process
        if process is None or process.stderr is None:
            return
        while True:
            line = await process.stderr.readline()
            if not line:
                return
            self._stderr.append(line.decode("utf-8", "replace").rstrip())
            del self._stderr[:-STDERR_TAIL_LINES]

    def _stderr_tail(self) -> str:
        """Return what the server last wrote to stderr, for a failure message."""
        return "\n".join(self._stderr[-STDERR_TAIL_LINES:])

    async def _request(
        self,
        method: str,
        params: Mapping[str, object],
        *,
        timeout: float | None = None,
    ) -> object:
        """Send a request and return its result."""
        async with self._lock:
            self._next_id += 1
            request_id = self._next_id
            message = {
                "jsonrpc": JSONRPC_VERSION,
                "id": request_id,
                "method": method,
                "params": dict(params),
            }
            if self._http is not None:
                return await self._http_exchange(message, method, timeout)
            return await self._stdio_exchange(message, request_id, method, timeout)

    async def _notify(self, method: str, params: Mapping[str, object]) -> None:
        """Send a notification, which has no reply."""
        async with self._lock:
            message = {"jsonrpc": JSONRPC_VERSION, "method": method, "params": dict(params)}
            if self._http is not None:
                await self._http_post(message, self._timeout)
            else:
                await self._write_line(message)

    async def _stdio_exchange(
        self,
        message: Mapping[str, object],
        request_id: int,
        method: str,
        timeout: float | None,
    ) -> object:
        await self._write_line(message)
        budget = self._timeout if timeout is None else timeout
        try:
            while True:
                reply = await asyncio.wait_for(self._read_message(), budget)
                if reply.get("id") == request_id:
                    return _unwrap(reply, method)
        except TimeoutError as error:
            raise McpError(f"{method} timed out after {budget:.0f}s") from error

    async def _write_line(self, message: Mapping[str, object]) -> None:
        process = self._process
        if process is None or process.stdin is None:
            raise McpError("the server is not running")
        line = json.dumps(message, ensure_ascii=False) + "\n"
        try:
            process.stdin.write(line.encode("utf-8"))
            await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError, RuntimeError) as error:
            raise McpError(f"the server stopped reading requests: {error}") from error

    async def _read_message(self) -> dict[str, object]:
        """Read the next JSON-RPC message from the server's stdout."""
        process = self._process
        if process is None or process.stdout is None:
            raise McpError("the server is not running")
        while True:
            line = await process.stdout.readline()
            if not line:
                tail = self._stderr_tail()
                detail = f"\n{tail}" if tail else ""
                raise McpError(f"the server closed the connection{detail}")
            try:
                message = json.loads(line)
            except ValueError:
                # A server may log to stdout; only JSON-RPC is a message.
                continue
            if not isinstance(message, dict):
                continue
            if "id" in message and "method" in message:
                await self._answer_method_not_found(message["id"])
                continue
            if "id" in message:
                return message

    async def _answer_method_not_found(self, request_id: object) -> None:
        await self._write_line(
            {
                "jsonrpc": JSONRPC_VERSION,
                "id": request_id,
                "error": {"code": METHOD_NOT_FOUND, "message": "this client serves no requests"},
            },
        )

    async def _http_post(
        self,
        message: Mapping[str, object],
        timeout: float | None,
    ) -> httpx.Response:
        client = self._http
        if client is None:
            raise McpError("the server is not reachable")
        headers = {
            "accept": "application/json, text/event-stream",
            "content-type": "application/json",
            **self._config.headers,
        }
        if self._session_id is not None:
            headers["mcp-session-id"] = self._session_id
        try:
            response = await client.post(
                self._config.url,
                json=dict(message),
                headers=headers,
                timeout=self._timeout if timeout is None else timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise McpError(f"{self._config.url} is not answering: {error}") from error
        session_id = response.headers.get("mcp-session-id")
        if session_id:
            self._session_id = session_id
        return response

    async def _http_exchange(
        self,
        message: Mapping[str, object],
        method: str,
        timeout: float | None,
    ) -> object:
        response = await self._http_post(message, timeout)
        return _unwrap(decode_http_body(response), method)


def _version() -> str:
    """Return this distribution's version, or a placeholder outside an install."""
    try:
        return version("oh-my-tau")
    except PackageNotFoundError:
        return "unknown"
