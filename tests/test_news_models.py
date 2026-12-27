"""Pure unit tests for model/news_models.py — no I/O, no mocks."""

from model.news_models import (
    LocaleInfo,
    NewsArticle,
    NewsFeed,
    _md_escape,
    _strip_non_finite,
    render_locale,
    render_news,
)

# ════════════════════════════════════════════════════════════════
# _strip_non_finite
# ════════════════════════════════════════════════════════════════


def test_strip_non_finite_replaces_nan():
    assert _strip_non_finite({"a": float("nan")}) == {"a": None}


def test_strip_non_finite_replaces_inf():
    assert _strip_non_finite({"a": float("inf")}) == {"a": None}
    assert _strip_non_finite({"a": float("-inf")}) == {"a": None}


def test_strip_non_finite_handles_lists():
    assert _strip_non_finite([1.0, float("nan"), 2.0]) == [1.0, None, 2.0]


def test_strip_non_finite_handles_nested():
    data = {"a": [{"b": float("nan")}], "c": float("inf")}
    assert _strip_non_finite(data) == {"a": [{"b": None}], "c": None}


def test_strip_non_finite_decodes_bytes():
    assert _strip_non_finite(b"hello") == "hello"


def test_strip_non_finite_passes_primitives():
    assert _strip_non_finite("text") == "text"
    assert _strip_non_finite(42) == 42
    assert _strip_non_finite(True) is True
    assert _strip_non_finite(None) is None


# ════════════════════════════════════════════════════════════════
# _md_escape
# ════════════════════════════════════════════════════════════════


def test_md_escape_pipe():
    assert _md_escape("a|b") == "a\\|b"


def test_md_escape_newline():
    assert _md_escape("line1\nline2") == "line1 line2"


def test_md_escape_combined():
    assert _md_escape("a|b\nc") == "a\\|b c"


# ════════════════════════════════════════════════════════════════
# LocaleInfo + render_locale
# ════════════════════════════════════════════════════════════════


def test_locale_info_defaults():
    l = LocaleInfo(country_code="IN", country="India")
    assert l.region == ""
    assert l.city == ""


def test_render_locale_basic():
    l = LocaleInfo(
        country_code="IN",
        country="India",
        region="Telangana",
        city="Hyderabad",
    )
    md = render_locale(l)
    assert "## Your Detected Location" in md
    assert "India" in md
    assert "IN" in md
    assert "Telangana" in md
    assert "Hyderabad" in md


def test_render_locale_missing_region_city():
    l = LocaleInfo(country_code="GLOBAL", country="Global")
    md = render_locale(l)
    assert "GLOBAL" in md
    assert "| Region | N/A |" in md
    assert "| City | N/A |" in md


def test_render_locale_escapes_pipe_in_country():
    l = LocaleInfo(
        country_code="XX",
        country="a|b",
        region="",
        city="",
    )
    md = render_locale(l)
    assert "a\\|b" in md


# ════════════════════════════════════════════════════════════════
# NewsArticle + NewsFeed
# ════════════════════════════════════════════════════════════════


def test_news_article_defaults():
    a = NewsArticle(source="X", title="T")
    assert a.link == ""
    assert a.published == ""
    assert a.rss_snippet == ""
    assert a.full_text == ""
    assert a.extraction_mode == ""


def test_news_feed_requires_country_code():
    feed = NewsFeed(country_code="IN", count=0, articles=[])
    assert feed.country_code == "IN"
    assert feed.count == 0
    assert feed.articles == []


# ════════════════════════════════════════════════════════════════
# render_news
# ════════════════════════════════════════════════════════════════


def test_render_news_empty_feed():
    feed = NewsFeed(country_code="IN", count=0, articles=[])
    md = render_news(feed)
    assert "Top News for IN" in md
    assert "No articles available" in md
    assert "feeds failed" in md.lower()


def test_render_news_single_article():
    feed = NewsFeed(
        country_code="IN",
        count=1,
        articles=[
            NewsArticle(
                source="The Hindu",
                title="Big story",
                link="https://example.com/1",
                published="Sun, 27 Dec 2026",
                full_text="Full body text of the article.",
                extraction_mode="full_article",
            )
        ],
    )
    md = render_news(feed)
    assert "## Top News for IN — 1 stories" in md
    assert "### 1. Big story" in md
    assert "**Source:** The Hindu" in md
    assert "**Mode:** full_article" in md
    assert "**Link:** https://example.com/1" in md
    assert "Full body text of the article." in md
    # Index table row
    assert "| 1 | The Hindu | Big story | full_article |" in md


def test_render_news_multiple_articles():
    feed = NewsFeed(
        country_code="US",
        count=2,
        articles=[
            NewsArticle(
                source="A",
                title="One",
                full_text="First body",
                extraction_mode="full_article",
            ),
            NewsArticle(
                source="B",
                title="Two",
                full_text="Second body",
                extraction_mode="full_article",
            ),
        ],
    )
    md = render_news(feed)
    assert "## Top News for US — 2 stories" in md
    assert "### 1. One" in md
    assert "### 2. Two" in md
    assert "First body" in md
    assert "Second body" in md


def test_render_news_uses_full_text_over_snippet():
    feed = NewsFeed(
        country_code="IN",
        count=1,
        articles=[
            NewsArticle(
                source="X",
                title="T",
                rss_snippet="SNIPPET CONTENT",
                full_text="FULL ARTICLE CONTENT",
                extraction_mode="full_article",
            )
        ],
    )
    md = render_news(feed)
    assert "FULL ARTICLE CONTENT" in md
    # Snippet still appears in the index table? No — index table has title/mode/link only.
    # Body text should be full_text, not snippet.
    assert md.count("SNIPPET CONTENT") == 0


def test_render_news_falls_back_to_snippet_when_full_text_empty():
    feed = NewsFeed(
        country_code="IN",
        count=1,
        articles=[
            NewsArticle(
                source="X",
                title="T",
                rss_snippet="SNIPPET FALLBACK",
                full_text="",
                extraction_mode="rss_snippet_fallback",
            )
        ],
    )
    md = render_news(feed)
    assert "SNIPPET FALLBACK" in md


def test_render_news_handles_empty_link():
    feed = NewsFeed(
        country_code="IN",
        count=1,
        articles=[
            NewsArticle(
                source="X",
                title="T",
                link="",
                full_text="body",
                extraction_mode="full_article",
            )
        ],
    )
    md = render_news(feed)
    # Link cell is "—" in the index table
    assert "| — |" in md
    # No **Link:** line in the detail section
    assert "**Link:**" not in md


def test_render_news_escapes_pipes_in_title():
    feed = NewsFeed(
        country_code="IN",
        count=1,
        articles=[
            NewsArticle(
                source="X",
                title="Breaking | Big | News",
                full_text="body",
                extraction_mode="full_article",
            )
        ],
    )
    md = render_news(feed)
    assert "Breaking \\| Big \\| News" in md


def test_render_news_includes_footer():
    feed = NewsFeed(
        country_code="IN", count=1, articles=[NewsArticle(source="X", title="T")]
    )
    md = render_news(feed)
    assert "News sourced from public RSS feeds" in md
    assert "truncated for LLM context safety" in md
