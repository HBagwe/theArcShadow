"""Telemetry providers: live MG i-SMART India client and realistic demo simulator."""

from __future__ import annotations

import logging
import math
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import aiohttp
from mg_ismart_india_client import (
    Capabilities,
    GpsPosition,
    MgIndiaApiError,
    MgIndiaClient,
    MgIndiaCommandIndeterminate,
    MgIndiaCommandRefused,
    MgIndiaLoginRejected,
    MgIndiaMfaRequired,
    MgIndiaPinRequired,
    MgIndiaVehicleUnreachable,
    Status,
    Vehicle,
    hash_control_pin,
)

from .config import Settings
from .models import (
    CapabilitiesInfo,
    ChargeInfo,
    ConnectionState,
    ControlResult,
    GpsInfo,
    LightsStatus,
    OpeningsStatus,
    TelemetrySnapshot,
    TyrePressures,
    VehicleInfo,
)

logger = logging.getLogger(__name__)


def mask_vin(vin: str | None) -> str:
    if not vin:
        return "UNKNOWN"
    clean = vin.strip().upper()
    if len(clean) <= 7:
        return clean[:2] + "***"
    return f"{clean[:4]}*****{clean[-4:]}"


@dataclass
class PollOutcome:
    state: ConnectionState
    message: str
    vehicle: VehicleInfo
    capabilities: CapabilitiesInfo
    snapshot: TelemetrySnapshot | None


class TelemetryProvider(ABC):
    is_demo: bool = False

    @abstractmethod
    async def poll(self, *, force_live: bool = False) -> PollOutcome:
        """Fetch latest vehicle telemetry."""

    @abstractmethod
    async def execute_control(self, action: str) -> ControlResult:
        """Execute a supported remote command."""

    async def close(self) -> None:
        """Release any open network sessions."""


class DemoProvider(TelemetryProvider):
    """Realistic MG ZS EV India simulator for exploring & testing the UI."""

    is_demo = True

    def __init__(self) -> None:
        self._scenario: str = "charging"  # "charging" | "parked" | "driving"
        self._start_ts = time.time()
        self._soc = 76.4
        self._odometer = 18482.6
        self._locked = True
        self._climate_running = False
        self._interior_temp = 24.8
        self._exterior_temp = 30.2
        self._lat = 19.0760
        self._lon = 72.8777
        self._heading = 118
        self._driver_window_open = False
        self._sunroof_open = False
        self._boot_open = False
        self._last_tick = time.time()
        self._vehicle = VehicleInfo(
            vin_masked="MZ7E*****4821",
            name="MG ZS EV Exclusive",
            brand="MG",
            model="ZS EV",
            model_year="2024",
            color_name="Glaze Red",
            series="ZS EV 50.3 kWh",
        )
        self._capabilities = CapabilitiesInfo(
            climate=True,
            door_lock=True,
            find_my_car=True,
            tailgate=True,
            sunroof=True,
            heated_seats=False,
            window_param_ids=[1, 2, 3, 4],
        )

    @property
    def scenario(self) -> str:
        return self._scenario

    def set_scenario(self, scenario: str) -> str:
        allowed = {"charging", "parked", "driving"}
        if scenario not in allowed:
            raise ValueError(f"Invalid scenario '{scenario}'. Choose one of: {sorted(allowed)}")
        self._scenario = scenario
        if scenario == "driving":
            self._locked = True
            self._boot_open = False
            self._sunroof_open = False
            self._climate_running = True
        elif scenario == "charging":
            self._locked = True
        return self._scenario

    async def poll(self, *, force_live: bool = False) -> PollOutcome:
        now = time.time()
        dt = max(0.0, min(now - self._last_tick, 15.0))
        self._last_tick = now
        t = now - self._start_ts

        if self._scenario == "charging":
            self._soc = min(99.5, self._soc + dt * 0.035)
            voltage = 231.4 + 1.8 * math.sin(t * 0.25)
            current = 31.2 + 0.6 * math.cos(t * 0.3)
            power_kw = voltage * current / 1000.0
            is_charging = self._soc < 99.5
            is_plugged_in = True
            speed = 0.0
            handbrake = True
            aux_v = 13.86 + 0.08 * math.sin(t * 0.2)
            remaining_min = max(1, int(((100.0 - self._soc) / 100.0 * 50.3) / max(power_kw, 0.5) * 60)) if is_charging else 0
            elapsed_s = int(4200 + t)
            target_int = 22.0 if self._climate_running else 26.8
            power_mode = 0
            lights = LightsStatus(side_lights_on=False, dipped_beam_on=False, main_beam_on=False)
        elif self._scenario == "driving":
            self._soc = max(12.0, self._soc - dt * 0.045)
            self._odometer += dt * 0.0125  # ~45 km/h average
            voltage = 0.0
            current = 0.0
            power_kw = 0.0
            is_charging = False
            is_plugged_in = False
            speed = 44.0 + 18.0 * math.sin(t * 0.18)
            self._heading = int((self._heading + dt * 3.0) % 360)
            rad = math.radians(self._heading)
            self._lat += math.cos(rad) * dt * 0.000045
            self._lon += math.sin(rad) * dt * 0.000045
            handbrake = False
            aux_v = 14.12 + 0.06 * math.sin(t * 0.4)
            remaining_min = None
            elapsed_s = None
            target_int = 21.5 if self._climate_running else 28.0
            power_mode = 2
            lights = LightsStatus(side_lights_on=True, dipped_beam_on=True, main_beam_on=False)
        else:  # parked
            voltage = 0.0
            current = 0.0
            power_kw = 0.0
            is_charging = False
            is_plugged_in = False
            speed = 0.0
            handbrake = True
            aux_v = 12.66 + 0.05 * math.sin(t * 0.15)
            remaining_min = None
            elapsed_s = None
            target_int = 22.0 if self._climate_running else 30.8
            power_mode = 0
            lights = LightsStatus(side_lights_on=False, dipped_beam_on=False, main_beam_on=False)

        self._interior_temp += (target_int - self._interior_temp) * 0.12
        self._exterior_temp = 30.2 + 0.6 * math.sin(t * 0.05)

        range_km = round(self._soc * 3.85, 1)
        now_int = int(now)
        est_done = (now_int + remaining_min * 60) // 60 * 60 if (is_charging and remaining_min) else None

        charge = ChargeInfo(
            is_charging=is_charging,
            is_plugged_in=is_plugged_in,
            charging_type=1 if is_plugged_in else 0,
            charging_phase=1 if is_plugged_in else None,
            soc=round(self._soc, 1),
            range_km=range_km,
            charging_voltage=round(voltage, 1),
            charging_current=round(current, 1),
            charging_power_kw=round(power_kw, 2),
            battery_energy_kwh=round(self._soc / 100.0 * 50.3, 2),
            total_battery_capacity_kwh=50.3,
            working_voltage=round(398.2 + 2.1 * math.sin(t * 0.2), 1),
            working_current=round(18.0 if is_charging else (-24.5 if speed > 0 else 0.0), 1),
            charge_time_elapsed_s=elapsed_s,
            charge_time_remaining_min=remaining_min,
            estimated_completion_time=est_done,
            charging_pile_id="MG-HOME-7KW-01" if is_plugged_in else None,
            charging_pile_supplier="Exicom Home AC 7.4 kW" if is_plugged_in else None,
            distance_since_last_charge_km=112.4,
            power_usage_since_last_charge_kwh=14.8,
            mileage_of_day_raw=48,
            power_usage_of_day_raw=64,
            last_charge_ending_power_kwh=48.9,
            status_time=now_int,
        )

        snap = TelemetrySnapshot(
            timestamp=now_int,
            status_time=now_int,
            is_saved=False,
            is_demo=True,
            server="demo-india",
            soc=round(self._soc, 1),
            range_km=range_km,
            odometer_km=round(self._odometer, 1),
            aux_battery_voltage=round(aux_v, 2),
            interior_temperature=round(self._interior_temp, 1),
            exterior_temperature=round(self._exterior_temp, 1),
            climate_running=self._climate_running,
            is_moving=speed > 0.5,
            can_bus_active=self._scenario != "parked",
            power_mode_raw=power_mode,
            engine_status_raw=1 if self._scenario == "driving" else 0,
            current_journey_id=1042,
            current_journey_distance_raw=18,
            vehicle_alerts=[],
            openings=OpeningsStatus(
                locked=self._locked,
                handbrake=handbrake,
                driver_door_open=False,
                passenger_door_open=False,
                rear_left_door_open=False,
                rear_right_door_open=False,
                boot_open=self._boot_open,
                bonnet_open=False,
                driver_window_open=self._driver_window_open,
                passenger_window_open=False,
                rear_left_window_open=False,
                rear_right_window_open=False,
                sunroof_open=self._sunroof_open,
            ),
            tyres=TyrePressures(
                front_left_psi=round(35.2 + 0.1 * math.sin(t * 0.1), 1),
                front_right_psi=round(35.0 + 0.1 * math.cos(t * 0.12), 1),
                rear_left_psi=34.8,
                rear_right_psi=34.6,
                monitor_status=0,
            ),
            lights=lights,
            charge=charge,
            gps=GpsInfo(
                latitude=round(self._lat, 6),
                longitude=round(self._lon, 6),
                altitude_m=14,
                heading_deg=self._heading,
                speed_kmh=round(speed, 1),
                hdop=1,
                satellites=11,
                gps_status="FIX_3D",
                position_time=now_int,
            ),
        )

        label_map = {
            "charging": "Simulated AC 7.4 kW charging session active",
            "driving": "Simulated city drive telemetry active",
            "parked": "Simulated parked vehicle status active",
        }
        return PollOutcome(
            state="demo",
            message=f"Demo Mode — {label_map[self._scenario]}",
            vehicle=self._vehicle,
            capabilities=self._capabilities,
            snapshot=snap,
        )

    async def execute_control(self, action: str) -> ControlResult:
        if action == "lock":
            self._locked = True
            return ControlResult(ok=True, action=action, message="Doors locked (simulated)", demo=True)
        if action == "unlock":
            self._locked = False
            return ControlResult(ok=True, action=action, message="Doors unlocked (simulated)", demo=True)
        if action == "climate_on":
            self._climate_running = True
            return ControlResult(ok=True, action=action, message="Pre-conditioning AC turned ON (simulated)", demo=True)
        if action == "climate_off":
            self._climate_running = False
            return ControlResult(ok=True, action=action, message="Pre-conditioning AC turned OFF (simulated)", demo=True)
        if action == "find_my_car":
            return ControlResult(
                ok=True,
                action=action,
                message="Lights flash & horn honk triggered (simulated)",
                demo=True,
            )
        return ControlResult(ok=False, action=action, message=f"Unsupported action: {action}", demo=True)


def _convert_vehicle(vehicle: Vehicle | None, fallback_vin: str | None) -> VehicleInfo:
    if vehicle is None:
        return VehicleInfo(vin_masked=mask_vin(fallback_vin), name="MG ZS EV")
    return VehicleInfo(
        vin_masked=mask_vin(vehicle.vin),
        name=vehicle.name or f"{vehicle.brand or 'MG'} {vehicle.model or 'ZS EV'}".strip(),
        brand=vehicle.brand,
        model=vehicle.model,
        model_year=vehicle.model_year,
        color_name=vehicle.color_name,
        series=vehicle.series,
    )


def _convert_capabilities(caps: Capabilities | None) -> CapabilitiesInfo:
    if caps is None:
        return CapabilitiesInfo()
    return CapabilitiesInfo(
        climate=caps.climate,
        door_lock=caps.door_lock,
        find_my_car=caps.find_my_car,
        tailgate=caps.tailgate,
        sunroof=caps.sunroof,
        heated_seats=caps.heated_seats,
        window_param_ids=list(caps.window_param_ids),
    )


def _convert_gps(gps: GpsPosition | None) -> GpsInfo | None:
    if gps is None:
        return None
    status_name = gps.gps_status.name if gps.gps_status is not None else None
    return GpsInfo(
        latitude=gps.latitude,
        longitude=gps.longitude,
        altitude_m=gps.altitude_m,
        heading_deg=gps.heading_deg,
        speed_kmh=gps.speed_kmh,
        hdop=gps.hdop,
        satellites=gps.satellites,
        gps_status=status_name,
        position_time=gps.position_time,
    )


def _convert_status(status: Status, server: str | None) -> TelemetrySnapshot:
    charge_info: ChargeInfo | None = None
    soc: float | None = None
    range_km: float | None = float(status.range_km) if status.range_km is not None else None
    odometer_km: float | None = float(status.odometer_km) if status.odometer_km is not None else None

    if status.charge is not None:
        c = status.charge
        charge_info = ChargeInfo(
            is_charging=c.is_charging,
            is_plugged_in=c.is_plugged_in,
            charging_type=c.charging_type,
            charging_phase=c.charging_electricity_phase,
            soc=c.soc,
            range_km=c.range_km,
            charging_voltage=c.charging_voltage,
            charging_current=c.charging_current,
            charging_power_kw=round(c.charging_power_kw, 2),
            battery_energy_kwh=c.battery_energy_kwh,
            total_battery_capacity_kwh=c.total_battery_capacity_kwh,
            working_voltage=c.working_voltage,
            working_current=c.working_current,
            charge_time_elapsed_s=c.charge_time_elapsed_s,
            charge_time_remaining_min=c.charge_time_remaining_min,
            estimated_completion_time=c.estimated_completion_time,
            charging_pile_id=c.charging_pile_id,
            charging_pile_supplier=c.charging_pile_supplier,
            distance_since_last_charge_km=c.distance_since_last_charge_km,
            power_usage_since_last_charge_kwh=c.power_usage_since_last_charge_kwh,
            mileage_of_day_raw=c.mileage_of_day_raw,
            power_usage_of_day_raw=c.power_usage_of_day_raw,
            last_charge_ending_power_kwh=c.last_charge_ending_power_kwh,
            status_time=c.status_time,
        )
        if c.soc is not None:
            soc = c.soc
        if range_km is None and c.range_km is not None:
            range_km = c.range_km
        if odometer_km is None and c.odometer_km:
            odometer_km = c.odometer_km

    if soc is None and status.fuel_level is not None:
        soc = float(status.fuel_level)

    return TelemetrySnapshot(
        timestamp=int(time.time()),
        status_time=status.status_time,
        is_saved=status.is_saved,
        is_demo=False,
        server=status.server or server,
        soc=soc,
        range_km=range_km,
        odometer_km=odometer_km,
        aux_battery_voltage=status.aux_battery_voltage,
        interior_temperature=status.interior_temperature,
        exterior_temperature=status.exterior_temperature,
        climate_running=status.climate_running,
        is_moving=status.is_moving,
        can_bus_active=status.can_bus_active,
        power_mode_raw=status.power_mode_raw,
        engine_status_raw=status.engine_status_raw,
        front_left_seat_heat_level=status.front_left_seat_heat_level,
        front_right_seat_heat_level=status.front_right_seat_heat_level,
        current_journey_id=status.current_journey_id,
        current_journey_distance_raw=status.current_journey_distance_raw,
        vehicle_alerts=[[int(a), int(b)] for a, b in status.vehicle_alerts],
        openings=OpeningsStatus(
            locked=status.locked,
            handbrake=status.handbrake,
            driver_door_open=status.driver_door_open,
            passenger_door_open=status.passenger_door_open,
            rear_left_door_open=status.rear_left_door_open,
            rear_right_door_open=status.rear_right_door_open,
            boot_open=status.boot_open,
            bonnet_open=status.bonnet_open,
            driver_window_open=status.driver_window_open,
            passenger_window_open=status.passenger_window_open,
            rear_left_window_open=status.rear_left_window_open,
            rear_right_window_open=status.rear_right_window_open,
            sunroof_open=status.sunroof_open,
        ),
        tyres=TyrePressures(
            front_left_psi=status.front_left_tyre_psi,
            front_right_psi=status.front_right_tyre_psi,
            rear_left_psi=status.rear_left_tyre_psi,
            rear_right_psi=status.rear_right_tyre_psi,
            monitor_status=status.tyre_monitor_status,
        ),
        lights=LightsStatus(
            side_lights_on=status.side_lights_on,
            dipped_beam_on=status.dipped_beam_on,
            main_beam_on=status.main_beam_on,
        ),
        charge=charge_info,
        gps=_convert_gps(status.gps),
    )


class MgIndiaProvider(TelemetryProvider):
    """Live telemetry provider backed by mg-ismart-india-client."""

    is_demo = False

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session: aiohttp.ClientSession | None = None
        self._client: MgIndiaClient | None = None
        self._logged_in = False
        self._vehicle_info = VehicleInfo(vin_masked=mask_vin(settings.mg_vin), name="MG ZS EV")
        self._capabilities_info = CapabilitiesInfo()
        self._last_snapshot: TelemetrySnapshot | None = None

    async def _ensure_client(self) -> MgIndiaClient:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=max(self._settings.status_timeout_seconds + 15, 30))
            self._session = aiohttp.ClientSession(timeout=timeout)
            self._client = None
            self._logged_in = False

        if self._client is None:
            pin_hash = (
                hash_control_pin(self._settings.mg_control_pin)
                if self._settings.mg_control_pin
                else None
            )
            self._client = MgIndiaClient(
                session=self._session,
                phone=self._settings.mg_phone,
                password=self._settings.mg_password,
                vin=self._settings.mg_vin,
                pin_hash=pin_hash,
                status_timeout=self._settings.status_timeout_seconds,
                server=self._settings.mg_server,
            )

        if not self._logged_in:
            await self._client.login()
            vehicles = await self._client.vehicles()
            selected = self._client.vehicle
            if selected is None and vehicles:
                selected = vehicles[0]
            self._vehicle_info = _convert_vehicle(selected, self._settings.mg_vin)
            try:
                caps = await self._client.refresh_capabilities()
                self._capabilities_info = _convert_capabilities(caps)
            except MgIndiaApiError as exc:
                logger.warning("Capability discovery skipped: %s", exc)
            self._logged_in = True

        return self._client

    async def poll(self, *, force_live: bool = False) -> PollOutcome:
        try:
            client = await self._ensure_client()
            use_saved = self._settings.prefer_saved_status and not force_live

            status: Status
            if use_saved:
                try:
                    status = await client.saved_status()
                    snap = _convert_status(status, client.server)
                    self._last_snapshot = snap
                    self._vehicle_info = _convert_vehicle(client.vehicle, self._settings.mg_vin)
                    return PollOutcome(
                        state="saved",
                        message="Connected (MG India saved cache — car was not woken)",
                        vehicle=self._vehicle_info,
                        capabilities=self._capabilities_info,
                        snapshot=snap,
                    )
                except MgIndiaApiError as exc:
                    logger.info("saved_status unavailable (%s); falling back to live poll", exc)

            status = await client.status(include_charge=True)
            snap = _convert_status(status, client.server)
            self._last_snapshot = snap
            self._vehicle_info = _convert_vehicle(client.vehicle, self._settings.mg_vin)
            return PollOutcome(
                state="connected",
                message=f"Live telemetry from MG India ({snap.server or 'auto'} server)",
                vehicle=self._vehicle_info,
                capabilities=self._capabilities_info,
                snapshot=snap,
            )
        except MgIndiaMfaRequired:
            self._logged_in = False
            return PollOutcome(
                state="mfa_required",
                message="MFA / SMS OTP is enabled on your MG India account. Disable it in the MG i-SMART app for unattended polling.",
                vehicle=self._vehicle_info,
                capabilities=self._capabilities_info,
                snapshot=self._last_snapshot,
            )
        except MgIndiaLoginRejected as exc:
            self._logged_in = False
            return PollOutcome(
                state="login_rejected",
                message=f"MG India login rejected: {exc}. Check MG_PHONE and MG_PASSWORD in mg_dashboard/.env.",
                vehicle=self._vehicle_info,
                capabilities=self._capabilities_info,
                snapshot=self._last_snapshot,
            )
        except MgIndiaVehicleUnreachable:
            return PollOutcome(
                state="unreachable",
                message="Vehicle did not wake up in time (weak signal or asleep). Showing last known reading.",
                vehicle=self._vehicle_info,
                capabilities=self._capabilities_info,
                snapshot=self._last_snapshot,
            )
        except MgIndiaApiError as exc:
            self._logged_in = False
            logger.warning("MG India API error: %s", exc)
            return PollOutcome(
                state="error",
                message=f"MG India API error: {exc}",
                vehicle=self._vehicle_info,
                capabilities=self._capabilities_info,
                snapshot=self._last_snapshot,
            )
        except Exception as exc:
            logger.exception("Unexpected error polling MG India API")
            return PollOutcome(
                state="error",
                message=f"Connection error: {exc}",
                vehicle=self._vehicle_info,
                capabilities=self._capabilities_info,
                snapshot=self._last_snapshot,
            )

    async def execute_control(self, action: str) -> ControlResult:
        if not self._settings.mg_enable_controls:
            return ControlResult(
                ok=False,
                action=action,
                message="Remote controls are disabled. Set MG_ENABLE_CONTROLS=true in .env to enable.",
            )
        try:
            client = await self._ensure_client()
            if action == "lock":
                await client.control_door_lock(True)
                msg = "Door lock command sent to MG India."
            elif action == "unlock":
                await client.control_door_lock(False)
                msg = "Door unlock command sent to MG India."
            elif action == "climate_on":
                await client.control_climate(True)
                msg = "AC ON command sent to MG India."
            elif action == "climate_off":
                await client.control_climate(False)
                msg = "AC OFF command sent to MG India."
            elif action == "find_my_car":
                await client.find_my_car()
                msg = "Find My Car command sent to MG India."
            else:
                return ControlResult(ok=False, action=action, message=f"Unsupported action: {action}")
            return ControlResult(ok=True, action=action, message=msg)
        except MgIndiaPinRequired:
            return ControlResult(
                ok=False,
                action=action,
                message="MG_CONTROL_PIN is required for this remote command.",
            )
        except MgIndiaCommandRefused as exc:
            return ControlResult(ok=False, action=action, message=f"Command refused by vehicle: {exc}")
        except MgIndiaCommandIndeterminate as exc:
            return ControlResult(
                ok=False,
                action=action,
                message=f"Command sent, but confirmation timed out: {exc}. Refresh status to verify.",
            )
        except MgIndiaApiError as exc:
            return ControlResult(ok=False, action=action, message=f"MG India API error: {exc}")

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None
        self._client = None
        self._logged_in = False
