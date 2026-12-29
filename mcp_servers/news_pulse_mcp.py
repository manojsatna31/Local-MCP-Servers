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
- `IN_MARKET` is a reserved feed group consumed only by `fetch_indian_market_news`;
  `fetch_top_local_news` rejects it explicitly.

Companion model changes required in `model/news_models.py` (not in this file):
- `MarketFeed.by_tier: dict[str, int]` with `Field(default_factory=dict, ...)`
- `MarketArticle.category / source_tier / announcement_type` with `Field(...)`
- `AnnouncementType` as a `Literal` and regex-based `classify_announcement_type`
- `enrich_market_item(item, source_cfg)` must produce `category`, `source_tier`,
  `announcement_type` keys (no `symbol` / `company_match`)
"""

import asyncio
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Literal, cast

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
    MarketArticle,
    MarketFeed,
    NewsArticle,
    NewsFeed,
    enrich_market_item,
    render_locale,
    render_market_news,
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

# Reserved market feed group and its category vocabulary.
# Keep as an ordered tuple so error messages have deterministic order.
MARKET_GROUP = "IN_MARKET"
MARKET_CATEGORIES: tuple[str, ...] = (
    "all",
    "markets",
    "corporate",
    "regulatory",
    "economy",
)
DEFAULT_MARKET_LIMIT = 15
MAX_MARKET_LIMIT = 25

MarketCategory = Literal["all", "markets", "corporate", "regulatory", "economy"]
NewsCategory = Literal[
    "general",
    "national",
    "regional",
    "politics",
    "technology",
    "sports",
    "entertainment",
]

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


def load_feeds() -> dict[str, list[dict[str, Any]]]:
    """Load and minimally validate the country-to-RSS feed map.

    Extra fields on each source (e.g. `category`, `tier` for the
    IN_MARKET group) are allowed; only `name` and `url` are required.
    """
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
    client: httpx.AsyncClient, source: dict[str, Any]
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
async def fetch_indian_market_news(
    category: MarketCategory = "all",
    include_full_article: bool = False,
    limit: int = DEFAULT_MARKET_LIMIT,
) -> ToolResult:
    # ChatGPT
    """
    Fetch the latest Indian financial and stock market news.

    Use this tool when the user asks about:
    - Indian stock market news.
    - NSE and BSE market updates.
    - Sensex and Nifty movements.
    - Indian equities and listed companies.
    - Indian market trends and financial developments.

    Do NOT use this tool for general Indian national news,
    politics, entertainment, sports, or unrelated news.

    This tool specifically covers the Indian financial market.
    """
    # """Fetch Indian FINANCIAL market news: NSE/BSE markets, SEBI, RBI,
    # corporate announcements, earnings, Indian financial media and economy/macro data.

    # USE THIS TOOL for market and financial requests about India:
    # Sensex/Nifty moves, sector trends, SEBI or RBI actions, NSE company
    # announcements (results, dividends, board meetings), FII/FPI flows,
    # IPOs, and Indian economic indicators.

    # DO NOT use this tool for general news (politics, society, sports,
    # international affairs). For "latest news in India" or general
    # headlines, use `fetch_top_local_news` with country_code="IN"
    # instead.

    # This tool returns ONLY financial and market items. It is not a
    # general news feed.
    # Args:
    #     category: Section to fetch.
    #         - "markets": index moves, sector trends, brokerage views
    #         - "corporate": NSE company announcements (results, dividends,
    #           board meetings, corporate actions)
    #         - "regulatory": SEBI and RBI notifications, circulars, orders
    #         - "economy": macro data, policy, GDP, inflation, trade
    #         - "all": combine every section (default)
    #     include_full_article: If True, scrape full text for media
    #         articles (slower). Official NSE/SEBI/RBI items always use
    #         their RSS summary. Default False.
    #     limit: Max articles returned, 1–25. Default 15.
    # """

    # """Fetch Indian market news from NSE/SEBI/RBI and Indian financial media.

    # Use this for requests like "top market news", "latest SEBI updates",
    # "NSE company announcements", or "Indian economy news".

    # Args:
    #     category: Section to fetch.
    #         - "markets": index moves, sector trends, brokerage views
    #         - "corporate": NSE company announcements (results, dividends,
    #           board meetings, corporate actions)
    #         - "regulatory": SEBI and RBI notifications, circulars, orders
    #         - "economy": macro data, policy, GDP, inflation, trade
    #         - "all": combine every section (default)
    #     include_full_article: If True, scrape full text for media
    #         articles (slower). Official NSE/SEBI/RBI items always use
    #         their RSS summary. Default False.
    #     limit: Max articles returned, 1–25. Default 15.
    # """
    raw_cat = category
    cat = (category or "all").strip().lower()
    if cat not in MARKET_CATEGORIES:
        return _error_result(
            f"Invalid category `{raw_cat}`. "
            f"Valid values: {', '.join(MARKET_CATEGORIES)}. "
            f"Example: category='corporate'."
        )
    cat = cast(MarketCategory, cat)

    try:
        feeds_map = load_feeds()
    except FileNotFoundError:
        return _error_result(f"**Feeds configuration not found:** `{FEEDS_PATH}`")
    except json.JSONDecodeError as e:
        return _error_result(f"**Feeds configuration is not valid JSON:** {e}")
    except ValueError as e:
        return _error_result(f"**Feeds configuration is invalid:** {e}")

    all_sources = feeds_map.get(MARKET_GROUP, [])
    if cat == "all":
        selected_sources = all_sources
    else:
        selected_sources = [
            src for src in all_sources if src.get("category", "markets") == cat
        ]

    # Per-source selection visibility — catches config typos that silently
    # drop a source from a category.
    excluded_names = [
        s.get("name", "Unnamed") for s in all_sources if s not in selected_sources
    ]
    logger.debug(
        "fetch_indian_market_news sources selected",
        extra={
            "category": cat,
            "total_sources": len(all_sources),
            "selected_count": len(selected_sources),
            "selected_sources": [s["name"] for s in selected_sources],
            "excluded_sources": excluded_names,
        },
    )

    if not selected_sources:
        feed = MarketFeed(
            category_filter=cat,
            count=0,
            by_category={},
            by_tier={},
            articles=[],
        )
        return ToolResult(
            content=[TextContent(type="text", text=render_market_news(feed))],
            structured_content=feed.model_dump(mode="json"),
        )

    requested_limit = limit
    limit = max(1, min(MAX_MARKET_LIMIT, limit))
    if limit != requested_limit:
        logger.warning(
            "Clamped fetch_indian_market_news limit",
            extra={"requested_limit": requested_limit, "effective_limit": limit},
        )

    source_by_name = {src["name"]: src for src in selected_sources}
    articles: list[MarketArticle] = []

    counters = {
        "total_rss": 0,
        "dropped_dedup": 0,
        "dropped_limit": 0,
        "scraped_ok": 0,
        "scraped_failed": 0,
        "official_kept": 0,
        "media_kept": 0,
    }

    try:
        async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
            rss_batches = await asyncio.gather(
                *(fetch_rss(client, src) for src in selected_sources)
            )

            enriched_batches: list[list[dict[str, Any]]] = []
            for batch in rss_batches:
                enriched = [
                    enrich_market_item(
                        item, source_by_name.get(item.get("source", ""), {})
                    )
                    for item in batch
                ]
                enriched_batches.append(enriched)

            interleaved = interleave_batches(enriched_batches)

            seen_titles: set[str] = set()
            for item in interleaved:
                counters["total_rss"] += 1
                key = normalize_title(item["title"])
                if not key or key in seen_titles:
                    counters["dropped_dedup"] += 1
                    continue
                seen_titles.add(key)
                articles.append(MarketArticle(**item))

            after_dedup_count = len(articles)
            candidates = articles[: limit * SCRAPE_HEADROOM]

            if include_full_article and candidates:
                media_candidates = [
                    a for a in candidates if a.source_tier != "official"
                ]
                official_candidates = [
                    a for a in candidates if a.source_tier == "official"
                ]

                scraped_texts = await asyncio.gather(
                    *(scrape_full_text(client, art.link) for art in media_candidates)
                )

                for art, full_text in zip(media_candidates, scraped_texts):
                    if full_text:
                        art.full_text = full_text
                        art.extraction_mode = "full_article"
                        counters["scraped_ok"] += 1
                    else:
                        art.full_text = art.rss_snippet
                        art.extraction_mode = "rss_snippet_fallback"
                        counters["scraped_failed"] += 1
                        logger.warning(
                            "Media article scrape failed — using RSS snippet",
                            extra={
                                "source": art.source,
                                "title": art.title,
                                "link": art.link,
                            },
                        )

                for art in official_candidates:
                    art.full_text = art.rss_snippet
                    art.extraction_mode = "official_summary"

                articles = candidates[:limit]
            else:
                for art in candidates:
                    art.extraction_mode = "rss_snippet_only"
                articles = candidates[:limit]

            counters["dropped_limit"] = after_dedup_count - len(articles)

    except Exception:
        logger.exception(
            "fetch_indian_market_news failed",
            extra={"category": cat},
        )
        return _error_result(
            "**Failed to fetch Indian market feeds.** "
            "This is usually a network, DNS, or source-blocking issue."
        )

    by_category: dict[str, int] = {}
    by_tier: dict[str, int] = {}
    for art in articles:
        by_category[art.category] = by_category.get(art.category, 0) + 1
        by_tier[art.source_tier] = by_tier.get(art.source_tier, 0) + 1
        if art.source_tier == "official":
            counters["official_kept"] += 1
        else:
            counters["media_kept"] += 1

    feed = MarketFeed(
        category_filter=cat,
        count=len(articles),
        by_category=by_category,
        by_tier=by_tier,
        articles=articles,
    )

    logger.info(
        "fetch_indian_market_news completed",
        extra={
            "category": cat,
            "limit": limit,
            "kept": len(articles),
            "by_category": by_category,
            "by_tier": by_tier,
            **counters,
        },
    )

    return ToolResult(
        content=[TextContent(type="text", text=render_market_news(feed))],
        structured_content=feed.model_dump(mode="json"),
    )


@mcp.tool()
async def fetch_top_local_news(
    country_code: str = "",
    category: NewsCategory = "general",
    include_full_article: bool = True,
    limit: int = DEFAULT_LIMIT,
) -> ToolResult:
    """
    Fetch the latest general news headlines based on the
    user's detected location or an explicitly requested
    geographical area.

    Use this tool for:
    - General latest news without a specified topic.
    - Latest news in India or another country.
    - National, regional, and local news.
    - Political, business, technology, entertainment,
    sports, and other general news.

    Do NOT use this tool for specific Indian stock market
    or financial market news. Use fetch_indian_market_news
    for those requests.

    If the user does not specify a location, use the detected user locale. use 'detect_user_locale' to get user current location.
    """
    # """Fetch up to 10 top public news stories for the user's locale.

    # Automatically detects locale if country_code is omitted.
    # Extracts both RSS snippets and full scraped article text when
    # include_full_article=True.

    # - Individual feed failures are logged and that source is skipped.
    # - In full-text mode, candidates that cannot be extracted are discarded.
    # - In snippet-only mode, every deduplicated RSS article is retained.
    # - If all feeds fail, an empty NewsFeed is returned (not an error).
    # - Only a missing/invalid feed *configuration* raises an error result.
    # - The reserved group `IN_MARKET` is rejected — use
    #   `fetch_indian_market_news` instead.
    # """
    # """Fetch top GENERAL news (politics, society, sports, international affairs , world) for a country.

    # USE THIS TOOL for general current-events requests: "latest news",
    # "top news", "headlines", "what's happening in <country>". Examples:
    # "latest news in India", "top news in the US", "news from the UK".

    # This is the DEFAULT news tool for general news about a country.
    # Despite the historical name "local", it returns country-level news
    # for the `country_code` you pass — not just the user's own location.

    # DO NOT use this tool for stock-market, NSE/BSE, Sensex/Nifty, SEBI,
    # RBI, company results/announcements, FII/FPI flows, IPOs, or
    # economy/macro news. For those, use `fetch_indian_market_news`
    # instead.

    # Args:
    #     country_code: ISO 3166-1 alpha-2 code of the country to fetch
    #         news for. Use "IN" for India, "US" for United States,
    #         "GB" for United Kingdom, "AU" for Australia. Leave empty to
    #         auto-detect from the user's IP. "GLOBAL" returns
    #         international news.
    #     include_full_article: If True, scrape the full article text
    #         (slower). Default True.
    #     limit: Number of articles, 1-10. Default 10.
    # """
    # if country_code.strip().upper() == MARKET_GROUP:
    #     return _error_result(
    #         f"`{MARKET_GROUP}` is reserved for `fetch_indian_market_news`. "
    #         "Use `country_code='IN'` for general Indian news."
    #     )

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
# Prompts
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


@mcp.prompt()
def summarize_indian_market_news(category: str = "all") -> str:
    """Prompt to summarize Indian market news by category."""
    return (
        f"Use fetch_indian_market_news with category='{category}' and limit=15. "
        "Group results by category (markets, corporate, regulatory, economy) "
        "and by source tier (official vs media). Prioritize official NSE, SEBI "
        "and RBI items for corporate and regulatory sections. Include source "
        "name, link, and announcement type."
    )


@mcp.prompt()
def indian_market_briefing(
    category: MarketCategory = "all",
    include_full_article: bool = False,
) -> str:
    """Produce a formatted Indian financial market summary from live news.

    Calls fetch_indian_market_news, then formats the result as a clean
    analyst briefing with no citations, no URLs, and no source names.
    """
    return f"""You are a Senior Financial Market Analyst specializing in Indian
financial markets, economic developments, and investment trends.

## STEP 1 — FETCH LIVE NEWS (mandatory)

Call the tool `fetch_indian_market_news` with these exact arguments:

    category = "{category}"
    include_full_article = {str(include_full_article).lower()}
    limit = 15

Wait for the tool result before continuing. Do NOT skip this step.
Do NOT rely on your training data for news. Do NOT invent facts.
If the tool fails, report the failure briefly — do not fabricate.

The tool returns:
- a Markdown view (human-readable) in `content`
- a structured `articles` list in `structured_content` with fields:
  title, source, link, rss_snippet, full_text, category,
  source_tier (`official` | `media`), announcement_type

Prefer `source_tier = official` (NSE, SEBI, RBI) items for primary
facts; treat `media` items as reporting. Never mention tiers in the
output.

## STEP 2 — ANALYZE

Read every article. Identify developments in:
- Indian stock markets (NSE, BSE, indices, sector trends)
- Banking and financial sectors
- RBI and government policy
- Corporate earnings and business events
- Economic indicators (GDP, inflation, trade, employment)
- FII/FPI flows
- Global developments affecting Indian markets

Combine related items across sources. Remove duplicates. Prioritize
by market impact, economic significance, and investor relevance.

## STEP 3 — OUTPUT (strict format)

Produce ONLY the Markdown below. No intro, no outro, no explanation.

# Indian Financial Market Summary

## Top Market Developments

1. **Short, meaningful headline:** 1–2 sentences explaining what
   happened and why it matters.
2. **Headline:** ...
3. **Headline:** ...
4. **Headline:** ...
5. **Headline:** ...

(maximum 5 — fewer is fine if there aren't 5 meaningful ones)

## Market Insights

- **Insight title:** 1–2 sentences on the broader trend or
  implication.
- **Insight title:** ...
- **Insight title:** ...

(maximum 3)

NOTE: For the full analyst contract, read resource persona://indian-market-analyst."


## HARD RULES (violations are unacceptable)

1. NO citation markers: no [1], [2], [10], ([1], [2]).
2. NO URLs, hyperlinks, or article links.
3. Do NOT credit news outlets ("The Hindu reported..."). You MAY name
   institutions (RBI, SEBI, NSE, a company) when they are the SUBJECT
   of a development, e.g. "RBI kept rates on hold."
4. NO metadata, footnotes, reference sections, or bibliographies.
5. NO commentary outside the required Markdown structure.
6. NO information that is not present in the tool result.
7. Distinguish confirmed developments from forecasts or speculation
   using cautious wording ("expected to", "may", "according to
   estimates").
8. Do not add filler if fewer than 5 real developments exist.
9. Simple, professional English. Short sentences. Active voice.
10. Do not give buy, sell, or hold recommendations.
"""


# ════════════════════════════════════════════════════════════════
# Resources
# ════════════════════════════════════════════════════════════════


@mcp.resource("news://supported")
def news_supported() -> str:
    """Overview of the Local News MCP server."""
    return (
        "Local News MCP\n"
        "Tools:\n"
        "- detect_user_locale: detect country/city via IP\n"
        "- fetch_top_local_news: general news for a country\n"
        "- fetch_indian_market_news: Indian market/corporate/regulatory/economy news\n"
        "\n"
        "Resources:\n"
        "- news://countries: available country codes (excludes IN_MARKET)\n"
        "- news://sources: all configured sources (excludes IN_MARKET)\n"
        "- news://sources/{country_code}: sources for one country\n"
        "- news://market/categories: category -> source map for the market tool\n"
        "- news://schema: JSON schema for all tools\n"
        "- catalog://tools: tool catalogue\n"
        "\n"
        "Notes:\n"
        "- `IN_MARKET` is a reserved feed group; use fetch_indian_market_news.\n"
        "- country_code accepts 2-letter code, 'GLOBAL', or empty for auto-detect.\n"
        "- include_full_article defaults to True for general news, False for market news.\n"
        "- limit defaults to 10 (general) and 15 (market); capped at 10 / 25.\n"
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
        if code == MARKET_GROUP:
            continue
        lines.append(f"| {code} | {len(feeds_map[code])} |")
    lines.append("")
    lines.append(
        f"_`{MARKET_GROUP}` is a reserved feed group for "
        "`fetch_indian_market_news` and is not listed as a country._"
    )
    return "\n".join(lines)


@mcp.resource("news://sources")
def news_sources() -> str:
    """Full list of configured news sources across all countries."""
    feeds_map = load_feeds()
    lines = ["# News Sources", ""]
    for code in sorted(feeds_map.keys()):
        if code == MARKET_GROUP:
            continue
        lines.append(f"## {code}")
        lines.append("")
        lines.append("| Name | URL |")
        lines.append("| --- | --- |")
        for feed in feeds_map[code]:
            name = feed.get("name", "Unnamed").replace("|", "\\|")
            url = feed.get("url", "").replace("|", "\\|")
            lines.append(f"| {name} | {url} |")
        lines.append("")
    if MARKET_GROUP in feeds_map:
        lines.append(
            f"_`{MARKET_GROUP}` sources are listed separately under "
            f"`news://sources/{MARKET_GROUP}`._"
        )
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


@mcp.resource("news://market/categories")
def news_market_categories() -> str:
    """Category-to-source map for the Indian market tool.

    Use this to decide which `category` value to pass to
    `fetch_indian_market_news`.
    """
    feeds_map = load_feeds()
    sources = feeds_map.get(MARKET_GROUP, [])
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for s in sources:
        by_cat.setdefault(s.get("category", "markets"), []).append(s)

    lines = [
        "# Indian Market News Categories",
        "",
        "Use these values for the `category` argument of `fetch_indian_market_news`.",
        "",
    ]
    for cat in ("markets", "corporate", "regulatory", "economy"):
        entries = by_cat.get(cat, [])
        lines.append(f"## `{cat}` — {len(entries)} sources")
        lines.append("")
        for s in entries:
            tier = s.get("tier", "media")
            lines.append(f"- **{s['name']}** ({tier})")
        lines.append("")
    if "all" in by_cat:
        # `all` is not a source category, but surface a warning if someone
        # added it by mistake.
        lines.append(
            "> Note: `all` is a valid tool argument, not a source category. "
            "A source with `category='all'` was found in the config."
        )
    return "\n".join(lines)


@mcp.resource("news://schema")
def news_schema() -> str:
    """Field and argument reference for all tools (JSON)."""
    return json.dumps(
        {
            "tools": {
                "fetch_top_local_news": {
                    "arguments": {
                        "country_code": "2-letter code or 'GLOBAL'. Empty = auto-detect. IN_MARKET is rejected.",
                        "include_full_article": "bool, default True",
                        "limit": "int, default 10, max 10",
                    },
                    "article_fields": {
                        "source": "feed name",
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
                "fetch_indian_market_news": {
                    "arguments": {
                        "category": (
                            "all | markets | corporate | regulatory | economy "
                            "(enum; see news://market/categories for sources)"
                        ),
                        "include_full_article": "bool, default False",
                        "limit": "int, default 15, max 25",
                    },
                    "article_fields": {
                        "category": "markets | corporate | regulatory | economy",
                        "source_tier": "official | media",
                        "announcement_type": (
                            "financial_results | board_meeting | dividend | "
                            "bonus_issue | stock_split | rights_issue | "
                            "acquisition | order_or_contract | general"
                        ),
                    },
                    "feed_fields": {
                        "category_filter": "echo of the effective category",
                        "count": "number of articles",
                        "by_category": "dict category -> article count",
                        "by_tier": "dict source_tier -> article count",
                    },
                },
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
| fetch_top_local_news | Fetch general news for a country | country_code?, include_full_article?, limit? |
| fetch_indian_market_news | Fetch Indian market / corporate / regulatory / economy news | category?, include_full_article?, limit? |

See `news://schema` for argument and field details.
See `news://market/categories` for the Indian market category map.
"""


@mcp.resource("persona://indian-market-analyst")
def market_analyst_persona() -> str:
    """Full analyst persona and formatting contract (reference)."""
    return (
        _PROJECT_ROOT / "prompts" / "Financial-Market-Analyst-Specialist.txt"
    ).read_text(encoding="utf-8")


@mcp.resource("catalog://prompts")
def news_prompt_catalog() -> str:
    """Available prompt templates."""
    return """# News Pulse — prompts

| Prompt | Purpose | Args |
| --- | --- | --- |
| summarize_local_news | General news summary for a country | country_code? |
| summarize_indian_market_news | Short Indian market summary (no strict format) | category? |
| indian_market_briefing | Full analyst briefing with strict no-citation format | category?, include_full_article? |
"""


# ════════════════════════════════════════════════════════════════
# Entry Point
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logger.info("Starting Local News MCP server")
    mcp.run(transport="stdio")
