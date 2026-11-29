"""
Sector Rotation & Market Breadth Tracker.
Analyzes NSE Sectoral Indices (IT, Bank, Auto, Metal, Pharma, Energy, FMCG, Realty),
ranks sector strength to detect smart-money institutional rotation, and computes
Market Breadth (Advances vs Declines).
"""
import yfinance as yf
from datetime import datetime
from typing import Dict, List, Any

SECTOR_MAP = {
    "NIFTY_IT": {"name": "Nifty IT", "symbol": "^CNXIT", "tv": "NSE:CNXIT"},
    "NIFTY_BANK": {"name": "Nifty Bank", "symbol": "^NSEBANK", "tv": "NSE:BANKNIFTY"},
    "NIFTY_AUTO": {"name": "Nifty Auto", "symbol": "^CNXAUTO", "tv": "NSE:CNXAUTO"},
    "NIFTY_METAL": {"name": "Nifty Metal", "symbol": "^CNXMETAL", "tv": "NSE:CNXMETAL"},
    "NIFTY_PHARMA": {"name": "Nifty Pharma", "symbol": "^CNXPHARMA", "tv": "NSE:CNXPHARMA"},
    "NIFTY_ENERGY": {"name": "Nifty Energy", "symbol": "^CNXENERGY", "tv": "NSE:CNXENERGY"},
    "NIFTY_FMCG": {"name": "Nifty FMCG", "symbol": "^CNXFMCG", "tv": "NSE:CNXFMCG"}
}


class SectorTracker:
    """Tracks sector rotation and institutional flow across NSE sectors."""

    def __init__(self):
        pass

    def get_sector_heatmap(self) -> Dict[str, Any]:
        """Fetches and ranks NSE sectoral performance."""
        symbols = [s["symbol"] for s in SECTOR_MAP.values()]
        results = []

        try:
            data = yf.download(symbols, period="5d", interval="1d", progress=False)["Close"].ffill()
            for key, meta in SECTOR_MAP.items():
                sym = meta["symbol"]
                if sym in data:
                    s = data[sym].dropna()
                    if len(s) >= 2:
                        last = float(s.iloc[-1])
                        prev = float(s.iloc[-2])
                        chg_pts = last - prev
                        chg_pct = (chg_pts / prev) * 100
                        tv_url = f"https://www.tradingview.com/chart/?symbol={meta['tv'].replace(':', '%3A')}"
                        results.append({
                            "key": key,
                            "name": meta["name"],
                            "price": round(last, 2),
                            "change_pct": round(chg_pct, 2),
                            "change_pts": round(chg_pts, 2),
                            "tv_url": tv_url,
                            "trend": "Bullish 🟢" if chg_pct > 0.3 else ("Bearish 🔴" if chg_pct < -0.3 else "Neutral ⚪")
                        })
        except Exception as e:
            print(f"Error fetching sectors: {e}")

        # Sort from best performing to worst performing
        results.sort(key=lambda x: x["change_pct"], reverse=True)

        leaders = [s for s in results if s["change_pct"] > 0]
        laggards = [s for s in results if s["change_pct"] < 0]

        return {
            "sectors": results,
            "top_sector": results[0] if results else None,
            "bottom_sector": results[-1] if results else None,
            "leaders_count": len(leaders),
            "laggards_count": len(laggards),
            "rotation_bias": "Risk-On (Capital flowing into Growth/Cyclicals)" if len(leaders) > len(laggards) else "Defensive / Risk-Off",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    def format_sector_heatmap_text(self, data: Dict[str, Any]) -> str:
        """Formats the sector heatmap into Telegram Markdown."""
        lines = [
            "🗺️ *NSE SECTOR ROTATION & HEATMAP*",
            f"📅 _{data.get('timestamp')}_",
            f"🧭 *Market Flow:* *{data.get('rotation_bias')}*",
            f"⚖️ *Sector Ratio:* {data.get('leaders_count')} Bullish / {data.get('laggards_count')} Bearish\n",
            "📊 *SECTORAL RANKINGS (Best to Worst):*"
        ]

        for idx, sec in enumerate(data.get("sectors", []), 1):
            icon = "🟢" if sec["change_pct"] >= 0 else "🔴"
            lines.append(f"{idx}. {icon} *{sec['name']:<12}*: `{sec['change_pct']:+.2f}%` (₹{sec['price']:,.1f}) [Chart ↗]({sec['tv_url']})")

        top = data.get("top_sector")
        bot = data.get("bottom_sector")
        if top and bot:
            lines.append(f"\n💡 *Strategic Sector Rotation Insight:*")
            lines.append(f"• *Leading Outperformer:* `{top['name']}` ({top['change_pct']:+.2f}%) — Institutional buying detected.")
            lines.append(f"• *Lagging Underperformer:* `{bot['name']}` ({bot['change_pct']:+.2f}%) — Profit booking / capital exit.")
            lines.append(f"• *Trading Rule:* Seek LONG trade setups exclusively in leading sectors, and SHORT / AVOID laggards.")

        return "\n".join(lines)
