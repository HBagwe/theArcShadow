"""
Global Market Deep Insights & US Stock Market Scanner (NYSE / NASDAQ).
Provides:
1. Regional Global Equity Insights (Americas, Europe, Asia-Pacific, India)
   with multi-timeframe returns (1D, 5D, 1M), EMA trend status, and Macro Risk Regime
   (CBOE VIX, US 10Y Yield, Dollar Index DXY, Crude, Gold, Bitcoin).
2. Daily US Stock Market Technical Screener (Momentum/Intraday & Swing Setups)
   with exact USD ($) Entry, Stop-Loss, Target 1, Target 2, Risk:Reward,
   US Sector ETF Rotation, and TradingView Chart Links.
3. On-demand Single US Stock Technical Dossier.
"""
import feedparser
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime
from typing import Dict, List, Any, Optional
from market_agent.config import US_STOCKS_UNIVERSE, US_SECTOR_ETFS
from market_agent.stock_scanner import StockScanner
from market_agent.market_news import clean_html


GLOBAL_INDICES_META = {
    # Americas
    "^GSPC": {"name": "S&P 500", "region": "Americas", "tv": "SP:SPX"},
    "^IXIC": {"name": "Nasdaq Comp", "region": "Americas", "tv": "NASDAQ:IXIC"},
    "^DJI": {"name": "Dow Jones", "region": "Americas", "tv": "DJ:DJI"},
    "^RUT": {"name": "Russell 2000", "region": "Americas", "tv": "TVC:RUT"},
    # Europe
    "^FTSE": {"name": "FTSE 100 (UK)", "region": "Europe", "tv": "TVC:UKX"},
    "^GDAXI": {"name": "DAX (Germany)", "region": "Europe", "tv": "XETR:DAX"},
    "^FCHI": {"name": "CAC 40 (France)", "region": "Europe", "tv": "EURONEXT:PX1"},
    # Asia-Pacific & India
    "^N225": {"name": "Nikkei 225 (JP)", "region": "Asia-Pacific", "tv": "TVC:NI225"},
    "^HSI": {"name": "Hang Seng (HK)", "region": "Asia-Pacific", "tv": "HSI:HSI"},
    "^KS11": {"name": "KOSPI (Korea)", "region": "Asia-Pacific", "tv": "KRX:KOSPI"},
    "000001.SS": {"name": "Shanghai (CN)", "region": "Asia-Pacific", "tv": "SSE:000001"},
    "^NSEI": {"name": "Nifty 50 (IN)", "region": "Asia-Pacific", "tv": "NSE:NIFTY"},
    # Macro Barometers
    "^VIX": {"name": "CBOE VIX", "region": "Macro", "tv": "CBOE:VIX"},
    "DX-Y.NYB": {"name": "US Dollar (DXY)", "region": "Macro", "tv": "TVC:DXY"},
    "^TNX": {"name": "US 10Y Yield", "region": "Macro", "tv": "TVC:US10Y"},
    "BZ=F": {"name": "Brent Crude", "region": "Macro", "tv": "TVC:UKOIL"},
    "GC=F": {"name": "Gold", "region": "Macro", "tv": "TVC:GOLD"},
    "BTC-USD": {"name": "Bitcoin", "region": "Macro", "tv": "BITSTAMP:BTCUSD"},
}


class USGlobalMarketEngine:
    """Global macro market insights & US equity daily trade screener."""

    def __init__(self, universe: Optional[List[str]] = None):
        self.universe = universe or US_STOCKS_UNIVERSE

    @staticmethod
    def get_tv_url(symbol: str) -> str:
        """Returns direct TradingView chart URL."""
        clean = symbol.replace(".NS", "").replace(".BO", "").replace(":", "%3A")
        return f"https://www.tradingview.com/chart/?symbol={clean}"

    # ------------------------------------------------------------------
    # 1. GLOBAL STOCK MARKET DEEP INSIGHTS
    # ------------------------------------------------------------------
    def get_global_insights(self) -> Dict[str, Any]:
        """
        Analyzes global indices across Americas, Europe, Asia-Pacific, and Macro gauges
        with 1D, 5D, and 1M performance + 20EMA trend classification & actionable insights.
        """
        tickers = list(GLOBAL_INDICES_META.keys())
        grouped = {
            "Americas": [],
            "Europe": [],
            "Asia-Pacific": [],
            "Macro": []
        }

        try:
            data = yf.download(tickers, period="2mo", interval="1d", progress=False)["Close"].ffill()
        except Exception as e:
            return {"error": f"Failed fetching global market insights: {e}"}

        for sym, meta in GLOBAL_INDICES_META.items():
            if sym not in data:
                continue
            s = data[sym].dropna()
            if len(s) < 6:
                continue

            last = float(s.iloc[-1])
            prev_1d = float(s.iloc[-2])
            prev_5d = float(s.iloc[-6]) if len(s) >= 6 else prev_1d
            prev_1m = float(s.iloc[-22]) if len(s) >= 22 else float(s.iloc[0])

            chg_1d = ((last - prev_1d) / prev_1d) * 100
            chg_5d = ((last - prev_5d) / prev_5d) * 100
            chg_1m = ((last - prev_1m) / prev_1m) * 100

            ema20 = float(s.ewm(span=20, adjust=False).mean().iloc[-1])
            trend = "Uptrend 📈" if last > ema20 else "Below 20EMA 📉"

            grouped[meta["region"]].append({
                "symbol": sym,
                "name": meta["name"],
                "price": round(last, 2),
                "chg_1d": round(chg_1d, 2),
                "chg_5d": round(chg_5d, 2),
                "chg_1m": round(chg_1m, 2),
                "trend": trend,
                "above_ema20": last > ema20,
                "tv_url": self.get_tv_url(meta["tv"])
            })

        # Synthesize Strategic Insights
        insights = self._derive_global_insights(grouped)

        return {
            "regions": grouped,
            "insights": insights,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    def _derive_global_insights(self, grouped: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
        """Generates institutional global macro takeaways from regional & macro metrics."""
        equities = grouped["Americas"] + grouped["Europe"] + grouped["Asia-Pacific"]
        bullish_1d = sum(1 for x in equities if x["chg_1d"] > 0)
        uptrend_count = sum(1 for x in equities if x["above_ema20"])
        total_eq = max(len(equities), 1)

        macro_map = {x["symbol"]: x for x in grouped["Macro"]}
        us_map = {x["symbol"]: x for x in grouped["Americas"]}

        vix = macro_map.get("^VIX", {})
        dxy = macro_map.get("DX-Y.NYB", {})
        tnx = macro_map.get("^TNX", {})
        crude = macro_map.get("BZ=F", {})
        gold = macro_map.get("GC=F", {})
        btc = macro_map.get("BTC-USD", {})

        vix_val = vix.get("price", 16.0)
        if vix_val < 15:
            risk_regime = "Risk-On / Low Fear 🟢"
            vix_note = f"CBOE VIX at {vix_val:.2f} signals calm Wall Street sentiment favoring steady equity rallies."
        elif vix_val <= 21:
            risk_regime = "Balanced / Moderate Volatility 🟡"
            vix_note = f"CBOE VIX at {vix_val:.2f} indicates normal institutional hedging; focus on stock selection."
        else:
            risk_regime = "Risk-Off / Elevated Fear 🔴"
            vix_note = f"CBOE VIX elevated at {vix_val:.2f} — expect sharp intraday swings; tighten stop-losses."

        # Style Rotation: Nasdaq (Growth/Tech) vs Dow Jones & Russell 2000 (Value/Small-caps)
        ndx_1d = us_map.get("^IXIC", {}).get("chg_1d", 0.0)
        dji_1d = us_map.get("^DJI", {}).get("chg_1d", 0.0)
        rut_1d = us_map.get("^RUT", {}).get("chg_1d", 0.0)

        if ndx_1d > dji_1d + 0.3:
            us_rotation = "Tech & AI Growth Leading (Nasdaq outperforming Dow Jones)"
        elif dji_1d > ndx_1d + 0.3:
            us_rotation = "Value & Cyclical Rotation (Dow/Industrials outperforming Big Tech)"
        elif rut_1d > ndx_1d + 0.4:
            us_rotation = "Broad Risk-On Breadth (Small-cap Russell 2000 leading rally)"
        else:
            us_rotation = "Balanced Index Participation across Large & Growth Caps"

        # Regional Leader & Laggard (by 5-Day momentum)
        sorted_eq = sorted(equities, key=lambda x: x["chg_5d"], reverse=True)
        leader = sorted_eq[0] if sorted_eq else None
        laggard = sorted_eq[-1] if sorted_eq else None

        takeaways = [vix_note]

        if tnx:
            if tnx["chg_1d"] > 1.2 or tnx["price"] > 4.5:
                takeaways.append(f"US 10Y Yield at {tnx['price']:.2f}% ({tnx['chg_1d']:+.2f}%) — elevated yields can pressure high-multiple tech valuations.")
            else:
                takeaways.append(f"US 10Y Yield stable at {tnx['price']:.2f}% ({tnx['chg_1d']:+.2f}%) — supportive backdrop for equities.")

        if dxy:
            if dxy["chg_1d"] > 0.3:
                takeaways.append(f"US Dollar Index (DXY) strengthening at {dxy['price']:.2f} ({dxy['chg_1d']:+.2f}%) — mild headwind for Emerging Markets & Commodities.")
            else:
                takeaways.append(f"US Dollar (DXY) at {dxy['price']:.2f} ({dxy['chg_1d']:+.2f}%) — eases pressure on Emerging Markets & Asia.")

        if crude and gold:
            takeaways.append(f"Brent Crude at ${crude['price']:.2f} ({crude['chg_1d']:+.2f}%) | Gold at ${gold['price']:,.1f} ({gold['chg_1d']:+.2f}%).")

        if btc:
            takeaways.append(f"Crypto Risk Appetite: Bitcoin at ${btc['price']:,.0f} ({btc['chg_1d']:+.2f}% 1D, {btc['chg_5d']:+.2f}% 5D).")

        return {
            "risk_regime": risk_regime,
            "global_breadth": f"{bullish_1d}/{total_eq} Indices Green (1D) | {uptrend_count}/{total_eq} Above 20-EMA",
            "us_rotation": us_rotation,
            "weekly_leader": leader,
            "weekly_laggard": laggard,
            "takeaways": takeaways
        }

    def format_global_insights_text(self, data: Dict[str, Any]) -> str:
        """Formats deep global market insights into Telegram Markdown."""
        if "error" in data:
            return f"❌ {data['error']}"

        ins = data["insights"]
        reg = data["regions"]
        lines = [
            "🌍 *GLOBAL STOCK MARKETS DEEP INSIGHTS*",
            f"📅 _{data.get('timestamp')}_",
            f"🧭 *Risk Regime:* *{ins['risk_regime']}*",
            f"📊 *Global Breadth:* `{ins['global_breadth']}`",
            f"🔄 *US Style Flow:* _{ins['us_rotation']}_\n"
        ]

        for region_name in ["Americas", "Europe", "Asia-Pacific"]:
            items = reg.get(region_name, [])
            if not items:
                continue
            icon = "🇺🇸" if region_name == "Americas" else ("🇪🇺" if region_name == "Europe" else "🌏")
            lines.append(f"{icon} *{region_name} Markets (1D | 5D | 1M):*")
            for it in items:
                dot = "🟢" if it["chg_1d"] >= 0 else "🔴"
                lines.append(
                    f"{dot} [{it['name']}]({it['tv_url']}): *{it['price']:,.2f}* "
                    f"(`{it['chg_1d']:+.2f}%` | 5D `{it['chg_5d']:+.1f}%` | 1M `{it['chg_1m']:+.1f}%`) · {it['trend']}"
                )
            lines.append("")

        macro_items = reg.get("Macro", [])
        if macro_items:
            lines.append("🌪️ *Macro, Yields, Commodities & Crypto:*")
            for it in macro_items:
                dot = "🟢" if it["chg_1d"] >= 0 else "🔴"
                lines.append(f"{dot} [{it['name']}]({it['tv_url']}): *{it['price']:,.2f}* (`{it['chg_1d']:+.2f}%` 1D | 5D `{it['chg_5d']:+.1f}%`)")
            lines.append("")

        lines.append("🧠 *KEY MACRO & CROSS-MARKET INSIGHTS:*")
        if ins.get("weekly_leader") and ins.get("weekly_laggard"):
            ldr = ins["weekly_leader"]
            lag = ins["weekly_laggard"]
            lines.append(f"• 🏆 *5-Day Global Leader:* *{ldr['name']}* (`{ldr['chg_5d']:+.2f}%`)")
            lines.append(f"• 📉 *5-Day Global Laggard:* *{lag['name']}* (`{lag['chg_5d']:+.2f}%`)")

        for note in ins.get("takeaways", []):
            lines.append(f"• {note}")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 2. US SECTOR ROTATION & DAILY US STOCK PICKS
    # ------------------------------------------------------------------
    def get_us_sector_pulse(self) -> List[Dict[str, Any]]:
        """Fetches US Sector ETF performance ranked best to worst."""
        syms = list(US_SECTOR_ETFS.keys())
        sectors = []
        try:
            data = yf.download(syms, period="5d", interval="1d", progress=False)["Close"].ffill()
            for sym, meta in US_SECTOR_ETFS.items():
                if sym in data:
                    s = data[sym].dropna()
                    if len(s) >= 2:
                        last = float(s.iloc[-1])
                        prev = float(s.iloc[-2])
                        chg = ((last - prev) / prev) * 100
                        sectors.append({
                            "symbol": sym,
                            "name": meta["name"],
                            "price": round(last, 2),
                            "chg_pct": round(chg, 2),
                            "tv_url": self.get_tv_url(meta["tv"])
                        })
        except Exception as e:
            print(f"Error fetching US sectors: {e}")

        sectors.sort(key=lambda x: x["chg_pct"], reverse=True)
        return sectors

    def scan_us_stocks(self) -> Dict[str, Any]:
        """
        Scans US_STOCKS_UNIVERSE (NYSE/NASDAQ) for:
        - Daily Momentum / Intraday setups (LONG & SHORT)
        - Daily Swing setups (EMA Pullbacks & 6M High Breakouts)
        - Watchlist Momentum Leaders (fallback if strict triggers are sparse)
        """
        momentum_picks = []
        swing_picks = []
        all_scored = []

        try:
            raw_data = yf.download(
                self.universe,
                period="6mo",
                interval="1d",
                group_by="ticker",
                progress=False,
                threads=True
            )
        except Exception as e:
            print(f"Error downloading US stocks: {e}")
            return {"momentum": [], "swing": [], "leaders": [], "sectors": []}

        for symbol in self.universe:
            try:
                if len(self.universe) == 1:
                    df = raw_data
                else:
                    if symbol not in raw_data:
                        continue
                    df = raw_data[symbol].dropna(subset=["Close"])

                if len(df) < 50:
                    continue

                df = StockScanner.calculate_technicals(df)
                latest = df.iloc[-1]
                prev = df.iloc[-2]

                price = float(latest["Close"])
                prev_close = float(prev["Close"])
                chg_pct = ((price - prev_close) / prev_close) * 100
                rsi = float(latest["RSI"])
                ema20 = float(latest["EMA20"])
                ema50 = float(latest["EMA50"])
                ema200 = float(latest["EMA200"])
                atr = float(latest["ATR"]) if not np.isnan(latest["ATR"]) else price * 0.02
                vol_ratio = float(latest["VOL_RATIO"]) if not np.isnan(latest["VOL_RATIO"]) else 1.0
                cpr_width = float(latest["CPR_WIDTH"]) if not np.isnan(latest["CPR_WIDTH"]) else 0.5
                pdh = float(latest["PDH"])
                pdl = float(latest["PDL"])

                high_6m = float(df["High"].max())
                dist_high = ((high_6m - price) / high_6m) * 100
                tv_url = self.get_tv_url(symbol)

                # Track overall score for Top Leaders fallback
                trend_score = 0
                if price > ema20: trend_score += 25
                if price > ema50: trend_score += 20
                if ema20 > ema50: trend_score += 15
                if price > ema200: trend_score += 15
                trend_score += min(vol_ratio * 10, 25)
                if 52 <= rsi <= 72: trend_score += 15

                all_scored.append({
                    "symbol": symbol,
                    "price": round(price, 2),
                    "chg_pct": round(chg_pct, 2),
                    "rsi": round(rsi, 1),
                    "vol_ratio": round(vol_ratio, 1),
                    "ema20": round(ema20, 2),
                    "ema50": round(ema50, 2),
                    "atr": atr,
                    "dist_high": round(dist_high, 1),
                    "tv_url": tv_url,
                    "score": trend_score
                })

                # 1. US Momentum / Intraday Long
                if price > ema20 and 52 <= rsi <= 74 and (vol_ratio >= 1.1 or cpr_width < 0.4):
                    entry = round(max(price, pdh * 0.998), 2)
                    sl = round(entry - max(1.2 * atr, entry * 0.012), 2)
                    risk = entry - sl
                    t1 = round(entry + (1.5 * risk), 2)
                    t2 = round(entry + (2.5 * risk), 2)
                    score = (vol_ratio * 20) + (rsi * 0.5) + (10 if cpr_width < 0.3 else 0)

                    momentum_picks.append({
                        "symbol": symbol,
                        "type": "US MOMENTUM BUY 📈",
                        "direction": "LONG",
                        "price": price,
                        "chg_pct": round(chg_pct, 2),
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "rr": f"1:{round((t1 - entry) / risk, 1)}",
                        "rsi": round(rsi, 1),
                        "vol_surge": f"{vol_ratio:.1f}x Avg",
                        "trigger": "Holding above 20 EMA with bullish RSI & breakout pressure near PDH",
                        "tv_url": tv_url,
                        "score": score
                    })

                # 2. US Momentum / Intraday Short
                elif price < ema20 and 26 <= rsi <= 45 and (vol_ratio >= 1.1 or cpr_width < 0.4):
                    entry = round(min(price, pdl * 1.002), 2)
                    sl = round(entry + max(1.2 * atr, entry * 0.012), 2)
                    risk = sl - entry
                    t1 = round(entry - (1.5 * risk), 2)
                    t2 = round(entry - (2.5 * risk), 2)
                    score = (vol_ratio * 20) + ((100 - rsi) * 0.5)

                    momentum_picks.append({
                        "symbol": symbol,
                        "type": "US MOMENTUM SHORT 📉",
                        "direction": "SHORT",
                        "price": price,
                        "chg_pct": round(chg_pct, 2),
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "rr": f"1:{round((entry - t1) / risk, 1)}",
                        "rsi": round(rsi, 1),
                        "vol_surge": f"{vol_ratio:.1f}x Avg",
                        "trigger": "Weakness below 20 EMA & PDL with bearish momentum",
                        "tv_url": tv_url,
                        "score": score
                    })

                # 3. US Swing Trade Setups (3-10 Days)
                is_bull_trend = price > ema50 and ema20 > ema50
                near_ema20 = abs(price - ema20) / price < 0.02
                near_ema50 = abs(price - ema50) / price < 0.022

                if is_bull_trend and (near_ema20 or near_ema50) and 46 <= rsi <= 66:
                    entry = round(price, 2)
                    sl = round(min(ema50 * 0.98, entry - (1.8 * atr)), 2)
                    risk = entry - sl
                    t1 = round(entry + (2.0 * risk), 2)
                    t2 = round(entry + (3.2 * risk), 2)
                    swing_picks.append({
                        "symbol": symbol,
                        "type": "US SWING BUY (EMA Pullback) 🚀",
                        "price": price,
                        "chg_pct": round(chg_pct, 2),
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "holding": "3 - 10 Days",
                        "rr": f"1:{round((t1 - entry) / risk, 1)}",
                        "rsi": round(rsi, 1),
                        "trigger": "Healthy pullback to 20/50 EMA in established Wall St uptrend",
                        "tv_url": tv_url,
                        "score": 80 + (vol_ratio * 10) - dist_high
                    })
                elif is_bull_trend and dist_high <= 4.0 and vol_ratio >= 1.15 and 55 <= rsi <= 76:
                    entry = round(price, 2)
                    sl = round(entry - (1.6 * atr), 2)
                    risk = entry - sl
                    t1 = round(entry + (2.0 * risk), 2)
                    t2 = round(entry + (3.2 * risk), 2)
                    swing_picks.append({
                        "symbol": symbol,
                        "type": "US SWING BUY (6M High Breakout) 💥",
                        "price": price,
                        "chg_pct": round(chg_pct, 2),
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "holding": "5 - 15 Days",
                        "rr": f"1:{round((t1 - entry) / risk, 1)}",
                        "rsi": round(rsi, 1),
                        "trigger": f"Breaking out near 6-Month High ({dist_high:.1f}% away) on {vol_ratio:.1f}x volume",
                        "tv_url": tv_url,
                        "score": 90 + (vol_ratio * 15)
                    })

            except Exception:
                continue

        momentum_picks.sort(key=lambda x: x["score"], reverse=True)
        swing_picks.sort(key=lambda x: x["score"], reverse=True)
        all_scored.sort(key=lambda x: x["score"], reverse=True)

        sectors = self.get_us_sector_pulse()

        return {
            "momentum": momentum_picks[:3],
            "swing": swing_picks[:3],
            "leaders": all_scored[:4],
            "sectors": sectors,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    def format_us_picks_text(self, scan: Dict[str, Any]) -> str:
        """Formats daily US stock picks & sector rotation into Telegram Markdown."""
        lines = [
            "🇺🇸 *DAILY US STOCK MARKET PICKS (NYSE / NASDAQ)*",
            f"📅 _{scan.get('timestamp')}_\n"
        ]

        # US Sector Pulse
        sectors = scan.get("sectors", [])
        if sectors:
            top_sec = sectors[0]
            bot_sec = sectors[-1]
            sec_str = " | ".join([f"{'🟢' if s['chg_pct'] >= 0 else '🔴'} {s['symbol']} `{s['chg_pct']:+.1f}%`" for s in sectors[:4]])
            lines.append("🏭 *Wall Street Leading Sectors:*")
            lines.append(sec_str)
            lines.append(f"↳ *Leader:* `{top_sec['name']}` ({top_sec['chg_pct']:+.2f}%) | *Laggard:* `{bot_sec['name']}` ({bot_sec['chg_pct']:+.2f}%)\n")

        # Momentum Picks
        mom = scan.get("momentum", [])
        if mom:
            lines.append("⚡ *TOP US MOMENTUM / INTRADAY SETUPS:*\n")
            for idx, item in enumerate(mom[:2], 1):
                lines.append(f"*{idx}. {item['symbol']}* (`{item['chg_pct']:+.2f}%`) — `{item['type']}`")
                lines.append(f"• *Entry:* ${item['entry']:,.2f}  |  *SL:* ${item['sl']:,.2f}")
                lines.append(f"• *Target 1:* ${item['target1']:,.2f}  |  *Target 2:* ${item['target2']:,.2f}")
                lines.append(f"• *R:R:* `{item['rr']}` | *RSI:* `{item['rsi']}` | *Vol:* `{item['vol_surge']}`")
                lines.append(f"• *Rationale:* _{item['trigger']}_")
                lines.append(f"• *Chart:* [TradingView ↗]({item['tv_url']})")
                lines.append("")

        # Swing Picks
        sw = scan.get("swing", [])
        if sw:
            lines.append("🏄 *TOP US SWING TRADE SETUPS (3–15 Days):*\n")
            for idx, item in enumerate(sw[:2], 1):
                lines.append(f"*{idx}. {item['symbol']}* (`{item['chg_pct']:+.2f}%`) — `{item['type']}`")
                lines.append(f"• *Buy Zone:* ${item['entry']:,.2f}  |  *Trailing SL:* ${item['sl']:,.2f}")
                lines.append(f"• *Target 1:* ${item['target1']:,.2f}  |  *Target 2:* ${item['target2']:,.2f}")
                lines.append(f"• *Horizon:* _{item['holding']}_ | *R:R:* `{item['rr']}`")
                lines.append(f"• *Catalyst:* _{item['trigger']}_")
                lines.append(f"• *Chart:* [TradingView ↗]({item['tv_url']})")
                lines.append("")

        # Fallback: High-conviction trend leaders if no strict trigger fired
        if not mom and not sw and scan.get("leaders"):
            lines.append("🏆 *TOP WALL STREET RELATIVE STRENGTH LEADERS (Watchlist):*\n")
            for idx, item in enumerate(scan["leaders"][:3], 1):
                entry = item["price"]
                sl = round(entry - (1.6 * item["atr"]), 2)
                t1 = round(entry + (2.5 * item["atr"]), 2)
                lines.append(f"*{idx}. {item['symbol']}* — *${entry:,.2f}* (`{item['chg_pct']:+.2f}%`)")
                lines.append(f"• *Trend:* Above 20 & 50 EMA | *RSI:* `{item['rsi']}` | *Vol:* `{item['vol_ratio']}x`")
                lines.append(f"• *Reference Levels:* Watch Entry ${entry:,.2f} | SL ${sl:,.2f} | TGT ${t1:,.2f}")
                lines.append(f"• *Chart:* [TradingView ↗]({item['tv_url']})")
                lines.append("")

        lines.append("💡 _Tip: Send `/usstock NVDA` or `/usstock AAPL` for a deep technical dossier on any US stock._")
        lines.append("⚠️ _Educational analysis only. Not financial advice._")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 3. SINGLE US STOCK DEEP TECHNICAL DOSSIER
    # ------------------------------------------------------------------
    def analyze_us_stock(self, ticker: str) -> Dict[str, Any]:
        """Deep technical & fundamental snapshot for any US-listed stock."""
        clean_tick = ticker.strip().upper().replace(".NS", "").replace(".BO", "")
        try:
            stock = yf.Ticker(clean_tick)
            df = stock.history(period="1y", interval="1d")
            if df.empty or len(df) < 30:
                return {"error": f"Insufficient market data for US ticker '{clean_tick}'."}

            info = {}
            try:
                info = stock.info or {}
            except Exception:
                pass

            df = StockScanner.calculate_technicals(df)
            latest = df.iloc[-1]
            prev = df.iloc[-2]

            price = float(latest["Close"])
            change_pct = ((price - float(prev["Close"])) / float(prev["Close"])) * 100
            rsi = float(latest["RSI"])
            ema20 = float(latest["EMA20"])
            ema50 = float(latest["EMA50"])
            ema200 = float(latest["EMA200"])
            atr = float(latest["ATR"])
            vol_ratio = float(latest["VOL_RATIO"]) if not np.isnan(latest["VOL_RATIO"]) else 1.0

            pivot = float(latest["PIVOT"])
            r1 = float(latest["R1"])
            r2 = float(latest["R2"])
            s1 = float(latest["S1"])
            s2 = float(latest["S2"])

            high_52w = float(df["High"].max())
            low_52w = float(df["Low"].min())

            score = 0
            signals = []

            if price > ema20 > ema50 > ema200:
                score += 3
                signals.append("✅ Strong Bullish Trend (Price > 20 > 50 > 200 EMA)")
            elif price > ema50:
                score += 1
                signals.append("✅ Intermediate Uptrend (Above 50 EMA)")
            elif price < ema20 < ema50 < ema200:
                score -= 3
                signals.append("❌ Bearish Alignment (Price < 20 < 50 < 200 EMA)")
            else:
                signals.append("⚠️ Mixed / Consolidating Moving Averages")

            if 55 <= rsi <= 70:
                score += 2
                signals.append(f"✅ Healthy Bullish Momentum (RSI: {rsi:.1f})")
            elif rsi > 75:
                score -= 1
                signals.append(f"⚠️ Overbought Territory (RSI: {rsi:.1f})")
            elif 30 <= rsi <= 45:
                score -= 1
                signals.append(f"❌ Weak Momentum (RSI: {rsi:.1f})")
            elif rsi < 30:
                score += 1
                signals.append(f"🔄 Oversold Bounce Watch (RSI: {rsi:.1f})")

            if vol_ratio >= 1.5:
                score += 1
                signals.append(f"🔥 Institutional Volume Surge ({vol_ratio:.1f}x 20D Avg)")
            else:
                signals.append(f"📊 Normal Trading Volume ({vol_ratio:.1f}x 20D Avg)")

            if score >= 4:
                verdict, bias = "STRONG BUY 🟢🟢", "Aggressive Bullish"
            elif score >= 2:
                verdict, bias = "BUY ON DIPS / ACCUMULATE 🟢", "Moderate Bullish"
            elif score <= -3:
                verdict, bias = "STRONG SELL / SHORT 🔴🔴", "Bearish"
            elif score <= -1:
                verdict, bias = "SELL ON RALLIES 🔴", "Mildly Bearish"
            else:
                verdict, bias = "HOLD / NEUTRAL ⚪", "Rangebound"

            # Trade Action Plan
            if score >= 1:
                entry = round(price, 2)
                sl = round(entry - (1.5 * atr), 2)
                t1 = round(entry + (2.0 * (entry - sl)), 2)
            else:
                entry = round(price, 2)
                sl = round(entry + (1.5 * atr), 2)
                t1 = round(entry - (2.0 * (sl - entry)), 2)

            mcap = info.get("marketCap")
            mcap_str = f"${mcap / 1e9:,.1f}B" if isinstance(mcap, (int, float)) and mcap > 0 else "N/A"
            pe = info.get("trailingPE")
            pe_str = f"{pe:.1f}" if isinstance(pe, (int, float)) else "N/A"
            target_mean = info.get("targetMeanPrice")
            target_str = f"${target_mean:,.2f}" if isinstance(target_mean, (int, float)) else "N/A"

            return {
                "symbol": clean_tick,
                "company_name": info.get("shortName", clean_tick),
                "sector": info.get("sector", "US Equities"),
                "mcap": mcap_str,
                "pe": pe_str,
                "analyst_target": target_str,
                "price": price,
                "change_pct": change_pct,
                "verdict": verdict,
                "bias": bias,
                "rsi": rsi,
                "ema20": ema20,
                "ema50": ema50,
                "ema200": ema200,
                "pivot": pivot,
                "r1": r1,
                "r2": r2,
                "s1": s1,
                "s2": s2,
                "entry": entry,
                "sl": sl,
                "target": t1,
                "high_52w": high_52w,
                "low_52w": low_52w,
                "tv_url": self.get_tv_url(clean_tick),
                "signals": signals
            }
        except Exception as e:
            return {"error": f"Error analyzing US ticker {clean_tick}: {str(e)}"}

    def format_us_single_stock_text(self, data: Dict[str, Any]) -> str:
        """Formats US single-stock dossier into Telegram Markdown."""
        if "error" in data:
            return f"❌ {data['error']}"

        lines = [
            f"🇺🇸 *US STOCK DOSSIER: {data['symbol']}*",
            f"🏢 _{data['company_name']} ({data['sector']})_\n",
            f"💰 *Price:* *${data['price']:,.2f}* ({data['change_pct']:+.2f}%)",
            f"🏛️ *Market Cap:* `{data['mcap']}` | *P/E:* `{data['pe']}` | *Wall St Target:* `{data['analyst_target']}`",
            f"📈 *TradingView Chart:* [Open Live Chart ↗]({data['tv_url']})\n",
            f"🎖️ *AI Verdict:* *{data['verdict']}*",
            f"🧭 *Bias:* `{data['bias']}`\n",
            "🎯 *Suggested Tactical Levels:*",
            f"• *Reference Entry:* ${data['entry']:,.2f} | *Stop-Loss:* ${data['sl']:,.2f} | *Target:* ${data['target']:,.2f}\n",
            "📊 *Technical Indicators:*",
            f"• *RSI (14):* `{data['rsi']:.1f}`",
            f"• *20 EMA:* ${data['ema20']:,.2f} | *50 EMA:* ${data['ema50']:,.2f} | *200 EMA:* ${data['ema200']:,.2f}",
            f"• *52-Week Range:* ${data['low_52w']:,.2f} – ${data['high_52w']:,.2f}\n",
            "📌 *Key Pivot Zones:*",
            f"• R2: ${data['r2']:,.2f} | R1: ${data['r1']:,.2f} | Pivot: ${data['pivot']:,.2f}",
            f"• S1: ${data['s1']:,.2f} | S2: ${data['s2']:,.2f}\n",
            "💡 *Technical Signals:*"
        ]
        for sig in data.get("signals", []):
            lines.append(f"  {sig}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 4. US & WALL STREET MARKET NEWS
    # ------------------------------------------------------------------
    def get_us_news(self, limit: int = 6) -> List[Dict[str, str]]:
        """Fetches latest Wall Street & US stock headlines."""
        url = "https://news.google.com/rss/search?q=US+stock+market+Wall+Street+Nasdaq+S%26P+500+Nvidia+Fed&hl=en-US&gl=US&ceid=US:en"
        items = []
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit]:
                title = clean_html(entry.get("title", ""))
                if title:
                    items.append({
                        "title": title,
                        "link": entry.get("link", "")
                    })
        except Exception as e:
            print(f"Error fetching US news: {e}")
        return items

    def format_us_news_text(self, news: List[Dict[str, str]]) -> str:
        """Formats US market news into Markdown."""
        lines = ["🇺🇸 *WALL STREET & US STOCK MARKET NEWS*\n"]
        if not news:
            lines.append("ℹ️ _No recent US market news available._")
        for n in news:
            lines.append(f"• *{n['title']}*")
            if n.get("link"):
                lines.append(f"  ↳ [Read Story ↗]({n['link']})")
            lines.append("")
        return "\n".join(lines)
