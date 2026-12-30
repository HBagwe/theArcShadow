(() => {
  "use strict";

  const CIRCUMFERENCE = 2 * Math.PI * 90;
  const WHEEL_ORDER = ["fl", "fr", "rr", "rl"];
  const $ = (id) => document.getElementById(id);

  let eventSource = null;
  let currentState = null;
  let cachedHistoryPoints = [];
  let historyHours = 24;
  let tripsDays = 30;
  let chargesDays = 30;
  let cachedTrips = [];
  let cachedCharges = null;
  let rcMode = "auto";
  let rcRoundTrip = false;
  let selectedTripId = null;
  let lastTripsFetch = 0;
  let lastChargesFetch = 0;
  let mapLoaded = false;
  let pendingAction = null;
  let cooldownTimer = null;
  let toastTimer = null;
  let lastHistoryFetch = 0;
  let activeWheel = "fl";
  let autoRotateTimer = null;
  let dragStartX = null;

  const LOCK_SVG = `<svg viewBox="0 0 24 24" class="svg-icon xs"><rect x="5" y="11" width="14" height="9" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8.5 11V8a3.5 3.5 0 0 1 7 0v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;
  const UNLOCK_SVG = `<svg viewBox="0 0 24 24" class="svg-icon xs"><rect x="5" y="11" width="14" height="9" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8.5 11V8a3.5 3.5 0 0 1 6.7-1.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;

  /* ---------------- Theme Studio & Customization ---------------- */
  const THEME_PRESETS = {
    electric: { accent: "#38bdf8", accent2: "#818cf8" },
    emerald: { accent: "#10b981", accent2: "#06b6d4" },
    crimson: { accent: "#f43f5e", accent2: "#fb7185" },
    violet: { accent: "#a855f7", accent2: "#6366f1" },
    amber: { accent: "#f59e0b", accent2: "#f97316" },
    mono: { accent: "#94a3b8", accent2: "#475569" },
  };
  const DEFAULT_PREFS = {
    mode: "auto",
    preset: "electric",
    accent: "#38bdf8",
    accent2: "#818cf8",
    surface: "glass",
    carColor: "accent",
    customAccent: false,
  };
  let portalPrefs = { ...DEFAULT_PREFS };

  function hexToRgba(hex, alpha) {
    const clean = (hex || "#38bdf8").replace("#", "");
    if (clean.length !== 6) return `rgba(56,189,248,${alpha})`;
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r},${g},${b},${alpha})`;
  }

  function shiftHex(hex, amount) {
    const clean = (hex || "#38bdf8").replace("#", "");
    if (clean.length !== 6) return "#818cf8";
    const r = Math.max(0, Math.min(255, parseInt(clean.slice(0, 2), 16) + amount));
    const g = Math.max(0, Math.min(255, parseInt(clean.slice(2, 4), 16) + amount));
    const b = Math.max(0, Math.min(255, parseInt(clean.slice(4, 6), 16) + amount));
    return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
  }

  function savePrefs() {
    try { localStorage.setItem("mg-portal-prefs", JSON.stringify(portalPrefs)); } catch (e) {}
  }

  function applyPrefs() {
    const root = document.documentElement;
    root.setAttribute("data-theme", portalPrefs.mode);
    root.setAttribute("data-preset", portalPrefs.preset);
    root.setAttribute("data-surface", portalPrefs.surface);
    root.style.setProperty("--accent", portalPrefs.accent);
    root.style.setProperty("--accent-2", portalPrefs.accent2);
    root.style.setProperty("--accent-bg", hexToRgba(portalPrefs.accent, 0.14));
    root.style.setProperty("--bg-accent-1", hexToRgba(portalPrefs.accent, 0.12));
    root.style.setProperty("--bg-accent-2", hexToRgba(portalPrefs.accent2, 0.10));

    // Sync header pills & Theme Studio UI controls
    document.querySelectorAll(".theme-opt").forEach((b) => {
      b.classList.toggle("active", b.dataset.themeChoice === portalPrefs.mode);
    });
    document.querySelectorAll(".studio-opt[data-mode]").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === portalPrefs.mode);
    });
    document.querySelectorAll(".studio-opt[data-surface]").forEach((b) => {
      b.classList.toggle("active", b.dataset.surface === portalPrefs.surface);
    });
    document.querySelectorAll(".preset-swatch").forEach((b) => {
      b.classList.toggle("active", !portalPrefs.customAccent && b.dataset.preset === portalPrefs.preset);
    });
    document.querySelectorAll(".car-swatch").forEach((b) => {
      b.classList.toggle("active", b.dataset.carColor === portalPrefs.carColor);
    });
    $("custom-accent-input").value = portalPrefs.accent;
    $("custom-accent-hex").textContent = portalPrefs.accent;

    renderGeoCarAngles();
    if (cachedHistoryPoints.length) renderCharts();
    if (cachedTrips.length) drawTripEffChart(cachedTrips);
  }

  function renderGeoCarAngles() {
    if (!window.MgGeoCar) return;
    const t = currentState ? currentState.telemetry : null;
    const lg = t ? t.lights : {};
    const ty = t ? t.tyres : {};
    const c = t ? t.charge : null;
    const lightsOn = Boolean(lg.dipped_beam_on || lg.main_beam_on || lg.side_lights_on);
    const isCharging = Boolean(c && c.is_charging);
    const psiMap = {
      fl: ty.front_left_psi,
      fr: ty.front_right_psi,
      rl: ty.rear_left_psi,
      rr: ty.rear_right_psi,
    };
    WHEEL_ORDER.forEach((angle) => {
      const slot = $(`car-img-${angle}`);
      if (!slot) return;
      slot.innerHTML = window.MgGeoCar.renderAngle(angle, {
        carColor: portalPrefs.carColor,
        accentColor: portalPrefs.accent,
        lightsOn,
        isCharging,
        activeAlert: classifyPsi(psiMap[angle]),
      });
    });
  }

  function initTheme() {
    try {
      const raw = localStorage.getItem("mg-portal-prefs");
      if (raw) {
        portalPrefs = { ...DEFAULT_PREFS, ...JSON.parse(raw) };
      } else {
        const legacy = localStorage.getItem("mg-theme");
        if (["auto", "light", "dark"].includes(legacy)) portalPrefs.mode = legacy;
      }
    } catch (e) {}
    applyPrefs();

    document.querySelectorAll(".theme-opt").forEach((btn) => {
      btn.addEventListener("click", () => {
        portalPrefs.mode = btn.dataset.themeChoice;
        savePrefs();
        applyPrefs();
      });
    });

    // Theme Studio Modal
    $("theme-studio-btn").addEventListener("click", () => $("theme-overlay").classList.remove("hidden"));
    $("theme-modal-close").addEventListener("click", () => $("theme-overlay").classList.add("hidden"));
    $("theme-done-btn").addEventListener("click", () => $("theme-overlay").classList.add("hidden"));
    $("theme-overlay").addEventListener("click", (e) => {
      if (e.target.id === "theme-overlay") $("theme-overlay").classList.add("hidden");
    });

    document.querySelectorAll(".studio-opt[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        portalPrefs.mode = btn.dataset.mode;
        savePrefs();
        applyPrefs();
      });
    });
    document.querySelectorAll(".studio-opt[data-surface]").forEach((btn) => {
      btn.addEventListener("click", () => {
        portalPrefs.surface = btn.dataset.surface;
        savePrefs();
        applyPrefs();
      });
    });
    document.querySelectorAll(".preset-swatch").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = THEME_PRESETS[btn.dataset.preset];
        if (!p) return;
        portalPrefs.preset = btn.dataset.preset;
        portalPrefs.accent = p.accent;
        portalPrefs.accent2 = p.accent2;
        portalPrefs.customAccent = false;
        savePrefs();
        applyPrefs();
      });
    });
    $("custom-accent-input").addEventListener("input", (e) => {
      const hex = e.target.value;
      portalPrefs.accent = hex;
      portalPrefs.accent2 = shiftHex(hex, -36);
      portalPrefs.customAccent = true;
      savePrefs();
      applyPrefs();
    });
    document.querySelectorAll(".car-swatch").forEach((btn) => {
      btn.addEventListener("click", () => {
        portalPrefs.carColor = btn.dataset.carColor;
        savePrefs();
        applyPrefs();
      });
    });
    $("theme-reset-btn").addEventListener("click", () => {
      portalPrefs = { ...DEFAULT_PREFS };
      savePrefs();
      applyPrefs();
      showToast("Theme reset to default");
    });

    if (window.matchMedia) {
      window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
        if (portalPrefs.mode === "auto") {
          renderGeoCarAngles();
          if (cachedHistoryPoints.length) renderCharts();
        }
      });
    }
  }

  /* ---------------- App Navigation Tabs ---------------- */
  function switchTab(tabName) {
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${tabName}`);
    });
    document.querySelectorAll(".nav-tab, .dock-nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    if (tabName === "trips" || tabName === "charge") {
      if (cachedHistoryPoints.length) renderCharts();
      else loadHistory();
      if (tabName === "trips") loadTrips();
      if (tabName === "charge") { loadCharges(); updateRangeConfidence(); }
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function initNavigation() {
    document.querySelectorAll(".nav-tab, .dock-nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.querySelectorAll("[data-jump-tab]").forEach((el) => {
      el.addEventListener("click", () => switchTab(el.dataset.jumpTab));
    });
  }

  /* ---------------- Interactive Rotating Car Showcase ---------------- */
  function selectWheelAngle(wheel, direction = 1) {
    if (!WHEEL_ORDER.includes(wheel) || wheel === activeWheel) return;
    const prevImg = $(`car-img-${activeWheel}`);
    const nextImg = $(`car-img-${wheel}`);
    activeWheel = wheel;

    if (prevImg) prevImg.classList.remove("active", "enter-left", "enter-right");
    if (nextImg) {
      nextImg.classList.remove("active", "enter-left", "enter-right");
      nextImg.classList.add(direction >= 0 ? "enter-right" : "enter-left");
      void nextImg.offsetWidth;
      nextImg.classList.remove("enter-left", "enter-right");
      nextImg.classList.add("active");
    }
    document.querySelectorAll(".wheel-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.wheel === activeWheel);
    });
  }

  function stepWheel(delta) {
    const idx = WHEEL_ORDER.indexOf(activeWheel);
    selectWheelAngle(WHEEL_ORDER[(idx + delta + WHEEL_ORDER.length) % WHEEL_ORDER.length], delta);
  }

  function toggleAutoRotate() {
    const btn = $("autorotate-btn");
    if (autoRotateTimer) {
      clearInterval(autoRotateTimer);
      autoRotateTimer = null;
      btn.setAttribute("aria-pressed", "false");
      $("autorotate-label").textContent = "360°";
    } else {
      autoRotateTimer = setInterval(() => stepWheel(1), 2200);
      btn.setAttribute("aria-pressed", "true");
      $("autorotate-label").textContent = "Stop";
    }
  }

  function initTurntable() {
    $("rotate-prev").addEventListener("click", () => stepWheel(-1));
    $("rotate-next").addEventListener("click", () => stepWheel(1));
    $("autorotate-btn").addEventListener("click", toggleAutoRotate);
    document.querySelectorAll(".wheel-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextIdx = WHEEL_ORDER.indexOf(btn.dataset.wheel);
        const curIdx = WHEEL_ORDER.indexOf(activeWheel);
        selectWheelAngle(btn.dataset.wheel, nextIdx >= curIdx ? 1 : -1);
      });
    });

    const stage = $("hero-stage");
    stage.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button")) return;
      dragStartX = e.clientX;
    });
    stage.addEventListener("pointerup", (e) => {
      if (dragStartX === null) return;
      const dx = e.clientX - dragStartX;
      dragStartX = null;
      if (Math.abs(dx) > 34) stepWheel(dx < 0 ? 1 : -1);
    });
    stage.addEventListener("pointercancel", () => { dragStartX = null; });
    stage.addEventListener("keydown", (e) => {
      if (e.key === "ArrowLeft") stepWheel(-1);
      if (e.key === "ArrowRight") stepWheel(1);
    });
  }

  /* ---------------- Utilities ---------------- */
  function showToast(msg, isError = false) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.toggle("error", isError);
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 3800);
  }

  function fmt(v, d = 1, fallback = "--") {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return fallback;
    return Number(v).toFixed(d);
  }
  function fmtTime(ep) {
    return ep ? new Date(ep * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "--";
  }
  function fmtTimeFull(ep) {
    return ep ? new Date(ep * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "--";
  }
  function fmtDurationMin(m) {
    if (m === null || m === undefined) return "--";
    if (m <= 0) return "Done";
    const h = Math.floor(m / 60), r = Math.round(m % 60);
    return h > 0 ? `${h}h ${r}m` : `${r}m`;
  }
  function setTag(id, text, tone = "") {
    const el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = tone ? `tag ${tone}` : "tag";
  }
  function classifyPsi(psi) {
    if (psi === null || psi === undefined) return "";
    if (psi < 29 || psi > 45) return "low";
    if (psi < 31 || psi > 41) return "warn";
    return "ok";
  }
  function togglePanel(id, isOpen, cls = "panel-open") {
    const el = $(id);
    if (el) el.classList.toggle(cls, Boolean(isOpen));
  }
  function escapeHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  /* ---------------- Auth & API ---------------- */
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
    if (eventSource) { eventSource.close(); eventSource = null; }
    $("auth-overlay").classList.remove("hidden");
    $("auth-token-input").focus();
  }
  function hideAuthOverlay() {
    $("auth-overlay").classList.add("hidden");
    $("auth-error").classList.add("hidden");
  }

  /* ---------------- Render Live Telemetry ---------------- */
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
    const carTitle = v.brand && v.model ? `${v.brand} ${v.model}` : (v.name || "MG ZS EV");
    $("vehicle-name").textContent = carTitle;
    const regNum = cfg.reg_number || "MH-04-MN-6594";
    $("reg-plate-text").textContent = regNum;
    $("diag-reg-num").textContent = regNum;
    $("vehicle-vin").textContent = v.vin_masked || "—";
    $("header-meta").textContent = [
      v.color_name,
      data.last_updated ? `Updated ${fmtTime(data.last_updated)}` : "Waiting…",
    ].filter(Boolean).join(" • ");

    const badge = $("state-dot");
    const st = data.connection_state;
    const stMap = {
      connected: ["live", "Live"],
      saved: ["saved", "Saved"],
      demo: ["demo", "Demo"],
      polling: ["saved", "Updating"],
      starting: ["saved", "Starting"],
      mfa_required: ["error", "MFA Req."],
      login_rejected: ["error", "Login Err"],
      unreachable: ["error", "Offline"],
      error: ["error", "Error"],
    };
    const [cls, txt] = stMap[st] || ["demo", st];
    badge.className = `live-badge ${cls}`;
    $("state-label").textContent = txt;
    $("logout-btn").classList.toggle("hidden", !cfg.auth_enabled);

    // Notice Strip
    const banner = $("context-banner");
    const demoControls = $("demo-controls");
    if (cfg.demo_mode) {
      banner.className = "notice-strip";
      $("banner-title").textContent = "Demo Mode";
      $("banner-message").textContent = "Simulated MG ZS EV data";
      demoControls.classList.remove("hidden");
      const scenario = data.meta ? data.meta.demo_scenario : "charging";
      demoControls.querySelectorAll(".pill-btn").forEach((b) => b.classList.toggle("active", b.dataset.scenario === scenario));
    } else if (["mfa_required", "login_rejected", "unreachable", "error"].includes(st)) {
      banner.className = "notice-strip error";
      $("banner-title").textContent = "Connection Notice:";
      $("banner-message").textContent = data.status_message;
      demoControls.classList.add("hidden");
    } else {
      banner.className = "notice-strip hidden";
      demoControls.classList.add("hidden");
    }

    startCooldown(data.manual_cooldown_remaining_s || 0);

    // Hero Car Stage
    const soc = t ? t.soc : null;
    const isCharging = Boolean(c && c.is_charging);
    const isPlugged = Boolean(c && c.is_plugged_in);
    const locked = o.locked;

    $("hero-range").textContent = t && t.range_km !== null ? fmt(t.range_km, 0) : "--";
    $("hero-soc").textContent = soc !== null && soc !== undefined ? `${fmt(soc, soc % 1 ? 1 : 0)}%` : "--%";
    const clampedSoc = soc !== null && soc !== undefined ? Math.max(0, Math.min(100, soc)) : 0;
    $("hero-batt-fill").style.width = `${clampedSoc}%`;
    $("hero-charge-status").textContent = isCharging
      ? `Charging ${fmt(c.charging_power_kw, 1)} kW`
      : isPlugged
        ? (soc >= 99 ? "Full • Plugged In" : "Plugged In")
        : (t && t.is_moving ? "Driving" : "Parked");

    const stage = $("hero-stage");
    const lockPill = $("hero-lock-pill");
    stage.classList.remove("locked", "unlocked");
    lockPill.classList.remove("locked", "unlocked", "unknown");
    const tdLockGroup = $("td-lock-group");
    if (locked === true) {
      stage.classList.add("locked");
      lockPill.classList.add("locked");
      $("hero-lock-icon").innerHTML = LOCK_SVG;
      $("hero-lock-text").textContent = "Locked";
      setTag("lock-chip", "Locked", "good");
      if (tdLockGroup) tdLockGroup.classList.remove("unlocked");
      $("svg-lock-glyph").innerHTML = `<rect x="2.5" y="7.5" width="11" height="7" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M5 7.5V5.5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>`;
    } else if (locked === false) {
      stage.classList.add("unlocked");
      lockPill.classList.add("unlocked");
      $("hero-lock-icon").innerHTML = UNLOCK_SVG;
      $("hero-lock-text").textContent = "Unlocked";
      setTag("lock-chip", "Unlocked", "warn");
      if (tdLockGroup) tdLockGroup.classList.add("unlocked");
      $("svg-lock-glyph").innerHTML = `<rect x="2.5" y="7.5" width="11" height="7" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M5 7.5V5.5a3 3 0 0 1 5.6-1.2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>`;
    } else {
      lockPill.classList.add("unknown");
      $("hero-lock-icon").innerHTML = LOCK_SVG;
      $("hero-lock-text").textContent = "Unknown";
      setTag("lock-chip", "Unknown", "");
      if (tdLockGroup) tdLockGroup.classList.remove("unlocked");
      $("svg-lock-glyph").innerHTML = `<rect x="2.5" y="7.5" width="11" height="7" rx="2" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M5 7.5V5.5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>`;
    }

    // Wheel Pills + Vehicle Blueprint TPMS Cards
    const wheelVals = {
      fl: ty.front_left_psi,
      fr: ty.front_right_psi,
      rl: ty.rear_left_psi,
      rr: ty.rear_right_psi,
    };
    const wheelNames = { fl: "Front Left", fr: "Front Right", rl: "Rear Left", rr: "Rear Right" };
    const validPsis = Object.values(wheelVals).filter((x) => x !== null && x !== undefined);
    const avgPsi = validPsis.length ? validPsis.reduce((a, b) => a + b, 0) / validPsis.length : null;
    Object.entries(wheelVals).forEach(([k, psi]) => {
      const tone = classifyPsi(psi);
      const hpEl = $(`hp-${k}`);
      if (hpEl) hpEl.textContent = psi !== null && psi !== undefined ? `${fmt(psi, 1)}` : "--";
      const pill = document.querySelector(`.wheel-pill[data-wheel="${k}"]`);
      if (pill) {
        pill.classList.remove("ok", "warn", "low");
        if (tone) pill.classList.add(tone);
      }
      const wheelRect = $(`td-wheel-${k}`);
      if (wheelRect) {
        wheelRect.setAttribute("class", tone ? `td-wheel ${tone}` : "td-wheel");
      }
      const card = $(`tpms-${k}`);
      if (card) {
        const statusLabel = psi === null || psi === undefined
          ? "—"
          : psi < 29 ? "Low" : psi > 45 ? "High" : tone === "warn" ? (psi < 31 ? "Low" : "High") : "OK";
        const pct = psi !== null && psi !== undefined ? Math.max(8, Math.min(100, ((psi - 22) / 28) * 100)) : 0;
        card.className = tone ? `tpms-card ${tone}` : "tpms-card";
        card.innerHTML = `
          <div class="tpms-card-head"><span>${wheelNames[k]}</span><em class="tpms-status">${statusLabel}</em></div>
          <div class="tpms-reading"><strong>${psi !== null && psi !== undefined ? fmt(psi, 1) : "--"}</strong><small>PSI</small></div>
          <div class="tpms-bar"><i style="width:${pct.toFixed(0)}%"></i></div>
        `;
      }
    });

    // AC Quick Action State
    const acOn = Boolean(t && t.climate_running);
    const acBtn = $("ac-toggle-btn");
    acBtn.dataset.action = acOn ? "climate_off" : "climate_on";
    acBtn.dataset.label = acOn ? "Turn off cabin AC" : "Start cabin AC";
    $("ac-dock-circle").classList.toggle("active-on", acOn);
    $("ac-dock-label").textContent = acOn ? "AC On" : "Climate";

    // Enable/disable controls
    const ctrlEnabled = Boolean(cfg.controls_enabled);
    document.querySelectorAll(".control-btn").forEach((b) => { b.disabled = !ctrlEnabled; });
    $("controls-hint").textContent = cfg.demo_mode
      ? "Demo simulator — commands update the car view immediately."
      : ctrlEnabled
        ? (cfg.has_control_pin ? "Tap any quick control — confirmation is always requested first." : "Add MG_CONTROL_PIN in Render/.env to enable remote commands.")
        : "Read-only mode active. Set MG_ENABLE_CONTROLS=true and MG_CONTROL_PIN to unlock remote commands.";

    // Openings
    const openList = [];
    if (o.driver_door_open) openList.push("Driver Door");
    if (o.passenger_door_open) openList.push("Passenger Door");
    if (o.rear_left_door_open) openList.push("Rear Left Door");
    if (o.rear_right_door_open) openList.push("Rear Right Door");
    if (o.boot_open) openList.push("Boot");
    if (o.bonnet_open) openList.push("Bonnet");
    if (o.sunroof_open) openList.push("Sunroof");
    const windowsOpen = o.driver_window_open || o.passenger_window_open || o.rear_left_window_open || o.rear_right_window_open;
    if (windowsOpen) openList.push("Window(s)");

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
    renderGeoCarAngles();

    $("openings-summary").innerHTML = openList.length === 0
      ? `<span class="mini-pill ok">All doors, boot &amp; windows closed</span>`
      : openList.map((x) => `<span class="mini-pill warn">Open: ${x}</span>`).join("");

    // Home Bento Pods
    setTag("home-plug-chip", isCharging ? "Charging" : isPlugged ? "Plugged" : "Unplugged", isCharging ? "cyan" : isPlugged ? "good" : "");
    $("home-power-val").innerHTML = `${fmt(c ? c.charging_power_kw : 0, 1)} <small>kW</small>`;
    $("home-charge-sub").textContent = isCharging
      ? `${fmtDurationMin(c.charge_time_remaining_min)} remaining`
      : isPlugged
        ? (soc >= 99 ? "100% charged & connected" : "Connected • Idle")
        : "No charger connected";

    setTag("home-ac-chip", acOn ? "AC On" : "AC Off", acOn ? "cyan" : "");
    $("home-temp-val").innerHTML = `${fmt(t ? t.interior_temperature : null, 1)} <small>°C</small>`;
    $("home-ext-sub").textContent = `Outside ${fmt(t ? t.exterior_temperature : null, 1)} °C`;

    const worstPsi = validPsis.some((p) => classifyPsi(p) === "low")
      ? "bad"
      : validPsis.some((p) => classifyPsi(p) === "warn")
        ? "warn"
        : "good";
    setTag("home-tpms-chip", worstPsi === "good" ? "OK" : worstPsi === "warn" ? "Check" : "Alert", worstPsi);
    $("home-tpms-val").innerHTML = `${fmt(avgPsi, 1)} <small>PSI avg</small>`;
    $("home-doors-sub").textContent = openList.length ? `${openList.length} open: ${openList[0]}` : "All doors closed";

    const auxV = t ? t.aux_battery_voltage : null;
    const auxLabel = auxV === null ? "12V" : auxV < 12.0 ? "Low" : auxV < 12.4 ? "Fair" : auxV >= 13.2 ? "Charging" : "Healthy";
    const auxTone = auxV === null ? "" : auxV < 12.0 ? "bad" : auxV < 12.4 ? "warn" : auxV >= 13.2 ? "cyan" : "good";
    setTag("home-aux-chip", auxLabel, auxTone);
    $("home-aux-val").innerHTML = `${fmt(auxV, 2)} <small>V</small>`;
    $("home-odo-sub").textContent = t && t.odometer_km !== null ? `${Number(t.odometer_km).toLocaleString()} km` : "Odometer --";

    // Charge Hub
    const arc = $("soc-arc");
    arc.style.strokeDasharray = `${CIRCUMFERENCE}`;
    arc.style.strokeDashoffset = `${CIRCUMFERENCE * (1 - clampedSoc / 100)}`;
    arc.style.stroke = soc !== null && soc < 20 ? "url(#evGradLow)" : soc !== null && soc < 35 ? "url(#evGradWarn)" : "url(#evGradGood)";
    $("soc-value").textContent = soc !== null && soc !== undefined ? `${fmt(soc, soc % 1 ? 1 : 0)}%` : "--%";
    $("energy-value").textContent = `${fmt(c ? c.battery_energy_kwh : null, 1)} / ${fmt(c && c.total_battery_capacity_kwh ? c.total_battery_capacity_kwh : 50.3, 1)} kWh`;
    $("eta-value").textContent = isCharging && c && c.estimated_completion_time
      ? `Full by ${fmtTime(c.estimated_completion_time)}`
      : (soc >= 99 ? "Fully Charged" : (t && t.range_km !== null ? `${fmt(t.range_km, 0)} km range` : "—"));

    setTag("plug-chip", isPlugged ? "Plugged In" : "Unplugged", isPlugged ? "cyan" : "");
    setTag("charge-state-chip", isCharging ? "Charging" : isPlugged ? "Ready" : "Idle", isCharging ? "cyan" : isPlugged ? "good" : "");
    $("charging-headline").textContent = isCharging
      ? `Delivering ${fmt(c.charging_power_kw, 2)} kW`
      : isPlugged
        ? (soc >= 99 ? "Battery full • cable connected" : "Cable connected • not charging")
        : "Unplugged";
    $("chg-power").innerHTML = `${fmt(c ? c.charging_power_kw : 0, 2)} <small>kW</small>`;
    $("chg-remaining").textContent = isCharging && c ? fmtDurationMin(c.charge_time_remaining_min) : (soc >= 99 && isPlugged ? "Done" : "--");
    $("chg-voltage").textContent = c && c.charging_voltage ? `${fmt(c.charging_voltage, 1)} V` : "-- V";
    $("chg-current").textContent = c && c.charging_current ? `${fmt(c.charging_current, 1)} A` : "-- A";
    $("pack-voltage").textContent = c && c.working_voltage ? `${fmt(c.working_voltage, 1)} V` : "-- V";
    $("pack-current").textContent = c && c.working_current !== null && c.working_current !== undefined ? `${fmt(c.working_current, 1)} A` : "-- A";
    $("chg-elapsed").textContent = c && c.charge_time_elapsed_s !== null ? fmtDurationMin(Math.floor(c.charge_time_elapsed_s / 60)) : "--";
    $("since-charge").textContent = c && c.distance_since_last_charge_km !== null && c.distance_since_last_charge_km !== undefined ? `${fmt(c.distance_since_last_charge_km, 1)} km` : "-- km";
    $("range-value").textContent = t && t.range_km !== null ? `${fmt(t.range_km, 0)} km` : "-- km";
    $("chg-station").textContent = c && (c.charging_pile_supplier || c.charging_pile_id)
      ? [c.charging_pile_supplier, c.charging_pile_id].filter(Boolean).join(" • ")
      : "Not connected";

    // Vehicle Diagnostics
    $("aux-voltage").textContent = auxV !== null ? `${fmt(auxV, 2)} V` : "-- V";
    const auxPct = auxV !== null ? Math.max(5, Math.min(100, ((auxV - 11.2) / 3.4) * 100)) : 0;
    const auxBar = $("aux-bar");
    auxBar.style.width = `${auxPct}%`;
    auxBar.className = "bar-fill";
    if (auxV !== null && auxV < 12.0) auxBar.classList.add("low");
    else if (auxV !== null && auxV < 12.4) auxBar.classList.add("warn");
    $("aux-verdict").textContent = auxV === null
      ? "No reading yet."
      : auxV >= 13.2
        ? "Actively being topped up by the high-voltage pack."
        : auxV >= 12.4
          ? "Healthy resting voltage."
          : "Voltage looks low — avoid unnecessary wake-ups.";

    $("odometer-value").textContent = t && t.odometer_km !== null ? `${Number(t.odometer_km).toLocaleString()} km` : "-- km";
    $("motion-status").textContent = t ? (t.is_moving ? "Driving" : "Parked") : "--";
    $("handbrake-status").textContent = o.handbrake === true ? "Engaged" : o.handbrake === false ? "Released" : "--";
    $("lights-status").textContent = lightsOn ? "On" : "Off";
    $("temps-pair").textContent = `${fmt(t ? t.interior_temperature : null, 1)} / ${fmt(t ? t.exterior_temperature : null, 1)} °C`;
    const alerts = t && Array.isArray(t.vehicle_alerts) ? t.vehicle_alerts.length : 0;
    $("alerts-status").textContent = alerts === 0 ? "None" : String(alerts);
    $("source-server").textContent = t && t.server ? `MG India (${t.server})` : (cfg.demo_mode ? "Demo" : "auto");
    $("next-poll").textContent = data.next_poll_at ? fmtTime(data.next_poll_at) : "--";
    setTag("climate-chip", acOn ? "AC On" : "AC Off", acOn ? "cyan" : "");

    // GPS
    if (gps && gps.latitude !== null && gps.longitude !== null) {
      setTag("gps-chip", gps.gps_status || "Fix", "good");
      $("gps-coords").textContent = `${fmt(gps.latitude, 5)}, ${fmt(gps.longitude, 5)}`;
      $("gps-speed").innerHTML = `${fmt(gps.speed_kmh, 0)} <small>km/h</small>`;
      $("gps-heading").textContent = gps.heading_deg !== null ? `${gps.heading_deg}°` : "--°";
      $("gps-alt").innerHTML = `${gps.altitude_m !== null ? gps.altitude_m : "--"} <small>m</small>`;
      $("gps-sats").textContent = gps.satellites !== null ? String(gps.satellites) : "--";
      $("compass-needle").style.transform = `rotate(${gps.heading_deg || 0}deg)`;

      const gmaps = $("gmaps-link");
      gmaps.href = `https://www.google.com/maps?q=${gps.latitude},${gps.longitude}`;
      gmaps.classList.remove("disabled");
      const osm = $("osm-link");
      osm.href = `https://www.openstreetmap.org/?mlat=${gps.latitude}&mlon=${gps.longitude}#map=16/${gps.latitude}/${gps.longitude}`;
      osm.classList.remove("disabled");
      if (mapLoaded) loadMapFrame(gps.latitude, gps.longitude);
    } else {
      setTag("gps-chip", "No Fix", "");
      $("gps-coords").textContent = "Location unavailable";
      $("gmaps-link").classList.add("disabled");
      $("osm-link").classList.add("disabled");
    }

    // Events
    $("subscribers-label").textContent = `${data.active_subscribers || 1} viewer${data.active_subscribers === 1 ? "" : "s"}`;
    const events = data.recent_events || [];
    $("events-list").innerHTML = events.length === 0
      ? `<li class="muted small">No events yet.</li>`
      : events.map((ev) => `<li class="event-item ${ev.level === "warning" ? "warning" : ""}">
          <span class="event-time">${fmtTimeFull(ev.timestamp)}</span>
          <span class="event-cat">${escapeHtml(ev.category)}</span>
          <span>${escapeHtml(ev.message)}</span>
        </li>`).join("");

    if (Date.now() - lastHistoryFetch > 20000) loadHistory();
    if (Date.now() - lastTripsFetch > 30000) loadTrips();
    if (Date.now() - lastChargesFetch > 30000) loadCharges();
    updateRangeConfidence();
  }

  function loadMapFrame(lat, lon) {
    const d = 0.008;
    const url = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(`${lon - d},${lat - d},${lon + d},${lat + d}`)}&layer=mapnik&marker=${lat},${lon}`;
    const iframe = $("osm-iframe");
    if (iframe.dataset.url !== url) {
      iframe.src = url;
      iframe.dataset.url = url;
    }
    $("map-placeholder").classList.add("hidden");
    iframe.classList.remove("hidden");
  }

  function startCooldown(seconds) {
    clearInterval(cooldownTimer);
    const btn = $("refresh-btn");
    const lbl = $("refresh-label");
    let left = Math.max(0, Math.round(seconds));
    if (left <= 0) {
      btn.disabled = false;
      lbl.textContent = "Refresh";
      return;
    }
    btn.disabled = true;
    lbl.textContent = `${left}s`;
    cooldownTimer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        clearInterval(cooldownTimer);
        btn.disabled = false;
        lbl.textContent = "Refresh";
      } else {
        lbl.textContent = `${left}s`;
      }
    }, 1000);
  }

  /* ---------------- SVG History Charts ---------------- */
  function drawChart(hostId, latestId, key, color, unit, digits, minFloor) {
    const host = $(hostId);
    if (!host) return;
    const latestEl = latestId ? $(latestId) : null;
    const valid = cachedHistoryPoints.filter((p) => p[key] !== null && p[key] !== undefined);
    if (valid.length < 2) {
      host.innerHTML = `<div class="chart-empty">Collecting data…</div>`;
      if (latestEl) latestEl.textContent = valid.length === 1 ? `${fmt(valid[0][key], digits)} ${unit}` : `-- ${unit}`;
      return;
    }
    if (latestEl) latestEl.textContent = `${fmt(valid[valid.length - 1][key], digits)} ${unit}`;

    const W = 440, H = 150, px = 8, pt = 14, pb = 22;
    const vals = valid.map((p) => Number(p[key]));
    let minV = minFloor !== null ? Math.min(minFloor, ...vals) : Math.min(...vals);
    let maxV = Math.max(...vals);
    if (maxV - minV < 0.1) { minV -= 1; maxV += 1; }
    const x0 = valid[0].timestamp, x1 = Math.max(valid[valid.length - 1].timestamp, x0 + 1);
    const pts = valid.map((p) => [
      px + ((p.timestamp - x0) / (x1 - x0)) * (W - px * 2),
      pt + (1 - (Number(p[key]) - minV) / (maxV - minV)) * (H - pt - pb),
    ]);
    const line = pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    const base = H - pb;
    const area = `${line} L${pts[pts.length - 1][0].toFixed(1)},${base} L${pts[0][0].toFixed(1)},${base} Z`;
    const css = getComputedStyle(document.documentElement);
    const grid = css.getPropertyValue("--chart-grid").trim() || "rgba(255,255,255,0.08)";
    const lbl = css.getPropertyValue("--chart-label").trim() || "#7c8aa3";
    const gid = `g-${hostId}`;

    host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <defs>
        <linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="0.34"/>
          <stop offset="100%" stop-color="${color}" stop-opacity="0.01"/>
        </linearGradient>
      </defs>
      <line x1="${px}" y1="${pt}" x2="${W - px}" y2="${pt}" stroke="${grid}" stroke-dasharray="3 3"/>
      <line x1="${px}" y1="${base}" x2="${W - px}" y2="${base}" stroke="${grid}"/>
      <path d="${area}" fill="url(#${gid})"/>
      <path d="${line}" fill="none" stroke="${color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
      <text x="${px + 2}" y="${pt + 10}" fill="${lbl}" font-size="10">${fmt(maxV, digits === 0 ? 0 : 1)}</text>
      <text x="${px + 2}" y="${base - 5}" fill="${lbl}" font-size="10">${fmt(minV, digits === 0 ? 0 : 1)}</text>
      <text x="${px}" y="${H - 5}" fill="${lbl}" font-size="9.5">${fmtTime(x0)}</text>
      <text x="${W - px}" y="${H - 5}" text-anchor="end" fill="${lbl}" font-size="9.5">${fmtTime(x1)}</text>
    </svg>`;
  }

  function renderCharts() {
    drawChart("chart-soc", "chart-soc-latest", "soc", "#34d399", "%", 1, 0);
    drawChart("chart-power", "chart-power-latest", "charging_power_kw", "#38bdf8", "kW", 2, 0);
    drawChart("chart-power-charge", "chart-power-latest-dup", "charging_power_kw", "#38bdf8", "kW", 2, 0);
    drawChart("chart-range", "chart-range-latest", "range_km", "#818cf8", "km", 0, 0);
    drawChart("chart-aux", "chart-aux-latest", "aux_battery_voltage", "#fbbf24", "V", 2, null);
  }

  async function loadHistory() {
    lastHistoryFetch = Date.now();
    try {
      const res = await apiFetch(`/api/history?hours=${historyHours}`);
      if (!res.ok) return;
      cachedHistoryPoints = await res.json();
      renderCharts();
    } catch (err) {
      if (err.message !== "Unauthorized") console.warn("History load failed:", err);
    }
  }

  function connectStream() {
    if (eventSource) eventSource.close();
    eventSource = new EventSource("/api/stream");
    eventSource.onmessage = (e) => {
      try { renderState(JSON.parse(e.data)); } catch (err) {}
    };
    eventSource.onerror = () => {
      $("state-dot").className = "live-badge error";
      $("state-label").textContent = "Reconnecting";
    };
  }

  /* ---------------- Trips & Drive Analytics ---------------- */
  function fmtDateShort(ep) {
    if (!ep) return "--";
    const d = new Date(ep * 1000);
    return d.toLocaleDateString([], { day: "numeric", month: "short" }) + " • " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function fmtInr(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "₹--";
    return `₹${Math.round(Number(v)).toLocaleString("en-IN")}`;
  }

  function ecoTone(score) {
    if (score === null || score === undefined) return "mid";
    if (score >= 78) return "";
    if (score >= 60) return "mid";
    return "warn";
  }

  function drawTripEffChart(trips) {
    const host = $("chart-trip-eff");
    if (!host) return;
    const valid = [...trips].reverse().filter((t) => t.wh_per_km !== null && t.wh_per_km !== undefined);
    if (valid.length === 0) {
      host.innerHTML = `<div class="chart-empty">Drive efficiency bars will appear once trips are logged.</div>`;
      return;
    }
    const W = 520, H = 175, px = 22, pt = 18, pb = 28;
    const maxVal = Math.max(200, ...valid.map((t) => Number(t.wh_per_km))) * 1.1;
    const barSlot = (W - px * 2) / Math.max(valid.length, 1);
    const barW = Math.min(44, Math.max(12, barSlot * 0.62));
    const base = H - pb;
    const css = getComputedStyle(document.documentElement);
    const grid = css.getPropertyValue("--chart-grid").trim() || "rgba(255,255,255,0.08)";
    const lbl = css.getPropertyValue("--chart-label").trim() || "#7c8aa3";
    const refY = pt + (1 - 150 / maxVal) * (base - pt);

    const bars = valid.map((t, i) => {
      const val = Number(t.wh_per_km);
      const h = Math.max(4, (val / maxVal) * (base - pt));
      const x = px + i * barSlot + (barSlot - barW) / 2;
      const y = base - h;
      const fill = val <= 145 ? "#34d399" : val <= 165 ? "#38bdf8" : "#fbbf24";
      const d = new Date(t.start_time * 1000).toLocaleDateString([], { day: "numeric", month: "short" });
      return `
        <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="6" fill="${fill}" opacity="0.9"/>
        <text x="${(x + barW / 2).toFixed(1)}" y="${(y - 4).toFixed(1)}" text-anchor="middle" fill="${lbl}" font-size="9.5">${Math.round(val)}</text>
        <text x="${(x + barW / 2).toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="${lbl}" font-size="9">${d}</text>
      `;
    }).join("");

    host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
      <line x1="${px}" y1="${base}" x2="${W - px}" y2="${base}" stroke="${grid}"/>
      <line x1="${px}" y1="${refY.toFixed(1)}" x2="${W - px}" y2="${refY.toFixed(1)}" stroke="#34d399" stroke-dasharray="4 4" opacity="0.55"/>
      <text x="${W - px}" y="${(refY - 4).toFixed(1)}" text-anchor="end" fill="#34d399" font-size="9">Target 150 Wh/km</text>
      ${bars}
    </svg>`;
  }

  function renderTrips(data) {
    cachedTrips = data.trips || [];
    const s = data.summary || {};
    const lc = data.live_counters || {};

    $("sum-trips-dist").innerHTML = `${fmt(s.total_distance_km, 1)} <small>km</small>`;
    $("sum-trips-count").textContent = `${s.trip_count || 0} drive${s.trip_count === 1 ? "" : "s"} • ${Math.round(s.total_duration_min || 0)} min`;
    $("sum-trips-eff").innerHTML = s.avg_wh_per_km !== null ? `${fmt(s.avg_wh_per_km, 0)} <small>Wh/km</small>` : `-- <small>Wh/km</small>`;
    $("sum-trips-kmkwh").textContent = s.avg_km_per_kwh !== null ? `${fmt(s.avg_km_per_kwh, 2)} km/kWh` : "-- km/kWh";
    $("sum-trips-eco").innerHTML = s.avg_eco_score !== null ? `${s.avg_eco_score} <small>/ 100</small>` : `-- <small>/ 100</small>`;
    $("sum-trips-energy").textContent = `${fmt(s.total_energy_kwh, 1)} kWh used`;
    $("sum-trips-saved").textContent = fmtInr(s.total_petrol_saved_inr);
    $("sum-trips-cost").textContent = `EV cost ${fmtInr(s.total_cost_inr)} @ ₹${fmt(data.tariff_inr_per_kwh, 1)}/kWh`;

    $("lc-slc-dist").innerHTML = lc.distance_since_last_charge_km !== null ? `${fmt(lc.distance_since_last_charge_km, 1)} <small>km</small>` : `-- <small>km</small>`;
    $("lc-slc-kwh").innerHTML = lc.power_usage_since_last_charge_kwh !== null ? `${fmt(lc.power_usage_since_last_charge_kwh, 1)} <small>kWh</small>` : `-- <small>kWh</small>`;
    $("lc-slc-eff").innerHTML = lc.since_last_charge_wh_per_km !== null ? `${fmt(lc.since_last_charge_wh_per_km, 0)} <small>Wh/km</small>` : `-- <small>Wh/km</small>`;
    $("lc-day-dist").innerHTML = lc.mileage_of_day_km !== null ? `${fmt(lc.mileage_of_day_km, 1)} <small>km</small>` : `-- <small>km</small>`;

    // Active trip banner
    const activeBanner = $("active-trip-banner");
    if (data.active_trip) {
      activeBanner.classList.remove("hidden");
      $("active-trip-dist").textContent = `${fmt(data.active_trip.distance_km, 1)} km`;
      $("active-trip-meta").textContent = `Started ${fmtDateShort(data.active_trip.start_time)} • SoC ${fmt(data.active_trip.start_soc, 0)}% → ${fmt(data.active_trip.end_soc, 0)}%`;
    } else {
      activeBanner.classList.add("hidden");
    }

    $("trips-list-count").textContent = String(cachedTrips.length);
    $("trips-persist-note").classList.toggle("hidden", Boolean(data.is_demo));
    drawTripEffChart(cachedTrips);

    const host = $("trips-list");
    if (cachedTrips.length === 0) {
      host.innerHTML = `<div class="empty-trips">
        <strong>No completed trips recorded yet</strong>
        <p>MG India's cloud API does not expose historical trip logs, so this dashboard automatically records &amp; analyzes every new drive as you go (tracking odometer, SoC, speed &amp; GPS).</p>
      </div>`;
      return;
    }

    host.innerHTML = cachedTrips.map((t) => {
      const title = t.title || `Drive • ${fmt(t.distance_km, 1)} km`;
      const tone = ecoTone(t.eco_score);
      const ecoTxt = t.eco_score !== null ? t.eco_score : "—";
      const socStr = t.soc_used_pct !== null ? `-${fmt(t.soc_used_pct, 1)}% SoC` : "SoC —";
      const effStr = t.wh_per_km !== null ? `${fmt(t.wh_per_km, 0)} Wh/km` : "—";
      return `<button type="button" class="trip-row-card" data-trip-id="${t.id}">
        <div class="eco-ring-chip ${tone}"><strong>${ecoTxt}</strong><span>Eco</span></div>
        <div class="trip-main">
          <div class="trip-title">${escapeHtml(title)}</div>
          <div class="trip-sub">${fmtDateShort(t.start_time)}${t.duration_min ? ` • ${Math.round(t.duration_min)} min` : ""}</div>
          <div class="trip-chips">
            <span class="t-chip">${socStr}</span>
            <span class="t-chip good">${effStr}</span>
            ${t.cost_inr !== null ? `<span class="t-chip">${fmtInr(t.cost_inr)}</span>` : ""}
            ${t.climate_used ? `<span class="t-chip">AC</span>` : ""}
          </div>
        </div>
        <div class="trip-right">
          <strong>${fmt(t.distance_km, 1)} km</strong>
          <span>${t.avg_speed_kmh ? `${fmt(t.avg_speed_kmh, 0)} km/h avg` : "View stats"}</span>
        </div>
      </button>`;
    }).join("");

    host.querySelectorAll(".trip-row-card").forEach((btn) => {
      btn.addEventListener("click", () => openTripModal(Number(btn.dataset.tripId)));
    });
  }

  function openTripModal(tripId) {
    const t = cachedTrips.find((x) => x.id === tripId);
    if (!t) return;
    selectedTripId = tripId;
    $("trip-modal-title").textContent = t.title || `Drive #${t.id}`;
    $("trip-modal-time").textContent = `${fmtDateShort(t.start_time)}${t.end_time ? ` → ${fmtTime(t.end_time)}` : ""}`;
    $("trip-modal-eco").textContent = t.eco_score !== null ? String(t.eco_score) : "—";
    $("trip-modal-dist").textContent = `${fmt(t.distance_km, 1)} km`;
    $("trip-modal-dur").textContent = t.duration_min !== null ? `${Math.round(t.duration_min)} min` : "—";
    $("trip-modal-eff").textContent = t.wh_per_km !== null ? `${fmt(t.wh_per_km, 0)} Wh/km` : "—";
    $("trip-modal-odo").textContent = t.start_odometer_km !== null && t.end_odometer_km !== null
      ? `${fmt(t.start_odometer_km, 1)} → ${fmt(t.end_odometer_km, 1)} km` : "—";
    $("trip-modal-soc").textContent = t.start_soc !== null && t.end_soc !== null
      ? `${fmt(t.start_soc, 1)}% → ${fmt(t.end_soc, 1)}%` : "—";
    $("trip-modal-kwh").textContent = t.energy_used_kwh !== null ? `${fmt(t.energy_used_kwh, 2)} kWh` : "—";
    $("trip-modal-kmkwh").textContent = t.km_per_kwh !== null ? `${fmt(t.km_per_kwh, 2)} km/kWh` : "—";
    $("trip-modal-speed").textContent = `${t.avg_speed_kmh ? fmt(t.avg_speed_kmh, 0) : "--"} / ${t.max_speed_kmh ? fmt(t.max_speed_kmh, 0) : "--"} km/h`;
    $("trip-modal-cost").textContent = t.cost_inr !== null ? fmtInr(t.cost_inr) : "—";
    $("trip-modal-saved").textContent = t.petrol_saved_inr !== null ? `${fmtInr(t.petrol_saved_inr)} saved` : "—";
    $("trip-modal-temp").textContent = `${t.avg_interior_temp !== null ? fmt(t.avg_interior_temp, 1) : "--"} / ${t.avg_exterior_temp !== null ? fmt(t.avg_exterior_temp, 1) : "--"} °C`;
    $("trip-modal-ac").textContent = t.climate_used ? "Used" : "Off";

    const link = $("trip-route-link");
    if (t.start_lat !== null && t.start_lon !== null && t.end_lat !== null && t.end_lon !== null) {
      link.href = `https://www.google.com/maps/dir/?api=1&origin=${t.start_lat},${t.start_lon}&destination=${t.end_lat},${t.end_lon}`;
      link.classList.remove("disabled");
    } else {
      link.classList.add("disabled");
    }
    $("trip-overlay").classList.remove("hidden");
  }

  async function loadTrips() {
    lastTripsFetch = Date.now();
    try {
      const res = await apiFetch(`/api/trips?days=${tripsDays}`);
      if (!res.ok) return;
      renderTrips(await res.json());
    } catch (err) {
      if (err.message !== "Unauthorized") console.warn("Trips load failed:", err);
    }
  }

  /* ---------------- #3: Range Confidence & Trip Checker ---------------- */
  function getEffectiveWhPerKm() {
    if (rcMode !== "auto") return Number(rcMode);
    if (cachedCharges && cachedCharges.actual_wh_per_km) return Number(cachedCharges.actual_wh_per_km);
    return 145;
  }

  function updateRangeConfidence() {
    const t = currentState ? currentState.telemetry : null;
    const c = t ? t.charge : null;
    const capKwh = c && c.total_battery_capacity_kwh ? Number(c.total_battery_capacity_kwh) : 50.3;
    const soc = t && t.soc !== null && t.soc !== undefined ? Number(t.soc) : null;
    const usableKwh = c && c.battery_energy_kwh !== null && c.battery_energy_kwh !== undefined
      ? Number(c.battery_energy_kwh)
      : (soc !== null ? (soc / 100) * capKwh : null);
    const whPerKm = getEffectiveWhPerKm();
    const tariff = cachedCharges ? Number(cachedCharges.tariff_inr_per_kwh || 8) : 8;

    $("rc-mg-range").innerHTML = t && t.range_km !== null ? `${fmt(t.range_km, 0)} <small>km</small>` : `-- <small>km</small>`;
    const realRange = usableKwh !== null && whPerKm > 0 ? (usableKwh * 1000) / whPerKm : null;
    $("rc-real-range").innerHTML = realRange !== null ? `${fmt(realRange, 0)} <small>km</small>` : `-- <small>km</small>`;
    $("rc-basis-wh").innerHTML = `${fmt(whPerKm, 0)} <small>Wh/km</small>`;

    const rawDist = Math.max(0, Number($("rc-trip-km").value || 0));
    const totalDist = rcRoundTrip ? rawDist * 2 : rawDist;
    const needKwh = (totalDist * whPerKm) / 1000;
    const costInr = needKwh * tariff;
    const box = $("rc-result-box");
    $("rc-result-kwh").textContent = `${fmt(needKwh, 1)} kWh`;
    $("rc-result-cost").textContent = fmtInr(costInr);

    if (soc === null || usableKwh === null || totalDist <= 0) {
      box.className = "rc-result";
      $("rc-result-title").textContent = "Enter a distance to check feasibility";
      $("rc-result-sub").textContent = "Uses your live battery energy & selected efficiency";
      return;
    }

    const remainingKwh = usableKwh - needKwh;
    const arrivalSoc = (remainingKwh / capKwh) * 100;
    const label = rcRoundTrip ? `${rawDist} km round trip (${totalDist} km)` : `${totalDist} km one way`;

    if (arrivalSoc >= 20) {
      box.className = "rc-result";
      $("rc-result-title").textContent = `Comfortably reachable • Arrive ~${fmt(arrivalSoc, 0)}%`;
      $("rc-result-sub").textContent = `${label} • ${fmt(remainingKwh, 1)} kWh reserve`;
    } else if (arrivalSoc >= 5) {
      box.className = "rc-result warn";
      $("rc-result-title").textContent = `Tight margin • Arrive ~${fmt(arrivalSoc, 0)}%`;
      $("rc-result-sub").textContent = `${label} • consider a short top-up`;
    } else {
      const shortKm = Math.max(1, ((needKwh - usableKwh) * 1000) / whPerKm);
      box.className = "rc-result low";
      $("rc-result-title").textContent = `Charge needed • Short by ~${fmt(shortKm, 0)} km`;
      $("rc-result-sub").textContent = `${label} • top up at least ${fmt(needKwh - usableKwh + 4, 1)} kWh`;
    }
  }

  /* ---------------- #2: Charge Sessions & Cost Log ---------------- */
  function renderCharges(data) {
    cachedCharges = data;
    const s = data.summary || {};
    const sessions = data.sessions || [];

    $("sum-chg-kwh").innerHTML = `${fmt(s.total_energy_kwh, 1)} <small>kWh</small>`;
    $("sum-chg-count").textContent = `${s.session_count || 0} session${s.session_count === 1 ? "" : "s"}`;
    $("sum-chg-cost").textContent = fmtInr(s.total_cost_inr);
    $("sum-chg-tariff").textContent = `@ ₹${fmt(data.tariff_inr_per_kwh, 1)} / kWh`;
    $("sum-chg-pwr").innerHTML = s.avg_power_kw !== null ? `${fmt(s.avg_power_kw, 1)} <small>kW</small>` : `-- <small>kW</small>`;
    $("sum-chg-dur").textContent = `${Math.round(s.total_duration_min || 0)} min total`;
    $("sum-chg-saved").textContent = fmtInr(s.month_net_savings_inr);
    $("sum-chg-petrol").textContent = `vs ${fmtInr(s.month_petrol_equiv_inr)} petrol`;

    const act = $("active-charge-banner");
    if (data.active_session) {
      act.classList.remove("hidden");
      $("active-charge-kwh").textContent = `+${fmt(data.active_session.energy_added_kwh, 1)} kWh`;
      $("active-charge-meta").textContent = `Started ${fmtDateShort(data.active_session.start_time)} • ${fmt(data.active_session.start_soc, 0)}% → ${fmt(data.active_session.end_soc, 0)}%`;
    } else {
      act.classList.add("hidden");
    }

    $("charges-list-count").textContent = String(sessions.length);
    const host = $("charges-list");
    if (sessions.length === 0) {
      host.innerHTML = `<div class="empty-trips">
        <strong>No charging sessions recorded yet</strong>
        <p>Every time your MG ZS EV starts and finishes charging, this log will automatically capture kWh added, avg/peak kW, duration, charger name, and estimated ₹ cost.</p>
      </div>`;
    } else {
      host.innerHTML = sessions.map((c) => {
        const isDc = c.charging_type === 2 || (c.peak_power_kw && c.peak_power_kw >= 15);
        return `<div class="charge-row-card">
          <div class="chg-type-badge ${isDc ? "dc" : ""}">
            <span>${isDc ? "DC" : "AC"}</span>
            <small>${c.peak_power_kw ? `${fmt(c.peak_power_kw, 0)}kW` : "CHG"}</small>
          </div>
          <div class="trip-main">
            <div class="trip-title">${escapeHtml(c.charger_name || (isDc ? "DC Fast Charger" : "AC Charger"))}</div>
            <div class="trip-sub">${fmtDateShort(c.start_time)}${c.duration_min ? ` • ${Math.round(c.duration_min)} min` : ""}</div>
            <div class="trip-chips">
              <span class="t-chip good">${fmt(c.start_soc, 0)}% → ${fmt(c.end_soc, 0)}%</span>
              <span class="t-chip">+${fmt(c.energy_added_kwh, 1)} kWh</span>
              ${c.avg_power_kw ? `<span class="t-chip">${fmt(c.avg_power_kw, 1)} kW avg</span>` : ""}
            </div>
          </div>
          <div class="trip-right">
            <strong>${fmtInr(c.cost_inr)}</strong>
            <button type="button" class="chg-del-btn" data-charge-id="${c.id}">Delete</button>
          </div>
        </div>`;
      }).join("");

      host.querySelectorAll(".chg-del-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const res = await apiFetch(`/api/charges/${btn.dataset.chargeId}`, { method: "DELETE" });
          if (res.ok) { showToast("Charge session deleted"); await loadCharges(); }
        });
      });
    }

    updateRangeConfidence();
  }

  async function loadCharges() {
    lastChargesFetch = Date.now();
    try {
      const res = await apiFetch(`/api/charges?days=${chargesDays}`);
      if (!res.ok) return;
      renderCharges(await res.json());
    } catch (err) {
      if (err.message !== "Unauthorized") console.warn("Charges load failed:", err);
    }
  }

  async function bootstrap() {
    try {
      const auth = await (await fetch("/api/auth/status", { credentials: "same-origin" })).json();
      if (auth.auth_enabled && !auth.authenticated) { showAuthOverlay(); return; }
      hideAuthOverlay();
      const res = await apiFetch("/api/state");
      if (res.ok) renderState(await res.json());
      await Promise.all([loadHistory(), loadTrips(), loadCharges()]);
      connectStream();
    } catch (err) {
      showToast("Unable to connect to dashboard.", true);
    }
  }

  // Events
  $("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/auth/login", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: $("auth-token-input").value.trim() }),
    });
    if (!res.ok) {
      $("auth-error").textContent = "Invalid passcode.";
      $("auth-error").classList.remove("hidden");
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
      const res = await apiFetch("/api/demo/scenario", {
        method: "POST",
        body: JSON.stringify({ scenario: btn.dataset.scenario }),
      });
      if (res.ok) { renderState(await res.json()); showToast(`Scenario: ${btn.dataset.scenario}`); }
    });
  });

  document.querySelectorAll(".control-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      pendingAction = btn.dataset.action;
      $("confirm-title").textContent = "Confirm Command";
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
      if (err.message !== "Unauthorized") showToast("Command failed.", true);
    }
  });

  document.querySelectorAll(".range-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      historyHours = Number(btn.dataset.hours);
      document.querySelectorAll(".range-btn").forEach((b) => b.classList.toggle("active", b === btn));
      loadHistory();
    });
  });

  $("toggle-map-btn").addEventListener("click", () => {
    mapLoaded = true;
    const gps = currentState && currentState.telemetry ? currentState.telemetry.gps : null;
    if (gps && gps.latitude !== null && gps.longitude !== null) {
      loadMapFrame(gps.latitude, gps.longitude);
    } else {
      showToast("GPS coordinates unavailable yet.", true);
    }
  });

  document.querySelectorAll(".trips-range-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      tripsDays = Number(btn.dataset.days);
      document.querySelectorAll(".trips-range-btn").forEach((b) => b.classList.toggle("active", b === btn));
      $("trips-export-btn").href = `/api/trips/export.csv?days=${tripsDays}`;
      loadTrips();
    });
  });

  $("trip-modal-close").addEventListener("click", () => $("trip-overlay").classList.add("hidden"));
  $("trip-overlay").addEventListener("click", (e) => {
    if (e.target.id === "trip-overlay") $("trip-overlay").classList.add("hidden");
  });
  $("trip-delete-btn").addEventListener("click", async () => {
    if (selectedTripId === null) return;
    try {
      const res = await apiFetch(`/api/trips/${selectedTripId}`, { method: "DELETE" });
      if (res.ok) {
        $("trip-overlay").classList.add("hidden");
        selectedTripId = null;
        showToast("Trip deleted");
        await loadTrips();
      }
    } catch (err) {
      if (err.message !== "Unauthorized") showToast("Failed to delete trip.", true);
    }
  });

  // Range Confidence listeners
  document.querySelectorAll(".rc-mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      rcMode = btn.dataset.wh;
      document.querySelectorAll(".rc-mode-btn").forEach((b) => b.classList.toggle("active", b === btn));
      $("rc-mode-chip").textContent = btn.dataset.label;
      updateRangeConfidence();
    });
  });
  $("rc-trip-km").addEventListener("input", updateRangeConfidence);
  $("rc-roundtrip-btn").addEventListener("click", () => {
    rcRoundTrip = !rcRoundTrip;
    $("rc-roundtrip-btn").setAttribute("aria-pressed", String(rcRoundTrip));
    updateRangeConfidence();
  });
  document.querySelectorAll(".rc-preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("rc-trip-km").value = btn.dataset.km;
      updateRangeConfidence();
    });
  });

  // Charge sessions timeframe
  document.querySelectorAll(".charges-range-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      chargesDays = Number(btn.dataset.days);
      document.querySelectorAll(".charges-range-btn").forEach((b) => b.classList.toggle("active", b === btn));
      $("charges-export-btn").href = `/api/charges/export.csv?days=${chargesDays}`;
      loadCharges();
    });
  });

  initTheme();
  initNavigation();
  initTurntable();
  bootstrap();
})();
