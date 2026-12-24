"""
Indian Stock Market MCP Server
Async FastMCP server wrapping blocking yfinance calls via asyncio.to_thread.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pandas as pd
import yfinance as yf

# ── Project root discovery: must run BEFORE any project-local import ──
_SCRIPT = Path(__file__).resolve()
_PROJECT_ROOT = _SCRIPT.parent.parent  # .../Local-MCP-Severs
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# Now project-local imports are safe
# Third-party imports (order does not matter from here on)
from dotenv import load_dotenv
from fastmcp import FastMCP

from logging_setup import get_logger

load_dotenv()

logger = get_logger("stock_market_mcp")

from dotenv import dotenv_values, find_dotenv

logger.info("dotenv file = %r", find_dotenv())
logger.info("dotenv INDEX_TICKERS = %r", dotenv_values().get("INDEX_TICKERS"))
logger.info("os.environ INDEX_TICKERS = %r", os.environ.get("INDEX_TICKERS"))

mcp = FastMCP("Indian Stock Market Server")

_raw = os.getenv("INDEX_TICKERS")
if _raw:
    _raw = _raw.strip().strip("'\"")
    try:
        INDEX_TICKERS = json.loads(_raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"INDEX_TICKERS in .env is not valid JSON: {e}") from e
else:
    INDEX_TICKERS = {
        "NIFTY50": "^NSEI",
        "NIFTY_50": "^NSEI",
        "NIFTY": "^NSEI",
    }

logger.info(f"INDEX_TICKERS:{INDEX_TICKERS}")

# ════════════════════════════════════════════════════════════════
# Helpers
# ════════════════════════════════════════════════════════════════


def format_inr(value) -> str:
    """Format a number as Indian Rupees."""
    if value is None:
        return "N/A"
    try:
        return f"₹{float(value):,.2f}"
    except (TypeError, ValueError):
        return "N/A"


def _fmt_pct(value) -> str:
    """Format a value as a percent string. Accepts fraction (0.15) or percent (15)."""
    if value is None:
        return "N/A"
    try:
        v = float(value)
        return f"{v * 100:.2f}%" if v < 1 else f"{v:.2f}%"
    except (TypeError, ValueError):
        return "N/A"


def get_ticker(symbol: str, exchange: str = "NSE") -> str:
    """Convert symbol + exchange to a yfinance ticker."""
    ex = exchange.upper()
    if ex == "NSE":
        return f"{symbol.upper()}.NS"
    if ex == "BSE":
        return f"{symbol.upper()}.BO"
    raise ValueError(f"Unsupported exchange: {exchange}. Use NSE or BSE.")


async def _run_yf(fn, timeout: int = 20):
    """
    Run a blocking yfinance callable in a worker thread with a hard timeout.

    `asyncio.to_thread` is the correct way to make blocking libraries async:
    the blocking work happens in a thread pool, the event loop stays free,
    and `wait_for` enforces a deadline.
    """
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn), timeout=timeout)
    except TimeoutError:
        logger.warning(
            "Yahoo Finance call timed out",
            extra={"timeout_seconds": timeout},
        )
        raise TimeoutError(f"Yahoo Finance call exceeded {timeout}s")


# ════════════════════════════════════════════════════════════════
# Tools
# ════════════════════════════════════════════════════════════════


@mcp.tool()
async def get_stock_quote(symbol: str, exchange: str = "NSE") -> str:
    """
    Get the live stock quote for an Indian company.
    :param symbol: The ticker symbol (e.g., 'RELIANCE', 'TCS', 'HDFCBANK').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    logger.debug(
        "get_stock_quote called",
        extra={"symbol": symbol, "exchange": exchange, "ticker": ticker_symbol},
    )
    try:

        def _work():
            ticker = yf.Ticker(ticker_symbol)
            hist = ticker.history(period="1d")
            if hist.empty:
                return None
            pe = None
            try:
                pe = ticker.info.get("trailingPE")
            except Exception:
                pass
            market_cap = None
            try:
                market_cap = ticker.fast_info.get("marketCap")
            except Exception:
                pass
            return {
                "price": float(hist["Close"].iloc[-1]),
                "prev": float(hist["Open"].iloc[-1]),
                "high": float(hist["High"].iloc[-1]),
                "low": float(hist["Low"].iloc[-1]),
                "pe": pe,
                "market_cap": market_cap,
            }

        data = await _run_yf(_work)
        if not data:
            logger.info(
                "get_stock_quote no data",
                extra={"symbol": symbol, "exchange": exchange},
            )
            return f"Could not retrieve data for {symbol} on {exchange}."

        response = f"**{symbol.upper()} ({exchange})**\n"
        response += f"- **Current Price:** {format_inr(data['price'])}\n"
        response += f"- **Previous Close:** {format_inr(data['prev'])}\n"
        response += f"- **Day High:** {format_inr(data['high'])}\n"
        response += f"- **Day Low:** {format_inr(data['low'])}\n"
        response += f"- **P/E Ratio:** {data['pe'] if data['pe'] else 'N/A'}\n"
        if data["market_cap"]:
            response += f"- **Market Cap:** {format_inr(data['market_cap'] / 1e7)} Cr\n"
        logger.info(
            "get_stock_quote completed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return response
    except Exception as e:
        logger.exception(
            "get_stock_quote failed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return f"Error fetching quote for {symbol}: {e!s}"


@mcp.tool()
async def get_stock_history(
    symbol: str,
    period: str = "1mo",
    interval: str = "1d",
    limit: int = 30,
    exchange: str = "NSE",
) -> str:
    """
    Get historical OHLCV data for an Indian stock.
    :param symbol: Ticker symbol (e.g., 'RELIANCE').
    :param period: '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y', 'ytd', 'max'.
    :param interval: '1d', '5d', '1wk', '1mo'.
    :param limit: Max most-recent rows to return (default 30, max 200).
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    limit = min(max(1, limit), 200)
    logger.debug(
        "get_stock_history called",
        extra={
            "symbol": symbol,
            "exchange": exchange,
            "period": period,
            "interval": interval,
            "limit": limit,
        },
    )
    try:

        def _work():
            return yf.Ticker(ticker_symbol).history(period=period, interval=interval)

        df = await _run_yf(_work)
        if df is None or df.empty:
            logger.info(
                "get_stock_history no data",
                extra={"symbol": symbol, "exchange": exchange},
            )
            return f"No historical data found for {symbol}."

        df = df.copy()
        if isinstance(df.index, pd.DatetimeIndex):
            df.index = df.index.strftime("%Y-%m-%d")
        subset = df[["Open", "High", "Low", "Close", "Volume"]].tail(limit)

        try:
            table = subset.to_markdown()
        except Exception:
            table = subset.to_string()

        response = (
            f"**Historical Data for {symbol.upper()} ({period}, "
            f"last {len(subset)} rows)**\n\n{table}"
        )
        logger.info(
            "get_stock_history completed",
            extra={"symbol": symbol, "exchange": exchange, "row_count": len(subset)},
        )
        return response
    except Exception as e:
        logger.exception(
            "get_stock_history failed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return f"Error fetching historical data for {symbol}: {e!s}"


@mcp.tool()
async def get_stock_news(symbol: str, exchange: str = "NSE") -> str:
    """
    Get the latest news headlines for an Indian stock.
    :param symbol: Ticker symbol (e.g., 'TATAMOTORS').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    logger.debug(
        "get_stock_news called",
        extra={"symbol": symbol, "exchange": exchange},
    )
    try:

        def _work():
            return yf.Ticker(ticker_symbol).news

        news = await _run_yf(_work)
        if not news:
            logger.info(
                "get_stock_news no data",
                extra={"symbol": symbol, "exchange": exchange},
            )
            return f"No recent news found for {symbol}."

        response = f"**Latest News for {symbol.upper()}**\n\n"
        for i, article in enumerate(news[:5]):
            content = article.get("content", article)
            title = content.get("title", "No Title")
            provider = content.get("provider")
            if isinstance(provider, dict):
                publisher = provider.get("displayName", "Unknown")
            else:
                publisher = content.get("publisher", "Unknown")
            url_obj = content.get("canonicalUrl")
            if isinstance(url_obj, dict):
                link = url_obj.get("url", "")
            else:
                link = content.get("link", "")
            response += (
                f"{i + 1}. **{title}**\n"
                f"   *Source: {publisher}* | [Read More]({link})\n\n"
            )
        logger.info(
            "get_stock_news completed",
            extra={
                "symbol": symbol,
                "exchange": exchange,
                "news_count": min(len(news), 5),
            },
        )
        return response
    except Exception as e:
        logger.exception(
            "get_stock_news failed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return f"Error fetching news for {symbol}: {e!s}"


@mcp.tool()
async def get_company_info(symbol: str, exchange: str = "NSE") -> str:
    """
    Get key fundamental and company profile information.
    :param symbol: Ticker symbol (e.g., 'INFY').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    logger.debug(
        "get_company_info called",
        extra={"symbol": symbol, "exchange": exchange, "ticker": ticker_symbol},
    )
    try:

        def _work():
            return yf.Ticker(ticker_symbol).info

        info = await _run_yf(_work)
        if not info:
            logger.info(
                "get_company_info no data",
                extra={"symbol": symbol, "exchange": exchange},
            )
            return f"Could not retrieve company info for {symbol}."

        name = info.get("longName") or info.get("shortName") or symbol.upper()
        summary = info.get("longBusinessSummary") or "No summary available."
        if len(summary) > 500:
            summary = summary[:500] + "..."

        dy = info.get("dividendYield")
        if dy is not None:
            dy_pct = dy * 100 if dy < 1 else dy
            dy_str = f"{dy_pct:.2f}%"
        else:
            dy_str = "N/A"

        response = f"**Company Profile: {name} ({symbol.upper()})**\n"
        response += f"- **Sector:** {info.get('sector', 'N/A')}\n"
        response += f"- **Industry:** {info.get('industry', 'N/A')}\n"
        response += f"- **Website:** {info.get('website', 'N/A')}\n"
        response += f"- **52-Week High:** {format_inr(info.get('fiftyTwoWeekHigh'))}\n"
        response += f"- **52-Week Low:** {format_inr(info.get('fiftyTwoWeekLow'))}\n"
        response += f"- **Dividend Yield:** {dy_str}\n"
        response += f"- **Summary:** {summary}\n"
        logger.info(
            "get_company_info completed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return response
    except Exception as e:
        logger.exception(
            "get_company_info failed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return f"Error fetching company info for {symbol}: {e!s}"


@mcp.tool()
async def get_index(index_name: str) -> str:
    """
    Get the live value and daily change for an Indian market index.
    :param index_name: Index name, e.g. 'NIFTY50', 'BANKNIFTY',
                       'NIFTYMIDCAP50', 'NIFTYIT', 'INDIAVIX'.
                       Also accepts the raw yfinance ticker (e.g. '^NSEI').
    """
    key = index_name.upper().replace(" ", "_")
    ticker_symbol = INDEX_TICKERS.get(
        key, index_name if index_name.startswith("^") else None
    )
    if not ticker_symbol:
        logger.warning(
            "get_index received unknown index",
            extra={"index_name": index_name},
        )
        available = ", ".join(sorted(set(INDEX_TICKERS.keys())))
        return f"Unknown index '{index_name}'. Try one of: {available}"

    logger.debug(
        "get_index called",
        extra={"index_name": index_name, "ticker": ticker_symbol},
    )
    try:

        def _work():
            return yf.Ticker(ticker_symbol).history(period="5d")

        hist = await _run_yf(_work)
        if hist is None or hist.empty:
            logger.info(
                "get_index no data",
                extra={"index_name": index_name, "ticker": ticker_symbol},
            )
            return f"Could not retrieve data for index {index_name} ({ticker_symbol})."
        if len(hist) < 2:
            logger.info(
                "get_index insufficient data",
                extra={
                    "index_name": index_name,
                    "ticker": ticker_symbol,
                    "row_count": len(hist),
                },
            )
            return f"Insufficient data for index {index_name}."

        latest = hist.iloc[-1]
        prev_close = hist.iloc[-2]["Close"]

        current = float(latest["Close"])
        change = current - float(prev_close)
        change_pct = (change / float(prev_close)) * 100 if prev_close else 0.0
        arrow = "▲" if change >= 0 else "▼"

        response = f"**{index_name.upper()} ({ticker_symbol})**\n"
        response += f"- **Current:** {current:,.2f}\n"
        response += f"- **Previous Close:** {float(prev_close):,.2f}\n"
        response += f"- **Change:** {arrow} {change:,.2f} ({change_pct:+.2f}%)\n"
        response += f"- **Day High:** {float(latest['High']):,.2f}\n"
        response += f"- **Day Low:** {float(latest['Low']):,.2f}\n"
        response += f"- **Open:** {float(latest['Open']):,.2f}\n"
        logger.info(
            "get_index completed",
            extra={"index_name": index_name, "ticker": ticker_symbol},
        )
        return response
    except Exception as e:
        logger.exception(
            "get_index failed",
            extra={"index_name": index_name, "ticker": ticker_symbol},
        )
        return f"Error fetching index {index_name}: {e!s}"


@mcp.tool()
async def get_key_stats(symbol: str, exchange: str = "NSE") -> str:
    """
    Get key fundamental statistics for an Indian stock in one call.
    :param symbol: Ticker symbol (e.g., 'RELIANCE', 'TCS').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    logger.debug(
        "get_key_stats called",
        extra={"symbol": symbol, "exchange": exchange, "ticker": ticker_symbol},
    )
    try:

        def _work():
            return yf.Ticker(ticker_symbol).info

        info = await _run_yf(_work)
        if not info:
            logger.info(
                "get_key_stats no data",
                extra={"symbol": symbol, "exchange": exchange},
            )
            return f"Could not retrieve key stats for {symbol}."

        def g(k, d="N/A"):
            v = info.get(k)
            return v if v not in (None, "") else d

        market_cap = info.get("marketCap")
        cap_str = f"{format_inr(market_cap / 1e7)} Cr" if market_cap else "N/A"

        dy = info.get("dividendYield")
        if dy is not None:
            dy_pct = dy * 100 if dy < 1 else dy
            dy_str = f"{dy_pct:.2f}%"
        else:
            dy_str = "N/A"

        name = info.get("longName") or info.get("shortName") or symbol.upper()

        response = f"**Key Stats: {name} ({symbol.upper()}, {exchange})**\n"
        response += f"- **Market Cap:** {cap_str}\n"
        response += f"- **P/E (Trailing):** {g('trailingPE')}\n"
        response += f"- **P/E (Forward):** {g('forwardPE')}\n"
        response += f"- **P/B Ratio:** {g('priceToBook')}\n"
        response += f"- **EPS (Trailing):** {g('trailingEps')}\n"
        response += f"- **ROE:** {_fmt_pct(info.get('returnOnEquity'))}\n"
        response += f"- **ROA:** {_fmt_pct(info.get('returnOnAssets'))}\n"
        response += f"- **Profit Margin:** {_fmt_pct(info.get('profitMargins'))}\n"
        response += f"- **Debt/Equity:** {g('debtToEquity')}\n"
        response += f"- **Current Ratio:** {g('currentRatio')}\n"
        response += f"- **Dividend Yield:** {dy_str}\n"
        response += f"- **Beta:** {g('beta')}\n"
        response += f"- **52-Week High:** {format_inr(info.get('fiftyTwoWeekHigh'))}\n"
        response += f"- **52-Week Low:** {format_inr(info.get('fiftyTwoWeekLow'))}\n"
        response += f"- **Avg Volume (10d):** {g('averageVolume10days')}\n"
        logger.info(
            "get_key_stats completed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return response
    except Exception as e:
        logger.exception(
            "get_key_stats failed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return f"Error fetching key stats for {symbol}: {e!s}"


@mcp.tool()
async def get_corporate_actions(
    symbol: str, limit: int = 10, exchange: str = "NSE"
) -> str:
    """
    Get dividend, stock split, and capital gains history (corporate actions).
    :param symbol: Ticker symbol (e.g., 'RELIANCE', 'ITC').
    :param limit: Max recent events to show (default 10, max 50).
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    logger.debug(
        "get_corporate_actions called",
        extra={
            "symbol": symbol,
            "exchange": exchange,
            "ticker": ticker_symbol,
            "limit": limit,
        },
    )
    try:

        def _work():
            return yf.Ticker(ticker_symbol).actions

        actions = await _run_yf(_work)
        if actions is None or actions.empty:
            logger.info(
                "get_corporate_actions no data",
                extra={"symbol": symbol, "exchange": exchange},
            )
            return f"No corporate action history found for {symbol}."

        limit = min(max(1, limit), 50)
        actions = actions.tail(limit).copy()
        if isinstance(actions.index, pd.DatetimeIndex):
            actions.index = actions.index.strftime("%Y-%m-%d")

        for col in ("Dividends", "Stock Splits", "Capital Gains"):
            if col in actions.columns and (actions[col].fillna(0) == 0).all():
                actions = actions.drop(columns=[col])

        try:
            table = actions.to_markdown()
        except Exception:
            table = actions.to_string()

        total_div = (
            float(actions["Dividends"].sum()) if "Dividends" in actions.columns else 0.0
        )

        response = f"**Corporate Actions: {symbol.upper()} ({exchange})**\n"
        response += f"- **Events shown:** {len(actions)} (most recent)\n"
        response += f"- **Total dividends (all-time):** {format_inr(total_div)}\n\n"
        response += table
        logger.info(
            "get_corporate_actions completed",
            extra={
                "symbol": symbol,
                "exchange": exchange,
                "event_count": len(actions),
            },
        )
        return response
    except Exception as e:
        logger.exception(
            "get_corporate_actions failed",
            extra={"symbol": symbol, "exchange": exchange},
        )
        return f"Error fetching corporate actions for {symbol}: {e!s}"


# ════════════════════════════════════════════════════════════════
# Resources
# ════════════════════════════════════════════════════════════════


@mcp.resource("stocks://supported")
def supported() -> str:
    return (
        "Indian Stock Market MCP\n"
        "Exchanges: NSE (.NS), BSE (.BO)\n"
        "Periods: 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max\n"
        "Intervals: 1d, 5d, 1wk, 1mo\n"
        "Tools: get_stock_quote, get_stock_history, get_stock_news, "
        "get_company_info, get_index, get_key_stats, get_corporate_actions\n"
    )


# --- index alias list (from live INDEX_TICKERS) --- #
@mcp.resource("stocks://index_aliases")
def index_aliases() -> str:
    """Every accepted `index_name` alias mapped to its Yahoo Finance ticker."""
    lines = [
        "# Index aliases",
        "",
        "| alias | ticker |",
        "| --- | --- |",
    ]
    for alias, ticker in sorted(INDEX_TICKERS.items()):
        lines.append(f"| {alias} | {ticker} |")
    lines.append("")
    lines.append("Raw tickers (e.g. `^NSEI`) are also accepted by `get_index`.")
    return "\n".join(lines)


# --- exchange reference --- #
@mcp.resource("stocks://exchanges")
def exchanges_reference() -> str:
    """How exchanges map to yfinance ticker suffixes."""
    return """# Exchanges

| name | suffix | example |
| --- | --- | --- |
| NSE | `.NS` | `RELIANCE` → `RELIANCE.NS` |
| BSE | `.BO` | `RELIANCE` → `RELIANCE.BO` |

Rules:
- `exchange` argument is case-insensitive (`nse` == `NSE`).
- Unknown exchanges raise `ValueError` in the server; return a plain error string.
- All tools default to `exchange="NSE"` when omitted.
"""


# --- combined reference (periods, intervals, tools) --- #
@mcp.resource("stocks://reference")
def stocks_reference() -> str:
    """Single-page reference: periods, intervals, tools, notes."""
    return """# Indian Stock Market MCP — reference

## History arguments
- **period**: `5d`, `1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`, `10y`, `ytd`, `max`
- **interval**: `1d`, `5d`, `1wk`, `1mo`
- **limit**: integer, default 30, hard cap 200

## Tools
| tool | args | returns |
| --- | --- | --- |
| get_stock_quote | symbol, exchange | latest quote + day range + P/E + market cap |
| get_stock_history | symbol, period, interval, limit, exchange | OHLCV table |
| get_stock_news | symbol, exchange | up to 5 headlines |
| get_company_info | symbol, exchange | sector, industry, site, 52-wk, yield, summary |
| get_index | index_name | index value + daily change |
| get_key_stats | symbol, exchange | valuation, profitability, leverage, beta |
| get_corporate_actions | symbol, limit, exchange | dividends, splits, capital gains |

## Notes
- All network calls have a 20-second timeout.
- Yahoo Finance is not a live exchange feed; data may lag.
- Results are for research, not investment advice.
"""


# --- tool catalog (static) --- #
@mcp.resource("catalog://tools")
def stock_tool_catalog() -> str:
    """List of every tool on this server with arguments and purpose."""
    return """# Indian Stock Market MCP — tools

| Tool | Purpose | Required | Optional |
| --- | --- | --- | --- |
| get_stock_quote | Latest quote | symbol | exchange |
| get_stock_history | OHLCV | symbol | period, interval, limit, exchange |
| get_stock_news | Headlines | symbol | exchange |
| get_company_info | Company profile | symbol | exchange |
| get_key_stats | Fundamentals | symbol | exchange |
| get_index | Index value | index_name | — |
| get_corporate_actions | Dividend/split history | symbol | limit, exchange |

See `stocks://reference` for periods/intervals and `stocks://index_aliases`
for accepted index names.
"""


# --- sample symbols --- #
@mcp.resource("stocks://sample_symbols")
def sample_symbols() -> str:
    """A handful of well-known NSE symbols to help an LLM start."""
    return """# Sample NSE symbols

| symbol | company | sector |
| --- | --- | --- |
| RELIANCE | Reliance Industries | Energy |
| TCS | Tata Consultancy Services | IT |
| INFY | Infosys | IT |
| HDFCBANK | HDFC Bank | Financials |
| ICICIBANK | ICICI Bank | Financials |
| ITC | ITC Ltd | FMCG |
| TATAMOTORS | Tata Motors | Auto |
| SUNPHARMA | Sun Pharma | Pharma |
| HINDUNILVR | Hindustan Unilever | FMCG |

For BSE, use the same symbols with `exchange="BSE"`.
"""


# ════════════════════════════════════════════════════════════════
# Prompts
# ════════════════════════════════════════════════════════════════


@mcp.prompt()
def analyze_stock(symbol: str, exchange: str = "NSE") -> str:
    """Reusable prompt: one-shot multi-tool analysis of a stock."""
    return f"""Analyze `{symbol}` on `{exchange}` using the `indian-stock` MCP server.

Call the tools in this order:

1. `get_stock_quote` — current price, day range, P/E, market cap
2. `get_company_info` — sector, industry, 52-week range, dividend yield, summary
3. `get_key_stats` — valuation, profitability, leverage, beta
4. `get_stock_history` with period="6mo", interval="1wk", limit=26 — trend
5. `get_stock_news` — recent headlines
6. `get_corporate_actions` with limit=10 — dividends/splits

Then produce:

### Snapshot
3–4 sentences: what the company does, current price, day move,
market cap, sector.

### Valuation
- P/E (trailing & forward) vs sector benchmark *if* known, else note it
- P/B, EPS, ROE, ROA, profit margin
- beta (interpret < 1 as low-vol, > 1 as high-vol)

### Price trend (last 6 months, weekly)
Describe in words: uptrend / downtrend / range-bound. Mention the
high and low of the sampled window. No fabricated numbers.

### Recent news
Bullet list of up to 5 headlines with source links.

### Corporate actions
Latest dividend amount and last split date, if any.

### Risks / caveats
2–3 bullets: anything anomalous in the numbers (e.g. negative margin,
high debt/equity, big gap between trailing and forward P/E), plus
the standard “Yahoo Finance may be delayed” caveat.

Rules:
- Every number must come from a tool call.
- If any tool fails, report the error and continue with what you have.
- Do not give buy/sell advice.
"""


@mcp.prompt()
def market_snapshot(indices: str = "NIFTY50,BANKNIFTY,INDIAVIX") -> str:
    """Reusable prompt: broad-market snapshot across a list of indices."""
    return f"""Produce a market snapshot using the `indian-stock` MCP server.

Indices to fetch (comma-separated in the prompt; call `get_index` once
per name): {indices}

For each index:
- call `get_index` with `index_name=<the name>`
- extract current value, previous close, change (absolute and %),
  day high, day low, open

Then output:

### Market snapshot
A Markdown table:

| index | value | change | % | day high | day low |

Sort by *percentage change descending* (best to worst).

### One-line read
2–3 sentences: whether the market is broadly green or red, whether
INDIAVIX is elevated (a sign of stress), and which index is the
outlier.

If an index name is unknown, the tool will list the valid aliases —
mention the typo and try the closest match.
"""


@mcp.prompt()
def research_company(symbol: str, exchange: str = "NSE") -> str:
    """Reusable prompt: deep company research, longer-form than analyze_stock."""
    return f"""Do a deep-dive research brief on `{symbol}` ({exchange}) using the
`indian-stock` MCP server.

Workflow:

1. `get_company_info` — profile, sector, industry, website
2. `get_key_stats` — full fundamentals
3. `get_stock_history` with period="1y", interval="1mo", limit=12 — 12-month view
4. `get_stock_history` with period="5y", interval="1mo", limit=60 — long view
5. `get_corporate_actions` with limit=20 — dividend history
6. `get_stock_news` — up to 5 recent headlines

Write the brief in this structure:

## {symbol} — Research Brief

### Business
What does the company do? One paragraph from `longBusinessSummary`.

### Fundamentals at a glance
Table of: market cap, P/E trailing, P/E forward, P/B, EPS trailing,
ROE, ROA, profit margin, debt/equity, current ratio, dividend yield,
beta, 52-week high, 52-week low.

### Valuation read
2–3 sentences interpreting the P/E and P/B. Mention “expensive vs
cheap” only if you can anchor to the 52-week range or to P/E forward
vs trailing.

### 12-month and 5-year views
Two bullet blocks:
- **1y**: trend description, high/low from the monthly data
- **5y**: trend description, high/low

### Dividend history
Latest dividend, total all-time dividends from the actions table,
any splits or capital gains events.

### Recent headlines
Up to 5 bullets with source.

### What to watch
2–3 bullets identifying items a reader should monitor (margin
trends, dividend continuity, recent news theme).

### Caveats
Standard disclaimer: this is data from Yahoo Finance, may be delayed,
not investment advice.

Do not invent numbers.
"""


@mcp.prompt()
def review_dividends(symbol: str, exchange: str = "NSE") -> str:
    """Reusable prompt: dividend and corporate-actions review."""
    return f"""Review the dividend and corporate-actions history for `{symbol}`
({exchange}) using the `indian-stock` MCP server.

Steps:

1. `get_corporate_actions` with limit=50 (get the full recent history)
2. `get_key_stats` — extract dividend yield, payout hint if present
3. `get_stock_quote` — current price (to compute the current yield
   cross-check if you want, but do not invent numbers)

Output:

### Dividend history
- total dividends (all-time) — from the tool's total
- last 5 dividend payments as a table: date, amount
- if a yield is available from `get_key_stats`, report it

### Other corporate actions
List any splits or capital-gains events with date and value.

### Notes
- 2–3 sentences on dividend continuity (regular vs sparse)
- note if no dividends found (say so explicitly)

Rules:
- Do not fabricate a yield if `get_key_stats` returned N/A.
- If `get_corporate_actions` returns an empty DataFrame, say
  "no corporate actions on record" and stop.
"""


# ════════════════════════════════════════════════════════════════
# Entry Point
# ════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logger.info("Starting Indian Stock Market MCP server")
    mcp.run()
