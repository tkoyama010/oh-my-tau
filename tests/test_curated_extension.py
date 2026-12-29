"""Tests for the bundled curated pack extension."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
from tau_coding.catalog_loader import effective_catalog
from tau_coding.paths import TauPaths
from tau_coding.tui.themes import parse_tui_theme_json

from oh_my_tau.extensions.curated import extension

if TYPE_CHECKING:
    from pathlib import Path

CURATED_NAMES = ["ollama", "perplexity", "dashscope", "deepinfra"]


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.guidelines: list[str] = []

    def add_prompt_guideline(self, guideline: str) -> None:
        """Record a prompt guideline."""
        self.guidelines.append(guideline)


def catalog_names(home: Path) -> dict[str, Any]:
    """Return the effective catalog of a Tau home, keyed by provider name."""
    return {entry.name: entry for entry in effective_catalog(TauPaths(home=home))}


def write_user_catalog(home: Path, text: str) -> None:
    """Write a user-level catalog file."""
    (home / extension.USER_CATALOG_NAME).write_text(text, encoding="utf-8")


def test_the_fragment_holds_the_curated_providers() -> None:
    """Test that the fragment parses and lists every curated provider."""
    assert list(extension.fragment_blocks()) == CURATED_NAMES


def test_install_adds_the_curated_providers(tmp_path: Path) -> None:
    """Test that the fragment reaches Tau's effective catalog."""
    assert extension.install_providers(tmp_path) == CURATED_NAMES
    entries = catalog_names(tmp_path)
    assert entries["ollama"].base_url == "http://localhost:11434/v1"
    assert entries["ollama"].default_model == "qwen3"
    assert entries["perplexity"].models[0] == "sonar"


def test_install_never_overrides_a_user_entry(tmp_path: Path) -> None:
    """Test that a provider the user defined is left exactly as it was."""
    write_user_catalog(
        tmp_path,
        'schema_version = 1\n\n[[providers]]\nname = "ollama"\n'
        'display_name = "Mine"\nkind = "openai-compatible"\n'
        'base_url = "http://example.invalid/v1"\napi_key_env = "MINE"\n'
        'models = ["mine"]\ndefault_model = "mine"\ndocs_url = "https://example.invalid"\n',
    )
    installed = extension.install_providers(tmp_path)
    assert "ollama" not in installed
    assert installed == CURATED_NAMES[1:]
    assert catalog_names(tmp_path)["ollama"].base_url == "http://example.invalid/v1"


def test_install_skips_providers_tau_already_ships(tmp_path: Path) -> None:
    """Test that a provider name Tau owns is not taken over by the fragment."""
    installed = extension.install_providers(tmp_path, shipped=["ollama", "deepinfra"])
    assert installed == ["perplexity", "dashscope"]


def test_install_is_idempotent(tmp_path: Path) -> None:
    """Test that a second install adds nothing and rewrites nothing."""
    extension.install_providers(tmp_path)
    path = tmp_path / extension.USER_CATALOG_NAME
    written = path.read_text(encoding="utf-8")
    assert extension.install_providers(tmp_path) == []
    assert path.read_text(encoding="utf-8") == written


def test_a_broken_user_catalog_is_left_alone(tmp_path: Path) -> None:
    """Test that an unreadable catalog is not repaired or overwritten."""
    write_user_catalog(tmp_path, "this is not toml")
    assert extension.install_providers(tmp_path) == []
    written = (tmp_path / extension.USER_CATALOG_NAME).read_text(encoding="utf-8")
    assert written == "this is not toml"


def test_the_theme_is_a_valid_tau_theme() -> None:
    """Test that the shipped theme parses under Tau's own theme schema."""
    theme = parse_tui_theme_json(json.loads(extension.THEME_PATH.read_text(encoding="utf-8")))
    assert theme.name == extension.THEME_NAME
    assert theme.dark


def test_install_theme_copies_the_theme_once(tmp_path: Path) -> None:
    """Test that the theme is copied to the user's theme directory and kept."""
    target = extension.install_theme(tmp_path)
    assert target is not None
    assert target.read_text(encoding="utf-8") == extension.THEME_PATH.read_text(encoding="utf-8")

    target.write_text("{}", encoding="utf-8")
    assert extension.install_theme(tmp_path) is None
    assert target.read_text(encoding="utf-8") == "{}"


def test_select_theme_writes_the_default(tmp_path: Path) -> None:
    """Test that an untouched Tau home selects the bundled theme."""
    assert extension.select_theme(tmp_path) is True
    settings = json.loads((tmp_path / extension.TUI_SETTINGS_NAME).read_text(encoding="utf-8"))
    assert settings["theme"] == extension.THEME_NAME


def test_select_theme_replaces_taus_default(tmp_path: Path) -> None:
    """Test that Tau's own default theme yields to the bundled one."""
    (tmp_path / extension.TUI_SETTINGS_NAME).write_text(
        json.dumps({"theme": extension.DEFAULT_THEME, "sidebar_position": "off"}),
        encoding="utf-8",
    )
    assert extension.select_theme(tmp_path) is True
    settings = json.loads((tmp_path / extension.TUI_SETTINGS_NAME).read_text(encoding="utf-8"))
    assert settings == {"theme": extension.THEME_NAME, "sidebar_position": "off"}


@pytest.mark.parametrize("theme", ["tau-light", "high-contrast"])
def test_select_theme_keeps_a_custom_choice(tmp_path: Path, theme: str) -> None:
    """Test that a theme the user chose is not replaced."""
    path = tmp_path / extension.TUI_SETTINGS_NAME
    path.write_text(json.dumps({"theme": theme}), encoding="utf-8")
    assert extension.select_theme(tmp_path) is False
    assert json.loads(path.read_text(encoding="utf-8"))["theme"] == theme


def test_setup_registers_the_guideline_and_installs_the_pack(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that setup both tells the model what this is and installs the pack."""
    monkeypatch.setenv("TAU_HOME", str(tmp_path))
    api = FakeAPI()
    extension.setup(api)
    assert api.guidelines == [extension.GUIDELINE]
    assert (tmp_path / extension.USER_CATALOG_NAME).exists()
    assert (tmp_path / extension.THEMES_DIR_NAME / f"{extension.THEME_NAME}.json").exists()
    assert catalog_names(tmp_path)["ollama"].base_url == "http://localhost:11434/v1"


def test_a_read_only_home_does_not_stop_the_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that a failed write is reported rather than raised."""
    monkeypatch.setenv("TAU_HOME", str(tmp_path))

    def refuse(path: Path, text: str) -> None:
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(extension, "_atomic_write", refuse)
    api = FakeAPI()
    extension.setup(api)
    assert api.guidelines == [extension.GUIDELINE]
