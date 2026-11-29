"""
Automated Daily Market Scheduler.
Triggers daily pre-market intelligence briefing and stock picks every weekday morning.
"""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz
from market_agent.config import TIMEZONE
from market_agent.telegram_bot import TelegramMarketBot
from market_agent.whatsapp_notifier import WhatsAppNotifier


class MarketScheduler:
    """Manages scheduled daily pre-market alerts and scans."""

    def __init__(self, telegram_bot: TelegramMarketBot = None, whatsapp_bot: WhatsAppNotifier = None):
        self.telegram_bot = telegram_bot or TelegramMarketBot()
        self.whatsapp_bot = whatsapp_bot or WhatsAppNotifier()
        self.tz = pytz.timezone(TIMEZONE)
        self.scheduler = BackgroundScheduler(timezone=self.tz)

    def trigger_morning_briefing(self):
        """Job executed at 08:30 AM IST every trading day."""
        print("\n⏰ [SCHEDULER] Triggering Automated Morning Pre-Market Briefing...")
        try:
            # Broadcast to Telegram subscribers
            self.telegram_bot.broadcast_daily_briefing()

            # If WhatsApp is configured, dispatch to WhatsApp recipient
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

    def start(self, hour: int = 8, minute: int = 30):
        """
        Starts the background scheduler for Mon-Fri at specified time (IST).
        """
        trigger = CronTrigger(
            day_of_week="mon-fri",
            hour=hour,
            minute=minute,
            timezone=self.tz
        )
        self.scheduler.add_job(
            self.trigger_morning_briefing,
            trigger=trigger,
            id="daily_morning_briefing",
            name="Daily Morning Dalal Street Briefing",
            replace_existing=True
        )
        self.scheduler.start()
        print(f"⏰ Daily Market Scheduler running (Mon-Fri at {hour:02d}:{minute:02d} {TIMEZONE})")

    def stop(self):
        """Stops the scheduler."""
        if self.scheduler.running:
            self.scheduler.shutdown()
