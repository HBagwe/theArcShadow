# 🌐 Dalal Street, Options Trading & Global Market AI Agent

An institutional-grade market intelligence agent and daily trading copilot. It tracks global macro indices (US, Europe, Asia, Commodities, Currencies), scans financial & F&O news, performs quantitative technical analysis on Indian equities (NSE), generates high-probability **Intraday & Swing** trade setups, provides **Indian Index Options (CE/PE)** strike price ladders, and features a **Real-Time Opportunity Radar**, **Sector Rotation Heatmap**, **Interactive Telegram Inline Buttons**, and direct **TradingView** chart links.

---

## ⚡ Core Institutional Features

1. **Interactive Inline Keyboard Interface**:
   - Modern Telegram UI with 1-tap interactive inline buttons for instant navigation without needing to type commands:
     - `[⚡ Top Stock Picks]` `[🔥 Real-Time Radar]`
     - `[📊 Nifty Options]` `[🏦 Bank Nifty Options]`
     - `[🗺️ Sector Heatmap]` `[🌐 Global Macro]`
     - `[📰 Latest News]` `[🌅 Pre-Market Memo]`
     - `[🛎️ Subscribe Daily 08:30 AM Alerts]`

2. **Real-Time Opportunity Radar (`/radar`)**:
   - **News Catalyst Matcher**: Scans breaking news headlines, detects mentioned corporate stocks (e.g. TCS, Tata Steel, Reliance, HDFC Bank, SBI), cross-references their technical chart setup, and generates real-time news-backed trade ideas.
   - **Institutional Volume Surges**: Detects stocks with unusual volume expansion (> 1.4x 20-day average) breaking out near multi-month swing highs.

3. **NSE Sector Rotation & Heatmap (`/sectors`)**:
   - Tracks major NSE sectors (IT, Bank, Auto, Metal, Pharma, Energy, FMCG).
   - Ranks sectors from best to worst performing to detect institutional capital rotation.
   - Actionable rule: Focus on Long setups in leading sectors and avoid/short laggards.

4. **Position Sizing & Risk Management Calculator (`/calc`)**:
   - Precise mathematical position sizing based on your account size and risk percentage (e.g., 1%).
   - Calculates exact shares to trade, max loss in ₹, and potential payoff at Target 1 and Target 2.

5. **Indian Index Options Trading Engine (`/options`)**:
   - Supports **NIFTY 50**, **BANK NIFTY**, **FIN NIFTY**, **BSE SENSEX**.
   - **India VIX Volatility Regime**: Recommends optimal option buying vs selling strategy.
   - **Strike Price Ladders**: ATM, ITM (Delta ~0.60–0.70), and OTM strikes.
   - **Real-Time CE/PE Signals**: Spot breakout condition, estimated entry premium, strict Stop-Loss (-25%), and Targets (+30% and +60%).
   - **TradingView Chart Links**: Clickable links to live interactive charts.

---

## 📱 Telegram Bot Commands Reference

| Command | Action |
|---|---|
| `/start` or `/help` | Interactive dashboard with quick-action inline buttons |
| `/radar` | Real-Time Opportunity Radar (News catalysts + Institutional volume breakouts) |
| `/sectors` | NSE Sector Rotation Heatmap & institutional flow rankings |
| `/calc <CAPITAL> <RISK%> <ENTRY> <SL>` | Exact position size, share quantity & risk calculator |
| `/options` | Indian Index Options Overview (Nifty, Bank Nifty, Fin Nifty, Sensex) + VIX |
| `/options <INDEX>` | Deep strike ladder (ATM/ITM/OTM), CE/PE entry condition, SL, targets (e.g. `/options NIFTY`) |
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
# Real-Time Opportunity Radar (News-driven trades + volume breakouts)
./.venv/bin/python -m market_agent.main --radar

# NSE Sector Heatmap
./.venv/bin/python -m market_agent.main --sectors

# Position Sizing Calculator (₹1 Lakh capital, 1% risk, Entry ₹2500, SL ₹2450)
./.venv/bin/python -m market_agent.main --calc 100000 1 2500 2450

# Options Pulse across all Indian indices
./.venv/bin/python -m market_agent.main --options

# Deep strike price analysis and entry/exit for Nifty or Bank Nifty
./.venv/bin/python -m market_agent.main --options-index NIFTY
```
