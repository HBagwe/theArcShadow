"""Unit and API integration tests for the MG ZS EV India web dashboard."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from mg_ismart_india_client import (
    ChargeStatus,
    GpsPosition,
    GpsStatus,
    MgIndiaLoginRejected,
    MgIndiaMfaRequired,
    MgIndiaVehicleUnreachable,
    Status,
)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.main import create_app
from app.provider import MgIndiaProvider, _convert_status, mask_vin


def make_settings(tmp_dir: Path, **overrides) -> Settings:
    defaults = dict(
        demo_mode=True,
        mg_phone="",
        mg_password="",
        mg_vin=None,
        mg_server="auto",
        mg_control_pin="",
        mg_enable_controls=False,
        poll_interval_seconds=300,
        prefer_saved_status=False,
        manual_refresh_cooldown_seconds=20,
        status_timeout_seconds=30.0,
        demo_tick_seconds=60.0,
        host="127.0.0.1",
        port=8080,
        dashboard_access_token="",
        cookie_secure=False,
        db_path=tmp_dir / "test_telemetry.db",
        history_retention_days=30,
    )
    defaults.update(overrides)
    return Settings(**defaults)


class TestDashboardConversions(unittest.TestCase):
    def test_mask_vin(self) -> None:
        self.assertEqual(mask_vin("MZ7E1234567894821"), "MZ7E*****4821")
        self.assertEqual(mask_vin(None), "UNKNOWN")
        self.assertEqual(mask_vin("AB123"), "AB***")

    def test_convert_status_with_charge_and_gps(self) -> None:
        charge = ChargeStatus(
            is_charging=True,
            is_plugged_in=True,
            charging_type=1,
            charging_electricity_phase=1,
            soc=81.5,
            range_km=312.0,
            charging_voltage=230.0,
            charging_current=30.0,
            battery_energy_kwh=41.0,
            working_voltage=400.0,
            working_current=17.0,
            charge_time_elapsed_s=3600,
            start_time=1700000000,
            end_time=None,
            charge_time_remaining_min=75,
            charging_pile_id="PILE-1",
            charging_pile_supplier="Exicom",
            odometer_km=12345.0,
            distance_since_last_charge_km=88.5,
            power_usage_since_last_charge_kwh=12.4,
            mileage_of_day_raw=40,
            power_usage_of_day_raw=50,
            static_energy_consumption_raw=10,
            total_battery_capacity_kwh=50.3,
            last_charge_ending_power_kwh=49.0,
            fota_lowest_voltage_raw=None,
            status_time=1700003600,
        )
        gps = GpsPosition(
            latitude=19.076,
            longitude=72.877,
            altitude_m=15,
            heading_deg=90,
            speed_kmh=0.0,
            hdop=1,
            satellites=10,
            gps_status=GpsStatus.FIX_3D,
            position_time=1700003600,
        )
        raw_status = Status(
            status_time=1700003600,
            locked=True,
            driver_door_open=False,
            front_left_tyre_psi=35.4,
            front_right_tyre_psi=35.0,
            rear_left_tyre_psi=34.8,
            rear_right_tyre_psi=34.6,
            aux_battery_voltage=13.8,
            interior_temperature=24.0,
            exterior_temperature=31.0,
            odometer_km=12345,
            range_km=312,
            climate_running=True,
            gps=gps,
            charge=charge,
            server="new",
        )
        snap = _convert_status(raw_status, "auto")
        self.assertEqual(snap.soc, 81.5)
        self.assertEqual(snap.range_km, 312.0)
        self.assertEqual(snap.charge.charging_power_kw, 6.9)
        self.assertEqual(snap.gps.gps_status, "FIX_3D")
        self.assertEqual(snap.server, "new")
        self.assertTrue(snap.openings.locked)
        self.assertTrue(snap.climate_running)


class TestDashboardAPI(unittest.TestCase):
    def test_demo_endpoints_and_controls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(settings=make_settings(Path(tmp)))
            with TestClient(app) as client:
                r = client.get("/api/health")
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["mode"], "demo")

                r = client.get("/")
                self.assertEqual(r.status_code, 200)
                self.assertIn("MG ZS EV", r.text)

                state = client.get("/api/state").json()
                self.assertEqual(state["connection_state"], "demo")
                self.assertIsNotNone(state["telemetry"]["soc"])
                self.assertEqual(state["meta"]["demo_scenario"], "charging")

                # History should be seeded with 24h demo points
                hist = client.get("/api/history?hours=24").json()
                self.assertGreaterEqual(len(hist), 50)

                # Switch scenario
                r = client.post("/api/demo/scenario", json={"scenario": "driving"})
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.json()["telemetry"]["is_moving"])

                # Control command works in demo mode
                r = client.post("/api/control/unlock")
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.json()["ok"])
                self.assertFalse(client.get("/api/state").json()["telemetry"]["openings"]["locked"])

                # Unknown action rejected
                r = client.post("/api/control/eject")
                self.assertEqual(r.status_code, 400)

                # Manual refresh works
                r = client.post("/api/refresh")
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.json()["ok"])

                # Events logged
                events = client.get("/api/events").json()
                self.assertGreaterEqual(len(events), 2)

    def test_auth_gate_protects_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(
                settings=make_settings(Path(tmp), dashboard_access_token="secret-ev-pass")
            )
            with TestClient(app) as client:
                self.assertEqual(client.get("/api/health").status_code, 200)
                self.assertEqual(client.get("/api/state").status_code, 401)
                self.assertEqual(client.get("/api/history").status_code, 401)
                self.assertEqual(client.post("/api/control/lock").status_code, 401)

                # Bad token rejected
                self.assertEqual(
                    client.post("/api/auth/login", json={"token": "wrong"}).status_code, 401
                )

                # Bearer header works
                r = client.get(
                    "/api/state", headers={"Authorization": "Bearer secret-ev-pass"}
                )
                self.assertEqual(r.status_code, 200)

                # Cookie login works
                r = client.post("/api/auth/login", json={"token": "secret-ev-pass"})
                self.assertEqual(r.status_code, 200)
                self.assertEqual(client.get("/api/state").status_code, 200)

                # Logout revokes cookie
                client.post("/api/auth/logout")
                self.assertEqual(client.get("/api/state").status_code, 401)

    def test_mg_india_provider_error_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = make_settings(
                Path(tmp), demo_mode=False, mg_phone="9876543210", mg_password="pw"
            )
            provider = MgIndiaProvider(cfg)

            async def run_cases() -> None:
                with patch.object(provider, "_ensure_client", new=AsyncMock(side_effect=MgIndiaMfaRequired("otp"))):
                    out = await provider.poll()
                    self.assertEqual(out.state, "mfa_required")

                with patch.object(provider, "_ensure_client", new=AsyncMock(side_effect=MgIndiaLoginRejected("bad"))):
                    out = await provider.poll()
                    self.assertEqual(out.state, "login_rejected")

                fake_client = AsyncMock()
                fake_client.status.side_effect = MgIndiaVehicleUnreachable("timeout")
                with patch.object(provider, "_ensure_client", new=AsyncMock(return_value=fake_client)):
                    out = await provider.poll(force_live=True)
                    self.assertEqual(out.state, "unreachable")

                # Remote controls disabled by default
                res = await provider.execute_control("unlock")
                self.assertFalse(res.ok)
                self.assertIn("disabled", res.message.lower())

            asyncio.run(run_cases())

    def test_sse_stream_emits_initial_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(settings=make_settings(Path(tmp)))
            with TestClient(app) as client:
                with client.stream("GET", "/api/stream") as resp:
                    self.assertEqual(resp.status_code, 200)
                    first_line = next(resp.iter_lines())
                    self.assertTrue(first_line.startswith("data: "))
                    payload = json.loads(first_line[6:])
                    self.assertEqual(payload["connection_state"], "demo")
                    self.assertIn("telemetry", payload)


if __name__ == "__main__":
    unittest.main()
