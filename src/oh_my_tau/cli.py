"""Console entry point: run Tau with this distribution's bundled extensions."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BUNDLED_EXTENSIONS = Path(__file__).parent / "extensions"


def build_argv(
    argv: list[str],
    extension_dir: Path = BUNDLED_EXTENSIONS,
) -> list[str]:
    """Return the Tau command line that loads the bundled extensions.

    >>> build_argv(["--print", "hi"], Path("/nonexistent"))
    ['tau', '--print', 'hi']
    >>> build_argv(["hi"], BUNDLED_EXTENSIONS)[:2]
    ['tau', '--extension']
    """
    if not extension_dir.is_dir():
        return ["tau", *argv]
    return ["tau", "--extension", str(extension_dir), *argv]


def main() -> None:
    """Replace this process with Tau, or explain why that is not possible."""
    argv = build_argv(sys.argv[1:])
    try:
        os.execvp(argv[0], argv)
    except FileNotFoundError:
        sys.exit("tau is not installed; run: uv tool install oh-my-tau")


if __name__ == "__main__":
    main()
