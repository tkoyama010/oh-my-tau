"""Console entry point: run Tau with this distribution's bundled extensions."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BUNDLED_EXTENSIONS = Path(__file__).parent / "extensions"


def build_argv(argv: list[str], extension_dir: Path | None = None) -> list[str]:
    """Return the Tau command line that loads the bundled extensions.

    >>> build_argv(["--print", "hi"], Path("/nonexistent"))
    ['tau', '--print', 'hi']
    >>> build_argv(["hi"], BUNDLED_EXTENSIONS)[:2]
    ['tau', '--extension']
    """
    directory = BUNDLED_EXTENSIONS if extension_dir is None else extension_dir
    if not directory.is_dir():
        return ["tau", *argv]
    return ["tau", "--extension", str(directory), *argv]


def prefer_bundled_tau(environment: dict[str, str] | None = None) -> None:
    """Put this package's own environment first on PATH.

    Tau is a dependency, so the version installed next to this package is the
    one the distribution was tested against. Without this, `tau` resolves
    against whatever the user happens to have on PATH, or nothing at all.
    """
    environ = os.environ if environment is None else environment
    executable_dir = str(Path(sys.executable).parent)
    environ["PATH"] = os.pathsep.join([executable_dir, environ.get("PATH", "")])


def main() -> None:
    """Replace this process with Tau, or explain why that is not possible."""
    prefer_bundled_tau()
    argv = build_argv(sys.argv[1:])
    try:
        os.execvp(argv[0], argv)
    except FileNotFoundError:
        sys.exit("tau is not installed; run: uv tool install --force oh-my-tau")


if __name__ == "__main__":
    main()
