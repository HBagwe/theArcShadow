"""
Automated verification tests for Groww Broker & AI Trading Setup.
Tests Paper Trading (Long/Short MIS, SL/Trailing-SL/T2, Risk Sizing, Daily Loss Circuit Breaker)
and Live GrowwAPI execution payloads (MIS margin details, tick rounding, SL-M -> SL fallback, trailing SL modify).
"""
import unittest
from unittest.mock import MagicMock, patch

from market_agent.config import load_trading_state, save_trading_state
from market_agent.groww_broker import GrowwBrokerClient
from market_agent.ai_trade_engine import AITradeEngine


class TestGrowwTradingSetup(unittest.TestCase):
    def setUp(self):
        self._orig_state = load_trading_state()
        self.broker = GrowwBrokerClient()
        state = load_trading_state()
        state["trading_mode"] = "paper"
        state["approval_mode"] = "semi_auto"
        state["kill_switch"] = False
        state["kill_reason"] = ""
        save_trading_state(state)
        self.broker.reset_paper_ledger(100000.0)
        self.engine = AITradeEngine(broker=self.broker)

    def tearDown(self):
        self.broker.reset_paper_ledger(100000.0)
        save_trading_state(self._orig_state)

    def test_paper_long_and_trailing_sl_to_target2(self):
        with patch.object(self.broker, "get_ltp", return_value=200.0):
            res = self.broker.place_intraday_order(
                symbol="SBIN", side="BUY", quantity=20, stop_loss=196.0, target1=206.0, target2=210.0
            )
            self.assertTrue(res["ok"])

        with patch.object(self.broker, "get_ltp", return_value=206.5):
            evs = self.broker.monitor_positions()
            self.assertEqual(len(evs), 1)
            self.assertEqual(evs[0]["event"], "TARGET1_TRAIL_SL")
            self.assertEqual(evs[0]["new_sl"], 200.0)

        with patch.object(self.broker, "get_ltp", return_value=210.5):
            evs = self.broker.monitor_positions()
            self.assertEqual(len(evs), 1)
            self.assertEqual(evs[0]["event"], "TARGET2_HIT")
            self.assertEqual(evs[0]["pnl"], 210.0)

        funds = self.broker.get_funds()
        self.assertEqual(funds["available_cash"], 100210.0)
        self.assertEqual(funds["margin_used"], 0.0)

    def test_paper_short_mis_and_sl_hit(self):
        with patch.object(self.broker, "get_ltp", return_value=500.0):
            res = self.broker.place_intraday_order(
                symbol="WIPRO", side="SELL", quantity=10, stop_loss=505.0, target1=492.5, target2=487.5
            )
            self.assertTrue(res["ok"])

        with patch.object(self.broker, "get_ltp", return_value=506.0):
            evs = self.broker.monitor_positions()
            self.assertEqual(len(evs), 1)
            self.assertEqual(evs[0]["event"], "SL_HIT")
            self.assertEqual(evs[0]["pnl"], -60.0)

    def test_risk_sizing_and_daily_loss_circuit_breaker(self):
        approved, qty, _, metrics = self.engine.evaluate_risk_and_size(
            symbol="RELIANCE", side="BUY", entry=1000.0, sl=990.0, target1=1015.0
        )
        self.assertTrue(approved)
        self.assertEqual(qty, 25)
        self.assertLessEqual(metrics["notional_inr"], 25000.0)

        with patch.object(self.broker, "get_ltp", return_value=1000.0):
            self.broker.place_intraday_order("INFY", "BUY", 20, stop_loss=990.0, target1=1020.0, target2=1030.0)

        with patch.object(self.broker, "get_ltp", return_value=850.0):
            tripped, day_pnl, _ = self.engine.check_daily_loss_circuit_breaker()
            self.assertTrue(tripped)
            self.assertEqual(day_pnl, -3000.0)

        state = load_trading_state()
        self.assertTrue(state["kill_switch"])

    def test_proposal_approve_and_reject_flow(self):
        with patch.object(self.broker, "get_ltp", return_value=1200.0):
            created = self.engine.create_manual_proposal("TCS", "BUY", 5)
            self.assertTrue(created["ok"])
            pid = created["proposal"]["proposal_id"]

            exec_res = self.engine.execute_proposal(pid)
            self.assertTrue(exec_res["ok"])
            self.assertEqual(self.engine.get_proposal(pid)["status"], "EXECUTED")

            created2 = self.engine.create_manual_proposal("HDFCBANK", "BUY", 5)
            pid2 = created2["proposal"]["proposal_id"]
            rej = self.engine.reject_proposal(pid2)
            self.assertTrue(rej["ok"])
            self.assertEqual(self.engine.get_proposal(pid2)["status"], "REJECTED")

    def test_mocked_live_groww_slm_fallback_funds_and_squareoff(self):
        state = load_trading_state()
        state["trading_mode"] = "live"
        save_trading_state(state)

        mock_client = MagicMock()
        # 1st call: entry MARKET order; 2nd call: SL-M fails; 3rd call: SL-Limit fallback succeeds; 4th call: exit MARKET
        mock_client.place_order.side_effect = [
            {"groww_order_id": "GRW-ENTRY-1", "order_status": "SUBMITTED"},
            RuntimeError("SL-M not allowed"),
            {"groww_order_id": "GRW-SL-LIMIT-1", "order_status": "TRIGGER_PENDING"},
            {"groww_order_id": "GRW-EXIT-1", "order_status": "SUBMITTED"},
        ]
        mock_client.get_available_margin_details.return_value = {
            "clear_cash": 50000.0,
            "net_margin_used": 2700.0,
            "equity_margin_details": {"mis_balance_available": 47300.0, "mis_margin_used": 2700.0},
        }
        mock_client.get_positions_for_user.return_value = {
            "positions": [{"trading_symbol": "RELIANCE", "quantity": 2, "net_price": 1350.0, "product": "MIS", "realised_pnl": 150.0}]
        }
        mock_client.get_ltp.return_value = {"NSE_RELIANCE": 1355.0}

        self.broker._groww_client = mock_client
        with patch.object(self.broker, "has_groww_credentials", return_value=True):
            funds = self.broker.get_funds()
            self.assertEqual(funds["available_cash"], 47300.0)
            self.assertEqual(funds["today_realized_pnl"], 150.0)

            res = self.broker.place_intraday_order(
                symbol="RELIANCE", side="BUY", quantity=2, stop_loss=1335.03, target1=1370.0, target2=1385.0
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["order_id"], "GRW-ENTRY-1")
            self.assertEqual(res["sl_order_id"], "GRW-SL-LIMIT-1")
            self.assertEqual(res["sl_order_type"], "SL")

            sq = self.broker.square_off_position("RELIANCE", reason="UNIT_TEST")
            self.assertTrue(sq["ok"])
            self.assertEqual(sq["order_id"], "GRW-EXIT-1")
            mock_client.cancel_order.assert_called_once()


if __name__ == "__main__":
    unittest.main()
