"""
Options Trading Engine for Indian Indices (NSE & BSE).
Provides strike price ladders (ATM, ITM, OTM), India VIX volatility regime,
real-time entry & exit signals for Options (CE/PE), and direct TradingView chart links.
"""
import math
import feedparser
import numpy as np
import yfinance as yf
from datetime import datetime
from typing import Dict, List, Any, Optional

# Supported Indian Indices for Options Trading
INDEX_CONFIG = {
    "NIFTY": {
        "name": "NIFTY 50",
        "symbol": "^NSEI",
        "step": 50,
        "lot_size": 25,
        "exchange": "NSE",
        "tv_symbol": "NSE:NIFTY",
        "description": "Benchmark 50 large-cap Indian index"
    },
    "BANKNIFTY": {
        "name": "BANK NIFTY",
        "symbol": "^NSEBANK",
        "step": 100,
        "lot_size": 15,
        "exchange": "NSE",
        "tv_symbol": "NSE:BANKNIFTY",
        "description": "Top 12 high-liquidity banking stocks"
    },
    "FINNIFTY": {
        "name": "FIN NIFTY",
        "symbol": "NIFTY_FIN_SERVICE.NS",
        "step": 50,
        "lot_size": 25,
        "exchange": "NSE",
        "tv_symbol": "NSE:FINNIFTY",
        "description": "Financial Services (Banks, NBFCs, Insurance)"
    },
    "SENSEX": {
        "name": "BSE SENSEX",
        "symbol": "^BSESN",
        "step": 100,
        "lot_size": 10,
        "exchange": "BSE",
        "tv_symbol": "BSE:SENSEX",
        "description": "BSE 30 Premier Blue-chip index"
    }
}


class OptionsTradingEngine:
    """Quantitative options analysis and trade signals for Indian indices."""

    def __init__(self):
        pass

    @staticmethod
    def get_tradingview_url(symbol: str) -> str:
        """Returns direct TradingView chart link."""
        encoded = symbol.replace(":", "%3A")
        return f"https://www.tradingview.com/chart/?symbol={encoded}"

    def get_vix_status(self) -> Dict[str, Any]:
        """Fetches India VIX and determines option volatility environment."""
        try:
            vix = yf.Ticker("^INDIAVIX")
            hist = vix.history(period="5d")
            if not hist.empty:
                vix_val = float(hist["Close"].iloc[-1])
                prev_vix = float(hist["Close"].iloc[-2]) if len(hist) > 1 else vix_val
                vix_chg = ((vix_val - prev_vix) / prev_vix) * 100

                if vix_val < 13:
                    regime = "Low Volatility (Option Buyer Caution - Requires Swift Momentum)"
                    buyer_advice = "Stick to ATM/ITM options. Avoid OTM as theta decay hurts fast."
                elif vix_val <= 18:
                    regime = "Normal / Balanced Volatility (Ideal for Intraday Options Trading)"
                    buyer_advice = "Standard option buying and trend-following strategies perform best."
                else:
                    regime = "High Volatility (Wild Swings / High Option Premiums)"
                    buyer_advice = "Wider stop-losses needed. Keep smaller position sizing."

                return {
                    "vix": round(vix_val, 2),
                    "change_pct": round(vix_chg, 2),
                    "regime": regime,
                    "advice": buyer_advice,
                    "tv_link": self.get_tradingview_url("NSE:INDIAVIX")
                }
        except Exception as e:
            print(f"Error fetching VIX: {e}")

        return {
            "vix": 15.0,
            "change_pct": 0.0,
            "regime": "Normal Volatility",
            "advice": "Trade with strict stop losses.",
            "tv_link": self.get_tradingview_url("NSE:INDIAVIX")
        }

    def analyze_index_options(self, index_key: str) -> Dict[str, Any]:
        """
        Deep-dive option analysis for a specific index:
        Calculates Spot, Strike Ladder (ATM, ITM, OTM), Expected Daily Move,
        and real-time Entry / Exit signals for Call (CE) or Put (PE).
        """
        key = index_key.upper().strip().replace(" ", "")
        if key not in INDEX_CONFIG:
            # Try fuzzy match
            if "BANK" in key:
                key = "BANKNIFTY"
            elif "FIN" in key:
                key = "FINNIFTY"
            elif "SEN" in key:
                key = "SENSEX"
            else:
                key = "NIFTY"

        cfg = INDEX_CONFIG[key]
        vix_info = self.get_vix_status()
        vix_val = vix_info["vix"]

        try:
            ticker = yf.Ticker(cfg["symbol"])
            df = ticker.history(period="1mo", interval="1d")
            if df.empty or len(df) < 5:
                return {"error": f"Unable to fetch price data for {cfg['name']}"}

            close = df["Close"]
            high = df["High"]
            low = df["Low"]

            # Compute technical indicators
            df["EMA20"] = close.ewm(span=20, adjust=False).mean()
            df["EMA50"] = close.ewm(span=50, adjust=False).mean()

            # RSI 14
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / (loss.replace(0, np.nan))
            df["RSI"] = (100 - (100 / (1 + rs))).fillna(50)

            # ATR 14
            tr1 = high - low
            tr2 = (high - close.shift(1)).abs()
            tr3 = (low - close.shift(1)).abs()
            tr = pd_concat = tr1.combine(tr2, max).combine(tr3, max)
            atr = float(pd_concat.rolling(window=14).mean().iloc[-1])

            latest = df.iloc[-1]
            prev = df.iloc[-2]

            spot_price = float(latest["Close"])
            prev_close = float(prev["Close"])
            change_pts = spot_price - prev_close
            change_pct = (change_pts / prev_close) * 100

            ema20 = float(latest["EMA20"])
            ema50 = float(latest["EMA50"])
            rsi = float(latest["RSI"])

            # Pivot Points (CPR)
            prev_h = float(prev["High"])
            prev_l = float(prev["Low"])
            prev_c = float(prev["Close"])
            pivot = (prev_h + prev_l + prev_c) / 3
            bc = (prev_h + prev_l) / 2
            tc = (pivot - bc) + pivot
            r1 = (2 * pivot) - prev_l
            s1 = (2 * pivot) - prev_h
            r2 = pivot + (prev_h - prev_l)
            s2 = pivot - (prev_h - prev_l)

            # Expected 1-day move based on India VIX
            expected_move = round(spot_price * (vix_val / (math.sqrt(252) * 100)), 2)
            expected_high = round(spot_price + expected_move, 2)
            expected_low = round(spot_price - expected_move, 2)

            # ----------------------------------------------------
            # Strike Price Calculation (ATM, ITM, OTM)
            # ----------------------------------------------------
            step = cfg["step"]
            atm_strike = int(round(spot_price / step) * step)

            # Call Strikes (CE): ITM is below spot, OTM is above spot
            ce_strikes = [
                {"strike": atm_strike - (2 * step), "type": "CE", "moneyness": "Deep ITM (Delta ~0.70)"},
                {"strike": atm_strike - step, "type": "CE", "moneyness": "ITM (Delta ~0.60)"},
                {"strike": atm_strike, "type": "CE", "moneyness": "ATM (Delta ~0.50)"},
                {"strike": atm_strike + step, "type": "CE", "moneyness": "OTM (Delta ~0.40)"},
                {"strike": atm_strike + (2 * step), "type": "CE", "moneyness": "Far OTM (Delta ~0.25)"},
            ]

            # Put Strikes (PE): ITM is above spot, OTM is below spot
            pe_strikes = [
                {"strike": atm_strike + (2 * step), "type": "PE", "moneyness": "Deep ITM (Delta ~-0.70)"},
                {"strike": atm_strike + step, "type": "PE", "moneyness": "ITM (Delta ~-0.60)"},
                {"strike": atm_strike, "type": "PE", "moneyness": "ATM (Delta ~-0.50)"},
                {"strike": atm_strike - step, "type": "PE", "moneyness": "OTM (Delta ~-0.40)"},
                {"strike": atm_strike - (2 * step), "type": "PE", "moneyness": "Far OTM (Delta ~-0.25)"},
            ]

            # ----------------------------------------------------
            # Real-Time Options Entry & Exit Signal Generator
            # ----------------------------------------------------
            # Estimate typical ATM premium based on ATR and index volatility
            est_atm_prem = round(max(atr * 0.40, spot_price * 0.005), 1)

            if spot_price > ema20 and rsi >= 52:
                # Bullish Bias -> CE Buy Setup
                direction = "BULLISH (BUY CALL / CE) 🟢"
                bias = "Long Call"
                chosen_strike = f"{atm_strike} CE"
                spot_entry_trigger = f"Enter when spot trades/holds above ₹{round(max(spot_price, r1 * 0.998), 1)}"
                est_prem_entry = est_atm_prem
                opt_sl = round(est_prem_entry * 0.75, 1)  # 25% max SL on premium
                opt_t1 = round(est_prem_entry * 1.30, 1)  # +30% Target 1
                opt_t2 = round(est_prem_entry * 1.60, 1)  # +60% Target 2
                exit_rule = f"Strict Exit: Cut position if spot breaks below ₹{round(pivot, 1)} or option hits ₹{opt_sl}. Book 50% at Target 1 and trail SL to cost."
                rationale = "Index sustaining above 20 EMA with positive RSI momentum and testing resistance levels."

            elif spot_price < ema20 and rsi <= 48:
                # Bearish Bias -> PE Buy Setup
                direction = "BEARISH (BUY PUT / PE) 🔴"
                bias = "Long Put"
                chosen_strike = f"{atm_strike} PE"
                spot_entry_trigger = f"Enter when spot breaks below ₹{round(min(spot_price, s1 * 1.002), 1)}"
                est_prem_entry = est_atm_prem
                opt_sl = round(est_prem_entry * 0.75, 1)  # 25% max SL
                opt_t1 = round(est_prem_entry * 1.30, 1)  # +30% Target 1
                opt_t2 = round(est_prem_entry * 1.60, 1)  # +60% Target 2
                exit_rule = f"Strict Exit: Cut position if spot crosses above ₹{round(pivot, 1)} or option hits ₹{opt_sl}. Book 50% at Target 1 and trail SL to cost."
                rationale = "Index trading below 20 EMA with declining RSI and downward pressure toward support."

            else:
                # Rangebound -> Option Selling / Strangle Bias
                direction = "RANGEBOUND (OPTION SELLING / STRANGLE) ⚪"
                bias = "Neutral / Theta Decay"
                chosen_strike = f"Sell {atm_strike + (2 * step)} CE & {atm_strike - (2 * step)} PE"
                spot_entry_trigger = f"Consolidating between ₹{round(s1, 1)} and ₹{round(r1, 1)}"
                est_prem_entry = round(est_atm_prem * 0.4, 1)
                opt_sl = round(est_prem_entry * 1.5, 1)
                opt_t1 = round(est_prem_entry * 0.5, 1)
                opt_t2 = round(est_prem_entry * 0.2, 1)
                exit_rule = "Exit if either side breaches strike price. Capitalize on rapid theta decay."
                rationale = "Price trapped inside Central Pivot Range without clear directional thrust."

            return {
                "key": key,
                "name": cfg["name"],
                "exchange": cfg["exchange"],
                "lot_size": cfg["lot_size"],
                "spot_price": round(spot_price, 2),
                "change_pts": round(change_pts, 2),
                "change_pct": round(change_pct, 2),
                "tv_url": self.get_tradingview_url(cfg["tv_symbol"]),
                "atm_strike": atm_strike,
                "ce_strikes": ce_strikes,
                "pe_strikes": pe_strikes,
                "vix": vix_info,
                "expected_move": expected_move,
                "expected_range": f"₹{expected_low:,.1f} – ₹{expected_high:,.1f}",
                "pivot": round(pivot, 2),
                "r1": round(r1, 2),
                "r2": round(r2, 2),
                "s1": round(s1, 2),
                "s2": round(s2, 2),
                "signal": {
                    "direction": direction,
                    "bias": bias,
                    "recommended_strike": chosen_strike,
                    "spot_entry_trigger": spot_entry_trigger,
                    "est_premium_entry": est_prem_entry,
                    "option_sl": opt_sl,
                    "option_target1": opt_t1,
                    "option_target2": opt_t2,
                    "exit_rule": exit_rule,
                    "rationale": rationale
                }
            }

        except Exception as e:
            return {"error": f"Failed analyzing {cfg['name']}: {str(e)}"}

    def get_all_indices_options_overview(self) -> Dict[str, Any]:
        """Provides high-level snapshot across all major Indian indices."""
        vix = self.get_vix_status()
        indices_data = []

        for key in INDEX_CONFIG.keys():
            res = self.analyze_index_options(key)
            if "error" not in res:
                indices_data.append(res)

        return {
            "vix": vix,
            "indices": indices_data,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    def get_options_news(self, limit: int = 5) -> List[Dict[str, str]]:
        """Fetches latest F&O and Options market headlines."""
        url = "https://news.google.com/rss/search?q=Nifty+Bank+Nifty+options+trading+PCR+open+interest+F%26O&hl=en-IN&gl=IN&ceid=IN:en"
        articles = []
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit]:
                title = entry.get("title", "").strip()
                if title:
                    articles.append({
                        "title": title,
                        "link": entry.get("link", "")
                    })
        except Exception as e:
            print(f"Error fetching options news: {e}")
        return articles

    def format_index_options_text(self, data: Dict[str, Any]) -> str:
        """Formats single index option report into Telegram Markdown."""
        if "error" in data:
            return f"❌ {data['error']}"

        sig = data["signal"]
        lines = [
            f"⚡ *INDEX OPTIONS DOSSIER: {data['name']}*",
            f"📊 *Spot Price:* *₹{data['spot_price']:,.2f}* ({data['change_pct']:+.2f}%)",
            f"📈 *TradingView Chart:* [Open Live Chart ↗]({data['tv_url']})\n",
            f"🎯 *OPTIONS ACTION SETUP:*",
            f"• *Signal:* *{sig['direction']}*",
            f"• *Recommended Strike:* `{sig['recommended_strike']}` (Lot: {data['lot_size']})",
            f"• *Spot Entry Condition:* _{sig['spot_entry_trigger']}_",
            f"• *Est. Premium Entry:* ~₹{sig['est_premium_entry']:,.1f}",
            f"• *Strict Stop-Loss (SL):* ~₹{sig['option_sl']:,.1f} (-25% premium risk)",
            f"• *Target 1 (1:1.5):* ~₹{sig['option_target1']:,.1f}  |  *Target 2:* ~₹{sig['option_target2']:,.1f}",
            f"• *Exit / Trailing Rule:* {sig['exit_rule']}",
            f"• *Trade Rationale:* _{sig['rationale']}_\n",
            f"🎯 *STRIKE PRICE LADDER (NSE/BSE):*",
            f"• *ATM Strike:* `{data['atm_strike']}`",
            f"• *Expected 1-Day Move:* ±₹{data['expected_move']:,.1f} ({data['expected_range']})\n",
            "*Call Options (CE Strikes):*"
        ]

        for s in data["ce_strikes"]:
            icon = "📌" if s["strike"] == data["atm_strike"] else "▫️"
            lines.append(f"{icon} `{s['strike']} CE` — {s['moneyness']}")

        lines.append("\n*Put Options (PE Strikes):*")
        for s in data["pe_strikes"]:
            icon = "📌" if s["strike"] == data["atm_strike"] else "▫️"
            lines.append(f"{icon} `{s['strike']} PE` — {s['moneyness']}")

        lines.append(f"\n📊 *Key Pivot Levels:*")
        lines.append(f"• R2: ₹{data['r2']:,.1f} | R1: ₹{data['r1']:,.1f}")
        lines.append(f"• Pivot: ₹{data['pivot']:,.1f}")
        lines.append(f"• S1: ₹{data['s1']:,.1f} | S2: ₹{data['s2']:,.1f}")
        lines.append("\n⚠️ _Risk Warning: Option trading involves severe volatility and theta decay. Always honor strict stop losses._")

        return "\n".join(lines)

    def format_options_overview_text(self, overview: Dict[str, Any]) -> str:
        """Formats the multi-index options overview."""
        vix = overview.get("vix", {})
        lines = [
            "⚡ *INDIAN INDEX OPTIONS & DERIVATIVES PULSE*",
            f"📅 _{overview.get('timestamp')}_",
            f"🌪️ *India VIX:* *{vix.get('vix', 'N/A')}* ({vix.get('change_pct', 0):+.2f}%)",
            f"🧭 *Volatility Regime:* _{vix.get('regime')}_",
            f"💡 *Option Strategy Advice:* {vix.get('advice')}\n",
            "📊 *MAJOR INDICES AT A GLANCE:*"
        ]

        for idx in overview.get("indices", []):
            sig = idx["signal"]
            lines.append(f"*{idx['name']}* (Spot: ₹{idx['spot_price']:,.1f})")
            lines.append(f"• *ATM Strike:* `{idx['atm_strike']}` | *Move:* ±₹{idx['expected_move']:,.0f}")
            lines.append(f"• *Bias:* `{sig['bias']}`")
            lines.append(f"• *Pick:* `{sig['recommended_strike']}` | SL: ₹{sig['option_sl']:,.0f} | TGT: ₹{sig['option_target1']:,.0f}")
            lines.append(f"• *Chart:* [TradingView Link ↗]({idx['tv_url']})")
            lines.append("")

        lines.append("💡 _Tip: Send `/options NIFTY` or `/options BANKNIFTY` for the full strike price ladder & deep entry/exit levels!_")
        return "\n".join(lines)

    def format_fno_news_text(self, news: List[Dict[str, str]]) -> str:
        """Formats F&O news into Markdown."""
        lines = ["📰 *OPTIONS & DERIVATIVES (F&O) NEWS*\n"]
        if not news:
            lines.append("ℹ️ _No recent F&O news updates._")
        for n in news:
            lines.append(f"• *{n['title']}*")
            if n.get("link"):
                lines.append(f"  ↳ [Read Full Story ↗]({n['link']})")
            lines.append("")
        return "\n".join(lines)
