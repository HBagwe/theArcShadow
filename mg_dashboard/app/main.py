"""FastAPI application serving the MG ZS EV India live web dashboard."""

from __future__ import annotations

import csv
import io
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import Settings, load_settings
from .db import TelemetryDB
from .manager import DashboardManager
from .models import (
    ChargeSessionsResponse,
    ControlResult,
    DashboardStateResponse,
    EventEntry,
    HistoryPoint,
    TripRecord,
    TripsResponse,
)
from .provider import TelemetryProvider

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
AUTH_COOKIE_NAME = "mg_dash_token"
ALLOWED_ACTIONS = {"lock", "unlock", "climate_on", "climate_off", "find_my_car"}


class LoginRequest(BaseModel):
    token: str


class ScenarioRequest(BaseModel):
    scenario: str


def _extract_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def create_app(
    settings: Settings | None = None,
    provider: TelemetryProvider | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    db = TelemetryDB(cfg.db_path, retention_days=cfg.history_retention_days)
    manager = DashboardManager(cfg, db, provider=provider)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await manager.start()
        try:
            yield
        finally:
            await manager.stop()

    app = FastAPI(
        title="MG ZS EV India Live Dashboard",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.db = db
    app.state.manager = manager

    def require_auth(request: Request) -> None:
        if not cfg.auth_enabled:
            return
        supplied = _extract_token(request)
        if not supplied or not secrets.compare_digest(supplied, cfg.dashboard_access_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Dashboard access passcode required.",
            )

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "mode": "demo" if manager.provider.is_demo else "live",
            "auth_enabled": cfg.auth_enabled,
        }

    @app.get("/api/auth/status")
    async def auth_status(request: Request) -> dict[str, bool]:
        if not cfg.auth_enabled:
            return {"auth_enabled": False, "authenticated": True}
        supplied = _extract_token(request)
        authenticated = bool(supplied and secrets.compare_digest(supplied, cfg.dashboard_access_token))
        return {"auth_enabled": True, "authenticated": authenticated}

    @app.post("/api/auth/login")
    async def auth_login(payload: LoginRequest, response: Response) -> dict[str, bool]:
        if not cfg.auth_enabled:
            return {"ok": True, "authenticated": True}
        if not secrets.compare_digest(payload.token.strip(), cfg.dashboard_access_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid dashboard passcode.",
            )
        response.set_cookie(
            key=AUTH_COOKIE_NAME,
            value=cfg.dashboard_access_token,
            httponly=True,
            samesite="lax",
            secure=cfg.cookie_secure,
            max_age=30 * 86400,
            path="/",
        )
        return {"ok": True, "authenticated": True}

    @app.post("/api/auth/logout")
    async def auth_logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(AUTH_COOKIE_NAME, path="/")
        return {"ok": True}

    @app.get("/api/state", response_model=DashboardStateResponse, dependencies=[Depends(require_auth)])
    async def get_state() -> DashboardStateResponse:
        return manager.current_state()

    @app.get("/api/history", response_model=list[HistoryPoint], dependencies=[Depends(require_auth)])
    async def get_history(
        hours: int = Query(default=24, ge=1, le=24 * 30),
        limit: int = Query(default=500, ge=10, le=2000),
    ) -> list[HistoryPoint]:
        return db.get_history(hours=hours, is_demo=manager.provider.is_demo, limit=limit)

    @app.get("/api/events", response_model=list[EventEntry], dependencies=[Depends(require_auth)])
    async def get_events(limit: int = Query(default=25, ge=1, le=200)) -> list[EventEntry]:
        return db.get_events(limit=limit)

    @app.get("/api/trips", response_model=TripsResponse, dependencies=[Depends(require_auth)])
    async def get_trips(
        days: int = Query(default=30, ge=1, le=3650),
        limit: int = Query(default=50, ge=1, le=500),
    ) -> TripsResponse:
        return manager.get_trips_response(days=days, limit=limit)

    @app.get("/api/trips/export.csv", dependencies=[Depends(require_auth)])
    async def export_trips_csv(days: int = Query(default=365, ge=1, le=3650)) -> Response:
        data = manager.get_trips_response(days=days, limit=500)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "id", "title", "start_time", "end_time", "duration_min",
            "distance_km", "start_odometer_km", "end_odometer_km",
            "start_soc", "end_soc", "soc_used_pct", "energy_used_kwh",
            "wh_per_km", "km_per_kwh", "avg_speed_kmh", "max_speed_kmh",
            "eco_score", "cost_inr", "petrol_saved_inr", "climate_used",
            "start_lat", "start_lon", "end_lat", "end_lon",
        ])
        for t in data.trips:
            writer.writerow([
                t.id,
                t.title or "",
                datetime.fromtimestamp(t.start_time).isoformat(timespec="seconds"),
                datetime.fromtimestamp(t.end_time).isoformat(timespec="seconds") if t.end_time else "",
                t.duration_min if t.duration_min is not None else "",
                t.distance_km,
                t.start_odometer_km if t.start_odometer_km is not None else "",
                t.end_odometer_km if t.end_odometer_km is not None else "",
                t.start_soc if t.start_soc is not None else "",
                t.end_soc if t.end_soc is not None else "",
                t.soc_used_pct if t.soc_used_pct is not None else "",
                t.energy_used_kwh if t.energy_used_kwh is not None else "",
                t.wh_per_km if t.wh_per_km is not None else "",
                t.km_per_kwh if t.km_per_kwh is not None else "",
                t.avg_speed_kmh if t.avg_speed_kmh is not None else "",
                t.max_speed_kmh if t.max_speed_kmh is not None else "",
                t.eco_score if t.eco_score is not None else "",
                t.cost_inr if t.cost_inr is not None else "",
                t.petrol_saved_inr if t.petrol_saved_inr is not None else "",
                "yes" if t.climate_used else "no",
                t.start_lat if t.start_lat is not None else "",
                t.start_lon if t.start_lon is not None else "",
                t.end_lat if t.end_lat is not None else "",
                t.end_lon if t.end_lon is not None else "",
            ])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="mg_zs_ev_trips.csv"'},
        )

    @app.get("/api/trips/{trip_id}", response_model=TripRecord, dependencies=[Depends(require_auth)])
    async def get_trip_detail(trip_id: int) -> TripRecord:
        trip = db.get_trip_by_id(
            trip_id,
            tariff_inr_per_kwh=cfg.ev_tariff_inr_per_kwh,
            petrol_price_inr_per_l=cfg.petrol_price_inr_per_l,
            petrol_kmpl_baseline=cfg.petrol_kmpl_baseline,
        )
        if trip is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
        return trip

    @app.delete("/api/trips/{trip_id}", dependencies=[Depends(require_auth)])
    async def delete_trip(trip_id: int) -> dict[str, bool]:
        if not db.delete_trip(trip_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found.")
        return {"ok": True}

    @app.get("/api/charges", response_model=ChargeSessionsResponse, dependencies=[Depends(require_auth)])
    async def get_charges(
        days: int = Query(default=30, ge=1, le=3650),
        limit: int = Query(default=50, ge=1, le=500),
    ) -> ChargeSessionsResponse:
        return manager.get_charge_sessions_response(days=days, limit=limit)

    @app.get("/api/charges/export.csv", dependencies=[Depends(require_auth)])
    async def export_charges_csv(days: int = Query(default=365, ge=1, le=3650)) -> Response:
        data = manager.get_charge_sessions_response(days=days, limit=500)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "id", "start_time", "end_time", "duration_min",
            "start_soc", "end_soc", "soc_added_pct", "energy_added_kwh",
            "avg_power_kw", "peak_power_kw", "charger_name", "odometer_km", "cost_inr",
        ])
        for s in data.sessions:
            writer.writerow([
                s.id,
                datetime.fromtimestamp(s.start_time).isoformat(timespec="seconds"),
                datetime.fromtimestamp(s.end_time).isoformat(timespec="seconds") if s.end_time else "",
                s.duration_min if s.duration_min is not None else "",
                s.start_soc if s.start_soc is not None else "",
                s.end_soc if s.end_soc is not None else "",
                s.soc_added_pct if s.soc_added_pct is not None else "",
                s.energy_added_kwh,
                s.avg_power_kw if s.avg_power_kw is not None else "",
                s.peak_power_kw if s.peak_power_kw is not None else "",
                s.charger_name or "",
                s.odometer_km if s.odometer_km is not None else "",
                s.cost_inr,
            ])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="mg_zs_ev_charges.csv"'},
        )

    @app.delete("/api/charges/{session_id}", dependencies=[Depends(require_auth)])
    async def delete_charge(session_id: int) -> dict[str, bool]:
        if not db.delete_charge_session(session_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Charge session not found.")
        return {"ok": True}

    @app.get("/api/stream", dependencies=[Depends(require_auth)])
    async def stream_events() -> StreamingResponse:
        return StreamingResponse(
            manager.subscribe(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/refresh", dependencies=[Depends(require_auth)])
    async def refresh_now() -> dict[str, Any]:
        ok, message, state = await manager.manual_refresh()
        return {"ok": ok, "message": message, "state": state.model_dump()}

    @app.post("/api/control/{action}", response_model=ControlResult, dependencies=[Depends(require_auth)])
    async def run_control(action: str) -> ControlResult:
        if action not in ALLOWED_ACTIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown action '{action}'. Allowed: {sorted(ALLOWED_ACTIONS)}",
            )
        return await manager.execute_control(action)

    @app.post("/api/demo/scenario", dependencies=[Depends(require_auth)])
    async def set_demo_scenario(payload: ScenarioRequest) -> DashboardStateResponse:
        try:
            return await manager.set_demo_scenario(payload.scenario)
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
