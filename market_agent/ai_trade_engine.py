"""
AI Automated Trade Engine & Risk Manager for Groww Broker (NSE Equity MIS).
Combines technical scanners, live LTP pricing, optional LLM conviction scoring,
strict position-sizing & daily-loss circuit breakers, and Semi-Auto / Full-Auto execution.
"""
import json
import uuid
from datetime import datetime, time as dtime
from typing import Dict, List, Any, Optional, Tuple
import pytz

from market_agent.config import (
    TIMEZONE,
    GEMINI_API_KEY,
    OPENAI_API_KEY,
    RISK_PER_TRADE_PCT,
    MAX_OPEN_POSITIONS,
    MAX_DAILY_LOSS_PCT,
    MAX_POSITION_ALLOC_PCT,
    MIS_LEVERAGE_MULTIPLIER,
    PENDING_PROPOSALS_FILE,
    load_trading_state,
    save_trading_state,
)
from market_agent.stock_scanner import StockScanner
from market_agent.realtime_scanner import RealtimeMarketScanner
from market_agent.market_news import MarketNewsEngine
from market_agent.groww_broker import GrowwBrokerClient


class AITradeEngine:
    """Risk-managed AI trade proposal generator & execution controller."""

    def __init__(self, broker: Optional[GrowwBrokerClient] = None):
        self.tz = pytz.timezone(TIMEZONE)
        self.broker = broker or GrowwBrokerClient()
        self.scanner = StockScanner()
        self.realtime_scanner = RealtimeMarketScanner()
        self.news_engine = MarketNewsEngine()

    def is_nse_market_open(self) -> bool:
        now = datetime.now(self.tz)
        if now.weekday() >= 5:
            return False
        t = now.time()
        return dtime(9, 15) <= t <= dtime(15, 25)

    def is_nse_entry_window(self) -> bool:
        now = datetime.now(self.tz)
        if now.weekday() >= 5:
            return False
        t = now.time()
        return dtime(9, 20) <= t <= dtime(14, 50)

    def _load_proposals(self) -> Dict[str, Dict[str, Any]]:
        if PENDING_PROPOSALS_FILE.exists():
            try:
                with open(PENDING_PROPOSALS_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_proposals(self, proposals: Dict[str, Dict[str, Any]]):
        if len(proposals) > 100:
            sorted_items = sorted(
                proposals.items(),
                key=lambda kv: kv[1].get("created_at", ""),
                reverse=True,
            )[:100]
            proposals = dict(sorted_items)
        with open(PENDING_PROPOSALS_FILE, "w") as f:
            json.dump(proposals, f, indent=2)

    def get_proposal(self, proposal_id: str) -> Optional[Dict[str, Any]]:
        return self._load_proposals().get(proposal_id)

    def check_daily_loss_circuit_breaker(self) -> Tuple[bool, float, float]:
        """Checks if today's realized + unrealized P&L breached MAX_DAILY_LOSS_PCT."""
        funds = self.broker.get_funds()
        positions = self.broker.get_positions()
        total_equity = float(funds.get("total_equity") or funds.get("available_cash") or 100000.0)
        realized = float(funds.get("today_realized_pnl", 0.0))
        unrealized = sum(float(p.get("unrealized_pnl", 0.0)) for p in positions)
        total_day_pnl = round(realized + unrealized, 2)
        max_loss_inr = round(total_equity * (MAX_DAILY_LOSS_PCT / 100.0), 2)

        if max_loss_inr > 0 and total_day_pnl <= -max_loss_inr:
            state = load_trading_state()
            if not state.get("kill_switch"):
                state["kill_switch"] = True
                state["kill_reason"] = f"Daily loss circuit breaker hit (P&L ₹{total_day_pnl:,.2f} <= -₹{max_loss_inr:,.2f})"
                save_trading_state(state)
            return True, total_day_pnl, max_loss_inr

        return False, total_day_pnl, max_loss_inr

    def evaluate_risk_and_size(
        self,
        symbol: str,
        side: str,
        entry: float,
        sl: float,
        target1: float,
    ) -> Tuple[bool, int, str, Dict[str, Any]]:
        """Validates risk rules and computes safe MIS share quantity."""
        state = load_trading_state()
        if state.get("trading_mode") == "live" and not self.broker.has_groww_credentials():
            return {
                "ok": False,
                "reason": "Live Groww mode is active, but GROWW_API_KEY / secret is missing in .env. Run --setup-groww or add credentials to .env.",
                "proposals": [],
            }
        if state.get("kill_switch"):
            return False, 0, f"Kill switch active ({state.get('kill_reason', 'manual')})", {}

        tripped, day_pnl, max_loss_inr = self.check_daily_loss_circuit_breaker()
        if tripped:
            return False, 0, f"Daily loss limit hit (P&L ₹{day_pnl:,.2f} / -₹{max_loss_inr:,.2f})", {}

        positions = self.broker.get_positions()
        if len(positions) >= MAX_OPEN_POSITIONS:
            return False, 0, f"Max open positions reached ({len(positions)}/{MAX_OPEN_POSITIONS})", {}

        clean_sym = self.broker._clean_nse_symbol(symbol)
        if any(p["symbol"] == clean_sym for p in positions):
            return False, 0, f"Position already open for {clean_sym}", {}

        risk_per_share = abs(entry - sl)
        if risk_per_share <= 0:
            return False, 0, "Invalid stop-loss (equal to entry)", {}

        reward_per_share = abs(target1 - entry)
        rr_val = reward_per_share / risk_per_share
        if rr_val < 1.3:
            return False, 0, f"Risk:Reward too low (1:{rr_val:.2f} < 1:1.30)", {}

        funds = self.broker.get_funds()
        available_cash = float(funds.get("available_cash", 0.0))
        total_equity = float(funds.get("total_equity") or available_cash)
        if available_cash <= 0 or total_equity <= 0:
            return False, 0, "No available capital/margin", {}

        leverage = max(1.0, float(MIS_LEVERAGE_MULTIPLIER))
        risk_budget = total_equity * (RISK_PER_TRADE_PCT / 100.0)
        qty_by_risk = int(risk_budget // risk_per_share)

        max_alloc_notional = total_equity * (MAX_POSITION_ALLOC_PCT / 100.0) * leverage
        qty_by_alloc = int(max_alloc_notional // entry)

        max_cash_notional = available_cash * leverage * 0.95
        qty_by_cash = int(max_cash_notional // entry)

        quantity = max(0, min(qty_by_risk, qty_by_alloc, qty_by_cash))
        if quantity <= 0:
            return (
                False,
                0,
                f"Risk/allocation budget too small for {clean_sym} @ ₹{entry:,.2f} (Risk/sh ₹{risk_per_share:,.2f})",
                {},
            )

        notional = round(quantity * entry, 2)
        margin_req = round(notional / leverage, 2)
        max_risk_inr = round(quantity * risk_per_share, 2)
        expected_t1_profit = round(quantity * reward_per_share, 2)

        metrics = {
            "quantity": quantity,
            "notional_inr": notional,
            "margin_req_inr": margin_req,
            "max_risk_inr": max_risk_inr,
            "expected_t1_profit": expected_t1_profit,
            "rr_ratio": round(rr_val, 2),
        }
        return True, quantity, "Approved by risk engine", metrics

    def _ai_review_candidates(self, candidates: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """Optionally uses Gemini or OpenAI to score & refine top intraday setups."""
        if not candidates or (not GEMINI_API_KEY and not OPENAI_API_KEY):
            return {}

        summary = [
            {
                "symbol": c["symbol"],
                "side": c["side"],
                "entry": c["entry"],
                "sl": c["sl"],
                "target1": c["target1"],
                "rsi": c.get("rsi"),
                "vol_surge": c.get("vol_surge"),
                "trigger": c.get("trigger"),
            }
            for c in candidates
        ]
        prompt = (
            "You are an NSE Intraday Equity Risk Manager. Review these candidate MIS setups and return ONLY a valid JSON object "
            "mapping each symbol to {\"confidence\": <int 0-100>, \"note\": \"<1 concise sentence>\"}. "
            f"Candidates: {json.dumps(summary)}"
        )

        raw_text = ""
        try:
            if GEMINI_API_KEY:
                from google import genai
                client = genai.Client(api_key=GEMINI_API_KEY)
                resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
                raw_text = resp.text or ""
            elif OPENAI_API_KEY:
                from openai import OpenAI
                client = OpenAI(api_key=OPENAI_API_KEY)
                resp = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=400,
                    temperature=0.2,
                )
                raw_text = resp.choices[0].message.content or ""

            start = raw_text.find("{")
            end = raw_text.rfind("}")
            if start != -1 and end != -1:
                parsed = json.loads(raw_text[start : end + 1])
                if isinstance(parsed, dict):
                    return parsed
        except Exception as e:
            print(f"AI conviction review skipped: {e}")
        return {}

    def generate_intraday_proposals(self, max_proposals: int = 3) -> Dict[str, Any]:
        """Scans NSE equities for high-probability MIS setups, validates risk & position size."""
        state = load_trading_state()
        if state.get("kill_switch"):
            return {
                "ok": False,
                "reason": f"Kill switch active ({state.get('kill_reason', 'manual')}). Run /resume first.",
                "proposals": [],
            }

        tripped, day_pnl, max_loss_inr = self.check_daily_loss_circuit_breaker()
        if tripped:
            return {
                "ok": False,
                "reason": f"Daily loss circuit breaker triggered (P&L ₹{day_pnl:,.2f} <= -₹{max_loss_inr:,.2f}).",
                "proposals": [],
            }

        scan = self.scanner.scan_universe()
        raw_intraday = scan.get("intraday", [])

        try:
            vol_breakouts = self.realtime_scanner.scan_unusual_volume_breakouts()
        except Exception:
            vol_breakouts = []

        seen = set()
        candidates: List[Dict[str, Any]] = []

        for item in raw_intraday:
            sym = self.broker._clean_nse_symbol(item["symbol"])
            if sym in seen:
                continue
            seen.add(sym)
            side = "BUY" if item.get("direction", "LONG") == "LONG" else "SELL"
            candidates.append(
                {
                    "symbol": sym,
                    "side": side,
                    "entry": float(item["entry"]),
                    "sl": float(item["sl"]),
                    "target1": float(item["target1"]),
                    "target2": float(item["target2"]),
                    "rsi": item.get("rsi", 55),
                    "vol_surge": item.get("vol_surge", "1.0x"),
                    "trigger": item.get("trigger", "Intraday momentum breakout"),
                    "quant_score": float(item.get("score", 65)),
                }
            )

        for vb in vol_breakouts:
            sym = self.broker._clean_nse_symbol(vb.get("symbol", ""))
            if not sym or sym in seen:
                continue
            seen.add(sym)
            entry = float(vb.get("entry") or vb.get("price") or 0)
            sl = float(vb.get("sl") or 0)
            t1 = float(vb.get("target1") or 0)
            t2 = float(vb.get("target2") or 0)
            if entry > 0 and sl > 0 and t1 > 0:
                candidates.append(
                    {
                        "symbol": sym,
                        "side": "BUY",
                        "entry": entry,
                        "sl": sl,
                        "target1": t1,
                        "target2": t2 or round(entry + 2.5 * (entry - sl), 2),
                        "rsi": vb.get("rsi", 60),
                        "vol_surge": f"{vb.get('vol_ratio', 1.5)}x Avg",
                        "trigger": f"Institutional volume surge ({vb.get('vol_ratio', 1.5)}x) near multi-month high",
                        "quant_score": 70.0,
                    }
                )

        if not candidates:
            return {"ok": True, "reason": "No qualifying NSE intraday setups right now.", "proposals": []}

        enriched_candidates = []
        for c in candidates[:6]:
            ltp = self.broker.get_ltp(c["symbol"])
            if ltp and ltp > 0:
                orig_entry = c["entry"]
                risk_dist = abs(orig_entry - c["sl"])
                if risk_dist <= 0:
                    risk_dist = round(ltp * 0.01, 2)
                c["ltp"] = ltp
                c["entry"] = round(ltp, 2)
                if c["side"] == "BUY":
                    c["sl"] = round(ltp - risk_dist, 2)
                    c["target1"] = round(ltp + 1.5 * risk_dist, 2)
                    c["target2"] = round(ltp + 2.5 * risk_dist, 2)
                else:
                    c["sl"] = round(ltp + risk_dist, 2)
                    c["target1"] = round(ltp - 1.5 * risk_dist, 2)
                    c["target2"] = round(ltp - 2.5 * risk_dist, 2)
            else:
                c["ltp"] = c["entry"]
            enriched_candidates.append(c)

        ai_notes = self._ai_review_candidates(enriched_candidates)
        all_proposals = self._load_proposals()
        created_proposals = []

        for c in enriched_candidates:
            if len(created_proposals) >= max_proposals:
                break

            ok, qty, risk_msg, metrics = self.evaluate_risk_and_size(
                symbol=c["symbol"],
                side=c["side"],
                entry=c["entry"],
                sl=c["sl"],
                target1=c["target1"],
            )
            if not ok:
                continue

            ai_info = ai_notes.get(c["symbol"], {})
            confidence = int(ai_info.get("confidence", min(95, max(62, int(c["quant_score"])))))
            ai_note = ai_info.get("note") or c["trigger"]

            prop_id = f"P{uuid.uuid4().hex[:7].upper()}"
            proposal = {
                "proposal_id": prop_id,
                "status": "PENDING",
                "created_at": datetime.now(self.tz).isoformat(),
                "mode": self.broker.get_mode(),
                "symbol": c["symbol"],
                "side": c["side"],
                "product": "MIS",
                "quantity": qty,
                "entry": c["entry"],
                "ltp": c["ltp"],
                "sl": c["sl"],
                "target1": c["target1"],
                "target2": c["target2"],
                "rr": f"1:{metrics['rr_ratio']}",
                "margin_req_inr": metrics["margin_req_inr"],
                "max_risk_inr": metrics["max_risk_inr"],
                "expected_t1_profit": metrics["expected_t1_profit"],
                "rsi": c["rsi"],
                "vol_surge": c["vol_surge"],
                "ai_confidence": confidence,
                "rationale": ai_note,
                "tv_url": f"https://www.tradingview.com/chart/?symbol=NSE%3A{c['symbol']}",
            }
            all_proposals[prop_id] = proposal
            created_proposals.append(proposal)

        self._save_proposals(all_proposals)
        return {
            "ok": True,
            "reason": f"Generated {len(created_proposals)} risk-checked MIS proposals.",
            "proposals": created_proposals,
        }

    def create_manual_proposal(self, symbol: str, side: str, quantity: int) -> Dict[str, Any]:
        """Builds a 1-tap confirmation proposal for manual /buy or /sell commands."""
        sym = self.broker._clean_nse_symbol(symbol)
        side_up = side.strip().upper()
        ltp = self.broker.get_ltp(sym)
        if not ltp or ltp <= 0:
            return {"ok": False, "error": f"Could not fetch live price for {sym}"}

        risk_dist = round(ltp * 0.01, 2)
        if side_up == "BUY":
            sl = round(ltp - risk_dist, 2)
            t1 = round(ltp + 1.5 * risk_dist, 2)
            t2 = round(ltp + 2.5 * risk_dist, 2)
        else:
            sl = round(ltp + risk_dist, 2)
            t1 = round(ltp - 1.5 * risk_dist, 2)
            t2 = round(ltp - 2.5 * risk_dist, 2)

        prop_id = f"M{uuid.uuid4().hex[:7].upper()}"
        leverage = max(1.0, float(MIS_LEVERAGE_MULTIPLIER))
        proposal = {
            "proposal_id": prop_id,
            "status": "PENDING",
            "created_at": datetime.now(self.tz).isoformat(),
            "mode": self.broker.get_mode(),
            "symbol": sym,
            "side": side_up,
            "product": "MIS",
            "quantity": int(quantity),
            "entry": round(ltp, 2),
            "ltp": round(ltp, 2),
            "sl": sl,
            "target1": t1,
            "target2": t2,
            "rr": "1:1.5",
            "margin_req_inr": round((ltp * quantity) / leverage, 2),
            "max_risk_inr": round(risk_dist * quantity, 2),
            "expected_t1_profit": round(1.5 * risk_dist * quantity, 2),
            "ai_confidence": 100,
            "rationale": "Manual trader order with 1% protective SL & 1:1.5 / 1:2.5 targets",
            "tv_url": f"https://www.tradingview.com/chart/?symbol=NSE%3A{sym}",
        }
        all_proposals = self._load_proposals()
        all_proposals[prop_id] = proposal
        self._save_proposals(all_proposals)
        return {"ok": True, "proposal": proposal}

    def execute_proposal(self, proposal_id: str) -> Dict[str, Any]:
        """Executes an approved proposal via GrowwBrokerClient (Paper or Live)."""
        all_proposals = self._load_proposals()
        prop = all_proposals.get(proposal_id)
        if not prop:
            return {"ok": False, "error": f"Proposal `{proposal_id}` not found or expired."}

        if prop.get("status") != "PENDING":
            return {"ok": False, "error": f"Proposal `{proposal_id}` is already `{prop.get('status')}`."}

        state = load_trading_state()
        if state.get("kill_switch"):
            return {"ok": False, "error": f"Kill switch active ({state.get('kill_reason', 'manual')})."}

        tripped, day_pnl, _ = self.check_daily_loss_circuit_breaker()
        if tripped:
            return {"ok": False, "error": f"Daily loss circuit breaker triggered (P&L ₹{day_pnl:,.2f})."}

        res = self.broker.place_intraday_order(
            symbol=prop["symbol"],
            side=prop["side"],
            quantity=int(prop["quantity"]),
            order_type="MARKET",
            price=prop["entry"],
            stop_loss=prop["sl"],
            target1=prop["target1"],
            target2=prop["target2"],
            rationale=prop.get("rationale", ""),
        )

        if res.get("ok"):
            prop["status"] = "EXECUTED"
            prop["executed_at"] = datetime.now(self.tz).isoformat()
            prop["order_id"] = res.get("order_id")
            prop["fill_price"] = res.get("fill_price")
            all_proposals[proposal_id] = prop
            self._save_proposals(all_proposals)
        return res

    def reject_proposal(self, proposal_id: str) -> Dict[str, Any]:
        all_proposals = self._load_proposals()
        prop = all_proposals.get(proposal_id)
        if not prop:
            return {"ok": False, "error": f"Proposal `{proposal_id}` not found."}
        if prop.get("status") != "PENDING":
            return {"ok": False, "error": f"Proposal `{proposal_id}` is already `{prop.get('status')}`."}
        prop["status"] = "REJECTED"
        prop["rejected_at"] = datetime.now(self.tz).isoformat()
        all_proposals[proposal_id] = prop
        self._save_proposals(all_proposals)
        return {"ok": True, "symbol": prop["symbol"], "proposal_id": proposal_id}

    @staticmethod
    def format_proposal_card(prop: Dict[str, Any]) -> str:
        mode_badge = "🧪 PAPER" if prop.get("mode") == "paper" else "🔴 LIVE GROWW"
        side_emoji = "🟢 BUY" if prop["side"] == "BUY" else "🔴 SELL"
        lines = [
            f"🤖 *AI TRADE PROPOSAL ({mode_badge})*",
            f"🆔 `{prop['proposal_id']}`  |  Confidence: *{prop.get('ai_confidence', 75)}/100*\n",
            f"📌 *{prop['symbol']}* — {side_emoji} ({prop.get('product', 'MIS')})",
            f"• *Quantity:* `{prop['quantity']} shares`",
            f"• *Live Price / Entry:* ₹{prop['entry']:,.2f}",
            f"• *Stop-Loss (SL):* ₹{prop['sl']:,.2f}",
            f"• *Target 1 (Trail SL):* ₹{prop['target1']:,.2f}",
            f"• *Target 2 (Full Exit):* ₹{prop['target2']:,.2f}  |  *R:R:* `{prop['rr']}`\n",
            f"💼 *Margin Required:* ₹{prop['margin_req_inr']:,.2f}",
            f"🛡️ *Max Risk:* -₹{prop['max_risk_inr']:,.2f}  |  *Est. T1 Profit:* +₹{prop['expected_t1_profit']:,.2f}",
            f"💡 *AI Rationale:* _{prop.get('rationale', '')}_",
            f"📈 [Open TradingView Chart ↗]({prop.get('tv_url', '')})",
        ]
        return "\n".join(lines)

    def format_portfolio_text(self) -> str:
        try:
            funds = self.broker.get_funds()
            positions = self.broker.get_positions()
        except Exception as e:
            return (
                "⚠️ *LIVE GROWW PORTFOLIO UNAVAILABLE*\n"
                f"Reason: `{e}`\n\n"
                "Add `GROWW_API_KEY` + `GROWW_TOTP_SECRET` (or `GROWW_API_SECRET`) in `.env` or run `--setup-groww`."
            )
        state = load_trading_state()
        mode_label = "🧪 PAPER TRADING" if funds.get("mode") == "paper" else "🔴 LIVE GROWW"
        kill_str = "🛑 ACTIVE (Orders Blocked)" if state.get("kill_switch") else "🟢 OFF (Ready)"

        unrealized_total = sum(float(p.get("unrealized_pnl", 0.0)) for p in positions)
        realized_today = float(funds.get("today_realized_pnl", 0.0))
        net_day_pnl = round(realized_today + unrealized_total, 2)

        lines = [
            f"💼 *TRADING PORTFOLIO & P&L ({mode_label})*",
            f"⚙️ *Approval:* `{state.get('approval_mode', 'semi_auto').upper()}`  |  *Kill Switch:* `{kill_str}`\n",
            f"💰 *Available Cash:* ₹{funds.get('available_cash', 0.0):,.2f}",
            f"🔒 *Margin Used:* ₹{funds.get('margin_used', 0.0):,.2f}",
            f"📊 *Today's Realized P&L:* `{'+' if realized_today >= 0 else ''}₹{realized_today:,.2f}`",
            f"📈 *Open Unrealized MTM:* `{'+' if unrealized_total >= 0 else ''}₹{unrealized_total:,.2f}`",
            f"🏆 *Net Day P&L:* *{'+' if net_day_pnl >= 0 else ''}₹{net_day_pnl:,.2f}*\n",
        ]

        if positions:
            lines.append(f"📌 *OPEN POSITIONS ({len(positions)}):*")
            for p in positions:
                pnl = float(p.get("unrealized_pnl", 0.0))
                pnl_emoji = "🟢" if pnl >= 0 else "🔴"
                sl_str = f"₹{p['sl']:,.2f}" if p.get("sl") else "N/A"
                t1_str = f"₹{p['target1']:,.2f}" if p.get("target1") else "N/A"
                t2_str = f"₹{p['target2']:,.2f}" if p.get("target2") else "N/A"
                trail_tag = " _(Trailing SL)_" if p.get("trailing_active") else ""
                lines.append(
                    f"• *{p['symbol']}* (`{p['side']} {p['quantity']}` @ ₹{p['avg_price']:,.2f}) "
                    f"➔ LTP ₹{p['ltp']:,.2f} | {pnl_emoji} `{'+' if pnl >= 0 else ''}₹{pnl:,.2f}`\n"
                    f"  SL: `{sl_str}`{trail_tag} | T1: `{t1_str}` | T2: `{t2_str}`"
                )
        else:
            lines.append("ℹ️ _No open intraday positions right now._")

        return "\n".join(lines)
