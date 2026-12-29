"""SQLite storage for MG ZS EV telemetry history and dashboard event log."""

from __future__ import annotations

from contextlib import closing
import math
import sqlite3
import threading
import time
from pathlib import Path

from .models import (
    ChargeSessionRecord,
    ChargeSummaryStats,
    EventEntry,
    HistoryPoint,
    TelemetrySnapshot,
    TripRecord,
    TripSummaryStats,
)


DEFAULT_BATTERY_KWH = 50.3


def compute_eco_score(wh_per_km: float | None) -> int | None:
    """Compute a 0–100 Eco-Drive score anchored to MG ZS EV real-world efficiency (~145 Wh/km)."""
    if wh_per_km is None or wh_per_km <= 40 or wh_per_km > 600:
        return None
    # 115 Wh/km or better -> 100; 145 Wh/km -> ~82; 185 Wh/km -> ~58; 245+ Wh/km -> ~20
    score = 100.0 - (wh_per_km - 115.0) * 0.62
    return int(round(max(15.0, min(100.0, score))))


def compute_trip_metrics(
    *,
    distance_km: float,
    duration_min: float | None,
    start_soc: float | None,
    end_soc: float | None,
    energy_used_kwh: float | None,
    avg_speed_kmh: float | None,
    tariff_inr_per_kwh: float = 8.0,
    petrol_price_inr_per_l: float = 104.0,
    petrol_kmpl_baseline: float = 12.0,
) -> dict[str, float | int | None]:
    soc_used: float | None = None
    if start_soc is not None and end_soc is not None:
        diff = round(start_soc - end_soc, 1)
        soc_used = diff if diff >= 0 else 0.0

    energy = energy_used_kwh
    if energy is None and soc_used is not None and soc_used > 0:
        energy = round(soc_used / 100.0 * DEFAULT_BATTERY_KWH, 2)
    elif energy is not None and energy < 0:
        energy = 0.0

    wh_per_km: float | None = None
    km_per_kwh: float | None = None
    if distance_km >= 0.3 and energy is not None and energy > 0.05:
        wh_per_km = round(energy * 1000.0 / distance_km, 0)
        km_per_kwh = round(distance_km / energy, 2)

    computed_avg_speed = avg_speed_kmh
    if (computed_avg_speed is None or computed_avg_speed <= 0) and distance_km >= 0.3 and duration_min and duration_min >= 1.0:
        computed_avg_speed = round(distance_km / (duration_min / 60.0), 1)

    cost_inr = round(energy * tariff_inr_per_kwh, 2) if energy is not None else None
    petrol_cost = (distance_km / max(petrol_kmpl_baseline, 1.0)) * petrol_price_inr_per_l
    petrol_saved = round(petrol_cost - (cost_inr or 0.0), 2) if distance_km > 0 else None

    return {
        "soc_used_pct": soc_used,
        "energy_used_kwh": round(energy, 2) if energy is not None else None,
        "wh_per_km": wh_per_km,
        "km_per_kwh": km_per_kwh,
        "avg_speed_kmh": computed_avg_speed,
        "eco_score": compute_eco_score(wh_per_km),
        "cost_inr": cost_inr,
        "petrol_saved_inr": petrol_saved,
    }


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

                CREATE TABLE IF NOT EXISTS trips (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    journey_id INTEGER,
                    title TEXT,
                    status TEXT NOT NULL DEFAULT 'completed',
                    start_time INTEGER NOT NULL,
                    end_time INTEGER,
                    start_odometer_km REAL,
                    end_odometer_km REAL,
                    distance_km REAL NOT NULL DEFAULT 0.0,
                    start_soc REAL,
                    end_soc REAL,
                    start_energy_kwh REAL,
                    end_energy_kwh REAL,
                    energy_used_kwh REAL,
                    max_speed_kmh REAL,
                    speed_sum REAL NOT NULL DEFAULT 0.0,
                    speed_count INTEGER NOT NULL DEFAULT 0,
                    start_lat REAL,
                    start_lon REAL,
                    end_lat REAL,
                    end_lon REAL,
                    int_temp_sum REAL NOT NULL DEFAULT 0.0,
                    int_temp_count INTEGER NOT NULL DEFAULT 0,
                    ext_temp_sum REAL NOT NULL DEFAULT 0.0,
                    ext_temp_count INTEGER NOT NULL DEFAULT 0,
                    climate_used INTEGER NOT NULL DEFAULT 0,
                    sample_count INTEGER NOT NULL DEFAULT 1,
                    is_demo INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_trips_demo_start
                    ON trips(is_demo, start_time DESC);

                CREATE TABLE IF NOT EXISTS charge_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL DEFAULT 'completed',
                    start_time INTEGER NOT NULL,
                    end_time INTEGER,
                    start_soc REAL,
                    end_soc REAL,
                    start_energy_kwh REAL,
                    end_energy_kwh REAL,
                    energy_added_kwh REAL NOT NULL DEFAULT 0.0,
                    power_sum REAL NOT NULL DEFAULT 0.0,
                    power_count INTEGER NOT NULL DEFAULT 0,
                    peak_power_kw REAL,
                    charging_type INTEGER,
                    charger_name TEXT,
                    odometer_km REAL,
                    is_demo INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_charges_demo_start
                    ON charge_sessions(is_demo, start_time DESC);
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

    def _row_to_trip(
        self,
        row: sqlite3.Row,
        *,
        tariff_inr_per_kwh: float = 8.0,
        petrol_price_inr_per_l: float = 104.0,
        petrol_kmpl_baseline: float = 12.0,
    ) -> TripRecord:
        start_time = int(row["start_time"])
        end_time = int(row["end_time"]) if row["end_time"] is not None else None
        duration_min: float | None = None
        if end_time is not None and end_time >= start_time:
            duration_min = round((end_time - start_time) / 60.0, 1)

        distance_km = round(float(row["distance_km"] or 0.0), 1)
        speed_count = int(row["speed_count"] or 0)
        avg_speed = round(float(row["speed_sum"]) / speed_count, 1) if speed_count > 0 else None
        int_cnt = int(row["int_temp_count"] or 0)
        ext_cnt = int(row["ext_temp_count"] or 0)
        avg_int = round(float(row["int_temp_sum"]) / int_cnt, 1) if int_cnt > 0 else None
        avg_ext = round(float(row["ext_temp_sum"]) / ext_cnt, 1) if ext_cnt > 0 else None

        metrics = compute_trip_metrics(
            distance_km=distance_km,
            duration_min=duration_min,
            start_soc=row["start_soc"],
            end_soc=row["end_soc"],
            energy_used_kwh=row["energy_used_kwh"],
            avg_speed_kmh=avg_speed,
            tariff_inr_per_kwh=tariff_inr_per_kwh,
            petrol_price_inr_per_l=petrol_price_inr_per_l,
            petrol_kmpl_baseline=petrol_kmpl_baseline,
        )
        return TripRecord(
            id=int(row["id"]),
            journey_id=row["journey_id"],
            title=row["title"],
            status="active" if row["status"] == "active" else "completed",
            start_time=start_time,
            end_time=end_time,
            duration_min=duration_min,
            start_odometer_km=row["start_odometer_km"],
            end_odometer_km=row["end_odometer_km"],
            distance_km=distance_km,
            start_soc=row["start_soc"],
            end_soc=row["end_soc"],
            soc_used_pct=metrics["soc_used_pct"],  # type: ignore[arg-type]
            energy_used_kwh=metrics["energy_used_kwh"],  # type: ignore[arg-type]
            wh_per_km=metrics["wh_per_km"],  # type: ignore[arg-type]
            km_per_kwh=metrics["km_per_kwh"],  # type: ignore[arg-type]
            avg_speed_kmh=metrics["avg_speed_kmh"],  # type: ignore[arg-type]
            max_speed_kmh=row["max_speed_kmh"],
            start_lat=row["start_lat"],
            start_lon=row["start_lon"],
            end_lat=row["end_lat"],
            end_lon=row["end_lon"],
            avg_interior_temp=avg_int,
            avg_exterior_temp=avg_ext,
            climate_used=bool(row["climate_used"]),
            eco_score=metrics["eco_score"],  # type: ignore[arg-type]
            cost_inr=metrics["cost_inr"],  # type: ignore[arg-type]
            petrol_saved_inr=metrics["petrol_saved_inr"],  # type: ignore[arg-type]
            sample_count=int(row["sample_count"] or 1),
            is_demo=bool(row["is_demo"]),
        )

    def get_active_trip_row(self, *, is_demo: bool) -> sqlite3.Row | None:
        with self._lock, closing(self._connect()) as conn, conn:
            return conn.execute(
                """
                SELECT * FROM trips
                WHERE is_demo = ? AND status = 'active'
                ORDER BY start_time DESC, id DESC
                LIMIT 1
                """,
                (1 if is_demo else 0,),
            ).fetchone()

    def start_trip(self, snap: TelemetrySnapshot, *, title: str | None = None) -> int:
        gps = snap.gps
        charge = snap.charge
        energy = charge.battery_energy_kwh if charge else None
        speed = gps.speed_kmh if (gps and gps.speed_kmh is not None and gps.speed_kmh > 0.5) else None
        with self._lock, closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO trips (
                    journey_id, title, status, start_time, end_time,
                    start_odometer_km, end_odometer_km, distance_km,
                    start_soc, end_soc, start_energy_kwh, end_energy_kwh, energy_used_kwh,
                    max_speed_kmh, speed_sum, speed_count,
                    start_lat, start_lon, end_lat, end_lon,
                    int_temp_sum, int_temp_count, ext_temp_sum, ext_temp_count,
                    climate_used, sample_count, is_demo
                ) VALUES (?, ?, 'active', ?, ?, ?, ?, 0.0, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    snap.current_journey_id,
                    title,
                    snap.timestamp,
                    snap.timestamp,
                    snap.odometer_km,
                    snap.odometer_km,
                    snap.soc,
                    snap.soc,
                    energy,
                    energy,
                    speed,
                    speed or 0.0,
                    1 if speed is not None else 0,
                    gps.latitude if gps else None,
                    gps.longitude if gps else None,
                    gps.latitude if gps else None,
                    gps.longitude if gps else None,
                    snap.interior_temperature or 0.0,
                    1 if snap.interior_temperature is not None else 0,
                    snap.exterior_temperature or 0.0,
                    1 if snap.exterior_temperature is not None else 0,
                    1 if snap.climate_running else 0,
                    1 if snap.is_demo else 0,
                ),
            )
            return int(cur.lastrowid)

    def update_active_trip(self, trip_id: int, snap: TelemetrySnapshot, *, complete: bool = False) -> None:
        gps = snap.gps
        charge = snap.charge
        cur_energy = charge.battery_energy_kwh if charge else None
        speed = gps.speed_kmh if (gps and gps.speed_kmh is not None and gps.speed_kmh > 0.5) else None
        with self._lock, closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
            if row is None:
                return

            start_odo = row["start_odometer_km"]
            end_odo = snap.odometer_km if snap.odometer_km is not None else row["end_odometer_km"]
            distance_km = float(row["distance_km"] or 0.0)
            if start_odo is not None and end_odo is not None and end_odo >= start_odo:
                distance_km = round(end_odo - start_odo, 2)

            start_energy = row["start_energy_kwh"]
            end_energy = cur_energy if cur_energy is not None else row["end_energy_kwh"]
            energy_used = row["energy_used_kwh"]
            if start_energy is not None and end_energy is not None and start_energy >= end_energy:
                energy_used = round(start_energy - end_energy, 2)
            elif row["start_soc"] is not None and snap.soc is not None and row["start_soc"] >= snap.soc:
                energy_used = round((row["start_soc"] - snap.soc) / 100.0 * DEFAULT_BATTERY_KWH, 2)

            prev_max = row["max_speed_kmh"]
            max_speed = prev_max
            if speed is not None and (prev_max is None or speed > prev_max):
                max_speed = round(speed, 1)

            speed_sum = float(row["speed_sum"] or 0.0) + (speed or 0.0)
            speed_count = int(row["speed_count"] or 0) + (1 if speed is not None else 0)
            int_sum = float(row["int_temp_sum"] or 0.0) + (snap.interior_temperature or 0.0)
            int_cnt = int(row["int_temp_count"] or 0) + (1 if snap.interior_temperature is not None else 0)
            ext_sum = float(row["ext_temp_sum"] or 0.0) + (snap.exterior_temperature or 0.0)
            ext_cnt = int(row["ext_temp_count"] or 0) + (1 if snap.exterior_temperature is not None else 0)

            end_lat = gps.latitude if (gps and gps.latitude is not None) else row["end_lat"]
            end_lon = gps.longitude if (gps and gps.longitude is not None) else row["end_lon"]
            start_lat = row["start_lat"] if row["start_lat"] is not None else end_lat
            start_lon = row["start_lon"] if row["start_lon"] is not None else end_lon

            # Drop tiny noise trips if finalizing under 0.2 km.
            if complete and distance_km < 0.2:
                conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
                return

            conn.execute(
                """
                UPDATE trips SET
                    status = ?,
                    end_time = ?,
                    end_odometer_km = ?,
                    distance_km = ?,
                    end_soc = COALESCE(?, end_soc),
                    end_energy_kwh = ?,
                    energy_used_kwh = ?,
                    max_speed_kmh = ?,
                    speed_sum = ?,
                    speed_count = ?,
                    start_lat = ?,
                    start_lon = ?,
                    end_lat = ?,
                    end_lon = ?,
                    int_temp_sum = ?,
                    int_temp_count = ?,
                    ext_temp_sum = ?,
                    ext_temp_count = ?,
                    climate_used = ?,
                    sample_count = sample_count + 1
                WHERE id = ?
                """,
                (
                    "completed" if complete else "active",
                    snap.timestamp,
                    end_odo,
                    distance_km,
                    snap.soc,
                    end_energy,
                    energy_used,
                    max_speed,
                    speed_sum,
                    speed_count,
                    start_lat,
                    start_lon,
                    end_lat,
                    end_lon,
                    int_sum,
                    int_cnt,
                    ext_sum,
                    ext_cnt,
                    1 if (row["climate_used"] or snap.climate_running) else 0,
                    trip_id,
                ),
            )

    def record_completed_trip(
        self,
        *,
        start_time: int,
        end_time: int,
        start_odometer_km: float,
        end_odometer_km: float,
        start_soc: float | None,
        end_soc: float | None,
        energy_used_kwh: float | None,
        max_speed_kmh: float | None = None,
        avg_speed_kmh: float | None = None,
        start_lat: float | None = None,
        start_lon: float | None = None,
        end_lat: float | None = None,
        end_lon: float | None = None,
        avg_int_temp: float | None = None,
        avg_ext_temp: float | None = None,
        climate_used: bool = False,
        journey_id: int | None = None,
        title: str | None = None,
        is_demo: bool = False,
    ) -> int:
        distance_km = round(max(0.0, end_odometer_km - start_odometer_km), 2)
        with self._lock, closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO trips (
                    journey_id, title, status, start_time, end_time,
                    start_odometer_km, end_odometer_km, distance_km,
                    start_soc, end_soc, start_energy_kwh, end_energy_kwh, energy_used_kwh,
                    max_speed_kmh, speed_sum, speed_count,
                    start_lat, start_lon, end_lat, end_lon,
                    int_temp_sum, int_temp_count, ext_temp_sum, ext_temp_count,
                    climate_used, sample_count, is_demo
                ) VALUES (?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    journey_id,
                    title,
                    start_time,
                    end_time,
                    start_odometer_km,
                    end_odometer_km,
                    distance_km,
                    start_soc,
                    end_soc,
                    energy_used_kwh,
                    max_speed_kmh,
                    avg_speed_kmh or 0.0,
                    1 if avg_speed_kmh is not None else 0,
                    start_lat,
                    start_lon,
                    end_lat,
                    end_lon,
                    avg_int_temp or 0.0,
                    1 if avg_int_temp is not None else 0,
                    avg_ext_temp or 0.0,
                    1 if avg_ext_temp is not None else 0,
                    1 if climate_used else 0,
                    1 if is_demo else 0,
                ),
            )
            return int(cur.lastrowid)

    def get_trips(
        self,
        *,
        is_demo: bool,
        days: int = 30,
        limit: int = 50,
        tariff_inr_per_kwh: float = 8.0,
        petrol_price_inr_per_l: float = 104.0,
        petrol_kmpl_baseline: float = 12.0,
    ) -> tuple[TripRecord | None, list[TripRecord], TripSummaryStats]:
        days = max(1, min(days, 3650))
        limit = max(1, min(limit, 500))
        cutoff = int(time.time()) - days * 86400
        with self._lock, closing(self._connect()) as conn, conn:
            active_row = conn.execute(
                """
                SELECT * FROM trips
                WHERE is_demo = ? AND status = 'active'
                ORDER BY start_time DESC, id DESC LIMIT 1
                """,
                (1 if is_demo else 0,),
            ).fetchone()
            rows = conn.execute(
                """
                SELECT * FROM trips
                WHERE is_demo = ? AND status = 'completed' AND start_time >= ?
                ORDER BY start_time DESC, id DESC
                LIMIT ?
                """,
                (1 if is_demo else 0, cutoff, limit),
            ).fetchall()

        kwargs = dict(
            tariff_inr_per_kwh=tariff_inr_per_kwh,
            petrol_price_inr_per_l=petrol_price_inr_per_l,
            petrol_kmpl_baseline=petrol_kmpl_baseline,
        )
        active = self._row_to_trip(active_row, **kwargs) if active_row is not None else None
        trips = [self._row_to_trip(r, **kwargs) for r in rows]

        total_dist = round(sum(t.distance_km for t in trips), 1)
        total_dur = round(sum(t.duration_min or 0.0 for t in trips), 1)
        total_energy = round(sum(t.energy_used_kwh or 0.0 for t in trips), 2)
        total_cost = round(sum(t.cost_inr or 0.0 for t in trips), 2)
        total_saved = round(sum(t.petrol_saved_inr or 0.0 for t in trips), 2)
        avg_wh = round(total_energy * 1000.0 / total_dist, 0) if (total_dist >= 0.5 and total_energy > 0) else None
        avg_km_kwh = round(total_dist / total_energy, 2) if (total_dist >= 0.5 and total_energy > 0) else None
        eco_vals = [t.eco_score for t in trips if t.eco_score is not None]
        avg_eco = int(round(sum(eco_vals) / len(eco_vals))) if eco_vals else None

        summary = TripSummaryStats(
            trip_count=len(trips),
            total_distance_km=total_dist,
            total_duration_min=total_dur,
            total_energy_kwh=total_energy,
            avg_wh_per_km=avg_wh,
            avg_km_per_kwh=avg_km_kwh,
            avg_eco_score=avg_eco,
            total_cost_inr=total_cost,
            total_petrol_saved_inr=total_saved,
        )
        return active, trips, summary

    def get_trip_by_id(
        self,
        trip_id: int,
        *,
        tariff_inr_per_kwh: float = 8.0,
        petrol_price_inr_per_l: float = 104.0,
        petrol_kmpl_baseline: float = 12.0,
    ) -> TripRecord | None:
        with self._lock, closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
        if row is None:
            return None
        return self._row_to_trip(
            row,
            tariff_inr_per_kwh=tariff_inr_per_kwh,
            petrol_price_inr_per_l=petrol_price_inr_per_l,
            petrol_kmpl_baseline=petrol_kmpl_baseline,
        )

    def delete_trip(self, trip_id: int) -> bool:
        with self._lock, closing(self._connect()) as conn, conn:
            cur = conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
            return cur.rowcount > 0

    def seed_demo_trips_if_empty(self) -> None:
        """Populate realistic MG ZS EV India demo drives if none exist yet."""
        with self._lock, closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM trips WHERE is_demo = 1").fetchone()
            if row and int(row["cnt"]) > 0:
                return

        now = int(time.time())
        samples = [
            # (hours_ago, duration_min, dist_km, s_odo, s_soc, e_soc, energy, avg_spd, max_spd, s_lat, s_lon, e_lat, e_lon, ac, title)
            (3, 38, 18.4, 18464.2, 43.0, 38.0, 2.52, 29.1, 64.0, 19.0653, 72.8685, 19.0760, 72.8777, True, "Evening Commute • BKC → Home"),
            (10, 44, 19.2, 18445.0, 48.5, 43.0, 2.76, 26.2, 61.0, 19.0760, 72.8777, 19.0653, 72.8685, True, "Morning Drive • Home → BKC"),
            (28, 22, 8.6, 18436.4, 51.0, 48.5, 1.18, 23.5, 48.0, 19.0760, 72.8777, 19.1136, 72.8697, False, "Grocery & Errand Run"),
            (52, 108, 86.5, 18349.9, 86.0, 61.2, 12.48, 48.1, 96.0, 19.0760, 72.8777, 18.7557, 73.4091, True, "Weekend Expressway • Mumbai → Lonavala"),
            (76, 114, 88.2, 18261.7, 94.0, 67.5, 13.34, 46.4, 98.0, 18.7557, 73.4091, 19.0760, 72.8777, True, "Return Drive • Lonavala → Mumbai"),
            (104, 31, 16.0, 18245.7, 98.0, 94.0, 2.02, 31.0, 72.0, 19.0760, 72.8777, 19.0896, 72.8656, True, "Airport Drop • Terminal 2"),
        ]
        for idx, (h_ago, dur_m, dist, s_odo, s_soc, e_soc, energy, avg_spd, max_spd, slat, slon, elat, elon, ac, title) in enumerate(samples):
            end_t = now - h_ago * 3600
            start_t = end_t - int(dur_m * 60)
            self.record_completed_trip(
                start_time=start_t,
                end_time=end_t,
                start_odometer_km=s_odo,
                end_odometer_km=round(s_odo + dist, 1),
                start_soc=s_soc,
                end_soc=e_soc,
                energy_used_kwh=energy,
                max_speed_kmh=max_spd,
                avg_speed_kmh=avg_spd,
                start_lat=slat,
                start_lon=slon,
                end_lat=elat,
                end_lon=elon,
                avg_int_temp=22.5 if ac else 28.0,
                avg_ext_temp=30.0,
                climate_used=ac,
                journey_id=1040 - idx,
                title=title,
                is_demo=True,
            )

    def _row_to_charge(self, row: sqlite3.Row, *, tariff_inr_per_kwh: float = 8.0) -> ChargeSessionRecord:
        start_time = int(row["start_time"])
        end_time = int(row["end_time"]) if row["end_time"] is not None else None
        duration_min = round((end_time - start_time) / 60.0, 1) if (end_time is not None and end_time >= start_time) else None

        start_soc = row["start_soc"]
        end_soc = row["end_soc"]
        soc_added = round(max(0.0, end_soc - start_soc), 1) if (start_soc is not None and end_soc is not None) else None
        energy_added = round(max(0.0, float(row["energy_added_kwh"] or 0.0)), 2)
        if energy_added <= 0.0 and soc_added is not None and soc_added > 0:
            energy_added = round(soc_added / 100.0 * DEFAULT_BATTERY_KWH, 2)

        power_cnt = int(row["power_count"] or 0)
        avg_power = round(float(row["power_sum"]) / power_cnt, 2) if power_cnt > 0 else None
        if avg_power is None and duration_min and duration_min >= 1.0 and energy_added > 0:
            avg_power = round(energy_added / (duration_min / 60.0), 2)

        return ChargeSessionRecord(
            id=int(row["id"]),
            status="active" if row["status"] == "active" else "completed",
            start_time=start_time,
            end_time=end_time,
            duration_min=duration_min,
            start_soc=start_soc,
            end_soc=end_soc,
            soc_added_pct=soc_added,
            energy_added_kwh=energy_added,
            avg_power_kw=avg_power,
            peak_power_kw=round(float(row["peak_power_kw"]), 2) if row["peak_power_kw"] is not None else None,
            charging_type=row["charging_type"],
            charger_name=row["charger_name"],
            odometer_km=row["odometer_km"],
            cost_inr=round(energy_added * tariff_inr_per_kwh, 2),
            is_demo=bool(row["is_demo"]),
        )

    def get_active_charge_row(self, *, is_demo: bool) -> sqlite3.Row | None:
        with self._lock, closing(self._connect()) as conn, conn:
            return conn.execute(
                """
                SELECT * FROM charge_sessions
                WHERE is_demo = ? AND status = 'active'
                ORDER BY start_time DESC, id DESC LIMIT 1
                """,
                (1 if is_demo else 0,),
            ).fetchone()

    def start_charge_session(self, snap: TelemetrySnapshot) -> int:
        c = snap.charge
        pwr = c.charging_power_kw if (c and c.charging_power_kw and c.charging_power_kw > 0.1) else None
        energy = c.battery_energy_kwh if c else None
        name = None
        if c:
            parts = [p for p in [c.charging_pile_supplier, c.charging_pile_id] if p]
            name = " • ".join(parts) if parts else ("DC Fast Charger" if c.charging_type == 2 else "AC Charger")
        with self._lock, closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO charge_sessions (
                    status, start_time, end_time, start_soc, end_soc,
                    start_energy_kwh, end_energy_kwh, energy_added_kwh,
                    power_sum, power_count, peak_power_kw,
                    charging_type, charger_name, odometer_km, is_demo
                ) VALUES ('active', ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap.timestamp,
                    snap.timestamp,
                    snap.soc,
                    snap.soc,
                    energy,
                    energy,
                    pwr or 0.0,
                    1 if pwr is not None else 0,
                    pwr,
                    c.charging_type if c else None,
                    name,
                    snap.odometer_km,
                    1 if snap.is_demo else 0,
                ),
            )
            return int(cur.lastrowid)

    def update_active_charge_session(self, session_id: int, snap: TelemetrySnapshot, *, complete: bool = False) -> None:
        c = snap.charge
        pwr = c.charging_power_kw if (c and c.charging_power_kw and c.charging_power_kw > 0.1) else None
        cur_energy = c.battery_energy_kwh if c else None
        with self._lock, closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM charge_sessions WHERE id = ?", (session_id,)).fetchone()
            if row is None:
                return
            start_soc = row["start_soc"]
            end_soc = snap.soc if snap.soc is not None else row["end_soc"]
            start_e = row["start_energy_kwh"]
            end_e = cur_energy if cur_energy is not None else row["end_energy_kwh"]
            added_e = float(row["energy_added_kwh"] or 0.0)
            if start_e is not None and end_e is not None and end_e >= start_e:
                added_e = round(end_e - start_e, 2)
            elif start_soc is not None and end_soc is not None and end_soc >= start_soc:
                added_e = round((end_soc - start_soc) / 100.0 * DEFAULT_BATTERY_KWH, 2)

            prev_peak = row["peak_power_kw"]
            peak = prev_peak
            if pwr is not None and (prev_peak is None or pwr > prev_peak):
                peak = round(pwr, 2)

            if complete and added_e < 0.2 and (start_soc is None or end_soc is None or (end_soc - start_soc) < 0.5):
                conn.execute("DELETE FROM charge_sessions WHERE id = ?", (session_id,))
                return

            conn.execute(
                """
                UPDATE charge_sessions SET
                    status = ?,
                    end_time = ?,
                    end_soc = COALESCE(?, end_soc),
                    end_energy_kwh = ?,
                    energy_added_kwh = ?,
                    power_sum = ?,
                    power_count = ?,
                    peak_power_kw = ?,
                    odometer_km = COALESCE(?, odometer_km)
                WHERE id = ?
                """,
                (
                    "completed" if complete else "active",
                    snap.timestamp,
                    snap.soc,
                    end_e,
                    added_e,
                    float(row["power_sum"] or 0.0) + (pwr or 0.0),
                    int(row["power_count"] or 0) + (1 if pwr is not None else 0),
                    peak,
                    snap.odometer_km,
                    session_id,
                ),
            )

    def record_completed_charge_session(
        self,
        *,
        start_time: int,
        end_time: int,
        start_soc: float,
        end_soc: float,
        energy_added_kwh: float,
        avg_power_kw: float,
        peak_power_kw: float,
        charging_type: int = 1,
        charger_name: str = "Home AC 7.4 kW",
        odometer_km: float | None = None,
        is_demo: bool = False,
    ) -> int:
        with self._lock, closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO charge_sessions (
                    status, start_time, end_time, start_soc, end_soc,
                    start_energy_kwh, end_energy_kwh, energy_added_kwh,
                    power_sum, power_count, peak_power_kw,
                    charging_type, charger_name, odometer_km, is_demo
                ) VALUES ('completed', ?, ?, ?, ?, NULL, NULL, ?, ?, 1, ?, ?, ?, ?, ?)
                """,
                (
                    start_time, end_time, start_soc, end_soc, energy_added_kwh,
                    avg_power_kw, peak_power_kw, charging_type, charger_name,
                    odometer_km, 1 if is_demo else 0,
                ),
            )
            return int(cur.lastrowid)

    def get_charge_sessions(
        self,
        *,
        is_demo: bool,
        days: int = 30,
        limit: int = 50,
        tariff_inr_per_kwh: float = 8.0,
        petrol_price_inr_per_l: float = 104.0,
        petrol_kmpl_baseline: float = 12.0,
    ) -> tuple[ChargeSessionRecord | None, list[ChargeSessionRecord], ChargeSummaryStats]:
        days = max(1, min(days, 3650))
        limit = max(1, min(limit, 500))
        now = int(time.time())
        cutoff = now - days * 86400
        month_cutoff = now - 30 * 86400
        with self._lock, closing(self._connect()) as conn, conn:
            active_row = conn.execute(
                """
                SELECT * FROM charge_sessions
                WHERE is_demo = ? AND status = 'active'
                ORDER BY start_time DESC, id DESC LIMIT 1
                """,
                (1 if is_demo else 0,),
            ).fetchone()
            rows = conn.execute(
                """
                SELECT * FROM charge_sessions
                WHERE is_demo = ? AND status = 'completed' AND start_time >= ?
                ORDER BY start_time DESC, id DESC LIMIT ?
                """,
                (1 if is_demo else 0, cutoff, limit),
            ).fetchall()
            month_rows = conn.execute(
                """
                SELECT energy_added_kwh FROM charge_sessions
                WHERE is_demo = ? AND status = 'completed' AND start_time >= ?
                """,
                (1 if is_demo else 0, month_cutoff),
            ).fetchall()

        active = self._row_to_charge(active_row, tariff_inr_per_kwh=tariff_inr_per_kwh) if active_row else None
        sessions = [self._row_to_charge(r, tariff_inr_per_kwh=tariff_inr_per_kwh) for r in rows]

        total_e = round(sum(s.energy_added_kwh for s in sessions), 2)
        total_dur = round(sum(s.duration_min or 0.0 for s in sessions), 1)
        total_cost = round(sum(s.cost_inr for s in sessions), 2)
        pwr_vals = [s.avg_power_kw for s in sessions if s.avg_power_kw is not None]
        avg_pwr = round(sum(pwr_vals) / len(pwr_vals), 2) if pwr_vals else None

        month_e = round(sum(float(r["energy_added_kwh"] or 0.0) for r in month_rows), 2)
        month_cost = round(month_e * tariff_inr_per_kwh, 2)
        # Estimate equivalent km from 145 Wh/km real-world efficiency (~6.9 km/kWh)
        est_km = month_e * (1000.0 / 145.0)
        month_petrol = round((est_km / max(petrol_kmpl_baseline, 1.0)) * petrol_price_inr_per_l, 2)
        month_saved = round(month_petrol - month_cost, 2)

        return active, sessions, ChargeSummaryStats(
            session_count=len(sessions),
            total_energy_kwh=total_e,
            total_duration_min=total_dur,
            avg_power_kw=avg_pwr,
            total_cost_inr=total_cost,
            month_charge_cost_inr=month_cost,
            month_energy_kwh=month_e,
            month_petrol_equiv_inr=month_petrol,
            month_net_savings_inr=month_saved,
        )

    def delete_charge_session(self, session_id: int) -> bool:
        with self._lock, closing(self._connect()) as conn, conn:
            cur = conn.execute("DELETE FROM charge_sessions WHERE id = ?", (session_id,))
            return cur.rowcount > 0

    def seed_demo_charge_sessions_if_empty(self) -> None:
        with self._lock, closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM charge_sessions WHERE is_demo = 1").fetchone()
            if row and int(row["cnt"]) > 0:
                return
        now = int(time.time())
        samples = [
            # (hours_ago, dur_min, start_soc, end_soc, kwh, avg_kw, peak_kw, type, name, odo)
            (18, 265, 38.0, 96.0, 29.2, 6.6, 7.2, 1, "Exicom Home AC 7.4 kW", 18482.6),
            (46, 52, 24.0, 86.0, 31.2, 36.0, 48.5, 2, "Tata Power DC Fast • Expressway", 18349.9),
            (92, 210, 48.0, 94.0, 23.1, 6.6, 7.1, 1, "Exicom Home AC 7.4 kW", 18261.7),
            (160, 295, 22.0, 98.0, 38.2, 6.9, 7.3, 1, "Exicom Home AC 7.4 kW", 18110.2),
        ]
        for h_ago, dur_m, s_soc, e_soc, kwh, avg_kw, peak_kw, ctype, name, odo in samples:
            end_t = now - h_ago * 3600
            start_t = end_t - int(dur_m * 60)
            self.record_completed_charge_session(
                start_time=start_t,
                end_time=end_t,
                start_soc=s_soc,
                end_soc=e_soc,
                energy_added_kwh=kwh,
                avg_power_kw=avg_kw,
                peak_power_kw=peak_kw,
                charging_type=ctype,
                charger_name=name,
                odometer_km=odo,
                is_demo=True,
            )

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
