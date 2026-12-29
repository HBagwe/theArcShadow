"""
Automated Daily Market & Groww AI Intraday Trading Scheduler.
Triggers (Mon-Fri, IST):
1. 08:30 AM IST: Dalal Street Pre-Market, Options & Global Overnight Summary
2. 09:20 AM - 02:45 PM IST (every N mins): AI NSE Equity MIS Trade Proposal Scan
3. 09:15 AM - 03:20 PM IST (every 1 min): Live SL / Trailing-SL / Target Position Monitor
4. 03:10 PM IST: Automated MIS Intraday Square-Off (before Groww's 3:15 PM window)
5. 07:15 PM IST: Wall Street US Pre-Open Briefing, Global Insights & Daily US Stock Picks
"""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz
from market_agent.config import (
    TIMEZONE,
    INTRADAY_SCAN_INTERVAL_MIN,
    INTRADAY_SQUARE_OFF_TIME,
    load_trading_state,
)
from market_agent.telegram_bot import TelegramMarketBot
from market_agent.whatsapp_notifier import WhatsAppNotifier


class MarketScheduler:
    """Manages scheduled daily pre-market alerts and automated intraday Groww trading loops."""

    def __init__(self, telegram_bot: TelegramMarketBot = None, whatsapp_bot: WhatsAppNotifier = None):
        self.telegram_bot = telegram_bot or TelegramMarketBot()
        self.whatsapp_bot = whatsapp_bot or WhatsAppNotifier()
        self.tz = pytz.timezone(TIMEZONE)
        self.scheduler = BackgroundScheduler(timezone=self.tz)

    def trigger_morning_briefing(self):
        print("\n⏰ [SCHEDULER] Triggering Automated Morning Pre-Market Briefing (India + Global)...")
        try:
            self.telegram_bot.broadcast_daily_briefing()

            if self.whatsapp_bot.is_configured():
                snap = self.telegram_bot.news_engine.get_global_market_snapshot()
                news = self.telegram_bot.news_engine.get_latest_news()
                ideas = self.telegram_bot.stock_scanner.scan_universe()
                briefing = self.telegram_bot.analyst.generate_premarket_briefing(snap, news, ideas)
                trade_text = self.telegram_bot.stock_scanner.format_trade_ideas_text(ideas)
                full_text = f"{briefing}\n\n{trade_text}"
                self.whatsapp_bot.send_message(full_text)

        except Exception as e:
            print(f"Error in morning briefing job: {e}")

    def trigger_us_market_briefing(self):
        print("\n⏰ [SCHEDULER] Triggering Automated US Wall Street Pre-Open & Global Insights Briefing...")
        try:
            self.telegram_bot.broadcast_us_market_briefing()

            if self.whatsapp_bot.is_configured():
                insights = self.telegram_bot.us_global_engine.get_global_insights()
                us_scan = self.telegram_bot.us_global_engine.scan_us_stocks()
                global_text = self.telegram_bot.us_global_engine.format_global_insights_text(insights)
                us_text = self.telegram_bot.us_global_engine.format_us_picks_text(us_scan)
                self.whatsapp_bot.send_message(f"{global_text}\n\n{us_text}")

        except Exception as e:
            print(f"Error in US market briefing job: {e}")

    def trigger_intraday_ai_scan(self):
        try:
            if not self.telegram_bot.trade_engine.is_nse_entry_window():
                return
            state = load_trading_state()
            if state.get("kill_switch"):
                return
            recipients = self.telegram_bot._get_alert_recipients()
            if not recipients:
                return
            print("🤖 [SCHEDULER] Running Intraday NSE MIS AI Scan...")
            self.telegram_bot.dispatch_trade_proposals(silent_if_empty=True)
        except Exception as e:
            print(f"Error in intraday AI scan job: {e}")

    def trigger_position_monitor(self):
        try:
            if not self.telegram_bot.trade_engine.is_nse_market_open():
                return
            events = self.telegram_bot.broker.monitor_positions()
            if not events:
                return
            recipients = self.telegram_bot._get_alert_recipients()
            for ev in events:
                ev_type = ev.get("event")
                sym = ev.get("symbol")
                if ev_type == "TARGET1_TRAIL_SL":
                    msg = (
                        f"🎯 *TARGET 1 HIT — TRAILING SL ACTIVATED*\n"
                        f"📌 *{sym}* reached ₹{ev['ltp']:,.2f}\n"
                        f"🛡️ Stop-Loss trailed to Breakeven: *₹{ev['new_sl']:,.2f}*"
                    )
                elif ev_type in ("SL_HIT", "TARGET2_HIT"):
                    pnl = float(ev.get("pnl", 0.0))
                    badge = "🎯 *TARGET 2 HIT (PROFIT BOOKED)*" if ev_type == "TARGET2_HIT" else "🛡️ *STOP-LOSS HIT (CAPITAL PROTECTED)*"
                    msg = (
                        f"{badge}\n"
                        f"📌 *{sym}* squared off ({ev.get('quantity')} qty @ ₹{ev.get('exit_price', 0):,.2f})\n"
                        f"💰 *Realized P&L:* `{'+' if pnl >= 0 else ''}₹{pnl:,.2f}`"
                    )
                else:
                    continue
                for cid in recipients:
                    self.telegram_bot.send_message(cid, msg)
        except Exception as e:
            print(f"Error in position monitor job: {e}")

    def trigger_eod_square_off(self):
        try:
            positions = self.telegram_bot.broker.get_positions()
            if not positions:
                return
            print("⏰ [SCHEDULER] Triggering 15:10 IST MIS End-of-Day Square-Off...")
            results = self.telegram_bot.broker.square_off_all(reason="EOD_1510_AUTO_SQUAREOFF")
            recipients = self.telegram_bot._get_alert_recipients()
            lines = ["🔔 *15:10 IST MIS AUTO SQUARE-OFF REPORT:*"]
            for r in results:
                if r.get("ok"):
                    pnl = r.get("pnl")
                    pnl_str = f" | P&L: `{'+' if pnl >= 0 else ''}₹{pnl:,.2f}`" if pnl is not None else ""
                    lines.append(f"• *{r['symbol']}* closed ({r['quantity']} qty){pnl_str}")
                else:
                    lines.append(f"• ❌ {r.get('error')}")
            msg = "\n".join(lines)
            for cid in recipients:
                self.telegram_bot.send_message(cid, msg)
        except Exception as e:
            print(f"Error in EOD square-off job: {e}")

    def start(self, hour: int = 8, minute: int = 30, us_hour: int = 19, us_minute: int = 15):
        self.scheduler.add_job(
            self.trigger_morning_briefing,
            trigger=CronTrigger(day_of_week="mon-fri", hour=hour, minute=minute, timezone=self.tz),
            id="daily_morning_briefing",
            name="Daily Morning Dalal Street & Global Briefing",
            replace_existing=True,
        )

        self.scheduler.add_job(
            self.trigger_us_market_briefing,
            trigger=CronTrigger(day_of_week="mon-fri", hour=us_hour, minute=us_minute, timezone=self.tz),
            id="daily_us_market_briefing",
            name="Daily US Wall Street Pre-Open & Global Insights",
            replace_existing=True,
        )

        scan_interval = max(5, min(60, int(INTRADAY_SCAN_INTERVAL_MIN)))
        self.scheduler.add_job(
            self.trigger_intraday_ai_scan,
            trigger=CronTrigger(
                day_of_week="mon-fri",
                hour="9-14",
                minute=f"*/{scan_interval}",
                timezone=self.tz,
            ),
            id="intraday_ai_mis_scan",
            name=f"Intraday NSE MIS AI Scan (every {scan_interval}m)",
            replace_existing=True,
        )

        self.scheduler.add_job(
            self.trigger_position_monitor,
            trigger=CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*", timezone=self.tz),
            id="intraday_position_monitor",
            name="1-Min SL / Trailing-SL / Target Position Monitor",
            replace_existing=True,
        )

        try:
            sq_hour, sq_min = [int(x) for x in INTRADAY_SQUARE_OFF_TIME.split(":")]
        except Exception:
            sq_hour, sq_min = 15, 10

        self.scheduler.add_job(
            self.trigger_eod_square_off,
            trigger=CronTrigger(day_of_week="mon-fri", hour=sq_hour, minute=sq_min, timezone=self.tz),
            id="intraday_eod_square_off",
            name="MIS End-of-Day Auto Square-Off",
            replace_existing=True,
        )

        self.scheduler.start()
        print(
            f"⏰ Scheduler running (Mon-Fri {TIMEZONE}): "
            f"India {hour:02d}:{minute:02d} | MIS Scan every {scan_interval}m | "
            f"EOD Square-Off {sq_hour:02d}:{sq_min:02d} | US Pre-Open {us_hour:02d}:{us_minute:02d}"
        )

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown()
