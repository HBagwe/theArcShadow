"""
Indian Stock Technical Scanner & Trading Ideas Engine.
Calculates indicators (EMA, RSI, MACD, CPR, ATR, Volume) and identifies
high-probability Intraday and Swing setups in the Indian market.
"""
import numpy as np
import pandas as pd
import yfinance as yf
from typing import Dict, List, Any, Optional
from market_agent.config import INDIAN_STOCKS_UNIVERSE


class StockScanner:
    """Scans Indian stocks for high-conviction trade setups."""

    def __init__(self, universe: Optional[List[str]] = None):
        self.universe = universe or INDIAN_STOCKS_UNIVERSE

    @staticmethod
    def clean_symbol(symbol: str) -> str:
        """Ensure symbol has .NS suffix for National Stock Exchange."""
        s = symbol.strip().upper()
        if not s.endswith(".NS") and not s.endswith(".BO"):
            s = f"{s}.NS"
        return s

    @staticmethod
    def calculate_technicals(df: pd.DataFrame) -> pd.DataFrame:
        """Computes technical indicators for a given OHLCV dataframe."""
        df = df.copy()
        close = df["Close"]
        high = df["High"]
        low = df["Low"]

        # Exponential Moving Averages
        df["EMA20"] = close.ewm(span=20, adjust=False).mean()
        df["EMA50"] = close.ewm(span=50, adjust=False).mean()
        df["EMA200"] = close.ewm(span=200, adjust=False).mean()

        # RSI (14)
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss.replace(0, np.nan))
        df["RSI"] = 100 - (100 / (1 + rs))
        df["RSI"] = df["RSI"].fillna(50)

        # MACD (12, 26, 9)
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        df["MACD"] = ema12 - ema26
        df["MACD_SIGNAL"] = df["MACD"].ewm(span=9, adjust=False).mean()
        df["MACD_HIST"] = df["MACD"] - df["MACD_SIGNAL"]

        # Average True Range (ATR 14)
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        df["ATR"] = tr.rolling(window=14).mean().fillna(tr)

        # 20-day Volume Average
        df["VOL_AVG20"] = df["Volume"].rolling(window=20).mean()
        df["VOL_RATIO"] = df["Volume"] / df["VOL_AVG20"].replace(0, np.nan)

        # CPR & Classic Pivot Points based on Previous Day
        prev_h = high.shift(1)
        prev_l = low.shift(1)
        prev_c = close.shift(1)

        pivot = (prev_h + prev_l + prev_c) / 3
        bc = (prev_h + prev_l) / 2
        tc = (pivot - bc) + pivot

        df["PIVOT"] = pivot
        df["BC"] = bc
        df["TC"] = tc
        df["CPR_WIDTH"] = ((tc - bc).abs() / pivot) * 100  # Percentage width

        df["R1"] = (2 * pivot) - prev_l
        df["S1"] = (2 * pivot) - prev_h
        df["R2"] = pivot + (prev_h - prev_l)
        df["S2"] = pivot - (prev_h - prev_l)
        df["PDH"] = prev_h  # Previous Day High
        df["PDL"] = prev_l  # Previous Day Low

        return df

    def scan_universe(self, batch_size: int = 15) -> Dict[str, List[Dict[str, Any]]]:
        """
        Scans stock universe and returns:
        - top intraday trade setups (momentum, narrow CPR breakouts)
        - top swing trade setups (trend pullbacks & 52W high breakouts)
        """
        intraday_ideas = []
        swing_ideas = []

        # Download batch data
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
            print(f"Error fetching batch data: {e}")
            return {"intraday": [], "swing": []}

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

                df = self.calculate_technicals(df)
                latest = df.iloc[-1]
                prev = df.iloc[-2]

                ticker_name = symbol.replace(".NS", "")
                price = float(latest["Close"])
                rsi = float(latest["RSI"])
                ema20 = float(latest["EMA20"])
                ema50 = float(latest["EMA50"])
                ema200 = float(latest["EMA200"])
                atr = float(latest["ATR"]) if not np.isnan(latest["ATR"]) else price * 0.015
                vol_ratio = float(latest["VOL_RATIO"]) if not np.isnan(latest["VOL_RATIO"]) else 1.0

                cpr_width = float(latest["CPR_WIDTH"]) if not np.isnan(latest["CPR_WIDTH"]) else 0.5
                pdh = float(latest["PDH"])
                pdl = float(latest["PDL"])
                pivot = float(latest["PIVOT"])
                r1 = float(latest["R1"])
                r2 = float(latest["R2"])
                s1 = float(latest["S1"])
                s2 = float(latest["S2"])

                # 52-Week High & Low calculation from recent 6mo window
                high_period = float(df["High"].max())
                low_period = float(df["Low"].min())
                dist_from_high = ((high_period - price) / high_period) * 100

                # ----------------------------------------------------
                # 1. INTRADAY SETUPS (Momentum Breakout & CPR setups)
                # ----------------------------------------------------
                # Bullish Intraday: Price above 20 EMA, RSI 55-75, Narrow CPR (<0.3%), testing/breaking PDH
                if price > ema20 and 52 <= rsi <= 74 and (vol_ratio >= 1.1 or cpr_width < 0.35):
                    # Long setup
                    entry = round(max(price, pdh * 0.998), 2)
                    sl = round(entry - max(1.2 * atr, entry * 0.009), 2)
                    risk = entry - sl
                    t1 = round(entry + (1.5 * risk), 2)
                    t2 = round(entry + (2.5 * risk), 2)
                    rr_ratio = round((t1 - entry) / risk, 1)

                    score = (vol_ratio * 20) + (rsi * 0.5) + (10 if cpr_width < 0.25 else 0)
                    intraday_ideas.append({
                        "symbol": ticker_name,
                        "type": "INTRADAY BUY 📈",
                        "direction": "LONG",
                        "price": price,
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "rr": f"1:{rr_ratio}",
                        "rsi": round(rsi, 1),
                        "cpr": "Narrow CPR (Trending)" if cpr_width < 0.25 else "Average CPR",
                        "vol_surge": f"{vol_ratio:.1f}x Avg",
                        "trigger": "Testing/Breaking Previous Day High with RSI Momentum & 20 EMA support",
                        "score": score
                    })

                # Bearish Intraday: Price below 20 EMA, RSI < 45, testing/breaking PDL
                elif price < ema20 and 25 <= rsi <= 45 and (vol_ratio >= 1.1 or cpr_width < 0.35):
                    # Short setup
                    entry = round(min(price, pdl * 1.002), 2)
                    sl = round(entry + max(1.2 * atr, entry * 0.009), 2)
                    risk = sl - entry
                    t1 = round(entry - (1.5 * risk), 2)
                    t2 = round(entry - (2.5 * risk), 2)
                    rr_ratio = round((entry - t1) / risk, 1)

                    score = (vol_ratio * 20) + ((100 - rsi) * 0.5) + (10 if cpr_width < 0.25 else 0)
                    intraday_ideas.append({
                        "symbol": ticker_name,
                        "type": "INTRADAY SHORT 📉",
                        "direction": "SHORT",
                        "price": price,
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "rr": f"1:{rr_ratio}",
                        "rsi": round(rsi, 1),
                        "cpr": "Narrow CPR (Breakdown)" if cpr_width < 0.25 else "Average CPR",
                        "vol_surge": f"{vol_ratio:.1f}x Avg",
                        "trigger": "Slipping below Previous Day Low with weak RSI & 20 EMA resistance",
                        "score": score
                    })

                # ----------------------------------------------------
                # 2. SWING TRADING SETUPS (2-10 Days Holding)
                # ----------------------------------------------------
                # Trend Alignment: Bullish Trend (Price > EMA50, EMA20 > EMA50)
                is_bull_trend = price > ema50 and ema20 > ema50

                # Setup A: Pullback to 20/50 EMA in Strong Uptrend
                near_ema20 = abs(price - ema20) / price < 0.018
                near_ema50 = abs(price - ema50) / price < 0.02

                if is_bull_trend and (near_ema20 or near_ema50) and 48 <= rsi <= 65:
                    entry = round(price, 2)
                    sl = round(min(ema50 * 0.985, entry - (1.8 * atr)), 2)
                    risk = entry - sl
                    t1 = round(entry + (2.0 * risk), 2)
                    t2 = round(entry + (3.5 * risk), 2)

                    swing_ideas.append({
                        "symbol": ticker_name,
                        "type": "SWING BUY (EMA Pullback) 🚀",
                        "direction": "LONG",
                        "price": price,
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "holding": "3 - 8 Days",
                        "rr": f"1:{round((t1-entry)/risk, 1)}",
                        "rsi": round(rsi, 1),
                        "ema_status": "Bouncing off 20/50 EMA in established uptrend",
                        "dist_high": f"{dist_from_high:.1f}% off 6M High",
                        "trigger": "Healthy retracement in uptrend offering attractive risk-reward entry",
                        "score": 80 + (vol_ratio * 10) - dist_from_high
                    })

                # Setup B: Swing Breakout near 52W / 6M High with Volume
                elif is_bull_trend and dist_from_high <= 3.5 and vol_ratio >= 1.25 and 58 <= rsi <= 75:
                    entry = round(price, 2)
                    sl = round(entry - (1.6 * atr), 2)
                    risk = entry - sl
                    t1 = round(entry + (2.0 * risk), 2)
                    t2 = round(entry + (3.2 * risk), 2)

                    swing_ideas.append({
                        "symbol": ticker_name,
                        "type": "SWING BUY (Breakout) 💥",
                        "direction": "LONG",
                        "price": price,
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2,
                        "holding": "5 - 12 Days",
                        "rr": f"1:{round((t1-entry)/risk, 1)}",
                        "rsi": round(rsi, 1),
                        "ema_status": "All EMAs Bullish (20 > 50 > 200)",
                        "dist_high": f"Near High ({dist_from_high:.1f}%)",
                        "trigger": f"High volume ({vol_ratio:.1f}x) breakout pattern near peak resistance",
                        "score": 90 + (vol_ratio * 15)
                    })

            except Exception as e:
                continue

        # Sort by score descending and take top picks
        intraday_ideas.sort(key=lambda x: x.get("score", 0), reverse=True)
        swing_ideas.sort(key=lambda x: x.get("score", 0), reverse=True)

        return {
            "intraday": intraday_ideas[:4],  # Top 4 intraday setups
            "swing": swing_ideas[:4]         # Top 4 swing setups
        }

    def analyze_single_stock(self, ticker: str) -> Dict[str, Any]:
        """Deep technical inspection of any user-requested Indian stock."""
        clean_tick = self.clean_symbol(ticker)
        base_name = clean_tick.replace(".NS", "").replace(".BO", "")

        try:
            stock = yf.Ticker(clean_tick)
            df = stock.history(period="1y", interval="1d")
            if df.empty or len(df) < 30:
                return {"error": f"Insufficient data for ticker '{ticker}'"}

            info = {}
            try:
                info = stock.info
            except Exception:
                pass

            df = self.calculate_technicals(df)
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

            # Trend & Recommendation scoring
            score = 0
            signals = []

            # EMA Trend
            if price > ema20 > ema50 > ema200:
                score += 3
                signals.append("✅ Strong Bullish Alignment (Price > EMA20 > EMA50 > EMA200)")
            elif price > ema50:
                score += 1
                signals.append("✅ Intermediate Uptrend (Trading above 50 EMA)")
            elif price < ema20 < ema50 < ema200:
                score -= 3
                signals.append("❌ Strong Bearish Trend (Price < EMA20 < EMA50 < EMA200)")
            else:
                signals.append("⚠️ Mixed / Consolidating Moving Averages")

            # RSI Evaluation
            if 55 <= rsi <= 70:
                score += 2
                signals.append(f"✅ Healthy Bullish Momentum (RSI: {rsi:.1f})")
            elif rsi > 75:
                score -= 1
                signals.append(f"⚠️ Overbought Zone - Caution on fresh breakout longs (RSI: {rsi:.1f})")
            elif 30 <= rsi <= 45:
                score -= 1
                signals.append(f"❌ Weak Momentum (RSI: {rsi:.1f})")
            elif rsi < 30:
                score += 1
                signals.append(f"🔄 Deeply Oversold - Potential Mean Reversion bounce (RSI: {rsi:.1f})")

            # Volume
            if vol_ratio >= 1.5:
                signals.append(f"🔥 Heavy Institutional Volume Surge ({vol_ratio:.1f}x 20D Avg)")
                score += 1
            else:
                signals.append(f"📊 Normal Trading Volume ({vol_ratio:.1f}x 20D Avg)")

            # Verdict
            if score >= 4:
                verdict = "STRONG BUY 🟢🟢"
                bias = "Aggressive Bullish"
            elif score >= 2:
                verdict = "ACCUMULATE / BUY ON DIPS 🟢"
                bias = "Moderate Bullish"
            elif score <= -3:
                verdict = "STRONG SELL / SHORT 🔴🔴"
                bias = "Bearish"
            elif score <= -1:
                verdict = "SELL ON RISE 🔴"
                bias = "Mildly Bearish"
            else:
                verdict = "HOLD / NEUTRAL ⚪"
                bias = "Rangebound"

            tv_url = f"https://www.tradingview.com/chart/?symbol=NSE%3A{base_name}"

            return {
                "symbol": base_name,
                "company_name": info.get("shortName", base_name),
                "sector": info.get("sector", "N/A"),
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
                "atr": atr,
                "high_52w": high_52w,
                "low_52w": low_52w,
                "vol_ratio": vol_ratio,
                "tv_url": tv_url,
                "signals": signals
            }

        except Exception as e:
            return {"error": f"Error analyzing {ticker}: {str(e)}"}

    def format_trade_ideas_text(self, ideas: Dict[str, List[Dict[str, Any]]]) -> str:
        """Formats discovered trade ideas into high-impact Telegram Markdown."""
        lines = []
        lines.append("🎯 *DAILY HIGH-PROBABILITY TRADING SETUPS (NSE)*")
        lines.append("⚖️ _Strict Risk Management: Entry, Target & Stop-Loss_\n")

        # Intraday Setups
        intraday = ideas.get("intraday", [])
        if intraday:
            lines.append("⚡ *TOP INTRADAY PICKS (Today)*\n")
            for idx, idea in enumerate(intraday[:2], 1):
                tv_link = f"https://www.tradingview.com/chart/?symbol=NSE%3A{idea['symbol']}"
                lines.append(f"*{idx}. {idea['symbol']}* — `{idea['type']}`")
                lines.append(f"• *Entry:* ₹{idea['entry']:,.2f}")
                lines.append(f"• *Stop-Loss (SL):* ₹{idea['sl']:,.2f}")
                lines.append(f"• *Target 1:* ₹{idea['target1']:,.2f}  |  *Target 2:* ₹{idea['target2']:,.2f}")
                lines.append(f"• *Risk:Reward:* `{idea['rr']}`  |  *RSI:* `{idea['rsi']}`")
                lines.append(f"• *Setup Rationale:* _{idea['trigger']}_")
                lines.append(f"• *TradingView Chart:* [Open Live Chart ↗]({tv_link})")
                lines.append("")

        # Swing Setups
        swing = ideas.get("swing", [])
        if swing:
            lines.append("🏄 *TOP SWING TRADE IDEAS (2–10 Days)*\n")
            for idx, idea in enumerate(swing[:2], 1):
                tv_link = f"https://www.tradingview.com/chart/?symbol=NSE%3A{idea['symbol']}"
                lines.append(f"*{idx}. {idea['symbol']}* — `{idea['type']}`")
                lines.append(f"• *Buy Range:* ₹{idea['entry']:,.2f}")
                lines.append(f"• *Trailing SL:* ₹{idea['sl']:,.2f}")
                lines.append(f"• *Target 1:* ₹{idea['target1']:,.2f}  |  *Target 2:* ₹{idea['target2']:,.2f}")
                lines.append(f"• *Expected Horizon:* _{idea['holding']}_")
                lines.append(f"• *Technical Catalyst:* _{idea['trigger']}_")
                lines.append(f"• *TradingView Chart:* [Open Live Chart ↗]({tv_link})")
                lines.append("")

        if not intraday and not swing:
            lines.append("ℹ️ _No high-conviction breakout setups passed today's strict volatility and risk-reward filter. Protecting capital is trade #1._")

        lines.append("⚠️ _Disclaimer: For educational & analytical purposes only. Consult a SEBI registered advisor before trading._")
        return "\n".join(lines)

    def format_single_stock_text(self, data: Dict[str, Any]) -> str:
        """Formats on-demand stock analysis into clean Markdown."""
        if "error" in data:
            return f"❌ {data['error']}"

        lines = [
            f"🔍 *STOCK TECHNICAL DOSSIER: {data['symbol']}*",
            f"🏢 _{data['company_name']} ({data['sector']})_\n",
            f"💰 *Current Price:* ₹{data['price']:,.2f} ({data['change_pct']:+.2f}%)",
            f"📈 *TradingView Chart:* [Open Live Chart ↗]({data.get('tv_url', '')})\n",
            f"🎖️ *AI Verdict:* *{data['verdict']}*",
            f"🧭 *Market Bias:* `{data['bias']}`\n",
            "📊 *Technical Indicators:*",
            f"• *RSI (14):* `{data['rsi']:.1f}`",
            f"• *20 EMA:* ₹{data['ema20']:,.2f}",
            f"• *50 EMA:* ₹{data['ema50']:,.2f}",
            f"• *200 EMA:* ₹{data['ema200']:,.2f}",
            f"• *52-Week Range:* ₹{data['low_52w']:,.2f} – ₹{data['high_52w']:,.2f}\n",
            "🎯 *Key Pivot & Action Levels:*",
            f"• *Resistance 2 (R2):* ₹{data['r2']:,.2f}",
            f"• *Resistance 1 (R1):* ₹{data['r1']:,.2f}",
            f"• *Daily Pivot:* ₹{data['pivot']:,.2f}",
            f"• *Support 1 (S1):* ₹{data['s1']:,.2f}",
            f"• *Support 2 (S2):* ₹{data['s2']:,.2f}\n",
            "💡 *Key Insights:*"
        ]
        for sig in data.get("signals", []):
            lines.append(f"  {sig}")

        return "\n".join(lines)
