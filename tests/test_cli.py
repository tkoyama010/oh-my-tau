"""Tests for the console entry point."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from oh_my_tau import cli

if TYPE_CHECKING:
    import pytest


def test_arguments_are_passed_through(tmp_path: Path) -> None:
    """Test that Tau receives every argument unchanged."""
    argv = cli.build_argv(["--print", "explain this repo"], tmp_path)
    assert argv == ["tau", "--extension", str(tmp_path), "--print", "explain this repo"]


def test_bundled_extensions_are_the_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that the bundled extension directory is used when none is given."""
    monkeypatch.setattr(cli, "BUNDLED_EXTENSIONS", tmp_path)
    assert cli.build_argv([]) == ["tau", "--extension", str(tmp_path)]


def test_missing_extension_directory_is_not_passed_to_tau(tmp_path: Path) -> None:
    """Test that a missing extension directory is dropped rather than passed on."""
    missing = tmp_path / "does-not-exist"
    assert cli.build_argv(["hi"], missing) == ["tau", "hi"]


def test_bundled_extension_directory_ships_with_the_package() -> None:
    """Test that the bundled extension is present in an installed package."""
    assert (cli.BUNDLED_EXTENSIONS / "omt" / "extension.py").is_file()


def test_prefer_bundled_tau_puts_the_interpreter_first() -> None:
    """Test that the interpreter's directory precedes the existing PATH."""
    environment = {"PATH": os.pathsep.join(["/usr/bin", "/bin"])}
    cli.prefer_bundled_tau(environment)
    entries = environment["PATH"].split(os.pathsep)
    assert entries[0] == str(Path(sys.executable).parent)
    assert entries[1:] == ["/usr/bin", "/bin"]


def test_prefer_bundled_tau_works_without_an_existing_path() -> None:
    """Test that an unset PATH still ends up with the interpreter's directory."""
    environment: dict[str, str] = {}
    cli.prefer_bundled_tau(environment)
    assert environment["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)


def test_prefer_bundled_tau_defaults_to_the_real_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that the real environment is modified when none is passed."""
    monkeypatch.setenv("PATH", "/usr/bin")
    cli.prefer_bundled_tau()
    assert os.environ["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)
