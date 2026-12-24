"""Pure unit tests for model/stock_models.py — no I/O, no mocks needed."""

from model.stock_models import (
    CompanyInfo,
    CorporateActionRow,
    CorporateActions,
    IndexQuote,
    KeyStats,
    StockHistory,
    StockHistoryRow,
    StockNews,
    StockNewsItem,
    StockQuote,
    _num,
    _pct,
    format_inr,
    render_company_info,
    render_corporate_actions,
    render_history,
    render_index,
    render_key_stats,
    render_news,
    render_quote,
)


def test_format_inr_none():
    assert format_inr(None) == "N/A"


def test_format_inr_value():
    assert format_inr(1234.5) == "₹1,234.50"
    assert format_inr(0) == "₹0.00"


def test_format_inr_non_numeric():
    assert format_inr("abc") == "N/A"


def test_pct_none():
    assert _pct(None) == "N/A"


def test_pct_value():
    assert _pct(1.92) == "1.92%"


def test_num_none():
    assert _num(None) == "N/A"


def test_render_quote_happy():
    q = StockQuote(
        symbol="TCS", exchange="NSE",
        price=3500.0, prev_close=3450.0,
        day_change=50.0, day_change_pct=1.45,
        day_high=3510.0, day_low=3440.0,
        pe_ratio=25.5, market_cap_inr=12_000_000_000_000,
    )
    md = render_quote(q)
    assert "## TCS (NSE) — Quote" in md
    assert "Current Price" in md
    assert "₹3,500.00" in md
    assert "▲" in md
    assert "P/E Ratio" in md
    assert "Market Cap" in md
    assert "Not investment advice" in md


def test_render_quote_negative_change():
    q = StockQuote(
        symbol="INFY", exchange="NSE",
        price=1500.0, prev_close=1550.0,
        day_change=-50.0, day_change_pct=-3.23,
        day_high=1560.0, day_low=1490.0,
    )
    md = render_quote(q)
    assert "▼" in md
    assert "N/A" in md  # P/E and market cap missing


def test_render_history_empty():
    h = StockHistory(symbol="TCS", exchange="NSE",
                     period="5d", interval="1d", rows=[])
    md = render_history(h)
    assert "No historical rows" in md


def test_render_history_happy():
    h = StockHistory(
        symbol="TCS", exchange="NSE", period="5d", interval="1d",
        rows=[
            StockHistoryRow(date="2024-01-01", open=100.0, high=102.0,
                            low=99.0, close=101.0, volume=1000),
        ],
    )
    md = render_history(h)
    assert "## TCS (NSE) — Historical Data" in md
    assert "2024-01-01" in md
    assert "101.00" in md


def test_render_news_empty():
    n = StockNews(symbol="TCS", exchange="NSE", items=[])
    md = render_news(n)
    assert "No recent news" in md


def test_render_news_happy():
    n = StockNews(
        symbol="TCS", exchange="NSE",
        items=[StockNewsItem(title="Big news", source="Reuters",
                             link="https://example.com")],
    )
    md = render_news(n)
    assert "Big news" in md
    assert "Reuters" in md
    assert "https://example.com" in md


def test_render_company_info_happy():
    c = CompanyInfo(
        symbol="TCS", exchange="NSE",
        name="Tata Consultancy Services",
        sector="Technology",
        industry="IT Services",
        website="https://www.tcs.com",
        fifty_two_week_high=3500.0,
        fifty_two_week_low=2000.0,
        dividend_yield_pct=1.92,
        summary="A leading IT services company.",
    )
    md = render_company_info(c)
    assert "Tata Consultancy Services" in md
    assert "Technology" in md
    assert "1.92%" in md
    assert "A leading IT services company." in md


def test_render_index_happy():
    ix = IndexQuote(
        index_name="NIFTY50", ticker="^NSEI",
        current=22000.5, previous_close=21900.0,
        change=100.5, change_pct=0.46,
        day_high=22050.0, day_low=21910.0,
        open_price=21950.0,
    )
    md = render_index(ix)
    assert "NIFTY50" in md
    assert "22,000.50" in md
    assert "▲" in md


def test_render_key_stats_happy():
    k = KeyStats(
        symbol="TCS", exchange="NSE", name="TestCo",
        market_cap_inr=1_000_000_000_000,
        pe_trailing=25.5, pe_forward=22.0,
        pb_ratio=5.0, eps_trailing=40.0,
        roe_pct=20.0, roa_pct=10.0,
        profit_margin_pct=15.0,
        debt_to_equity=30.0, current_ratio=2.5,
        dividend_yield_pct=1.92, beta=1.1,
        fifty_two_week_high=3500.0,
        fifty_two_week_low=2000.0,
        avg_volume_10d=1_000_000,
    )
    md = render_key_stats(k)
    assert "Key Stats" in md
    assert "25.50" in md
    assert "20.00%" in md
    assert "1.92%" in md


def test_render_corporate_actions_empty():
    ca = CorporateActions(
        symbol="TCS", exchange="NSE", events=[], total_dividends=0.0
    )
    md = render_corporate_actions(ca)
    assert "No corporate actions" in md


def test_render_corporate_actions_happy():
    ca = CorporateActions(
        symbol="ITC", exchange="NSE",
        events=[
            CorporateActionRow(date="2024-01-15", dividends=5.0),
            CorporateActionRow(date="2024-06-15", dividends=3.0),
        ],
        total_dividends=8.0,
    )
    md = render_corporate_actions(ca)
    assert "2024-01-15" in md
    assert "₹8.00" in md