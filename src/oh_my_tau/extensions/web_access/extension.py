"""Web search and content extraction for the agent.

Two tools: ``web_search`` asks the DuckDuckGo instant answer API, which needs no
API key, and ``web_fetch`` reads a page and reduces it to text.
"""

from __future__ import annotations

import json
from html.parser import HTMLParser
from typing import TYPE_CHECKING, cast
from urllib.parse import quote_plus

import httpx
from tau_agent.messages import TextContent
from tau_agent.tools import AgentTool, AgentToolResult

if TYPE_CHECKING:
    from collections.abc import Mapping

    from tau_agent.tools import ToolCancellationToken, ToolUpdateCallback
    from tau_agent.types import JSONValue
    from tau_coding.extensions import ExtensionAPI

USER_AGENT = "Mozilla/5.0 (compatible; oh-my-tau/1.0)"
FETCH_TIMEOUT_SECONDS = 10.0
SEARCH_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_RESULTS = 5
MAX_RESULTS = 10
DEFAULT_MAX_LENGTH = 4000
MIN_MAX_LENGTH = 500
MAX_MAX_LENGTH = 20000

_SKIPPED_TAGS = frozenset({"script", "style", "head", "meta", "link", "nav"})
_BLOCK_TAGS = frozenset({"p", "br", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li"})


class HTMLTextExtractor(HTMLParser):
    """Collect readable text from HTML, dropping script and style content."""

    def __init__(self) -> None:
        """Start with nothing collected."""
        super().__init__()
        self._parts: list[str] = []
        self._skipping = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record a block boundary, and start skipping inside a skipped tag."""
        del attrs
        if tag in _SKIPPED_TAGS:
            self._skipping = True
        elif tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        """Stop skipping at the end of a skipped tag."""
        if tag in _SKIPPED_TAGS:
            self._skipping = False

    def handle_data(self, data: str) -> None:
        """Collect text that is not inside a skipped tag."""
        if not self._skipping:
            self._parts.append(data)

    def text(self) -> str:
        """Return the collected text, one non-empty line at a time."""
        lines = (line.strip() for line in "".join(self._parts).splitlines())
        return "\n".join(line for line in lines if line)


def extract_text_from_html(html: str) -> str:
    """Return the readable text of an HTML document."""
    extractor = HTMLTextExtractor()
    extractor.feed(html)
    extractor.close()
    return extractor.text()


def clamp(value: object, *, default: int, minimum: int, maximum: int) -> int:
    """Return ``value`` as an int inside the bounds, or ``default`` if unusable."""
    if not isinstance(value, (int, float, str)):
        return default
    try:
        number = int(value)
    except ValueError:
        return default
    return min(max(minimum, number), maximum)


async def fetch_url(url: str, *, timeout: float = FETCH_TIMEOUT_SECONDS) -> tuple[str, str]:
    """Fetch ``url`` and return its content type and body."""
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        response = await client.get(url, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        return response.headers.get("content-type", ""), response.text


async def search_duckduckgo(query: str, max_results: int) -> list[dict[str, str]]:
    """Search the DuckDuckGo instant answer API, which needs no API key."""
    api_url = f"https://api.duckduckgo.com/?q={quote_plus(query)}&format=json&no_html=1"
    _content_type, body = await fetch_url(api_url, timeout=SEARCH_TIMEOUT_SECONDS)
    data = json.loads(body)

    results: list[dict[str, str]] = []
    if data.get("Abstract"):
        results.append(
            {
                "title": data.get("Heading", "Answer"),
                "url": data.get("AbstractURL", ""),
                "snippet": data["Abstract"],
            },
        )
    for topic in data.get("RelatedTopics", []):
        if len(results) >= max_results:
            break
        if isinstance(topic, dict) and "Text" in topic:
            results.append(
                {
                    "title": str(topic.get("Text", ""))[:60],
                    "url": str(topic.get("FirstURL", "")),
                    "snippet": str(topic.get("Text", "")),
                },
            )
    return results[:max_results]


async def _run_web_search(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``web_search`` tool."""
    del tool_call_id, signal, on_update
    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip():
        return AgentToolResult(
            content=[TextContent(text="Error: 'query' must be a non-empty string.")],
        )

    max_results = clamp(
        arguments.get("max_results", DEFAULT_MAX_RESULTS),
        default=DEFAULT_MAX_RESULTS,
        minimum=1,
        maximum=MAX_RESULTS,
    )
    try:
        results = await search_duckduckgo(query.strip(), max_results)
    except (httpx.HTTPError, ValueError) as error:
        return AgentToolResult(content=[TextContent(text=f"Search error: {error}")])
    if not results:
        return AgentToolResult(content=[TextContent(text=f"No results found for: {query}")])

    lines = [f"Search results for: {query}\n"]
    for index, result in enumerate(results, 1):
        lines.append(f"{index}. {result['title']}")
        if result["url"]:
            lines.append(f"   URL: {result['url']}")
        if result["snippet"]:
            lines.append(f"   {result['snippet'][:200]}")
        lines.append("")
    return AgentToolResult(
        content=[TextContent(text="\n".join(lines))],
        details=cast("JSONValue", {"results": results}),
    )


async def _run_web_fetch(
    tool_call_id: str,
    arguments: Mapping[str, JSONValue],
    signal: ToolCancellationToken | None = None,
    on_update: ToolUpdateCallback | None = None,
) -> AgentToolResult:
    """Run the ``web_fetch`` tool."""
    del tool_call_id, signal, on_update
    url = arguments.get("url")
    if not isinstance(url, str) or not url.strip():
        return AgentToolResult(
            content=[TextContent(text="Error: 'url' must be a non-empty string.")],
        )

    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    max_length = clamp(
        arguments.get("max_length", DEFAULT_MAX_LENGTH),
        default=DEFAULT_MAX_LENGTH,
        minimum=MIN_MAX_LENGTH,
        maximum=MAX_MAX_LENGTH,
    )
    try:
        content_type, body = await fetch_url(url)
    except httpx.HTTPError as error:
        return AgentToolResult(content=[TextContent(text=f"Fetch error for {url}: {error}")])

    text = extract_text_from_html(body) if "html" in content_type.lower() else body
    if len(text) > max_length:
        text = f"{text[:max_length]}\n\n[Content truncated at {max_length} characters]"
    return AgentToolResult(
        content=[TextContent(text=f"Content from: {url}\n{'=' * 60}\n\n{text}")],
        details={"url": url, "content_type": content_type, "length": len(text)},
    )


def setup(tau: ExtensionAPI) -> None:
    """Register the web access tools."""
    tau.register_tool(
        AgentTool(
            name="web_search",
            label="web search",
            description=(
                "Search the web for information. Returns a list of results with titles, "
                "URLs, and snippets. Use this to find up-to-date information, documentation, "
                "or answers to questions that require internet access."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "minLength": 1,
                        "description": "The search query to look up.",
                    },
                    "max_results": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": MAX_RESULTS,
                        "default": DEFAULT_MAX_RESULTS,
                        "description": "Maximum number of results to return (default: 5).",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            execute_fn=_run_web_search,
            prompt_snippet="Search the web for up-to-date information.",
            prompt_guidelines=(
                (
                    "Use web_search when you need current information, documentation, or "
                    "facts that may not be in your training data."
                ),
            ),
        ),
    )
    tau.register_tool(
        AgentTool(
            name="web_fetch",
            label="web fetch",
            description=(
                "Fetch and extract readable content from a web page URL. Converts HTML to "
                "plain text for easy reading. Use this to read full articles, documentation, "
                "or any web page content."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "minLength": 1,
                        "description": "The URL of the web page to fetch.",
                    },
                    "max_length": {
                        "type": "integer",
                        "minimum": MIN_MAX_LENGTH,
                        "maximum": MAX_MAX_LENGTH,
                        "default": DEFAULT_MAX_LENGTH,
                        "description": "Maximum characters to return (default: 4000).",
                    },
                },
                "required": ["url"],
                "additionalProperties": False,
            },
            execute_fn=_run_web_fetch,
            prompt_snippet="Fetch and read content from a web page.",
            prompt_guidelines=(
                (
                    "Use web_fetch to read full content from URLs found in search results "
                    "or provided by the user."
                ),
            ),
        ),
    )
    tau.add_prompt_guideline(
        "When you need current information or facts beyond your knowledge cutoff, use "
        "web_search to find relevant pages and web_fetch to read their content.",
    )
