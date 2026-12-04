# 🌐 Global, US & Dalal Street Stock Market AI Agent

An institutional-grade market intelligence agent and daily trading copilot. It tracks global stock markets (Americas, Europe, Asia-Pacific, India, Commodities, Yields, VIX, DXY, Crypto), generates deep **Global Market Insights**, scans both **Indian Equities (NSE)** and **US Equities (NYSE/NASDAQ)** for daily high-probability trade setups, provides **Indian Index Options (CE/PE)** strike price ladders, and features a **Real-Time Opportunity Radar**, **Sector Rotation Heatmap**, **Interactive Telegram Inline Buttons**, and direct **TradingView** chart links.

---

## ⚡ Core Institutional Features

1. **Global Stock Markets Deep Insights (`/global`)**:
   - Tracks Americas (`S&P 500`, `Nasdaq`, `Dow Jones`, `Russell 2000`), Europe (`FTSE 100`, `DAX`, `CAC 40`), and Asia-Pacific (`Nikkei 225`, `Hang Seng`, `KOSPI`, `Shanghai`, `Nifty 50`).
   - Computes multi-timeframe returns (`1D`, `5D`, `1M`) and `20-EMA` trend status for every market.
   - Evaluates **Macro Risk Regime**: `CBOE VIX`, `US 10Y Treasury Yield`, `US Dollar Index (DXY)`, `Brent Crude`, `Gold`, and `Bitcoin`.
   - Identifies **US Style Flow** (Tech/AI Growth vs Value/Cyclicals vs Small-caps) and cross-market spillover impact.

2. **Daily US Stock Market Scanner (`/us` & `/usstock`)**:
   - Scans 38 top liquid US equities (`NVDA`, `AAPL`, `MSFT`, `AMZN`, `GOOGL`, `META`, `TSLA`, `AMD`, `AVGO`, `PLTR`, `JPM`, `LLY`, etc.).
   - Tracks Wall Street leading/lagging **Sector ETFs** (`XLK`, `SMH`, `XLF`, `XLE`, `XLV`, `XLY`, `XLI`).
   - Suggests daily **US Momentum/Intraday** and **US Swing Trade** setups in USD (`$`) with exact Entry, Stop-Loss, Target 1, Target 2, Risk:Reward, and direct TradingView chart links.
   - Deep single-stock dossier (`/usstock NVDA` or `/stock NVDA`) with Market Cap, P/E, Wall St Analyst Price Target, EMAs, RSI, and Pivots.

3. **Interactive Inline Keyboard Interface**:
   - 1-tap interactive buttons in Telegram:
     - `[🇮🇳 India Stock Picks]` `[🇺🇸 US Stock Picks]`
     - `[🌍 Global Insights]` `[🔥 Real-Time Radar]`
     - `[📊 Nifty Options]` `[🏦 Bank Nifty Options]`
     - `[🗺️ Sector Heatmap]` `[🌐 Macro Pulse]`
     - `[📰 Market News]` `[🌅 Morning Memo]`

4. **Real-Time Opportunity Radar (`/radar`)**:
   - **News Catalyst Matcher**: Scans breaking news headlines, detects mentioned corporate stocks, cross-references their technical chart setup, and generates real-time news-backed trade ideas.
   - **Institutional Volume Surges**: Detects stocks with unusual volume expansion breaking out near multi-month swing highs.

5. **Indian Index Options Trading Engine (`/options`) & NSE Sector Heatmap (`/sectors`)**:
   - Supports **NIFTY 50**, **BANK NIFTY**, **FIN NIFTY**, **BSE SENSEX** with India VIX regime, ATM/ITM/OTM strike ladders, and real-time CE/PE Entry & Exit setups.

---

## 📱 Telegram Bot Commands Reference

| Command | Action |
|---|---|
| `/start` or `/help` | Interactive dashboard with quick-action inline buttons |
| `/global` | Global stock markets deep insights (1D/5D/1M, 20EMA trend, VIX, DXY, Yields, Insights) |
| `/us` | Daily US stock market picks (Momentum & Swing setups in USD) + US Sectors |
| `/usstock <TICKER>` | Deep US stock technical & fundamental dossier (e.g. `/usstock NVDA`, `/usstock AAPL`) |
| `/usnews` | Latest Wall Street & US stock market headlines |
| `/radar` | Real-Time Opportunity Radar (News catalysts + Institutional volume breakouts) |
| `/sectors` | NSE Sector Rotation Heatmap & institutional flow rankings |
| `/calc <CAPITAL> <RISK%> <ENTRY> <SL>` | Exact position size, share quantity & risk calculator |
| `/options` | Indian Index Options Overview (Nifty, Bank Nifty, Fin Nifty, Sensex) + VIX |
| `/options <INDEX>` | Deep strike ladder (ATM/ITM/OTM), CE/PE entry condition, SL, targets |
| `/trade` | Today's top high-probability Intraday & Swing NSE stock picks with TradingView links |
| `/stock <TICKER>` | Full technical dossier for any Indian or US stock (e.g. `/stock RELIANCE` or `/stock NVDA`) |
| `/market` | Global markets snapshot table |
| `/news` | Top India, US & Global financial headlines |
| `/briefing` | Comprehensive AI Pre-Market Morning Intelligence Memo |
| `/subscribe` | Subscribe to automated daily **08:30 AM IST** (India) & **07:15 PM IST** (US Pre-Open) alerts |
| `/unsubscribe` | Stop automated notifications |
| `/status` | Agent health, scheduler status, subscriber count |

---

## 🚀 Quick Start & CLI Usage

```bash
# Deep Global Stock Market Insights
./.venv/bin/python -m market_agent.main --global

# Daily US Stock Market Picks & Leading US Sectors
./.venv/bin/python -m market_agent.main --us

# Single US Stock Technical & Fundamental Dossier
./.venv/bin/python -m market_agent.main --usstock NVDA

# Wall Street & US Market News
./.venv/bin/python -m market_agent.main --usnews

# Real-Time Opportunity Radar (News-driven trades + volume breakouts)
./.venv/bin/python -m market_agent.main --radar

# Full Health Check
./.venv/bin/python -m market_agent.main --test
```
