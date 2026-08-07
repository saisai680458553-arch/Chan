# Crypto, Stocks, and Funding News -> Telegram Bot
# Place this file at scripts/crypto_news_bot.py
#
# Fetches:
# - Top crypto market data from CoinGecko
# - Stock prices for configured tickers via yfinance
# - News headlines from NewsAPI (if NEWSAPI_KEY provided) for three separate queries:
#   - crypto headlines (NEWS_QUERY_CRYPTO)
#   - stock/market headlines (NEWS_QUERY_STOCK)
#   - funding / venture headlines (NEWS_QUERY_FUNDING)
#
# Sends a single Telegram message that clearly separates and labels each section and each headline
# so crypto, stock, and funding news are not mixed.

import os
import requests
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# Configuration via environment variables:
NEWSAPI_KEY = os.getenv("NEWSAPI_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

COINGECKO_TOP_N = int(os.getenv("COINGECKO_TOP_N", "5"))
NEWS_QUERY_CRYPTO = os.getenv("NEWS_QUERY_CRYPTO", "crypto OR bitcoin OR ethereum")
NEWS_QUERY_STOCK = os.getenv("NEWS_QUERY_STOCK", "stock OR stocks OR market OR equities OR S&P OR Nasdaq")
NEWS_QUERY_FUNDING = os.getenv("NEWS_QUERY_FUNDING", "funding OR venture OR venture capital OR funding round OR raised OR seed OR Series A OR Series B")
STOCK_TICKERS = [t.strip().upper() for t in os.getenv("STOCK_TICKERS", "AAPL,MSFT,GOOGL,AMZN,TSLA").split(",") if t.strip()]

COINGECKO_MARKETS = "https://api.coingecko.com/api/v3/coins/markets"
NEWSAPI_EVERYTHING = "https://newsapi.org/v2/everything"
TELEGRAM_SEND = "https://api.telegram.org/bot{token}/sendMessage"


def fetch_top_coins(n=5):
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": n,
        "page": 1,
        "sparkline": False,
        "price_change_percentage": "24h",
    }
    try:
        r = requests.get(COINGECKO_MARKETS, params=params, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logging.exception("Error fetching CoinGecko markets: %s", e)
        return []


def fetch_stock_prices(tickers):
    # Uses yfinance if available (no API key required). Falls back to empty list if yfinance not present.
    try:
        import yfinance as yf
    except Exception as e:
        logging.warning("yfinance not available: %s. Install yfinance to enable stock quotes.", e)
        return []

    stocks = []
    for t in tickers:
        try:
            tk = yf.Ticker(t)
            # Try to get recent close prices
            hist = tk.history(period="2d")
            if hist is None or len(hist) == 0:
                logging.warning("No history for ticker %s", t)
                continue
            # Use the last available close and the previous close (if available) to compute change
            last_row = hist.iloc[-1]
            last_close = float(last_row.get("Close", float("nan")))
            prev_close = None
            if len(hist) >= 2:
                prev_close = float(hist.iloc[-2].get("Close", last_close))
            else:
                prev_close = last_close
            change_pct = ((last_close - prev_close) / prev_close) * 100 if prev_close and prev_close != 0 else 0.0
            stocks.append({"ticker": t, "price": last_close, "change_pct": change_pct})
        except Exception as e:
            logging.exception("Error fetching stock %s: %s", t, e)
    return stocks


def fetch_news(query, page_size=5):
    if not NEWSAPI_KEY:
        logging.info("No NEWSAPI_KEY provided — skipping news fetch for query: %s", query)
        return []
    params = {
        "q": query,
        "pageSize": page_size,
        "sortBy": "publishedAt",
        "language": "en",
    }
    headers = {"Authorization": NEWSAPI_KEY}
    try:
        r = requests.get(NEWSAPI_EVERYTHING, params=params, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()
        return data.get("articles", [])
    except Exception as e:
        logging.exception("Error fetching news from NewsAPI for query '%s': %s", query, e)
        return []


def build_message(coins, stocks, articles_crypto, articles_stock, articles_funding):
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"Market digest — {ts}"]
    lines.append("")
    # Cryptos
    if coins:
        lines.append("=== CRYPTO — Top coins (by market cap) ===")
        for c in coins:
            name = c.get("name")
            symbol = c.get("symbol", "").upper()
            price = c.get("current_price")
            change = c.get("price_change_percentage_24h")
            lines.append(f"- {name} ({symbol}): ${price:,.4f} ({change:+.2f}% 24h)")
        lines.append("")

    # Stocks
    if stocks:
        lines.append("=== STOCKS — Selected tickers ===")
        for s in stocks:
            lines.append(f"- {s['ticker']}: ${s['price']:,.2f} ({s['change_pct']:+.2f}% since previous close)")
        lines.append("")

    # Headlines separated by category — label each so they never mix
    lines.append("=== HEADLINES (each labeled) ===")

    if articles_crypto:
        lines.append("-- [CRYPTO] --")
        for a in articles_crypto:
            title = a.get("title")
            src = a.get("source", {}).get("name")
            url = a.get("url")
            lines.append(f"- {title} — {src}\n{url}")
        lines.append("")

    if articles_stock:
        lines.append("-- [STOCK/MARKET] --")
        for a in articles_stock:
            title = a.get("title")
            src = a.get("source", {}).get("name")
            url = a.get("url")
            lines.append(f"- {title} — {src}\n{url}")
        lines.append("")

    if articles_funding:
        lines.append("-- [FUNDING / VC / STARTUP ROUNDS] --")
        for a in articles_funding:
            title = a.get("title")
            src = a.get("source", {}).get("name")
            url = a.get("url")
            lines.append(f"- {title} — {src}\n{url}")
        lines.append("")

    lines.append("(automated summary — verify original sources and on-chain/exchange data before acting)")
    return "\n".join(lines)


def send_telegram(text, parse_mode=None):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logging.error("Missing Telegram configuration; cannot send message")
        return False
    url = TELEGRAM_SEND.format(token=TELEGRAM_BOT_TOKEN)
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    try:
        r = requests.post(url, json=payload, timeout=15)
        r.raise_for_status()
        logging.info("Message sent to Telegram chat %s", TELEGRAM_CHAT_ID)
        return True
    except Exception as e:
        logging.exception("Error sending Telegram message: %s", e)
        return False


def main():
    coins = fetch_top_coins(COINGECKO_TOP_N)
    stocks = fetch_stock_prices(STOCK_TICKERS)

    # News sections (will be empty if NEWSAPI_KEY not set)
    articles_crypto = fetch_news(NEWS_QUERY_CRYPTO, page_size=5)
    articles_stock = fetch_news(NEWS_QUERY_STOCK, page_size=5)
    articles_funding = fetch_news(NEWS_QUERY_FUNDING, page_size=5)

    msg = build_message(coins, stocks, articles_crypto, articles_stock, articles_funding)
    success = send_telegram(msg)
    if not success:
        logging.error("Failed to deliver message")


if __name__ == "__main__":
    main()
