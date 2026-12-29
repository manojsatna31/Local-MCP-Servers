"""
Pydantic models and markdown renderers for the Local News MCP server.

Design mirrors model/stock_models.py and model/college_models.py:
- Models are pure data
- Renderers are pure functions: model → markdown string
- The server builds a model, passes it to the renderer for `content`
  and `model_dump(mode="json")` for `structured_content`
"""

from __future__ import annotations

import math
import re
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic import BaseModel

MarketCategory = Literal["all", "markets", "corporate", "regulatory", "economy"]
MarketTier = Literal["official", "media"]
AnnouncementType = Literal[
    "financial_results",
    "board_meeting",
    "dividend",
    "bonus_issue",
    "stock_split",
    "rights_issue",
    "acquisition",
    "order_or_contract",
    "general",
]
# ════════════════════════════════════════════════════════════════
# Safe serialisation helpers
# ════════════════════════════════════════════════════════════════


def _strip_non_finite(obj):
    """Recursively replace NaN/Inf floats with None, decode bytes."""
    if isinstance(obj, dict):
        return {k: _strip_non_finite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_non_finite(v) for v in obj]
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


class _SafeModel(BaseModel):
    """Base model that strips NaN/Inf and bytes during serialisation.

    All news fields are strings today, but a future source may return
    numbers (e.g. read counts). This guarantees JSON serialisation can
    never crash on the wire.
    """

    def model_dump(self, *args, **kwargs):
        return _strip_non_finite(super().model_dump(*args, **kwargs))


# ════════════════════════════════════════════════════════════════
# Models
# ════════════════════════════════════════════════════════════════


class LocaleInfo(_SafeModel):
    """User location detected via IP lookup."""

    country_code: str
    country: str
    region: str = ""
    city: str = ""


class NewsArticle(_SafeModel):
    """A single news story — from RSS + optional full-article scrape."""

    source: str
    title: str
    link: str = ""
    published: str = ""
    rss_snippet: str = ""
    full_text: str = ""
    # "full_article" | "rss_snippet_fallback" | "rss_snippet_only"
    extraction_mode: str = ""


class NewsFeed(_SafeModel):
    """A batch of articles returned by `fetch_top_local_news`."""

    country_code: str
    count: int
    articles: list[NewsArticle]


# ════════════════════════════════════════════════════════════════
# Markdown renderers
# ════════════════════════════════════════════════════════════════

_FOOTER = (
    "\n---\n"
    "*News sourced from public RSS feeds and full-article extraction. "
    "Content may be truncated for LLM context safety.*"
)


def _md_escape(v: str) -> str:
    """Escape pipe characters and newlines so values don't break tables."""
    return str(v).replace("|", "\\|").replace("\n", " ")


def render_locale(locale: LocaleInfo) -> str:
    """Markdown summary of a `LocaleInfo`."""
    lines = [
        "## Your Detected Location",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Country | {_md_escape(locale.country)} |",
        f"| Country Code | {locale.country_code} |",
        f"| Region | {_md_escape(locale.region) if locale.region else 'N/A'} |",
        f"| City | {_md_escape(locale.city) if locale.city else 'N/A'} |",
    ]
    return "\n".join(lines)


def render_news(feed: NewsFeed) -> str:
    """Markdown summary + detailed sections for a `NewsFeed`.

    Structure:
    - Heading with country code + story count
    - Compact index table (source / title / mode / link)
    - One detail section per article with body text
    """
    if not feed.articles:
        return (
            f"## Top News for {feed.country_code}\n\n"
            "_No articles available. All configured feeds failed to respond, "
            "or the source list for this country is empty._"
        )

    # lines = [
    #     f"## Top News for {feed.country_code} — {feed.count} stories",
    #     "",
    #     "| # | Source | Title | Mode | Link |",
    #     "| --- | --- | --- | --- | --- |",
    # ]
    lines = [
        "",
        "---",
        "",
        f"### Top News for {feed.country_code} — {feed.count} stories",
        "",
        "---",
        "",
    ]

    # for i, art in enumerate(feed.articles, 1):
    #     link_cell = f"[read]({art.link})" if art.link else "—"
    #     lines.append(
    #         f"| {i} | {_md_escape(art.source)} | {_md_escape(art.title)} | "
    #         f"{art.extraction_mode or '—'} | {link_cell} |"
    #     )

    # lines.append("")
    # lines.append("---")
    # lines.append("")

    for i, art in enumerate(feed.articles, 1):
        lines.append(f"#### {i}. {art.title}")
        lines.append("")
        # lines.append(f"**Source:** {art.source}  ")
        # lines.append(f"**Published:** {art.published or 'N/A'}  ")
        # lines.append(f"**Mode:** {art.extraction_mode or 'N/A'}  ")
        # if art.link:
        # lines.append(f"**Link:** {art.link}")
        lines.append("")
        body = art.full_text or art.rss_snippet or "_No content available._"
        lines.append(body)
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines) + _FOOTER

class MarketArticle(NewsArticle):
    """News article enriched with category, source tier, and announcement type."""

    category: MarketCategory = Field(
        default="markets",
        description="Section: markets | corporate | regulatory | economy.",
    )
    source_tier: MarketTier = Field(
        default="media",
        description="official = NSE/SEBI/RBI; media = news outlet.",
    )
    announcement_type: AnnouncementType = Field(
        default="general",
        description=(
            "Classification from the title. Prioritize financial_results "
            "> board_meeting > dividend for corporate queries."
        ),
    )


class MarketFeed(BaseModel):
    """Filtered collection of articles for the Indian market feed."""

    country_code: str = Field(default="IN", description="Always IN.")
    market: str = Field(default="IN_MARKET", description="Feed group.")
    category_filter: MarketCategory = Field(
        default="all",
        description="Effective category after normalization (echo of input).",
    )
    count: int = Field(description="Number of articles returned.")
    by_category: dict[str, int] = Field(
        default_factory=dict,
        description="Article count per category in this response.",
    )
    by_tier: dict[str, int] = Field(
        default_factory=dict,
        description="Article count per source tier: official / media.",
    )
    articles: list[MarketArticle] = Field(
        default_factory=list,
        description="Interleaved, deduped articles.",
    )


def render_market_news(feed: MarketFeed) -> str:
    """Render an Indian market feed as readable Markdown."""
    lines = [
        "---",
        "",
        "### Indian Market News",
        "",
        "---",
        "",
    ]
    # lines = [
    #     "# Indian Market News",
    #     "",
    #     f"Category filter: `{feed.category_filter}`",
    #     f"Articles: {feed.count}",
    #     f"By category: {feed.by_category}",
    #     f"By tier: {feed.by_tier}",
    #     "",
    # ]
    for art in feed.articles:
        lines.append(f"### {art.title} [{art.source}]({art.link})")
        # lines.append(f"- Source: {art.source} ({art.source_tier})")
        # lines.append(f"- Category: {art.category}")
        # lines.append(f"- Type: {art.announcement_type}")
        # lines.append(f"- Link: {art.link}")
        lines.append("")
        lines.append(art.full_text or art.rss_snippet or "")
        lines.append("")
    return "\n".join(lines)


# ── Ordered, word-boundary announcement classifier ──
_ANNOUNCEMENT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "financial_results",
        re.compile(
            r"\b(?:financial\s+results?|q[1-4]\s+results?|results\s+for\s+the\s+quarter)\b",
            re.IGNORECASE,
        ),
    ),
    ("dividend", re.compile(r"\bdividend\b", re.IGNORECASE)),
    ("bonus_issue", re.compile(r"\bbonus\s+(?:issue|share)", re.IGNORECASE)),
    ("stock_split", re.compile(r"\b(?:stock\s+)?split\b", re.IGNORECASE)),
    ("rights_issue", re.compile(r"\brights?\s+issue\b", re.IGNORECASE)),
    ("board_meeting", re.compile(r"\bboard\s+meeting\b", re.IGNORECASE)),
    (
        "acquisition",
        re.compile(r"\b(?:acquisition|merger|amalgamation)\b", re.IGNORECASE),
    ),
    (
        "order_or_contract",
        re.compile(
            r"\b(?:new\s+order|order\s+win|bags?\s+order|contract\s+award|letter\s+of\s+award)\b",
            re.IGNORECASE,
        ),
    ),
)


def classify_announcement_type(title: str) -> AnnouncementType:
    """Classify a headline using ordered, word-boundary regex patterns."""
    t = title or ""
    for label, pattern in _ANNOUNCEMENT_PATTERNS:
        if pattern.search(t):
            return label  # type: ignore[return-value]
    return "general"


def enrich_market_item(
    item: dict[str, Any],
    source_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Copy a feed item and attach normalized market metadata."""
    enriched = dict(item)
    enriched["category"] = source_cfg.get("category", "markets")
    enriched["source_tier"] = source_cfg.get("tier", "media")
    enriched["announcement_type"] = classify_announcement_type(item.get("title", ""))
    return enriched
