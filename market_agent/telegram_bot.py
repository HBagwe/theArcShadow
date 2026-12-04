"""
Telegram Bot for Global & Indian Market Agent.
Provides interactive inline buttons, real-time opportunity radar,
sector heatmap, options trading engine, Global Market Deep Insights,
Daily US Stock Picks (NYSE/NASDAQ), and automated daily dispatches.
"""
import time
import requests
from typing import Optional, List, Dict, Any
from market_agent.config import (
    TELEGRAM_BOT_TOKEN,
    US_STOCKS_UNIVERSE,
    load_subscribers,
    save_subscribers
)
from market_agent.market_news import MarketNewsEngine
from market_agent.stock_scanner import StockScanner
from market_agent.ai_analyst import AIMarketAnalyst
from market_agent.options_engine import OptionsTradingEngine
from market_agent.sector_tracker import SectorTracker
from market_agent.realtime_scanner import RealtimeMarketScanner
from market_agent.us_market_scanner import USGlobalMarketEngine


class TelegramMarketBot:
    """Telegram Bot interface with Inline Keyboards & Global/US/India Scanners."""

    def __init__(self, token: Optional[str] = None):
        self.token = token or TELEGRAM_BOT_TOKEN
        self.base_url = f"https://api.telegram.org/bot{self.token}" if self.token else ""
        self.news_engine = MarketNewsEngine()
        self.stock_scanner = StockScanner()
        self.analyst = AIMarketAnalyst()
        self.options_engine = OptionsTradingEngine()
        self.sector_tracker = SectorTracker()
        self.realtime_scanner = RealtimeMarketScanner()
        self.us_global_engine = USGlobalMarketEngine()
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
                    {"text": "🇮🇳 India Stock Picks", "callback_data": "cmd_trade"},
                    {"text": "🇺🇸 US Stock Picks", "callback_data": "cmd_us"}
                ],
                [
                    {"text": "🌍 Global Insights", "callback_data": "cmd_global"},
                    {"text": "🔥 Real-Time Radar", "callback_data": "cmd_radar"}
                ],
                [
                    {"text": "📊 Nifty Options", "callback_data": "cmd_opt_nifty"},
                    {"text": "🏦 Bank Nifty Options", "callback_data": "cmd_opt_banknifty"}
                ],
                [
                    {"text": "🗺️ Sector Heatmap", "callback_data": "cmd_sectors"},
                    {"text": "🌐 Macro Pulse", "callback_data": "cmd_market"}
                ],
                [
                    {"text": "📰 Market News", "callback_data": "cmd_news"},
                    {"text": "🌅 Morning Memo", "callback_data": "cmd_briefing"}
                ],
                [
                    {"text": "🛎️ Subscribe Daily Alerts (India + US)", "callback_data": "cmd_subscribe"}
                ]
            ]
        }

    def broadcast_daily_briefing(self) -> Dict[str, Any]:
        """Generates and dispatches daily morning report (India + Global + US summary) to all subscribers."""
        self.subscribers = load_subscribers()
        if not self.subscribers:
            print("No subscribers registered for daily morning briefing.")
            return {"sent": 0, "total": 0}

        print("Generating Complete Morning Intelligence Memo (India + Global + US)...")
        snap = self.news_engine.get_global_market_snapshot()
        news = self.news_engine.get_latest_news()
        ideas = self.stock_scanner.scan_universe()
        options_overview = self.options_engine.get_all_indices_options_overview()
        global_insights = self.us_global_engine.get_global_insights()
        us_scan = self.us_global_engine.scan_us_stocks()

        briefing = self.analyst.generate_premarket_briefing(snap, news, ideas)
        trade_text = self.stock_scanner.format_trade_ideas_text(ideas)
        options_text = self.options_engine.format_options_overview_text(options_overview)
        global_text = self.us_global_engine.format_global_insights_text(global_insights)
        us_text = self.us_global_engine.format_us_picks_text(us_scan)

        full_report = (
            f"{briefing}\n\n---\n\n"
            f"{trade_text}\n\n---\n\n"
            f"{options_text}\n\n---\n\n"
            f"{global_text}\n\n---\n\n"
            f"{us_text}"
        )
        menu = self.get_main_menu_keyboard()

        success_count = 0
        for chat_id in list(self.subscribers):
            if self.send_message(chat_id, full_report, reply_markup=menu):
                success_count += 1

        print(f"Daily Briefing dispatched to {success_count}/{len(self.subscribers)} subscribers.")
        return {"sent": success_count, "total": len(self.subscribers)}

    def broadcast_us_market_briefing(self) -> Dict[str, Any]:
        """Generates and dispatches US Pre-Market & Global Insights briefing to all subscribers."""
        self.subscribers = load_subscribers()
        if not self.subscribers:
            print("No subscribers registered for US market briefing.")
            return {"sent": 0, "total": 0}

        print("Generating US Wall Street Pre-Market & Global Insights Dispatch...")
        global_insights = self.us_global_engine.get_global_insights()
        us_scan = self.us_global_engine.scan_us_stocks()
        us_news = self.us_global_engine.get_us_news(limit=4)

        global_text = self.us_global_engine.format_global_insights_text(global_insights)
        us_text = self.us_global_engine.format_us_picks_text(us_scan)
        news_text = self.us_global_engine.format_us_news_text(us_news)

        full_report = f"{global_text}\n\n---\n\n{us_text}\n\n---\n\n{news_text}"
        menu = self.get_main_menu_keyboard()

        success_count = 0
        for chat_id in list(self.subscribers):
            if self.send_message(chat_id, full_report, reply_markup=menu):
                success_count += 1

        print(f"US Pre-Market Briefing dispatched to {success_count}/{len(self.subscribers)} subscribers.")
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
                "🤖 *Welcome to Antigravity Global, US & Indian Market Copilot!*\n\n"
                "Your institutional-grade market agent for **Indian Equities & Options**, "
                "**Global Stock Market Insights**, and **Daily US Stock Picks (NYSE/NASDAQ)**.\n\n"
                "📌 *New Global & US Commands:*\n"
                "• `/global` — Global markets deep insights (Americas, Europe, Asia, VIX, DXY, Yields)\n"
                "• `/us` — Daily US stock market picks (Momentum & Swing setups in USD) + US Sectors\n"
                "• `/usstock <SYMBOL>` — Deep US stock dossier (e.g. `/usstock NVDA`, `/usstock AAPL`)\n"
                "• `/usnews` — Latest Wall Street & Fed news\n\n"
                "👇 *Tap any quick-action button below or type a command:*"
            )
            self.send_message(chat_id, welcome, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/global", "/insights", "cmd_global"]:
            self.send_message(chat_id, "🌍 Analyzing Americas, Europe, Asia-Pacific, Yields, DXY & VIX...")
            insights = self.us_global_engine.get_global_insights()
            msg = self.us_global_engine.format_global_insights_text(insights)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/us", "/usstocks", "/usa", "cmd_us"]:
            self.send_message(chat_id, "🇺🇸 Scanning NYSE & NASDAQ for today's top US momentum & swing setups...")
            scan = self.us_global_engine.scan_us_stocks()
            msg = self.us_global_engine.format_us_picks_text(scan)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/usstock", "/us_stock"]:
            if not args:
                self.send_message(chat_id, "⚠️ Please provide a US stock ticker. Example: `/usstock NVDA` or `/usstock AAPL`")
                return
            ticker = args[0].upper()
            self.send_message(chat_id, f"🇺🇸 Fetching Wall Street technical & fundamental dossier for *{ticker}*...")
            res = self.us_global_engine.analyze_us_stock(ticker)
            msg = self.us_global_engine.format_us_single_stock_text(res)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/usnews", "/wallstreet"]:
            self.send_message(chat_id, "📰 Fetching latest Wall Street & US stock headlines...")
            news = self.us_global_engine.get_us_news(limit=6)
            msg = self.us_global_engine.format_us_news_text(news)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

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
            self.send_message(chat_id, "⏳ Scanning latest Global, US & Indian financial news...")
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
                self.send_message(chat_id, "⚠️ Please provide a stock ticker. Example: `/stock RELIANCE` or `/stock NVDA`")
                return
            ticker = args[0].upper()
            # Smart auto-routing: if ticker is in US_STOCKS_UNIVERSE, analyze as US stock directly
            if ticker in US_STOCKS_UNIVERSE:
                self.send_message(chat_id, f"🇺🇸 Analyzing US stock *{ticker}*...")
                res = self.us_global_engine.analyze_us_stock(ticker)
                msg = self.us_global_engine.format_us_single_stock_text(res)
                self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())
                return

            self.send_message(chat_id, f"⏳ Analyzing technical indicators & levels for *{ticker}*...")
            analysis = self.stock_scanner.analyze_single_stock(ticker)
            # Fallback to US ticker if NSE ticker isn't found
            if "error" in analysis and not ticker.endswith((".NS", ".BO")):
                us_res = self.us_global_engine.analyze_us_stock(ticker)
                if "error" not in us_res:
                    msg = self.us_global_engine.format_us_single_stock_text(us_res)
                    self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())
                    return
            msg = self.stock_scanner.format_single_stock_text(analysis)
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/subscribe", "cmd_subscribe"]:
            self.subscribers = load_subscribers()
            self.subscribers.add(str(chat_id))
            save_subscribers(self.subscribers)
            self.send_message(
                chat_id,
                "✅ *Subscribed Successfully!*\n\n"
                "You will automatically receive:\n"
                "1. 🌅 **08:30 AM IST (Mon–Fri):** India Pre-Market, Options & Global Overnight Memo\n"
                "2. 🇺🇸 **07:15 PM IST (Mon–Fri):** Wall Street Pre-Open, Global Insights & Daily US Stock Picks",
                reply_markup=self.get_main_menu_keyboard()
            )

        elif cmd == "/unsubscribe":
            self.subscribers = load_subscribers()
            if str(chat_id) in self.subscribers:
                self.subscribers.remove(str(chat_id))
                save_subscribers(self.subscribers)
                self.send_message(chat_id, "👋 You have been unsubscribed from automated daily briefings.")
            else:
                self.send_message(chat_id, "ℹ️ You are not currently subscribed.")

        elif cmd == "/status":
            self.subscribers = load_subscribers()
            msg = (
                f"🟢 *Agent Status:* Online & Active (Render Cloud)\n"
                f"👥 *Total Subscribers:* {len(self.subscribers)}\n"
                f"⏰ *India Schedule:* 08:30 AM IST (Mon-Fri)\n"
                f"🇺🇸 *US Pre-Market Schedule:* 07:15 PM IST (Mon-Fri)\n"
                f"⚡ *Features Enabled:* Global Insights, US Stock Scanner, NSE Scanner, Options Engine, Real-time Radar, Sector Heatmap\n"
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

        print("🤖 Starting Telegram Market Bot polling (India + US + Global Markets)...")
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
