"""Background polling manager and Server-Sent Events (SSE) broadcaster."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import AsyncIterator

from .config import Settings
from .db import TelemetryDB
from .models import (
    CapabilitiesInfo,
    ChargeSessionsResponse,
    ConnectionState,
    ControlResult,
    DashboardConfigInfo,
    DashboardStateResponse,
    LiveTripCounters,
    TelemetrySnapshot,
    TripsResponse,
    VehicleInfo,
)
from .provider import DemoProvider, MgIndiaProvider, PollOutcome, TelemetryProvider, mask_vin

logger = logging.getLogger(__name__)


class DashboardManager:
    """Coordinates polling, SQLite persistence, cooldowns, and live SSE clients."""

    def __init__(self, settings: Settings, db: TelemetryDB, provider: TelemetryProvider | None = None) -> None:
        self.settings = settings
        self.db = db
        if provider is not None:
            self.provider = provider
        elif settings.effective_demo_mode:
            self.provider = DemoProvider()
        else:
            self.provider = MgIndiaProvider(settings)

        self._poll_lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._wake_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._subscribers: set[asyncio.Queue[str]] = set()

        self._connection_state: ConnectionState = "demo" if self.provider.is_demo else "starting"
        self._status_message: str = (
            "Starting Demo Mode with simulated MG ZS EV India telemetry..."
            if self.provider.is_demo
            else "Connecting to MG i-SMART India..."
        )
        self._vehicle = VehicleInfo(
            vin_masked=mask_vin(settings.mg_vin) if not self.provider.is_demo else "MZ7E*****4821",
            name="MG ZS EV",
        )
        self._capabilities = CapabilitiesInfo()
        self._telemetry: TelemetrySnapshot | None = None
        self._last_updated: int | None = None
        self._next_poll_at: int | None = None
        self._last_manual_refresh: float = 0.0
        self._last_history_record: float = 0.0
        self._last_prune: float = 0.0
        self._consecutive_auth_errors = 0
        self._prev_snapshot: TelemetrySnapshot | None = None
        self._idle_polls_on_active_trip = 0

    def config_info(self) -> DashboardConfigInfo:
        return DashboardConfigInfo(
            demo_mode=self.provider.is_demo,
            controls_enabled=self.settings.mg_enable_controls or self.provider.is_demo,
            has_control_pin=self.settings.has_control_pin or self.provider.is_demo,
            prefer_saved_status=self.settings.prefer_saved_status,
            poll_interval_seconds=self.settings.poll_interval_seconds,
            manual_refresh_cooldown_seconds=self.settings.manual_refresh_cooldown_seconds,
            auth_enabled=self.settings.auth_enabled,
            server_mode=self.settings.mg_server,
            reg_number=self.settings.reg_number,
        )

    def current_state(self) -> DashboardStateResponse:
        cooldown_left = 0
        if not self.provider.is_demo and self._last_manual_refresh > 0:
            elapsed = time.monotonic() - self._last_manual_refresh
            cooldown_left = max(0, int(round(self.settings.manual_refresh_cooldown_seconds - elapsed)))

        meta: dict[str, object] = {}
        if isinstance(self.provider, DemoProvider):
            meta["demo_scenario"] = self.provider.scenario
        if not self.settings.has_mg_credentials and not self.settings.demo_mode:
            meta["fallback_reason"] = "missing_credentials"

        return DashboardStateResponse(
            connection_state=self._connection_state,
            status_message=self._status_message,
            last_updated=self._last_updated,
            next_poll_at=self._next_poll_at,
            manual_cooldown_remaining_s=cooldown_left,
            vehicle=self._vehicle,
            capabilities=self._capabilities,
            telemetry=self._telemetry,
            config=self.config_info(),
            active_subscribers=len(self._subscribers),
            recent_events=self.db.get_events(limit=15),
            meta=meta,
        )

    async def start(self) -> None:
        if self.provider.is_demo:
            self.db.seed_demo_history_if_empty()
            self.db.seed_demo_trips_if_empty()
            self.db.seed_demo_charge_sessions_if_empty()
            self.db.record_event("info", "system", "Dashboard started in Demo Mode (MG ZS EV India simulator)")
        else:
            self.db.record_event("info", "system", "Dashboard started in Live MG i-SMART India mode")
        await self.poll_once(force_live=False)
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="mg-telemetry-poller")

    async def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self.provider.close()

    def _compute_interval(self) -> float:
        if self.provider.is_demo:
            return self.settings.demo_tick_seconds
        # Back off cleanly on MFA / login rejection to prevent account lockouts.
        if self._connection_state in {"mfa_required", "login_rejected"}:
            return min(3600.0, self.settings.poll_interval_seconds * (2 ** min(self._consecutive_auth_errors, 4)))
        return float(self.settings.poll_interval_seconds)

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            interval = self._compute_interval()
            self._next_poll_at = int(time.time() + interval)
            self._wake_event.clear()
            try:
                await asyncio.wait_for(self._wake_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
            if self._stop_event.is_set():
                break
            await self.poll_once(force_live=False)

    async def poll_once(self, *, force_live: bool = False) -> DashboardStateResponse:
        async with self._poll_lock:
            prev_state = self._connection_state
            if not self.provider.is_demo and prev_state not in {"mfa_required", "login_rejected"}:
                self._connection_state = "polling"
                self._broadcast()

            outcome: PollOutcome = await self.provider.poll(force_live=force_live)
            self._connection_state = outcome.state
            self._status_message = outcome.message
            self._vehicle = outcome.vehicle
            self._capabilities = outcome.capabilities

            if outcome.state in {"mfa_required", "login_rejected"}:
                self._consecutive_auth_errors += 1
            elif outcome.state in {"connected", "saved", "demo"}:
                self._consecutive_auth_errors = 0

            if outcome.snapshot is not None:
                self._track_trip_transition(outcome.snapshot)
                self._track_charge_session(outcome.snapshot)
                self._telemetry = outcome.snapshot
                self._last_updated = outcome.snapshot.timestamp
                now_mono = time.monotonic()
                record_every = 15.0 if self.provider.is_demo else 0.0
                if now_mono - self._last_history_record >= record_every:
                    self.db.record_snapshot(outcome.snapshot)
                    self._last_history_record = now_mono

                if now_mono - self._last_prune >= 3600.0:
                    self.db.prune_old_records()
                    self._last_prune = now_mono

            if outcome.state != prev_state and not self.provider.is_demo:
                level = "info" if outcome.state in {"connected", "saved"} else "warning"
                self.db.record_event(level, "connection", outcome.message)

            self._broadcast()
            return self.current_state()

    def _track_trip_transition(self, snap: TelemetrySnapshot) -> None:
        """Automatically detect, update, and finalize trips from telemetry polling."""
        prev = self._prev_snapshot
        self._prev_snapshot = snap

        is_demo = snap.is_demo
        active = self.db.get_active_trip_row(is_demo=is_demo)
        charging = bool(snap.charge and snap.charge.is_charging)
        plugged = bool(snap.charge and snap.charge.is_plugged_in)
        odo_delta = 0.0
        if prev is not None and prev.odometer_km is not None and snap.odometer_km is not None:
            odo_delta = snap.odometer_km - prev.odometer_km
        journey_changed = (
            prev is not None
            and prev.current_journey_id is not None
            and snap.current_journey_id is not None
            and prev.current_journey_id != snap.current_journey_id
        )

        driving_now = snap.is_moving or (odo_delta >= 0.2 and not charging)

        if active is None:
            if driving_now and not charging:
                seed_snap = prev if (prev is not None and odo_delta >= 0.2 and not (prev.charge and prev.charge.is_charging)) else snap
                trip_id = self.db.start_trip(seed_snap)
                if seed_snap is not snap:
                    self.db.update_active_trip(trip_id, snap, complete=False)
                self._idle_polls_on_active_trip = 0
                self.db.record_event("info", "trip", "Trip started automatically")
            return

        active_id = int(active["id"])
        active_journey = active["journey_id"]
        if journey_changed and active_journey is not None and snap.current_journey_id != active_journey:
            self.db.update_active_trip(active_id, prev if prev is not None else snap, complete=True)
            self._idle_polls_on_active_trip = 0
            self.db.record_event("info", "trip", "Trip completed & logged")
            if driving_now and not charging:
                self.db.start_trip(snap)
            return

        if charging or plugged:
            self.db.update_active_trip(active_id, snap, complete=True)
            self._idle_polls_on_active_trip = 0
            self.db.record_event("info", "trip", "Trip ended (charger connected)")
            return

        if driving_now:
            should_finish = (not snap.is_moving) and bool(snap.openings.handbrake)
            self.db.update_active_trip(active_id, snap, complete=should_finish)
            self._idle_polls_on_active_trip = 0
            if should_finish:
                self.db.record_event("info", "trip", "Trip completed & saved")
        else:
            # Close active trip immediately in demo mode or after 2 consecutive parked polls (or handbrake engaged).
            self._idle_polls_on_active_trip += 1
            should_finish = is_demo or self._idle_polls_on_active_trip >= 2 or bool(snap.openings.handbrake)
            self.db.update_active_trip(active_id, snap, complete=should_finish)
            if should_finish:
                self._idle_polls_on_active_trip = 0
                self.db.record_event("info", "trip", "Trip completed & saved")

    def _track_charge_session(self, snap: TelemetrySnapshot) -> None:
        """Automatically detect, update, and finalize EV charging sessions."""
        active = self.db.get_active_charge_row(is_demo=snap.is_demo)
        is_charging = bool(snap.charge and snap.charge.is_charging)
        if active is None:
            if is_charging:
                self.db.start_charge_session(snap)
                self.db.record_event("info", "charge", "Charging session started")
            return
        active_id = int(active["id"])
        if is_charging:
            self.db.update_active_charge_session(active_id, snap, complete=False)
        else:
            self.db.update_active_charge_session(active_id, snap, complete=True)
            self.db.record_event("info", "charge", "Charging session completed & logged")

    def get_charge_sessions_response(self, *, days: int = 30, limit: int = 50) -> ChargeSessionsResponse:
        active, sessions, summary = self.db.get_charge_sessions(
            is_demo=self.provider.is_demo,
            days=days,
            limit=limit,
            tariff_inr_per_kwh=self.settings.ev_tariff_inr_per_kwh,
            petrol_price_inr_per_l=self.settings.petrol_price_inr_per_l,
            petrol_kmpl_baseline=self.settings.petrol_kmpl_baseline,
        )
        _, _, trip_summary = self.db.get_trips(
            is_demo=self.provider.is_demo,
            days=30,
            limit=50,
            tariff_inr_per_kwh=self.settings.ev_tariff_inr_per_kwh,
            petrol_price_inr_per_l=self.settings.petrol_price_inr_per_l,
            petrol_kmpl_baseline=self.settings.petrol_kmpl_baseline,
        )
        return ChargeSessionsResponse(
            is_demo=self.provider.is_demo,
            tariff_inr_per_kwh=self.settings.ev_tariff_inr_per_kwh,
            petrol_price_inr_per_l=self.settings.petrol_price_inr_per_l,
            petrol_kmpl_baseline=self.settings.petrol_kmpl_baseline,
            actual_wh_per_km=trip_summary.avg_wh_per_km,
            summary=summary,
            active_session=active,
            sessions=sessions,
        )

    def get_trips_response(self, *, days: int = 30, limit: int = 50) -> TripsResponse:
        active, trips, summary = self.db.get_trips(
            is_demo=self.provider.is_demo,
            days=days,
            limit=limit,
            tariff_inr_per_kwh=self.settings.ev_tariff_inr_per_kwh,
            petrol_price_inr_per_l=self.settings.petrol_price_inr_per_l,
            petrol_kmpl_baseline=self.settings.petrol_kmpl_baseline,
        )
        t = self._telemetry
        c = t.charge if t else None
        dist_slc = c.distance_since_last_charge_km if c else None
        kwh_slc = c.power_usage_since_last_charge_kwh if c else None
        wh_slc = round(kwh_slc * 1000.0 / dist_slc, 0) if (dist_slc and dist_slc >= 0.5 and kwh_slc and kwh_slc > 0) else None
        km_kwh_slc = round(dist_slc / kwh_slc, 2) if (dist_slc and dist_slc >= 0.5 and kwh_slc and kwh_slc > 0) else None

        # MG reports mileageOfDay / powerUsageOfDay in tenths (0.1 km / 0.1 kWh) on RvsChargingStatus.
        day_km = round(c.mileage_of_day_raw * 0.1, 1) if (c and c.mileage_of_day_raw is not None) else None
        day_kwh = round(c.power_usage_of_day_raw * 0.1, 2) if (c and c.power_usage_of_day_raw is not None) else None
        j_km = round(t.current_journey_distance_raw * 0.1, 1) if (t and t.current_journey_distance_raw is not None) else None

        live_counters = LiveTripCounters(
            current_journey_id=t.current_journey_id if t else None,
            current_journey_distance_km=j_km,
            distance_since_last_charge_km=dist_slc,
            power_usage_since_last_charge_kwh=kwh_slc,
            since_last_charge_wh_per_km=wh_slc,
            since_last_charge_km_per_kwh=km_kwh_slc,
            mileage_of_day_km=day_km,
            power_usage_of_day_kwh=day_kwh,
        )
        return TripsResponse(
            is_demo=self.provider.is_demo,
            tariff_inr_per_kwh=self.settings.ev_tariff_inr_per_kwh,
            petrol_price_inr_per_l=self.settings.petrol_price_inr_per_l,
            petrol_kmpl_baseline=self.settings.petrol_kmpl_baseline,
            summary=summary,
            active_trip=active,
            trips=trips,
            live_counters=live_counters,
        )

    async def manual_refresh(self) -> tuple[bool, str, DashboardStateResponse]:
        if not self.provider.is_demo:
            elapsed = time.monotonic() - self._last_manual_refresh
            remaining = self.settings.manual_refresh_cooldown_seconds - elapsed
            if self._last_manual_refresh > 0 and remaining > 0:
                wait_s = int(round(remaining))
                return (
                    False,
                    f"Please wait {wait_s}s before waking the car again.",
                    self.current_state(),
                )
            self._last_manual_refresh = time.monotonic()

        state = await self.poll_once(force_live=True)
        self._next_poll_at = int(time.time() + self._compute_interval())
        self._broadcast()
        return (True, state.status_message, state)

    async def execute_control(self, action: str) -> ControlResult:
        result = await self.provider.execute_control(action)
        self.db.record_event(
            "info" if result.ok else "warning",
            "control",
            f"[{action}] {result.message}",
        )
        if result.ok and self.provider.is_demo:
            await self.poll_once(force_live=False)
        else:
            self._broadcast()
        return result

    async def set_demo_scenario(self, scenario: str) -> DashboardStateResponse:
        if not isinstance(self.provider, DemoProvider):
            raise RuntimeError("Demo scenarios are only available in demo mode.")
        chosen = self.provider.set_scenario(scenario)
        self.db.record_event("info", "demo", f"Switched simulator scenario to '{chosen}'")
        return await self.poll_once(force_live=False)

    def _broadcast(self) -> None:
        if not self._subscribers:
            return
        payload = json.dumps(self.current_state().model_dump(), separators=(",", ":"))
        dead: list[asyncio.Queue[str]] = []
        for queue in self._subscribers:
            try:
                if queue.full():
                    queue.get_nowait()
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                dead.append(queue)
        for queue in dead:
            self._subscribers.discard(queue)

    async def subscribe(self) -> AsyncIterator[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=4)
        self._subscribers.add(queue)
        try:
            # Push initial snapshot immediately upon connect.
            initial = json.dumps(self.current_state().model_dump(), separators=(",", ":"))
            yield f"data: {initial}\n\n"
            while not self._stop_event.is_set():
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    # Keep-alive comment prevents proxies/tunnels from dropping idle SSE streams.
                    yield ": keepalive\n\n"
        finally:
            self._subscribers.discard(queue)
