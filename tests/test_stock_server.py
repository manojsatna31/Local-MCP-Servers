"""Offline tests for mcp_servers/indian_stock_market_mcp.py — yfinance mocked."""

import pandas as pd
import pytest


# ── _finite helper tests (no mocking needed) ──

def test_finite_handles_nan():
    from mcp_servers.indian_stock_market_mcp import _finite
    assert _finite(float("nan")) is None


def test_finite_handles_inf():
    from mcp_servers.indian_stock_market_mcp import _finite
    assert _finite(float("inf")) is None
    assert _finite(float("-inf")) is None


def test_finite_handles_none():
    from mcp_servers.indian_stock_market_mcp import _finite
    assert _finite(None) is None


def test_finite_handles_normal_float():
    from mcp_servers.indian_stock_market_mcp import _finite
    assert _finite(100.5) == 100.5


def test_finite_handles_string():
    from mcp_servers.indian_stock_market_mcp import _finite
    assert _finite("not a number") is None


# ── Tool tests (with fake yfinance) ──


async def test_get_stock_quote(stock_tools, fake_yfinance):
    result = await stock_tools["get_stock_quote"](symbol="TEST")
    sc = result.structured_content
    assert sc["symbol"] == "TEST"
    assert sc["exchange"] == "NSE"
    # 5 rows: last close 105, prev close 104
    assert sc["price"] == 105.0
    assert sc["prev_close"] == 104.0
    assert sc["day_change"] == 1.0
    assert sc["day_high"] == 106.0
    assert sc["day_low"] == 103.0
    assert "## TEST (NSE)" in result.content[0].text


async def test_get_stock_quote_handles_nan_price(
        stock_tools, monkeypatch, stock_server
):
    """NaN in yfinance response → readable error, no crash."""
    class BadTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, period="1mo", interval="1d"):
            return pd.DataFrame(
                {"Open": [100.0], "High": [102.0], "Low": [99.0],
                 "Close": [float("nan")], "Volume": [1000]},
                index=pd.date_range("2024-01-01", periods=1),
            )

        @property
        def info(self):
            return {}

        @property
        def fast_info(self):
            return {}

    monkeypatch.setattr(stock_server.yf, "Ticker", BadTicker)
    result = await stock_tools["get_stock_quote"](symbol="TEST")
    assert result.structured_content is None
    assert "Incomplete quote data" in result.content[0].text


async def test_get_stock_history(stock_tools, fake_yfinance):
    result = await stock_tools["get_stock_history"](
        symbol="TEST", period="5d", interval="1d", limit=5
    )
    sc = result.structured_content
    assert sc["symbol"] == "TEST"
    assert sc["period"] == "5d"
    assert sc["interval"] == "1d"
    assert len(sc["rows"]) == 5
    assert sc["rows"][0]["close"] == 101.0


async def test_get_stock_news(stock_tools, fake_yfinance):
    result = await stock_tools["get_stock_news"](symbol="TEST")
    sc = result.structured_content
    assert sc["symbol"] == "TEST"
    assert len(sc["items"]) == 2
    assert sc["items"][0]["title"] == "Test Headline 1"
    assert sc["items"][0]["source"] == "TestSource"


async def test_get_company_info(stock_tools, fake_yfinance):
    result = await stock_tools["get_company_info"](symbol="TEST")
    sc = result.structured_content
    assert sc["name"] == "Test Company Ltd"
    assert sc["sector"] == "Technology"
    assert sc["dividend_yield_pct"] == pytest.approx(2.0, abs=0.1)


async def test_get_key_stats(stock_tools, fake_yfinance):
    result = await stock_tools["get_key_stats"](symbol="TEST")
    sc = result.structured_content
    assert sc["pe_trailing"] == 25.5
    assert sc["roe_pct"] == pytest.approx(20.0, abs=0.1)


async def test_get_index_valid_alias(stock_tools, fake_yfinance):
    result = await stock_tools["get_index"](index_name="NIFTY50")
    sc = result.structured_content
    assert sc["index_name"] == "NIFTY50"
    assert sc["ticker"] == "^NSEI"
    assert sc["current"] == 105.0
    assert sc["previous_close"] == 104.0


async def test_get_index_unknown_returns_error(stock_tools, fake_yfinance):
    result = await stock_tools["get_index"](index_name="NOPE")
    assert result.structured_content is None
    assert "Unknown index" in result.content[0].text


async def test_get_index_accepts_raw_ticker(stock_tools, fake_yfinance):
    result = await stock_tools["get_index"](index_name="^NSEI")
    sc = result.structured_content
    assert sc["ticker"] == "^NSEI"


async def test_get_corporate_actions(stock_tools, fake_yfinance):
    result = await stock_tools["get_corporate_actions"](
        symbol="TEST", limit=10
    )
    sc = result.structured_content
    assert sc["symbol"] == "TEST"
    assert len(sc["events"]) == 2
    assert sc["total_dividends"] == pytest.approx(8.0)


async def test_get_corporate_actions_empty(
        stock_tools, monkeypatch, stock_server
):
    class EmptyActionsTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        @property
        def actions(self):
            return pd.DataFrame()

    monkeypatch.setattr(stock_server.yf, "Ticker", EmptyActionsTicker)
    result = await stock_tools["get_corporate_actions"](symbol="TEST")
    sc = result.structured_content
    assert sc["events"] == []
    assert sc["total_dividends"] == 0.0