"""Configuration loaded from environment variables / mg_dashboard/.env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

if ENV_FILE.exists():
    load_dotenv(ENV_FILE, override=False)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(value: str | None, default: int, *, minimum: int | None = None) -> int:
    try:
        parsed = int(value.strip()) if value is not None and value.strip() != "" else default
    except ValueError:
        parsed = default
    if minimum is not None:
        parsed = max(minimum, parsed)
    return parsed


def _as_float(value: str | None, default: float, *, minimum: float | None = None) -> float:
    try:
        parsed = float(value.strip()) if value is not None and value.strip() != "" else default
    except ValueError:
        parsed = default
    if minimum is not None:
        parsed = max(minimum, parsed)
    return parsed


@dataclass(frozen=True)
class Settings:
    demo_mode: bool
    mg_phone: str
    mg_password: str
    mg_vin: str | None
    mg_server: str
    mg_control_pin: str
    mg_enable_controls: bool
    poll_interval_seconds: int
    prefer_saved_status: bool
    manual_refresh_cooldown_seconds: int
    status_timeout_seconds: float
    demo_tick_seconds: float
    host: str
    port: int
    dashboard_access_token: str
    cookie_secure: bool
    db_path: Path
    history_retention_days: int
    ev_tariff_inr_per_kwh: float = 8.0
    petrol_price_inr_per_l: float = 104.0
    petrol_kmpl_baseline: float = 12.0
    reg_number: str = "MH-04-MN-6594"

    @property
    def has_mg_credentials(self) -> bool:
        return bool(self.mg_phone and self.mg_password)

    @property
    def effective_demo_mode(self) -> bool:
        return self.demo_mode or not self.has_mg_credentials

    @property
    def has_control_pin(self) -> bool:
        return bool(self.mg_control_pin)

    @property
    def auth_enabled(self) -> bool:
        return bool(self.dashboard_access_token)


def load_settings() -> Settings:
    raw_db_path = os.getenv("DB_PATH", "data/telemetry.db").strip() or "data/telemetry.db"
    db_path = Path(raw_db_path)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    mg_server = os.getenv("MG_SERVER", "auto").strip().lower() or "auto"
    if mg_server not in {"auto", "new", "old"}:
        mg_server = "auto"

    mg_vin = os.getenv("MG_VIN", "").strip() or None

    return Settings(
        demo_mode=_as_bool(os.getenv("DEMO_MODE"), default=True),
        mg_phone=os.getenv("MG_PHONE", "").strip(),
        mg_password=os.getenv("MG_PASSWORD", ""),
        mg_vin=mg_vin,
        mg_server=mg_server,
        mg_control_pin=os.getenv("MG_CONTROL_PIN", "").strip(),
        mg_enable_controls=_as_bool(os.getenv("MG_ENABLE_CONTROLS"), default=False),
        poll_interval_seconds=_as_int(os.getenv("POLL_INTERVAL_SECONDS"), 300, minimum=60),
        prefer_saved_status=_as_bool(os.getenv("PREFER_SAVED_STATUS"), default=False),
        manual_refresh_cooldown_seconds=_as_int(
            os.getenv("MANUAL_REFRESH_COOLDOWN_SECONDS"), 20, minimum=5
        ),
        status_timeout_seconds=_as_float(os.getenv("STATUS_TIMEOUT_SECONDS"), 45.0, minimum=10.0),
        demo_tick_seconds=_as_float(os.getenv("DEMO_TICK_SECONDS"), 3.0, minimum=1.0),
        host=os.getenv("HOST", "0.0.0.0").strip() or "0.0.0.0",
        port=_as_int(os.getenv("PORT"), 8080, minimum=1),
        dashboard_access_token=os.getenv("DASHBOARD_ACCESS_TOKEN", "").strip(),
        cookie_secure=_as_bool(os.getenv("COOKIE_SECURE"), default=False),
        db_path=db_path,
        history_retention_days=_as_int(os.getenv("HISTORY_RETENTION_DAYS"), 30, minimum=1),
        ev_tariff_inr_per_kwh=_as_float(os.getenv("EV_TARIFF_INR_PER_KWH"), 8.0, minimum=0.0),
        petrol_price_inr_per_l=_as_float(os.getenv("PETROL_PRICE_INR_PER_L"), 104.0, minimum=0.0),
        petrol_kmpl_baseline=_as_float(os.getenv("PETROL_KMPL_BASELINE"), 12.0, minimum=1.0),
        reg_number=os.getenv("MG_REG_NUMBER", "MH-04-MN-6594").strip() or "MH-04-MN-6594",
    )
