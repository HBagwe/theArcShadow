"""
Market News & Global Macro Aggregator.
Fetches global indices data, currency/commodity prices, and live RSS news.
"""
import re
import html
import feedparser
import yfinance as yf
from datetime import datetime
from typing import Dict, List, Any
from market_agent.config import GLOBAL_MARKETS, NEWS_FEEDS


def clean_html(text: str) -> str:
    """Strip HTML tags and unescape HTML entities."""
    if not text:
        return ""
    clean = re.sub(r"<[^>]+>", "", text)
    clean = html.unescape(clean)
    return " ".join(clean.split())


class MarketNewsEngine:
    """Engine to fetch global market data and financial news."""

    def __init__(self):
        pass

    def get_global_market_snapshot(self) -> Dict[str, Any]:
        """
        Fetches current status of major global indices, commodities, and currencies.
        Returns a structured dictionary with grouped data and calculated sentiment.
        """
        results = {
            "US": [],
            "Europe": [],
            "Asia": [],
            "India": [],
            "Commodities_Forex": [],
            "overall_sentiment": "Neutral",
            "bullish_count": 0,
            "bearish_count": 0,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        tickers = list(GLOBAL_MARKETS.keys())
        try:
            # Download recent data for all symbols
            data = yf.download(tickers, period="5d", interval="1d", progress=False)
            close_prices = data["Close"]

            for symbol, meta in GLOBAL_MARKETS.items():
                if symbol not in close_prices:
                    continue
                series = close_prices[symbol].dropna()
                if len(series) < 2:
                    continue

                last_price = float(series.iloc[-1])
                prev_price = float(series.iloc[-2])
                change_pts = last_price - prev_price
                change_pct = (change_pts / prev_price) * 100

                status = "Bullish" if change_pct > 0.1 else ("Bearish" if change_pct < -0.1 else "Flat")
                # Only count equity indices toward global equity sentiment (skip VIX/Yields/USD strength inverse)
                if meta["region"] in ["US", "Europe", "Asia", "India"]:
                    if status == "Bullish":
                        results["bullish_count"] += 1
                    elif status == "Bearish":
                        results["bearish_count"] += 1

                item = {
                    "symbol": symbol,
                    "name": meta["name"],
                    "flag": meta["flag"],
                    "price": last_price,
                    "change_pts": change_pts,
                    "change_pct": change_pct,
                    "status": status,
                    "region": meta["region"]
                }

                if meta["region"] == "US":
                    results["US"].append(item)
                elif meta["region"] == "Europe":
                    results["Europe"].append(item)
                elif meta["region"] == "Asia":
                    results["Asia"].append(item)
                elif meta["region"] == "India":
                    results["India"].append(item)
                else:
                    results["Commodities_Forex"].append(item)

        except Exception as e:
            results["error"] = str(e)

        # Gauge Global Sentiment
        total = results["bullish_count"] + results["bearish_count"]
        if total > 0:
            bull_ratio = results["bullish_count"] / total
            if bull_ratio >= 0.70:
                results["overall_sentiment"] = "Strongly Bullish 🟢🟢"
            elif bull_ratio >= 0.55:
                results["overall_sentiment"] = "Mildly Bullish 🟢"
            elif bull_ratio <= 0.30:
                results["overall_sentiment"] = "Strongly Bearish 🔴🔴"
            elif bull_ratio <= 0.45:
                results["overall_sentiment"] = "Mildly Bearish 🔴"
            else:
                results["overall_sentiment"] = "Mixed / Consolidation ⚪"

        return results

    def get_latest_news(self, limit_per_feed: int = 5) -> Dict[str, List[Dict[str, str]]]:
        """
        Parses RSS feeds and groups news into Global, US, India, and Corporate categories.
        Deduplicates headlines to avoid clutter.
        """
        categorized_news = {
            "Global": [],
            "US": [],
            "India": [],
            "Corporate": []
        }
        seen_titles = set()

        for feed_id, meta in NEWS_FEEDS.items():
            try:
                feed = feedparser.parse(meta["url"])
                entries = feed.entries[:limit_per_feed]

                for entry in entries:
                    raw_title = entry.get("title", "")
                    clean_t = clean_html(raw_title)

                    # Deduplication key (first 7 words)
                    dedup_key = " ".join(clean_t.lower().split()[:7])
                    if not clean_t or dedup_key in seen_titles:
                        continue
                    seen_titles.add(dedup_key)

                    link = entry.get("link", "")
                    summary = clean_html(entry.get("summary", ""))
                    published = entry.get("published", "")

                    news_item = {
                        "title": clean_t,
                        "link": link,
                        "summary": summary[:200] + "..." if len(summary) > 200 else summary,
                        "source": meta["name"],
                        "published": published
                    }

                    category = meta.get("category", "India")
                    lower_t = clean_t.lower()
                    if category == "US":
                        categorized_news["US"].append(news_item)
                    elif category == "Global":
                        categorized_news["Global"].append(news_item)
                    elif any(w in lower_t for w in ["shares", "q2", "q3", "q4", "dividend", "profit", "order", "board", "tata", "reliance", "hcl", "infy", "adani"]):
                        categorized_news["Corporate"].append(news_item)
                    else:
                        categorized_news["India"].append(news_item)

            except Exception as e:
                print(f"Error fetching RSS feed {meta['name']}: {e}")

        return categorized_news

    def format_market_snapshot_text(self, snapshot: Dict[str, Any]) -> str:
        """Formats the market snapshot into Telegram-ready Markdown."""
        lines = []
        lines.append("🌐 *GLOBAL MARKET PULSE & MACRO*")
        lines.append(f"📅 _{snapshot.get('timestamp')}_")
        lines.append(f"🎯 *Global Equity Sentiment:* {snapshot.get('overall_sentiment', 'Neutral')}\n")

        # US Markets
        if snapshot.get("US"):
            lines.append("🇺🇸 *US Indices (Wall Street)*")
            for item in snapshot["US"]:
                icon = "🟢" if item["change_pct"] >= 0 else "🔴"
                lines.append(f"{icon} `{item['name']:<14}`: *{item['price']:,.2f}* ({item['change_pct']:+.2f}%)")
            lines.append("")

        # Asian Markets
        if snapshot.get("Asia"):
            lines.append("🌏 *Asian Markets*")
            for item in snapshot["Asia"]:
                icon = "🟢" if item["change_pct"] >= 0 else "🔴"
                lines.append(f"{icon} `{item['name']:<14}`: *{item['price']:,.2f}* ({item['change_pct']:+.2f}%)")
            lines.append("")

        # European Markets
        if snapshot.get("Europe"):
            lines.append("🇪🇺 *European Markets*")
            for item in snapshot["Europe"]:
                icon = "🟢" if item["change_pct"] >= 0 else "🔴"
                lines.append(f"{icon} `{item['name']:<14}`: *{item['price']:,.2f}* ({item['change_pct']:+.2f}%)")
            lines.append("")

        # Indian Benchmarks
        if snapshot.get("India"):
            lines.append("🇮🇳 *Indian Benchmarks*")
            for item in snapshot["India"]:
                icon = "🟢" if item["change_pct"] >= 0 else "🔴"
                lines.append(f"{icon} `{item['name']:<14}`: *{item['price']:,.2f}* ({item['change_pct']:+.2f}%)")
            lines.append("")

        # Commodities, Macro & Forex
        if snapshot.get("Commodities_Forex"):
            lines.append("🛢️ *Macro, Volatility, Commodities & Crypto*")
            for item in snapshot["Commodities_Forex"]:
                icon = "🟢" if item["change_pct"] >= 0 else "🔴"
                lines.append(f"{icon} `{item['name']:<16}`: *{item['price']:,.2f}* ({item['change_pct']:+.2f}%)")
            lines.append("")

        return "\n".join(lines)

    def format_news_text(self, news: Dict[str, List[Dict[str, str]]], max_items: int = 4) -> str:
        """Formats news headlines into clean Telegram Markdown."""
        lines = []
        lines.append("📰 *TOP GLOBAL & INDIAN MARKET HEADLINES*\n")

        if news.get("India"):
            lines.append("🇮🇳 *India & Economy:*")
            for item in news["India"][:max_items]:
                lines.append(f"• *{item['title']}*")
                if item.get("source"):
                    lines.append(f"  ↳ _{item['source']}_")
            lines.append("")

        if news.get("Corporate"):
            lines.append("🏢 *India Stocks & Corporate Triggers:*")
            for item in news["Corporate"][:max_items]:
                lines.append(f"• *{item['title']}*")
                if item.get("source"):
                    lines.append(f"  ↳ _{item['source']}_")
            lines.append("")

        if news.get("US"):
            lines.append("🇺🇸 *Wall Street & US Stocks:*")
            for item in news["US"][:max_items]:
                lines.append(f"• *{item['title']}*")
                if item.get("source"):
                    lines.append(f"  ↳ _{item['source']}_")
            lines.append("")

        if news.get("Global"):
            lines.append("🌍 *Global Macro & Geopolitics:*")
            for item in news["Global"][:max_items]:
                lines.append(f"• *{item['title']}*")
                if item.get("source"):
                    lines.append(f"  ↳ _{item['source']}_")
            lines.append("")

        return "\n".join(lines)
