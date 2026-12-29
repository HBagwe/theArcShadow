"""
Groww Broker Integration & Paper Trading Execution Engine.
Supports:
- Live execution via official `growwapi` SDK (NSE Equity MIS / CNC)
- Automated daily 6:00 AM IST token management (API Key+Secret, TOTP via pyotp, or Direct Token)
- NSE ₹0.05 tick rounding, protective SL-M / SL fallback orders, and trailing SL monitoring
- Paper Trading simulator fallback when TRADING_MODE=paper
"""
import json
import uuid
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
import pytz
import yfinance as yf

from market_agent.config import (
    TIMEZONE,
    GROWW_API_KEY,
    GROWW_API_SECRET,
    GROWW_TOTP_SECRET,
    GROWW_ACCESS_TOKEN,
    PAPER_CAPITAL,
    MIS_LEVERAGE_MULTIPLIER,
    DEFAULT_PRODUCT,
    PAPER_LEDGER_FILE,
    GROWW_TOKEN_CACHE_FILE,
    LIVE_META_FILE,
    load_trading_state,
)

try:
    from growwapi import GrowwAPI
    GROWW_SDK_AVAILABLE = True
except ImportError:
    GrowwAPI = None
    GROWW_SDK_AVAILABLE = False

try:
    import pyotp
    PYOTP_AVAILABLE = True
except ImportError:
    pyotp = None
    PYOTP_AVAILABLE = False


class GrowwBrokerClient:
    """
    Unified Broker Client for Groww Trading API + Paper Trading Simulator.
    """

    def __init__(self):
        self.tz = pytz.timezone(TIMEZONE)
        self._lock = threading.RLock()
        self._groww_client = None
        self._cached_token: Optional[str] = None
        self._ensure_paper_ledger()

    @staticmethod
    def round_tick(price: float, tick: float = 0.05) -> float:
        """Rounds price to valid NSE tick size (₹0.05)."""
        return round(round(float(price) / tick) * tick, 2)

    @staticmethod
    def get_mode() -> str:
        state = load_trading_state()
        return state.get("trading_mode", "live")

    @staticmethod
    def is_kill_switch_active() -> Tuple[bool, str]:
        state = load_trading_state()
        return bool(state.get("kill_switch", False)), state.get("kill_reason", "")

    @staticmethod
    def has_groww_credentials() -> bool:
        return bool(
            GROWW_ACCESS_TOKEN
            or (GROWW_API_KEY and GROWW_TOTP_SECRET)
            or (GROWW_API_KEY and GROWW_API_SECRET)
        )

    def _latest_6am_ist(self) -> datetime:
        """Groww API access tokens expire daily at 06:00 AM IST."""
        now = datetime.now(self.tz)
        six_am = now.replace(hour=6, minute=0, second=0, microsecond=0)
        if now < six_am:
            six_am -= timedelta(days=1)
        return six_am

    def _load_cached_token(self) -> Optional[str]:
        if not GROWW_TOKEN_CACHE_FILE.exists():
            return None
        try:
            with open(GROWW_TOKEN_CACHE_FILE, "r") as f:
                data = json.load(f)
            created_str = data.get("created_at", "")
            token = data.get("access_token", "")
            if not token or not created_str:
                return None
            created_dt = datetime.fromisoformat(created_str)
            if created_dt.tzinfo is None:
                created_dt = self.tz.localize(created_dt)
            if created_dt >= self._latest_6am_ist():
                return token
        except Exception:
            pass
        return None

    def _save_cached_token(self, token: str, method: str):
        try:
            with open(GROWW_TOKEN_CACHE_FILE, "w") as f:
                json.dump(
                    {
                        "access_token": token,
                        "method": method,
                        "created_at": datetime.now(self.tz).isoformat(),
                    },
                    f,
                    indent=2,
                )
        except Exception as e:
            print(f"Warning: Could not cache Groww token: {e}")

    def authenticate(self, force_refresh: bool = False) -> Tuple[bool, str]:
        """Authenticates with GrowwAPI and initializes `self._groww_client`."""
        if not GROWW_SDK_AVAILABLE:
            return False, "growwapi SDK is not installed. Run: pip install growwapi pyotp"

        with self._lock:
            if not force_refresh:
                if self._groww_client and self._cached_token:
                    return True, "Using active Groww session"
                cached = self._load_cached_token()
                if cached:
                    self._cached_token = cached
                    self._groww_client = GrowwAPI(cached)
                    return True, "Authenticated via cached daily Groww token"

            if GROWW_ACCESS_TOKEN:
                self._cached_token = GROWW_ACCESS_TOKEN
                self._groww_client = GrowwAPI(GROWW_ACCESS_TOKEN)
                self._save_cached_token(GROWW_ACCESS_TOKEN, "direct_token")
                return True, "Authenticated via GROWW_ACCESS_TOKEN"

            if GROWW_API_KEY and GROWW_TOTP_SECRET:
                if not PYOTP_AVAILABLE:
                    return False, "pyotp is required for TOTP auth. Run: pip install pyotp"
                try:
                    totp_code = pyotp.TOTP(GROWW_TOTP_SECRET).now()
                    token = GrowwAPI.get_access_token(api_key=GROWW_API_KEY, totp=totp_code)
                    self._cached_token = token
                    self._groww_client = GrowwAPI(token)
                    self._save_cached_token(token, "totp")
                    return True, "Authenticated with Groww via TOTP"
                except Exception as e:
                    return False, f"Groww TOTP auth failed: {e}"

            if GROWW_API_KEY and GROWW_API_SECRET:
                try:
                    token = GrowwAPI.get_access_token(api_key=GROWW_API_KEY, secret=GROWW_API_SECRET)
                    self._cached_token = token
                    self._groww_client = GrowwAPI(token)
                    self._save_cached_token(token, "api_secret")
                    return True, "Authenticated with Groww via API Key & Secret"
                except Exception as e:
                    return False, f"Groww API Key/Secret auth failed: {e}"

            return False, "Groww credentials missing in .env (set GROWW_API_KEY + GROWW_TOTP_SECRET or GROWW_API_SECRET)"

    def _get_live_client(self):
        if self._groww_client is None:
            ok, msg = self.authenticate()
            if not ok:
                raise RuntimeError(msg)
        return self._groww_client

    def get_status(self) -> Dict[str, Any]:
        """Returns comprehensive broker & trading setup diagnostics."""
        mode = self.get_mode()
        kill, kill_reason = self.is_kill_switch_active()
        state = load_trading_state()

        status = {
            "trading_mode": mode,
            "approval_mode": state.get("approval_mode", "semi_auto"),
            "kill_switch": kill,
            "kill_reason": kill_reason,
            "sdk_installed": GROWW_SDK_AVAILABLE,
            "credentials_configured": self.has_groww_credentials(),
            "groww_connected": False,
            "groww_message": "Groww credentials not configured in .env" if not self.has_groww_credentials() else "Not connected",
            "profile": {},
        }

        if self.has_groww_credentials() and GROWW_SDK_AVAILABLE:
            ok, msg = self.authenticate()
            status["groww_message"] = msg
            if ok:
                try:
                    client = self._get_live_client()
                    profile = client.get_user_profile(timeout=10)
                    status["groww_connected"] = True
                    status["profile"] = profile
                except Exception as e:
                    status["groww_connected"] = False
                    status["groww_message"] = f"Token obtained, profile check failed: {e}"

        return status

    def _today_str(self) -> str:
        return datetime.now(self.tz).strftime("%Y-%m-%d")

    def _ensure_paper_ledger(self) -> Dict[str, Any]:
        with self._lock:
            today = self._today_str()
            if PAPER_LEDGER_FILE.exists():
                try:
                    with open(PAPER_LEDGER_FILE, "r") as f:
                        ledger = json.load(f)
                    if ledger.get("trade_date") != today:
                        ledger["trade_date"] = today
                        ledger["today_realized_pnl"] = 0.0
                        ledger["orders"] = []
                        self._write_paper_ledger(ledger)
                    return ledger
                except Exception:
                    pass

            ledger = {
                "starting_capital": float(PAPER_CAPITAL),
                "cash_available": float(PAPER_CAPITAL),
                "margin_used": 0.0,
                "today_realized_pnl": 0.0,
                "total_realized_pnl": 0.0,
                "trade_date": today,
                "positions": {},
                "orders": [],
                "closed_trades": [],
            }
            self._write_paper_ledger(ledger)
            return ledger

    def _write_paper_ledger(self, ledger: Dict[str, Any]):
        with open(PAPER_LEDGER_FILE, "w") as f:
            json.dump(ledger, f, indent=2)

    def reset_paper_ledger(self, capital: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            cap = float(capital if capital is not None else PAPER_CAPITAL)
            ledger = {
                "starting_capital": cap,
                "cash_available": cap,
                "margin_used": 0.0,
                "today_realized_pnl": 0.0,
                "total_realized_pnl": 0.0,
                "trade_date": self._today_str(),
                "positions": {},
                "orders": [],
                "closed_trades": [],
            }
            self._write_paper_ledger(ledger)
            return ledger

    def _load_live_meta(self) -> Dict[str, Any]:
        if LIVE_META_FILE.exists():
            try:
                with open(LIVE_META_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_live_meta(self, meta: Dict[str, Any]):
        with open(LIVE_META_FILE, "w") as f:
            json.dump(meta, f, indent=2)

    @staticmethod
    def _clean_nse_symbol(symbol: str) -> str:
        return symbol.strip().upper().replace(".NS", "").replace(".BO", "").replace("NSE_", "").replace("NSE-", "")

    def get_ltp(self, symbol: str) -> Optional[float]:
        """Fetches latest traded price for an NSE equity symbol (e.g. 'RELIANCE')."""
        sym = self._clean_nse_symbol(symbol)

        if self.has_groww_credentials() and GROWW_SDK_AVAILABLE:
            try:
                client = self._get_live_client()
                resp = client.get_ltp(
                    exchange_trading_symbols=f"NSE_{sym}",
                    segment=GrowwAPI.SEGMENT_CASH,
                    timeout=5,
                )
                ltp = self._extract_ltp_from_response(resp, sym)
                if ltp is not None and ltp > 0:
                    return float(ltp)
            except Exception:
                pass

        try:
            tick = yf.Ticker(f"{sym}.NS")
            fi = getattr(tick, "fast_info", None)
            if fi is not None:
                last = fi.get("lastPrice") or fi.get("regularMarketPrice")
                if last and float(last) > 0:
                    return round(float(last), 2)
            hist = tick.history(period="2d", interval="1d")
            if not hist.empty:
                return round(float(hist["Close"].iloc[-1]), 2)
        except Exception:
            pass
        return None

    @staticmethod
    def _extract_ltp_from_response(resp: Any, sym: str) -> Optional[float]:
        if isinstance(resp, (int, float)):
            return float(resp)
        if not isinstance(resp, dict):
            return None
        for key in (f"NSE_{sym}", sym, "ltp", "last_price", "lastPrice"):
            if key in resp and resp[key] is not None:
                val = resp[key]
                if isinstance(val, dict):
                    for subk in ("ltp", "last_price", "lastPrice", "price"):
                        if subk in val and val[subk] is not None:
                            return float(val[subk])
                elif isinstance(val, (int, float, str)):
                    return float(val)
        if "payload" in resp and isinstance(resp["payload"], dict):
            return GrowwBrokerClient._extract_ltp_from_response(resp["payload"], sym)
        return None

    def get_funds(self) -> Dict[str, Any]:
        mode = self.get_mode()
        if mode == "live":
            client = self._get_live_client()
            raw = client.get_available_margin_details(timeout=10)
            eq = raw.get("equity_margin_details", {}) or {}
            clear_cash = float(raw.get("clear_cash", 0.0) or 0.0)
            mis_avail = float(eq.get("mis_balance_available", clear_cash) or clear_cash)
            mis_used = float(eq.get("mis_margin_used", raw.get("net_margin_used", 0.0)) or 0.0)
            net_used = float(raw.get("net_margin_used", mis_used) or 0.0)

            realized_today = 0.0
            try:
                pos_raw = client.get_positions_for_user(segment=GrowwAPI.SEGMENT_CASH, timeout=10)
                for p in pos_raw.get("positions", pos_raw if isinstance(pos_raw, list) else []):
                    realized_today += float(p.get("realised_pnl", 0.0) or 0.0)
            except Exception:
                pass

            return {
                "mode": "live",
                "available_cash": round(mis_avail, 2),
                "clear_cash": round(clear_cash, 2),
                "margin_used": round(max(0.0, net_used), 2),
                "total_equity": round(clear_cash + max(0.0, net_used), 2),
                "today_realized_pnl": round(realized_today, 2),
                "raw": raw,
            }

        with self._lock:
            ledger = self._ensure_paper_ledger()
            return {
                "mode": "paper",
                "starting_capital": float(ledger["starting_capital"]),
                "available_cash": round(float(ledger["cash_available"]), 2),
                "margin_used": round(float(ledger["margin_used"]), 2),
                "total_equity": round(float(ledger["cash_available"]) + float(ledger["margin_used"]), 2),
                "today_realized_pnl": round(float(ledger.get("today_realized_pnl", 0.0)), 2),
                "total_realized_pnl": round(float(ledger.get("total_realized_pnl", 0.0)), 2),
            }

    def get_positions(self) -> List[Dict[str, Any]]:
        mode = self.get_mode()
        if mode == "live":
            client = self._get_live_client()
            raw = client.get_positions_for_user(segment=GrowwAPI.SEGMENT_CASH, timeout=10)
            pos_list = raw.get("positions", raw if isinstance(raw, list) else [])
            meta = self._load_live_meta()
            enriched = []
            for p in pos_list:
                qty = int(p.get("quantity", 0) or p.get("net_quantity", 0) or 0)
                if qty == 0:
                    continue
                sym = self._clean_nse_symbol(p.get("trading_symbol", ""))
                avg = float(p.get("net_price", 0.0) or p.get("average_price", 0.0) or 0.0)
                ltp = self.get_ltp(sym) or avg
                side = "BUY" if qty > 0 else "SELL"
                abs_qty = abs(qty)
                unrealized = (ltp - avg) * abs_qty if side == "BUY" else (avg - ltp) * abs_qty
                sym_meta = meta.get(sym, {})
                enriched.append(
                    {
                        "symbol": sym,
                        "side": side,
                        "quantity": abs_qty,
                        "avg_price": round(avg, 2),
                        "ltp": round(ltp, 2),
                        "unrealized_pnl": round(unrealized, 2),
                        "realized_pnl": float(p.get("realised_pnl", 0.0) or 0.0),
                        "sl": sym_meta.get("sl"),
                        "target1": sym_meta.get("target1"),
                        "target2": sym_meta.get("target2"),
                        "trailing_active": sym_meta.get("trailing_active", False),
                        "product": p.get("product", DEFAULT_PRODUCT),
                        "mode": "live",
                    }
                )
            return enriched

        with self._lock:
            ledger = self._ensure_paper_ledger()
            result = []
            for sym, pos in ledger.get("positions", {}).items():
                ltp = self.get_ltp(sym) or pos["avg_price"]
                qty = int(pos["quantity"])
                avg = float(pos["avg_price"])
                side = pos["side"]
                unrealized = (ltp - avg) * qty if side == "BUY" else (avg - ltp) * qty
                result.append(
                    {
                        "symbol": sym,
                        "side": side,
                        "quantity": qty,
                        "avg_price": round(avg, 2),
                        "ltp": round(ltp, 2),
                        "unrealized_pnl": round(unrealized, 2),
                        "sl": pos.get("sl"),
                        "target1": pos.get("target1"),
                        "target2": pos.get("target2"),
                        "trailing_active": pos.get("trailing_active", False),
                        "product": pos.get("product", DEFAULT_PRODUCT),
                        "opened_at": pos.get("opened_at"),
                        "mode": "paper",
                    }
                )
            return result

    def get_orders(self) -> List[Dict[str, Any]]:
        mode = self.get_mode()
        if mode == "live":
            client = self._get_live_client()
            raw = client.get_order_list(page=0, page_size=25, segment=GrowwAPI.SEGMENT_CASH, timeout=10)
            return raw.get("order_list", raw.get("orders", [])) if isinstance(raw, dict) else []

        with self._lock:
            ledger = self._ensure_paper_ledger()
            return list(reversed(ledger.get("orders", [])))[:25]

    def get_holdings(self) -> List[Dict[str, Any]]:
        if self.get_mode() == "live" or self.has_groww_credentials():
            try:
                client = self._get_live_client()
                raw = client.get_holdings_for_user(timeout=10)
                return raw.get("holdings", []) if isinstance(raw, dict) else []
            except Exception:
                return []
        return []

    def _place_live_protective_sl(
        self,
        client,
        sym: str,
        entry_side: str,
        quantity: int,
        product: str,
        stop_loss: float,
    ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Places protective SL-M order, falling back to SL-Limit (0.5% buffer) if SL-M is rejected.
        Returns (sl_order_id, sl_order_type, warning).
        """
        exit_side = GrowwAPI.TRANSACTION_TYPE_SELL if entry_side == "BUY" else GrowwAPI.TRANSACTION_TYPE_BUY
        trig = self.round_tick(stop_loss)

        try:
            sl_resp = client.place_order(
                validity=GrowwAPI.VALIDITY_DAY,
                exchange=GrowwAPI.EXCHANGE_NSE,
                order_type=GrowwAPI.ORDER_TYPE_STOP_LOSS_MARKET,
                product=product,
                quantity=int(quantity),
                segment=GrowwAPI.SEGMENT_CASH,
                trading_symbol=sym,
                transaction_type=exit_side,
                trigger_price=trig,
                order_reference_id=f"SLM-{uuid.uuid4().hex[:8].upper()}",
                timeout=15,
            )
            return sl_resp.get("groww_order_id"), "SL_M", None
        except Exception as slm_err:
            # Fallback to SL-Limit with 0.5% protection buffer
            limit_px = self.round_tick(trig * 0.995 if exit_side == GrowwAPI.TRANSACTION_TYPE_SELL else trig * 1.005)
            try:
                sl_resp = client.place_order(
                    validity=GrowwAPI.VALIDITY_DAY,
                    exchange=GrowwAPI.EXCHANGE_NSE,
                    order_type=GrowwAPI.ORDER_TYPE_STOP_LOSS,
                    product=product,
                    quantity=int(quantity),
                    segment=GrowwAPI.SEGMENT_CASH,
                    trading_symbol=sym,
                    transaction_type=exit_side,
                    price=limit_px,
                    trigger_price=trig,
                    order_reference_id=f"SL-{uuid.uuid4().hex[:9].upper()}",
                    timeout=15,
                )
                return sl_resp.get("groww_order_id"), "SL", None
            except Exception as sl_err:
                return None, None, f"Entry placed, but protective SL failed (SL-M: {slm_err}; SL: {sl_err}). Monitor immediately!"

    def place_intraday_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        order_type: str = "MARKET",
        price: Optional[float] = None,
        stop_loss: Optional[float] = None,
        target1: Optional[float] = None,
        target2: Optional[float] = None,
        rationale: str = "",
    ) -> Dict[str, Any]:
        """Places an NSE Equity MIS order in Live Groww or Paper mode."""
        kill, kill_reason = self.is_kill_switch_active()
        if kill:
            return {"ok": False, "error": f"Kill switch is ACTIVE ({kill_reason or 'manual'}). Run /resume to re-enable."}

        sym = self._clean_nse_symbol(symbol)
        side_up = side.strip().upper()
        if side_up not in ("BUY", "SELL"):
            return {"ok": False, "error": f"Invalid side: {side}. Must be BUY or SELL."}
        if quantity <= 0:
            return {"ok": False, "error": f"Invalid quantity: {quantity}"}

        mode = self.get_mode()
        now_iso = datetime.now(self.tz).isoformat()

        if mode == "paper":
            with self._lock:
                ledger = self._ensure_paper_ledger()
                fill_price = float(price) if (order_type == "LIMIT" and price) else (self.get_ltp(sym) or float(price or 0.0))
                if fill_price <= 0:
                    return {"ok": False, "error": f"Could not fetch live LTP for {sym}"}
                if sym in ledger["positions"]:
                    return {"ok": False, "error": f"Position already open for {sym}. Square off first before opening a new one."}

                leverage = max(1.0, float(MIS_LEVERAGE_MULTIPLIER))
                margin_required = round((fill_price * quantity) / leverage, 2)
                if margin_required > ledger["cash_available"]:
                    return {
                        "ok": False,
                        "error": f"Insufficient paper cash: need ₹{margin_required:,.2f}, available ₹{ledger['cash_available']:,.2f}",
                    }

                order_id = f"PAPER-{uuid.uuid4().hex[:8].upper()}"
                ledger["cash_available"] = round(ledger["cash_available"] - margin_required, 2)
                ledger["margin_used"] = round(ledger["margin_used"] + margin_required, 2)
                ledger["positions"][sym] = {
                    "symbol": sym,
                    "side": side_up,
                    "quantity": int(quantity),
                    "avg_price": round(fill_price, 2),
                    "margin_blocked": margin_required,
                    "sl": round(float(stop_loss), 2) if stop_loss else None,
                    "target1": round(float(target1), 2) if target1 else None,
                    "target2": round(float(target2), 2) if target2 else None,
                    "trailing_active": False,
                    "product": DEFAULT_PRODUCT,
                    "order_id": order_id,
                    "opened_at": now_iso,
                    "rationale": rationale,
                }
                ledger["orders"].append(
                    {
                        "order_id": order_id,
                        "timestamp": now_iso,
                        "symbol": sym,
                        "side": side_up,
                        "quantity": int(quantity),
                        "order_type": order_type,
                        "price": round(fill_price, 2),
                        "sl": round(float(stop_loss), 2) if stop_loss else None,
                        "target1": round(float(target1), 2) if target1 else None,
                        "target2": round(float(target2), 2) if target2 else None,
                        "product": DEFAULT_PRODUCT,
                        "status": "EXECUTED",
                        "mode": "paper",
                    }
                )
                self._write_paper_ledger(ledger)
                return {
                    "ok": True,
                    "mode": "paper",
                    "order_id": order_id,
                    "symbol": sym,
                    "side": side_up,
                    "quantity": int(quantity),
                    "fill_price": round(fill_price, 2),
                    "margin_blocked": margin_required,
                    "sl": stop_loss,
                    "target1": target1,
                    "target2": target2,
                }

        # ---------------- LIVE GROWW EXECUTION ----------------
        try:
            client = self._get_live_client()
            groww_order_type = GrowwAPI.ORDER_TYPE_LIMIT if (order_type == "LIMIT" and price) else GrowwAPI.ORDER_TYPE_MARKET
            groww_side = GrowwAPI.TRANSACTION_TYPE_BUY if side_up == "BUY" else GrowwAPI.TRANSACTION_TYPE_SELL
            product = getattr(GrowwAPI, f"PRODUCT_{DEFAULT_PRODUCT}", GrowwAPI.PRODUCT_MIS)

            limit_price = self.round_tick(price) if (groww_order_type == GrowwAPI.ORDER_TYPE_LIMIT and price) else 0.0
            ref_id = f"AI-{uuid.uuid4().hex[:10].upper()}"
            resp = client.place_order(
                validity=GrowwAPI.VALIDITY_DAY,
                exchange=GrowwAPI.EXCHANGE_NSE,
                order_type=groww_order_type,
                product=product,
                quantity=int(quantity),
                segment=GrowwAPI.SEGMENT_CASH,
                trading_symbol=sym,
                transaction_type=groww_side,
                price=limit_price,
                order_reference_id=ref_id,
                timeout=15,
            )
            groww_order_id = resp.get("groww_order_id", ref_id)
            order_status = resp.get("order_status", "SUBMITTED")

            sl_order_id = None
            sl_order_type = None
            sl_warning = None
            if stop_loss:
                sl_order_id, sl_order_type, sl_warning = self._place_live_protective_sl(
                    client, sym, side_up, int(quantity), product, float(stop_loss)
                )

            meta = self._load_live_meta()
            meta[sym] = {
                "symbol": sym,
                "side": side_up,
                "quantity": int(quantity),
                "entry_order_id": groww_order_id,
                "sl_order_id": sl_order_id,
                "sl_order_type": sl_order_type,
                "sl": self.round_tick(stop_loss) if stop_loss else None,
                "target1": self.round_tick(target1) if target1 else None,
                "target2": self.round_tick(target2) if target2 else None,
                "trailing_active": False,
                "opened_at": now_iso,
            }
            self._save_live_meta(meta)

            return {
                "ok": True,
                "mode": "live",
                "order_id": groww_order_id,
                "sl_order_id": sl_order_id,
                "sl_order_type": sl_order_type,
                "sl_warning": sl_warning,
                "order_status": order_status,
                "symbol": sym,
                "side": side_up,
                "quantity": int(quantity),
                "fill_price": limit_price or self.get_ltp(sym) or 0.0,
                "sl": stop_loss,
                "target1": target1,
                "target2": target2,
                "raw": resp,
            }
        except Exception as e:
            return {"ok": False, "error": f"Live Groww order failed: {e}"}

    def square_off_position(self, symbol: str, reason: str = "MANUAL", exit_price_override: Optional[float] = None) -> Dict[str, Any]:
        """Closes an open position in Live Groww or Paper mode."""
        sym = self._clean_nse_symbol(symbol)
        mode = self.get_mode()
        now_iso = datetime.now(self.tz).isoformat()

        if mode == "paper":
            with self._lock:
                ledger = self._ensure_paper_ledger()
                pos = ledger.get("positions", {}).get(sym)
                if not pos:
                    return {"ok": False, "error": f"No open paper position found for {sym}"}

                exit_price = float(exit_price_override) if exit_price_override else (self.get_ltp(sym) or pos["avg_price"])
                qty = int(pos["quantity"])
                avg = float(pos["avg_price"])
                side = pos["side"]
                margin_blocked = float(pos.get("margin_blocked", (avg * qty) / max(1.0, MIS_LEVERAGE_MULTIPLIER)))
                pnl = round((exit_price - avg) * qty if side == "BUY" else (avg - exit_price) * qty, 2)

                ledger["cash_available"] = round(ledger["cash_available"] + margin_blocked + pnl, 2)
                ledger["margin_used"] = round(max(0.0, ledger["margin_used"] - margin_blocked), 2)
                ledger["today_realized_pnl"] = round(ledger.get("today_realized_pnl", 0.0) + pnl, 2)
                ledger["total_realized_pnl"] = round(ledger.get("total_realized_pnl", 0.0) + pnl, 2)

                exit_side = "SELL" if side == "BUY" else "BUY"
                exit_order_id = f"PAPER-EXIT-{uuid.uuid4().hex[:6].upper()}"
                ledger["orders"].append(
                    {
                        "order_id": exit_order_id,
                        "timestamp": now_iso,
                        "symbol": sym,
                        "side": exit_side,
                        "quantity": qty,
                        "order_type": "MARKET",
                        "price": round(exit_price, 2),
                        "product": pos.get("product", DEFAULT_PRODUCT),
                        "status": "EXECUTED",
                        "mode": "paper",
                        "reason": reason,
                    }
                )
                ledger["closed_trades"].append(
                    {
                        "symbol": sym,
                        "side": side,
                        "quantity": qty,
                        "entry_price": avg,
                        "exit_price": round(exit_price, 2),
                        "pnl": pnl,
                        "exit_reason": reason,
                        "opened_at": pos.get("opened_at"),
                        "closed_at": now_iso,
                    }
                )
                del ledger["positions"][sym]
                self._write_paper_ledger(ledger)
                return {
                    "ok": True,
                    "mode": "paper",
                    "symbol": sym,
                    "side": exit_side,
                    "quantity": qty,
                    "entry_price": avg,
                    "exit_price": round(exit_price, 2),
                    "pnl": pnl,
                    "reason": reason,
                    "order_id": exit_order_id,
                }

        try:
            client = self._get_live_client()
            positions = self.get_positions()
            target_pos = next((p for p in positions if p["symbol"] == sym), None)
            if not target_pos:
                return {"ok": False, "error": f"No open live position found for {sym}"}

            meta = self._load_live_meta()
            sym_meta = meta.get(sym, {})
            if sym_meta.get("sl_order_id"):
                try:
                    client.cancel_order(
                        groww_order_id=sym_meta["sl_order_id"],
                        segment=GrowwAPI.SEGMENT_CASH,
                        timeout=10,
                    )
                except Exception:
                    pass

            exit_side = GrowwAPI.TRANSACTION_TYPE_SELL if target_pos["side"] == "BUY" else GrowwAPI.TRANSACTION_TYPE_BUY
            product = getattr(GrowwAPI, f"PRODUCT_{target_pos.get('product', DEFAULT_PRODUCT)}", GrowwAPI.PRODUCT_MIS)
            resp = client.place_order(
                validity=GrowwAPI.VALIDITY_DAY,
                exchange=GrowwAPI.EXCHANGE_NSE,
                order_type=GrowwAPI.ORDER_TYPE_MARKET,
                product=product,
                quantity=int(target_pos["quantity"]),
                segment=GrowwAPI.SEGMENT_CASH,
                trading_symbol=sym,
                transaction_type=exit_side,
                order_reference_id=f"SQ-{uuid.uuid4().hex[:10].upper()}",
                timeout=15,
            )
            if sym in meta:
                del meta[sym]
                self._save_live_meta(meta)

            return {
                "ok": True,
                "mode": "live",
                "symbol": sym,
                "side": "SELL" if target_pos["side"] == "BUY" else "BUY",
                "quantity": target_pos["quantity"],
                "exit_price": target_pos.get("ltp", 0.0),
                "pnl": target_pos.get("unrealized_pnl", 0.0),
                "order_id": resp.get("groww_order_id"),
                "reason": reason,
                "raw": resp,
            }
        except Exception as e:
            return {"ok": False, "error": f"Live square-off failed for {sym}: {e}"}

    def square_off_all(self, reason: str = "SQUARE_OFF_ALL") -> List[Dict[str, Any]]:
        positions = self.get_positions()
        results = []
        for pos in positions:
            results.append(self.square_off_position(pos["symbol"], reason=reason))
        return results

    def monitor_positions(self) -> List[Dict[str, Any]]:
        """Checks all open positions against SL, Target 1 (trailing SL), and Target 2."""
        events: List[Dict[str, Any]] = []
        mode = self.get_mode()

        if mode == "paper":
            with self._lock:
                ledger = self._ensure_paper_ledger()
                symbols = list(ledger.get("positions", {}).keys())

            for sym in symbols:
                ltp = self.get_ltp(sym)
                if ltp is None:
                    continue
                with self._lock:
                    ledger = self._ensure_paper_ledger()
                    pos = ledger.get("positions", {}).get(sym)
                    if not pos:
                        continue
                    side = pos["side"]
                    sl = pos.get("sl")
                    t1 = pos.get("target1")
                    t2 = pos.get("target2")
                    avg = float(pos["avg_price"])
                    trailing = pos.get("trailing_active", False)
                    hit_sl = (sl is not None) and ((side == "BUY" and ltp <= sl) or (side == "SELL" and ltp >= sl))
                    hit_t2 = (t2 is not None) and ((side == "BUY" and ltp >= t2) or (side == "SELL" and ltp <= t2))
                    hit_t1 = (t1 is not None) and not trailing and ((side == "BUY" and ltp >= t1) or (side == "SELL" and ltp <= t1))

                if hit_sl:
                    res = self.square_off_position(sym, reason="SL_HIT", exit_price_override=ltp)
                    if res.get("ok"):
                        events.append({"event": "SL_HIT", **res})
                elif hit_t2:
                    res = self.square_off_position(sym, reason="TARGET2_HIT", exit_price_override=ltp)
                    if res.get("ok"):
                        events.append({"event": "TARGET2_HIT", **res})
                elif hit_t1:
                    with self._lock:
                        ledger = self._ensure_paper_ledger()
                        if sym in ledger["positions"]:
                            ledger["positions"][sym]["sl"] = round(avg, 2)
                            ledger["positions"][sym]["trailing_active"] = True
                            self._write_paper_ledger(ledger)
                    events.append(
                        {"event": "TARGET1_TRAIL_SL", "symbol": sym, "ltp": ltp, "new_sl": round(avg, 2), "mode": "paper"}
                    )
            return events

        # ---------------- LIVE POSITION MONITOR ----------------
        meta = self._load_live_meta()
        positions = self.get_positions()
        if not positions:
            return events

        client = self._get_live_client()
        for pos in positions:
            sym = pos["symbol"]
            ltp = pos["ltp"]
            avg = pos["avg_price"]
            side = pos["side"]
            sym_meta = meta.get(sym, {})
            t1 = sym_meta.get("target1")
            t2 = sym_meta.get("target2")
            trailing = sym_meta.get("trailing_active", False)

            hit_t2 = (t2 is not None) and ((side == "BUY" and ltp >= t2) or (side == "SELL" and ltp <= t2))
            hit_t1 = (t1 is not None) and not trailing and ((side == "BUY" and ltp >= t1) or (side == "SELL" and ltp <= t1))

            if hit_t2:
                res = self.square_off_position(sym, reason="TARGET2_HIT")
                if res.get("ok"):
                    events.append({"event": "TARGET2_HIT", **res})
            elif hit_t1:
                new_sl = self.round_tick(avg)
                sl_oid = sym_meta.get("sl_order_id")
                sl_otype = sym_meta.get("sl_order_type") or "SL_M"
                if sl_oid:
                    try:
                        otype = GrowwAPI.ORDER_TYPE_STOP_LOSS if sl_otype == "SL" else GrowwAPI.ORDER_TYPE_STOP_LOSS_MARKET
                        limit_px = self.round_tick(new_sl * 0.995 if side == "BUY" else new_sl * 1.005) if otype == GrowwAPI.ORDER_TYPE_STOP_LOSS else None
                        client.modify_order(
                            order_type=otype,
                            segment=GrowwAPI.SEGMENT_CASH,
                            groww_order_id=sl_oid,
                            quantity=int(pos["quantity"]),
                            price=limit_px,
                            trigger_price=new_sl,
                            timeout=10,
                        )
                    except Exception:
                        pass
                sym_meta["sl"] = new_sl
                sym_meta["trailing_active"] = True
                meta[sym] = sym_meta
                self._save_live_meta(meta)
                events.append(
                    {"event": "TARGET1_TRAIL_SL", "symbol": sym, "ltp": ltp, "new_sl": new_sl, "mode": "live"}
                )

        return events
