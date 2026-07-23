const menuView = document.getElementById("menu-view");
const consoleView = document.getElementById("console-view");
const grid = document.getElementById("scenario-grid");

let scenarios = [];
let current = null;
let currentState = null;

let pollTimer = null;
let rafHandle = null;
let lastEffectId = null;

// continuous local animation values (advance every frame regardless of poll cadence)
const anim = {
  rotorAngle: 0,
  groundScroll: 0,
  bankAngle: 0,      // current visual bank, eases toward target
  lastHeading: 0,
  lastFrameTime: null,
};

async function loadScenarios() {
  const res = await fetch("/api/scenarios");
  scenarios = await res.json();
  renderGrid();
}

async function pollVulnerabilities() {
  try {
    const v = await (await fetch("/api/vulnerabilities")).json();
    document.getElementById("vuln-count").textContent = `${v.count}/${v.total}`;
  } catch (e) { /* ignore transient network hiccups */ }
}
setInterval(pollVulnerabilities, 3000);
pollVulnerabilities();

function renderGrid() {
  grid.innerHTML = "";
  scenarios.forEach((s) => {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      <div class="card-top">
        <span class="card-cat">${s.category_label.toUpperCase()}</span>
        <span class="diff-badge ${s.difficulty}">${s.difficulty}</span>
      </div>
      <div class="card-title">${s.title}</div>
      <div class="card-desc">${s.objective}</div>
    `;
    card.addEventListener("click", () => openScenario(s.id));
    grid.appendChild(card);
  });
}

async function openScenario(id) {
  current = scenarios.find((s) => s.id === id);
  const res = await fetch(`/api/state/${id}`);
  currentState = await res.json();
  lastEffectId = currentState.last_effect ? currentState.last_effect.id : null;

  document.getElementById("cv-title").textContent = current.title;
  document.getElementById("cv-badge").textContent = `${current.category_label} \u00b7 ${current.difficulty}`;
  document.getElementById("cv-briefing").textContent = current.briefing;
  document.getElementById("cv-objective").textContent = current.objective;

  document.getElementById("term-output").innerHTML = "";
  document.getElementById("hint-box").classList.add("hidden");
  document.getElementById("success-overlay").classList.add("hidden");
  hideAllFx();
  appendTerm(`Loaded scenario: ${current.title}. Type 'help' to see available commands.`, "info");

  menuView.classList.add("hidden");
  consoleView.classList.remove("hidden");

  anim.lastHeading = currentState.heading || 0;
  anim.bankAngle = 0;
  anim.lastFrameTime = null;

  renderState();
  startPolling();
  startAnimationLoop();
  document.getElementById("term-input").focus();
}

function backToMenu() {
  stopPolling();
  stopAnimationLoop();
  consoleView.classList.add("hidden");
  menuView.classList.remove("hidden");
  current = null;
  currentState = null;
}

document.getElementById("back-btn").addEventListener("click", backToMenu);
document.getElementById("success-next").addEventListener("click", () => {
  document.getElementById("success-overlay").classList.add("hidden");
  backToMenu();
});
document.getElementById("success-replay").addEventListener("click", async () => {
  document.getElementById("success-overlay").classList.add("hidden");
  await resetScenario();
});

document.getElementById("reset-btn").addEventListener("click", resetScenario);

async function resetScenario() {
  const res = await fetch(`/api/reset/${current.id}`, { method: "POST" });
  currentState = await res.json();
  lastEffectId = currentState.last_effect ? currentState.last_effect.id : null;
  document.getElementById("term-output").innerHTML = "";
  appendTerm("Scenario reset.", "info");
  hideAllFx();
  renderState();
}

document.getElementById("hint-btn").addEventListener("click", async () => {
  const res = await fetch(`/api/hint/${current.id}`, { method: "POST" });
  const data = await res.json();
  const box = document.getElementById("hint-box");
  box.textContent = "Hint: " + data.hint;
  box.classList.remove("hidden");
});

// ---------------- real-time polling (keeps the aircraft "flying") ----------------

function startPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    if (!current) return;
    try {
      const res = await fetch(`/api/tick/${current.id}`, { method: "POST" });
      const data = await res.json();
      currentState = data;
      renderState();
      maybeTriggerFx();
    } catch (e) { /* ignore transient network hiccups */ }
  }, 220);
}
function stopPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = null;
}

// ---------------- terminal ----------------

const termForm = document.getElementById("term-form");
const termInput = document.getElementById("term-input");

termForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const cmd = termInput.value.trim();
  if (!cmd) return;
  appendTerm("$ " + cmd, "cmd");
  termInput.value = "";

  const res = await fetch(`/api/command/${current.id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cmd }),
  });
  const data = await res.json();
  currentState = data.state;
  data.output.forEach((line) => appendTerm(line, classifyLine(line)));
  renderState();
  maybeTriggerFx();

  if (data.newly_complete) {
    pollVulnerabilities();
    setTimeout(showSuccess, 1300); // let the hijack visually play out first
  }
});

function classifyLine(line) {
  const l = line.toLowerCase();
  if (l.includes("rejected") || l.includes("alarm") || l.includes("unrecognized")) return "warn";
  if (l.includes("success") || l.includes("takeover") || l.includes("accepted") || l.includes("bypass")) return "success";
  return "info";
}

function appendTerm(text, kind) {
  const out = document.getElementById("term-output");
  const div = document.createElement("div");
  div.className = "term-line " + (kind || "info");
  div.textContent = text;
  out.appendChild(div);
  out.scrollTop = out.scrollHeight;
}

function showSuccess() {
  document.getElementById("success-detail").textContent =
    "You completed the objective for \u201c" + current.title + "\u201d. Try the reset button to redo it, or head back to the range for another scenario.";
  document.getElementById("success-overlay").classList.remove("hidden");
}

// ---------------- state -> HUD text + fx dispatch ----------------

function renderState() {
  renderHudText();
  renderStatusLines();
  renderRadar();
}

function renderHudText() {
  const s = currentState;
  const linkEl = document.getElementById("hud-link");
  linkEl.textContent = s.connected ? "CONNECTED" : "NO LINK";
  linkEl.className = "hud-val " + (s.connected ? "ok" : "danger");

  document.getElementById("hud-mode").textContent = s.mode;
  const armedEl = document.getElementById("hud-armed");
  armedEl.textContent = s.armed ? "YES" : "NO";
  armedEl.className = "hud-val " + (s.armed ? "ok" : "");

  const battEl = document.getElementById("hud-batt");
  battEl.textContent = Math.round(s.battery) + "%";
  battEl.className = "hud-val " + (s.battery < 20 ? "danger" : s.battery < 50 ? "warn" : "");

  document.getElementById("hud-speed").textContent = (s.speed_mps || 0).toFixed(1) + " m/s";
  document.getElementById("hud-heading").textContent = String(Math.round(s.heading || 0)).padStart(3, "0") + "\u00b0";

  const altEl = document.getElementById("hud-alt");
  if (s.scenario_id === "telemetry_beginner") {
    const shown = s.spoof_active ? s.displayed_alt : s.real_alt;
    altEl.textContent = shown.toFixed(1) + "m" + (s.spoof_active ? " (FEED)" : "");
    altEl.className = "hud-val " + (s.spoof_active ? "warn" : (s.real_alt < 10 ? "danger" : ""));
  } else {
    altEl.textContent = s.alt.toFixed(1) + "m";
    altEl.className = "hud-val";
  }

  document.getElementById("hud-fence").textContent =
    s.geofence_radius_m > 100000 ? "DISABLED" : Math.round(s.geofence_radius_m) + "m";
  document.getElementById("hud-fence").className = "hud-val " + (s.geofence_radius_m > 100000 ? "danger" : "");
}

function renderStatusLines() {
  const el = document.getElementById("status-lines");
  const s = currentState;
  const lines = [];
  lines.push(`position: <strong>${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}</strong>`);

  if (s.scenario_id === "mavlink_intermediate") {
    lines.push(`auth required: ${s.auth_required} &middot; authenticated: <strong>${s.authed}</strong>`);
    if (s.token_sniffed) lines.push(`sniffed token: <strong>${s.valid_token}</strong>`);
  }
  if (s.scenario_id === "gps_beginner" || s.scenario_id === "gps_intermediate") {
    lines.push(`believed position: <strong>${s.believed_lat.toFixed(5)}, ${s.believed_lon.toFixed(5)}</strong>`);
  }
  if (s.scenario_id === "gps_intermediate") {
    lines.push(`jump threshold: ${s.max_jump_m}m &middot; alarm: <strong>${s.alarm_triggered}</strong>`);
    lines.push(`cumulative drift: <strong>${s.total_drift_m.toFixed(1)}m</strong>`);
  }
  if (s.scenario_id === "wifi_beginner" || s.scenario_id === "wifi_intermediate") {
    lines.push(`ssid: <strong>${s.ssid}</strong> &middot; auth: ${s.auth_type} &middot; clients: ${s.clients.join(", ") || "none"}`);
    lines.push(`rogue link: <strong>${s.rogue_connected}</strong>`);
  }
  if (s.scenario_id === "wifi_intermediate") {
    lines.push(`handshake: ${s.handshake_captured} &middot; cracked psk: <strong>${s.cracked_password || "-"}</strong>`);
  }
  if (s.scenario_id === "telemetry_beginner") {
    lines.push(`real altitude (ground truth): <strong>${s.real_alt.toFixed(1)}m</strong>`);
    lines.push(`captured packets: ${Object.keys(s.captured_packets).join(", ") || "none"}`);
  }
  if (s.scenario_id === "firmware_intermediate") {
    lines.push(`firmware: <strong>${s.firmware_version}</strong> &middot; sig required: ${s.signature_required}`);
    lines.push(`backdoor installed: <strong>${s.backdoor_installed}</strong>`);
  }

  el.innerHTML = lines.map((l) => "<div>" + l + "</div>").join("");
}

// ---------------- attack effect dispatch ----------------

const FX_BANNER = {
  link_up: { text: "LINK ESTABLISHED", cls: "success" },
  armed: { text: "MOTORS ARMED", cls: "" },
  disarmed: { text: "DISARMED", cls: "" },
  hijack_flight: { text: "COMMAND INJECTED \u2014 AIRCRAFT HIJACKED", cls: "danger" },
  gps_spoof: { text: "GPS FIX OVERWRITTEN", cls: "danger" },
  gps_alarm: { text: "GPS ANOMALY ALARM", cls: "danger" },
  deauth: { text: "DEAUTH SENT \u2014 LINK DROPPED", cls: "danger" },
  rogue_link: { text: "ROGUE CONTROLLER LINKED", cls: "danger" },
  crack_success: { text: "PASSPHRASE RECOVERED", cls: "danger" },
  capture_packet: { text: "PACKET CAPTURED", cls: "" },
  replay_spoof: { text: "TELEMETRY FEED FROZEN", cls: "danger" },
  firmware_push: { text: "UNSIGNED FIRMWARE FLASHED", cls: "danger" },
  backdoor_unlocked: { text: "GEOFENCE DISABLED", cls: "danger" },
  crash: { text: "AIRCRAFT DOWN", cls: "danger" },
};

function maybeTriggerFx() {
  const eff = currentState.last_effect;
  if (!eff || eff.id === lastEffectId) return;
  lastEffectId = eff.id;

  const banner = document.getElementById("hud-banner");
  const info = FX_BANNER[eff.type];
  if (info) {
    banner.textContent = info.text;
    banner.className = "hud-banner" + (info.cls ? " " + info.cls : "");
    banner.classList.remove("hidden");
    clearTimeout(banner._hideTimer);
    banner._hideTimer = setTimeout(() => banner.classList.add("hidden"), 2200);
  }

  if (eff.type === "deauth" || eff.type === "gps_spoof" || eff.type === "capture_packet") {
    flashLayer("fx-static", 500);
  }
  if (eff.type === "gps_alarm" || eff.type === "crash") {
    flashLayer("fx-alarm", 1400);
  }
  if (eff.type === "firmware_push") {
    flashLayer("fx-static", 900);
  }
  if (eff.type === "replay_spoof") {
    showLayer("fx-freeze"); // stays on -- it's a persistent spoofed feed, cleared on reset
  }
}

function flashLayer(id, ms) {
  const el = document.getElementById(id);
  el.classList.remove("hidden");
  clearTimeout(el._hideTimer);
  el._hideTimer = setTimeout(() => el.classList.add("hidden"), ms);
}
function showLayer(id) { document.getElementById(id).classList.remove("hidden"); }
function hideAllFx() {
  ["fx-static", "fx-alarm", "fx-freeze"].forEach((id) => document.getElementById(id).classList.add("hidden"));
  document.getElementById("hud-banner").classList.add("hidden");
}

// ---------------- FPV flight canvas (pseudo-3D chase view) ----------------

function startAnimationLoop() {
  stopAnimationLoop();
  const step = (t) => {
    if (anim.lastFrameTime == null) anim.lastFrameTime = t;
    const dt = Math.min(0.05, (t - anim.lastFrameTime) / 1000);
    anim.lastFrameTime = t;
    advanceLocalAnimation(dt);
    drawFlightCanvas();
    rafHandle = requestAnimationFrame(step);
  };
  rafHandle = requestAnimationFrame(step);
}
function stopAnimationLoop() {
  if (rafHandle) cancelAnimationFrame(rafHandle);
  rafHandle = null;
  anim.lastFrameTime = null;
}

function advanceLocalAnimation(dt) {
  if (!currentState) return;
  const s = currentState;

  const rotorSpeed = s.armed ? 22 : (s.speed_mps > 0 ? 10 : 3);
  anim.rotorAngle += rotorSpeed * dt;

  if (s.speed_mps > 0.2) {
    anim.groundScroll += s.speed_mps * dt * 14;
  }

  let dh = (s.heading - anim.lastHeading + 540) % 360 - 180;
  anim.lastHeading = s.heading;
  const targetBank = Math.max(-24, Math.min(24, dh * 6));
  anim.bankAngle += (targetBank - anim.bankAngle) * Math.min(1, dt * 5);
}

function drawFlightCanvas() {
  const canvas = document.getElementById("flight-canvas");
  if (!canvas || !currentState) return;
  const wrap = canvas.parentElement;
  const w = wrap.clientWidth, h = wrap.clientHeight;
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  const ctx = canvas.getContext("2d");
  const s = currentState;

  const horizonY = h * 0.42;

  // sky
  const sky = ctx.createLinearGradient(0, 0, 0, horizonY);
  sky.addColorStop(0, "#0b1220");
  sky.addColorStop(1, "#16233f");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, w, horizonY);

  // subtle stars
  ctx.fillStyle = "rgba(232,238,247,0.35)";
  for (let i = 0; i < 40; i++) {
    const sx = (i * 97 + (anim.groundScroll * 0.02)) % w;
    const sy = (i * 53) % (horizonY * 0.9);
    ctx.fillRect(sx, sy, 1.4, 1.4);
  }

  // ground
  const ground = ctx.createLinearGradient(0, horizonY, 0, h);
  ground.addColorStop(0, "#0d1a2c");
  ground.addColorStop(1, "#060a12");
  ctx.fillStyle = ground;
  ctx.fillRect(0, horizonY, w, h - horizonY);

  ctx.save();
  ctx.beginPath();
  ctx.rect(0, horizonY, w, h - horizonY);
  ctx.clip();

  const cx = w / 2;
  const bank = anim.bankAngle * (Math.PI / 180);
  const strafe = Math.sin(bank) * 40;

  // perspective ground grid: horizontal depth lines
  ctx.strokeStyle = "rgba(79,213,232,0.18)";
  ctx.lineWidth = 1;
  const rows = 14;
  for (let i = 1; i <= rows; i++) {
    const f = i / rows;
    const y = horizonY + Math.pow(f, 1.8) * (h - horizonY);
    ctx.globalAlpha = 0.15 + f * 0.5;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;

  // perspective ground grid: converging vertical lines, scrolling for motion feel
  const cols = 10;
  const scrollOffset = (anim.groundScroll % 60);
  for (let i = -cols; i <= cols; i++) {
    const baseX = cx + i * 60 - strafe * 0.6 - (scrollOffset * (i === 0 ? 0 : Math.sign(i)));
    ctx.strokeStyle = "rgba(79,213,232,0.14)";
    ctx.beginPath();
    ctx.moveTo(cx + (baseX - cx) * 0.06, horizonY);
    ctx.lineTo(baseX, h);
    ctx.stroke();
  }
  ctx.restore();

  // geofence boundary line on the ground, distance-based
  if (s.geofence_radius_m < 100000) {
    const distHome = haversineLocal([s.lat, s.lon], s.home);
    const remaining = s.geofence_radius_m - distHome;
    const depthFrac = Math.max(0, Math.min(1, 1 - remaining / (s.geofence_radius_m * 1.4)));
    if (remaining < s.geofence_radius_m * 1.4) {
      const fenceY = horizonY + Math.pow(depthFrac, 1.8) * (h - horizonY);
      ctx.strokeStyle = remaining < 0 ? "rgba(255,92,92,0.85)" : "rgba(255,180,84,0.75)";
      ctx.setLineDash([10, 8]);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(0, fenceY);
      ctx.lineTo(w, fenceY);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = remaining < 0 ? "#ff5c5c" : "#ffb454";
      ctx.font = "10px " + monoFont();
      ctx.fillText(remaining < 0 ? "GEOFENCE BREACHED" : "GEOFENCE BOUNDARY", 10, fenceY - 4);
    }
  }

  // drone sprite (chase view) with bank
  const droneY = h * 0.72;
  ctx.save();
  ctx.translate(cx - strafe, droneY);
  ctx.rotate(bank * 0.5);
  drawDroneSprite(ctx, s.armed, s.crashed);
  ctx.restore();

  // ghost / believed-position marker for GPS scenarios
  if (s.believed_lat !== undefined) {
    const gap = haversineLocal([s.lat, s.lon], [s.believed_lat, s.believed_lon]);
    if (gap > 2) {
      const ghostDepth = Math.max(0.15, Math.min(0.85, gap / 150));
      const ghostY = droneY - ghostDepth * 90;
      const ghostX = cx - strafe + Math.min(140, gap * 0.6) * (s.believed_lon > s.lon ? 1 : -1);
      ctx.save();
      ctx.globalAlpha = 0.6;
      ctx.translate(ghostX, ghostY);
      ctx.scale(0.55, 0.55);
      drawDroneSprite(ctx, false, false, "#ff5c5c");
      ctx.restore();
      ctx.fillStyle = "#ff5c5c";
      ctx.font = "10px " + monoFont();
      ctx.fillText("GCS believes: " + Math.round(gap) + "m away", ghostX + 14, ghostY);
    }
  }

  // crashed banner directly on canvas ground
  if (s.crashed) {
    ctx.fillStyle = "rgba(255,92,92,0.9)";
    ctx.font = "bold 13px " + monoFont();
    ctx.textAlign = "center";
    ctx.fillText("AIRCRAFT DOWN", cx, h - 16);
    ctx.textAlign = "left";
  }
}

function monoFont() {
  return "ui-monospace, 'JetBrains Mono', Consolas, monospace";
}

function haversineLocal(a, b) {
  const R = 6371000;
  const p1 = a[0] * Math.PI / 180, p2 = b[0] * Math.PI / 180;
  const dphi = (b[0] - a[0]) * Math.PI / 180;
  const dlmb = (b[1] - a[1]) * Math.PI / 180;
  const x = Math.sin(dphi / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dlmb / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x));
}

function drawDroneSprite(ctx, armed, crashed, color) {
  const bodyColor = color || (crashed ? "#7c8aa5" : (armed ? "#5cffa0" : "#e8eef7"));
  const rot = anim.rotorAngle;
  const armLen = 26;

  if (crashed) ctx.rotate(0.5);

  // arms
  ctx.strokeStyle = bodyColor;
  ctx.lineWidth = 3;
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([dx, dy]) => {
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(dx * armLen, dy * armLen * 0.55);
    ctx.stroke();

    // rotor blur
    ctx.save();
    ctx.translate(dx * armLen, dy * armLen * 0.55);
    ctx.globalAlpha = 0.55;
    ctx.beginPath();
    const spin = crashed ? 0 : rot;
    ctx.ellipse(0, 0, 13, 13 * Math.abs(Math.cos(spin)) + 2, 0, 0, Math.PI * 2);
    ctx.fillStyle = bodyColor;
    ctx.fill();
    ctx.restore();
  });

  // body
  ctx.fillStyle = bodyColor;
  ctx.beginPath();
  ctx.ellipse(0, 0, 14, 9, 0, 0, Math.PI * 2);
  ctx.fill();

  // heading nose indicator
  ctx.beginPath();
  ctx.moveTo(0, -9);
  ctx.lineTo(6, 2);
  ctx.lineTo(-6, 2);
  ctx.closePath();
  ctx.fillStyle = "#ffb454";
  ctx.fill();
}

// ---------------- tactical radar (top-down SVG) ----------------

function renderRadar() {
  const svg = document.getElementById("hud-svg");
  const s = currentState;
  const cx = 150, cy = 150, R = 120;
  const home = s.home;
  const metersToPx = 0.35;

  function offsetPx(lat, lon) {
    const dLat = (lat - home[0]) * 111320;
    const dLon = (lon - home[1]) * 111320 * Math.cos(home[0] * Math.PI / 180);
    return { x: cx + dLon * metersToPx * 0.01, y: cy - dLat * metersToPx * 0.01 };
  }

  const dronePos = offsetPx(s.lat, s.lon);
  const fenceRadiusPx = s.geofence_radius_m > 100000 ? R * 2 : Math.min(R - 10, s.geofence_radius_m * metersToPx * 0.01);

  let trailPath = "";
  if (s.trail && s.trail.length > 1) {
    trailPath = s.trail.map((p, i) => {
      const pt = offsetPx(p[0], p[1]);
      return (i === 0 ? "M" : "L") + pt.x + "," + pt.y;
    }).join(" ");
  }

  let ghostMarker = "";
  if (s.believed_lat !== undefined) {
    const believed = offsetPx(s.believed_lat, s.believed_lon);
    ghostMarker = `
      <circle cx="${believed.x}" cy="${believed.y}" r="6" fill="none" stroke="var(--danger)" stroke-width="1.5" stroke-dasharray="3,2"/>
      <text x="${believed.x + 9}" y="${believed.y + 3}" font-size="8" fill="var(--danger)" font-family="var(--mono)">believed</text>
    `;
  }

  const heading = (s.heading || 0) * Math.PI / 180;
  const size = 9;
  const tip = { x: dronePos.x + Math.sin(heading) * size, y: dronePos.y - Math.cos(heading) * size };
  const left = { x: dronePos.x + Math.sin(heading + 2.5) * size * 0.7, y: dronePos.y - Math.cos(heading + 2.5) * size * 0.7 };
  const right = { x: dronePos.x + Math.sin(heading - 2.5) * size * 0.7, y: dronePos.y - Math.cos(heading - 2.5) * size * 0.7 };

  svg.innerHTML = `
    <circle cx="${cx}" cy="${cy}" r="${R}" fill="#0a1119" stroke="#223252" stroke-width="1"/>
    <circle cx="${cx}" cy="${cy}" r="${R * 0.66}" fill="none" stroke="#1b2a45" stroke-width="1"/>
    <circle cx="${cx}" cy="${cy}" r="${R * 0.33}" fill="none" stroke="#1b2a45" stroke-width="1"/>
    <line x1="${cx - R}" y1="${cy}" x2="${cx + R}" y2="${cy}" stroke="#1b2a45" stroke-width="1"/>
    <line x1="${cx}" y1="${cy - R}" x2="${cx}" y2="${cy + R}" stroke="#1b2a45" stroke-width="1"/>

    <circle cx="${cx}" cy="${cy}" r="${Math.min(fenceRadiusPx, R * 1.4)}" fill="none" stroke="var(--amber)" stroke-width="1.5" stroke-dasharray="4,3" opacity="0.8"/>
    <circle cx="${cx}" cy="${cy}" r="3.5" fill="var(--cyan)"/>
    <text x="${cx + 7}" y="${cy - 6}" font-size="8" fill="var(--cyan)" font-family="var(--mono)">home</text>

    ${trailPath ? `<path d="${trailPath}" fill="none" stroke="var(--success)" stroke-width="1.5" opacity="0.6"/>` : ""}
    ${ghostMarker}

    <polygon points="${tip.x},${tip.y} ${left.x},${left.y} ${right.x},${right.y}" fill="${s.armed ? 'var(--success)' : 'var(--text)'}"/>
  `;
}

loadScenarios();
