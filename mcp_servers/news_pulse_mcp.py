"""
Local News MCP Server

Async FastMCP server that fetches RSS feeds for a user's locale, scrapes
full article text with Trafilatura, and returns a FastMCP `ToolResult`
containing both Markdown content and typed `structured_content`.

Behaviour notes:
- Feed fetch failures are non-fatal; the affected source is skipped and logged.
- Article scrape failures are logged and excluded when full-text mode is requested.
- Feed and article processing is bounded so a slow or oversized response cannot
  consume an unbounded amount of time or context.
- Locale detection failures fall back to GLOBAL.
"""

import asyncio
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import feedparser
import httpx
import trafilatura

# ── Project root discovery: must run BEFORE any project-local import ──
_SCRIPT = Path(__file__).resolve()
_PROJECT_ROOT = _SCRIPT.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


from dotenv import load_dotenv
from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp.types import TextContent

from logging_setup import get_logger
from model.news_models import (
    LocaleInfo,
    NewsArticle,
    NewsFeed,
    render_locale,
    render_news,
)

load_dotenv(_PROJECT_ROOT / ".env")

logger = get_logger("news-pulse_mcp")
mcp = FastMCP("News Pulse Server")

FEEDS_PATH = _PROJECT_ROOT / "data/news_feeds.json"
USER_AGENT = "Mozilla/5.0 (compatible; LocalNewsMCP/1.0)"
DEFAULT_LIMIT = 10
MAX_LIMIT = 10
SCRAPE_HEADROOM = 3


# ════════════════════════════════════════════════════════════════
# Helpers
# ════════════════════════════════════════════════════════════════

_NON_ARTICLE_TITLE_PATTERNS = (
    "this week on",
    "this weekend on",
    "tonight on",
    "coming up on",
    "next on ",
    "on tonight's",
    "preview:",
    "sneak peek",
    "first look:",
    "episode guide",
    "episode preview",
    "what's on",
)


def is_non_article_title(title: str) -> bool:
    """True if the RSS title looks like a show-preview / listing page."""
    if not title:
        return False
    t = title.lower().strip()
    return any(p in t for p in _NON_ARTICLE_TITLE_PATTERNS)


def load_feeds() -> dict[str, list[dict[str, str]]]:
    """Load and minimally validate the country-to-RSS feed map."""
    with open(FEEDS_PATH, "r", encoding="utf-8") as f:
        feeds = json.load(f)

    if not isinstance(feeds, dict):
        raise ValueError("Feeds configuration must be a JSON object")
    for country_code, sources in feeds.items():
        if not isinstance(country_code, str) or not isinstance(sources, list):
            raise ValueError("Feeds configuration must map country codes to lists")
        for source in sources:
            if (
                not isinstance(source, dict)
                or not isinstance(source.get("name"), str)
                or not isinstance(source.get("url"), str)
            ):
                raise ValueError(
                    f"Invalid feed entry for country {country_code!r}; "
                    "each entry requires string 'name' and 'url' fields"
                )
    return feeds


def normalize_title(title: str) -> str:
    """Normalise a title for deduplication (lowercase, alnum-only, 45 chars)."""
    return re.sub(r"[^a-z0-9]", "", title.lower())[:45]


VIDEO_URL_PATTERNS = (
    "/video/",
    "/videos/",
    "/watch/",
    "/player/",
    "/clip/",
    "/live/",
    "youtube.com/watch",
    "youtu.be/",
    "facebook.com/watch",
    "instagram.com/p/",
)
NON_ARTICLE_URL_PATTERNS = (
    "/schedule/",
    "/episode-schedule/",
    "/episodes/",
    "/how-to-watch/",
    "/howtowatch/",
    "/show/",
    "/shows/",
    "/program/",
    "/programs/",
    "/series/",
    "/podcast/",
    "/podcasts/",
    "/listen/",
    "/about/",
    "/about-us/",
    "/contact/",
    "/contact-us/",
    "/author/",
    "/authors/",
    "/bio/",
    "/tag/",
    "/tags/",
    "/category/",
    "/categories/",
    "/topics/",
    "/section/",
    "/live-blog-index/",  # NOT "/live-blog/" — real live blogs are articles
)

# Phrases common on TV shows / streaming / "how to watch" pages
_PROGRAM_PHRASES = (
    "stream now",
    "watch live",
    "watch full episodes",
    "airs at",
    "airs on",
    "airs saturday",
    "airs sunday",
    "airs every",
    "premiered on",
    "new episodes",
    "season premiere",
    "episode schedule",
    "how to watch",
    "watch on ",
    "streaming on",
    "available on ",
    "subscribe to our",
    "listen to our podcast",
)

# "SATURDAY, DEC. 26 | 10/9c" style schedule entry
_SCHEDULE_ENTRY_RE = re.compile(
    r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
    r"[^.\n]{0,40}\|\s*\d{1,2}/\d{1,2}\s*[apcm]",
    re.IGNORECASE,
)
# ALL-CAPS segment labels like "COVER STORY:" or "LOOK BACK:"
_CAPS_SEGMENT_RE = re.compile(r"^[A-Z][A-Z\s&]{2,}:")


def looks_like_program_page(text: str) -> bool:
    """Heuristic: is the scraped text a TV show / program / schedule page?

    Fires when at least TWO of these signals are present:
      1. program_phrase_hits >= 3  (STREAM NOW, hosted by, broadcast on, …)
      2. schedule_entries >= 2     ("SATURDAY, DEC. 26 | 10/9c" style)
      3. caps_segments >= 3        ("COVER STORY:", "LOOK BACK:", "ALMANAC:")
      4. "hosted by" appears       (TV/podcast host indicator)

    Real news articles rarely trigger two of these; TV rundown pages
    and program previews almost always do.
    """
    if not text:
        return False

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 10:
        return False

    text_lower = text.lower()

    program_phrase_hits = sum(text_lower.count(phrase) for phrase in _PROGRAM_PHRASES)
    schedule_entries = _SCHEDULE_ENTRY_RE.findall(text)
    caps_segments = sum(1 for ln in lines if _CAPS_SEGMENT_RE.match(ln))

    signals = (
        program_phrase_hits >= 3,
        len(schedule_entries) >= 2,
        caps_segments >= 3,
        "hosted by" in text_lower,
    )
    return sum(signals) >= 2


def is_non_article_url(url: str) -> bool:
    """True if the URL looks like a video/player page (not a text article)."""
    if not url:
        return False
    u = url.lower()
    return any(p in u for p in VIDEO_URL_PATTERNS) or any(
        p in u for p in NON_ARTICLE_URL_PATTERNS
    )


_DURATION_RE = re.compile(r"^[-–—•·]?\s*\d{1,2}:\d{2}$")
_NAV_KEYWORDS = (
    "now playing",
    "up next",
    "watch full",
    "watch video",
    "play video",
    "click to play",
    "video duration",
    "playing next",
)


def looks_like_video_page(text: str) -> bool:
    """Heuristic: is the scraped text mostly video-player navigation?

    Returns True when:
    - ≥15% of non-blank lines are duration markers ("- 01:52"), OR
    - ≥3 lines contain known navigation keywords

    Typical video-page signatures:
        - 01:52
        Now Playing
        UP NEXT
        - 07:18
        Russian strikes pummel Ukraine…
        - 01:29
    """
    if not text:
        return False

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 10:
        return False  # too short to judge

    duration_count = sum(1 for ln in lines if _DURATION_RE.match(ln))
    nav_count = sum(1 for ln in lines if any(k in ln.lower() for k in _NAV_KEYWORDS))

    return duration_count / len(lines) >= 0.15 or nav_count >= 3


def interleave_batches(batches: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Round-robin interleave articles across feeds.

    Given ``[[a1,a2,a3], [b1,b2,b3], [c1,c2]]`` returns
    ``[a1, b1, c1, a2, b2, c2, a3, b3]``. Every feed contributes its
    1st article before any feed contributes its 2nd — so a slice of the
    result is naturally balanced across sources.
    """
    if not batches:
        return []
    max_len = max((len(b) for b in batches), default=0)
    result: list[dict[str, Any]] = []
    for i in range(max_len):
        for batch in batches:
            if i < len(batch):
                result.append(batch[i])
    return result


def _error_result(message: str) -> ToolResult:
    """A ToolResult for a hard failure (no structured content)."""
    return ToolResult(content=[TextContent(type="text", text=message)])


async def fetch_rss(
    client: httpx.AsyncClient, source: dict[str, str]
) -> list[dict[str, Any]]:
    """Fetch one RSS feed. Returns [] on failure — never raises."""
    source_name = source.get("name", "Unknown source")
    source_url = source.get("url", "")
    logger.debug(
        "Fetching RSS source",
        extra={"source": source_name, "url": source_url},
    )

    try:
        resp = await client.get(source_url, timeout=5.0)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.text)
        items: list[dict[str, Any]] = []
        for entry in parsed.entries[:8]:
            link = entry.get("link", "")
            title = entry.get("title", "Untitled").strip()
            if is_non_article_url(link):
                logger.debug(
                    "Skipping non-article URL",
                    extra={
                        "source": source_name,
                        "link": link,
                        "reason": "url_pattern",
                    },
                )
                continue
            if is_non_article_title(title):
                logger.debug(
                    "Skipping non-article title from RSS",
                    extra={
                        "source": source_name,
                        "link": link,
                        "title": title,
                        "reason": "title_pattern",
                    },
                )
                continue
            snippet = re.sub(r"<[^>]+>", "", entry.get("summary", "")).strip()
            items.append(
                {
                    "source": source_name,
                    "title": title,
                    "link": link,
                    "published": entry.get("published", ""),
                    "rss_snippet": snippet[:400],
                }
            )
        logger.debug(
            "RSS source fetched",
            extra={
                "source": source_name,
                "http_status": resp.status_code,
                "entry_count": len(items),
            },
        )
        return items
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "RSS source returned an HTTP error",
            extra={
                "source": source_name,
                "url": source_url,
                "http_status": exc.response.status_code,
            },
        )
        return []
    except httpx.RequestError as exc:
        logger.warning(
            "RSS source request failed",
            extra={"source": source_name, "url": source_url, "error": str(exc)},
        )
        return []
    except Exception as exc:
        logger.exception(
            "Unexpected RSS source failure",
            extra={"source": source_name, "url": source_url, "error": str(exc)},
        )
        return []


async def scrape_full_text(client: httpx.AsyncClient, url: str) -> str:
    """Scrape the full article text via trafilatura. Returns '' on failure."""
    if not url:
        return ""
    if is_non_article_url(url):
        logger.debug(
            "Skipping non-article URL before scraping",
            extra={"url": url, "reason": "url_pattern"},
        )
        return ""
    try:
        resp = await client.get(url, timeout=6.0, follow_redirects=True)
        resp.raise_for_status()
        text = await asyncio.to_thread(
            trafilatura.extract,
            resp.text,
            include_comments=False,
            include_tables=False,
        )
        text = (text or "").strip()[:3500]

        if looks_like_video_page(text):
            logger.warning(
                "Rejected scraped page",
                extra={"url": url, "reason": "video_heuristic", "chars": len(text)},
            )
            return ""

        if looks_like_program_page(text):
            text_lower = text.lower()
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            program_phrase_hits = sum(
                text_lower.count(phrase) for phrase in _PROGRAM_PHRASES
            )
            schedule_entries = _SCHEDULE_ENTRY_RE.findall(text)
            caps_segments = sum(1 for ln in lines if _CAPS_SEGMENT_RE.match(ln))
            logger.warning(
                "Rejected scraped page",
                extra={
                    "url": url,
                    "reason": "program_heuristic",
                    "chars": len(text),
                    "signals": {
                        "program_phrases": program_phrase_hits,
                        "schedule_entries": len(schedule_entries),
                        "caps_segments": caps_segments,
                        "hosted_by": "hosted by" in text_lower,
                    },
                },
            )
            return ""
        return text
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "Article scrape returned an HTTP error",
            extra={"url": url, "http_status": exc.response.status_code},
        )
        return ""
    except httpx.RequestError as exc:
        logger.warning(
            "Article scrape request failed",
            extra={"url": url, "error": str(exc)},
        )
        return ""
    except Exception as exc:
        logger.exception(
            "Unexpected article scrape failure",
            extra={"url": url, "error": str(exc)},
        )
        return ""


async def _fetch_locale() -> LocaleInfo:
    """Detect user locale via ipwho.is. Always returns a LocaleInfo.

    On any failure (network, bad JSON, unsuccessful API response) falls
    back to a GLOBAL locale so downstream tools never need to handle None.
    """
    try:
        async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get("https://ipwho.is", timeout=4.0)
            resp.raise_for_status()
            api_data = resp.json()

            if api_data.get("success") is True:
                return LocaleInfo(
                    country_code=api_data.get("country_code", "GLOBAL"),
                    country=api_data.get("country", "Unknown"),
                    region=api_data.get("region", ""),
                    city=api_data.get("city", ""),
                )

            logger.warning(
                "IP location lookup returned an unsuccessful response",
                extra={"ipwho_status": api_data.get("success")},
            )
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "IP location lookup returned an HTTP error",
            extra={"http_status": exc.response.status_code},
        )
    except httpx.RequestError as exc:
        logger.warning(
            "IP location lookup request failed",
            extra={"error": str(exc)},
        )
    except Exception as exc:
        logger.exception(
            "Unexpected locale detection failure",
            extra={"error": str(exc)},
        )

    return LocaleInfo(
        country_code="GLOBAL",
        country="Global",
        region="",
        city="",
    )


# ════════════════════════════════════════════════════════════════
# Tools
# ════════════════════════════════════════════════════════════════


@mcp.tool()
async def detect_user_locale() -> ToolResult:
    """Detect the user's current country, city, and timezone via local IP lookup.

    Always returns a LocaleInfo — never an error. On detection failure the
    result falls back to `GLOBAL` so downstream tools have a valid value.
    """
    locale = await _fetch_locale()
    logger.info(
        "detect_user_locale completed",
        extra={
            "country_code": locale.country_code,
            "city": locale.city,
        },
    )
    return ToolResult(
        content=[TextContent(type="text", text=render_locale(locale))],
        structured_content=locale.model_dump(mode="json"),
    )


@mcp.tool()
async def fetch_top_local_news(
    country_code: str = "",
    include_full_article: bool = True,
    limit: int = DEFAULT_LIMIT,
) -> ToolResult:
    """Fetch up to 10 top public news stories for the user's locale.

    Automatically detects locale if country_code is omitted.
    Extracts both RSS snippets and full scraped article text when
    include_full_article=True.

    - Individual feed failures are logged and that source is skipped.
    - In full-text mode, candidates that cannot be extracted are discarded.
    - In snippet-only mode, every deduplicated RSS article is retained.
    - If all feeds fail, an empty NewsFeed is returned (not an error).
    - Only a missing/invalid feed *configuration* raises an error result.
    """
    try:
        feeds_map = load_feeds()
    except FileNotFoundError:
        return _error_result(
            f"**Feeds configuration not found:** `{FEEDS_PATH}`\n\n"
            "Create `data/news_feeds.json` with a "
            "`{country_code: [{name, url}]}` map."
        )
    except json.JSONDecodeError as e:
        return _error_result(f"**Feeds configuration is not valid JSON:** {e}")
    except ValueError as e:
        logger.exception(
            "Feeds configuration validation failed",
            extra={"feeds_path": str(FEEDS_PATH), "error": str(e)},
        )
        return _error_result(f"**Feeds configuration is invalid:** {e}")

    code = country_code.strip().upper()

    if not code:
        locale = await _fetch_locale()
        code = locale.country_code

    requested_limit = limit
    limit = max(1, min(MAX_LIMIT, limit))
    if limit != requested_limit:
        logger.warning(
            "Clamped fetch_top_local_news limit",
            extra={"requested_limit": requested_limit, "effective_limit": limit},
        )

    selected_feeds = feeds_map.get(code) or feeds_map.get("GLOBAL", [])

    logger.debug(
        "fetch_top_local_news called",
        extra={
            "country_code": code,
            "feeds_count": len(selected_feeds),
            "include_full_article": include_full_article,
            "limit": limit,
        },
    )

    articles: list[NewsArticle] = []

    try:
        async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
            # 1. Fetch all RSS feeds concurrently — failures return []
            rss_batches = await asyncio.gather(
                *(fetch_rss(client, src) for src in selected_feeds)
            )
            # 1b. Round-robin interleave so every feed contributes fairly
            interleaved = interleave_batches(rss_batches)

            # 2. Deduplicate titles and slice to `limit`
            seen_titles: set[str] = set()
            for item in interleaved:
                key = normalize_title(item["title"])
                if key and key not in seen_titles:
                    seen_titles.add(key)
                    articles.append(NewsArticle(**item))

            # 3. Scrape full text when requested
            # A bounded candidate pool provides headroom for scrape failures
            # without making one request scrape every item in the RSS batches.
            candidates = articles[: limit * SCRAPE_HEADROOM]
            if include_full_article and candidates:
                scraped_texts = await asyncio.gather(
                    *(scrape_full_text(client, art.link) for art in candidates)
                )
                for art, full_text in zip(candidates, scraped_texts):
                    art.full_text = full_text if full_text else art.rss_snippet
                    art.extraction_mode = (
                        "full_article" if full_text else "rss_snippet_fallback"
                    )
                # 4. Filter out fallback articles — only full_article counts toward limit
                ok = [a for a in candidates if a.extraction_mode == "full_article"]
                failed = [
                    a for a in candidates if a.extraction_mode == "rss_snippet_fallback"
                ]
                for f in failed:
                    logger.warning(
                        "Discarding article — full-article scrape failed",
                        extra={
                            "source": f.source,
                            "title": f.title,
                            "link": f.link,
                            "fallback_snippet_len": len(f.rss_snippet or ""),
                        },
                    )
                logger.info(
                    "Scrape results after filtering",
                    extra={
                        "candidates": len(articles),
                        "scraped_ok": len(ok),
                        "scraped_failed": len(failed),
                        "kept": len(ok[:limit]),
                    },
                )
                articles = ok[:limit]
            else:
                # No scraping requested — every article is valid (rss_snippet_only)
                for art in articles:
                    art.extraction_mode = "rss_snippet_only"
                articles = articles[:limit]
    except Exception:
        logger.exception(
            "fetch_top_local_news failed",
            extra={"country_code": code},
        )
        return _error_result(
            "**Failed to fetch news feeds.** This is usually a network or "
            "DNS issue. Try again in a moment."
        )

    feed = NewsFeed(
        country_code=code,
        count=len(articles),
        articles=articles,
    )

    source_counts = Counter(a.source for a in articles)
    logger.info(
        "fetch_top_local_news completed",
        extra={
            "country_code": code,
            "article_count": len(articles),
            "by_source": dict(source_counts),
            "extraction_modes": sorted({a.extraction_mode for a in articles}),
        },
    )

    return ToolResult(
        content=[TextContent(type="text", text=render_news(feed))],
        structured_content=feed.model_dump(mode="json"),
    )


# ════════════════════════════════════════════════════════════════
# Prompts  (unchanged from the original file)
# ════════════════════════════════════════════════════════════════


@mcp.prompt()
def summarize_local_news(country_code: str = "") -> str:
    """Prompt template instructing the LLM to fetch and summarize the top 10
    local news stories."""
    target = (
        f"for country code '{country_code}'"
        if country_code
        else "for my current location"
    )
    return (
        f"Use the fetch_top_local_news tool {target} with "
        "include_full_article=True and limit=10. "
        "Group the resulting stories by topic, provide a crisp 2-3 sentence "
        "summary for each story using the full article text (or RSS snippet "
        "fallback), and include the source name and link."
    )


# ════════════════════════════════════════════════════════════════
# Resources
# ════════════════════════════════════════════════════════════════


@mcp.resource("news://supported")
def news_supported() -> str:
    """Overview of the Local News MCP server."""
    return (
        "Local News MCP\n"
        "Tools: detect_user_locale, fetch_top_local_news\n"
        "Countries: read news://countries for available codes\n"
        "Options:\n"
        "- country_code: 2-letter code, 'GLOBAL', or empty for auto-detect\n"
        "- include_full_article: bool, default True\n"
        "- limit: int, default 10\n"
    )


@mcp.resource("news://countries")
def news_countries() -> str:
    """List available country codes and their feed counts."""
    feeds_map = load_feeds()
    lines = [
        "# News Feed Countries",
        "",
        "| Code | Feeds |",
        "| --- | ---: |",
    ]
    for code in sorted(feeds_map.keys()):
        lines.append(f"| {code} | {len(feeds_map[code])} |")
    return "\n".join(lines)


@mcp.resource("news://sources")
def news_sources() -> str:
    """Full list of configured news sources across all countries."""
    feeds_map = load_feeds()
    lines = ["# News Sources", ""]
    for code in sorted(feeds_map.keys()):
        lines.append(f"## {code}")
        lines.append("")
        lines.append("| Name | URL |")
        lines.append("| --- | --- |")
        for feed in feeds_map[code]:
            name = feed.get("name", "Unnamed").replace("|", "\\|")
            url = feed.get("url", "").replace("|", "\\|")
            lines.append(f"| {name} | {url} |")
        lines.append("")
    return "\n".join(lines)


@mcp.resource("news://sources/{country_code}")
def news_sources_by_country(country_code: str) -> str:
    """Sources for one country code. URI: news://sources/IN"""
    feeds_map = load_feeds()
    code = country_code.strip().upper()
    if code not in feeds_map:
        return (
            f"# Unknown country: `{country_code}`\n\n"
            f"Available codes: {', '.join(sorted(feeds_map.keys()))}"
        )
    sources = feeds_map[code]
    lines = [f"# Sources for {code}", "", "| Name | URL |", "| --- | --- |"]
    for feed in sources:
        name = feed.get("name", "Unnamed").replace("|", "\\|")
        url = feed.get("url", "").replace("|", "\\|")
        lines.append(f"| {name} | {url} |")
    return "\n".join(lines)


@mcp.resource("news://schema")
def news_schema() -> str:
    """Field and argument reference for the news server (JSON)."""
    return json.dumps(
        {
            "tool": "fetch_top_local_news",
            "arguments": {
                "country_code": "2-letter code or 'GLOBAL'. Empty = auto-detect.",
                "include_full_article": "bool, default True",
                "limit": "int, default 10, recommended 1-25",
            },
            "article_fields": {
                "source": "feed name (e.g. 'The Hindu')",
                "title": "headline text",
                "link": "article URL",
                "published": "RSS pubDate string",
                "rss_snippet": "first 400 chars of RSS description",
                "full_text": "up to 3500 chars from trafilatura",
                "extraction_mode": (
                    "full_article | rss_snippet_fallback | rss_snippet_only"
                ),
            },
        },
        indent=2,
    )


@mcp.resource("catalog://tools")
def news_tool_catalog() -> str:
    """Tool catalog for the news server."""
    return """# News Pulse — tools

| Tool | Purpose | Args |
| --- | --- | --- |
| detect_user_locale | Detect user's country/city/timezone via IP | none |
| fetch_top_local_news | Fetch top news for a country | country_code?, include_full_article?, limit? |

See `news://schema` for argument and field details.
"""


# ════════════════════════════════════════════════════════════════
# Entry Point
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logger.info("Starting Local News MCP server")
    mcp.run(transport="stdio")
