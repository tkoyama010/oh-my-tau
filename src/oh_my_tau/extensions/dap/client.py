"""A small DAP client over stdio.

DAP shares JSON-RPC's framing with LSP but not its shape: every message carries
a ``seq``, responses point back with ``request_seq``, and most of what a
debugger says arrives as events — ``initialized``, ``stopped``, ``terminated``.
So this client keeps a queue of events beside its table of pending requests.

Every request has a timeout, and the adapter is a child process that has to be
reaped: :meth:`DebugAdapter.close` asks it to disconnect and then makes sure it
is gone, whatever it answered.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 10.0
CLOSE_TIMEOUT_SECONDS = 2.0
MAX_MESSAGE_BYTES = 1 << 22


class DebugAdapterError(RuntimeError):
    """Raised when a debug adapter cannot be reached or refuses a request."""


def encode_message(payload: Mapping[str, object]) -> bytes:
    """Frame one DAP message."""
    body = json.dumps(payload).encode("utf-8")
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


async def read_message(reader: asyncio.StreamReader) -> dict[str, Any] | None:
    """Read one framed message, or ``None`` at the end of the stream."""
    length: int | None = None
    while True:
        line = await reader.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        name, _, value = line.decode("ascii", "replace").partition(":")
        if name.strip().lower() == "content-length":
            try:
                length = int(value.strip())
            except ValueError as error:
                msg = f"the adapter sent an unusable Content-Length: {value.strip()!r}"
                raise DebugAdapterError(msg) from error
    if length is None or length < 0 or length > MAX_MESSAGE_BYTES:
        msg = f"the adapter sent an unusable Content-Length: {length}"
        raise DebugAdapterError(msg)
    message = json.loads((await reader.readexactly(length)).decode("utf-8"))
    if not isinstance(message, dict):
        msg = "the adapter sent a message that is not an object"
        raise DebugAdapterError(msg)
    return message


def close_stdin(process: asyncio.subprocess.Process) -> None:
    """Close the process's write pipe once the process is gone.

    Without this the pipe outlives the process and its transport warns from
    ``__del__`` when the garbage collector reaches it. On Windows that warning
    surfaces as an unraisable exception, which is noise around a clean
    shutdown, and in a test run with ``filterwarnings = ["error"]`` it is a
    failure.
    """
    stdin = process.stdin
    if stdin is not None and not stdin.is_closing():
        with suppress(OSError, RuntimeError):
            stdin.close()


class DebugAdapter:
    """One debug adapter subprocess."""

    def __init__(
        self,
        command: Sequence[str],
        root: Path,
        *,
        timeout: float | None = None,
    ) -> None:
        """Record how to start the adapter and where its workspace is."""
        self.command = tuple(command)
        self.root = root
        self.timeout = DEFAULT_TIMEOUT_SECONDS if timeout is None else timeout
        self._process: asyncio.subprocess.Process | None = None
        self._reader: asyncio.Task[None] | None = None
        self._events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._seq = 1

    def __repr__(self) -> str:
        """Return a short description of the adapter."""
        return f"DebugAdapter({' '.join(self.command)})"

    @property
    def running(self) -> bool:
        """Return whether the subprocess is still alive."""
        return self._process is not None and self._process.returncode is None

    async def start(self) -> None:
        """Start the adapter and run the initialize handshake."""
        try:
            self._process = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd=self.root,
                limit=MAX_MESSAGE_BYTES,
            )
        except OSError as error:
            msg = f"could not start {' '.join(self.command)}: {error}"
            raise DebugAdapterError(msg) from error
        self._reader = asyncio.create_task(self._read_messages())
        await self.request("initialize", {"adapterID": "oh-my-tau", "linesStartAt1": True})

    async def _read_messages(self) -> None:
        """Dispatch responses to their futures and queue events."""
        stream = self._process.stdout if self._process is not None else None
        try:
            while stream is not None:
                message = await read_message(stream)
                if message is None:
                    break
                if message.get("type") == "event":
                    self._events.put_nowait(message)
                    continue
                request_seq = message.get("request_seq")
                if not isinstance(request_seq, int):
                    continue
                future = self._pending.pop(request_seq, None)
                if future is not None and not future.done():
                    future.set_result(message)
        except (OSError, ValueError, DebugAdapterError):
            pass
        finally:
            self._events.put_nowait(None)
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(DebugAdapterError(f"{self.command[0]} stopped"))
            self._pending.clear()

    async def request(
        self,
        command: str,
        arguments: Mapping[str, object] | None = None,
        *,
        deadline: float | None = None,
    ) -> dict[str, Any]:
        """Send a request and return its response body."""
        process = self._require_process()
        request_seq = self._seq
        self._seq += 1
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[request_seq] = future
        payload = {
            "seq": request_seq,
            "type": "request",
            "command": command,
            "arguments": dict(arguments or {}),
        }
        assert process.stdin is not None  # noqa: S101 - a PIPE was requested above
        process.stdin.write(encode_message(payload))
        await process.stdin.drain()
        limit = self.timeout if deadline is None else deadline
        try:
            message = await asyncio.wait_for(future, limit)
        except TimeoutError as error:
            self._pending.pop(request_seq, None)
            await self._kill()
            msg = f"{command} timed out after {limit:g}s; the adapter was stopped"
            raise DebugAdapterError(msg) from error
        if not message.get("success", False):
            detail = message.get("message") or message.get("body") or "no reason given"
            msg = f"{command} failed: {detail}"
            raise DebugAdapterError(msg)
        body = message.get("body")
        return body if isinstance(body, dict) else {}

    async def wait_for_event(
        self,
        names: Sequence[str],
        *,
        deadline: float | None = None,
    ) -> dict[str, Any]:
        """Wait for one of the named events, dropping the others."""
        limit = self.timeout if deadline is None else deadline
        wanted = ", ".join(names)
        try:
            async with asyncio.timeout(limit):
                while True:
                    event = await self._events.get()
                    if event is None:
                        msg = f"the adapter stopped before it sent: {wanted}"
                        raise DebugAdapterError(msg)
                    if event.get("event") in names:
                        return event
        except TimeoutError as error:
            await self._kill()
            msg = f"waiting for {wanted} timed out after {limit:g}s; the adapter was stopped"
            raise DebugAdapterError(msg) from error

    async def close(self) -> None:
        """Ask the adapter to disconnect, then make sure the process is gone."""
        process, self._process = self._process, None
        if process is None:
            return
        stdin = process.stdin
        if process.returncode is None and stdin is not None and not stdin.is_closing():
            payload = {
                "seq": self._seq,
                "type": "request",
                "command": "disconnect",
                "arguments": {"terminateDebuggee": True},
            }
            with suppress(OSError, RuntimeError, TimeoutError):
                stdin.write(encode_message(payload))
                await stdin.drain()
                await asyncio.wait_for(process.wait(), CLOSE_TIMEOUT_SECONDS)
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        with suppress(OSError, RuntimeError):
            await process.wait()
        close_stdin(process)
        await self._stop_reader()

    async def _kill(self) -> None:
        """Stop the adapter without a handshake."""
        process, self._process = self._process, None
        if process is not None and process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            with suppress(OSError, RuntimeError):
                await process.wait()
        if process is not None:
            close_stdin(process)
        await self._stop_reader()

    async def _stop_reader(self) -> None:
        """Cancel the background reader, if it is still running."""
        reader = self._reader
        self._reader = None
        if reader is not None and not reader.done():
            reader.cancel()
            with suppress(asyncio.CancelledError):
                await reader

    def _require_process(self) -> asyncio.subprocess.Process:
        """Return the subprocess, or explain that the adapter is not running."""
        if self._process is None or self._process.returncode is not None:
            msg = f"{' '.join(self.command)} is not running"
            raise DebugAdapterError(msg)
        return self._process
