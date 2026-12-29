"""FastAPI application serving the MG ZS EV India live web dashboard."""

from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import Settings, load_settings
from .db import TelemetryDB
from .manager import DashboardManager
from .models import ControlResult, DashboardStateResponse, EventEntry, HistoryPoint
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
