// AURORA CONTROL - main application
import { LANGS, LANG_LABEL, lang, setLang, t } from "./i18n.js?v=101";
import { KIND_COLOR, MapView } from "./map.js?v=101";
import { TimeChart, drawGauge } from "./widgets.js?v=101";

const $ = (id) => document.getElementById(id);
const S = { status: null, safety: null, mission: null, battery: null, plan: [], trail: [], scan: null, sim: null,
  meta: null, diag: null, heartbeat: null, events: [] };
const MODE_TONE = { IDLE: "ok", NAVIGATING: "run", PAUSED: "warn", RETURNING: "run", CHARGING: "ok",
  EMERGENCY_STOP: "bad", SAFE_STOP: "bad", ERROR: "bad" };
const SAFETY_COLOR = ["#2fd27c", "#ffb020", "#ff7a45", "#ff3b3b", "#ff3b3b"];
const SAFETY_NAMES = ["OK", "WARNING", "PROTECTIVE_STOP", "SENSOR_FAULT", "EMERGENCY_STOP"];

let source = null;
let layout = null;
let map = null;
let uiMode = "single";
let selectedStation = null;
let route = [];
let forkliftOn = true;
let lastStatusWall = 0;
let statusCount = 0;

const speedChart = new TimeChart($("c-speed"), [
  { key: "lim", color: "#ffb020", width: 1.2, dash: [4, 4] },
  { key: "cmd", color: "#8b7bff", width: 1.4 },
  { key: "v", color: "#19b6ff", width: 2, fill: true, glow: true },
], { window: 60, yMin: 0, yMax: 0.9 });
const energyChart = new TimeChart($("c-energy"), [
  { key: "p", color: "#ff7a45", width: 1.8, fill: true },
  { key: "b", color: "#2fd27c", width: 2, axis: "right", glow: true },
], { window: 60, yMin: 0, yMax: null, right: { min: 0, max: 100 } });

// ----------------------------------------------------------------- sources
class LiveSource {
  constructor(onMessage, onLink) {
    this.onMessage = onMessage;
    this.onLink = onLink;
    this.open();
  }
  open() {
    this.es = new EventSource("api/stream");
    const types = ["status", "safety", "mission", "battery", "event", "plan", "trail", "scan", "diagnostics", "sim",
      "meta", "heartbeat", "map_ready", "delivery", "delivery_result"];
    types.forEach((k) => this.es.addEventListener(k, (e) => this.onMessage(k, JSON.parse(e.data))));
    this.es.onopen = () => { this.onLink("live"); this.loadMap(); };
    this.es.onerror = () => this.onLink("offline");
  }
  async loadMap() {
    for (let i = 0; i < 60; i++) {
      try {
        const r = await fetch("api/map", { cache: "no-store" });
        if (r.ok) {
          const m = await r.json();
          const raw = atob(m.data);
          const cells = new Uint8Array(raw.length);
          for (let k = 0; k < raw.length; k++) cells[k] = raw.charCodeAt(k);
          map.setGrid({ width: m.width, height: m.height, resolution: m.resolution, origin: m.origin, cells });
          return;
        }
      } catch (e) { /* retry */ }
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
  async command(cmd) {
    const r = await fetch("api/command", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cmd) });
    return r.json();
  }
  cameraUrl() { return "api/camera.mjpg"; }
}

// ----------------------------------------------------------------- messages
function onMessage(kind, d) {
  switch (kind) {
    case "status": S.status = d; statusCount++; break;
    case "safety": S.safety = d; break;
    case "mission": S.mission = d; renderMission(); break;
    case "battery": S.battery = d; break;
    case "event": addEvent(d); break;
    case "plan": S.plan = d.points; break;
    case "trail": S.trail = d.points; break;
    case "scan": S.scan = d; break;
    case "diagnostics": S.diag = d.items; renderDiagnostics(); break;
    case "sim": S.sim = d; if (d.forklift) forkliftOn = d.forklift.enabled; break;
    case "meta": S.meta = d; renderMeta(); break;
    case "heartbeat": S.heartbeat = d; break;
    case "map_ready": if (source.loadMap && !map.grid) source.loadMap(); break;
    case "delivery_result":
      toast(`${d.success ? "✓" : "✕"} ${d.message} · ${d.distance.toFixed(1)} m · ${d.duration.toFixed(0)} s`, d.success ? "ok" : "bad");
      break;
    default: break;
  }
}

function onLink(state) {
  const chip = $("chip-link");
  chip.className = "chip " + (state === "live" ? "ok" : state === "demo" ? "demo" : "bad");
  $("link-text").textContent = t(state === "live" ? "live" : state === "demo" ? "demo" : "offline");
  chip.dataset.state = state;
}

// ----------------------------------------------------------------- rendering
function fmtTime(sec) {
  if (sec == null || !isFinite(sec)) return "--:--";
  const s = Math.floor(sec % 60), m = Math.floor(sec / 60) % 60, h = Math.floor(sec / 3600);
  return (h ? `${h}:` : "") + `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function renderStatus() {
  const st = S.status;
  if (!st) return;
  const modeName = st.mode_name || "IDLE";
  $("mode").dataset.tone = MODE_TONE[modeName] || "ok";
  $("mode-name").textContent = t("m_" + modeName);
  $("mode-msg").textContent = S.mission?.message || "";
  const batt = st.battery ?? 0;
  drawGauge($("g-battery"), { value: batt, max: 100, text: `${batt.toFixed(0)}%`, ring: true,
    sub: st.charging ? t("charging") : `${(st.voltage || 0).toFixed(1)} V`,
    color: batt < 20 ? "#ff3b3b" : batt < 40 ? "#ffb020" : "#2fd27c" });
  const v = Math.abs(st.v || 0);
  drawGauge($("g-speed"), { value: v, max: 1.0, text: v.toFixed(2), sub: "m/s", color: "#19b6ff",
    marker: st.speed_limit > 0 && st.speed_limit < 0.7 ? st.speed_limit : null });
  const lvl = S.safety?.level ?? st.safety ?? 0;
  const md = st.min_dist;
  drawGauge($("g-safety"), { value: md == null ? 0 : Math.max(0, 3 - Math.min(3, md)), max: 3,
    text: md == null ? "∞" : md.toFixed(2), sub: "m", color: SAFETY_COLOR[lvl] });
  $("kv-safety").innerHTML = `<span style="color:${SAFETY_COLOR[lvl]}">${t("s_" + SAFETY_NAMES[lvl])}</span>`;
  $("kv-pose").textContent = `x ${st.x.toFixed(2)}  y ${st.y.toFixed(2)}  θ ${(st.yaw * 57.2958).toFixed(0)}°`;
  $("kv-loc").textContent = st.localized ? `${t("localized_ok")} · σ ${st.loc_err >= 0 ? st.loc_err.toFixed(3) : "-"} m` : t("localized_no");
  $("kv-obst").textContent = md == null ? "—" : `${md.toFixed(2)} m`;
  $("kv-volt").textContent = `${(st.voltage || 0).toFixed(1)} V · ${(st.current || 0).toFixed(1)} A`;
  $("kv-power").textContent = `${(st.power || 0).toFixed(0)} W`;
  $("kv-odo").textContent = `${(st.odometer || 0).toFixed(1)} m`;
  $("c-done").textContent = st.completed ?? 0;
  $("c-failed").textContent = st.failed ?? 0;
  const est = S.safety?.estop;
  $("estop").classList.toggle("latched", !!est);
  $("estop-text").textContent = t(est ? "estop_reset" : "estop");
  const hb = S.heartbeat;
  $("sim-time").textContent = fmtTime(hb?.sim_time ?? st.t);
}

function renderMission() {
  const m = S.mission;
  if (!m) return;
  $("c-queue").textContent = m.queue ?? 0;
  const task = m.task;
  $("task-id").textContent = task ? task.id : t("no_task");
  $("task-source").textContent = task ? task.source : "";
  $("task-target").textContent = m.target ? `→ ${m.target}` : "";
  const stepper = $("stepper");
  stepper.innerHTML = "";
  if (task) {
    task.stops.forEach((s, i) => {
      if (i) stepper.insertAdjacentHTML("beforeend", '<span class="step-arrow">›</span>');
      const cls = i < task.index ? "done" : i === task.index ? "active" : "";
      stepper.insertAdjacentHTML("beforeend", `<span class="step ${cls}">${s}</span>`);
    });
    if (task.return_home) stepper.insertAdjacentHTML("beforeend", '<span class="step-arrow">›</span><span class="step">⌂ DOCK</span>');
  }
  const p = Math.round((m.progress || 0) * 100);
  $("progress").style.width = `${p}%`;
  $("kv-progress").textContent = task ? `${p}%` : "—";
  $("kv-remaining").textContent = m.remaining > 0 ? `${m.remaining.toFixed(1)} m` : "—";
  $("kv-eta").textContent = m.eta > 0 ? fmtTime(m.eta) : "—";
}

function renderMeta() {
  $("profile").textContent = (S.meta.profile || "").toUpperCase();
  const url = source && source.cameraUrl ? source.cameraUrl() : null;
  const cam = !!S.meta.camera && !!url;
  $("camera-off").hidden = cam;
  $("camera-rec").hidden = !cam;
  if (cam) $("camera").src = url;
}

const NODE_ORDER = ["demo_simulator", "mission_manager", "safety_monitor", "battery_manager", "telemetry_manager", "diagnostics_manager",
  "dashboard_bridge", "world_controller", "robot_state_publisher", "amcl", "map_server", "planner_server",
  "controller_server", "bt_navigator", "behavior_server", "velocity_smoother"];

function renderDiagnostics() {
  const items = S.diag || [];
  const nodes = new Map();
  for (const it of items) if (it.name.startsWith("node ")) nodes.set(it.name.slice(5), it.level);
  if (!nodes.has("demo_simulator")) nodes.set("diagnostics_manager", 0);
  const box = $("nodes");
  box.innerHTML = NODE_ORDER.filter((n) => nodes.has(n)).map((n) => {
    const l = nodes.get(n);
    return `<div class="node ${l === 0 ? "ok" : l === 1 ? "warn" : "err"}" title="${n}"><i></i>${n}</div>`;
  }).join("");
  const topics = items.filter((it) => it.name.startsWith("topic "));
  $("topics").innerHTML = topics.map((it) => {
    const cls = it.level === 0 ? "" : it.level === 1 ? "warn" : "bad";
    return `<span class="${cls}">${it.name.slice(6)}</span><span class="${cls}">${it.values.rate_hz ?? "-"} Hz</span>`;
  }).join("");
  const host = items.find((it) => it.name === "host");
  if (host) {
    const v = host.values;
    $("rtf").textContent = v.real_time_factor ?? "--";
    $("host").textContent = `CPU ${v.cpu_percent ?? "-"}% · RAM ${v.memory_percent ?? "-"}%`;
  }
}

function addEvent(e) {
  S.events.push(e);
  if (S.events.length > 200) S.events.shift();
  const log = $("log");
  const cls = e.severity === 2 ? "x" : e.severity === 1 ? "w" : "";
  const row = document.createElement("div");
  row.className = `e ${cls}`;
  row.innerHTML = `<time>${fmtTime(e.t)}</time><i></i><div><b>${e.code}</b><span></span></div>`;
  row.querySelector("span").textContent = e.message;
  log.prepend(row);
  while (log.children.length > 150) log.lastChild.remove();
  $("ev-count").textContent = `${S.events.length}`;
  if (e.severity === 2 && Date.now() - startedAt > 3000) toast(`${e.code}: ${e.message}`, "bad");
}

// ----------------------------------------------------------------- controls
function buildStations() {
  const box = $("stations");
  box.innerHTML = "";
  for (const s of layout.stations) {
    const b = document.createElement("button");
    b.className = "st";
    b.style.setProperty("--k", KIND_COLOR[s.kind]);
    b.innerHTML = `${s.name.replace("_", " ")}<small>${s.label}</small>`;
    b.onclick = () => pickStation(s.name);
    b.dataset.name = s.name;
    box.appendChild(b);
  }
}

function pickStation(name) {
  if (uiMode === "single") {
    selectedStation = selectedStation === name ? null : name;
  } else {
    route.push(name);
  }
  refreshSelection();
}

function refreshSelection() {
  document.querySelectorAll(".st").forEach((b) => b.classList.toggle("sel",
    uiMode === "single" ? b.dataset.name === selectedStation : route.includes(b.dataset.name)));
  map.selected = new Set(uiMode === "single" ? (selectedStation ? [selectedStation] : []) : route);
  const r = $("route");
  r.innerHTML = route.length ? route.map((s, i) => `<span class="step" data-i="${i}">${i + 1}. ${s} ✕</span>`).join("")
    : `<span class="empty">${t("route_empty")}</span>`;
  r.querySelectorAll(".step").forEach((el) => { el.onclick = () => { route.splice(+el.dataset.i, 1); refreshSelection(); }; });
  $("launch").disabled = uiMode === "single" ? !selectedStation : route.length === 0;
}

function setUiMode(mode) {
  uiMode = mode;
  document.querySelectorAll("#seg button").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
  $("route").hidden = mode !== "route";
  $("home-wrap").hidden = mode !== "route";
  $("launch").dataset.i18n = mode === "route" ? "launch" : "go";
  $("launch").textContent = t($("launch").dataset.i18n);
  refreshSelection();
}

async function send(cmd) {
  try {
    const r = await source.command(cmd);
    toast(`${r.ok ? "✓" : "✕"} ${r.message || ""}`, r.ok ? "ok" : "bad");
    return r;
  } catch (e) {
    toast(`✕ ${e}`, "bad");
    return { ok: false };
  }
}

function toast(text, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = text;
  $("toasts").appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function bindControls() {
  document.querySelectorAll("#seg button").forEach((b) => { b.onclick = () => setUiMode(b.dataset.mode); });
  $("launch").onclick = async () => {
    if (uiMode === "single" && selectedStation) {
      await send({ type: "goto", station: selectedStation });
    } else if (route.length) {
      await send({ type: "mission", stops: [...route], return_home: $("return-home").checked });
      route = [];
    }
    selectedStation = null;
    refreshSelection();
  };
  $("b-pause").onclick = () => send({ type: "pause" });
  $("b-resume").onclick = () => send({ type: "resume" });
  $("b-home").onclick = () => send({ type: "home" });
  $("b-cancel").onclick = () => send({ type: "cancel" });
  $("estop").onclick = async () => {
    if (S.safety?.estop) {
      if (confirm(t("confirm_estop"))) await send({ type: "estop", engage: false });
    } else {
      await send({ type: "estop", engage: true, reason: "dashboard E-STOP button" });
    }
  };
  document.addEventListener("keydown", (e) => {
    if (e.code === "Space" && e.target === document.body) { e.preventDefault(); $("estop").click(); }
  });
  document.querySelectorAll("[data-fault]").forEach((b) => {
    b.onclick = () => {
      const fault = b.dataset.fault;
      let active = b.dataset.on === "1";
      if (b.dataset.toggle) active = !forkliftOn;
      send({ type: "fault", fault, active, value: parseFloat(b.dataset.value || "0") });
    };
  });
  document.querySelectorAll("[data-layer]").forEach((b) => {
    b.onclick = () => { map.layers[b.dataset.layer] = !map.layers[b.dataset.layer]; b.classList.toggle("on"); };
  });
  document.querySelectorAll("[data-act]").forEach((b) => {
    b.onclick = () => {
      const a = b.dataset.act;
      if (a === "fit") { map.follow = false; map.fit(); }
      if (a === "zin") map.zoom(1.25);
      if (a === "zout") map.zoom(0.8);
      if (a === "follow") { map.follow = !map.follow; if (map.follow) map.scale = Math.max(map.scale, 45); }
      document.querySelector('[data-act="follow"]').classList.toggle("on", map.follow);
    };
  });
  const langs = $("langs");
  LANGS.forEach((l) => {
    const b = document.createElement("button");
    b.textContent = LANG_LABEL[l];
    b.onclick = () => { setLang(l); refreshLangs(); refreshAfterLang(); };
    b.dataset.lang = l;
    langs.appendChild(b);
  });
  refreshLangs();
}

function refreshLangs() {
  document.querySelectorAll("#langs button").forEach((b) => b.classList.toggle("on", b.dataset.lang === lang()));
}

function refreshAfterLang() {
  onLink($("chip-link").dataset.state || "offline");
  refreshSelection();
  renderMission();
  renderStatus();
}

// ----------------------------------------------------------------- loop
const startedAt = Date.now();
let lastChart = 0;

function frame(now) {
  map.draw(S, now);
  if (now - lastChart > 200 && S.status) {
    lastChart = now;
    const st = S.status;
    const tt = S.heartbeat?.sim_time ?? st.t;
    speedChart.push({ t: st.t, v: Math.abs(st.v), cmd: Math.abs(st.cmd_v), lim: st.speed_limit || null });
    energyChart.push({ t: st.t, p: st.power, b: st.battery });
    speedChart.draw();
    energyChart.draw();
    renderStatus();
    const hudV = Math.abs(st.v).toFixed(2);
    const mw = map.mouseWorld;
    $("hud").innerHTML = `${t("speed")} <b>${hudV}</b> m/s · ω <b>${(st.w || 0).toFixed(2)}</b><br>` +
      `pose <b>${st.x.toFixed(2)}, ${st.y.toFixed(2)}</b>` + (mw ? ` · cursor <b>${mw[0].toFixed(1)}, ${mw[1].toFixed(1)}</b>` : "");
    if (tt) $("sim-time").textContent = fmtTime(tt);
  }
  requestAnimationFrame(frame);
}

setInterval(() => {
  $("clock").textContent = new Date().toLocaleTimeString("ru-RU", { hour12: false });
  const now = performance.now();
  if (lastStatusWall) $("tele-rate").textContent = `${((statusCount * 1000) / (now - lastStatusWall)).toFixed(1)} Hz`;
  lastStatusWall = now; statusCount = 0;
}, 1000);

// ----------------------------------------------------------------- start
async function main() {
  setLang(lang());
  layout = await (await fetch("layout.json")).json();
  map = new MapView($("map"), layout, { onStation: pickStation });
  buildStations();
  bindControls();
  setUiMode("single");
  new ResizeObserver(() => map.fit()).observe($("mapwrap"));
  const params = new URLSearchParams(location.search);
  let live = false;
  if (!params.has("demo") && location.protocol.startsWith("http")) {
    try { live = (await fetch("api/health", { cache: "no-store" })).ok; } catch (e) { live = false; }
  }
  if (live) {
    source = new LiveSource(onMessage, onLink);
  } else {
    const { DemoSource } = await import("./demo-sim.js?v=101");
    document.body.classList.add("demo");
    source = new DemoSource(onMessage, layout);
    onLink("demo");
    map.setGrid(source.grid());
    if (S.meta) renderMeta();
  }
  requestAnimationFrame(frame);
}

main();
