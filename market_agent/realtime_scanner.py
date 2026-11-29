"""
Real-Time Market Scanner & News Catalyst Trade Engine.
Detects real-time unusual institutional volume spikes, 52W high breakouts,
and pairs breaking news headlines with technical chart confirmations to suggest
high-conviction trade setups on demand.
"""
import re
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime
from typing import Dict, List, Any, Optional
from market_agent.config import INDIAN_STOCKS_UNIVERSE
from market_agent.stock_scanner import StockScanner
from market_agent.market_news import MarketNewsEngine


# Known keywords to ticker mappings
TICKER_KEYWORD_MAP = {
    "RELIANCE": "RELIANCE.NS",
    "TCS": "TCS.NS",
    "HDFC": "HDFCBANK.NS",
    "HDFCBANK": "HDFCBANK.NS",
    "ICICI": "ICICIBANK.NS",
    "ICICIBANK": "ICICIBANK.NS",
    "BHARTI": "BHARTIARTL.NS",
    "AIRTEL": "BHARTIARTL.NS",
    "SBI": "SBIN.NS",
    "SBIN": "SBIN.NS",
    "INFY": "INFY.NS",
    "INFOSYS": "INFY.NS",
    "L&T": "LT.NS",
    "LT": "LT.NS",
    "LARSEN": "LT.NS",
    "ITC": "ITC.NS",
    "TATA STEEL": "TATASTEEL.NS",
    "TATASTEEL": "TATASTEEL.NS",
    "MARUTI": "MARUTI.NS",
    "SUN PHARMA": "SUNPHARMA.NS",
    "SUNPHARMA": "SUNPHARMA.NS",
    "TITAN": "TITAN.NS",
    "BAJAJ FINANCE": "BAJFINANCE.NS",
    "BAJFINANCE": "BAJFINANCE.NS",
    "AXIS BANK": "AXISBANK.NS",
    "KOTAK": "KOTAKBANK.NS",
    "NTPC": "NTPC.NS",
    "ONGC": "ONGC.NS",
    "POWERGRID": "POWERGRID.NS",
    "ADANI ENTERPRISES": "ADANIENT.NS",
    "ADANIENT": "ADANIENT.NS",
    "ADANI PORTS": "ADANIPORTS.NS",
    "ADANIPORTS": "ADANIPORTS.NS",
    "COAL INDIA": "COALINDIA.NS",
    "WIPRO": "WIPRO.NS",
    "TRENT": "TRENT.NS",
    "BEL": "BEL.NS",
    "HAL": "HAL.NS",
    "DIXON": "DIXON.NS",
    "VEDANTA": "VEDL.NS",
    "VEDL": "VEDL.NS",
    "BHEL": "BHEL.NS",
    "DLF": "DLF.NS",
    "JINDAL STEEL": "JINDALSTEL.NS",
    "JSW STEEL": "JSWSTEEL.NS",
    "TVS MOTOR": "TVSMOTOR.NS"
}


class RealtimeMarketScanner:
    """Detects institutional breakout volume and pairs news with technical setups."""

    def __init__(self):
        self.news_engine = MarketNewsEngine()
        self.scanner = StockScanner()

    def scan_news_catalyst_trades(self) -> List[Dict[str, Any]]:
        """
        Parses live financial headlines, extracts corporate tickers,
        evaluates their technical charts, and generates news-backed trade ideas.
        """
        news = self.news_engine.get_latest_news(limit_per_feed=6)
        all_articles = news.get("Corporate", []) + news.get("India", [])

        detected_tickers = set()
        article_matches = []

        for item in all_articles:
            title_upper = item["title"].upper()
            for kw, symbol in TICKER_KEYWORD_MAP.items():
                pattern = r"\b" + re.escape(kw) + r"\b"
                if re.search(pattern, title_upper):
                    if symbol not in detected_tickers:
                        detected_tickers.add(symbol)
                        article_matches.append({
                            "symbol": symbol,
                            "keyword": kw,
                            "headline": item["title"],
                            "source": item.get("source", "Financial News"),
                            "link": item.get("link", "")
                        })
                    break

        if not detected_tickers:
            return []

        # Analyze technicals for detected tickers
        trade_setups = []
        for match in article_matches[:4]:
            sym = match["symbol"]
            res = self.scanner.analyze_single_stock(sym)
            if "error" in res:
                continue

            price = res["price"]
            r1 = res["r1"]
            s1 = res["s1"]
            pivot = res["pivot"]
            atr = res["atr"]

            # Classify catalyst direction
            is_bullish = res["rsi"] >= 50 and price >= res["ema50"]

            if is_bullish:
                entry = round(max(price, r1 * 0.998), 2)
                sl = round(entry - max(1.5 * atr, entry * 0.015), 2)
                risk = entry - sl
                t1 = round(entry + (1.6 * risk), 2)
                t2 = round(entry + (2.8 * risk), 2)
                bias_type = "BULLISH NEWS CATALYST 🟢"
            else:
                entry = round(min(price, s1 * 1.002), 2)
                sl = round(entry + max(1.5 * atr, entry * 0.015), 2)
                risk = sl - entry
                t1 = round(entry - (1.6 * risk), 2)
                t2 = round(entry - (2.8 * risk), 2)
                bias_type = "BEARISH NEWS PULLBACK 🔴"

            tv_url = f"https://www.tradingview.com/chart/?symbol=NSE%3A{res['symbol']}"

            trade_setups.append({
                "symbol": res["symbol"],
                "company_name": res["company_name"],
                "price": price,
                "change_pct": res["change_pct"],
                "headline": match["headline"],
                "source": match["source"],
                "bias_type": bias_type,
                "verdict": res["verdict"],
                "entry": entry,
                "sl": sl,
                "target1": t1,
                "target2": t2,
                "rr": f"1:{round(abs(t1-entry)/risk, 1)}",
                "rsi": res["rsi"],
                "tv_url": tv_url
            })

        return trade_setups

    def scan_unusual_volume_breakouts(self) -> List[Dict[str, Any]]:
        """
        Scans Indian universe for institutional volume surges (> 1.4x 20D average)
        and proximity to multi-month swing highs.
        """
        breakouts = []
        try:
            data = yf.download(
                INDIAN_STOCKS_UNIVERSE,
                period="3mo",
                interval="1d",
                group_by="ticker",
                progress=False,
                threads=True
            )
        except Exception as e:
            print(f"Error fetching batch data: {e}")
            return []

        for symbol in INDIAN_STOCKS_UNIVERSE:
            try:
                if symbol not in data:
                    continue
                df = data[symbol].dropna(subset=["Close"])
                if len(df) < 30:
                    continue

                df = self.scanner.calculate_technicals(df)
                latest = df.iloc[-1]
                price = float(latest["Close"])
                vol_ratio = float(latest["VOL_RATIO"]) if not np.isnan(latest["VOL_RATIO"]) else 1.0
                rsi = float(latest["RSI"])
                ema20 = float(latest["EMA20"])
                ema50 = float(latest["EMA50"])
                atr = float(latest["ATR"]) if not np.isnan(latest["ATR"]) else price * 0.015
                high_3m = float(df["High"].max())
                dist_high = ((high_3m - price) / high_3m) * 100

                # Check for high institutional volume spike or multi-month high proximity
                if (vol_ratio >= 1.3 or dist_high <= 2.5) and price > ema20 and 52 <= rsi <= 76:
                    entry = round(price, 2)
                    sl = round(entry - (1.5 * atr), 2)
                    risk = entry - sl
                    t1 = round(entry + (1.8 * risk), 2)
                    t2 = round(entry + (3.0 * risk), 2)

                    ticker_clean = symbol.replace(".NS", "")
                    tv_url = f"https://www.tradingview.com/chart/?symbol=NSE%3A{ticker_clean}"

                    breakouts.append({
                        "symbol": ticker_clean,
                        "price": price,
                        "vol_ratio": round(vol_ratio, 1),
                        "dist_high": round(dist_high, 1),
                        "rsi": round(rsi, 1),
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "rr": f"1:{round((t1-entry)/risk, 1)}",
                        "tv_url": tv_url,
                        "trigger": f"Unusual volume ({vol_ratio:.1f}x) + Trading {dist_high:.1f}% from 3-Month Peak"
                    })
            except Exception:
                continue

        breakouts.sort(key=lambda x: x["vol_ratio"], reverse=True)
        return breakouts[:3]

    def format_realtime_radar_text(
        self,
        news_trades: List[Dict[str, Any]],
        volume_trades: List[Dict[str, Any]]
    ) -> str:
        """Formats the real-time opportunity radar into Telegram Markdown."""
        lines = [
            "⚡ *REAL-TIME MARKET RADAR & OPPORTUNITY SCANNER*",
            f"📅 _{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_\n"
        ]

        # 1. News-Driven Catalysts
        if news_trades:
            lines.append("📰 *STOCKS IN NEWS + TECHNICAL CONFIRMATION:*")
            lines.append("_Real-time setups backed by corporate events & chart triggers_\n")
            for idx, item in enumerate(news_trades, 1):
                lines.append(f"*{idx}. {item['symbol']}* ({item['company_name']}) — `{item['bias_type']}`")
                lines.append(f"• *News Trigger:* \"_{item['headline']}_\"")
                lines.append(f"• *Current Price:* ₹{item['price']:,.2f} ({item['change_pct']:+.2f}%)")
                lines.append(f"• *Action Entry:* ₹{item['entry']:,.2f}  |  *Stop-Loss:* ₹{item['sl']:,.2f}")
                lines.append(f"• *Target 1:* ₹{item['target1']:,.2f}  |  *Target 2:* ₹{item['target2']:,.2f}")
                lines.append(f"• *Risk:Reward:* `{item['rr']}`  |  *RSI:* `{item['rsi']:.1f}`")
                lines.append(f"• *Live Chart:* [Open TradingView ↗]({item['tv_url']})")
                lines.append("")
        else:
            lines.append("ℹ️ _No fresh corporate news catalyst cross-confirmed with chart setups at this moment._\n")

        # 2. Institutional Volume Surges
        if volume_trades:
            lines.append("🔥 *INSTITUTIONAL VOLUME SURGES & BREAKOUTS:*")
            lines.append("_Stocks witnessing heavy institutional volume expansion_\n")
            for idx, item in enumerate(volume_trades, 1):
                lines.append(f"*{idx}. {item['symbol']}* — *₹{item['price']:,.2f}* (Vol: `{item['vol_ratio']}x Avg`)")
                lines.append(f"• *Breakout Context:* _{item['trigger']}_")
                lines.append(f"• *Buy Entry:* ₹{item['entry']:,.2f}  |  *SL:* ₹{item['sl']:,.2f}")
                lines.append(f"• *Target 1:* ₹{item['target1']:,.2f}  |  *Target 2:* ₹{item['target2']:,.2f}")
                lines.append(f"• *Live Chart:* [Open TradingView ↗]({item['tv_url']})")
                lines.append("")

        lines.append("⚠️ _Always manage position size and honor stop-loss levels. Capital preservation comes first._")
        return "\n".join(lines)
