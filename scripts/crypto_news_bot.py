# Crypto News + Prices -> Telegram Bot
# Place this file at scripts/crypto_news_bot.py
import os
import requests
import logging
from datetime import datetime

# Configuration via environment variables:
# - NEWSAPI_KEY (optional but recommended for richer news) - get one at https://newsapi.org
# - TELEGRAM_BOT_TOKEN (required to send messages)
# - TELEGRAM_CHAT_ID (required target chat id)
# - COINGECKO_TOP_N (optional, default 5)
# - NEWS_QUERY (optional, default "crypto OR bitcoin OR ethereum")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

COINGECKO_TOP_N = int(os.getenv("COINGECKO_TOP_N", "5"))
NEWS_QUERY = os.getenv("NEWS_QUERY", "crypto OR bitcoin OR ethereum")
NEWSAPI_KEY = os.getenv("NEWSAPI_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
    logging.error("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set in environment")

COINGECKO_MARKETS = (
    "https://api.coingecko.com/api/v3/coins/markets"
)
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


def fetch_news(query, page_size=5):
    # Prefer NewsAPI when key provided; otherwise attempt a lightweight web search via CryptoPanic or skip
    if NEWSAPI_KEY:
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
            logging.exception("Error fetching news from NewsAPI: %s", e)
            return []
    else:
        logging.info("No NEWSAPI_KEY provided — skipping news fetch. Set NEWSAPI_KEY to enable news retrieval.")
        return []


def build_message(coins, articles):
    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"Crypto digest — {ts}"]
    lines.append("")
    if coins:
        lines.append("Top coins (by market cap):")
        for c in coins:
            name = c.get("name")
            symbol = c.get("symbol", "").upper()
            price = c.get("current_price")
            change = c.get("price_change_percentage_24h")
            lines.append(f"- {name} ({symbol}): ${price:,.4f} ({change:+.2f}% 24h)")
        lines.append("")
    if articles:
        lines.append("Latest headlines:")
        for a in articles:
            title = a.get("title")
            src = a.get("source", {}).get("name")
            url = a.get("url")
            lines.append(f"- {title} — {src}\n{url}")
        lines.append("")
    lines.append("(automated summary — verify original sources before acting)")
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
    articles = fetch_news(NEWS_QUERY, page_size=5)
    msg = build_message(coins, articles)
    success = send_telegram(msg)
    if not success:
        logging.error("Failed to deliver message")


if __name__ == "__main__":
    main()
