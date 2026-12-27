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

from pydantic import BaseModel

# ════════════════════════════════════════════════════════════════
# Safe-serialisation helper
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
    """Base model that strips NaN/Inf and bytes on serialisation.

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

    lines = [
        f"## Top News for {feed.country_code} — {feed.count} stories",
        "",
        "| # | Source | Title | Mode | Link |",
        "| --- | --- | --- | --- | --- |",
    ]

    for i, art in enumerate(feed.articles, 1):
        link_cell = f"[read]({art.link})" if art.link else "—"
        lines.append(
            f"| {i} | {_md_escape(art.source)} | {_md_escape(art.title)} | "
            f"{art.extraction_mode or '—'} | {link_cell} |"
        )

    lines.append("")
    lines.append("---")
    lines.append("")

    for i, art in enumerate(feed.articles, 1):
        lines.append(f"### {i}. {art.title}")
        lines.append("")
        lines.append(f"**Source:** {art.source}  ")
        lines.append(f"**Published:** {art.published or 'N/A'}  ")
        lines.append(f"**Mode:** {art.extraction_mode or 'N/A'}  ")
        if art.link:
            lines.append(f"**Link:** {art.link}")
        lines.append("")
        body = art.full_text or art.rss_snippet or "_No content available._"
        lines.append(body)
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines) + _FOOTER
