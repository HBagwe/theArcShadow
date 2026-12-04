"""
Configuration and settings for Global & Indian Market Agent.
"""
import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# API Keys & Bot Config
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Twilio / WhatsApp Config (Optional)
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
WHATSAPP_TO = os.getenv("WHATSAPP_TO", "")

# Bot Persistence
DATA_DIR = BASE_DIR / "market_agent_data"
DATA_DIR.mkdir(exist_ok=True)
SUBSCRIBERS_FILE = DATA_DIR / "subscribers.json"

# Scheduling
DEFAULT_REPORT_TIME = os.getenv("MARKET_REPORT_TIME", "08:30")  # 08:30 AM IST (India Pre-Market)
US_REPORT_TIME = os.getenv("US_MARKET_REPORT_TIME", "19:15")   # 07:15 PM IST (US Pre-Market)
TIMEZONE = "Asia/Kolkata"

# Global Market Indices & Macro Indicators
GLOBAL_MARKETS = {
    # US Markets
    "^GSPC": {"name": "S&P 500", "region": "US", "flag": "🇺🇸"},
    "^IXIC": {"name": "Nasdaq", "region": "US", "flag": "🇺🇸"},
    "^DJI": {"name": "Dow Jones", "region": "US", "flag": "🇺🇸"},
    "^RUT": {"name": "Russell 2000", "region": "US", "flag": "🇺🇸"},
    # European Markets
    "^FTSE": {"name": "FTSE 100 (UK)", "region": "Europe", "flag": "🇬🇧"},
    "^GDAXI": {"name": "DAX (Germany)", "region": "Europe", "flag": "🇩🇪"},
    "^FCHI": {"name": "CAC 40 (France)", "region": "Europe", "flag": "🇫🇷"},
    # Asian Markets
    "^N225": {"name": "Nikkei 225", "region": "Asia", "flag": "🇯🇵"},
    "^HSI": {"name": "Hang Seng", "region": "Asia", "flag": "🇭🇰"},
    "^KS11": {"name": "KOSPI (Korea)", "region": "Asia", "flag": "🇰🇷"},
    "000001.SS": {"name": "Shanghai Comp", "region": "Asia", "flag": "🇨🇳"},
    # Indian Key Benchmarks
    "^NSEI": {"name": "Nifty 50", "region": "India", "flag": "🇮🇳"},
    "^NSEBANK": {"name": "Bank Nifty", "region": "India", "flag": "🇮🇳"},
    # Macro, Volatility, Commodities & Crypto
    "^VIX": {"name": "CBOE VIX (US)", "region": "Macro", "flag": "🌪️"},
    "DX-Y.NYB": {"name": "US Dollar (DXY)", "region": "Forex", "flag": "💵"},
    "^TNX": {"name": "US 10Y Yield", "region": "Macro", "flag": "📈"},
    "BZ=F": {"name": "Brent Crude Oil", "region": "Commodity", "flag": "🛢️"},
    "GC=F": {"name": "Gold", "region": "Commodity", "flag": "🟡"},
    "USDINR=X": {"name": "USD / INR", "region": "Forex", "flag": "💱"},
    "BTC-USD": {"name": "Bitcoin (USD)", "region": "Crypto", "flag": "₿"},
}

# US Sector ETFs for Wall Street Sector Rotation Analysis
US_SECTOR_ETFS = {
    "XLK": {"name": "Technology", "tv": "AMEX:XLK"},
    "SMH": {"name": "Semiconductors", "tv": "NASDAQ:SMH"},
    "XLF": {"name": "Financials", "tv": "AMEX:XLF"},
    "XLE": {"name": "Energy", "tv": "AMEX:XLE"},
    "XLV": {"name": "Healthcare", "tv": "AMEX:XLV"},
    "XLY": {"name": "Consumer Disc.", "tv": "AMEX:XLY"},
    "XLI": {"name": "Industrials", "tv": "AMEX:XLI"},
}

# Indian Stock Universe for Daily Technical Scanner
# High liquidity, active intraday volume & strong swing candidates
INDIAN_STOCKS_UNIVERSE = [
    # Mega Caps & Index Movers
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "BHARTIARTL.NS",
    "SBIN.NS", "INFY.NS", "LT.NS", "ITC.NS", "HINDUNILVR.NS",
    "TATASTEEL.NS", "MARUTI.NS", "SUNPHARMA.NS", "TITAN.NS",
    "BAJFINANCE.NS", "AXISBANK.NS", "KOTAKBANK.NS", "NTPC.NS", "ONGC.NS",
    "POWERGRID.NS", "ADANIENT.NS", "ADANIPORTS.NS", "COALINDIA.NS", "WIPRO.NS",
    # High Beta, Momentum & Growth Leaders
    "TRENT.NS", "BEL.NS", "HAL.NS", "DIXON.NS", "VEDL.NS",
    "BHEL.NS", "DLF.NS", "JINDALSTEL.NS", "JSWSTEEL.NS", "PERSISTENT.NS",
    "POLYCAB.NS", "TATAPOWER.NS", "FEDERALBNK.NS", "TVSMOTOR.NS",
    "CANBK.NS", "PNB.NS", "ASHOKLEY.NS", "HEROMOTOCO.NS", "EICHERMOT.NS"
]

# US Stock Universe (Wall Street NYSE / NASDAQ)
# Mega-cap Tech, AI/Semis, Financials, Healthcare, Energy & High-Beta Leaders
US_STOCKS_UNIVERSE = [
    # Magnificent 7 & Mega-Cap Tech
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA",
    # AI, Semiconductors & Cloud Leaders
    "AMD", "AVGO", "NFLX", "PLTR", "SMCI", "ARM", "CRWD", "PANW",
    "ORCL", "CRM", "ADBE", "INTC", "QCOM", "MU",
    # Financials, Payments & Blue-Chips
    "JPM", "GS", "V", "MA", "BRK-B", "COST", "WMT", "BA",
    # Healthcare & Energy
    "LLY", "UNH", "XOM", "CVX",
    # High-Momentum & Thematic
    "UBER", "COIN", "MSTR", "SPY", "QQQ"
]

# RSS News Feeds
NEWS_FEEDS = {
    "et_markets": {
        "name": "Economic Times Markets",
        "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "category": "India"
    },
    "livemint": {
        "name": "Livemint Markets",
        "url": "https://www.livemint.com/rss/markets",
        "category": "India"
    },
    "moneycontrol": {
        "name": "Moneycontrol",
        "url": "https://www.moneycontrol.com/rss/marketreports.xml",
        "category": "India"
    },
    "google_india": {
        "name": "Google News India Stocks",
        "url": "https://news.google.com/rss/search?q=Indian+stock+market+Nifty+Sensex&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "India"
    },
    "google_global": {
        "name": "Google News Global Markets",
        "url": "https://news.google.com/rss/search?q=global+markets+Wall+Street+Asian+markets+oil&hl=en-US&gl=US&ceid=US:en",
        "category": "Global"
    },
    "google_us_stocks": {
        "name": "Google News US Stocks & Wall St",
        "url": "https://news.google.com/rss/search?q=US+stock+market+Nasdaq+S%26P+500+Nvidia+Fed+earnings&hl=en-US&gl=US&ceid=US:en",
        "category": "US"
    }
}


def load_subscribers() -> set:
    """Load subscribed Telegram chat IDs."""
    if SUBSCRIBERS_FILE.exists():
        try:
            with open(SUBSCRIBERS_FILE, "r") as f:
                data = json.load(f)
                return set(data.get("subscribers", []))
        except Exception:
            return set()
    return set()


def save_subscribers(subs: set):
    """Save subscribed Telegram chat IDs."""
    try:
        with open(SUBSCRIBERS_FILE, "w") as f:
            json.dump({"subscribers": list(subs)}, f, indent=2)
    except Exception as e:
        print(f"Error saving subscribers: {e}")
