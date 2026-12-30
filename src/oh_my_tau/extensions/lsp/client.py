"""A small LSP client over stdio.

Enough of the protocol for hover, definition, references and rename: framed
JSON-RPC, one background reader that dispatches responses to their futures,
and a timeout on every request. A request that times out kills the server,
because a server that missed a deadline has state nobody can reason about; the
manager starts a new one on the next call.

Notifications from the server, ``textDocument/publishDiagnostics`` above all,
are read and dropped rather than left in the pipe to fill it up.
"""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import suppress
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 10.0
SHUTDOWN_TIMEOUT_SECONDS = 2.0
MAX_MESSAGE_BYTES = 1 << 22

LANGUAGE_IDS = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "typescriptreact",
    ".js": "javascript",
    ".jsx": "javascriptreact",
    ".mjs": "javascript",
    ".rs": "rust",
    ".go": "go",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
}


class LanguageServerError(RuntimeError):
    """Raised when a language server cannot be reached or answers with an error."""


def language_id(path: Path) -> str:
    """Return the LSP language id for a file, or ``plaintext``."""
    return LANGUAGE_IDS.get(path.suffix, "plaintext")


def file_uri(path: Path) -> str:
    """Return the ``file://`` URI of a path."""
    return path.resolve().as_uri()


def encode_message(payload: Mapping[str, object]) -> bytes:
    """Frame one JSON-RPC message."""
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
                msg = f"the server sent an unusable Content-Length: {value.strip()!r}"
                raise LanguageServerError(msg) from error
    if length is None or length < 0 or length > MAX_MESSAGE_BYTES:
        msg = f"the server sent an unusable Content-Length: {length}"
        raise LanguageServerError(msg)
    message = json.loads((await reader.readexactly(length)).decode("utf-8"))
    if not isinstance(message, dict):
        msg = "the server sent a message that is not an object"
        raise LanguageServerError(msg)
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


class LanguageServer:
    """One language server subprocess and its open documents."""

    def __init__(
        self,
        command: Sequence[str],
        root: Path,
        *,
        timeout: float | None = None,
    ) -> None:
        """Record how to start the server and where its workspace is."""
        self.command = tuple(command)
        self.root = root
        self.timeout = DEFAULT_TIMEOUT_SECONDS if timeout is None else timeout
        self._process: asyncio.subprocess.Process | None = None
        self._reader: asyncio.Task[None] | None = None
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._next_id = 1
        self._documents: dict[str, tuple[int, str]] = {}

    def __repr__(self) -> str:
        """Return a short description of the server."""
        return f"LanguageServer({' '.join(self.command)})"

    @property
    def running(self) -> bool:
        """Return whether the subprocess is still alive."""
        return self._process is not None and self._process.returncode is None

    async def start(self) -> None:
        """Start the subprocess and run the initialize handshake."""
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
            raise LanguageServerError(msg) from error
        self._reader = asyncio.create_task(self._read_responses())
        await self.request(
            "initialize",
            {
                "processId": os.getpid(),
                "rootUri": file_uri(self.root),
                "capabilities": {},
            },
        )
        await self.notify("initialized", {})

    async def _read_responses(self) -> None:
        """Dispatch responses to their futures and drop notifications."""
        stream = self._process.stdout if self._process is not None else None
        try:
            while stream is not None:
                message = await read_message(stream)
                if message is None:
                    break
                request_id = message.get("id")
                if not isinstance(request_id, int):
                    continue
                future = self._pending.pop(request_id, None)
                if future is not None and not future.done():
                    future.set_result(message)
        except (OSError, ValueError, LanguageServerError):
            pass
        finally:
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(LanguageServerError(f"{self.command[0]} stopped"))
            self._pending.clear()

    async def notify(self, method: str, params: object) -> None:
        """Send a notification."""
        process = self._require_process()
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        assert process.stdin is not None  # noqa: S101 - a PIPE was requested above
        process.stdin.write(encode_message(payload))
        await process.stdin.drain()

    async def request(
        self,
        method: str,
        params: object,
        *,
        deadline: float | None = None,
    ) -> object:
        """Send a request and return its result, or raise on an error answer."""
        process = self._require_process()
        request_id = self._next_id
        self._next_id += 1
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        assert process.stdin is not None  # noqa: S101 - a PIPE was requested above
        process.stdin.write(encode_message(payload))
        await process.stdin.drain()
        limit = self.timeout if deadline is None else deadline
        try:
            message = await asyncio.wait_for(future, limit)
        except TimeoutError as error:
            self._pending.pop(request_id, None)
            await self._kill()
            msg = f"{method} timed out after {limit:g}s; the server was stopped"
            raise LanguageServerError(msg) from error
        if "error" in message:
            failure = message["error"]
            detail = failure.get("message") if isinstance(failure, dict) else failure
            msg = f"{method} failed: {detail}"
            raise LanguageServerError(msg)
        return message.get("result")

    async def open_document(self, path: Path) -> str:
        """Send the file to the server, and return its URI."""
        uri = file_uri(path)
        text = await asyncio.to_thread(path.read_text, encoding="utf-8")
        known = self._documents.get(uri)
        if known is None:
            self._documents[uri] = (1, text)
            await self.notify(
                "textDocument/didOpen",
                {
                    "textDocument": {
                        "uri": uri,
                        "languageId": language_id(path),
                        "version": 1,
                        "text": text,
                    },
                },
            )
        elif known[1] != text:
            version = known[0] + 1
            self._documents[uri] = (version, text)
            await self.notify(
                "textDocument/didChange",
                {
                    "textDocument": {"uri": uri, "version": version},
                    "contentChanges": [{"text": text}],
                },
            )
        return uri

    async def close(self) -> None:
        """Ask the server to shut down, then make sure the process is gone.

        The shutdown handshake goes first: cancelling the reader before it
        closes the pipes the handshake needs.
        """
        process, self._process = self._process, None
        if process is None:
            return
        stdin = process.stdin
        if process.returncode is None and stdin is not None and not stdin.is_closing():
            shutdown = {"jsonrpc": "2.0", "id": self._next_id, "method": "shutdown", "params": None}
            leaving = {"jsonrpc": "2.0", "method": "exit", "params": None}
            with suppress(OSError, RuntimeError, TimeoutError):
                stdin.write(encode_message(shutdown) + encode_message(leaving))
                await stdin.drain()
                await asyncio.wait_for(process.wait(), SHUTDOWN_TIMEOUT_SECONDS)
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        with suppress(OSError, RuntimeError):
            await process.wait()
        close_stdin(process)
        await self._stop_reader()

    async def _kill(self) -> None:
        """Stop the subprocess without a handshake."""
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
        reader, self._reader = self._reader, None
        if reader is not None and not reader.done():
            reader.cancel()
            with suppress(asyncio.CancelledError):
                await reader

    def _require_process(self) -> asyncio.subprocess.Process:
        """Return the subprocess, or explain that the server is not running."""
        if self._process is None or self._process.returncode is not None:
            msg = f"{' '.join(self.command)} is not running"
            raise LanguageServerError(msg)
        return self._process
