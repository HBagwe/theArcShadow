# 🌐 Dalal Street & Global Market AI Agent

An automated, intelligent market intelligence agent and daily trading copilot. It tracks global macro indices (US, Europe, Asia, Commodities, Currencies), scans financial news, performs quantitative technical analysis on Indian equities (NSE), and generates high-probability **Intraday** and **Swing** trade setups with strict risk-to-reward ratios, stop-losses, and profit targets.

---

## ⚡ Core Features

1. **Global Macro Pulse & Sentiment Gauge**:
   - Real-time tracking of Wall Street (S&P 500, Nasdaq, Dow Jones), Asian indices (Nikkei 225, Hang Seng), European bourses (FTSE 100, DAX), Commodities (Brent Crude, Gold), and Currencies (USD/INR, US 10Y Yield).
   - Real-time Global Sentiment calculation (`Strongly Bullish`, `Mildly Bullish`, `Neutral`, `Bearish`).

2. **Dalal Street Technical Scanner (NSE)**:
   - Evaluates multi-timeframe moving averages (20, 50, 200 EMA).
   - Momentum oscillators (RSI-14, MACD crossover).
   - Volatility and institutional volume surges (> 1.3x 20-day Average Volume).
   - Central Pivot Range (CPR) width & Classic Pivot Points (R1, R2, S1, S2, Previous Day High/Low).
   - **Intraday Momentum Setups**: Breakout / breakdown trades near PDH/PDL with tight risk-reward (1:1.5 to 1:2.5).
   - **Swing Trading Setups**: 20/50 EMA pullback bounces and multi-week breakout setups for 3–10 day holding periods.

3. **Multi-Model AI Intelligence Memo**:
   - Integrates with **Google Gemini** (`gemini-2.5-flash`) or **OpenAI** (`gpt-4o-mini`).
   - Built-in **Zero-Cost Quantitative Synthesizer**: Works out of the box even without any external API keys!

4. **Multi-Channel Delivery & Automated Daily Scheduler**:
   - **Telegram Bot**: Interactive commands (`/start`, `/market`, `/news`, `/trade`, `/stock`, `/briefing`, `/subscribe`).
   - **Automated Morning Briefing**: Sends report directly to your phone every trading day at **08:30 AM IST** (before Indian market opens at 09:15 AM).
   - **WhatsApp Dispatcher**: Compatible with Twilio WhatsApp API & terminal simulator mode.
   - **CLI / Terminal Mode**: Run reports and stock deep-dives on demand.

---

## 🚀 Quick Start Guide

### 1. Fast Command-Line Usage

Run any of the following commands from your terminal:

```bash
# Generate today's complete Global Pre-Market Briefing & Trade Ideas
./.venv/bin/python -m market_agent.main --report

# Scan Indian universe for Top Intraday & Swing picks
./.venv/bin/python -m market_agent.main --trade

# Deep technical inspection of any specific stock (e.g. RELIANCE, TRENT, TCS)
./.venv/bin/python -m market_agent.main --stock TRENT

# View global markets snapshot (Wall St, Asia, Crude, USDINR)
./.venv/bin/python -m market_agent.main --market

# View latest financial headlines
./.venv/bin/python -m market_agent.main --news
```

---

### 2. Setting Up Your Telegram Bot (Receive Alerts on Your Phone)

1. Open Telegram and search for `@BotFather`.
2. Send `/newbot` and follow the instructions to create your bot and choose a username (e.g., `MyMarketCopilotBot`).
3. BotFather will provide an API token (e.g., `7812345678:AAH...`).
4. Open the `.env` file in this directory and paste the token:
   ```env
   TELEGRAM_BOT_TOKEN=7812345678:AAH_your_token_here
   ```
5. Launch the Telegram Bot and background scheduler:
   ```bash
   ./.venv/bin/python -m market_agent.main --bot
   ```
6. Open your bot on Telegram, press **Start** (or send `/start`), and send `/subscribe` to register for daily 08:30 AM IST briefings!

---

### 3. Adding AI Models (Gemini / OpenAI - Optional)

The agent runs fully functional out of the box using its built-in quantitative analytical engine. To unlock enhanced natural language synthesis, add your preferred key to `.env`:

```env
# Google Gemini (Free at: https://aistudio.google.com/)
GEMINI_API_KEY=your_gemini_key_here

# OpenAI (Optional)
OPENAI_API_KEY=your_openai_key_here
```

---

### 4. Telegram Bot Commands Reference

| Command | Action |
|---|---|
| `/start` or `/help` | Displays feature menu and instructions |
| `/market` | Global markets table (US, Asia, Europe, Crude, Gold, USD/INR) |
| `/trade` | Today's top high-probability Intraday & Swing stock picks |
| `/news` | Top Dalal Street and Global financial headlines |
| `/stock <TICKER>` | Full technical dossier for any stock (e.g. `/stock RELIANCE`) |
| `/briefing` | Comprehensive AI Pre-Market Morning Intelligence Memo |
| `/subscribe` | Subscribe current chat to automatic daily 8:30 AM IST alerts |
| `/unsubscribe` | Stop automated notifications |
| `/status` | Agent health, scheduler status, subscriber count |

---

### 5. Automated Schedule

The built-in `apscheduler` is preconfigured for the Indian trading week:
- **Active Days**: Monday through Friday
- **Trigger Time**: `08:30 AM IST`
- **Delivery**: Broadcasts the complete Pre-Market Briefing and Trade Setups to all subscribed Telegram chats and configured WhatsApp numbers before the 09:15 AM market opening bell.
