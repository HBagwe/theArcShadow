# MG ZS EV India — Live Web Dashboard

A responsive, real-time web dashboard for **MG ZS EV (MG i-SMART India)** built with **FastAPI**, **Server-Sent Events (SSE)**, **SQLite**, and [`mg-ismart-india-client`](https://pypi.org/project/mg-ismart-india-client/). Works seamlessly on phones, tablets, and desktops—and can be added to your phone's home screen as a PWA.

## Features

- **Live Battery & Range:** Animated SoC gauge, estimated range, battery energy (kWh), odometer, and estimated full-charge time
- **Charging Telemetry:** Live power (kW), charger voltage/current, HV pack voltage/current, elapsed/remaining time, charger station info, and distance since last charge
- **Vehicle Schematic & TPMS:** Top-down SVG showing all 4 doors, boot, bonnet, sunroof, lock status, headlights, and 4-corner tyre pressures (PSI)
- **Climate & 12V Health:** Cabin & exterior temperature, AC status, and 12V auxiliary battery voltage health bar
- **GPS Location:** Coordinates, speed, heading compass, altitude, satellites, Google Maps / OpenStreetMap links, and an opt-in embedded map preview
- **Telemetry History Charts:** SQLite-backed SVG charts (`6H`, `24H`, `7D`) for SoC, charging power, range, and 12V battery
- **Optional Remote Controls:** Lock, unlock, AC on/off, and Find My Car (disabled by default behind `MG_ENABLE_CONTROLS=false`, with confirmation modal)
- **Real-Time Multi-Device Push:** Uses SSE (`/api/stream`) so every open browser updates instantaneously
- **Safe Demo Mode:** Starts with realistic simulated MG ZS EV India telemetry (`Charging` / `Driving` / `Parked`) until you add your credentials

---

## Quick Start (Demo Mode)

From `/Users/hrishabh_bagwe/IdeaProjects/PythonPrograms`:

```bash
cd mg_dashboard
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Open **http://localhost:8080** in your browser.

*(To install from scratch on another machine: `uv venv .venv --python 3.13 && uv pip install --python .venv/bin/python -r requirements.txt`.)*

---

## Connect Your Real MG ZS EV (MG India)

1. Copy the example config:
   ```bash
   cp mg_dashboard/.env.example mg_dashboard/.env
   ```
2. Edit `mg_dashboard/.env`:
   ```env
   DEMO_MODE=false
   MG_PHONE=9876543210
   MG_PASSWORD=your-mg-ismart-password
   # Optional:
   MG_VIN=
   MG_CONTROL_PIN=
   MG_ENABLE_CONTROLS=false
   PREFER_SAVED_STATUS=false
   POLL_INTERVAL_SECONDS=300
   DASHBOARD_ACCESS_TOKEN=your-strong-random-passcode
   ```
3. Restart the server. The top-right pill will switch from `DEMO DATA` to `LIVE • CONNECTED` (or `SAVED CACHE` if `PREFER_SAVED_STATUS=true`).

### Important MG India Caveats

- **Single-session limit:** MG India allows only **one active login session per account**. Logging into the official MG i-SMART mobile app will log out the dashboard (and vice versa). If your region/app supports sharing the car with a secondary account, use that secondary account for the dashboard.
- **MFA / SMS OTP:** Unattended logins cannot complete SMS OTP prompts. Disable MFA in the MG i-SMART app security settings if you see `MFA REQUIRED`.
- **12V battery & rate limits:** Keep `POLL_INTERVAL_SECONDS` at `300` (5 min) or higher, or set `PREFER_SAVED_STATUS=true` so background refreshes read MG's saved cache without waking the car. Use the **Live Refresh** button whenever you want an immediate wake-up reading.
- **Credentials safety:** Never commit `.env` or expose the dashboard to the public internet without setting `DASHBOARD_ACCESS_TOKEN`.

---

## Accessing from Any Device

### 1. Same Wi-Fi / Home Network (Instant)
The server binds to `0.0.0.0:8080`. Find your Mac's LAN IP:
```bash
ipconfig getifaddr en0
```
Then open `http://<your-mac-ip>:8080` on your phone, iPad, or another laptop. On mobile, use **Share → Add to Home Screen** (iOS) or **Install App** (Android).

### 2. Anywhere in the World — Private (Recommended: Tailscale)
1. Install [Tailscale](https://tailscale.com/) on your host machine and on your phone.
2. Sign in to the same Tailscale account on both devices.
3. Open `http://<tailscale-ip-or-magicdns>:8080` from anywhere—encrypted end-to-end, no open router ports.

### 3. Anywhere via HTTPS URL (Cloudflare Tunnel)
1. Set a strong `DASHBOARD_ACCESS_TOKEN` and `COOKIE_SECURE=true` in `mg_dashboard/.env`.
2. Run a tunnel pointing to your local server:
   ```bash
   cloudflared tunnel --url http://localhost:8080
   ```
   *(Or configure a named tunnel for a persistent custom domain.)*

---

## Running Tests

```bash
cd mg_dashboard
.venv/bin/python -m unittest discover -s tests -v
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/health` | Minimal liveness check |
| `GET` | `/api/state` | Latest telemetry snapshot, config flags, and recent events |
| `GET` | `/api/history?hours=24` | Time-series history points from SQLite |
| `GET` | `/api/events` | Recent activity log |
| `GET` | `/api/stream` | Real-time Server-Sent Events stream |
| `POST` | `/api/refresh` | Trigger a manual live poll (respects cooldown) |
| `POST` | `/api/control/{action}` | `lock`, `unlock`, `climate_on`, `climate_off`, `find_my_car` |
| `POST` | `/api/auth/login` | Exchange dashboard passcode for an `HttpOnly` session cookie |
| `POST` | `/api/auth/logout` | Clear session cookie |
