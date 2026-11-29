# 🌐 Dalal Street, Options Trading & Global Market AI Agent

An automated, intelligent market intelligence agent and daily trading copilot. It tracks global macro indices (US, Europe, Asia, Commodities, Currencies), scans financial & F&O news, performs quantitative technical analysis on Indian equities (NSE), generates high-probability **Intraday & Swing** trade setups, and provides **Indian Index Options (CE/PE)** strike price ladders with real-time Entry/Exit levels and direct **TradingView** chart links.

---

## ⚡ Core Features

1. **Indian Index Options Trading Engine (NSE & BSE)**:
   - **Supported Indices**: NIFTY 50, BANK NIFTY, FIN NIFTY, BSE SENSEX.
   - **India VIX Volatility Regime**: Gauges option pricing dynamics (Low VIX, Normal VIX, High VIX) and suggests optimal option buyer vs option seller strategies.
   - **Strike Price Ladders**: Calculates ATM (At-The-Money), ITM 1 & 2 (In-The-Money with Delta ~0.60–0.70), and OTM strikes.
   - **Real-Time Entry & Exit Setups**:
     - Directional Call (CE) or Put (PE) bias based on 20 EMA, RSI, and CPR/Pivot support & resistance.
     - Exact spot entry trigger condition.
     - Estimated option premium entry price.
     - Strict Stop-Loss (-25% premium risk or spot pivot breach).
     - Target 1 (1:1.5) and Target 2 (1:2.5+).
     - Trailing SL and risk management rules.
   - **Direct TradingView Chart Links**: 1-click links to open interactive charts for any index or stock!

2. **Global Macro Pulse & Sentiment Gauge**:
   - Real-time tracking of Wall Street (S&P 500, Nasdaq, Dow Jones), Asian indices (Nikkei 225, Hang Seng), European bourses (FTSE 100, DAX), Commodities (Brent Crude, Gold), and Currencies (USD/INR, US 10Y Yield).
   - Real-time Global Sentiment calculation (`Strongly Bullish`, `Mildly Bullish`, `Neutral`, `Bearish`).

3. **Dalal Street Technical Scanner (NSE)**:
   - Evaluates multi-timeframe moving averages (20, 50, 200 EMA), RSI (14), MACD, and volume surges (> 1.3x 20-day Average Volume).
   - Central Pivot Range (CPR) width & Classic Pivot Points (R1, R2, S1, S2, PDH, PDL).
   - **Intraday Momentum Setups**: Breakout / breakdown trades near PDH/PDL with tight risk-reward (1:1.5 to 1:2.5).
   - **Swing Trading Setups**: 20/50 EMA pullback bounces and multi-week breakout setups (3–10 day holding periods).

4. **Multi-Channel Delivery & Automated Daily Scheduler**:
   - **Telegram Bot**: Interactive commands (`/options`, `/options NIFTY`, `/trade`, `/stock`, `/market`, `/briefing`, `/fnonews`).
   - **Automated Morning Briefing**: Sends report directly to your phone every trading day at **08:30 AM IST** (before Indian market opens at 09:15 AM).
   - **Cloud Deployment Ready**: Runs 24/7 on Render or via GitHub Actions.

---

## 📱 Telegram Bot Commands Reference

| Command | Action |
|---|---|
| `/options` | All Indian Indices Options Overview (Nifty, Bank Nifty, Fin Nifty, Sensex) + VIX & TradingView charts |
| `/options <INDEX>` | Deep strike ladder (ATM/ITM/OTM), CE/PE entry condition, SL, targets (e.g. `/options NIFTY` or `/options BANKNIFTY`) |
| `/fnonews` | Latest Options & Derivatives (F&O) news with story links |
| `/trade` | Today's top high-probability Intraday & Swing stock picks with TradingView links |
| `/stock <TICKER>` | Full technical dossier for any stock (e.g. `/stock RELIANCE` or `/stock TRENT`) |
| `/market` | Global markets table (US, Asia, Europe, Crude, Gold, USD/INR) |
| `/news` | Top Dalal Street and Global financial headlines |
| `/briefing` | Comprehensive AI Pre-Market Morning Intelligence Memo |
| `/subscribe` | Subscribe current chat to automatic daily 8:30 AM IST alerts |
| `/unsubscribe` | Stop automated notifications |
| `/status` | Agent health, scheduler status, subscriber count |

---

## 🚀 Quick Start & CLI Usage

```bash
# Display Options pulse across all Indian indices
./.venv/bin/python -m market_agent.main --options

# Deep strike price analysis and entry/exit for Nifty or Bank Nifty
./.venv/bin/python -m market_agent.main --options-index NIFTY
./.venv/bin/python -m market_agent.main --options-index BANKNIFTY

# View latest F&O / Derivatives news
./.venv/bin/python -m market_agent.main --fnonews

# Generate full daily morning report (Global + Equities + Options)
./.venv/bin/python -m market_agent.main --report

# Scan Indian universe for top stock picks
./.venv/bin/python -m market_agent.main --trade
```
