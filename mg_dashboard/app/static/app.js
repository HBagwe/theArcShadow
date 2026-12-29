(() => {
  "use strict";

  const CIRCUMFERENCE = 2 * Math.PI * 90;
  const WHEEL_ORDER = ["fl", "fr", "rr", "rl"];
  const WHEEL_LABELS = {
    fl: "Front Left",
    fr: "Front Right",
    rr: "Rear Right",
    rl: "Rear Left",
  };

  const $ = (id) => document.getElementById(id);

  let eventSource = null;
  let currentState = null;
  let historyHours = 24;
  let mapVisible = false;
  let pendingAction = null;
  let cooldownTimer = null;
  let toastTimer = null;
  let lastHistoryFetch = 0;
  let activeWheel = "fl";
  let autoRotateTimer = null;
  let dragStartX = null;

  /* ---------------- Theme Management (Auto / Light / Dark) ---------------- */
  function applyTheme(choice) {
    const valid = ["auto", "light", "dark"].includes(choice) ? choice : "auto";
    document.documentElement.setAttribute("data-theme", valid);
    try {
      localStorage.setItem("mg-theme", valid);
    } catch (e) {}
    document.querySelectorAll(".theme-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.themeChoice === valid);
    });
  }

  function initTheme() {
    let saved = "auto";
    try {
      saved = localStorage.getItem("mg-theme") || "auto";
    } catch (e) {}
    applyTheme(saved);

    document.querySelectorAll(".theme-btn").forEach((btn) => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.themeChoice));
    });

    if (window.matchMedia) {
      window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
        if (document.documentElement.getAttribute("data-theme") === "auto") {
          if (currentState) renderHistoryChartsIfCached();
        }
      });
    }
  }

  let cachedHistoryPoints = [];

  /* ---------------- Rotating Wheel-Side Car Showcase ---------------- */
  function selectWheelAngle(wheel, direction = 1) {
    if (!WHEEL_ORDER.includes(wheel)) return;
    if (wheel === activeWheel) {
      updateActiveAngleBadge();
      return;
    }

    const prevImg = $(`car-img-${activeWheel}`);
    const nextImg = $(`car-img-${wheel}`);
    activeWheel = wheel;

    if (prevImg) prevImg.classList.remove("active", "enter-left", "enter-right");
    if (nextImg) {
      nextImg.classList.remove("active", "enter-left", "enter-right");
      nextImg.classList.add(direction >= 0 ? "enter-right" : "enter-left");
      // Force reflow so the directional entrance animates smoothly
      void nextImg.offsetWidth;
      nextImg.classList.remove("enter-left", "enter-right");
      nextImg.classList.add("active");
    }

    document.querySelectorAll(".wheel-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.wheel === activeWheel);
    });
    updateActiveAngleBadge();
  }

  function stepWheel(delta) {
    const idx = WHEEL_ORDER.indexOf(activeWheel);
    const nextIdx = (idx + delta + WHEEL_ORDER.length) % WHEEL_ORDER.length;
    selectWheelAngle(WHEEL_ORDER[nextIdx], delta);
  }

  function toggleAutoRotate() {
    const btn = $("autorotate-btn");
    const label = $("autorotate-label");
    if (autoRotateTimer) {
      clearInterval(autoRotateTimer);
      autoRotateTimer = null;
      btn.setAttribute("aria-pressed", "false");
      label.textContent = "Auto-Rotate";
    } else {
      autoRotateTimer = setInterval(() => stepWheel(1), 2400);
      btn.setAttribute("aria-pressed", "true");
      label.textContent = "Stop";
    }
  }

  function updateActiveAngleBadge() {
    $("active-wheel-label").textContent = WHEEL_LABELS[activeWheel] || activeWheel.toUpperCase();
    const ty = currentState && currentState.telemetry ? currentState.telemetry.tyres : {};
    const keyMap = {
      fl: "front_left_psi",
      fr: "front_right_psi",
      rl: "rear_left_psi",
      rr: "rear_right_psi",
    };
    const psi = ty[keyMap[activeWheel]];
    $("active-wheel-psi").textContent = psi !== null && psi !== undefined ? `${fmt(psi, 1)} PSI` : "-- PSI";
  }

  function initTurntable() {
    $("rotate-prev").addEventListener("click", () => stepWheel(-1));
    $("rotate-next").addEventListener("click", () => stepWheel(1));
    $("autorotate-btn").addEventListener("click", toggleAutoRotate);

    document.querySelectorAll(".wheel-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextIdx = WHEEL_ORDER.indexOf(btn.dataset.wheel);
        const curIdx = WHEEL_ORDER.indexOf(activeWheel);
        selectWheelAngle(btn.dataset.wheel, nextIdx >= curIdx ? 1 : -1);
      });
    });

    const stage = $("car-stage");
    stage.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button")) return;
      dragStartX = e.clientX;
    });
    stage.addEventListener("pointerup", (e) => {
      if (dragStartX === null) return;
      const dx = e.clientX - dragStartX;
      dragStartX = null;
      if (Math.abs(dx) > 36) stepWheel(dx < 0 ? 1 : -1);
    });
    stage.addEventListener("pointercancel", () => { dragStartX = null; });
    stage.addEventListener("keydown", (e) => {
      if (e.key === "ArrowLeft") stepWheel(-1);
      if (e.key === "ArrowRight") stepWheel(1);
    });

    // 3D View / Top-Down toggle
    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.dataset.viewMode;
        document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        $("turntable-panel").classList.toggle("hidden", mode !== "turntable");
        $("schematic-panel").classList.toggle("hidden", mode !== "schematic");
      });
    });
  }

  /* ---------------- Utilities ---------------- */
  function showToast(message, isError = false) {
    const el = $("toast");
    el.textContent = message;
    el.classList.toggle("error", isError);
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 4000);
  }

  function fmt(val, digits = 1, fallback = "--") {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return fallback;
    return Number(val).toFixed(digits);
  }

  function fmtTime(epochSec) {
    if (!epochSec) return "--";
    return new Date(epochSec * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function fmtTimeFull(epochSec) {
    if (!epochSec) return "--";
    return new Date(epochSec * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function fmtDurationFromMin(minutes) {
    if (minutes === null || minutes === undefined) return "--";
    if (minutes <= 0) return "Complete";
    const h = Math.floor(minutes / 60);
    const m = Math.round(minutes % 60);
    return h > 0 ? `${h}h ${m}m` : `${m}m`;
  }

  function fmtDurationFromSec(sec) {
    if (sec === null || sec === undefined) return "--";
    return fmtDurationFromMin(Math.floor(sec / 60));
  }

  function setChip(id, text, tone = "") {
    const el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = tone ? `chip ${tone}` : "chip";
  }

  function classifyPsi(psi) {
    if (psi === null || psi === undefined) return "";
    if (psi < 29 || psi > 45) return "low";
    if (psi < 31 || psi > 41) return "warn";
    return "ok";
  }

  function setTpms(id, label, psi) {
    const el = $(id);
    if (!el) return;
    el.innerHTML = `<span>${label}</span><strong>${psi !== null && psi !== undefined ? `${fmt(psi, 1)} PSI` : "-- PSI"}</strong>`;
    el.className = "tpms-badge";
    const tone = classifyPsi(psi);
    if (tone) el.classList.add(tone);
  }

  function setWheelButtonPsi(key, psi) {
    const textEl = $(`wpsi-${key}`);
    if (textEl) textEl.textContent = psi !== null && psi !== undefined ? `${fmt(psi, 1)} PSI` : "-- PSI";
    const btn = document.querySelector(`.wheel-btn[data-wheel="${key}"]`);
    if (btn) {
      btn.classList.remove("ok", "warn", "low");
      const tone = classifyPsi(psi);
      if (tone) btn.classList.add(tone);
    }
  }

  function togglePanel(id, isOpen, cls = "panel-open") {
    const el = $(id);
    if (el) el.classList.toggle(cls, Boolean(isOpen));
  }

  function setTextWithUnit(id, value, unit, digits = 1) {
    const el = $(id);
    if (!el) return;
    el.innerHTML = `${fmt(value, digits)} <small>${unit}</small>`;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ---------------- API & Auth ---------------- */
  async function apiFetch(path, options = {}) {
    const res = await fetch(path, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    if (res.status === 401) {
      showAuthOverlay();
      throw new Error("Unauthorized");
    }
    return res;
  }

  function showAuthOverlay() {
    if (eventSource) {
      eventSource.close();
      eventSource = null;
    }
    $("auth-overlay").classList.remove("hidden");
    $("auth-token-input").focus();
  }

  function hideAuthOverlay() {
    $("auth-overlay").classList.add("hidden");
    $("auth-error").classList.add("hidden");
  }

  /* ---------------- Render State ---------------- */
  function renderState(data) {
    currentState = data;
    const v = data.vehicle || {};
    const t = data.telemetry;
    const cfg = data.config || {};
    const c = t ? t.charge : null;
    const o = t ? t.openings : {};
    const ty = t ? t.tyres : {};
    const lg = t ? t.lights : {};
    const gps = t ? t.gps : null;

    // Header
    const displayTitle = v.brand && v.model ? `${v.brand} ${v.model}` : (v.name || "MG ZS EV");
    $("vehicle-name").textContent = displayTitle;
    $("vehicle-vin").textContent = v.vin_masked || "—";
    $("car-subtitle").textContent = [
      v.model_year,
      v.color_name,
      "Drag or tap a wheel side to rotate",
    ].filter(Boolean).join(" • ");
    $("last-updated-text").textContent = data.last_updated
      ? `Updated ${fmtTimeFull(data.last_updated)}`
      : "Awaiting first reading…";

    const pill = $("state-pill");
    const dot = $("stream-dot");
    const st = data.connection_state;
    if (st === "connected") {
      pill.textContent = "LIVE";
      pill.className = "status-pill live";
      dot.className = "pulse-dot";
    } else if (st === "saved") {
      pill.textContent = "SAVED CACHE";
      pill.className = "status-pill saved";
      dot.className = "pulse-dot";
    } else if (st === "demo") {
      pill.textContent = "DEMO MODE";
      pill.className = "status-pill demo";
      dot.className = "pulse-dot";
    } else if (st === "polling" || st === "starting") {
      pill.textContent = st === "polling" ? "REFRESHING…" : "STARTING…";
      pill.className = "status-pill saved";
      dot.className = "pulse-dot offline";
    } else {
      const labels = {
        mfa_required: "MFA REQUIRED",
        login_rejected: "LOGIN REJECTED",
        unreachable: "UNREACHABLE",
        error: "OFFLINE",
      };
      pill.textContent = labels[st] || st.toUpperCase();
      pill.className = "status-pill error";
      dot.className = "pulse-dot error";
    }

    $("logout-btn").classList.toggle("hidden", !cfg.auth_enabled);

    // Banner
    const banner = $("context-banner");
    const demoControls = $("demo-controls");
    if (cfg.demo_mode) {
      banner.className = "banner";
      $("banner-title").textContent = "Demo Simulator:";
      $("banner-message").textContent = "Simulated MG ZS EV data. Try switching scenarios:";
      demoControls.classList.remove("hidden");
      const scenario = data.meta ? data.meta.demo_scenario : "charging";
      demoControls.querySelectorAll(".pill-btn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.scenario === scenario);
      });
    } else if (["mfa_required", "login_rejected", "unreachable", "error"].includes(st)) {
      banner.className = "banner error";
      $("banner-title").textContent = "Connection Notice:";
      $("banner-message").textContent = data.status_message;
      demoControls.classList.add("hidden");
    } else if (st === "saved") {
      banner.className = "banner info";
      $("banner-title").textContent = "Saved Reading:";
      $("banner-message").textContent = data.status_message;
      demoControls.classList.add("hidden");
    } else {
      banner.className = "banner hidden";
      demoControls.classList.add("hidden");
    }

    startCooldownDisplay(data.manual_cooldown_remaining_s || 0);

    // Summary Strip
    const soc = t ? t.soc : null;
    const locked = o.locked;
    const isCharging = Boolean(c && c.is_charging);
    const isPlugged = Boolean(c && c.is_plugged_in);

    $("sum-soc-val").textContent = soc !== null && soc !== undefined ? `${fmt(soc, soc % 1 ? 1 : 0)}%` : "--%";
    $("sum-range-val").textContent = t && t.range_km !== null ? `${fmt(t.range_km, 0)} km` : "-- km";

    const sumLockTile = $("sum-lock");
    sumLockTile.className = "summary-tile";
    if (locked === true) {
      sumLockTile.classList.add("locked");
      $("sum-lock-icon").textContent = "🔒";
      $("sum-lock-val").textContent = "Locked";
    } else if (locked === false) {
      sumLockTile.classList.add("unlocked");
      $("sum-lock-icon").textContent = "🔓";
      $("sum-lock-val").textContent = "Unlocked";
    } else {
      $("sum-lock-icon").textContent = "🛡️";
      $("sum-lock-val").textContent = "Unknown";
    }

    $("sum-charge-val").textContent = isCharging
      ? `${fmt(c.charging_power_kw, 1)} kW`
      : isPlugged
        ? (soc >= 99 ? "Full (Plugged)" : "Plugged In")
        : "Unplugged";

    // Rotating Showcase Lock Halo & Badge
    const stage = $("car-stage");
    const badge = $("stage-lock-badge");
    stage.classList.remove("locked", "unlocked");
    badge.classList.remove("locked", "unlocked", "unknown");
    if (locked === true) {
      stage.classList.add("locked");
      badge.classList.add("locked");
      $("stage-lock-icon").textContent = "🔒";
      $("stage-lock-text").textContent = "LOCKED";
    } else if (locked === false) {
      stage.classList.add("unlocked");
      badge.classList.add("unlocked");
      $("stage-lock-icon").textContent = "🔓";
      $("stage-lock-text").textContent = "UNLOCKED";
    } else {
      badge.classList.add("unknown");
      $("stage-lock-icon").textContent = "🛡️";
      $("stage-lock-text").textContent = "STATUS UNKNOWN";
    }

    // Wheel Side TPMS
    setWheelButtonPsi("fl", ty.front_left_psi);
    setWheelButtonPsi("fr", ty.front_right_psi);
    setWheelButtonPsi("rl", ty.rear_left_psi);
    setWheelButtonPsi("rr", ty.rear_right_psi);
    setTpms("tpms-fl", "FL", ty.front_left_psi);
    setTpms("tpms-fr", "FR", ty.front_right_psi);
    setTpms("tpms-rl", "RL", ty.rear_left_psi);
    setTpms("tpms-rr", "RR", ty.rear_right_psi);
    updateActiveAngleBadge();

    // Schematic Panels & Openings
    $("svg-lock-glyph").textContent = locked === false ? "🔓" : "🔒";
    togglePanel("part-bonnet", o.bonnet_open);
    togglePanel("part-boot", o.boot_open);
    togglePanel("part-fl-door", o.driver_door_open);
    togglePanel("part-fr-door", o.passenger_door_open);
    togglePanel("part-rl-door", o.rear_left_door_open);
    togglePanel("part-rr-door", o.rear_right_door_open);
    togglePanel("part-sunroof", o.sunroof_open);

    const lightsOn = Boolean(lg.dipped_beam_on || lg.main_beam_on || lg.side_lights_on);
    togglePanel("light-left", lightsOn, "on");
    togglePanel("light-right", lightsOn, "on");

    const openList = [];
    if (o.driver_door_open) openList.push("Driver Door");
    if (o.passenger_door_open) openList.push("Passenger Door");
    if (o.rear_left_door_open) openList.push("Rear Left Door");
    if (o.rear_right_door_open) openList.push("Rear Right Door");
    if (o.boot_open) openList.push("Boot");
    if (o.bonnet_open) openList.push("Bonnet");
    if (o.driver_window_open || o.passenger_window_open || o.rear_left_window_open || o.rear_right_window_open) {
      openList.push("Window(s)");
    }
    if (o.sunroof_open) openList.push("Sunroof");

    const chipsHtml = openList.length === 0
      ? `<span class="mini-chip">All doors, boot &amp; windows closed</span>`
      : openList.map((item) => `<span class="mini-chip warn">Open: ${item}</span>`).join("");
    $("openings-summary").innerHTML = chipsHtml;
    $("openings-summary-2").innerHTML = chipsHtml;

    // Battery & Range Card
    const arc = $("soc-arc");
    const clampedSoc = soc !== null && soc !== undefined ? Math.max(0, Math.min(100, soc)) : 0;
    arc.style.strokeDasharray = `${CIRCUMFERENCE}`;
    arc.style.strokeDashoffset = `${CIRCUMFERENCE * (1 - clampedSoc / 100)}`;
    if (soc !== null && soc < 20) arc.style.stroke = "url(#socGradLow)";
    else if (soc !== null && soc < 35) arc.style.stroke = "url(#socGradWarn)";
    else arc.style.stroke = "url(#socGradGood)";

    $("soc-value").textContent = soc !== null && soc !== undefined ? `${fmt(soc, soc % 1 ? 1 : 0)}%` : "--%";
    $("range-value").textContent = t && t.range_km !== null ? `${fmt(t.range_km, 0)} km` : "-- km";
    $("energy-value").textContent = c && c.battery_energy_kwh !== null ? `${fmt(c.battery_energy_kwh, 1)} kWh` : "-- kWh";
    $("odometer-value").textContent = t && t.odometer_km !== null ? `${Number(t.odometer_km).toLocaleString()} km` : "-- km";
    $("charge-bolt").classList.toggle("hidden", !isCharging);

    if (isCharging) setChip("charge-state-chip", "CHARGING", "cyan");
    else if (isPlugged) setChip("charge-state-chip", soc >= 99 ? "FULL" : "PLUGGED IN", "good");
    else if (t && t.is_moving) setChip("charge-state-chip", "DRIVING", "good");
    else setChip("charge-state-chip", "READY", "");

    $("eta-value").textContent = isCharging && c && c.estimated_completion_time
      ? fmtTime(c.estimated_completion_time)
      : (soc >= 99 ? "100% Done" : "--");

    // Charging Card
    setChip("plug-chip", isPlugged ? "PLUGGED IN" : "UNPLUGGED", isPlugged ? "cyan" : "");
    $("charging-headline").textContent = isCharging
      ? `Charging at ${fmt(c.charging_power_kw, 2)} kW`
      : isPlugged
        ? (soc >= 99 ? "Fully charged & connected" : "Connected, waiting to charge")
        : "No charger connected";
    setTextWithUnit("chg-power", c ? c.charging_power_kw : 0, "kW", 2);
    $("chg-remaining").textContent = isCharging && c ? fmtDurationFromMin(c.charge_time_remaining_min) : (soc >= 99 && isPlugged ? "Done" : "--");
    $("chg-voltage").textContent = c && c.charging_voltage ? `${fmt(c.charging_voltage, 1)} V` : "-- V";
    $("chg-current").textContent = c && c.charging_current ? `${fmt(c.charging_current, 1)} A` : "-- A";
    $("pack-voltage").textContent = c && c.working_voltage ? `${fmt(c.working_voltage, 1)} V` : "-- V";
    $("pack-current").textContent = c && c.working_current !== null && c.working_current !== undefined ? `${fmt(c.working_current, 1)} A` : "-- A";
    $("chg-elapsed").textContent = c ? fmtDurationFromSec(c.charge_time_elapsed_s) : "--";
    $("since-charge").textContent = c && c.distance_since_last_charge_km !== null && c.distance_since_last_charge_km !== undefined ? `${fmt(c.distance_since_last_charge_km, 1)} km` : "-- km";
    $("chg-station").textContent = c && (c.charging_pile_supplier || c.charging_pile_id)
      ? [c.charging_pile_supplier, c.charging_pile_id].filter(Boolean).join(" • ")
      : "Not connected";

    // Climate & 12V Health
    const acOn = Boolean(t && t.climate_running);
    setChip("climate-chip", acOn ? "AC ON" : "AC OFF", acOn ? "cyan" : "");
    setTextWithUnit("int-temp", t ? t.interior_temperature : null, "°C", 1);
    setTextWithUnit("ext-temp", t ? t.exterior_temperature : null, "°C", 1);

    const auxV = t ? t.aux_battery_voltage : null;
    $("aux-voltage").textContent = auxV !== null && auxV !== undefined ? `${fmt(auxV, 2)} V` : "-- V";
    const auxPct = auxV !== null && auxV !== undefined ? Math.max(4, Math.min(100, ((auxV - 11.2) / 3.4) * 100)) : 0;
    const auxBar = $("aux-bar");
    auxBar.style.width = `${auxPct}%`;
    auxBar.className = "bar-fill";
    const verdict = $("aux-verdict");
    if (auxV !== null && auxV < 12.0) {
      auxBar.classList.add("low");
      verdict.textContent = "• Low";
      verdict.style.color = "var(--rose-text)";
    } else if (auxV !== null && auxV < 12.4) {
      auxBar.classList.add("warn");
      verdict.textContent = "• Fair";
      verdict.style.color = "var(--amber-text)";
    } else if (auxV !== null && auxV >= 13.2) {
      verdict.textContent = "• Charging";
      verdict.style.color = "var(--accent)";
    } else {
      verdict.textContent = auxV !== null ? "• Healthy" : "";
      verdict.style.color = "var(--emerald-text)";
    }

    $("motion-status").textContent = t ? (t.is_moving ? "Driving" : "Parked") : "--";
    $("handbrake-status").textContent = o.handbrake === true ? "Engaged" : o.handbrake === false ? "Released" : "--";
    $("lights-status").textContent = lightsOn ? "On" : "Off";
    const alertCount = t && Array.isArray(t.vehicle_alerts) ? t.vehicle_alerts.length : 0;
    $("alerts-status").textContent = alertCount === 0 ? "None" : String(alertCount);
    $("source-server").textContent = t && t.server ? `MG India (${t.server})` : cfg.demo_mode ? "Demo" : "auto";
    $("next-poll").textContent = data.next_poll_at ? fmtTime(data.next_poll_at) : "--";

    // Remote Controls
    const ctrlEnabled = Boolean(cfg.controls_enabled);
    setChip("controls-chip", cfg.demo_mode ? "DEMO" : ctrlEnabled ? "READY" : "DISABLED",
      ctrlEnabled ? (cfg.demo_mode ? "warn" : "good") : "");
    $("controls-hint").textContent = cfg.demo_mode
      ? "Controls update the simulated car instantly."
      : ctrlEnabled
        ? (cfg.has_control_pin ? "Commands ask for confirmation before sending to MG India." : "Add MG_CONTROL_PIN in .env to send lock/unlock/AC commands.")
        : "Disabled for safety. Set MG_ENABLE_CONTROLS=true and MG_CONTROL_PIN in .env to enable.";
    document.querySelectorAll(".control-btn").forEach((btn) => { btn.disabled = !ctrlEnabled; });

    // GPS
    if (gps && gps.latitude !== null && gps.longitude !== null) {
      setChip("gps-chip", gps.gps_status || "FIX", "good");
      $("gps-coords").textContent = `${fmt(gps.latitude, 5)}, ${fmt(gps.longitude, 5)}`;
      $("gps-speed").textContent = `${fmt(gps.speed_kmh, 0)} km/h`;
      $("gps-heading").textContent = gps.heading_deg !== null ? `${gps.heading_deg}°` : "--°";
      $("gps-alt").textContent = gps.altitude_m !== null ? `${gps.altitude_m} m` : "-- m";
      $("gps-sats").textContent = gps.satellites !== null ? String(gps.satellites) : "--";
      $("compass-needle").style.transform = `rotate(${gps.heading_deg || 0}deg)`;

      const gmaps = $("gmaps-link");
      gmaps.href = `https://www.google.com/maps?q=${gps.latitude},${gps.longitude}`;
      gmaps.classList.remove("disabled");

      const osm = $("osm-link");
      osm.href = `https://www.openstreetmap.org/?mlat=${gps.latitude}&mlon=${gps.longitude}#map=16/${gps.latitude}/${gps.longitude}`;
      osm.classList.remove("disabled");

      if (mapVisible) updateMapIframe(gps.latitude, gps.longitude);
    } else {
      setChip("gps-chip", "NO FIX", "");
      $("gps-coords").textContent = "Location unavailable";
      $("gmaps-link").classList.add("disabled");
      $("osm-link").classList.add("disabled");
    }

    // Events
    $("subscribers-label").textContent = `${data.active_subscribers || 1} viewer${data.active_subscribers === 1 ? "" : "s"} connected`;
    const list = $("events-list");
    const events = data.recent_events || [];
    list.innerHTML = events.length === 0
      ? `<li class="muted small">No events recorded yet.</li>`
      : events.map((ev) => `<li class="event-item ${ev.level === "warning" ? "warning" : ""}">
          <span class="event-time">${fmtTimeFull(ev.timestamp)}</span>
          <span class="event-cat">${escapeHtml(ev.category)}</span>
          <span>${escapeHtml(ev.message)}</span>
        </li>`).join("");

    if (Date.now() - lastHistoryFetch > 20000) loadHistory();
  }

  function updateMapIframe(lat, lon) {
    const delta = 0.008;
    const bbox = `${lon - delta},${lat - delta},${lon + delta},${lat + delta}`;
    const url = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${lat},${lon}`;
    const frame = $("osm-iframe");
    if (frame.dataset.lastUrl !== url) {
      frame.src = url;
      frame.dataset.lastUrl = url;
    }
  }

  function startCooldownDisplay(seconds) {
    clearInterval(cooldownTimer);
    const btn = $("refresh-btn");
    const label = $("refresh-label");
    let left = Math.max(0, Math.round(seconds));
    if (left <= 0) {
      btn.disabled = false;
      label.textContent = "Refresh";
      return;
    }
    btn.disabled = true;
    label.textContent = `${left}s`;
    cooldownTimer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        clearInterval(cooldownTimer);
        btn.disabled = false;
        label.textContent = "Refresh";
      } else {
        label.textContent = `${left}s`;
      }
    }, 1000);
  }

  /* ---------------- Theme-Aware SVG History Charts ---------------- */
  function renderSparkline(containerId, latestId, points, key, color, unit, digits = 1, minFloor = null) {
    const host = $(containerId);
    const latestEl = $(latestId);
    const valid = points.filter((p) => p[key] !== null && p[key] !== undefined);
    if (valid.length < 2) {
      host.innerHTML = `<div class="chart-empty">Collecting history…</div>`;
      latestEl.textContent = valid.length === 1 ? `${fmt(valid[0][key], digits)} ${unit}` : `-- ${unit}`;
      return;
    }

    const latestVal = valid[valid.length - 1][key];
    latestEl.textContent = `${fmt(latestVal, digits)} ${unit}`;

    const W = 420, H = 128, padX = 8, padTop = 10, padBottom = 20;
    const vals = valid.map((p) => Number(p[key]));
    let minV = minFloor !== null ? Math.min(minFloor, ...vals) : Math.min(...vals);
    let maxV = Math.max(...vals);
    if (maxV - minV < 0.1) { minV -= 1; maxV += 1; }

    const xMin = valid[0].timestamp;
    const xMax = Math.max(valid[valid.length - 1].timestamp, xMin + 1);
    const coords = valid.map((p) => [
      padX + ((p.timestamp - xMin) / (xMax - xMin)) * (W - padX * 2),
      padTop + (1 - (Number(p[key]) - minV) / (maxV - minV)) * (H - padTop - padBottom),
    ]);

    const linePath = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    const baseY = H - padBottom;
    const areaPath = `${linePath} L${coords[coords.length - 1][0].toFixed(1)},${baseY} L${coords[0][0].toFixed(1)},${baseY} Z`;
    const gradId = `grad-${containerId}`;
    const css = getComputedStyle(document.documentElement);
    const gridColor = css.getPropertyValue("--chart-grid").trim() || "rgba(148,163,184,0.14)";
    const labelColor = css.getPropertyValue("--chart-label").trim() || "#94a3b8";

    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
        <defs>
          <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${color}" stop-opacity="0.30"/>
            <stop offset="100%" stop-color="${color}" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        <line x1="${padX}" y1="${padTop}" x2="${W - padX}" y2="${padTop}" stroke="${gridColor}" stroke-dasharray="3 3"/>
        <line x1="${padX}" y1="${baseY}" x2="${W - padX}" y2="${baseY}" stroke="${gridColor}"/>
        <path d="${areaPath}" fill="url(#${gradId})"/>
        <path d="${linePath}" fill="none" stroke="${color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
        <text x="${padX + 2}" y="${padTop + 10}" fill="${labelColor}" font-size="10">${fmt(maxV, digits === 0 ? 0 : 1)}</text>
        <text x="${padX + 2}" y="${baseY - 4}" fill="${labelColor}" font-size="10">${fmt(minV, digits === 0 ? 0 : 1)}</text>
        <text x="${padX}" y="${H - 4}" fill="${labelColor}" font-size="9.5">${fmtTime(xMin)}</text>
        <text x="${W - padX}" y="${H - 4}" text-anchor="end" fill="${labelColor}" font-size="9.5">${fmtTime(xMax)}</text>
      </svg>`;
  }

  function renderHistoryChartsIfCached() {
    renderSparkline("chart-soc", "chart-soc-latest", cachedHistoryPoints, "soc", "#10b981", "%", 1, 0);
    renderSparkline("chart-power", "chart-power-latest", cachedHistoryPoints, "charging_power_kw", "#06b6d4", "kW", 2, 0);
    renderSparkline("chart-range", "chart-range-latest", cachedHistoryPoints, "range_km", "#3b82f6", "km", 0, 0);
    renderSparkline("chart-aux", "chart-aux-latest", cachedHistoryPoints, "aux_battery_voltage", "#f59e0b", "V", 2, null);
  }

  async function loadHistory() {
    lastHistoryFetch = Date.now();
    try {
      const res = await apiFetch(`/api/history?hours=${historyHours}`);
      if (!res.ok) return;
      cachedHistoryPoints = await res.json();
      renderHistoryChartsIfCached();
    } catch (err) {
      if (err.message !== "Unauthorized") console.warn("History fetch failed:", err);
    }
  }

  function connectStream() {
    if (eventSource) eventSource.close();
    eventSource = new EventSource("/api/stream");
    eventSource.onmessage = (event) => {
      try {
        renderState(JSON.parse(event.data));
      } catch (err) {
        console.warn("Malformed SSE payload:", err);
      }
    };
    eventSource.onerror = () => {
      $("stream-dot").className = "pulse-dot offline";
    };
  }

  async function bootstrap() {
    try {
      const statusRes = await fetch("/api/auth/status", { credentials: "same-origin" });
      const auth = await statusRes.json();
      if (auth.auth_enabled && !auth.authenticated) {
        showAuthOverlay();
        return;
      }
      hideAuthOverlay();
      const stateRes = await apiFetch("/api/state");
      if (stateRes.ok) renderState(await stateRes.json());
      await loadHistory();
      connectStream();
    } catch (err) {
      showToast("Unable to connect to dashboard backend.", true);
    }
  }

  // Wire listeners
  $("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const token = $("auth-token-input").value.trim();
    const res = await fetch("/api/auth/login", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    });
    if (!res.ok) {
      const errEl = $("auth-error");
      errEl.textContent = "Invalid passcode. Please try again.";
      errEl.classList.remove("hidden");
      return;
    }
    $("auth-token-input").value = "";
    hideAuthOverlay();
    bootstrap();
  });

  $("logout-btn").addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
    showAuthOverlay();
  });

  $("refresh-btn").addEventListener("click", async () => {
    const btn = $("refresh-btn");
    btn.classList.add("spinning");
    try {
      const res = await apiFetch("/api/refresh", { method: "POST" });
      const data = await res.json();
      if (data.state) renderState(data.state);
      showToast(data.message || "Refreshed", !data.ok);
      await loadHistory();
    } catch (err) {
      if (err.message !== "Unauthorized") showToast("Refresh failed.", true);
    } finally {
      btn.classList.remove("spinning");
    }
  });

  document.querySelectorAll(".pill-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const res = await apiFetch("/api/demo/scenario", {
          method: "POST",
          body: JSON.stringify({ scenario: btn.dataset.scenario }),
        });
        if (res.ok) {
          renderState(await res.json());
          showToast(`Demo scenario: ${btn.dataset.scenario}`);
        }
      } catch (err) {
        showToast("Could not switch demo scenario.", true);
      }
    });
  });

  document.querySelectorAll(".control-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      pendingAction = btn.dataset.action;
      $("confirm-title").textContent = "Confirm Remote Command";
      $("confirm-body").textContent = `${btn.dataset.label}?`;
      $("confirm-overlay").classList.remove("hidden");
    });
  });

  $("confirm-cancel").addEventListener("click", () => {
    pendingAction = null;
    $("confirm-overlay").classList.add("hidden");
  });

  $("confirm-ok").addEventListener("click", async () => {
    const action = pendingAction;
    pendingAction = null;
    $("confirm-overlay").classList.add("hidden");
    if (!action) return;
    try {
      const res = await apiFetch(`/api/control/${action}`, { method: "POST" });
      const result = await res.json();
      showToast(result.message, !result.ok);
    } catch (err) {
      if (err.message !== "Unauthorized") showToast("Failed to send command.", true);
    }
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      historyHours = Number(btn.dataset.hours);
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      loadHistory();
    });
  });

  $("toggle-map-btn").addEventListener("click", () => {
    mapVisible = !mapVisible;
    $("map-embed-wrap").classList.toggle("hidden", !mapVisible);
    $("toggle-map-btn").textContent = mapVisible ? "Hide Map" : "Preview Map";
    if (mapVisible && currentState && currentState.telemetry && currentState.telemetry.gps) {
      const { latitude, longitude } = currentState.telemetry.gps;
      if (latitude !== null && longitude !== null) updateMapIframe(latitude, longitude);
    }
  });

  initTheme();
  initTurntable();
  bootstrap();
})();
