"""
Telegram Bot for Global & Indian Market Agent.
Provides interactive commands and automated daily morning market dispatches.
Includes complete Options Trading Engine (NIFTY, BANK NIFTY, FIN NIFTY, SENSEX),
live TradingView chart links, and real-time Entry/Exit signals.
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


class TelegramMarketBot:
    """Telegram Bot interface using standard Telegram Bot API."""

    def __init__(self, token: Optional[str] = None):
        self.token = token or TELEGRAM_BOT_TOKEN
        self.base_url = f"https://api.telegram.org/bot{self.token}" if self.token else ""
        self.news_engine = MarketNewsEngine()
        self.stock_scanner = StockScanner()
        self.analyst = AIMarketAnalyst()
        self.options_engine = OptionsTradingEngine()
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

    def send_message(self, chat_id: str | int, text: str, parse_mode: str = "Markdown") -> bool:
        """Sends a message to a Telegram chat, handling 4000 character chunking."""
        if not self.is_configured():
            print(f"[Telegram Mock] To chat {chat_id}:\n{text}")
            return False

        max_len = 3900
        chunks = [text[i:i + max_len] for i in range(0, len(text), max_len)]

        for chunk in chunks:
            try:
                payload = {
                    "chat_id": chat_id,
                    "text": chunk,
                    "parse_mode": parse_mode,
                    "disable_web_page_preview": False
                }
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

    def broadcast_daily_briefing(self) -> Dict[str, Any]:
        """Generates and dispatches daily pre-market report to all subscribers."""
        self.subscribers = load_subscribers()
        if not self.subscribers:
            print("No subscribers registered for daily morning briefing.")
            return {"sent": 0, "total": 0}

        print("Generating Daily Pre-Market Briefing, Trade Ideas & Options Setup...")
        snap = self.news_engine.get_global_market_snapshot()
        news = self.news_engine.get_latest_news()
        ideas = self.stock_scanner.scan_universe()
        options_overview = self.options_engine.get_all_indices_options_overview()

        briefing = self.analyst.generate_premarket_briefing(snap, news, ideas)
        trade_text = self.stock_scanner.format_trade_ideas_text(ideas)
        options_text = self.options_engine.format_options_overview_text(options_overview)

        full_report = f"{briefing}\n\n---\n\n{trade_text}\n\n---\n\n{options_text}"

        success_count = 0
        for chat_id in list(self.subscribers):
            if self.send_message(chat_id, full_report):
                success_count += 1

        print(f"Daily Briefing dispatched to {success_count}/{len(self.subscribers)} subscribers.")
        return {"sent": success_count, "total": len(self.subscribers)}

    def handle_command(self, chat_id: str | int, text: str):
        """Processes incoming bot commands."""
        parts = text.strip().split()
        if not parts:
            return

        cmd = parts[0].lower().replace("@", " ").split()[0]
        args = parts[1:]

        if cmd in ["/start", "/help"]:
            welcome = (
                "🤖 *Welcome to Antigravity Global & Indian Market Agent!*\n\n"
                "Your daily AI-powered market copilot for Stocks, Global Macro, and **Index Options Trading**.\n\n"
                "📌 *Available Commands:*\n"
                "• `/options` — Indian Index Options Overview (Nifty, Bank Nifty, Fin Nifty, Sensex) + VIX & TradingView charts\n"
                "• `/options <INDEX>` — Deep strike price ladder (ATM/ITM/OTM) & real-time Entry/Exit signals (e.g. `/options NIFTY` or `/options BANKNIFTY`)\n"
                "• `/fnonews` — Latest Options & Derivatives (F&O) market news\n"
                "• `/trade` — Today's top Intraday & Swing stock picks (NSE) with TradingView links\n"
                "• `/stock <SYMBOL>` — Deep AI technical dossier (e.g. `/stock RELIANCE` or `/stock TRENT`)\n"
                "• `/market` — Instant Global & Indian market snapshot\n"
                "• `/news` — Top global & Dalal Street financial headlines\n"
                "• `/briefing` — Complete AI Pre-Market Morning Intelligence Memo\n"
                "• `/subscribe` — Receive daily morning briefing automatically at 08:30 AM IST\n"
                "• `/unsubscribe` — Stop automated notifications\n"
                "• `/status` — Bot status & subscriber count\n\n"
                "💡 _Tip: Try sending `/options NIFTY` or `/options BANKNIFTY` right now!_"
            )
            self.send_message(chat_id, welcome)

        elif cmd in ["/options", "/fno"]:
            if args:
                index_name = args[0].upper()
                self.send_message(chat_id, f"⚡ Calculating strike ladder & option signals for *{index_name}*...")
                res = self.options_engine.analyze_index_options(index_name)
                msg = self.options_engine.format_index_options_text(res)
                self.send_message(chat_id, msg)
            else:
                self.send_message(chat_id, "⏳ Fetching Indian Index Options pulse & India VIX...")
                overview = self.options_engine.get_all_indices_options_overview()
                msg = self.options_engine.format_options_overview_text(overview)
                self.send_message(chat_id, msg)

        elif cmd in ["/fnonews", "/optionsnews"]:
            self.send_message(chat_id, "📰 Scanning latest F&O and Derivatives market news...")
            fno_news = self.options_engine.get_options_news(limit=5)
            msg = self.options_engine.format_fno_news_text(fno_news)
            self.send_message(chat_id, msg)

        elif cmd == "/market":
            self.send_message(chat_id, "⏳ Fetching live global market data...")
            snap = self.news_engine.get_global_market_snapshot()
            msg = self.news_engine.format_market_snapshot_text(snap)
            self.send_message(chat_id, msg)

        elif cmd == "/news":
            self.send_message(chat_id, "⏳ Scanning latest financial news...")
            news = self.news_engine.get_latest_news()
            msg = self.news_engine.format_news_text(news, max_items=4)
            self.send_message(chat_id, msg)

        elif cmd == "/trade":
            self.send_message(chat_id, "🔍 Scanning Indian stocks for Intraday & Swing breakout setups...")
            ideas = self.stock_scanner.scan_universe()
            msg = self.stock_scanner.format_trade_ideas_text(ideas)
            self.send_message(chat_id, msg)

        elif cmd == "/stock":
            if not args:
                self.send_message(chat_id, "⚠️ Please provide a stock ticker. Example: `/stock RELIANCE` or `/stock TRENT`")
                return
            ticker = args[0].upper()
            self.send_message(chat_id, f"⏳ Analyzing technical indicators & levels for *{ticker}*...")
            analysis = self.stock_scanner.analyze_single_stock(ticker)
            msg = self.stock_scanner.format_single_stock_text(analysis)
            self.send_message(chat_id, msg)

        elif cmd in ["/briefing", "/analysis"]:
            self.send_message(chat_id, "🧠 Synthesizing AI Dalal Street & Global Pre-Market Briefing...")
            snap = self.news_engine.get_global_market_snapshot()
            news = self.news_engine.get_latest_news()
            ideas = self.stock_scanner.scan_universe()
            briefing = self.analyst.generate_premarket_briefing(snap, news, ideas)
            self.send_message(chat_id, briefing)

        elif cmd == "/subscribe":
            self.subscribers = load_subscribers()
            self.subscribers.add(str(chat_id))
            save_subscribers(self.subscribers)
            self.send_message(
                chat_id,
                "✅ *Subscribed Successfully!*\n\n"
                "You will receive the complete **Pre-Market Briefing, Trade Ideas & Options Setup** "
                "every trading day at **08:30 AM IST** before the Indian market opens."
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
                f"⚡ *Features Enabled:* Global Macro, NSE Stock Scanner, Options Trading Engine\n"
                f"🧠 *AI Engine:* {'Gemini' if self.analyst.client_gemini else ('OpenAI' if self.analyst.client_openai else 'Quantitative Rule-Based Engine')}"
            )
            self.send_message(chat_id, msg)

        else:
            self.send_message(chat_id, "❓ Unknown command. Send `/help` to see the list of commands.")

    def run_polling(self):
        """Runs the Telegram bot in long-polling mode."""
        if not self.is_configured():
            print("⚠️ TELEGRAM_BOT_TOKEN is not configured in .env.")
            return

        print("🤖 Starting Telegram Market Bot polling...")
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
                        msg = update.get("message")
                        if msg and "text" in msg:
                            chat_id = msg["chat"]["id"]
                            text = msg["text"]
                            print(f"[Telegram In] Chat {chat_id}: {text}")
                            self.handle_command(chat_id, text)
            except Exception as e:
                print(f"Polling loop error: {e}")
                time.sleep(3)
