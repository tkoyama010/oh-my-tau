"""Tests for the bundled anchored edit extension."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

from oh_my_tau.extensions.anchored_edit import extension

if TYPE_CHECKING:
    from pathlib import Path


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.tools: list[Any] = []

    def register_tool(self, tool: Any) -> None:
        """Record a registered tool."""
        self.tools.append(tool)


def run(tmp_path: Path, **arguments: object):
    """Run the tool against a temporary file."""
    return asyncio.run(extension._run_edit_anchored("id", arguments))


def edit(path: Path, anchor: str, replacement: str) -> dict[str, object]:
    """Build one anchored edit argument."""
    return {"path": str(path), "edits": [{"anchor": anchor, "replacement": replacement}]}


def test_setup_registers_one_tool() -> None:
    """Test that setup registers edit_anchored and leaves the built-in edit alone."""
    api = FakeAPI()
    extension.setup(api)
    assert [tool.name for tool in api.tools] == [extension.TOOL_NAME]


def test_an_anchor_is_replaced(tmp_path: Path) -> None:
    """Test that the matched line becomes the replacement."""
    path = tmp_path / "app.py"
    path.write_text("def f():\n    return 1\n", encoding="utf-8")
    result = run(tmp_path, **edit(path, "    return 1", "    return 2"))
    assert not result.is_error
    assert path.read_text(encoding="utf-8") == "def f():\n    return 2\n"


def test_whitespace_only_differences_still_match(tmp_path: Path) -> None:
    """Test that a re-indented file does not break an anchor."""
    path = tmp_path / "app.py"
    path.write_text("def f():\n\t\treturn 1\n", encoding="utf-8")
    result = run(tmp_path, **edit(path, "return 1", "return 2"))
    assert not result.is_error
    assert path.read_text(encoding="utf-8") == "def f():\n\t\treturn 2\n"


def test_a_replacement_without_indentation_inherits_it(tmp_path: Path) -> None:
    """Test that an unindented replacement lines up with the anchor it replaces."""
    path = tmp_path / "app.py"
    path.write_text("def f():\n    if x:\n        pass\n", encoding="utf-8")
    run(tmp_path, **edit(path, "    if x:\n        pass", "if x:\n    return 1\nelse:\n    pass"))
    assert path.read_text(encoding="utf-8") == (
        "def f():\n    if x:\n        return 1\n    else:\n        pass\n"
    )


def test_a_missing_anchor_is_refused(tmp_path: Path) -> None:
    """Test that a stale anchor is an error and leaves the file alone."""
    path = tmp_path / "app.py"
    path.write_text("def f():\n    return 1\n", encoding="utf-8")
    result = run(tmp_path, **edit(path, "return 9", "return 2"))
    assert result.is_error
    assert "anchor not found" in result.text
    assert "return 9" in result.text
    assert path.read_text(encoding="utf-8") == "def f():\n    return 1\n"


def test_an_ambiguous_anchor_is_refused(tmp_path: Path) -> None:
    """Test that an anchor matching twice is an error rather than a guess."""
    path = tmp_path / "app.py"
    path.write_text("x = 1\nx = 1\n", encoding="utf-8")
    result = run(tmp_path, **edit(path, "x = 1", "x = 2"))
    assert result.is_error
    assert "matches 2 places" in result.text
    assert path.read_text(encoding="utf-8") == "x = 1\nx = 1\n"


def test_a_failed_edit_leaves_every_earlier_one_unwritten(tmp_path: Path) -> None:
    """Test that the file is untouched when any anchor in the call fails."""
    path = tmp_path / "app.py"
    path.write_text("x = 1\ny = 2\n", encoding="utf-8")
    arguments = {
        "path": str(path),
        "edits": [
            {"anchor": "x = 1", "replacement": "x = 9"},
            {"anchor": "y = 3", "replacement": "y = 9"},
        ],
    }
    result = run(tmp_path, **arguments)
    assert result.is_error
    assert path.read_text(encoding="utf-8") == "x = 1\ny = 2\n"


def test_edits_apply_in_order(tmp_path: Path) -> None:
    """Test that a later anchor sees the result of an earlier edit."""
    path = tmp_path / "app.py"
    path.write_text("x = 1\n", encoding="utf-8")
    arguments = {
        "path": str(path),
        "edits": [
            {"anchor": "x = 1", "replacement": "x = 2"},
            {"anchor": "x = 2", "replacement": "x = 3"},
        ],
    }
    result = run(tmp_path, **arguments)
    assert not result.is_error
    assert result.details["lines"] == [1, 1]
    assert path.read_text(encoding="utf-8") == "x = 3\n"


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"path": ""},
        {"path": "x", "edits": []},
        {"path": "x", "edits": "nope"},
        {"path": "x", "edits": [{"anchor": "a"}]},
        {"path": "x", "edits": [{"anchor": "  ", "replacement": "b"}]},
        {"path": "x", "edits": [{"anchor": "a", "replacement": 7}]},
    ],
)
def test_a_malformed_call_is_an_error(arguments: dict[str, object]) -> None:
    """Test that a call without a usable path or edits is refused."""
    result = asyncio.run(extension._run_edit_anchored("id", arguments))
    assert result.is_error
    assert result.text.startswith("Error:")


def test_a_missing_file_is_an_error(tmp_path: Path) -> None:
    """Test that a path that is not a file is refused."""
    result = run(tmp_path, **edit(tmp_path / "absent.py", "a", "b"))
    assert result.is_error
    assert "no file to edit" in result.text


def test_a_non_utf8_file_is_an_error(tmp_path: Path) -> None:
    """Test that a file that is not UTF-8 text is refused, not corrupted."""
    path = tmp_path / "blob.bin"
    path.write_bytes(b"\xff\xfe\x00\x01")
    result = run(tmp_path, **edit(path, "a", "b"))
    assert result.is_error
    assert path.read_bytes() == b"\xff\xfe\x00\x01"


def test_find_anchor_reports_every_problem() -> None:
    """Test the matching rules directly."""
    with pytest.raises(extension.AnchorError, match="empty"):
        extension.find_anchor(["a"], [""])
    with pytest.raises(extension.AnchorError, match="not found"):
        extension.find_anchor(["a"], ["b"])
    with pytest.raises(extension.AnchorError, match="2 places"):
        extension.find_anchor(["a", "a"], ["a"])
    assert extension.find_anchor(["  a  "], ["a"]) == 0
