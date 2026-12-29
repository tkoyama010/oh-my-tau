"""Browser tools: navigate, read, click, type and screenshot, with Playwright.

For a coding agent this is the difference between reading JavaScript and
running it. The dependency is heavy, so it is an optional extra rather than
something every install pays for: the tools register only when Playwright is
importable, and a session without it is told how to get them.

One headless Chromium page serves the session and is closed with it. A
screenshot comes back as image content, not as a path the model has to open.
"""

from __future__ import annotations

import base64
from importlib.util import find_spec
from typing import TYPE_CHECKING, cast

from tau_agent.messages import ImageContent, TextContent
from tau_agent.tools import AgentTool, AgentToolResult

if TYPE_CHECKING:
    from collections.abc import Mapping

    from playwright.async_api import Browser as ChromiumBrowser
    from playwright.async_api import Page, Playwright
    from tau_agent.tools import ToolCancellationToken, ToolExecutor, ToolUpdateCallback
    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI, ExtensionContext

UNAVAILABLE = (
    "The browser tools are not available: the optional Playwright extra is not installed. "
    "Install it with `uv tool install --force 'oh-my-tau[browser]'` and then "
    "`playwright install chromium`."
)
DEFAULT_MAX_LENGTH = 4000
MIN_MAX_LENGTH = 500
MAX_MAX_LENGTH = 20000
DEFAULT_TIMEOUT_MS = 15000

_browser: Browser | None = None


class BrowserError(RuntimeError):
    """Raised when the browser cannot be started or the page cannot be reached."""


def playwright_available() -> bool:
    """Return whether the optional Playwright extra is installed.

    ``find_spec`` imports the parent package, so an extra that is not installed
    at all raises rather than returning ``None``.
    """
    try:
        return find_spec("playwright.async_api") is not None
    except ImportError:
        return False


def clamp(value: object, *, default: int, minimum: int, maximum: int) -> int:
    """Return ``value`` as an int inside the bounds, or ``default`` if unusable."""
    if not isinstance(value, (int, float, str)):
        return default
    try:
        number = int(value)
    except ValueError:
        return default
    return min(max(minimum, number), maximum)


def truncate(text: str, limit: int) -> str:
    """Return ``text`` cut to ``limit`` characters, saying so when it was cut."""
    if len(text) <= limit:
        return text
    return f"{text[:limit]}\n\n[Content truncated at {limit} characters]"


class Browser:
    """One headless Chromium page, started on first use."""

    def __init__(self) -> None:
        """Start with nothing launched."""
        self._playwright: Playwright | None = None
        self._chromium: ChromiumBrowser | None = None
        self._page: Page | None = None

    async def page(self) -> Page:
        """Return the session's page, launching Chromium the first time."""
        if self._page is not None and not self._page.is_closed():
            return self._page
        from playwright.async_api import async_playwright  # noqa: PLC0415 - optional extra

        if self._playwright is None:
            self._playwright = await async_playwright().start()
        if self._chromium is None:
            self._chromium = await self._playwright.chromium.launch(headless=True)
        self._page = await self._chromium.new_page()
        self._page.set_default_timeout(DEFAULT_TIMEOUT_MS)
        return self._page

    async def close(self) -> None:
        """Close the page, the browser and the Playwright driver."""
        page, self._page = self._page, None
        chromium, self._chromium = self._chromium, None
        playwright, self._playwright = self._playwright, None
        if page is not None and not page.is_closed():
            await page.close()
        if chromium is not None:
            await chromium.close()
        if playwright is not None:
            await playwright.stop()


def browser() -> Browser:
    """Return the session's browser, creating it on first use."""
    global _browser  # noqa: PLW0603 - one process hosts one session
    if _browser is None:
        _browser = Browser()
    return _browser


def active_browser() -> Browser | None:
    """Return the session's browser, if one was started."""
    return _browser


async def close_browser() -> None:
    """Close the browser, if one was started."""
    global _browser
    browser_instance, _browser = _browser, None
    if browser_instance is not None:
        await browser_instance.close()


def _error(message: str) -> AgentToolResult:
    """Return a failed tool result the model can act on."""
    return AgentToolResult(content=[TextContent(text=f"Error: {message}")], is_error=True)


def _url_argument(arguments: Mapping[str, JSONValue]) -> str:
    """Return the requested URL with a scheme."""
    url = arguments.get("url")
    if not isinstance(url, str) or not url.strip():
        msg = "'url' must be a non-empty string"
        raise BrowserError(msg)
    url = url.strip()
    if not url.startswith(("http://", "https://", "file://")):
        url = f"https://{url}"
    return url


def _selector_argument(arguments: Mapping[str, JSONValue]) -> str:
    """Return the requested CSS selector."""
    selector = arguments.get("selector")
    if not isinstance(selector, str) or not selector.strip():
        msg = "'selector' must be a non-empty CSS selector"
        raise BrowserError(msg)
    return selector.strip()


async def _page_text(page: Page, selector: str | None, max_length: int) -> str:
    """Return the rendered text of the page or of one element."""
    target = page.locator(selector).first if selector else page.locator("body")
    text = (await target.inner_text()).strip()
    if not text:
        return "(no text)"
    return truncate(text, max_length)


async def _where(page: Page) -> str:
    """Return a one-line description of the current page."""
    try:
        title = await page.title()
    except Exception:  # noqa: BLE001 - a page with no title is not a failure
        title = ""
    return f"{page.url} ({title})" if title else page.url


async def _run_navigate(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``browser_navigate`` tool."""
    del tool_call_id, signal, on_update
    try:
        url = _url_argument(arguments)
        max_length = clamp(
            arguments.get("max_length", DEFAULT_MAX_LENGTH),
            default=DEFAULT_MAX_LENGTH,
            minimum=MIN_MAX_LENGTH,
            maximum=MAX_MAX_LENGTH,
        )
        page = await browser().page()
        await page.goto(url, wait_until="domcontentloaded")
        body = await _page_text(page, None, max_length)
    except Exception as error:  # noqa: BLE001 - Playwright errors are not importable without the extra
        return _error(f"could not open {arguments.get('url')}: {error}")
    return AgentToolResult(content=[TextContent(text=f"{await _where(page)}\n\n{body}")])


async def _run_read(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``browser_read`` tool."""
    del tool_call_id, signal, on_update
    selector = arguments.get("selector")
    if selector is not None and (not isinstance(selector, str) or not selector.strip()):
        return _error("'selector' must be a non-empty CSS selector when given.")
    max_length = clamp(
        arguments.get("max_length", DEFAULT_MAX_LENGTH),
        default=DEFAULT_MAX_LENGTH,
        minimum=MIN_MAX_LENGTH,
        maximum=MAX_MAX_LENGTH,
    )
    try:
        page = await browser().page()
        chosen = selector.strip() if isinstance(selector, str) else None
        text = await _page_text(page, chosen, max_length)
    except Exception as error:  # noqa: BLE001 - Playwright errors are not importable without the extra
        return _error(f"could not read the page: {error}")
    return AgentToolResult(content=[TextContent(text=text)])


async def _run_click(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``browser_click`` tool."""
    del tool_call_id, signal, on_update
    try:
        selector = _selector_argument(arguments)
        page = await browser().page()
        await page.click(selector)
        await page.wait_for_load_state("domcontentloaded")
    except Exception as error:  # noqa: BLE001 - Playwright errors are not importable without the extra
        return _error(f"could not click {arguments.get('selector')}: {error}")
    where = await _where(page)
    return AgentToolResult(content=[TextContent(text=f"Clicked {selector}. Now at {where}")])


async def _run_type(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``browser_type`` tool."""
    del tool_call_id, signal, on_update
    text = arguments.get("text")
    if not isinstance(text, str):
        return _error("'text' must be a string.")
    try:
        selector = _selector_argument(arguments)
        page = await browser().page()
        await page.fill(selector, text)
        if arguments.get("submit"):
            await page.press(selector, "Enter")
            await page.wait_for_load_state("domcontentloaded")
    except Exception as error:  # noqa: BLE001 - Playwright errors are not importable without the extra
        return _error(f"could not type into {arguments.get('selector')}: {error}")
    return AgentToolResult(
        content=[TextContent(text=f"Typed into {selector}. Now at {await _where(page)}")],
    )


async def _run_screenshot(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``browser_screenshot`` tool."""
    del tool_call_id, signal, on_update
    try:
        page = await browser().page()
        image = await page.screenshot(full_page=bool(arguments.get("full_page")))
        where = await _where(page)
    except Exception as error:  # noqa: BLE001 - Playwright errors are not importable without the extra
        return _error(f"could not take a screenshot: {error}")
    return AgentToolResult(
        content=[
            TextContent(text=f"Screenshot of {where}"),
            ImageContent(
                data=base64.b64encode(image).decode("ascii"),
                mime_type="image/png",
            ),
        ],
        details=cast("JSONValue", {"url": page.url, "bytes": len(image)}),
    )


async def _shutdown_browser(_event: object, _context: ExtensionContext) -> None:
    """Close the browser with the session."""
    await close_browser()


def _tool(
    *,
    name: str,
    description: str,
    snippet: str,
    execute_fn: ToolExecutor,
    parameters: Mapping[str, JSONValue],
) -> AgentTool:
    """Build one browser tool."""
    return AgentTool(
        name=name,
        label=name.removeprefix("browser_"),
        description=description,
        parameters=parameters,
        execute_fn=execute_fn,
        prompt_snippet=snippet,
        prompt_guidelines=(
            (
                "Use the browser_* tools when a page has to run before it can be read, or when "
                "the rendered result is what matters."
            ),
        ),
    )


def _selector_schema(description: str) -> dict[str, JSONValue]:
    """Return the shared ``selector`` property."""
    return {"type": "string", "minLength": 1, "description": description}


def setup(tau: ExtensionAPI) -> None:
    """Register the browser tools, or say why they are not available."""
    if not playwright_available():
        tau.notify(UNAVAILABLE, "warning")
        return
    tau.register_tool(
        _tool(
            name="browser_navigate",
            description=(
                "Open a URL in a headless browser and return the rendered text of the page. "
                "Use it for pages whose content only exists after JavaScript runs."
            ),
            snippet="Open a page in a real browser",
            execute_fn=_run_navigate,
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "minLength": 1, "description": "The page to open."},
                    "max_length": {
                        "type": "integer",
                        "minimum": MIN_MAX_LENGTH,
                        "maximum": MAX_MAX_LENGTH,
                        "default": DEFAULT_MAX_LENGTH,
                        "description": "Maximum characters of text to return (default: 4000).",
                    },
                },
                "required": ["url"],
                "additionalProperties": False,
            },
        ),
    )
    tau.register_tool(
        _tool(
            name="browser_read",
            description=(
                "Return the rendered text of the open page, or of one element on it. Unlike a "
                "fetch, this is the DOM after scripts have run."
            ),
            snippet="Read the rendered page",
            execute_fn=_run_read,
            parameters={
                "type": "object",
                "properties": {
                    "selector": _selector_schema("CSS selector to read instead of the body."),
                    "max_length": {
                        "type": "integer",
                        "minimum": MIN_MAX_LENGTH,
                        "maximum": MAX_MAX_LENGTH,
                        "default": DEFAULT_MAX_LENGTH,
                        "description": "Maximum characters to return (default: 4000).",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        ),
    )
    tau.register_tool(
        _tool(
            name="browser_click",
            description="Click an element on the open page and report where that leaves the page.",
            snippet="Click an element",
            execute_fn=_run_click,
            parameters={
                "type": "object",
                "properties": {"selector": _selector_schema("CSS selector to click.")},
                "required": ["selector"],
                "additionalProperties": False,
            },
        ),
    )
    tau.register_tool(
        _tool(
            name="browser_type",
            description=(
                "Type into an input on the open page. Set submit to press Enter afterwards, "
                "which is what a search box needs."
            ),
            snippet="Type into an input",
            execute_fn=_run_type,
            parameters={
                "type": "object",
                "properties": {
                    "selector": _selector_schema("CSS selector of the input."),
                    "text": {"type": "string", "description": "The text to type."},
                    "submit": {
                        "type": "boolean",
                        "default": False,
                        "description": "Press Enter after typing (default: false).",
                    },
                },
                "required": ["selector", "text"],
                "additionalProperties": False,
            },
        ),
    )
    tau.register_tool(
        _tool(
            name="browser_screenshot",
            description=(
                "Take a screenshot of the open page. The image comes back as image content, so "
                "there is no file to open afterwards."
            ),
            snippet="Look at the page",
            execute_fn=_run_screenshot,
            parameters={
                "type": "object",
                "properties": {
                    "full_page": {
                        "type": "boolean",
                        "default": False,
                        "description": "Capture the whole scrollable page (default: false).",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        ),
    )
    tau.on("session_shutdown", _shutdown_browser)
