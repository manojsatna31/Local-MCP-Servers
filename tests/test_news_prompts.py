"""Tests for the news server's summarize_local_news prompt."""

import inspect


def test_prompt_is_callable():
    from mcp_servers import news_pulse_mcp as s

    assert callable(s.summarize_local_news)


def test_prompt_is_sync():
    from mcp_servers import news_pulse_mcp as s

    assert not inspect.iscoroutinefunction(s.summarize_local_news)


def test_prompt_no_country():
    from mcp_servers import news_pulse_mcp as s

    text = s.summarize_local_news()
    assert "my current location" in text
    assert "fetch_top_local_news" in text
    assert "include_full_article=True" in text
    assert "limit=10" in text


def test_prompt_with_country():
    from mcp_servers import news_pulse_mcp as s

    text = s.summarize_local_news("IN")
    assert "country code 'IN'" in text
    assert "my current location" not in text


def test_prompt_mentions_output_shape():
    from mcp_servers import news_pulse_mcp as s

    text = s.summarize_local_news("IN")
    assert "2-3 sentence summary" in text
    assert "source name and link" in text
    assert "group" in text.lower()


def test_prompt_length():
    from mcp_servers import news_pulse_mcp as s

    assert len(s.summarize_local_news("IN")) > 100
