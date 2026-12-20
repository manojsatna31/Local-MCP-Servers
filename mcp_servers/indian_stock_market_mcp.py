import yfinance as yf
import pandas as pd
from typing import List, Optional
from datetime import datetime
from fastmcp import FastMCP

import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

# Initialize server
mcp = FastMCP("Indian Stock Market Server")

# Map friendly names -> yfinance ticker
INDEX_TICKERS = {
    "NIFTY50": "^NSEI",
    "NIFTY_50": "^NSEI",
    "NIFTY": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "BANK_NIFTY": "^NSEBANK",
    "NIFTYMIDCAP50": "^NSEMDCP50",
    "NIFTY_MIDCAP_50": "^NSEMDCP50",
    "NIFTYIT": "^CNXIT",
    "NIFTY_IT": "^CNXIT",
    "NIFTYAUTO": "^CNXAUTO",
    "NIFTY_AUTO": "^CNXAUTO",
    "NIFTYPHARMA": "^CNXPHARMA",
    "NIFTY_PHARMA": "^CNXPHARMA",
    "NIFTYFMCG": "^CNXFMCG",
    "NIFTY_FMCG": "^CNXFMCG",
    "NIFTYMETAL": "^CNXMETAL",
    "NIFTY_METAL": "^CNXMETAL",
    "NIFTYENERGY": "^CNXENERGY",
    "NIFTY_ENERGY": "^CNXENERGY",
    "NIFTYFIN": "^CNXFIN",
    "NIFTY_FIN": "^CNXFIN",
    "NIFTY100": "^CNX100",
    "NIFTY_100": "^CNX100",
    "NIFTY500": "^CNX500",
    "NIFTY_500": "^CNX500",
    "INDIAVIX": "^INDIAVIX",
    "INDIA_VIX": "^INDIAVIX",
}

# ---- Timeout + retry helper ----
DEFAULT_TIMEOUT = 15   # seconds per attempt
DEFAULT_RETRIES = 2    # total attempts = 1 + retries
RETRY_DELAY = 2        # seconds between attempts

def _fetch(fn, timeout: int = DEFAULT_TIMEOUT, retries: int = DEFAULT_RETRIES):
    """
    Run a blocking function in a worker thread with a timeout, retrying on failure.

    Args:
        fn: Zero-argument callable that performs the network call
            (e.g. lambda: ticker.history(period="1d")).
        timeout: Max seconds to wait per attempt.
        retries: Number of extra attempts after the first failure.

    Returns:
        Whatever fn() returns.

    Raises:
        TimeoutError: If every attempt times out.
        Exception: The last exception raised by fn() if all attempts fail.
    """
    last_exc = None
    for attempt in range(retries + 1):
        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(fn)
            try:
                return fut.result(timeout=timeout)
            except FuturesTimeout:
                last_exc = TimeoutError(f"Call timed out after {timeout}s")
            except Exception as e:
                last_exc = e
        if attempt < retries:
            time.sleep(RETRY_DELAY)
    raise last_exc

def format_inr(value: float) -> str:
    if value is None: return "N/A"
    return f"₹{value:,.2f}"

def get_ticker(symbol: str, exchange: str = "NSE") -> str:
    ex = exchange.upper()
    if ex == "NSE":
        return f"{symbol.upper()}.NS"
    if ex == "BSE":
        return f"{symbol.upper()}.BO"
    raise ValueError(f"Unsupported exchange: {exchange}. Use NSE or BSE.")

@mcp.tool()
def get_stock_quote(symbol: str, exchange: str = "NSE") -> str:

    """
    Get the live stock quote for an Indian company.
    :param symbol: The ticker symbol (e.g., 'RELIANCE', 'TCS', 'HDFCBANK').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    try:
        ticker = yf.Ticker(ticker_symbol)
        hist = _fetch(lambda: ticker.history(period="1d"))
        if hist.empty:
            return f"Could not retrieve data for {symbol} on {exchange}."

        current_price = float(hist['Close'].iloc[-1])
        prev_close = float(hist['Open'].iloc[-1])  # approximation if fast_info unreliable
        day_high = float(hist['High'].iloc[-1])
        day_low = float(hist['Low'].iloc[-1])

        # Optional: pull P/E + market cap only if needed (extra call)
        fi = ticker.fast_info
        pe = None
        try:
            pe =  _fetch(lambda: ticker.info).get('trailingPE')
        except Exception:
            pe = None
        market_cap = None
        try:
            market_cap = _fetch(lambda: fi.get('marketCap'))
        except Exception:
            pass

        response = f"**{symbol.upper()} ({exchange})**\n"
        response += f"- **Current Price:** {format_inr(current_price)}\n"
        response += f"- **Previous Close:** {format_inr(prev_close)}\n"
        response += f"- **Day High:** {format_inr(day_high)}\n"
        response += f"- **Day Low:** {format_inr(day_low)}\n"
        response += f"- **P/E Ratio:** {pe if pe else 'N/A'}\n"
        if market_cap:
            response += f"- **Market Cap:** {format_inr(market_cap / 10000000)} Cr\n"
        return response
    except Exception as e:
        return f"Error fetching quote for {symbol}: {str(e)}"

@mcp.tool()
def get_stock_history(symbol: str, period: str = "1mo", interval: str = "1d",
                      limit: int = 30, exchange: str = "NSE") -> str:
    """
    Get historical OHLCV data for an Indian stock.

    :param symbol: Ticker symbol (e.g., 'RELIANCE').
    :param period: '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y', 'ytd', 'max'. Defaults to '1mo'.
    :param interval: '1d', '5d', '1wk', '1mo'. Defaults to '1d'.
    :param limit: Maximum number of most-recent rows to return (default 30, max 200).
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    try:
        ticker = yf.Ticker(ticker_symbol)
        df = _fetch(lambda: ticker.history(period=period, interval=interval))
        if df.empty:
            return f"No historical data found for {symbol}."
        limit = min(max(1, limit), 200)
        df.index = pd.to_datetime(df.index).strftime('%Y-%m-%d')
        subset = df[['Open', 'High', 'Low', 'Close', 'Volume']].tail(limit)
        try:
            table = subset.to_markdown()
        except ImportError:
            table = subset.to_string()
        return f"**Historical Data for {symbol.upper()} ({period}, last {len(subset)} rows)**\n\n{table}"
    except Exception as e:
        return f"Error fetching historical data for {symbol}: {str(e)}"

@mcp.tool()
def get_stock_news(symbol: str, exchange: str = "NSE") -> str:
    """
    Get the latest news headlines for an Indian stock.
    :param symbol: Ticker symbol (e.g., 'TATAMOTORS').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    try:
        ticker = yf.Ticker(ticker_symbol)
        news = _fetch(lambda: ticker.news)
        if not news:
            return f"No recent news found for {symbol}."

        response = f"**Latest News for {symbol.upper()}**\n\n"
        for i, article in enumerate(news[:5]):
            content = article.get("content", article)  # old shape → article itself
            title = content.get("title", "No Title")
            publisher = content.get("provider", {}).get("displayName", "Unknown") \
                        if isinstance(content.get("provider"), dict) else content.get("publisher", "Unknown")
            link = content.get("canonicalUrl", {}).get("url", "") \
                   if isinstance(content.get("canonicalUrl"), dict) else content.get("link", "")
            response += f"{i+1}. **{title}**\n   *Source: {publisher}* | [Read More]({link})\n\n"

        return response
    except Exception as e:
        return f"Error fetching news for {symbol}: {str(e)}"

@mcp.tool()
def get_company_info(symbol: str, exchange: str = "NSE") -> str:
    """
    Get key fundamental and company profile information.
    :param symbol: Ticker symbol (e.g., 'INFY').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    try:
        ticker = yf.Ticker(ticker_symbol)
        info = _fetch(lambda: ticker.info)

        if not info or 'longName' not in info:
            return f"Could not retrieve company info for {symbol}."

        name = info.get('longName') or info.get('shortName') or symbol.upper()

        # Safely handle missing summaries
        summary = info.get('longBusinessSummary') or "No summary available."
        if len(summary) > 500:
            summary = summary[:500] + "..."

        response = f"**Company Profile: {info.get('longName')} ({symbol.upper()})**\n"
        response += f"- **Sector:** {info.get('sector', 'N/A')}\n"
        response += f"- **Industry:** {info.get('industry', 'N/A')}\n"
        response += f"- **Website:** {info.get('website', 'N/A')}\n"
        response += f"- **52-Week High:** {format_inr(info.get('fiftyTwoWeekHigh'))}\n"
        response += f"- **52-Week Low:** {format_inr(info.get('fiftyTwoWeekLow'))}\n"
        dy = info.get('dividendYield')
        if dy is not None:
            dy_pct = dy * 100 if dy < 1 else dy
            response += f"- **Dividend Yield:** {dy_pct:.2f}%\n"
        else:
            response += "- **Dividend Yield:** N/A\n"
        response += f"- **Summary:** {summary}\n"

        return response
    except Exception as e:
        return f"Error fetching company info for {symbol}: {str(e)}"


@mcp.tool()
def get_index(index_name: str) -> str:
    """
    Get the live value and daily change for an Indian market index.

    :param index_name: Index name, e.g. 'NIFTY50', 'BANKNIFTY',
                       'NIFTYMIDCAP50', 'NIFTYIT', 'INDIAVIX'.
                       Also accepts the raw yfinance ticker (e.g. '^NSEI').
    """
    key = index_name.upper().replace(" ", "_")
    ticker_symbol = INDEX_TICKERS.get(key, index_name if index_name.startswith("^") else None)
    if not ticker_symbol:
        available = ", ".join(sorted(set(INDEX_TICKERS.keys())))
        return f"Unknown index '{index_name}'. Try one of: {available}"

    try:
        ticker = yf.Ticker(ticker_symbol)
        hist = _fetch(lambda: ticker.history(period="5d"))
        if hist.empty:
            return f"Could not retrieve data for index {index_name} ({ticker_symbol})."

        latest = hist.iloc[-1]
        prev_close = hist.iloc[-2]['Close'] if len(hist) >= 2 else latest['Open']

        current = float(latest['Close'])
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
        return response
    except Exception as e:
        return f"Error fetching index {index_name}: {str(e)}"

@mcp.tool()
def get_key_stats(symbol: str, exchange: str = "NSE") -> str:
    """
    Get key fundamental statistics for an Indian stock in one call.

    :param symbol: Ticker symbol (e.g., 'RELIANCE', 'TCS').
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    try:
        ticker = yf.Ticker(ticker_symbol)
        info = _fetch(lambda: ticker.info)
        if not info:
            return f"Could not retrieve key stats for {symbol}."

        def _g(key, default="N/A"):
            v = info.get(key)
            return v if v not in (None, "") else default

        market_cap = info.get('marketCap')
        cap_str = f"{format_inr(market_cap / 1e7)} Cr" if market_cap else "N/A"

        # Dividend yield normalization (fraction vs percent)
        dy = info.get('dividendYield')
        if dy is not None:
            dy_pct = dy * 100 if dy < 1 else dy
            dy_str = f"{dy_pct:.2f}%"
        else:
            dy_str = "N/A"

        name = info.get('longName') or info.get('shortName') or symbol.upper()

        response = f"**Key Stats: {name} ({symbol.upper()}, {exchange})**\n"
        response += f"- **Market Cap:** {cap_str}\n"
        response += f"- **P/E (Trailing):** {_g('trailingPE')}\n"
        response += f"- **P/E (Forward):** {_g('forwardPE')}\n"
        response += f"- **P/B Ratio:** {_g('priceToBook')}\n"
        response += f"- **EPS (Trailing):** {_g('trailingEps')}\n"
        response += f"- **ROE:** {_fmt_pct(info.get('returnOnEquity'))}\n"
        response += f"- **ROA:** {_fmt_pct(info.get('returnOnAssets'))}\n"
        response += f"- **Profit Margin:** {_fmt_pct(info.get('profitMargins'))}\n"
        response += f"- **Debt/Equity:** {_g('debtToEquity')}\n"
        response += f"- **Current Ratio:** {_g('currentRatio')}\n"
        response += f"- **Dividend Yield:** {dy_str}\n"
        response += f"- **Beta:** {_g('beta')}\n"
        response += f"- **52-Week High:** {format_inr(info.get('fiftyTwoWeekHigh'))}\n"
        response += f"- **52-Week Low:** {format_inr(info.get('fiftyTwoWeekLow'))}\n"
        response += f"- **Avg Volume (10d):** {_g('averageVolume10days')}\n"
        return response
    except Exception as e:
        return f"Error fetching key stats for {symbol}: {str(e)}"


def _fmt_pct(value) -> str:
    """Format a fractional value (0.15) as a percent string (15.00%)."""
    if value is None:
        return "N/A"
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "N/A"

@mcp.tool()
def get_corporate_actions(symbol: str, limit: int = 10, exchange: str = "NSE") -> str:
    """
    Get dividend, stock split, and capital gains history (corporate actions).

    :param symbol: Ticker symbol (e.g., 'RELIANCE', 'ITC').
    :param limit: Max recent events to show (default 10, max 50).
    :param exchange: 'NSE' or 'BSE'. Defaults to 'NSE'.
    """
    ticker_symbol = get_ticker(symbol, exchange)
    try:
        ticker = yf.Ticker(ticker_symbol)
        actions = _fetch(lambda: ticker.actions)
        if actions is None or actions.empty:
            return f"No corporate action history found for {symbol}."

        limit = min(max(1, limit), 50)
        actions = actions.tail(limit).copy()
        actions.index = pd.to_datetime(actions.index).strftime('%Y-%m-%d')

        # Drop empty columns to keep the table clean
        for col in ("Dividends", "Stock Splits", "Capital Gains"):
            if col in actions.columns and (actions[col].fillna(0) == 0).all():
                actions = actions.drop(columns=[col])

        try:
            table = actions.to_markdown()
        except ImportError:
            table = actions.to_string()

        # Summary line
        total_div = float(ticker.actions["Dividends"].sum()) if "Dividends" in ticker.actions else 0.0
        n_events = len(actions)

        response = f"**Corporate Actions: {symbol.upper()} ({exchange})**\n"
        response += f"- **Events shown:** {n_events} (most recent)\n"
        response += f"- **Total dividends (all-time):** {format_inr(total_div)}\n\n"
        response += table
        return response
    except Exception as e:
        return f"Error fetching corporate actions for {symbol}: {str(e)}"

@mcp.resource("stocks://supported")
def supported() -> str:
    return (
        "Indian Stock Market MCP\n"
        "Exchanges: NSE (.NS), BSE (.BO)\n"
        "Periods: 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max\n"
        "Intervals: 1d, 5d, 1wk, 1mo\n"
        "Tools: get_stock_quote, get_stock_history, get_stock_news, get_company_info\n"
    )

if __name__ == "__main__":
    mcp.run()