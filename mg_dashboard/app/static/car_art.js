/* ==========================================================================
   Geometric / Faceted 4-Angle MG ZS EV Artwork Generator
   Renders razor-sharp low-poly geometric SVG SUV silhouettes for FL / FR / RL / RR
   that dynamically recolor to match the user's selected theme & lock/charge state.
   ========================================================================== */
window.MgGeoCar = (function () {
  "use strict";

  const PRESET_COLORS = {
    accent: { label: "Match Theme", primary: null, shade: null, glow: null },
    cyan: { label: "Electric Cyan", primary: "#38bdf8", shade: "#0369a1", highlight: "#bae6fd" },
    crimson: { label: "Glaze Red", primary: "#f43f5e", shade: "#9f1239", highlight: "#fecdd3" },
    emerald: { label: "EV Emerald", primary: "#10b981", shade: "#047857", highlight: "#a7f3d0" },
    indigo: { label: "Cosmic Indigo", primary: "#6366f1", shade: "#3730a3", highlight: "#c7d2fe" },
    amber: { label: "Solar Amber", primary: "#f59e0b", shade: "#b45309", highlight: "#fde68a" },
    graphite: { label: "Graphite", primary: "#94a3b8", shade: "#334155", highlight: "#e2e8f0" },
  };

  function adjustHex(hex, factor) {
    const clean = (hex || "#38bdf8").replace("#", "");
    if (clean.length !== 6) return hex;
    const r = Math.min(255, Math.max(0, Math.round(parseInt(clean.slice(0, 2), 16) * factor)));
    const g = Math.min(255, Math.max(0, Math.round(parseInt(clean.slice(2, 4), 16) * factor)));
    const b = Math.min(255, Math.max(0, Math.round(parseInt(clean.slice(4, 6), 16) * factor)));
    return `rgb(${r},${g},${b})`;
  }

  function resolvePalette(carColorKey, themeAccent) {
    const base = carColorKey && carColorKey !== "accent" && PRESET_COLORS[carColorKey]
      ? PRESET_COLORS[carColorKey].primary
      : (themeAccent || "#38bdf8");
    const preset = carColorKey && PRESET_COLORS[carColorKey];
    return {
      main: base,
      light: (preset && preset.highlight) || adjustHex(base, 1.32),
      mid: adjustHex(base, 0.92),
      dark: (preset && preset.shade) || adjustHex(base, 0.58),
      deep: adjustHex(base, 0.36),
    };
  }

  function wheelSvg(cx, cy, rx, ry, active, alertTone) {
    const ringColor = alertTone === "low" ? "#fb7185" : alertTone === "warn" ? "#fbbf24" : "#34d399";
    const glow = active
      ? `<ellipse cx="${cx}" cy="${cy}" rx="${rx + 14}" ry="${ry + 14}" fill="none" stroke="${ringColor}" stroke-width="2" stroke-dasharray="6 4" opacity="0.95" class="geo-wheel-focus"/>
         <ellipse cx="${cx}" cy="${cy}" rx="${rx + 8}" ry="${ry + 8}" fill="${ringColor}" opacity="0.14"/>`
      : "";
    return `${glow}
      <ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="#0f172a" stroke="var(--geo-wire)" stroke-width="1.4"/>
      <ellipse cx="${cx}" cy="${cy}" rx="${rx * 0.66}" ry="${ry * 0.66}" fill="#1e293b" stroke="${active ? ringColor : "#64748b"}" stroke-width="1.8"/>
      <polygon points="${cx},${cy - ry * 0.52} ${cx + rx * 0.44},${cy - ry * 0.16} ${cx + rx * 0.28},${cy + ry * 0.46} ${cx - rx * 0.28},${cy + ry * 0.46} ${cx - rx * 0.44},${cy - ry * 0.16}" fill="none" stroke="#94a3b8" stroke-width="1.4" opacity="0.85"/>
      <ellipse cx="${cx}" cy="${cy}" rx="${rx * 0.18}" ry="${ry * 0.18}" fill="${active ? ringColor : "#cbd5e1"}"/>`;
  }

  function front3Quarter(angleKey, p, opts) {
    // Base artwork faces LEFT (showing car's LEFT side -> FL wheel closest).
    // Mirror horizontally for FR so car's RIGHT side / FR wheel is closest!
    const flip = angleKey === "fr" ? `transform="translate(760,0) scale(-1,1)"` : "";
    const activeFront = angleKey === "fl" || angleKey === "fr";
    const lightOn = Boolean(opts.lightsOn);
    const charging = Boolean(opts.isCharging);
    const headBeam = lightOn
      ? `<polygon points="96,178 12,150 12,216 96,196" fill="url(#beamGrad-${angleKey})" opacity="0.62"/>`
      : "";
    const chargePulse = charging
      ? `<line x1="158" y1="202" x2="108" y2="208" stroke="#38bdf8" stroke-width="3" stroke-dasharray="6 5" class="geo-energy-line"/>
         <circle cx="152" cy="198" r="10" fill="none" stroke="#38bdf8" stroke-width="2" opacity="0.85" class="geo-wheel-focus"/>`
      : "";
    const lampFill = lightOn ? "#fef08a" : "#bae6fd";

    return `<svg viewBox="0 0 760 360" class="geo-car-svg" role="img" aria-label="Geometric MG ZS EV ${angleKey.toUpperCase()} view">
      <defs>
        <linearGradient id="beamGrad-${angleKey}" x1="100%" y1="50%" x2="0%" y2="50%">
          <stop offset="0%" stop-color="#fef08a" stop-opacity="0.7"/>
          <stop offset="100%" stop-color="#fef08a" stop-opacity="0"/>
        </linearGradient>
        <linearGradient id="glassGrad-${angleKey}" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#0f172a" stop-opacity="0.96"/>
          <stop offset="55%" stop-color="#1e293b" stop-opacity="0.9"/>
          <stop offset="100%" stop-color="${p.dark}" stop-opacity="0.85"/>
        </linearGradient>
      </defs>

      <!-- Subtle geometric floor plane & reflection -->
      <polygon points="90,295 670,295 735,342 25,342" fill="var(--geo-floor)" stroke="var(--geo-floor-line)" stroke-width="1"/>
      <ellipse cx="380" cy="296" rx="268" ry="20" fill="var(--geo-shadow)"/>

      <g ${flip}>
        ${headBeam}
        <!-- Far front wheel -->
        <ellipse cx="146" cy="264" rx="28" ry="34" fill="#090d16" opacity="0.78"/>

        <!-- Lower black cladding / rocker -->
        <polygon points="88,244 268,268 574,264 662,236 654,256 572,282 268,286 92,262" fill="#0f172a" opacity="0.92"/>

        <!-- Front bumper geometric facets -->
        <polygon points="90,196 156,178 232,190 250,264 92,244" fill="${p.dark}"/>
        <polygon points="90,196 156,178 148,224 88,222" fill="${p.deep}"/>
        <!-- Closed EV honeycomb grille facet -->
        <polygon points="96,192 162,182 158,214 96,216" fill="${p.mid}" stroke="${p.light}" stroke-width="1.2" opacity="0.92"/>
        <polygon points="104,224 176,220 182,248 96,242" fill="#0b1120"/>

        <!-- Bonnet / Hood low-poly planes -->
        <polygon points="156,178 274,142 368,144 232,190" fill="${p.light}"/>
        <polygon points="156,178 232,190 162,182" fill="${p.main}"/>
        <polygon points="96,178 156,178 274,142 204,144" fill="${p.main}"/>

        <!-- Roof & Pillars (MG ZS EV SUV stance) -->
        <polygon points="274,142 338,84 534,84 584,126 520,136 338,142" fill="${p.light}"/>
        <polygon points="338,84 534,84 520,96 356,96" fill="${p.main}" opacity="0.72"/>
        <!-- Roof rails -->
        <path d="M352,82 L528,82 L542,90" fill="none" stroke="#94a3b8" stroke-width="4" stroke-linecap="round"/>

        <!-- Side Greenhouse Windows (geometric split) -->
        <polygon points="312,138 358,96 446,96 446,142" fill="url(#glassGrad-${angleKey})" stroke="var(--geo-wire)" stroke-width="1.3"/>
        <polygon points="452,96 526,96 576,128 576,140 452,142" fill="url(#glassGrad-${angleKey})" stroke="var(--geo-wire)" stroke-width="1.3"/>
        <!-- Windshield -->
        <polygon points="204,144 274,142 338,84 312,138" fill="url(#glassGrad-${angleKey})" stroke="var(--geo-wire)" stroke-width="1.2"/>

        <!-- Side Body Facets (front fender -> doors -> rear quarter) -->
        <polygon points="232,190 368,144 452,142 448,208 250,214" fill="${p.main}"/>
        <polygon points="452,142 576,140 656,158 648,202 448,208" fill="${p.mid}"/>
        <polygon points="250,214 448,208 446,262 268,266" fill="${p.dark}"/>
        <polygon points="448,208 648,202 662,236 574,264 446,262" fill="${p.deep}"/>

        <!-- Crisp Geometric Character Lines -->
        <polyline points="232,190 448,180 652,172" fill="none" stroke="${p.light}" stroke-width="1.6" opacity="0.72"/>
        <line x1="448" y1="96" x2="446" y2="262" stroke="var(--geo-wire)" stroke-width="1.3" opacity="0.65"/>
        <line x1="336" y1="142" x2="334" y2="264" stroke="var(--geo-wire)" stroke-width="1.2" opacity="0.48"/>

        <!-- Side Mirror facet -->
        <polygon points="316,146 350,140 356,154 322,158" fill="${p.light}" stroke="var(--geo-wire)" stroke-width="1"/>
        <!-- Rear taillight hint -->
        <polygon points="632,148 662,158 656,174 628,166" fill="#fb7185" opacity="0.9"/>
        <!-- Sharp LED Headlight -->
        <polygon points="158,176 238,168 230,184 156,188" fill="${lampFill}"/>
        <polygon points="94,178 122,174 118,186 92,188" fill="${lampFill}" opacity="0.88"/>

        <!-- MG Hex Badge on grille -->
        <polygon points="130,192 140,198 140,208 130,214 120,208 120,198" fill="#0f172a" stroke="${p.light}" stroke-width="1.4"/>
        ${chargePulse}

        <!-- Foreground Wheels -->
        ${wheelSvg(312, 266, 44, 52, activeFront, opts.activeAlert)}
        ${wheelSvg(594, 252, 34, 42, false, "")}
      </g>
    </svg>`;
  }

  function rear3Quarter(angleKey, p, opts) {
    // Base artwork shows car's REAR + LEFT side (RL wheel closest).
    // Mirror horizontally for RR so car's RIGHT side / RR wheel is closest!
    const flip = angleKey === "rr" ? `transform="translate(760,0) scale(-1,1)"` : "";
    const activeRear = angleKey === "rl" || angleKey === "rr";
    const brakeGlow = opts.lightsOn
      ? `<ellipse cx="634" cy="184" rx="28" ry="14" fill="#f43f5e" opacity="0.45"/>`
      : "";

    return `<svg viewBox="0 0 760 360" class="geo-car-svg" role="img" aria-label="Geometric MG ZS EV ${angleKey.toUpperCase()} view">
      <!-- Subtle geometric floor plane & reflection -->
      <polygon points="90,295 670,295 735,342 25,342" fill="var(--geo-floor)" stroke="var(--geo-floor-line)" stroke-width="1"/>
      <ellipse cx="380" cy="296" rx="268" ry="20" fill="var(--geo-shadow)"/>

      <g ${flip}>
        <!-- Far rear wheel -->
        <ellipse cx="614" cy="264" rx="30" ry="34" fill="#090d16" opacity="0.78"/>

        <!-- Lower rear diffuser & rocker cladding -->
        <polygon points="104,234 198,266 512,268 672,248 664,266 512,286 196,284 106,252" fill="#0f172a" opacity="0.95"/>

        <!-- Roof & Spoiler -->
        <polygon points="184,126 234,84 442,84 522,126 426,138 228,136" fill="${p.light}"/>
        <path d="M222,82 L434,82 L450,90" fill="none" stroke="#94a3b8" stroke-width="4" stroke-linecap="round"/>

        <!-- Side Greenhouse Windows -->
        <polygon points="184,128 242,96 318,96 318,142 184,140" fill="#0f172a" stroke="var(--geo-wire)" stroke-width="1.3"/>
        <polygon points="324,96 422,96 472,140 324,142" fill="#0f172a" stroke="var(--geo-wire)" stroke-width="1.3"/>
        <!-- Rear Windshield -->
        <polygon points="522,126 472,96 604,104 654,154 548,152" fill="#111827" stroke="var(--geo-wire)" stroke-width="1.3"/>

        <!-- Side Body Facets (front fender -> doors -> rear quarter) -->
        <polygon points="106,158 184,140 324,142 324,206 112,202" fill="${p.mid}"/>
        <polygon points="324,142 528,144 548,208 324,206" fill="${p.main}"/>
        <polygon points="112,202 324,206 322,262 198,266 104,234" fill="${p.deep}"/>
        <polygon points="324,206 548,208 512,268 322,262" fill="${p.dark}"/>

        <!-- Rear Tailgate Low-Poly Facets -->
        <polygon points="548,152 654,154 670,214 548,208" fill="${p.main}"/>
        <polygon points="548,208 670,214 672,248 512,268" fill="${p.dark}"/>
        <polygon points="576,222 650,224 648,242 574,240" fill="#0f172a" opacity="0.65"/>

        <!-- Crisp Geometric Character Lines -->
        <polyline points="112,172 324,180 546,190" fill="none" stroke="${p.light}" stroke-width="1.6" opacity="0.72"/>
        <line x1="324" y1="96" x2="322" y2="262" stroke="var(--geo-wire)" stroke-width="1.3" opacity="0.6"/>

        <!-- LED Taillights -->
        ${brakeGlow}
        <polygon points="528,158 588,164 584,182 522,176" fill="#f43f5e"/>
        <polygon points="622,166 662,168 660,184 620,182" fill="#f43f5e"/>
        <!-- MG Hex Badge on tailgate -->
        <polygon points="602,178 612,184 612,194 602,200 592,194 592,184" fill="#0f172a" stroke="${p.light}" stroke-width="1.4"/>

        <!-- Side Mirror hint -->
        <polygon points="444,142 478,144 472,158 438,154" fill="${p.light}"/>

        <!-- Foreground Wheels -->
        ${wheelSvg(172, 252, 34, 42, false, "")}
        ${wheelSvg(452, 266, 44, 52, activeRear, opts.activeAlert)}
      </g>
    </svg>`;
  }

  function renderAngle(angleKey, options) {
    const opts = options || {};
    const palette = resolvePalette(opts.carColor, opts.accentColor);
    if (angleKey === "fl" || angleKey === "fr") {
      return front3Quarter(angleKey, palette, opts);
    }
    return rear3Quarter(angleKey, palette, opts);
  }

  return { renderAngle, PRESET_COLORS };
})();
