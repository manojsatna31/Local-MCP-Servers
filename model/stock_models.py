"""
Pydantic models and markdown renderers for the Indian Stock Market MCP server.

Design:
- Models are pure data (no logic, no network).
- Renderers are pure functions: model → markdown string.
- The server builds a model from yfinance data, calls the renderer for
  `content`, and passes `model.model_dump(mode="json")` as
  `structured_content` to `ToolResult`.
"""

from __future__ import annotations

from pydantic import BaseModel


# ════════════════════════════════════════════════════════════════
# Formatting helpers
# ════════════════════════════════════════════════════════════════


def format_inr(value: float | None) -> str:
    """Format a number as Indian Rupees. Returns 'N/A' for None."""
    if value is None:
        return "N/A"
    try:
        return f"₹{float(value):,.2f}"
    except (TypeError, ValueError):
        return "N/A"


def _pct(v: float | None, decimals: int = 2) -> str:
    """Format a value already expressed in percent units. Returns 'N/A' for None."""
    if v is None:
        return "N/A"
    try:
        return f"{float(v):.{decimals}f}%"
    except (TypeError, ValueError):
        return "N/A"


def _num(v: float | int | None, decimals: int = 2) -> str:
    """Format a plain number. Returns 'N/A' for None."""
    if v is None:
        return "N/A"
    try:
        return f"{float(v):,.{decimals}f}"
    except (TypeError, ValueError):
        return "N/A"


# ════════════════════════════════════════════════════════════════
# Models
# ════════════════════════════════════════════════════════════════


class StockQuote(BaseModel):
    """Latest quote for a single equity."""

    symbol: str
    exchange: str
    price: float
    prev_close: float
    day_change: float
    day_change_pct: float
    day_high: float
    day_low: float
    pe_ratio: float | None = None
    market_cap_inr: float | None = None


class StockHistoryRow(BaseModel):
    """One OHLCV row."""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class StockHistory(BaseModel):
    """Historical OHLCV series."""

    symbol: str
    exchange: str
    period: str
    interval: str
    rows: list[StockHistoryRow]


class StockNewsItem(BaseModel):
    """One news headline."""

    title: str
    source: str
    link: str


class StockNews(BaseModel):
    """A list of recent news headlines for a symbol."""

    symbol: str
    exchange: str
    items: list[StockNewsItem]


class CompanyInfo(BaseModel):
    """Company profile / fundamentals snapshot."""

    symbol: str
    exchange: str
    name: str
    sector: str
    industry: str
    website: str
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    dividend_yield_pct: float | None = None
    summary: str


class IndexQuote(BaseModel):
    """Latest quote for a market index."""

    index_name: str
    ticker: str
    current: float
    previous_close: float
    change: float
    change_pct: float
    day_high: float
    day_low: float
    open_price: float


class KeyStats(BaseModel):
    """Key fundamental ratios for a single equity."""

    symbol: str
    exchange: str
    name: str
    market_cap_inr: float | None = None
    pe_trailing: float | None = None
    pe_forward: float | None = None
    pb_ratio: float | None = None
    eps_trailing: float | None = None
    roe_pct: float | None = None
    roa_pct: float | None = None
    profit_margin_pct: float | None = None
    debt_to_equity: float | None = None
    current_ratio: float | None = None
    dividend_yield_pct: float | None = None
    beta: float | None = None
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    avg_volume_10d: int | None = None


class CorporateActionRow(BaseModel):
    """One row from yfinance's `actions` dataframe."""

    date: str
    dividends: float = 0.0
    stock_splits: float = 0.0
    capital_gains: float = 0.0


class CorporateActions(BaseModel):
    """Dividend / split / capital-gains history."""

    symbol: str
    exchange: str
    events: list[CorporateActionRow]
    total_dividends: float


# ════════════════════════════════════════════════════════════════
# Markdown renderers
# ════════════════════════════════════════════════════════════════

_FOOTER = "\n---\n*Data from Yahoo Finance. May be delayed. Not investment advice.*"


def render_quote(q: StockQuote) -> str:
    """Markdown for a `StockQuote`."""
    arrow = "▲" if q.day_change >= 0 else "▼"
    lines = [
        f"## {q.symbol} ({q.exchange}) — Quote",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Current Price | {format_inr(q.price)} |",
        f"| Previous Close | {format_inr(q.prev_close)} |",
        f"| Day Change | {arrow} {q.day_change:+,.2f} ({q.day_change_pct:+.2f}%) |",
        f"| Day High | {format_inr(q.day_high)} |",
        f"| Day Low | {format_inr(q.day_low)} |",
        f"| P/E Ratio | {_num(q.pe_ratio)} |",
    ]
    if q.market_cap_inr is not None:
        lines.append(f"| Market Cap | {format_inr(q.market_cap_inr / 1e7)} Cr |")
    else:
        lines.append("| Market Cap | N/A |")
    return "\n".join(lines) + _FOOTER


def render_history(h: StockHistory) -> str:
    """Markdown for a `StockHistory`."""
    lines = [
        f"## {h.symbol} ({h.exchange}) — Historical Data",
        "",
        f"*Period:* `{h.period}` · *Interval:* `{h.interval}` · "
        f"*Rows:* {len(h.rows)}",
        "",
    ]
    if not h.rows:
        lines.append("_No historical rows._")
        return "\n".join(lines) + _FOOTER

    lines.append("| Date | Open | High | Low | Close | Volume |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for r in h.rows:
        lines.append(
            f"| {r.date} | {r.open:.2f} | {r.high:.2f} | {r.low:.2f} | "
            f"{r.close:.2f} | {r.volume:,} |"
        )
    return "\n".join(lines) + _FOOTER


def render_news(n: StockNews) -> str:
    """Markdown for a `StockNews`."""
    lines = [f"## {n.symbol} ({n.exchange}) — Recent News", ""]
    if not n.items:
        lines.append("_No recent news found._")
        return "\n".join(lines) + _FOOTER
    for i, item in enumerate(n.items, 1):
        lines.append(f"{i}. **{item.title}**")
        if item.link:
            lines.append(f"   *Source:* {item.source} | [Read more]({item.link})")
        else:
            lines.append(f"   *Source:* {item.source}")
        lines.append("")
    return "\n".join(lines) + _FOOTER


def render_company_info(c: CompanyInfo) -> str:
    """Markdown for a `CompanyInfo`."""
    lines = [
        f"## {c.name} ({c.symbol}, {c.exchange})",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Sector | {c.sector} |",
        f"| Industry | {c.industry} |",
        f"| Website | {c.website} |",
        f"| 52-Week High | {format_inr(c.fifty_two_week_high)} |",
        f"| 52-Week Low | {format_inr(c.fifty_two_week_low)} |",
        f"| Dividend Yield | {_pct(c.dividend_yield_pct)} |",
        "",
        "### Business Summary",
        "",
        c.summary,
    ]
    return "\n".join(lines) + _FOOTER


def render_index(ix: IndexQuote) -> str:
    """Markdown for an `IndexQuote`."""
    arrow = "▲" if ix.change >= 0 else "▼"
    lines = [
        f"## {ix.index_name.upper()} ({ix.ticker})",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Current | {ix.current:,.2f} |",
        f"| Previous Close | {ix.previous_close:,.2f} |",
        f"| Change | {arrow} {ix.change:+,.2f} ({ix.change_pct:+.2f}%) |",
        f"| Day High | {ix.day_high:,.2f} |",
        f"| Day Low | {ix.day_low:,.2f} |",
        f"| Open | {ix.open_price:,.2f} |",
    ]
    return "\n".join(lines) + _FOOTER


def render_key_stats(k: KeyStats) -> str:
    """Markdown for `KeyStats`."""
    cap = (
        f"{format_inr(k.market_cap_inr / 1e7)} Cr"
        if k.market_cap_inr is not None
        else "N/A"
    )
    lines = [
        f"## {k.name} ({k.symbol}, {k.exchange}) — Key Stats",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Market Cap | {cap} |",
        f"| P/E (Trailing) | {_num(k.pe_trailing)} |",
        f"| P/E (Forward) | {_num(k.pe_forward)} |",
        f"| P/B Ratio | {_num(k.pb_ratio)} |",
        f"| EPS (Trailing) | {_num(k.eps_trailing)} |",
        f"| ROE | {_pct(k.roe_pct)} |",
        f"| ROA | {_pct(k.roa_pct)} |",
        f"| Profit Margin | {_pct(k.profit_margin_pct)} |",
        f"| Debt/Equity | {_num(k.debt_to_equity)} |",
        f"| Current Ratio | {_num(k.current_ratio)} |",
        f"| Dividend Yield | {_pct(k.dividend_yield_pct)} |",
        f"| Beta | {_num(k.beta)} |",
        f"| 52-Week High | {format_inr(k.fifty_two_week_high)} |",
        f"| 52-Week Low | {format_inr(k.fifty_two_week_low)} |",
        f"| Avg Volume (10d) | {k.avg_volume_10d if k.avg_volume_10d is not None else 'N/A'} |",
    ]
    return "\n".join(lines) + _FOOTER


def render_corporate_actions(ca: CorporateActions) -> str:
    """Markdown for `CorporateActions`."""
    lines = [
        f"## {ca.symbol} ({ca.exchange}) — Corporate Actions",
        "",
        f"- **Events shown:** {len(ca.events)} (most recent)",
        f"- **Total dividends (all-time):** {format_inr(ca.total_dividends)}",
        "",
    ]
    if not ca.events:
        lines.append("_No corporate actions on record._")
        return "\n".join(lines) + _FOOTER

    lines.append("| Date | Dividends | Stock Splits | Capital Gains |")
    lines.append("| --- | ---: | ---: | ---: |")
    for e in ca.events:
        lines.append(
            f"| {e.date} | {e.dividends:.2f} | {e.stock_splits:.2f} | {e.capital_gains:.2f} |"
        )
    return "\n".join(lines) + _FOOTER