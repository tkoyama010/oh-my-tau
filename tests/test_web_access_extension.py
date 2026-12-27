"""Tests for the bundled web access extension."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from oh_my_tau.extensions.web_access import extension

CONNECT_ERROR = "no route to host"


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.tools: list[Any] = []
        self.guidelines: list[str] = []

    def register_tool(self, tool: Any) -> None:
        """Record a registered tool."""
        self.tools.append(tool)

    def add_prompt_guideline(self, guideline: str) -> None:
        """Record a prompt guideline."""
        self.guidelines.append(guideline)


def test_setup_registers_both_tools() -> None:
    """Test that setup registers web_search and web_fetch."""
    api = FakeAPI()
    extension.setup(api)
    assert [tool.name for tool in api.tools] == ["web_search", "web_fetch"]
    assert api.guidelines


def test_html_becomes_readable_text() -> None:
    """Test that markup is dropped and block boundaries become line breaks."""
    html = "<html><head><title>t</title></head><body><p>One</p><div>Two</div></body></html>"
    assert extension.extract_text_from_html(html) == "One\nTwo"


def test_script_and_style_content_is_dropped() -> None:
    """Test that script and style bodies never reach the text."""
    html = "<body><script>var x = 1;</script><style>p{color:red}</style><p>Kept</p></body>"
    assert extension.extract_text_from_html(html) == "Kept"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("7", 7), (7, 7), (0, 1), (999, 10), (None, 5), ("nonsense", 5)],
)
def test_clamp(value: object, expected: int) -> None:
    """Test that the clamp applies defaults and bounds."""
    assert extension.clamp(value, default=5, minimum=1, maximum=10) == expected


def test_search_parses_the_instant_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that an abstract and related topics become results."""

    async def fake_fetch(url: str, *, timeout: float = 0) -> tuple[str, str]:
        del timeout
        return "application/json", json.dumps(
            {
                "Heading": "Python",
                "Abstract": "A programming language.",
                "AbstractURL": "https://python.org",
                "RelatedTopics": [{"Text": "CPython", "FirstURL": "https://cpython.org"}],
            },
        )

    monkeypatch.setattr(extension, "fetch_url", fake_fetch)
    results = asyncio.run(extension.search_duckduckgo("python", 5))
    assert [result["url"] for result in results] == [
        "https://python.org",
        "https://cpython.org",
    ]


def test_search_stops_at_max_results(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that the result limit is respected."""

    async def fake_fetch(url: str, *, timeout: float = 0) -> tuple[str, str]:
        del timeout
        return "application/json", json.dumps(
            {
                "RelatedTopics": [
                    {"Text": f"topic {i}", "FirstURL": f"https://e{i}"} for i in range(9)
                ],
            },
        )

    monkeypatch.setattr(extension, "fetch_url", fake_fetch)
    assert len(asyncio.run(extension.search_duckduckgo("python", 3))) == 3


@pytest.mark.parametrize("arguments", [{}, {"query": ""}, {"query": 7}])
def test_search_rejects_a_missing_query(arguments: dict[str, object]) -> None:
    """Test that a missing or non-string query is an error, not a search."""
    result = asyncio.run(extension._run_web_search("id", arguments))
    assert "Error" in result.text


def test_search_reports_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a failed search is reported instead of raising."""

    async def failing_fetch(url: str, *, timeout: float = 0) -> tuple[str, str]:
        del timeout, url
        raise httpx.ConnectError(CONNECT_ERROR)

    monkeypatch.setattr(extension, "fetch_url", failing_fetch)
    result = asyncio.run(extension._run_web_search("id", {"query": "python"}))
    assert "Search error" in result.text


def test_search_formats_results(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the text the model receives for a search."""

    async def fake_search(query: str, max_results: int) -> list[dict[str, str]]:
        del query, max_results
        return [{"title": "T", "url": "https://example.com", "snippet": "S"}]

    monkeypatch.setattr(extension, "search_duckduckgo", fake_search)
    result = asyncio.run(extension._run_web_search("id", {"query": "python"}))
    assert "1. T" in result.text
    assert "https://example.com" in result.text


@pytest.mark.parametrize("arguments", [{}, {"url": "  "}, {"url": 7}])
def test_fetch_rejects_a_missing_url(arguments: dict[str, object]) -> None:
    """Test that a missing or non-string URL is an error."""
    result = asyncio.run(extension._run_web_fetch("id", arguments))
    assert "Error" in result.text


def test_fetch_adds_a_scheme_and_extracts_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a bare host gets https and HTML is reduced to text."""
    seen: list[str] = []

    async def fake_fetch(url: str, *, timeout: float = 0) -> tuple[str, str]:
        del timeout
        seen.append(url)
        return "text/html; charset=utf-8", "<p>Body</p>"

    monkeypatch.setattr(extension, "fetch_url", fake_fetch)
    result = asyncio.run(extension._run_web_fetch("id", {"url": "example.com"}))
    assert seen == ["https://example.com"]
    assert "Body" in result.text


def test_fetch_truncates_to_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that long content is truncated at the requested length."""

    async def fake_fetch(url: str, *, timeout: float = 0) -> tuple[str, str]:
        del url, timeout
        return "text/plain", "x" * 1000

    monkeypatch.setattr(extension, "fetch_url", fake_fetch)
    result = asyncio.run(extension._run_web_fetch("id", {"url": "https://e", "max_length": 500}))
    assert "[Content truncated at 500 characters]" in result.text


def test_fetch_reports_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a failed fetch is reported instead of raising."""

    async def failing_fetch(url: str, *, timeout: float = 0) -> tuple[str, str]:
        del url, timeout
        raise httpx.ConnectError(CONNECT_ERROR)

    monkeypatch.setattr(extension, "fetch_url", failing_fetch)
    result = asyncio.run(extension._run_web_fetch("id", {"url": "https://e"}))
    assert "Fetch error" in result.text
