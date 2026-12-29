"""Tests for the bundled memory extension."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest

from oh_my_tau.extensions.memory import extension

if TYPE_CHECKING:
    from pathlib import Path


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.tools: list[Any] = []
        self.sections: list[tuple[str | None, str]] = []
        self.hooks: dict[str, Any] = {}

    def register_tool(self, tool: Any) -> None:
        """Record a registered tool."""
        self.tools.append(tool)

    def add_prompt_section(self, title: str | None, body: str) -> None:
        """Record one prompt section."""
        self.sections.append((title, body))

    def on(self, event: str, handler: Any) -> None:
        """Record one event subscription."""
        self.hooks[event] = handler


class FakePaths:
    """The resolved Tau paths a session context exposes."""

    def __init__(self, home: Path) -> None:
        """Remember the Tau home."""
        self.home = home


class FakeContext:
    """A session context with a working directory and a Tau home."""

    def __init__(self, cwd: Path, home: Path) -> None:
        """Bind the directory and the home."""
        self.cwd = cwd
        self.paths = FakePaths(home)


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the store at a temporary Tau home and project directory."""
    home = tmp_path / "tau"
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("TAU_HOME", str(home))
    extension._session_cwd = project
    yield
    extension._session_cwd = None


def home(tmp_path: Path) -> Path:
    """Return the temporary Tau home."""
    return tmp_path / "tau"


def project(tmp_path: Path) -> Path:
    """Return the temporary project directory."""
    return tmp_path / "project"


def note(text: str, *, tags: list[str] | None = None, day: int = 1) -> dict[str, object]:
    """Build a stored note."""
    return {
        "note": text,
        "tags": tags or [],
        "created": datetime(2026, 1, day, tzinfo=UTC).isoformat(timespec="seconds"),
    }


def test_setup_registers_the_tools_and_the_hook() -> None:
    """Test that setup registers both tools and one session_start hook."""
    api = FakeAPI()
    extension.setup(api)
    assert [tool.name for tool in api.tools] == ["memory_add", "memory_search"]
    assert "session_start" in api.hooks


def test_the_store_is_under_the_tau_home(tmp_path: Path) -> None:
    """Test that notes land under TAU_HOME and not in the project directory."""
    path = extension.add_note("the build needs -j1", home=home(tmp_path), cwd=project(tmp_path))
    assert path.parent == home(tmp_path) / extension.MEMORY_DIR_NAME
    assert list(project(tmp_path).iterdir()) == []


def test_notes_round_trip(tmp_path: Path) -> None:
    """Test that a note comes back with its tags and timestamp."""
    extension.add_note("use uv", tags=["tooling"], home=home(tmp_path), cwd=project(tmp_path))
    notes = extension.read_notes(home(tmp_path), project(tmp_path))
    assert [entry["note"] for entry in notes] == ["use uv"]
    assert notes[0]["tags"] == ["tooling"]
    assert str(notes[0]["created"]).startswith("20")


def test_the_store_is_scoped_to_one_project(tmp_path: Path) -> None:
    """Test that two directories do not share notes."""
    other = tmp_path / "other"
    other.mkdir()
    extension.add_note("here", home=home(tmp_path), cwd=project(tmp_path))
    assert extension.read_notes(home(tmp_path), other) == []
    assert extension.store_path(home(tmp_path), other) != extension.store_path(
        home(tmp_path),
        project(tmp_path),
    )


def test_a_damaged_line_is_skipped(tmp_path: Path) -> None:
    """Test that one unreadable line does not lose the notes around it."""
    extension.add_note("kept", home=home(tmp_path), cwd=project(tmp_path))
    path = extension.store_path(home(tmp_path), project(tmp_path))
    with path.open("a", encoding="utf-8") as stream:
        stream.write("not json\n")
        stream.write(json.dumps({"no_note": True}) + "\n")
    assert [entry["note"] for entry in extension.read_notes(home(tmp_path), project(tmp_path))] == [
        "kept",
    ]


def test_search_matches_the_note_and_the_tags() -> None:
    """Test that search is a case-insensitive substring search, newest first."""
    notes = [note("build with uv", day=1), note("flaky test", tags=["pytest"], day=2)]
    assert [entry["note"] for entry in extension.search_notes(notes, "UV")] == ["build with uv"]
    assert [entry["note"] for entry in extension.search_notes(notes, "pytest")] == ["flaky test"]
    assert [entry["note"] for entry in extension.search_notes(notes, "")] == [
        "flaky test",
        "build with uv",
    ]
    assert extension.search_notes(notes, "nothing") == []


def test_the_section_stays_inside_the_limit() -> None:
    """Test that the rendered section never exceeds its limit, and says what it dropped."""
    notes = [note(f"note {index} " + "x" * 60, day=index) for index in range(1, 21)]
    rendered = extension.render_notes(notes, limit=300)
    assert len(rendered) <= 300
    assert "did not fit in 300 characters" in rendered
    assert "note 20" in rendered
    assert "note 1 " not in rendered


def test_the_section_is_plain_when_everything_fits() -> None:
    """Test that a short history renders without a marker."""
    rendered = extension.render_notes([note("only")], limit=300)
    assert rendered == "- (2026-01-01) only"


def test_no_notes_means_no_section(tmp_path: Path) -> None:
    """Test that an empty store adds nothing to the prompt."""
    assert extension.memory_section(home(tmp_path), project(tmp_path)) is None


def test_session_start_adds_the_notes(tmp_path: Path) -> None:
    """Test that the session-start hook registers the project's notes."""
    extension.add_note("remember me", home=home(tmp_path), cwd=project(tmp_path))
    api = FakeAPI()
    context = FakeContext(project(tmp_path), home(tmp_path))
    assert extension.load_memory(api, context) is True
    assert [title for title, _body in api.sections] == ["Project memory"]
    assert "remember me" in api.sections[0][1]


def test_the_tools_use_the_session_directory(tmp_path: Path) -> None:
    """Test that a note written by the tool is scoped to the session directory."""
    api = FakeAPI()
    extension.load_memory(api, FakeContext(project(tmp_path), home(tmp_path)))
    added = asyncio.run(extension._run_memory_add("id", {"note": "from the tool"}))
    assert not added.is_error
    assert extension.read_notes(home(tmp_path), project(tmp_path))[0]["note"] == "from the tool"


def test_memory_add_rejects_an_empty_note() -> None:
    """Test that a note without text is an error."""
    result = asyncio.run(extension._run_memory_add("id", {"note": "  "}))
    assert result.is_error
    assert result.text.startswith("Error:")


def test_memory_search_reports_no_match() -> None:
    """Test that a search with no hits says so."""
    result = asyncio.run(extension._run_memory_search("id", {"query": "nothing"}))
    assert "No notes match" in result.text


@pytest.mark.parametrize(("limit", "shown"), [(1, 1), (999, 3), ("nonsense", 3), (None, 3)])
def test_memory_search_clamps_the_limit(limit: object, shown: int) -> None:
    """Test that the result limit is bounded rather than trusted."""
    for index in range(3):
        extension.add_note(f"note {index}", tags=["x"])
    result = asyncio.run(extension._run_memory_search("id", {"query": "note", "limit": limit}))
    assert f"({shown} shown)" in result.text
