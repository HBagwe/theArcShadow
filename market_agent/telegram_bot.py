"""
Telegram Bot for Global & Indian Market Agent + Automated Groww AI Trading.
Provides interactive inline buttons, real-time opportunity radar,
sector heatmap, options trading engine, Global Market Deep Insights,
Daily US Stock Picks (NYSE/NASDAQ), Semi-Auto 1-tap Groww execution,
Portfolio & P&L tracking, and automated daily dispatches.
"""
import time
import requests
from typing import Optional, List, Dict, Any
from market_agent.config import (
    TELEGRAM_BOT_TOKEN,
    US_STOCKS_UNIVERSE,
    load_subscribers,
    save_subscribers,
    load_trading_state,
    save_trading_state,
)
from market_agent.market_news import MarketNewsEngine
from market_agent.stock_scanner import StockScanner
from market_agent.ai_analyst import AIMarketAnalyst
from market_agent.options_engine import OptionsTradingEngine
from market_agent.sector_tracker import SectorTracker
from market_agent.realtime_scanner import RealtimeMarketScanner
from market_agent.us_market_scanner import USGlobalMarketEngine
from market_agent.groww_broker import GrowwBrokerClient
from market_agent.ai_trade_engine import AITradeEngine


class TelegramMarketBot:
    """Telegram Bot interface with Inline Keyboards, Global/US/India Scanners & Groww Trading."""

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
        self.broker = GrowwBrokerClient()
        self.trade_engine = AITradeEngine(broker=self.broker)
        self.subscribers = load_subscribers()

    def is_configured(self) -> bool:
        return bool(self.token and len(self.token) > 20)

    def test_connection(self) -> Dict[str, Any]:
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
                if reply_markup and idx == len(chunks) - 1:
                    payload["reply_markup"] = reply_markup

                res = requests.post(f"{self.base_url}/sendMessage", json=payload, timeout=15)
                data = res.json()
                if not data.get("ok"):
                    payload["parse_mode"] = ""
                    requests.post(f"{self.base_url}/sendMessage", json=payload, timeout=15)
            except Exception as e:
                print(f"Error sending Telegram message to {chat_id}: {e}")
                return False
        return True

    def answer_callback_query(self, callback_query_id: str, text: str = ""):
        try:
            payload = {"callback_query_id": callback_query_id}
            if text:
                payload["text"] = text[:180]
            requests.post(
                f"{self.base_url}/answerCallbackQuery",
                json=payload,
                timeout=5
            )
        except Exception:
            pass

    @staticmethod
    def get_main_menu_keyboard() -> Dict[str, Any]:
        return {
            "inline_keyboard": [
                [
                    {"text": "🤖 AI Trade Scan (MIS)", "callback_data": "cmd_autotrade"},
                    {"text": "💼 Portfolio & P&L", "callback_data": "cmd_portfolio"}
                ],
                [
                    {"text": "📋 Orders & Broker", "callback_data": "cmd_orders"},
                    {"text": "🛑 Kill / Resume", "callback_data": "cmd_kill_toggle"}
                ],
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

    @staticmethod
    def get_proposal_keyboard(prop: Dict[str, Any]) -> Dict[str, Any]:
        pid = prop["proposal_id"]
        side = prop["side"]
        sym = prop["symbol"]
        qty = prop["quantity"]
        return {
            "inline_keyboard": [
                [
                    {"text": f"✅ Approve {side} {qty} {sym}", "callback_data": f"approve_prop_{pid}"},
                    {"text": "❌ Skip", "callback_data": f"reject_prop_{pid}"}
                ]
            ]
        }

    @staticmethod
    def get_portfolio_keyboard(has_positions: bool = False) -> Dict[str, Any]:
        rows = []
        if has_positions:
            rows.append([{"text": "🛑 Square Off ALL Positions", "callback_data": "cmd_squareoff_all"}])
        rows.append([
            {"text": "🔄 Refresh Portfolio", "callback_data": "cmd_portfolio"},
            {"text": "🤖 Scan AI Setups", "callback_data": "cmd_autotrade"}
        ])
        return {"inline_keyboard": rows}

    def _is_trade_authorized(self, chat_id: str | int) -> tuple[bool, str]:
        state = load_trading_state()
        admin_id = str(state.get("admin_chat_id", "")).strip()
        mode = state.get("trading_mode", "paper")
        if not admin_id:
            if mode == "live":
                return False, (
                    "🔒 *Security Guardrail:* `TELEGRAM_ADMIN_CHAT_ID` is not set yet.\n"
                    "Send `/setadmin` from your personal Telegram chat first before placing LIVE orders."
                )
            return True, ""
        if str(chat_id) != admin_id:
            return False, "⛔ Unauthorized: Only the configured Admin Chat ID can execute or modify trades."
        return True, ""

    def _get_alert_recipients(self) -> List[str]:
        state = load_trading_state()
        admin_id = str(state.get("admin_chat_id", "")).strip()
        if admin_id:
            return [admin_id]
        return list(load_subscribers())

    def dispatch_trade_proposals(self, target_chat_id: Optional[str | int] = None, silent_if_empty: bool = False) -> Dict[str, Any]:
        res = self.trade_engine.generate_intraday_proposals(max_proposals=3)
        recipients = [str(target_chat_id)] if target_chat_id else self._get_alert_recipients()

        if not res.get("ok"):
            if not silent_if_empty:
                for cid in recipients:
                    self.send_message(cid, f"⚠️ *AI Trade Scan Blocked:*\n{res.get('reason')}")
            return res

        proposals = res.get("proposals", [])
        if not proposals:
            if not silent_if_empty:
                for cid in recipients:
                    self.send_message(
                        cid,
                        "🔍 *AI Trade Scan Complete:*\nNo NSE MIS setups passed all technical, R:R, and risk filters right now.",
                        reply_markup=self.get_main_menu_keyboard(),
                    )
            return res

        state = load_trading_state()
        approval_mode = state.get("approval_mode", "semi_auto")

        for prop in proposals:
            if approval_mode == "full_auto":
                exec_res = self.trade_engine.execute_proposal(prop["proposal_id"])
                msg = self._format_execution_result(prop, exec_res)
                for cid in recipients:
                    self.send_message(cid, msg, reply_markup=self.get_portfolio_keyboard(True))
            else:
                card = self.trade_engine.format_proposal_card(prop)
                kb = self.get_proposal_keyboard(prop)
                for cid in recipients:
                    self.send_message(cid, card, reply_markup=kb)

        return res

    @staticmethod
    def _format_execution_result(prop: Dict[str, Any], exec_res: Dict[str, Any]) -> str:
        if not exec_res.get("ok"):
            return f"❌ *Order Failed for {prop['symbol']}:*\n{exec_res.get('error', 'Unknown error')}"

        mode_tag = "🧪 PAPER" if exec_res.get("mode") == "paper" else "🔴 LIVE GROWW"
        lines = [
            f"✅ *ORDER EXECUTED ({mode_tag})*",
            f"📌 *{exec_res['symbol']}* — `{exec_res['side']} {exec_res['quantity']} MIS`",
            f"• *Order ID:* `{exec_res.get('order_id')}`",
            f"• *Fill Price:* ₹{float(exec_res.get('fill_price', prop['entry'])):,.2f}",
            f"• *Stop-Loss:* ₹{prop['sl']:,.2f}",
            f"• *Target 1 (Trail SL):* ₹{prop['target1']:,.2f}  |  *Target 2:* ₹{prop['target2']:,.2f}",
        ]
        if exec_res.get("sl_order_id"):
            lines.append(f"• *Protective SL-M Order ID:* `{exec_res['sl_order_id']}`")
        if exec_res.get("sl_warning"):
            lines.append(f"⚠️ _{exec_res['sl_warning']}_")
        return "\n".join(lines)

    def broadcast_daily_briefing(self) -> Dict[str, Any]:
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
        parts = text.strip().split()
        if not parts:
            return

        cmd = parts[0].lower().replace("@", " ").split()[0]
        args = parts[1:]

        if cmd.startswith("approve_prop_"):
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            pid = text.strip().replace("approve_prop_", "", 1)
            prop = self.trade_engine.get_proposal(pid)
            if not prop:
                self.send_message(chat_id, f"⚠️ Proposal `{pid}` not found or expired.")
                return
            exec_res = self.trade_engine.execute_proposal(pid)
            self.send_message(chat_id, self._format_execution_result(prop, exec_res), reply_markup=self.get_portfolio_keyboard(True))
            return

        if cmd.startswith("reject_prop_"):
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            pid = text.strip().replace("reject_prop_", "", 1)
            rej = self.trade_engine.reject_proposal(pid)
            if rej.get("ok"):
                self.send_message(chat_id, f"⏭️ Skipped proposal `{pid}` (*{rej['symbol']}*).")
            else:
                self.send_message(chat_id, f"ℹ️ {rej.get('error')}")
            return

        if cmd == "cmd_squareoff_all":
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            results = self.broker.square_off_all(reason="TELEGRAM_BUTTON")
            if not results:
                self.send_message(chat_id, "ℹ️ No open positions to square off.")
                return
            lines = ["🛑 *SQUARE OFF ALL COMPLETE:*"]
            for r in results:
                if r.get("ok"):
                    pnl = r.get("pnl")
                    pnl_str = f" | P&L: `{'+' if pnl >= 0 else ''}₹{pnl:,.2f}`" if pnl is not None else ""
                    lines.append(f"• *{r['symbol']}* closed ({r['quantity']} qty){pnl_str}")
                else:
                    lines.append(f"• ❌ {r.get('error')}")
            self.send_message(chat_id, "\n".join(lines), reply_markup=self.get_main_menu_keyboard())
            return

        if cmd == "cmd_kill_toggle":
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            state = load_trading_state()
            new_kill = not bool(state.get("kill_switch", False))
            state["kill_switch"] = new_kill
            state["kill_reason"] = "Toggled via Telegram" if new_kill else ""
            save_trading_state(state)
            msg = "🛑 *KILL SWITCH ACTIVATED!* All new orders are blocked." if new_kill else "🟢 *TRADING RESUMED!* Kill switch is now OFF."
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())
            return

        if cmd in ["/start", "/help", "cmd_menu"]:
            state = load_trading_state()
            mode_badge = "🧪 PAPER" if state.get("trading_mode") == "paper" else "🔴 LIVE GROWW"
            welcome = (
                "🤖 *Welcome to Antigravity AI Trading & Market Copilot!*\n\n"
                f"🏦 *Broker Mode:* `{mode_badge}`  |  *Execution:* `{state.get('approval_mode', 'semi_auto').upper()}`\n\n"
                "⚡ *Automated Groww Trading Commands (NSE MIS):*\n"
                "• `/autotrade` — Scan NSE & get 1-tap AI MIS trade proposals\n"
                "• `/portfolio` — View funds, open positions & live MTM P&L\n"
                "• `/orders` — View today's order book & Groww connection status\n"
                "• `/buy <SYMBOL> <QTY>` or `/sell <SYMBOL> <QTY>` — 1-tap manual MIS order\n"
                "• `/squareoff <SYMBOL|ALL>` — Exit open intraday position(s)\n"
                "• `/mode <paper|live|semi_auto|full_auto>` — Switch mode\n"
                "• `/kill` / `/resume` — Emergency trading kill switch\n"
                "• `/setadmin` — Lock trading access to your Telegram chat ID\n\n"
                "📊 *Market Intelligence Commands:*\n"
                "• `/trade`, `/options`, `/sectors`, `/radar`, `/global`, `/us`, `/stock <TICKER>`\n\n"
                "👇 *Tap any quick-action button below:*"
            )
            self.send_message(chat_id, welcome, reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/autotrade", "/scan_trade", "cmd_autotrade"]:
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            self.send_message(chat_id, "🤖 Scanning NSE equities, checking live LTP & sizing risk...")
            self.dispatch_trade_proposals(target_chat_id=chat_id, silent_if_empty=False)

        elif cmd in ["/portfolio", "/positions", "cmd_portfolio"]:
            msg = self.trade_engine.format_portfolio_text()
            positions = self.broker.get_positions()
            self.send_message(chat_id, msg, reply_markup=self.get_portfolio_keyboard(bool(positions)))

        elif cmd in ["/orders", "cmd_orders"]:
            status = self.broker.get_status()
            orders = self.broker.get_orders()
            lines = [
                "📋 *BROKER STATUS & ORDER BOOK*",
                f"• *Trading Mode:* `{status['trading_mode'].upper()}`",
                f"• *Approval Mode:* `{status['approval_mode'].upper()}`",
                f"• *Groww SDK:* `{'Installed' if status['sdk_installed'] else 'Missing'}`",
                f"• *Groww API Status:* `{status['groww_message']}`",
                f"• *Kill Switch:* `{'ACTIVE' if status['kill_switch'] else 'OFF'}`\n",
            ]
            if orders:
                lines.append(f"🧾 *Recent Orders ({len(orders)}):*")
                for o in orders[:8]:
                    sym = o.get("symbol") or o.get("trading_symbol", "?")
                    side = o.get("side") or o.get("transaction_type", "?")
                    qty = o.get("quantity", 0)
                    px = o.get("price", 0)
                    st = o.get("status") or o.get("order_status", "?")
                    lines.append(f"• `{sym}` {side} {qty} @ ₹{px} — *{st}*")
            else:
                lines.append("ℹ️ _No orders placed today._")
            self.send_message(chat_id, "\n".join(lines), reply_markup=self.get_main_menu_keyboard())

        elif cmd in ["/buy", "/sell"]:
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            if len(args) < 2:
                self.send_message(chat_id, f"⚠️ Usage: `{cmd} <SYMBOL> <QTY>`\nExample: `{cmd} RELIANCE 5`")
                return
            try:
                sym = args[0].upper()
                qty = int(args[1])
            except ValueError:
                self.send_message(chat_id, "❌ Quantity must be a whole number. Example: `/buy RELIANCE 5`")
                return
            side = "BUY" if cmd == "/buy" else "SELL"
            res = self.trade_engine.create_manual_proposal(sym, side, qty)
            if not res.get("ok"):
                self.send_message(chat_id, f"❌ {res.get('error')}")
                return
            prop = res["proposal"]
            self.send_message(
                chat_id,
                self.trade_engine.format_proposal_card(prop),
                reply_markup=self.get_proposal_keyboard(prop),
            )

        elif cmd == "/squareoff":
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            if not args or args[0].upper() == "ALL":
                results = self.broker.square_off_all(reason="MANUAL_COMMAND")
                if not results:
                    self.send_message(chat_id, "ℹ️ No open positions to square off.")
                    return
                lines = ["🛑 *SQUARE OFF ALL:*"]
                for r in results:
                    lines.append(f"• {r.get('symbol', '?')}: {'Closed' if r.get('ok') else r.get('error')}")
                self.send_message(chat_id, "\n".join(lines), reply_markup=self.get_main_menu_keyboard())
            else:
                sym = args[0].upper()
                r = self.broker.square_off_position(sym, reason="MANUAL_COMMAND")
                if r.get("ok"):
                    pnl = r.get("pnl")
                    pnl_str = f"\n• *Realized P&L:* `{'+' if pnl >= 0 else ''}₹{pnl:,.2f}`" if pnl is not None else ""
                    self.send_message(chat_id, f"✅ Squared off *{r['symbol']}* ({r['quantity']} qty){pnl_str}")
                else:
                    self.send_message(chat_id, f"❌ {r.get('error')}")

        elif cmd == "/mode":
            state = load_trading_state()
            if not args:
                self.send_message(
                    chat_id,
                    f"⚙️ *Current Trading Config:*\n"
                    f"• *Trading Mode:* `{state.get('trading_mode')}`\n"
                    f"• *Approval Mode:* `{state.get('approval_mode')}`\n\n"
                    f"Switch via:\n"
                    f"`/mode paper` | `/mode live`\n"
                    f"`/mode semi_auto` | `/mode full_auto`",
                )
                return
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            target = args[0].lower()
            if target in ("paper", "live"):
                if target == "live":
                    if not self.broker.has_groww_credentials():
                        self.send_message(chat_id, "❌ Cannot switch to `live`: Groww credentials are missing in `.env`.")
                        return
                    ok, auth_detail = self.broker.authenticate()
                    if not ok:
                        self.send_message(chat_id, f"❌ Groww authentication failed: {auth_detail}")
                        return
                state["trading_mode"] = target
                save_trading_state(state)
                self.send_message(chat_id, f"✅ Trading mode switched to `{target.upper()}`.")
            elif target in ("semi_auto", "full_auto"):
                state["approval_mode"] = target
                save_trading_state(state)
                self.send_message(chat_id, f"✅ Execution approval mode switched to `{target.upper()}`.")
            else:
                self.send_message(chat_id, "❌ Invalid mode. Use: `paper`, `live`, `semi_auto`, or `full_auto`.")

        elif cmd == "/kill":
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            state = load_trading_state()
            state["kill_switch"] = True
            state["kill_reason"] = "Manual /kill command"
            save_trading_state(state)
            self.send_message(chat_id, "🛑 *EMERGENCY KILL SWITCH ACTIVATED!* No new orders will be placed until `/resume`.")

        elif cmd == "/resume":
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            state = load_trading_state()
            state["kill_switch"] = False
            state["kill_reason"] = ""
            save_trading_state(state)
            self.send_message(chat_id, "🟢 *TRADING RESUMED!* Kill switch is OFF.")

        elif cmd == "/resetpaper":
            auth_ok, auth_msg = self._is_trade_authorized(chat_id)
            if not auth_ok:
                self.send_message(chat_id, auth_msg)
                return
            cap = float(args[0]) if args else None
            ledger = self.broker.reset_paper_ledger(capital=cap)
            self.send_message(chat_id, f"🧪 Paper trading ledger reset to ₹{ledger['starting_capital']:,.2f}.")

        elif cmd == "/setadmin":
            state = load_trading_state()
            current_admin = str(state.get("admin_chat_id", "")).strip()
            if current_admin and current_admin != str(chat_id):
                self.send_message(chat_id, "⛔ An Admin Chat ID is already locked. Update `TELEGRAM_ADMIN_CHAT_ID` in `.env` to change it.")
                return
            state["admin_chat_id"] = str(chat_id)
            save_trading_state(state)
            self.send_message(
                chat_id,
                f"🔐 *Admin Chat Locked!*\nYour Chat ID `{chat_id}` is now authorized for trade approvals & Groww execution.\n"
                f"_(Tip: also save `TELEGRAM_ADMIN_CHAT_ID={chat_id}` in `.env` for cloud deployments.)_",
                reply_markup=self.get_main_menu_keyboard(),
            )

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
            if ticker in US_STOCKS_UNIVERSE:
                self.send_message(chat_id, f"🇺🇸 Analyzing US stock *{ticker}*...")
                res = self.us_global_engine.analyze_us_stock(ticker)
                msg = self.us_global_engine.format_us_single_stock_text(res)
                self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())
                return

            self.send_message(chat_id, f"⏳ Analyzing technical indicators & levels for *{ticker}*...")
            analysis = self.stock_scanner.analyze_single_stock(ticker)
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
                "2. 🤖 **Intraday Market Hours (Mon–Fri):** AI NSE MIS Trade Proposals & SL/Target Alerts\n"
                "3. 🇺🇸 **07:15 PM IST (Mon–Fri):** Wall Street Pre-Open, Global Insights & Daily US Stock Picks",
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
            b_status = self.broker.get_status()
            msg = (
                f"🟢 *Agent Status:* Online & Active\n"
                f"🏦 *Trading Mode:* `{b_status['trading_mode'].upper()}` | *Approval:* `{b_status['approval_mode'].upper()}`\n"
                f"🔌 *Groww Broker:* `{b_status['groww_message']}`\n"
                f"🛑 *Kill Switch:* `{'ACTIVE' if b_status['kill_switch'] else 'OFF'}`\n"
                f"👥 *Total Subscribers:* {len(self.subscribers)}\n"
                f"⏰ *Schedules (Mon–Fri IST):* 08:30 Pre-Market | Intraday MIS Scan | 15:10 Square-Off | 19:15 US Pre-Open\n"
                f"🧠 *AI Engine:* {'Gemini' if self.analyst.client_gemini else ('OpenAI' if self.analyst.client_openai else 'Quantitative Rule-Based Engine')}"
            )
            self.send_message(chat_id, msg, reply_markup=self.get_main_menu_keyboard())

        else:
            self.send_message(chat_id, "❓ Unknown command. Send `/help` or use the menu below.", reply_markup=self.get_main_menu_keyboard())

    def run_polling(self):
        if not self.is_configured():
            print("⚠️ TELEGRAM_BOT_TOKEN is not configured in .env.")
            return

        print("🤖 Starting Telegram Market Bot polling (Groww AI Trading + India/US/Global Markets)...")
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

                        callback_query = update.get("callback_query")
                        if callback_query:
                            cb_id = callback_query.get("id")
                            cb_data = callback_query.get("data", "")
                            chat_id = callback_query["message"]["chat"]["id"]
                            self.answer_callback_query(cb_id)
                            print(f"[Telegram Button Tap] Chat {chat_id}: {cb_data}")
                            self.handle_command(chat_id, cb_data)
                            continue

                        msg = update.get("message")
                        if msg and "text" in msg:
                            chat_id = msg["chat"]["id"]
                            text = msg["text"]
                            print(f"[Telegram In] Chat {chat_id}: {text}")
                            self.handle_command(chat_id, text)
            except Exception as e:
                print(f"Polling loop error: {e}")
                time.sleep(3)
