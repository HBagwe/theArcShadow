"""SQLite storage for MG ZS EV telemetry history and dashboard event log."""

from __future__ import annotations

from contextlib import closing
import math
import sqlite3
import threading
import time
from pathlib import Path

from .models import EventEntry, HistoryPoint, TelemetrySnapshot


class TelemetryDB:
    """Thread-safe SQLite store for telemetry snapshots and event logs."""

    def __init__(self, db_path: Path, retention_days: int = 30) -> None:
        self.db_path = db_path
        self.retention_days = max(1, retention_days)
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, closing(self._connect()) as conn, conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp INTEGER NOT NULL,
                    soc REAL,
                    range_km REAL,
                    charging_power_kw REAL,
                    aux_battery_voltage REAL,
                    interior_temperature REAL,
                    exterior_temperature REAL,
                    odometer_km REAL,
                    is_charging INTEGER NOT NULL DEFAULT 0,
                    speed_kmh REAL,
                    is_demo INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_telemetry_ts_demo
                    ON telemetry_history(is_demo, timestamp);

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp INTEGER NOT NULL,
                    level TEXT NOT NULL,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_ts
                    ON events(timestamp DESC);
                """
            )

    def record_snapshot(self, snap: TelemetrySnapshot) -> None:
        charge_power = snap.charge.charging_power_kw if snap.charge else None
        is_charging = 1 if (snap.charge and snap.charge.is_charging) else 0
        speed_kmh = snap.gps.speed_kmh if snap.gps else None
        with self._lock, closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO telemetry_history (
                    timestamp, soc, range_km, charging_power_kw,
                    aux_battery_voltage, interior_temperature, exterior_temperature,
                    odometer_km, is_charging, speed_kmh, is_demo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap.timestamp,
                    snap.soc,
                    snap.range_km,
                    charge_power,
                    snap.aux_battery_voltage,
                    snap.interior_temperature,
                    snap.exterior_temperature,
                    snap.odometer_km,
                    is_charging,
                    speed_kmh,
                    1 if snap.is_demo else 0,
                ),
            )

    def record_event(self, level: str, category: str, message: str, timestamp: int | None = None) -> EventEntry:
        ts = timestamp if timestamp is not None else int(time.time())
        with self._lock, closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO events (timestamp, level, category, message) VALUES (?, ?, ?, ?)",
                (ts, level, category, message),
            )
            event_id = int(cursor.lastrowid)
        return EventEntry(id=event_id, timestamp=ts, level=level, category=category, message=message)

    def get_history(self, *, hours: int = 24, is_demo: bool = False, limit: int = 500) -> list[HistoryPoint]:
        hours = max(1, min(hours, 24 * 90))
        limit = max(10, min(limit, 2000))
        cutoff = int(time.time()) - hours * 3600
        with self._lock, closing(self._connect()) as conn, conn:
            rows = conn.execute(
                """
                SELECT timestamp, soc, range_km, charging_power_kw,
                       aux_battery_voltage, interior_temperature, exterior_temperature,
                       odometer_km, is_charging, speed_kmh, is_demo
                FROM telemetry_history
                WHERE is_demo = ? AND timestamp >= ?
                ORDER BY timestamp ASC
                LIMIT ?
                """,
                (1 if is_demo else 0, cutoff, limit),
            ).fetchall()
        return [
            HistoryPoint(
                timestamp=int(r["timestamp"]),
                soc=r["soc"],
                range_km=r["range_km"],
                charging_power_kw=r["charging_power_kw"],
                aux_battery_voltage=r["aux_battery_voltage"],
                interior_temperature=r["interior_temperature"],
                exterior_temperature=r["exterior_temperature"],
                odometer_km=r["odometer_km"],
                is_charging=bool(r["is_charging"]),
                speed_kmh=r["speed_kmh"],
                is_demo=bool(r["is_demo"]),
            )
            for r in rows
        ]

    def get_events(self, limit: int = 25) -> list[EventEntry]:
        limit = max(1, min(limit, 200))
        with self._lock, closing(self._connect()) as conn, conn:
            rows = conn.execute(
                """
                SELECT id, timestamp, level, category, message
                FROM events
                ORDER BY timestamp DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            EventEntry(
                id=int(r["id"]),
                timestamp=int(r["timestamp"]),
                level=str(r["level"]),
                category=str(r["category"]),
                message=str(r["message"]),
            )
            for r in rows
        ]

    def prune_old_records(self) -> None:
        cutoff = int(time.time()) - self.retention_days * 86400
        with self._lock, closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM telemetry_history WHERE timestamp < ?", (cutoff,))
            conn.execute("DELETE FROM events WHERE timestamp < ?", (cutoff,))

    def seed_demo_history_if_empty(self) -> None:
        """Populate 24h of realistic MG ZS EV demo history if none exists yet."""
        now = int(time.time())
        with self._lock, closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM telemetry_history WHERE is_demo = 1"
            ).fetchone()
            if row and int(row["cnt"]) > 0:
                return

            rows_to_insert = []
            steps = 72  # every 20 minutes over 24 hours
            odo_base = 18420.0
            for i in range(steps):
                t = now - (steps - i) * 1200
                # Simulate: morning drive (drop 82->54), office parked, evening commute (54->38),
                # home 7.4kW AC charge ramping back up (38->78)
                if i < 16:
                    soc = 82.0 - i * 1.75
                    power = 0.0
                    is_chg = 0
                    speed = 34.0 + 14.0 * math.sin(i * 0.8)
                    odo = odo_base + i * 2.4
                elif i < 36:
                    soc = 54.0 - (i - 16) * 0.05
                    power = 0.0
                    is_chg = 0
                    speed = 0.0
                    odo = odo_base + 16 * 2.4
                elif i < 48:
                    soc = 53.0 - (i - 36) * 1.25
                    power = 0.0
                    is_chg = 0
                    speed = 28.0 + 10.0 * math.cos(i * 0.6)
                    odo = odo_base + 16 * 2.4 + (i - 36) * 1.9
                else:
                    soc = min(78.0, 38.0 + (i - 48) * 1.72)
                    is_chg = 1 if soc < 78.0 else 0
                    power = 7.18 + 0.18 * math.sin(i * 0.4) if is_chg else 0.0
                    speed = 0.0
                    odo = odo_base + 16 * 2.4 + 12 * 1.9

                range_km = round(soc * 3.85, 1)
                aux_v = round(13.85 if is_chg else 12.68 + 0.12 * math.sin(i * 0.35), 2)
                ext_t = round(29.5 + 3.8 * math.sin((i / steps) * math.pi * 2 - 1.1), 1)
                int_t = round(24.0 + 2.1 * math.sin((i / steps) * math.pi * 2 - 0.8) - (1.8 if is_chg else 0), 1)
                rows_to_insert.append(
                    (
                        t,
                        round(soc, 1),
                        range_km,
                        round(power, 2),
                        aux_v,
                        int_t,
                        ext_t,
                        round(odo, 1),
                        is_chg,
                        round(speed, 1),
                        1,
                    )
                )

            conn.executemany(
                """
                INSERT INTO telemetry_history (
                    timestamp, soc, range_km, charging_power_kw,
                    aux_battery_voltage, interior_temperature, exterior_temperature,
                    odometer_km, is_charging, speed_kmh, is_demo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows_to_insert,
            )
