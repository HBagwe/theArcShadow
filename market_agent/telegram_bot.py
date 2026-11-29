"""
Telegram Bot for Global & Indian Market Agent.
Provides interactive inline buttons, real-time opportunity radar,
sector heatmap, options trading engine, and automated daily dispatches.
"""
import time
import requests
from typing import Optional, List, Dict, Any
from market_agent.config import (
    TELEGRAM_BOT_TOKEN,
    load_subscribers,
    save_subscribers
)
from market_agent.market_news import MarketNewsEngine
from market_agent.stock_scanner import StockScanner
from market_agent.ai_analyst import AIMarketAnalyst
from market_agent.options_engine import OptionsTradingEngine
from market_agent.sector_tracker import SectorTracker
from market_agent.realtime_scanner import RealtimeMarketScanner


class TelegramMarketBot:
    """Telegram Bot interface with Inline Keyboards & Real-time Scanners."""

    def __init__(self, token: Optional[str] = None):
        self.token = token or TELEGRAM_BOT_TOKEN
        self.base_url = f"https://api.telegram.org/bot{self.token}" if self.token else ""
        self.news_engine = MarketNewsEngine()
        self.stock_scanner = StockScanner()
        self.analyst = AIMarketAnalyst()
        self.options_engine = OptionsTradingEngine()
        self.sector_tracker = SectorTracker()
        self.realtime_scanner = RealtimeMarketScanner()
        self.subscribers = load_subscribers()

    def is_configured(self) -> bool:
        """Check if bot token is provided."""
        return bool(self.token and len(self.token) > 20)

    def test_connection(self) -> Dict[str, Any]:
        """Verify bot credentials with Telegram API."""
        if not self.is_configured():
            return {"ok": False, "error": "TELEGRAM_BOT_TOKEN is not configured in .env"}
        try:
            res = requests.get(f"{self.base_url}/getMe", timeout=10)
            return res.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def send_message(
        self,
        chat_id: str | int,
        text: str,
        parse_mode: str = "Markdown",
        reply_markup: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Sends a message to a Telegram chat, handling chunking and inline buttons."""
        if not self.is_configured():
            print(f"[Telegram Mock] To chat {chat_id}:\n{text}")
            return False

        max_len = 3900
        chunks = [text[i:i + max_len] for i in range(0, len(text), max_len)]

        for idx, chunk in enumerate(chunks):
            try:
                payload = {
                    "chat_id": chat_id,
                    "text": chunk,
                    "parse_mode": parse_mode,
                    "disable_web_page_preview": False
                }
                # Attach inline keyboard only to the last chunk
                if reply_markup and idx == len(chunks) - 1:
                    payload["reply_markup"] = reply_markup

                res = requests.post(f"{self.base_url}/sendMessage", json=payload, timeout=15)
                data = res.json()
                if not data.get("ok"):
                    # Retry without Markdown if syntax error occurs
                    payload["parse_mode"] = ""
                    requests.post(f"{self.base_url}/sendMessage", json=payload, timeout=15)
            except Exception as e:
                print(f"Error sending Telegram message to {chat_id}: {e}")
                return False
        return True

    def answer_callback_query(self, callback_query_id: str):
        """Acknowledges callback query from button tap."""
        try:
            requests.post(
                f"{self.base_url}/answerCallbackQuery",
                json={"callback_query_id": callback_query_id},
                timeout=5
            )
        except Exception:
            pass

    @staticmethod
    def get_main_menu_keyboard() -> Dict[str, Any]:
        """Creates interactive inline keyboard buttons for easy 1-tap navigation."""
        return {
            "inline_keyboard": [
                [
                    {"text": "⚡ Top Stock Picks", "callback_data": "cmd_trade"},
                    {"text": "🔥 Real-Time Radar", "callback_data": "cmd_radar"}
                ],
                [
                    {"text": "📊 Nifty Options", "callback_data": "cmd_opt_nifty"},
                    {"text": "🏦 Bank Nifty Options", "callback_data": "cmd_opt_banknifty"}
                ],
                [
                    {"text": "🗺️ Sector Heatmap", "callback_data": "cmd_sectors"},
                    {"text": "🌐 Global Macro", "callback_data": "cmd_market"}
                ],
                [
                    {"text": "📰 Latest News", "callback_data": "cmd_news"},
                    {"text": "🌅 Pre-Market Memo", "callback_data": "cmd_briefing"}
                ],
                [
                    {"text": "🛎️ Subscribe Daily 08:30 AM Alerts", "callback_data": "cmd_subscribe"}
                ]
            ]
        }

    def broadcast_daily_briefing(self) -> Dict[str, Any]:
        """Generates and dispatches daily pre-market report to all subscribers."""
        self.subscribers = load_subscribers()
        if not self.subscribers:
            print("No subscribers registered for daily morning briefing.")
            return {"sent": 0, "total": 0}

        print("Generating Complete Morning Intelligence Memo & Setups...")
        snap = self.news_engine.get_global_market_snapshot()
        news = self.news_engine.get_latest_news()
        ideas = self.stock_scanner.scan_universe()
        options_overview = self.options_engine.get_all_indices_options_overview()

        briefing = self.analyst.generate_premarket_briefing(snap, news, ideas)
        trade_text = self.stock_scanner.format_trade_ideas_text(ideas)
        options_text = self.options_engine.format_options_overview_text(options_overview)

        full_report = f"{briefing}\n\n---\n\n{trade_text}\n\n---\n\n{options_text}"
        menu = self.get_main_menu_keyboard()

        success_count = 0
        for chat_id in list(self.subscribers):
            if self.send_message(chat_id, full_report, reply_markup=menu):
                success_count += 1

        print(f"Daily Briefing dispatched to {success_count}/{len(self.subscribers)} subscribers.")
        return {"sent": success_count, "total": len(self.subscribers)}

    def calculate_position_size(self, capital: float, risk_pct: float, entry: float, sl: float) -> str:
        """Calculates precise risk-managed position sizing."""
        risk_per_share = abs(entry - sl)
        if risk_per_share == 0:
            return "❌ Entry and Stop-Loss cannot be identical."

        max_risk_amount = capital * (risk_pct / 100.0)
        quantity = int(max_risk_amount / risk_per_share)
        if quantity == 0:
            return (
                f"⚠️ *Capital Warning:*\n"
                f"Your max risk limit (₹{max_risk_amount:,.2f}) is lower than the risk per share (₹{risk_per_share:,.2f}).\n"
                f"Consider increasing risk % or picking a stock with tighter stop loss."
            )

        total_capital_required = quantity * entry
        is_long = entry > sl
        t1 = round(entry + (1.5 * risk_per_share) if is_long else entry - (1.5 * risk_per_share), 2)
        t2 = round(entry + (2.5 * risk_per_share) if is_long else entry - (2.5 * risk_per_share), 2)

        profit_t1 = round(quantity * abs(t1 - entry), 2)
        profit_t2 = round(quantity * abs(t2 - entry), 2)

        lines = [
            "⚖️ *POSITION SIZING & RISK MANAGEMENT CALCULATOR*",
            f"💼 *Account Capital:* ₹{capital:,.2f}",
            f"🛡️ *Risk Per Trade ({risk_pct}%):* ₹{max_risk_amount:,.2f}\n",
            "📊 *Trade Execution Plan:*",
            f"• *Trade Type:* `{'LONG / BUY' if is_long else 'SHORT / SELL'}`",
            f"• *Entry Price:* ₹{entry:,.2f}",
            f"• *Stop-Loss (SL):* ₹{sl:,.2f} (Risk/Share: ₹{risk_per_share:,.2f})",
            f"• *Exact Quantity to Trade:* *{quantity:,} Shares / Units*",
            f"• *Total Capital Required:* ₹{total_capital_required:,.2f}\n",
            "🎯 *Expected Payoff Targets:*",
            f"• *Target 1 (1:1.5 RR):* ₹{t1:,.2f} ➔ *Profit: +₹{profit_t1:,.2f}*",
            f"• *Target 2 (1:2.5 RR):* ₹{t2:,.2f} ➔ *Profit: +₹{profit_t2:,.2f}*",
            f"• *Max Potential Loss:* *-₹{max_risk_amount:,.2f}*"
        ]
        return "\n".join(lines)

    def handle_command(self, chat_id: str | int, text: str):
        """Processes incoming bot commands and action codes."""
        parts = text.strip().split()
        if not parts:
            return

        cmd = parts[0].lower().replace("@", " ").split()[0]
        args = parts[1:]

        if cmd in ["/start", "/help", "cmd_menu"]:
            welcome = (
                "🤖 *Welcome to Antigravity Dalal Street & Global Intelligence Copilot!*\n\n"
                "Your institutional-grade market agent for real-time stock breakouts, "
                "options trading, sector rotation, and global macro analysis.\n\n"
                "👇 *Tap any quick-action button below or type a command:*"
            )
            self.send_message(chat_id, welcome, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/radar", "cmd_radar"]:
            self.send_message(chat_id, "🔍 Scanning live news catalysts & institutional volume breakouts...")
            news_trades = self.realtime_scanner.scan_news_catalyst_trades()
            vol_trades = self.realtime_scanner.scan_unusual_volume_breakouts()
            msg = self.realtime_scanner.format_realtime_radar_text(news_trades, vol_trades)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/sectors", "/sector", "cmd_sectors"]:
            self.send_message(chat_id, "⏳ Fetching NSE Sector Heatmap & institutional flow...")
            sec_data = self.sector_tracker.get_sector_heatmap()
            msg = self.sector_tracker.format_sector_heatmap_text(sec_data)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/options", "/fno", "cmd_options"]:
            if args:
                index_name = args[0].upper()
                self.send_message(chat_id, f"⚡ Calculating strike ladder & option signals for *{index_name}*...")
                res = self.options_engine.analyze_index_options(index_name)
                msg = self.options_engine.format_index_options_text(res)
                self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())
            else:
                self.send_message(chat_id, "⏳ Fetching Indian Index Options pulse & India VIX...")
                overview = self.options_engine.get_all_indices_options_overview()
                msg = self.options_engine.format_options_overview_text(overview)
                self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd == "cmd_opt_nifty":
            self.send_message(chat_id, "⚡ Fetching Nifty 50 strike price ladder & CE/PE entry/exit...")
            res = self.options_engine.analyze_index_options("NIFTY")
            msg = self.options_engine.format_index_options_text(res)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd == "cmd_opt_banknifty":
            self.send_message(chat_id, "⚡ Fetching Bank Nifty strike price ladder & CE/PE entry/exit...")
            res = self.options_engine.analyze_index_options("BANKNIFTY")
            msg = self.options_engine.format_index_options_text(res)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/trade", "cmd_trade"]:
            self.send_message(chat_id, "🔍 Scanning Indian universe for Intraday & Swing breakout setups...")
            ideas = self.stock_scanner.scan_universe()
            msg = self.stock_scanner.format_trade_ideas_text(ideas)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/market", "cmd_market"]:
            self.send_message(chat_id, "⏳ Fetching live global market data...")
            snap = self.news_engine.get_global_market_snapshot()
            msg = self.news_engine.format_market_snapshot_text(snap)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/news", "cmd_news"]:
            self.send_message(chat_id, "⏳ Scanning latest financial news...")
            news = self.news_engine.get_latest_news()
            msg = self.news_engine.format_news_text(news, max_items=4)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/briefing", "/analysis", "cmd_briefing"]:
            self.send_message(chat_id, "🧠 Synthesizing AI Dalal Street & Global Pre-Market Briefing...")
            snap = self.news_engine.get_global_market_snapshot()
            news = self.news_engine.get_latest_news()
            ideas = self.stock_scanner.scan_universe()
            briefing = self.analyst.generate_premarket_briefing(snap, news, ideas)
            self.send_message(chat_id, briefing, reply_markup=self.get_main_menu_keyboard())

        elif cmd == "/calc":
            if len(args) < 4:
                usage = (
                    "💡 *Position Sizing Calculator Usage:*\n"
                    "`/calc <CAPITAL> <RISK%> <ENTRY> <SL>`\n\n"
                    "*Example:* `/calc 100000 1 1420 1395`\n"
                    "_(Calculates exact shares to buy for ₹1 Lakh account risking 1%)_"
                )
                self.send_message(chat_id, usage)
                return
            try:
                cap = float(args[0])
                r_pct = float(args[1])
                ent = float(args[2])
                stop_l = float(args[3])
                msg = self.calculate_position_size(cap, r_pct, ent, stop_l)
                self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())
            except ValueError:
                self.send_message(chat_id, "❌ Invalid numbers provided. Example: `/calc 100000 1 2500 2450`")

        elif cmd == "/stock":
            if not args:
                self.send_message(chat_id, "⚠️ Please provide a stock ticker. Example: `/stock RELIANCE` or `/stock TRENT`")
                return
            ticker = args[0].upper()
            self.send_message(chat_id, f"⏳ Analyzing technical indicators & levels for *{ticker}*...")
            analysis = self.stock_scanner.analyze_single_stock(ticker)
            msg = self.stock_scanner.format_single_stock_text(analysis)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/subscribe", "cmd_subscribe"]:
            self.subscribers = load_subscribers()
            self.subscribers.add(str(chat_id))
            save_subscribers(self.subscribers)
            self.send_message(
                chat_id,
                "✅ *Subscribed Successfully!*\n\n"
                "You will receive the complete **Pre-Market Briefing, Trade Ideas & Options Setup** "
                "every trading day at **08:30 AM IST** before the Indian market opens.",
                reply_markup=self.get_main_menu_keyboard()
            )

        elif cmd == "/unsubscribe":
            self.subscribers = load_subscribers()
            if str(chat_id) in self.subscribers:
                self.subscribers.remove(str(chat_id))
                save_subscribers(self.subscribers)
                self.send_message(chat_id, "👋 You have been unsubscribed from the daily morning briefing.")
            else:
                self.send_message(chat_id, "ℹ️ You are not currently subscribed.")

        elif cmd == "/status":
            self.subscribers = load_subscribers()
            msg = (
                f"🟢 *Agent Status:* Online & Active (Render Cloud)\n"
                f"👥 *Total Subscribers:* {len(self.subscribers)}\n"
                f"⏰ *Morning Schedule:* 08:30 AM IST (Mon-Fri)\n"
                f"⚡ *Features Enabled:* Inline UI, Real-time Radar, Sector Heatmap, Options Engine\n"
                f"🧠 *AI Engine:* {'Gemini' if self.analyst.client_gemini else ('OpenAI' if self.analyst.client_openai else 'Quantitative Rule-Based Engine')}"
            )
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        else:
            self.send_message(chat_id, "❓ Unknown command. Send `/help` or use the menu below.", reply_markup=self.get_main_menu_keyboard())

    def run_polling(self):
        """Runs the Telegram bot in long-polling mode with callback query handling."""
        if not self.is_configured():
            print("⚠️ TELEGRAM_BOT_TOKEN is not configured in .env.")
            return

        print("🤖 Starting Telegram Market Bot polling (with Inline Buttons)...")
        offset = 0
        while True:
            try:
                res = requests.get(
                    f"{self.base_url}/getUpdates",
                    params={"offset": offset, "timeout": 25},
                    timeout=30
                )
                data = res.json()
                if data.get("ok"):
                    for update in data.get("result", []):
                        offset = update["update_id"] + 1

                        # Handle interactive inline button taps
                        callback_query = update.get("callback_query")
                        if callback_query:
                            cb_id = callback_query.get("id")
                            cb_data = callback_query.get("data", "")
                            chat_id = callback_query["message"]["chat"]["id"]
                            self.answer_callback_query(cb_id)
                            print(f"[Telegram Button Tap] Chat {chat_id}: {cb_data}")
                            self.handle_command(chat_id, cb_data)
                            continue

                        # Handle regular text messages
                        msg = update.get("message")
                        if msg and "text" in msg:
                            chat_id = msg["chat"]["id"]
                            text = msg["text"]
                            print(f"[Telegram In] Chat {chat_id}: {text}")
                            self.handle_command(chat_id, text)
            except Exception as e:
                print(f"Polling loop error: {e}")
                time.sleep(3)
