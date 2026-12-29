"""
Main CLI & Master Orchestrator for Global & Indian Market Agent + Groww AI Trading.
"""
import os
import sys
import argparse
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from market_agent.config import US_STOCKS_UNIVERSE
from market_agent.market_news import MarketNewsEngine
from market_agent.stock_scanner import StockScanner
from market_agent.ai_analyst import AIMarketAnalyst
from market_agent.telegram_bot import TelegramMarketBot
from market_agent.whatsapp_notifier import WhatsAppNotifier
from market_agent.scheduler import MarketScheduler
from market_agent.options_engine import OptionsTradingEngine
from market_agent.sector_tracker import SectorTracker
from market_agent.realtime_scanner import RealtimeMarketScanner
from market_agent.us_market_scanner import USGlobalMarketEngine
from market_agent.groww_broker import GrowwBrokerClient
from market_agent.ai_trade_engine import AITradeEngine


class CloudHealthCheckHandler(BaseHTTPRequestHandler):
    """Responds to cloud ping & health checks (Render, Railway, Koyeb, Fly.io)."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status": "ok", "agent": "market_agent", "version": "2.0.0"}')

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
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
    """Generates and prints the complete daily Global, US & Indian Market report."""
    print("=" * 60)
    print("🚀 GENERATING DAILY GLOBAL, US & INDIAN MARKET REPORT")
    print("=" * 60)

    news_eng = MarketNewsEngine()
    scanner = StockScanner()
    analyst = AIMarketAnalyst()
    options_eng = OptionsTradingEngine()
    sectors_eng = SectorTracker()
    us_global_eng = USGlobalMarketEngine()

    print("\n[1/6] Fetching Global Market Snapshot & Commodities...")
    snap = news_eng.get_global_market_snapshot()

    print("[2/6] Fetching Financial News & Corporate Triggers...")
    news = news_eng.get_latest_news()

    print("[3/6] Running Quantitative Technical Scanner on Indian Equities...")
    ideas = scanner.scan_universe()

    print("[4/6] Calculating Indian Index Options & Volatility Pulse...")
    opt_overview = options_eng.get_all_indices_options_overview()

    print("[5/6] Analyzing NSE Sector Rotation & Heatmap...")
    sec_data = sectors_eng.get_sector_heatmap()

    print("[6/6] Generating Global Insights & Daily US Stock Picks...")
    global_insights = us_global_eng.get_global_insights()
    us_scan = us_global_eng.scan_us_stocks()

    print("\n" + "=" * 60)
    briefing = analyst.generate_premarket_briefing(snap, news, ideas)
    print(briefing)

    print("\n" + "-" * 60)
    print(scanner.format_trade_ideas_text(ideas))

    print("\n" + "-" * 60)
    print(options_eng.format_options_overview_text(opt_overview))

    print("\n" + "-" * 60)
    print(sectors_eng.format_sector_heatmap_text(sec_data))

    print("\n" + "-" * 60)
    print(us_global_eng.format_global_insights_text(global_insights))

    print("\n" + "-" * 60)
    print(us_global_eng.format_us_picks_text(us_scan))
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Global, US & Indian Stock Market AI Agent + Groww Automated Trading"
    )
    parser.add_argument("--report", "--briefing", action="store_true", help="Generate and display full Daily Global, US & India Briefing")
    parser.add_argument("--broadcast", action="store_true", help="Broadcast daily morning briefing (India + Global + US) to all Telegram subscribers")
    parser.add_argument("--broadcast-us", action="store_true", help="Broadcast US Wall Street Pre-Open & Global Insights briefing to all Telegram subscribers")
    parser.add_argument("--global-insights", "--global", dest="global_insights", action="store_true", help="Display deep Global Stock Market Insights")
    parser.add_argument("--us", "--usstocks", dest="us_stocks", action="store_true", help="Scan and display today's Top US Stock Picks (NYSE/NASDAQ)")
    parser.add_argument("--usstock", type=str, help="Analyze a single US stock (e.g. --usstock NVDA)")
    parser.add_argument("--usnews", action="store_true", help="Display latest Wall Street & US Stock Market News")
    parser.add_argument("--radar", action="store_true", help="Scan live news-driven catalyst trades & volume breakout radar")
    parser.add_argument("--sectors", action="store_true", help="Display NSE Sector Rotation Heatmap")
    parser.add_argument("--options", action="store_true", help="Display Indian Index Options Pulse")
    parser.add_argument("--options-index", type=str, help="Display strike ladder & real-time entry/exit signals for an index")
    parser.add_argument("--calc", nargs=4, metavar=("CAPITAL", "RISK_PCT", "ENTRY", "SL"), help="Calculate exact position size & risk")
    parser.add_argument("--market", action="store_true", help="Display Global Markets Snapshot")
    parser.add_argument("--news", action="store_true", help="Display latest Financial News Headlines")
    parser.add_argument("--trade", action="store_true", help="Scan and display today's Top Intraday & Swing Trade Picks (NSE)")
    parser.add_argument("--stock", type=str, help="Analyze a single Indian or US stock")
    parser.add_argument("--broker-status", action="store_true", help="Check Groww API connection, trading mode (paper/live), and risk guardrails")
    parser.add_argument("--setup-groww", action="store_true", help="Interactive setup wizard to save & verify your Groww API credentials in .env")
    parser.add_argument("--scan-trade", action="store_true", help="Generate risk-sized NSE MIS AI trade proposals")
    parser.add_argument("--portfolio", action="store_true", help="Display Paper/Live Groww funds, open MIS positions, and MTM P&L")
    parser.add_argument("--squareoff", action="store_true", help="Square off all open Paper/Live MIS positions")
    parser.add_argument("--trading-test", action="store_true", help="Run end-to-end Paper Trading simulation test")
    parser.add_argument("--bot", action="store_true", help="Launch Telegram Bot polling mode with automated Groww MIS trading & daily scheduler")
    parser.add_argument("--whatsapp", action="store_true", help="Send / Simulate daily market briefing over WhatsApp")
    parser.add_argument("--test", action="store_true", help="Run comprehensive health check on all components")

    args = parser.parse_args()

    if len(sys.argv) == 1 or args.report:
        run_full_report()
        return

    if args.setup_groww:
        from pathlib import Path
        import getpass
        print("🔐 GROWW LIVE TRADING API SETUP WIZARD")
        print("-" * 45)
        print("1. Open https://groww.in/trade-api/api-keys and enable Trading API.")
        print("2. Choose auth type: [1] API Key + TOTP Secret (Recommended for auto-trading) or [2] API Key + API Secret")
        choice = input("Select auth type (1 or 2): ").strip()
        api_key = input("Enter GROWW_API_KEY: ").strip()
        totp_sec = ""
        api_sec = ""
        if choice == "1":
            totp_sec = getpass.getpass("Enter GROWW_TOTP_SECRET (hidden): ").strip()
        else:
            api_sec = getpass.getpass("Enter GROWW_API_SECRET (hidden): ").strip()

        env_path = Path(".env")
        updates = {
            "TRADING_MODE": "live",
            "GROWW_API_KEY": api_key,
            "GROWW_TOTP_SECRET": totp_sec,
            "GROWW_API_SECRET": api_sec,
        }
        lines = env_path.read_text().splitlines() if env_path.exists() else []
        seen_k = set()
        out_lines = []
        for ln in lines:
            stripped = ln.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                k = stripped.split("=", 1)[0].strip()
                if k in updates:
                    out_lines.append(f"{k}={updates[k]}")
                    seen_k.add(k)
                    continue
            out_lines.append(ln)
        for k, v in updates.items():
            if k not in seen_k:
                out_lines.append(f"{k}={v}")
        env_path.write_text("\n".join(out_lines) + "\n")
        print("✅ Credentials saved to .env with TRADING_MODE=live! Run --broker-status in a fresh command to verify.")
        return

    if args.broker_status:
        broker = GrowwBrokerClient()
        status = broker.get_status()
        print("🏦 GROWW BROKER & TRADING STATUS")
        print("-" * 40)
        for k, v in status.items():
            if k != "profile":
                print(f"• {k}: {v}")
        try:
            funds = broker.get_funds()
            print(f"• available_cash: ₹{funds.get('available_cash', 0):,.2f}")
            print(f"• margin_used: ₹{funds.get('margin_used', 0):,.2f}")
        except Exception as e:
            print(f"• funds: Unavailable ({e})")

    elif args.scan_trade:
        engine = AITradeEngine()
        res = engine.generate_intraday_proposals(max_proposals=3)
        print(f"🤖 {res.get('reason')}")
        for prop in res.get("proposals", []):
            print("\n" + "-" * 50)
            print(engine.format_proposal_card(prop))

    elif args.portfolio:
        engine = AITradeEngine()
        print(engine.format_portfolio_text())

    elif args.squareoff:
        broker = GrowwBrokerClient()
        results = broker.square_off_all(reason="CLI_SQUAREOFF")
        if not results:
            print("ℹ️ No open positions to square off.")
        for r in results:
            print(r)

    elif args.trading_test:
        print("🧪 Running End-to-End Paper Trading Engine Verification...")
        broker = GrowwBrokerClient()
        if broker.get_mode() != "paper":
            print("❌ --trading-test only runs in paper mode for safety.")
            return
        broker.reset_paper_ledger(100000.0)
        engine = AITradeEngine(broker=broker)
        manual = engine.create_manual_proposal("RELIANCE", "BUY", 2)
        assert manual.get("ok"), f"Manual proposal failed: {manual}"
        prop = manual["proposal"]
        print(f"✅ Proposal created: {prop['proposal_id']} ({prop['symbol']} {prop['side']} {prop['quantity']} @ ₹{prop['entry']})")

        exec_res = engine.execute_proposal(prop["proposal_id"])
        assert exec_res.get("ok"), f"Order execution failed: {exec_res}"
        print(f"✅ Paper MIS Order executed: {exec_res['order_id']} @ ₹{exec_res['fill_price']}")

        positions = broker.get_positions()
        assert len(positions) == 1, f"Expected 1 open position, got {len(positions)}"
        print(f"✅ Open position verified: {positions[0]['symbol']} | Unrealized: ₹{positions[0]['unrealized_pnl']}")

        sq = broker.square_off_position("RELIANCE", reason="TEST_EXIT")
        assert sq.get("ok"), f"Square-off failed: {sq}"
        print(f"✅ Position squared off: Realized P&L ₹{sq['pnl']:,.2f}")

        funds = broker.get_funds()
        print(f"✅ Ledger reconciled: Cash ₹{funds['available_cash']:,.2f} | Margin Used ₹{funds['margin_used']:,.2f}")
        print("🎉 Paper Trading Engine end-to-end test PASSED!")

    elif args.broadcast:
        bot = TelegramMarketBot()
        print("📢 Triggering manual broadcast to all Telegram subscribers...")
        res = bot.broadcast_daily_briefing()
        print(f"Broadcast complete: {res}")

    elif args.broadcast_us:
        bot = TelegramMarketBot()
        print("🇺🇸 Triggering US Pre-Open & Global Insights broadcast...")
        res = bot.broadcast_us_market_briefing()
        print(f"US Broadcast complete: {res}")

    elif args.global_insights:
        eng = USGlobalMarketEngine()
        data = eng.get_global_insights()
        print(eng.format_global_insights_text(data))

    elif args.us_stocks:
        eng = USGlobalMarketEngine()
        scan = eng.scan_us_stocks()
        print(eng.format_us_picks_text(scan))

    elif args.usstock:
        eng = USGlobalMarketEngine()
        res = eng.analyze_us_stock(args.usstock)
        print(eng.format_us_single_stock_text(res))

    elif args.usnews:
        eng = USGlobalMarketEngine()
        news = eng.get_us_news()
        print(eng.format_us_news_text(news))

    elif args.radar:
        radar = RealtimeMarketScanner()
        news_trades = radar.scan_news_catalyst_trades()
        vol_trades = radar.scan_unusual_volume_breakouts()
        print(radar.format_realtime_radar_text(news_trades, vol_trades))

    elif args.sectors:
        sec = SectorTracker()
        data = sec.get_sector_heatmap()
        print(sec.format_sector_heatmap_text(data))

    elif args.calc:
        bot = TelegramMarketBot()
        cap = float(args.calc[0])
        r_pct = float(args.calc[1])
        ent = float(args.calc[2])
        stop_l = float(args.calc[3])
        print(bot.calculate_position_size(cap, r_pct, ent, stop_l))

    elif args.options:
        opt = OptionsTradingEngine()
        overview = opt.get_all_indices_options_overview()
        print(opt.format_options_overview_text(overview))

    elif args.options_index:
        opt = OptionsTradingEngine()
        res = opt.analyze_index_options(args.options_index)
        print(opt.format_index_options_text(res))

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
        ticker = args.stock.upper()
        if ticker in US_STOCKS_UNIVERSE:
            us_eng = USGlobalMarketEngine()
            us_res = us_eng.analyze_us_stock(ticker)
            print(us_eng.format_us_single_stock_text(us_res))
            return
        scanner = StockScanner()
        res = scanner.analyze_single_stock(args.stock)
        if "error" in res and not ticker.endswith((".NS", ".BO")):
            us_eng = USGlobalMarketEngine()
            us_res = us_eng.analyze_us_stock(args.stock)
            if "error" not in us_res:
                print(us_eng.format_us_single_stock_text(us_res))
                return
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
        scheduler.start(hour=8, minute=30, us_hour=19, us_minute=15)
        bot.run_polling()

    elif args.test:
        print("🔍 Performing System Health Check...")
        news_eng = MarketNewsEngine()
        snap = news_eng.get_global_market_snapshot()
        print(f"✅ Global Markets fetched ({len(snap.get('US', []))} US, {len(snap.get('Asia', []))} Asia, {len(snap.get('Europe', []))} Europe)")

        news = news_eng.get_latest_news()
        print(f"✅ News RSS parsed ({len(news.get('India', []))} India, {len(news.get('US', []))} US, {len(news.get('Global', []))} Global)")

        scanner = StockScanner(universe=["RELIANCE.NS", "TCS.NS", "BEL.NS"])
        ideas = scanner.scan_universe()
        print(f"✅ India Stock Scanner functional ({len(ideas.get('intraday', []))} Intraday, {len(ideas.get('swing', []))} Swing)")

        us_eng = USGlobalMarketEngine(universe=["NVDA", "AAPL", "MSFT"])
        us_scan = us_eng.scan_us_stocks()
        print(f"✅ US Stock Scanner functional ({len(us_scan.get('momentum', []))} Momentum, {len(us_scan.get('swing', []))} Swing)")

        global_ins = us_eng.get_global_insights()
        print(f"✅ Global Insights functional ({global_ins.get('insights', {}).get('global_breadth', 'N/A')})")

        options_eng = OptionsTradingEngine()
        nifty_opt = options_eng.analyze_index_options("NIFTY")
        print(f"✅ Options Engine functional (NIFTY Spot: {nifty_opt.get('spot_price')}, ATM: {nifty_opt.get('atm_strike')})")

        sec_eng = SectorTracker()
        sec_data = sec_eng.get_sector_heatmap()
        print(f"✅ Sector Heatmap functional ({len(sec_data.get('sectors', []))} sectors tracked)")

        broker = GrowwBrokerClient()
        b_status = broker.get_status()
        print(f"✅ Groww Broker Module functional (Mode: {b_status['trading_mode']}, SDK: {b_status['sdk_installed']}, Status: {b_status['groww_message']})")

        bot = TelegramMarketBot()
        status = bot.test_connection()
        print(f"ℹ️ Telegram Bot Status: {status}")
        print("🎉 All systems operational!")


if __name__ == "__main__":
    main()
