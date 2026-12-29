# 🌐 Global, US & Dalal Street Stock Market AI Agent + Groww Automated Trading

An institutional-grade market intelligence agent, automated **Groww Broker (NSE Equity MIS)** trading system, and daily trading copilot. It tracks global stock markets, scans **Indian Equities (NSE)** and **US Equities (NYSE/NASDAQ)** for high-probability setups, generates risk-sized **MIS trade proposals** with **1-tap Telegram Approve/Reject**, manages **Stop-Loss / Trailing SL / Targets**, and supports safe **Paper Trading** out of the box with a 1-setting switch to **Live Groww Trading**.

---

## ⚡ Core Institutional & Trading Features

1. **Groww Broker Integration (`groww_broker.py`)**:
   - Uses the official `growwapi` SDK (`NSE` / `CASH` / `MIS` & `SL-M` protective orders).
   - Supports **TOTP authentication** (`pyotp`, unattended daily refresh) and **API Key + Secret** / direct token flows with daily 6:00 AM IST expiry awareness.
   - Built-in **Paper Trading Simulator** (`market_agent_data/paper_ledger.json`) using live market prices (`yfinance` / Groww LTP) so you can test safely at ₹0 risk.

2. **AI Trade Engine & Risk Manager (`ai_trade_engine.py`)**:
   - **Semi-Auto (Default)**: Sends risk-sized MIS proposals to Telegram with `[✅ Approve]` / `[❌ Skip]` inline buttons.
   - **Full-Auto (Optional)**: Executes qualified setups automatically during NSE hours (`09:20–14:50 IST`).
   - **Strict Risk Guardrails**:
     - Per-trade risk sizing (`RISK_PER_TRADE_PCT=1.0%`)
     - Max simultaneous positions (`MAX_OPEN_POSITIONS=3`)
     - Max capital allocation per stock (`MAX_POSITION_ALLOC_PCT=25%`)
     - Daily loss circuit breaker (`MAX_DAILY_LOSS_PCT=2.5%` auto-engages Kill Switch)
     - 1-minute SL / Target 1 (Trails SL to breakeven) / Target 2 monitor + `15:10 IST` MIS auto square-off.

---

## 📱 Telegram Bot Commands Reference

### 🤖 Automated Groww Trading Commands
| Command | Action |
|---|---|
| `/setadmin` | Lock trade execution & approvals to your personal Telegram Chat ID |
| `/autotrade` | Scan NSE now & generate 1-tap MIS trade proposals |
| `/portfolio` | View funds, open MIS positions & live MTM P&L |
| `/orders` | View today's order book & Groww connection status |
| `/buy <SYMBOL> <QTY>` / `/sell <SYMBOL> <QTY>` | Create a 1-tap manual MIS order with 1% protective SL |
| `/squareoff <SYMBOL\|ALL>` | Exit open intraday position(s) immediately |
| `/mode [paper\|live\|semi_auto\|full_auto]` | Switch execution or approval mode |
| `/kill` / `/resume` | Instant emergency kill switch to block/resume new orders |
| `/resetpaper [CAPITAL]` | Reset simulated paper trading account |

---

## 🚀 Quick Start & CLI Usage

```bash
# 1. Run unit tests (Paper Trading, Risk Guardrails & Mocked Live Groww)
./.venv/bin/python -m unittest -v market_agent/test_trading_setup.py

# 2. Check Groww broker status, mode & funds
./.venv/bin/python -m market_agent.main --broker-status

# 3. Run end-to-end Paper Trading verification
./.venv/bin/python -m market_agent.main --trading-test

# 4. Scan NSE for risk-sized MIS AI trade proposals
./.venv/bin/python -m market_agent.main --scan-trade

# 5. Full System Health Check
./.venv/bin/python -m market_agent.main --test

# 6. Start Telegram Bot + Automated Intraday Trading Scheduler
./.venv/bin/python -m market_agent.main --bot
```
