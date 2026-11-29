"""
AI Market Analyst Engine.
Synthesizes global market pulse, economic news, and technical scans into
high-conviction daily market memos and trade action plans.
Supports Google Gemini, OpenAI, and a built-in quantitative rule-based synthesizer.
"""
import os
from typing import Dict, Any, List
from market_agent.config import GEMINI_API_KEY, OPENAI_API_KEY


class AIMarketAnalyst:
    """Intelligent AI agent for Dalal Street and Global Market analysis."""

    def __init__(self, gemini_key: str = None, openai_key: str = None):
        self.gemini_key = gemini_key or GEMINI_API_KEY
        self.openai_key = openai_key or OPENAI_API_KEY

        self.client_gemini = None
        self.client_openai = None

        if self.gemini_key:
            try:
                from google import genai
                self.client_gemini = genai.Client(api_key=self.gemini_key)
            except Exception as e:
                print(f"Warning: Could not initialize Gemini: {e}")

        if not self.client_gemini and self.openai_key:
            try:
                from openai import OpenAI
                self.client_openai = OpenAI(api_key=self.openai_key)
            except Exception as e:
                print(f"Warning: Could not initialize OpenAI: {e}")

    def generate_premarket_briefing(
        self,
        snapshot: Dict[str, Any],
        news: Dict[str, List[Dict[str, str]]],
        trade_ideas: Dict[str, List[Dict[str, Any]]]
    ) -> str:
        """
        Produces a complete daily morning pre-market briefing combining
        global macro data, news triggers, and top Indian trade setups.
        """
        # If an LLM client is available, generate via LLM
        if self.client_gemini or self.client_openai:
            try:
                prompt = self._build_analyst_prompt(snapshot, news, trade_ideas)
                if self.client_gemini:
                    response = self.client_gemini.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=prompt
                    )
                    return response.text
                elif self.client_openai:
                    response = self.client_openai.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[
                            {"role": "system", "content": "You are a veteran Chief Market Strategist and quantitative trader specializing in Indian Equities (NSE/BSE) and Global Macro."},
                            {"role": "user", "content": prompt}
                        ],
                        max_tokens=1500,
                        temperature=0.3
                    )
                    return response.choices[0].message.content
            except Exception as e:
                print(f"LLM generation failed: {e}. Falling back to Rule-Based Synthesizer.")

        # Fallback to Built-in Quantitative Synthesizer
        return self._generate_rule_based_briefing(snapshot, news, trade_ideas)

    def _build_analyst_prompt(
        self,
        snapshot: Dict[str, Any],
        news: Dict[str, List[Dict[str, str]]],
        trade_ideas: Dict[str, List[Dict[str, Any]]]
    ) -> str:
        """Constructs an executive prompt for the LLM."""
        return f"""
Act as a seasoned Dalal Street Chief Market Strategist and hedge fund risk manager.
Synthesize the following live data into an actionable, professional daily Pre-Market Briefing and Trading Memo for an Indian market trader.

[DATA PROVIDED]
1. GLOBAL SENTIMENT & MARKETS:
Sentiment: {snapshot.get('overall_sentiment')}
US Markets: {snapshot.get('US')}
Asia Markets: {snapshot.get('Asia')}
Europe Markets: {snapshot.get('Europe')}
Indian Benchmarks: {snapshot.get('India')}
Commodities/Forex: {snapshot.get('Commodities_Forex')}

2. TOP FINANCIAL HEADLINES:
India News: {[n['title'] for n in news.get('India', [])[:4]]}
Corporate Triggers: {[n['title'] for n in news.get('Corporate', [])[:4]]}
Global Buzz: {[n['title'] for n in news.get('Global', [])[:4]]}

3. HIGH-PROBABILITY TECHNICAL SCANNER PICKS (NSE):
Intraday Setups: {trade_ideas.get('intraday', [])[:2]}
Swing Setups: {trade_ideas.get('swing', [])[:2]}

[REQUIRED OUTPUT FORMAT]
Format your response cleanly in Telegram Markdown style (use emojis, bullet points, bold headers).
Keep it under 3500 characters so it fits in a single Telegram dispatch.
Structure:
1. 🌅 **PRE-MARKET GLOBAL SETUP**: Macro context, Wall Street cue, Crude & USDINR impact, expected opening tone for Nifty & Bank Nifty.
2. 🇮🇳 **KEY NIFTY & BANK NIFTY LEVELS**: Critical support & resistance zones, game plan for gap-up or gap-down.
3. 🎯 **TODAY'S TRADE ACTION PLAN**:
   - Intraday Picks with Entry, SL, Target 1 & 2, and 1-line rationale.
   - Swing Trade Idea with Entry range, Trailing SL, Horizon, and Catalyst.
4. ⚠️ **RISK WATCHLIST**: Top events, earnings, or data releases to track today.
5. 🛡️ **DISCLAIMER**: Mandatory SEBI analytical disclaimer.
"""

    def _generate_rule_based_briefing(
        self,
        snapshot: Dict[str, Any],
        news: Dict[str, List[Dict[str, str]]],
        trade_ideas: Dict[str, List[Dict[str, Any]]]
    ) -> str:
        """High-quality quantitative rule-based synthesis."""
        sentiment = snapshot.get("overall_sentiment", "Neutral")
        sentiment_clean = sentiment.split()[0]

        us_items = snapshot.get("US", [])
        sp500_chg = next((x["change_pct"] for x in us_items if "S&P" in x["name"]), 0.0)
        nasdaq_chg = next((x["change_pct"] for x in us_items if "Nasdaq" in x["name"]), 0.0)

        comm_items = snapshot.get("Commodities_Forex", [])
        crude = next((x for x in comm_items if "Crude" in x["name"]), None)
        crude_str = f"₹{crude['price']:.2f} ({crude['change_pct']:+.2f}%)" if crude else "Steady"
        usdinr = next((x for x in comm_items if "USD" in x["name"]), None)
        usdinr_str = f"{usdinr['price']:.2f}" if usdinr else "92.9"

        lines = [
            "🌅 *DAILY DALAL STREET & GLOBAL INTELLIGENCE MEMO*",
            f"📅 _{snapshot.get('timestamp')}_",
            f"🎯 *Global Macro Tone:* {sentiment}\n",
            "🌐 *1. GLOBAL MACRO DRIVERS:*",
            f"• *Wall Street Summary:* S&P 500 closed at `{sp500_chg:+.2f}%` and Nasdaq at `{nasdaq_chg:+.2f}%`.",
            f"• *Commodity & FX Pulse:* Brent Crude at `{crude_str}`; USD/INR pegged around `{usdinr_str}`.",
            "• *Opening Expectation:* Expect a gap/momentum alignment with overnight global cues. Watch first 15-minute range before initiating aggressive index bets.\n",
            "🇮🇳 *2. NIFTY 50 & BANK NIFTY OUTLOOK:*",
            "• *Nifty 50:* Major pivot support lies at recent swing low. A break above previous day high opens room for short-covering rally.",
            "• *Bank Nifty:* Heavyweights (HDFC Bank, ICICI Bank, SBI) holding key moving averages will dictate intraday trend.",
            "• *Tactical Strategy:* Buy near support with tight stops; avoid chasing gap-ups in the first 5 minutes.\n",
            "🎯 *3. HIGH-PROBABILITY TRADE IDEAS (NSE):*"
        ]

        # Intraday
        intraday = trade_ideas.get("intraday", [])
        if intraday:
            lines.append("⚡ *Top Intraday Pick:*")
            top_intra = intraday[0]
            lines.append(f"• *{top_intra['symbol']}* ({top_intra['type']})")
            lines.append(f"  Entry: ₹{top_intra['entry']:,.2f} | SL: ₹{top_intra['sl']:,.2f} | TGT: ₹{top_intra['target1']:,.2f} / ₹{top_intra['target2']:,.2f}")
            lines.append(f"  Rationale: {top_intra['trigger']}")
            lines.append("")

        # Swing
        swing = trade_ideas.get("swing", [])
        if swing:
            lines.append("🏄 *Top Swing Opportunity:*")
            top_swing = swing[0]
            lines.append(f"• *{top_swing['symbol']}* ({top_swing['type']})")
            lines.append(f"  Buy Zone: ₹{top_swing['entry']:,.2f} | SL: ₹{top_swing['sl']:,.2f} | TGT: ₹{top_swing['target1']:,.2f} / ₹{top_swing['target2']:,.2f}")
            lines.append(f"  Holding: {top_swing['holding']} | Catalyst: {top_swing['trigger']}")
            lines.append("")

        # Corporate / News triggers
        lines.append("📰 *4. KEY TRIGGERS & STOCKS IN FOCUS:*")
        corp_news = news.get("Corporate", [])[:2]
        india_news = news.get("India", [])[:2]
        for n in corp_news + india_news:
            lines.append(f"• {n['title']}")
        lines.append("")

        lines.append("🛡️ *RISK ADVISORY:* Always respect stop-loss levels. Capital preservation precedes capital growth.")
        lines.append("⚠️ _Educational memo only. Not SEBI registered investment advice._")

        return "\n".join(lines)
