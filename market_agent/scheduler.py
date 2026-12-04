"""
Automated Daily Market Scheduler.
Triggers:
1. Morning 08:30 AM IST (Mon-Fri): Dalal Street Pre-Market, Options & Global Overnight Summary
2. Evening 07:15 PM IST (Mon-Fri): Wall Street US Pre-Open Briefing, Global Insights & Daily US Stock Picks
"""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz
from market_agent.config import TIMEZONE
from market_agent.telegram_bot import TelegramMarketBot
from market_agent.whatsapp_notifier import WhatsAppNotifier


class MarketScheduler:
    """Manages scheduled daily pre-market alerts for India and US/Global markets."""

    def __init__(self, telegram_bot: TelegramMarketBot = None, whatsapp_bot: WhatsAppNotifier = None):
        self.telegram_bot = telegram_bot or TelegramMarketBot()
        self.whatsapp_bot = whatsapp_bot or WhatsAppNotifier()
        self.tz = pytz.timezone(TIMEZONE)
        self.scheduler = BackgroundScheduler(timezone=self.tz)

    def trigger_morning_briefing(self):
        """Job executed at 08:30 AM IST every trading day (India Pre-Market)."""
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
        """Job executed at 07:15 PM IST every trading day (US Wall Street Pre-Open)."""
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

    def start(self, hour: int = 8, minute: int = 30, us_hour: int = 19, us_minute: int = 15):
        """
        Starts the background scheduler for Mon-Fri (India Morning & US Pre-Open IST).
        """
        india_trigger = CronTrigger(
            day_of_week="mon-fri",
            hour=hour,
            minute=minute,
            timezone=self.tz
        )
        self.scheduler.add_job(
            self.trigger_morning_briefing,
            trigger=india_trigger,
            id="daily_morning_briefing",
            name="Daily Morning Dalal Street & Global Briefing",
            replace_existing=True
        )

        us_trigger = CronTrigger(
            day_of_week="mon-fri",
            hour=us_hour,
            minute=us_minute,
            timezone=self.tz
        )
        self.scheduler.add_job(
            self.trigger_us_market_briefing,
            trigger=us_trigger,
            id="daily_us_market_briefing",
            name="Daily US Wall Street Pre-Open & Global Insights",
            replace_existing=True
        )

        self.scheduler.start()
        print(
            f"⏰ Daily Market Scheduler running (Mon-Fri): "
            f"India at {hour:02d}:{minute:02d} {TIMEZONE} | "
            f"US Pre-Open at {us_hour:02d}:{us_minute:02d} {TIMEZONE}"
        )

    def stop(self):
        """Stops the scheduler."""
        if self.scheduler.running:
            self.scheduler.shutdown()
