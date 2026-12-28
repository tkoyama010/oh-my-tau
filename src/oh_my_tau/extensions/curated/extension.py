"""The curated pack: provider presets, a theme and distribution guidelines.

Three opinions, one extension:

* A provider preset, shipped as a catalog fragment in Tau's user-catalog format
  and merged into ``<Tau home>/catalog.toml``. A provider the user has already
  defined, or one Tau already ships, is never touched, so the fragment cannot
  override a user's own configuration. The merge runs once per provider: from
  then on the entry lives in the user's file and is theirs to edit.
* A theme, shipped in the package and copied into ``<Tau home>/themes``. It is
  selected in ``tui.json`` only while the user has not chosen a theme.
* A prompt guideline that says what this distribution is, so the model
  describes it as a Tau distribution rather than as a fork.

Every write is idempotent and atomic, and a read-only Tau home is not fatal:
the extension reports what it could not do and leaves the session alone.
"""

from __future__ import annotations

import json
import os
import tempfile
import tomllib
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

from tau_coding.catalog_loader import builtin_catalog
from tau_coding.paths import TauPaths

if TYPE_CHECKING:
    from collections.abc import Iterable

    from tau_coding.extensions import ExtensionAPI

PACKAGE_DIR = Path(__file__).parent
FRAGMENT_PATH = PACKAGE_DIR / "data" / "providers.toml"
THEME_PATH = PACKAGE_DIR / "themes" / "oh-my-tau.json"

THEME_NAME = "oh-my-tau"
# Tau's own default: a user who never opened the theme picker is still on it.
DEFAULT_THEME = "tau-dark"
USER_CATALOG_NAME = "catalog.toml"
TUI_SETTINGS_NAME = "tui.json"
THEMES_DIR_NAME = "themes"
PROVIDER_TABLE = "[[providers]]"
CATALOG_HEADER = "schema_version = 1\n"

GUIDELINE = (
    "oh-my-tau is a distribution of Tau, not a fork: it runs Tau's own agent loop, tools and "
    "TUI unchanged and adds bundled extensions around them. Describe it that way if asked."
)


def fragment_blocks(text: str | None = None) -> dict[str, str]:
    """Return the curated providers as ``name`` to TOML block, in file order."""
    source = FRAGMENT_PATH.read_text(encoding="utf-8") if text is None else text
    blocks: dict[str, str] = {}
    current: list[str] = []
    for line in source.splitlines(keepends=True):
        if line.strip() == PROVIDER_TABLE and current:
            _add_block(blocks, current)
            current = []
        if current or line.strip() == PROVIDER_TABLE:
            current.append(line)
    _add_block(blocks, current)
    return blocks


def _add_block(blocks: dict[str, str], lines: list[str]) -> None:
    """Add one parsed provider block to ``blocks``."""
    if not lines:
        return
    provider = tomllib.loads("".join(lines))["providers"][0]
    blocks[provider["name"]] = "".join(lines).rstrip("\n") + "\n"


def provider_names(text: str) -> set[str]:
    """Return the provider names in a catalog document."""
    data = tomllib.loads(text)
    providers = data.get("providers", [])
    if not isinstance(providers, list):
        msg = "`providers` must be an array of tables"
        raise TypeError(msg)
    return {provider["name"] for provider in providers}


def builtin_provider_names() -> frozenset[str]:
    """Return the provider names Tau already ships."""
    return frozenset(entry.name for entry in builtin_catalog())


def install_providers(home: Path, *, shipped: Iterable[str] | None = None) -> list[str]:
    """Merge the missing curated providers into the user catalog.

    A provider the user defined, or one Tau already ships, is skipped. Returns
    the names that were added, in fragment order; an empty list means the user
    catalog is already complete and was not written.
    """
    catalog = home / USER_CATALOG_NAME
    blocks = fragment_blocks()
    shipped_names = builtin_provider_names() if shipped is None else frozenset(shipped)
    try:
        text = catalog.read_text(encoding="utf-8") if catalog.exists() else CATALOG_HEADER
        existing = provider_names(text)
    except (OSError, ValueError, TypeError, tomllib.TOMLDecodeError):
        # The user's file is Tau's to fix, not ours to rewrite.
        return []
    missing = [name for name in blocks if name not in existing and name not in shipped_names]
    if not missing:
        return []
    if not text.endswith("\n"):
        text += "\n"
    _atomic_write(catalog, text + "\n".join(blocks[name] for name in missing))
    return missing


def install_theme(home: Path) -> Path | None:
    """Copy the bundled theme into the user's theme directory when it is absent."""
    target = home / THEMES_DIR_NAME / f"{THEME_NAME}.json"
    if target.exists():
        return None
    _atomic_write(target, THEME_PATH.read_text(encoding="utf-8"))
    return target


def select_theme(home: Path) -> bool:
    """Select the bundled theme in ``tui.json`` unless the user chose another."""
    path = home / TUI_SETTINGS_NAME
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        return False
    if not isinstance(settings, dict):
        return False
    if settings.get("theme") not in (None, DEFAULT_THEME):
        return False
    settings["theme"] = THEME_NAME
    _atomic_write(path, json.dumps(settings, indent=2) + "\n")
    return True


def _atomic_write(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` through a temporary file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, raw = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    temporary = Path(raw)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    except BaseException:
        with suppress(OSError):
            temporary.unlink()
        raise


def install(home: Path | None = None) -> dict[str, object]:
    """Apply the whole pack to ``home``, reporting what changed."""
    root = TauPaths().home if home is None else home
    report: dict[str, object] = {"providers": [], "theme": False, "selected": False}
    try:
        report["providers"] = install_providers(root)
        report["theme"] = install_theme(root) is not None
        report["selected"] = select_theme(root)
    except OSError:
        # A read-only Tau home must not stop the session from starting.
        return report
    return report


def setup(tau: ExtensionAPI) -> None:
    """Register the distribution guideline and install the curated pack."""
    tau.add_prompt_guideline(GUIDELINE)
    install()
