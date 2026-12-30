"""Pydantic schemas for normalized MG ZS EV India telemetry & API responses."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ConnectionState = Literal[
    "demo",
    "starting",
    "polling",
    "connected",
    "saved",
    "mfa_required",
    "login_rejected",
    "unreachable",
    "error",
]


class VehicleInfo(BaseModel):
    vin_masked: str
    name: str
    brand: str | None = "MG"
    model: str | None = "ZS EV"
    model_year: str | None = None
    color_name: str | None = None
    series: str | None = None


class CapabilitiesInfo(BaseModel):
    climate: bool = False
    door_lock: bool = False
    find_my_car: bool = False
    tailgate: bool = False
    sunroof: bool = False
    heated_seats: bool = False
    window_param_ids: list[int] = Field(default_factory=list)


class TyrePressures(BaseModel):
    front_left_psi: float | None = None
    front_right_psi: float | None = None
    rear_left_psi: float | None = None
    rear_right_psi: float | None = None
    monitor_status: int | None = None


class OpeningsStatus(BaseModel):
    locked: bool | None = None
    handbrake: bool | None = None
    driver_door_open: bool | None = None
    passenger_door_open: bool | None = None
    rear_left_door_open: bool | None = None
    rear_right_door_open: bool | None = None
    boot_open: bool | None = None
    bonnet_open: bool | None = None
    driver_window_open: bool | None = None
    passenger_window_open: bool | None = None
    rear_left_window_open: bool | None = None
    rear_right_window_open: bool | None = None
    sunroof_open: bool | None = None


class LightsStatus(BaseModel):
    side_lights_on: bool | None = None
    dipped_beam_on: bool | None = None
    main_beam_on: bool | None = None


class ChargeInfo(BaseModel):
    is_charging: bool = False
    is_plugged_in: bool = False
    charging_type: int | None = None
    charging_phase: int | None = None
    soc: float | None = None
    range_km: float | None = None
    charging_voltage: float | None = None
    charging_current: float | None = None
    charging_power_kw: float | None = None
    battery_energy_kwh: float | None = None
    total_battery_capacity_kwh: float | None = None
    working_voltage: float | None = None
    working_current: float | None = None
    charge_time_elapsed_s: int | None = None
    charge_time_remaining_min: int | None = None
    estimated_completion_time: int | None = None
    charging_pile_id: str | None = None
    charging_pile_supplier: str | None = None
    distance_since_last_charge_km: float | None = None
    power_usage_since_last_charge_kwh: float | None = None
    mileage_of_day_raw: int | None = None
    power_usage_of_day_raw: int | None = None
    last_charge_ending_power_kwh: float | None = None
    status_time: int | None = None


class GpsInfo(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    altitude_m: int | None = None
    heading_deg: int | None = None
    speed_kmh: float | None = None
    hdop: int | None = None
    satellites: int | None = None
    gps_status: str | None = None
    position_time: int | None = None


class TelemetrySnapshot(BaseModel):
    timestamp: int
    status_time: int | None = None
    is_saved: bool = False
    is_demo: bool = False
    server: str | None = None
    soc: float | None = None
    range_km: float | None = None
    odometer_km: float | None = None
    aux_battery_voltage: float | None = None
    interior_temperature: float | None = None
    exterior_temperature: float | None = None
    climate_running: bool | None = None
    is_moving: bool = False
    can_bus_active: bool | None = None
    power_mode_raw: int | None = None
    engine_status_raw: int | None = None
    front_left_seat_heat_level: int | None = None
    front_right_seat_heat_level: int | None = None
    current_journey_id: int | None = None
    current_journey_distance_raw: int | None = None
    vehicle_alerts: list[list[int]] = Field(default_factory=list)
    openings: OpeningsStatus = Field(default_factory=OpeningsStatus)
    tyres: TyrePressures = Field(default_factory=TyrePressures)
    lights: LightsStatus = Field(default_factory=LightsStatus)
    charge: ChargeInfo | None = None
    gps: GpsInfo | None = None


class HistoryPoint(BaseModel):
    timestamp: int
    soc: float | None = None
    range_km: float | None = None
    charging_power_kw: float | None = None
    aux_battery_voltage: float | None = None
    interior_temperature: float | None = None
    exterior_temperature: float | None = None
    odometer_km: float | None = None
    is_charging: bool = False
    speed_kmh: float | None = None
    is_demo: bool = False


class EventEntry(BaseModel):
    id: int | None = None
    timestamp: int
    level: str
    category: str
    message: str


class ControlResult(BaseModel):
    ok: bool
    action: str
    message: str
    demo: bool = False


class DashboardConfigInfo(BaseModel):
    demo_mode: bool
    controls_enabled: bool
    has_control_pin: bool
    prefer_saved_status: bool
    poll_interval_seconds: int
    manual_refresh_cooldown_seconds: int
    auth_enabled: bool
    server_mode: str
    reg_number: str = "MH-04-MN-6594"


class TripRecord(BaseModel):
    id: int
    journey_id: int | None = None
    title: str | None = None
    status: Literal["active", "completed"] = "completed"
    start_time: int
    end_time: int | None = None
    duration_min: float | None = None
    start_odometer_km: float | None = None
    end_odometer_km: float | None = None
    distance_km: float = 0.0
    start_soc: float | None = None
    end_soc: float | None = None
    soc_used_pct: float | None = None
    energy_used_kwh: float | None = None
    wh_per_km: float | None = None
    km_per_kwh: float | None = None
    avg_speed_kmh: float | None = None
    max_speed_kmh: float | None = None
    start_lat: float | None = None
    start_lon: float | None = None
    end_lat: float | None = None
    end_lon: float | None = None
    avg_interior_temp: float | None = None
    avg_exterior_temp: float | None = None
    climate_used: bool = False
    eco_score: int | None = None
    cost_inr: float | None = None
    petrol_saved_inr: float | None = None
    sample_count: int = 1
    is_demo: bool = False


class TripSummaryStats(BaseModel):
    trip_count: int = 0
    total_distance_km: float = 0.0
    total_duration_min: float = 0.0
    total_energy_kwh: float = 0.0
    avg_wh_per_km: float | None = None
    avg_km_per_kwh: float | None = None
    avg_eco_score: int | None = None
    total_cost_inr: float = 0.0
    total_petrol_saved_inr: float = 0.0


class LiveTripCounters(BaseModel):
    current_journey_id: int | None = None
    current_journey_distance_km: float | None = None
    distance_since_last_charge_km: float | None = None
    power_usage_since_last_charge_kwh: float | None = None
    since_last_charge_wh_per_km: float | None = None
    since_last_charge_km_per_kwh: float | None = None
    mileage_of_day_km: float | None = None
    power_usage_of_day_kwh: float | None = None


class TripsResponse(BaseModel):
    is_demo: bool
    tariff_inr_per_kwh: float
    petrol_price_inr_per_l: float
    petrol_kmpl_baseline: float
    summary: TripSummaryStats
    active_trip: TripRecord | None = None
    trips: list[TripRecord] = Field(default_factory=list)
    live_counters: LiveTripCounters = Field(default_factory=LiveTripCounters)


class ChargeSessionRecord(BaseModel):
    id: int
    status: Literal["active", "completed"] = "completed"
    start_time: int
    end_time: int | None = None
    duration_min: float | None = None
    start_soc: float | None = None
    end_soc: float | None = None
    soc_added_pct: float | None = None
    energy_added_kwh: float = 0.0
    avg_power_kw: float | None = None
    peak_power_kw: float | None = None
    charging_type: int | None = None
    charger_name: str | None = None
    odometer_km: float | None = None
    cost_inr: float = 0.0
    is_demo: bool = False


class ChargeSummaryStats(BaseModel):
    session_count: int = 0
    total_energy_kwh: float = 0.0
    total_duration_min: float = 0.0
    avg_power_kw: float | None = None
    total_cost_inr: float = 0.0
    month_charge_cost_inr: float = 0.0
    month_energy_kwh: float = 0.0
    month_petrol_equiv_inr: float = 0.0
    month_net_savings_inr: float = 0.0


class ChargeSessionsResponse(BaseModel):
    is_demo: bool
    tariff_inr_per_kwh: float
    petrol_price_inr_per_l: float
    petrol_kmpl_baseline: float
    actual_wh_per_km: float | None = None
    summary: ChargeSummaryStats
    active_session: ChargeSessionRecord | None = None
    sessions: list[ChargeSessionRecord] = Field(default_factory=list)


class DashboardStateResponse(BaseModel):
    connection_state: ConnectionState
    status_message: str
    last_updated: int | None = None
    next_poll_at: int | None = None
    manual_cooldown_remaining_s: int = 0
    vehicle: VehicleInfo
    capabilities: CapabilitiesInfo
    telemetry: TelemetrySnapshot | None = None
    config: DashboardConfigInfo
    active_subscribers: int = 0
    recent_events: list[EventEntry] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
