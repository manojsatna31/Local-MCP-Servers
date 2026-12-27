"""Tests for the Local News MCP server resources.

Resources read from FEEDS_PATH via load_feeds(), so tests use the
`news_server` fixture which monkeypatches FEEDS_PATH to a 6-feed temp JSON.
"""

import inspect
import json

NEWS_RESOURCES = [
    "news_supported",
    "news_countries",
    "news_sources",
    "news_sources_by_country",
    "news_schema",
    "news_tool_catalog",
]


# ════════════════════════════════════════════════════════════════
# Decorator sanity
# ════════════════════════════════════════════════════════════════


def test_news_resources_are_callable():
    from mcp_servers import news_pulse_mcp as s

    for name in NEWS_RESOURCES:
        assert callable(getattr(s, name)), f"{name} not callable"


def test_news_resources_are_sync():
    """All news resources are sync — they read a small JSON file."""
    from mcp_servers import news_pulse_mcp as s

    for name in NEWS_RESOURCES:
        fn = getattr(s, name)
        assert not inspect.iscoroutinefunction(fn), (
            f"{name} should be sync — JSON file read is instant"
        )


# ════════════════════════════════════════════════════════════════
# news://supported
# ════════════════════════════════════════════════════════════════


def test_supported_lists_tools():
    from mcp_servers import news_pulse_mcp as s

    text = s.news_supported()
    assert "Local News MCP" in text
    assert "detect_user_locale" in text
    assert "fetch_top_local_news" in text


def test_supported_lists_options():
    from mcp_servers import news_pulse_mcp as s

    text = s.news_supported()
    assert "country_code" in text
    assert "include_full_article" in text
    assert "limit" in text
    assert "news://countries" in text


# ════════════════════════════════════════════════════════════════
# news://countries
# ════════════════════════════════════════════════════════════════


def test_countries_lists_all_codes(news_server):
    text = news_server.news_countries()
    assert "# News Feed Countries" in text
    assert "| Code | Feeds |" in text
    for code in ("IN", "US", "GLOBAL"):
        assert code in text


def test_countries_includes_feed_counts(news_server):
    """IN has 6 feeds, US has 1, GLOBAL has 1 in _NEWS_TEST_FEEDS."""
    text = news_server.news_countries()
    assert "| IN | 6 |" in text
    assert "| US | 1 |" in text
    assert "| GLOBAL | 1 |" in text


def test_countries_sorted(news_server):
    """Output is sorted by country code alphabetically."""
    text = news_server.news_countries()
    # GLOBAL comes first alphabetically, then IN, then US
    global_pos = text.index("GLOBAL")
    in_pos = text.index("IN")
    us_pos = text.index("US")
    assert global_pos < in_pos < us_pos


# ════════════════════════════════════════════════════════════════
# news://sources
# ════════════════════════════════════════════════════════════════


def test_sources_full_list(news_server):
    text = news_server.news_sources()
    assert "# News Sources" in text
    assert "## IN" in text
    assert "## US" in text
    assert "## GLOBAL" in text


def test_sources_includes_all_names(news_server):
    text = news_server.news_sources()
    # All 6 IN sources from _NEWS_TEST_FEEDS
    for src in ("Source A", "Source B", "Source C", "Source D", "Source E", "Source F"):
        assert src in text
    assert "US Source" in text
    assert "Global Source" in text


def test_sources_includes_urls(news_server):
    text = news_server.news_sources()
    assert "https://a.example/rss" in text
    assert "https://us.example/rss" in text
    assert "https://global.example/rss" in text


# ════════════════════════════════════════════════════════════════
# news://sources/{country_code}
# ════════════════════════════════════════════════════════════════


def test_sources_by_country_valid(news_server):
    text = news_server.news_sources_by_country("IN")
    assert "# Sources for IN" in text
    assert "Source A" in text
    assert "Source F" in text
    # US sources should NOT appear in the IN-only output
    assert "US Source" not in text
    assert "https://us.example/rss" not in text


def test_sources_by_country_case_insensitive(news_server):
    upper = news_server.news_sources_by_country("IN")
    lower = news_server.news_sources_by_country("in")
    assert upper == lower


def test_sources_by_country_whitespace_trimmed(news_server):
    a = news_server.news_sources_by_country("IN")
    b = news_server.news_sources_by_country("  IN  ")
    assert a == b


def test_sources_by_country_unknown(news_server):
    text = news_server.news_sources_by_country("ZZ")
    assert "Unknown country" in text
    assert "ZZ" in text
    # Lists the available codes
    assert "IN" in text
    assert "GLOBAL" in text


# ════════════════════════════════════════════════════════════════
# news://schema
# ════════════════════════════════════════════════════════════════


def test_schema_is_valid_json():
    from mcp_servers import news_pulse_mcp as s

    text = s.news_schema()
    data = json.loads(text)  # must parse
    assert data["tool"] == "fetch_top_local_news"


def test_schema_describes_arguments():
    from mcp_servers import news_pulse_mcp as s

    data = json.loads(s.news_schema())
    assert "country_code" in data["arguments"]
    assert "include_full_article" in data["arguments"]
    assert "limit" in data["arguments"]
    for key in ("country_code", "include_full_article", "limit"):
        assert isinstance(data["arguments"][key], str)
        assert len(data["arguments"][key]) > 5


def test_schema_describes_article_fields():
    from mcp_servers import news_pulse_mcp as s

    data = json.loads(s.news_schema())
    for field in (
        "source",
        "title",
        "link",
        "published",
        "rss_snippet",
        "full_text",
        "extraction_mode",
    ):
        assert field in data["article_fields"], f"missing {field}"
        assert isinstance(data["article_fields"][field], str)


# ════════════════════════════════════════════════════════════════
# catalog://tools
# ════════════════════════════════════════════════════════════════


def test_tool_catalog_lists_tools():
    from mcp_servers import news_pulse_mcp as s

    text = s.news_tool_catalog()
    assert "detect_user_locale" in text
    assert "fetch_top_local_news" in text


def test_tool_catalog_mentions_schema_resource():
    from mcp_servers import news_pulse_mcp as s

    text = s.news_tool_catalog()
    assert "news://schema" in text


# ════════════════════════════════════════════════════════════════
# Cross-cutting — every resource returns a non-empty string
# ════════════════════════════════════════════════════════════════


def test_all_resources_return_nonempty_strings(news_server):
    texts = [
        news_server.news_supported(),
        news_server.news_countries(),
        news_server.news_sources(),
        news_server.news_sources_by_country("IN"),
        news_server.news_schema(),
        news_server.news_tool_catalog(),
    ]
    for text in texts:
        assert isinstance(text, str)
        assert len(text) > 20
