"""Tests for the bundled browser extension.

The tools need Playwright and a Chromium build, which is an optional extra, so
the tests that drive a real page skip when it is not there and the rest always
run. The page under test is a local fixture, served as a ``file://`` URL.
"""

from __future__ import annotations

import asyncio
import base64
import importlib
from functools import lru_cache
from typing import TYPE_CHECKING, Any

import pytest
from tau_agent.messages import ImageContent

from oh_my_tau.extensions.browser import extension

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

FIXTURE_PAGE = """<!doctype html>
<html>
  <head><title>Fixture</title></head>
  <body>
    <div id="js"></div>
    <div id="target">before</div>
    <button id="go" onclick="document.getElementById('target').textContent = 'after'">Go</button>
    <form onsubmit="event.preventDefault(); document.getElementById('echo').textContent = q.value">
      <input id="q" name="q">
    </form>
    <div id="echo"></div>
    <script>document.getElementById("js").textContent = "rendered by script";</script>
  </body>
</html>
"""


class FakeAPI:
    """Captures what an extension registers."""

    def __init__(self) -> None:
        """Start with nothing registered."""
        self.tools: list[Any] = []
        self.hooks: dict[str, Any] = {}
        self.notifications: list[tuple[str, str]] = []

    def register_tool(self, tool: Any) -> None:
        """Record a registered tool."""
        self.tools.append(tool)

    def on(self, event: str, handler: Any) -> None:
        """Record one event subscription."""
        self.hooks[event] = handler

    def notify(self, message: str, level: str = "info") -> None:
        """Record a notification."""
        self.notifications.append((message, level))


@lru_cache(maxsize=1)
def browser_ready() -> bool:
    """Return whether Playwright and a Chromium build are both usable here."""
    if not extension.playwright_available():
        return False
    try:
        module = importlib.import_module("playwright.sync_api")
        with module.sync_playwright() as playwright:
            return playwright.chromium.executable_path is not None
    except Exception:  # noqa: BLE001 - any failure here means "not usable"
        return False


requires_browser = pytest.mark.skipif(not browser_ready(), reason="playwright chromium is absent")


@pytest.fixture
def loop() -> Iterator[asyncio.AbstractEventLoop]:
    """Give each test one event loop and close its browser afterwards."""
    running = asyncio.new_event_loop()
    try:
        yield running
    finally:
        running.run_until_complete(extension.close_browser())
        running.run_until_complete(running.shutdown_asyncgens())
        running.close()


@pytest.fixture
def page_url(tmp_path: Path) -> str:
    """Write the fixture page and return its URL."""
    path = tmp_path / "fixture.html"
    path.write_text(FIXTURE_PAGE, encoding="utf-8")
    return path.as_uri()


def tools() -> dict[str, Any]:
    """Return the tools the extension registers."""
    api = FakeAPI()
    extension.setup(api)
    return {tool.name: tool for tool in api.tools}


def run(loop: asyncio.AbstractEventLoop, name: str, **arguments: object) -> Any:
    """Run one tool to completion on the test's loop."""
    return loop.run_until_complete(tools()[name].execute("id", arguments))


def test_setup_without_playwright_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that a session without the extra gets no tools and a reason."""
    monkeypatch.setattr(extension, "playwright_available", lambda: False)
    api = FakeAPI()
    extension.setup(api)
    assert api.tools == []
    assert api.hooks == {}
    assert api.notifications == [(extension.UNAVAILABLE, "warning")]
    assert "oh-my-tau[browser]" in api.notifications[0][0]


def test_setup_with_playwright_registers_the_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that the tools and the shutdown hook arrive with the extra."""
    monkeypatch.setattr(extension, "playwright_available", lambda: True)
    api = FakeAPI()
    extension.setup(api)
    assert [tool.name for tool in api.tools] == [
        "browser_navigate",
        "browser_read",
        "browser_click",
        "browser_type",
        "browser_screenshot",
    ]
    assert sorted(api.hooks) == ["session_shutdown"]
    assert api.notifications == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [("7", 500), (7, 500), (0, 500), (99999, 20000), (None, 4000), ("nonsense", 4000)],
)
def test_clamp(value: object, expected: int) -> None:
    """Test that the length clamp applies defaults and bounds."""
    assert extension.clamp(value, default=4000, minimum=500, maximum=20000) == expected


def test_truncate_says_when_it_cut() -> None:
    """Test that long text is cut with a marker and short text is not."""
    assert extension.truncate("abc", 10) == "abc"
    assert extension.truncate("abcdef", 3) == "abc\n\n[Content truncated at 3 characters]"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("example.com", "https://example.com"),
        ("https://example.com", "https://example.com"),
        ("file:///tmp/page.html", "file:///tmp/page.html"),
        ("  https://example.com  ", "https://example.com"),
    ],
)
def test_urls_get_a_scheme(url: str, expected: str) -> None:
    """Test that a bare host becomes an https URL and a scheme is kept."""
    assert extension._url_argument({"url": url}) == expected


@pytest.mark.parametrize("arguments", [{}, {"url": ""}, {"url": 7}])
def test_a_missing_url_is_an_error(arguments: dict[str, object]) -> None:
    """Test that a call without a usable URL is refused."""
    with pytest.raises(extension.BrowserError):
        extension._url_argument(arguments)


@pytest.mark.parametrize("arguments", [{}, {"selector": "  "}, {"selector": 7}])
def test_a_missing_selector_is_an_error(arguments: dict[str, object]) -> None:
    """Test that a call without a usable selector is refused."""
    with pytest.raises(extension.BrowserError):
        extension._selector_argument(arguments)


@requires_browser
def test_navigate_reads_the_rendered_page(
    loop: asyncio.AbstractEventLoop,
    page_url: str,
) -> None:
    """Test that navigation returns text a script wrote, not the source HTML."""
    result = run(loop, "browser_navigate", url=page_url)
    assert not result.is_error
    assert "Fixture" in result.text
    assert "rendered by script" in result.text


@requires_browser
def test_read_one_element(loop: asyncio.AbstractEventLoop, page_url: str) -> None:
    """Test that a selector narrows the read."""
    run(loop, "browser_navigate", url=page_url)
    result = run(loop, "browser_read", selector="#target")
    assert result.text == "before"


@requires_browser
def test_click_runs_the_handler(loop: asyncio.AbstractEventLoop, page_url: str) -> None:
    """Test that a click runs the page's own handler."""
    run(loop, "browser_navigate", url=page_url)
    assert "Clicked #go" in run(loop, "browser_click", selector="#go").text
    assert run(loop, "browser_read", selector="#target").text == "after"


@requires_browser
def test_type_and_submit(loop: asyncio.AbstractEventLoop, page_url: str) -> None:
    """Test that typing into a form and submitting reaches the page."""
    run(loop, "browser_navigate", url=page_url)
    result = run(loop, "browser_type", selector="#q", text="hello", submit=True)
    assert "Typed into #q" in result.text
    assert run(loop, "browser_read", selector="#echo").text == "hello"


@requires_browser
def test_screenshot_comes_back_as_an_image(
    loop: asyncio.AbstractEventLoop,
    page_url: str,
) -> None:
    """Test that a screenshot is image content, not a file path."""
    run(loop, "browser_navigate", url=page_url)
    result = run(loop, "browser_screenshot")
    assert not result.is_error
    images = [block for block in result.content if isinstance(block, ImageContent)]
    assert len(images) == 1
    assert images[0].mime_type == "image/png"
    assert base64.b64decode(images[0].data).startswith(PNG_MAGIC)
    assert result.details["bytes"] > 0


@requires_browser
def test_a_selector_that_is_not_there_is_an_error(
    loop: asyncio.AbstractEventLoop,
    page_url: str,
) -> None:
    """Test that a click on nothing is an error result, not a crash."""
    run(loop, "browser_navigate", url=page_url)
    result = run(loop, "browser_click", selector="#absent")
    assert result.is_error
    assert result.text.startswith("Error:")


@requires_browser
def test_the_session_end_closes_the_browser(
    loop: asyncio.AbstractEventLoop,
    page_url: str,
) -> None:
    """Test that the shutdown hook leaves no browser behind."""
    run(loop, "browser_navigate", url=page_url)
    assert extension.active_browser() is not None
    loop.run_until_complete(extension.close_browser())
    assert extension.active_browser() is None


def test_a_missing_playwright_reads_as_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that an extra which is not installed at all is not an error."""

    def missing(name: str) -> object:
        del name
        raise ModuleNotFoundError

    monkeypatch.setattr(extension, "find_spec", missing)
    assert extension.playwright_available() is False
