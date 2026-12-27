"""Rewrite bash commands through ``rtk`` for token savings.

This is a thin delegating extension: every rewrite rule lives in ``rtk``'s Rust
registry, and the only contract here is the exit code of ``rtk rewrite``:

* ``0`` with stdout: a cheaper equivalent was found, use it.
* ``1``: no equivalent, pass the command through.
* ``3`` with stdout: an advisory rewrite, use it.

Anything else, including a missing or too old ``rtk``, leaves the command alone.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
from typing import TYPE_CHECKING

from tau_coding.extensions import ToolCallHookEvent, ToolCallHookResult

if TYPE_CHECKING:
    from tau_coding.extensions import ExtensionAPI, ExtensionContext

REWRITE_TIMEOUT_SECONDS = 2.0
MIN_SUPPORTED_RTK_MINOR = 23

_SEMVER = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def parse_semver(raw: str) -> tuple[int, int, int] | None:
    """Return the first ``X.Y.Z`` found in ``raw``, or ``None``."""
    match = _SEMVER.search(raw)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def rtk_is_supported() -> bool:
    """Return whether ``rtk`` is on PATH and new enough to have ``rewrite``."""
    if shutil.which("rtk") is None:
        return False
    try:
        result = subprocess.run(
            ["rtk", "--version"],
            capture_output=True,
            timeout=REWRITE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode != 0:
        return False
    parsed = parse_semver(result.stdout.decode("utf-8", "replace"))
    if parsed is None:
        return True
    major, minor, _ = parsed
    return not (major == 0 and minor < MIN_SUPPORTED_RTK_MINOR)


async def rewrite_command(command: str) -> str | None:
    """Ask ``rtk`` to rewrite ``command``; ``None`` means leave it alone."""
    try:
        process = await asyncio.create_subprocess_exec(
            "rtk",
            "rewrite",
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:
        return None
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), REWRITE_TIMEOUT_SECONDS)
    except TimeoutError:
        process.kill()
        await process.wait()
        return None
    if process.returncode not in (0, 3):
        return None
    return stdout.decode("utf-8", "replace").strip() or None


def _is_rewritable(event: ToolCallHookEvent) -> str | None:
    """Return the command to rewrite, or ``None`` when there is nothing to do."""
    if event.tool_name != "bash":
        return None
    command = event.arguments.get("command")
    if not isinstance(command, str) or not command.strip():
        return None
    if command.startswith("rtk ") or os.environ.get("RTK_DISABLED") == "1":
        return None
    return command


def setup(tau: ExtensionAPI) -> None:
    """Subscribe the bash rewrite hook, or do nothing without a usable ``rtk``."""

    async def rewrite_bash(
        event: object,
        context: ExtensionContext,
    ) -> ToolCallHookResult | None:
        del context
        if not isinstance(event, ToolCallHookEvent):
            return None
        command = _is_rewritable(event)
        if command is None:
            return None
        rewritten = await rewrite_command(command)
        if rewritten is None or rewritten == command:
            return None
        arguments = dict(event.arguments)
        arguments["command"] = rewritten
        return ToolCallHookResult(arguments=arguments)

    if not rtk_is_supported():
        return
    tau.on("tool_call", rewrite_bash)
