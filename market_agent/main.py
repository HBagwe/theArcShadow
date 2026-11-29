"""
Main CLI & Master Orchestrator for Global & Indian Market Agent.
"""
import os
import sys
import argparse
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from market_agent.market_news import MarketNewsEngine
from market_agent.stock_scanner import StockScanner
from market_agent.ai_analyst import AIMarketAnalyst
from market_agent.telegram_bot import TelegramMarketBot
from market_agent.whatsapp_notifier import WhatsAppNotifier
from market_agent.scheduler import MarketScheduler
from market_agent.options_engine import OptionsTradingEngine


class CloudHealthCheckHandler(BaseHTTPRequestHandler):
    """Responds to cloud ping & health checks (Render, Railway, Koyeb, Fly.io)."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status": "ok", "agent": "market_agent", "version": "1.1.0"}')

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        # Silence routine health check log noise
        pass


def start_health_check_server(port: int):
    """Starts the HTTP health check server on a background daemon thread."""
    try:
        server = HTTPServer(("0.0.0.0", port), CloudHealthCheckHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(f"🌐 Cloud Health Check server listening on port {port}")
    except Exception as e:
        print(f"Warning: Could not start health check server on port {port}: {e}")


def run_full_report():
    """Generates and prints the complete daily Dalal Street, Options & Global report."""
    print("=" * 60)
    print("🚀 GENERATING DAILY GLOBAL, INDIAN MARKET & OPTIONS REPORT")
    print("=" * 60)

    news_eng = MarketNewsEngine()
    scanner = StockScanner()
    analyst = AIMarketAnalyst()
    options_eng = OptionsTradingEngine()

    print("\n[1/4] Fetching Global Market Snapshot & Commodities...")
    snap = news_eng.get_global_market_snapshot()

    print("[2/4] Fetching Financial News & Corporate Triggers...")
    news = news_eng.get_latest_news()

    print("[3/4] Running Quantitative Technical Scanner on Indian Equities...")
    ideas = scanner.scan_universe()

    print("[4/4] Calculating Indian Index Options & Volatility Pulse...")
    opt_overview = options_eng.get_all_indices_options_overview()

    print("\n" + "=" * 60)
    briefing = analyst.generate_premarket_briefing(snap, news, ideas)
    print(briefing)

    print("\n" + "-" * 60)
    trade_text = scanner.format_trade_ideas_text(ideas)
    print(trade_text)

    print("\n" + "-" * 60)
    options_text = options_eng.format_options_overview_text(opt_overview)
    print(options_text)
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Global & Indian Stock Market AI Agent (Dalal Street Copilot)"
    )
    parser.add_argument(
        "--report", "--briefing",
        action="store_true",
        help="Generate and display full Daily Pre-Market Briefing, Trade Ideas & Options Setup"
    )
    parser.add_argument(
        "--broadcast",
        action="store_true",
        help="Broadcast daily morning briefing to all subscribed Telegram chats"
    )
    parser.add_argument(
        "--options",
        action="store_true",
        help="Display Indian Index Options Pulse (Nifty, Bank Nifty, Fin Nifty, Sensex) + VIX"
    )
    parser.add_argument(
        "--options-index",
        type=str,
        help="Display strike ladder & real-time entry/exit signals for an index (e.g. NIFTY or BANKNIFTY)"
    )
    parser.add_argument(
        "--fnonews",
        action="store_true",
        help="Display latest F&O / Derivatives market news"
    )
    parser.add_argument(
        "--market",
        action="store_true",
        help="Display Global Markets Snapshot (Wall St, Asia, Europe, Commodities)"
    )
    parser.add_argument(
        "--news",
        action="store_true",
        help="Display latest Financial News Headlines"
    )
    parser.add_argument(
        "--trade",
        action="store_true",
        help="Scan and display today's Top Intraday & Swing Trade Picks (NSE)"
    )
    parser.add_argument(
        "--stock",
        type=str,
        help="Analyze a single Indian stock (e.g. --stock RELIANCE or --stock TRENT)"
    )
    parser.add_argument(
        "--bot",
        action="store_true",
        help="Launch Telegram Bot polling mode with automated daily morning scheduler"
    )
    parser.add_argument(
        "--whatsapp",
        action="store_true",
        help="Send / Simulate daily market briefing over WhatsApp"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run comprehensive health check on all components"
    )

    args = parser.parse_args()

    # Default action if no arguments provided
    if len(sys.argv) == 1 or args.report:
        run_full_report()
        return

    if args.broadcast:
        bot = TelegramMarketBot()
        print("📢 Triggering manual broadcast to all Telegram subscribers...")
        res = bot.broadcast_daily_briefing()
        print(f"Broadcast complete: {res}")

    elif args.options:
        opt = OptionsTradingEngine()
        overview = opt.get_all_indices_options_overview()
        print(opt.format_options_overview_text(overview))

    elif args.options_index:
        opt = OptionsTradingEngine()
        res = opt.analyze_index_options(args.options_index)
        print(opt.format_index_options_text(res))

    elif args.fnonews:
        opt = OptionsTradingEngine()
        news = opt.get_options_news()
        print(opt.format_fno_news_text(news))

    elif args.market:
        news_eng = MarketNewsEngine()
        snap = news_eng.get_global_market_snapshot()
        print(news_eng.format_market_snapshot_text(snap))

    elif args.news:
        news_eng = MarketNewsEngine()
        news = news_eng.get_latest_news()
        print(news_eng.format_news_text(news))

    elif args.trade:
        scanner = StockScanner()
        ideas = scanner.scan_universe()
        print(scanner.format_trade_ideas_text(ideas))

    elif args.stock:
        scanner = StockScanner()
        res = scanner.analyze_single_stock(args.stock)
        print(scanner.format_single_stock_text(res))

    elif args.whatsapp:
        news_eng = MarketNewsEngine()
        scanner = StockScanner()
        analyst = AIMarketAnalyst()
        snap = news_eng.get_global_market_snapshot()
        news = news_eng.get_latest_news()
        ideas = scanner.scan_universe()
        briefing = analyst.generate_premarket_briefing(snap, news, ideas)
        trade_text = scanner.format_trade_ideas_text(ideas)
        notifier = WhatsAppNotifier()
        notifier.send_message(f"{briefing}\n\n{trade_text}")

    elif args.bot:
        port = int(os.getenv("PORT", 8080))
        start_health_check_server(port)

        bot = TelegramMarketBot()
        scheduler = MarketScheduler(telegram_bot=bot)
        scheduler.start(hour=8, minute=30)
        bot.run_polling()

    elif args.test:
        print("🔍 Performing System Health Check...")
        news_eng = MarketNewsEngine()
        snap = news_eng.get_global_market_snapshot()
        print(f"✅ Global Markets fetched ({len(snap.get('US', []))} US, {len(snap.get('Asia', []))} Asia)")

        news = news_eng.get_latest_news()
        print(f"✅ News RSS parsed ({len(news.get('India', []))} India, {len(news.get('Global', []))} Global)")

        scanner = StockScanner(universe=["RELIANCE.NS", "TCS.NS", "BEL.NS"])
        ideas = scanner.scan_universe()
        print(f"✅ Stock Scanner functional ({len(ideas.get('intraday', []))} Intraday, {len(ideas.get('swing', []))} Swing)")

        options_eng = OptionsTradingEngine()
        nifty_opt = options_eng.analyze_index_options("NIFTY")
        print(f"✅ Options Engine functional (NIFTY Spot: {nifty_opt.get('spot_price')}, ATM: {nifty_opt.get('atm_strike')})")

        bot = TelegramMarketBot()
        status = bot.test_connection()
        print(f"ℹ️ Telegram Bot Status: {status}")
        print("🎉 System health check completed successfully!")


if __name__ == "__main__":
    main()
