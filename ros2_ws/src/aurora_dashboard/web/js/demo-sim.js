// Offline demo: a small kinematic simulation of AURORA-01 that runs in the browser.
// It is used only when no ROS 2 backend is reachable (or with ?demo=1) and the UI
// marks it as OFFLINE DEMO. It mirrors the robot logic (A* planner, pure pursuit,
// safety fields, battery model) so the interface can be explored without Linux.

const RES = 0.1;
const ROBOT_R = 0.62;

export class DemoSource {
  constructor(onMessage, layout, { manual = false } = {}) {
    this.emit = onMessage;
    this.L = layout;
    this.stations = Object.fromEntries(layout.stations.map((s) => [s.name, s]));
    this._buildGrid();
    const [x, y, yaw] = layout.robot_start;
    this.r = { x, y, yaw, v: 0, w: 0, cmdv: 0, cmdw: 0 };
    this.mode = "IDLE"; this.message = "ready";
    this.queue = []; this.task = null; this.path = []; this.trail = [];
    this.dwell = 0; this.done = 0; this.failed = 0; this.odo = 0; this.seq = 1;
    this.batt = 100; this.charging = false; this.drain = 1;
    this.estop = false; this.lidarFault = 0; this.cart = null; this.legHome = false; this.chargeReq = false;
    this.safety = { level: 0, limit: 0.7, min: null };
    this.fork = { x: 9.6, y: -8.6, yaw: Math.PI / 2, target: 1, wait: 0, enabled: true, state: "driving" };
    this.doors = Object.fromEntries(layout.doors.map((d) => [d.name, { x: d.x, y: d.y, open: false }]));
    this.t = 0; this.lastScan = 0;
    this.emit("meta", { profile: "demo", camera: false, stations: layout.stations });
    this.ev(0, "DEMO_READY", "browser demo started - not connected to ROS 2");
    this.ev(0, "MISSION_READY", `${layout.stations.length} stations loaded, waiting for orders`);
    let last = performance.now();
    this.slowT = 0;
    if (manual) return;              // caller drives time with tick(dt) (frame-exact video recording)
    setInterval(() => { const now = performance.now(); this.step(Math.min(0.1, (now - last) / 1000)); last = now; }, 50);
    setInterval(() => this.publishSlow(), 1000);
  }

  tick(dt) {
    this.step(dt);
    this.slowT += dt;
    if (this.slowT >= 1.0) { this.slowT = 0; this.publishSlow(); }
  }

  // ------------------------------------------------------------ world model
  _buildGrid() {
    const [x0, x1] = this.L.hall.x, [y0, y1] = this.L.hall.y;
    this.ox = x0 - 0.5; this.oy = y0 - 0.5;
    this.w = Math.round((x1 - x0 + 1) / RES); this.h = Math.round((y1 - y0 + 1) / RES);
    this.occ = new Uint8Array(this.w * this.h).fill(255);
    this._fill(x0, x1, y0, y1, 0);
    for (const b of this.L.blocks) this._fill(b.x0, b.x1, b.y0, b.y1, 100);
  }
  _fill(x0, x1, y0, y1, v, arr = this.occ) {
    const c0 = Math.max(0, Math.floor((x0 - this.ox) / RES)), c1 = Math.min(this.w, Math.ceil((x1 - this.ox) / RES));
    const r0 = Math.max(0, Math.floor((y0 - this.oy) / RES)), r1 = Math.min(this.h, Math.ceil((y1 - this.oy) / RES));
    for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++) arr[r * this.w + c] = v;
  }
  grid() { return { width: this.w, height: this.h, resolution: RES, origin: [this.ox, this.oy], cells: this.occ }; }

  _dynamicGrid() {
    const g = this.occ.slice();
    if (this.cart) this._fill(this.cart.x - 0.6, this.cart.x + 0.6, this.cart.y - 0.6, this.cart.y + 0.6, 100, g);
    return g;
  }

  _cost(g) {
    // distance-to-obstacle transform (two-pass chamfer), then planning cost
    const n = this.w * this.h, dist = new Float32Array(n).fill(1e9);
    for (let i = 0; i < n; i++) if (g[i] !== 0) dist[i] = 0;
    const W = this.w;
    for (let r = 0; r < this.h; r++) for (let c = 0; c < W; c++) {
      const i = r * W + c; let d = dist[i];
      if (c > 0) d = Math.min(d, dist[i - 1] + 1); if (r > 0) d = Math.min(d, dist[i - W] + 1);
      if (c > 0 && r > 0) d = Math.min(d, dist[i - W - 1] + 1.414); if (c < W - 1 && r > 0) d = Math.min(d, dist[i - W + 1] + 1.414);
      dist[i] = d;
    }
    for (let r = this.h - 1; r >= 0; r--) for (let c = W - 1; c >= 0; c--) {
      const i = r * W + c; let d = dist[i];
      if (c < W - 1) d = Math.min(d, dist[i + 1] + 1); if (r < this.h - 1) d = Math.min(d, dist[i + W] + 1);
      if (c < W - 1 && r < this.h - 1) d = Math.min(d, dist[i + W + 1] + 1.414); if (c > 0 && r < this.h - 1) d = Math.min(d, dist[i + W - 1] + 1.414);
      dist[i] = d;
    }
    return dist;
  }

  plan(gx, gy) {
    const g = this._dynamicGrid(), dist = this._cost(g);
    const W = this.w, lethal = ROBOT_R / RES;
    const idx = (x, y) => Math.floor((y - this.oy) / RES) * W + Math.floor((x - this.ox) / RES);
    const s = idx(this.r.x, this.r.y), goal = idx(gx, gy);
    if (dist[goal] < lethal) return null;
    const open = new MinHeap(), gs = new Float32Array(g.length).fill(Infinity), came = new Int32Array(g.length).fill(-1);
    const hx = goal % W, hy = Math.floor(goal / W);
    gs[s] = 0; open.push(s, 0);
    const nb = [[1, 0, 1], [-1, 0, 1], [0, 1, 1], [0, -1, 1], [1, 1, 1.414], [1, -1, 1.414], [-1, 1, 1.414], [-1, -1, 1.414]];
    let found = false, it = 0;
    const closed = new Uint8Array(g.length);
    while (open.size && it++ < 2000000) {
      const cur = open.pop();
      if (closed[cur]) continue;
      closed[cur] = 1;
      if (cur === goal) { found = true; break; }
      const cx = cur % W, cy = Math.floor(cur / W);
      for (const [dx, dy, dc] of nb) {
        const nx = cx + dx, ny = cy + dy;
        if (nx < 0 || ny < 0 || nx >= W || ny >= this.h) continue;
        const ni = ny * W + nx;
        if (dist[ni] < lethal && ni !== goal) continue;
        const penalty = dist[ni] < lethal * 2.2 ? (lethal * 2.2 - dist[ni]) * 0.6 : 0;
        const ng = gs[cur] + dc + penalty;
        if (ng < gs[ni]) { gs[ni] = ng; came[ni] = cur; open.push(ni, ng + Math.hypot(nx - hx, ny - hy)); }
      }
    }
    if (!found) return null;
    const cells = [];
    for (let c = goal; c !== -1; c = came[c]) cells.push(c);
    cells.reverse();
    const pts = cells.map((c) => [this.ox + (c % W + 0.5) * RES, this.oy + (Math.floor(c / W) + 0.5) * RES]);
    const out = [];
    for (let i = 0; i < pts.length; i += 3) out.push(pts[i]);
    out.push([gx, gy]);
    return out;
  }

  // ------------------------------------------------------------ commands
  async command(cmd) {
    const k = cmd.type;
    if (k === "goto") return this._enqueue([cmd.station], false, "dashboard");
    if (k === "mission") return this._enqueue(cmd.stops, cmd.return_home, "delivery_action");
    if (k === "pause") {
      if (!["NAVIGATING", "RETURNING"].includes(this.mode)) return { ok: false, message: `nothing to pause in mode ${this.mode}` };
      this.resumeMode = this.mode; this.mode = "PAUSED"; this.path = []; this.ev(0, "PAUSED", "mission paused by operator");
      return { ok: true, message: "paused" };
    }
    if (k === "resume") {
      if (this.estop || this.lidarFault > 0) return { ok: false, message: "safety not cleared" };
      if (this.mode !== "PAUSED") return { ok: false, message: `not paused (mode ${this.mode})` };
      this.ev(0, "RESUMED", "motion resumed by operator");
      if (this.task) { this.mode = "NAVIGATING"; this._leg(this.task.stops[this.task.index]); }
      else if (this.resumeMode === "RETURNING") this._home(); else this.mode = "IDLE";
      return { ok: true, message: "resumed" };
    }
    if (k === "home") { this._abort("operator sent the robot home"); this._home(); this.ev(0, "RETURN_HOME", "returning to the charging dock"); return { ok: true, message: "returning home" }; }
    if (k === "cancel") { const had = !!this.task; this._abort("canceled by operator"); this.path = []; if (!this.estop) this.mode = "IDLE"; return { ok: had, message: had ? "canceled" : "no active task" }; }
    if (k === "clear") { const n = this.queue.length; this.queue = []; return { ok: true, message: `${n} removed` }; }
    if (k === "estop") {
      if (cmd.engage) { this.estop = true; this.ev(2, "ESTOP_ENGAGED", "emergency stop by dashboard"); return { ok: true, latched: true, message: "emergency stop latched" }; }
      if (Math.abs(this.r.v) > 0.02) return { ok: false, message: "reset refused: robot still moving" };
      this.estop = false; this.ev(1, "ESTOP_RESET", "emergency stop reset by dashboard");
      return { ok: true, latched: false, message: "reset - motion stays locked until RESUME" };
    }
    if (k === "fault") {
      if (cmd.fault === "obstacle") {
        if (!cmd.active) { this.cart = null; return { ok: true, message: "pallet cart removed" }; }
        const p = this._ahead(2.4);
        if (!p) return { ok: false, message: "robot has no active plan" };
        this.cart = { x: p[0], y: p[1] }; return { ok: true, message: `pallet cart at (${p[0].toFixed(1)}, ${p[1].toFixed(1)})` };
      }
      if (cmd.fault === "lidar_dropout") { this.lidarFault = 8; return { ok: true, message: "lidar driver killed - supervisor restarts it" }; }
      if (cmd.fault === "battery_drain") { this.drain = cmd.active ? cmd.value || 60 : 1; this.ev(1, "BATTERY_LOAD", `drain multiplier set to ${this.drain}x`); return { ok: true, message: `battery drain x${this.drain}` }; }
      if (cmd.fault === "forklift") { this.fork.enabled = !!cmd.active; return { ok: true, message: `forklift traffic ${cmd.active ? "on" : "off"}` }; }
    }
    return { ok: false, message: "unknown command" };
  }
  cameraUrl() { return null; }

  _enqueue(stops, returnHome, source) {
    const bad = stops.filter((s) => !this.stations[s]);
    if (!stops.length || bad.length) return { ok: false, message: "unknown station(s)" };
    const id = `T-${String(this.seq++).padStart(4, "0")}`;
    this.queue.push({ id, stops, index: 0, return_home: returnHome, source, dist: 0, t0: this.t });
    this.ev(0, "TASK_ACCEPTED", `${id} queued: ${stops.join(" -> ")} (from ${source})`);
    return { ok: true, message: "queued", task_id: id };
  }
  _abort(msg) { if (this.task) { this.ev(1, "TASK_CANCELED", `${this.task.id}: ${msg}`); this.task = null; } this.dwell = 0; }
  _home() { this.legHome = true; this.mode = "RETURNING"; this._leg("HOME_DOCK"); }
  _leg(name) {
    const s = this.stations[name];
    this.target = name; this.goal = s;
    const p = this.plan(s.x, s.y);
    if (!p) {
      this.ev(2, "UNREACHABLE", `no path to ${name}`);
      if (this.task) { this.failed++; this.task = null; }
      this.mode = "IDLE"; this.message = `UNREACHABLE: no path to ${name}`; this.path = []; this.target = null;
      return;
    }
    this.path = p; this.legLen = pathLen(p); this.message = `driving to ${name}`; this.replanT = 0;
  }
  _ahead(d) {
    if (this.path.length < 2) return null;
    let acc = 0, prev = [this.r.x, this.r.y];
    for (const p of this.path) { const seg = Math.hypot(p[0] - prev[0], p[1] - prev[1]); if (acc + seg >= d) { const k = (d - acc) / seg; return [prev[0] + (p[0] - prev[0]) * k, prev[1] + (p[1] - prev[1]) * k]; } acc += seg; prev = p; }
    return null;
  }
  ev(sev, code, message) { this.emit("event", { t: this.t, severity: sev, source: "demo", code, message }); }

  // ------------------------------------------------------------ simulation step
  step(dt) {
    this.t += dt;
    const r = this.r;
    if (this.lidarFault > 0) { this.lidarFault -= dt; if (this.lidarFault <= 0) this.ev(0, "SAFETY_CLEAR", "SENSOR_FAULT cleared"); }
    // doors and forklift
    for (const d of Object.values(this.doors)) d.open = Math.hypot(r.x - d.x, r.y - d.y) < 5 || Math.hypot(this.fork.x - d.x, this.fork.y - d.y) < 3.2;
    this._forklift(dt);
    // safety
    const fault = this.lidarFault > 0;
    if (this.estop && this.mode !== "EMERGENCY_STOP") { this.resumeMode = this.mode; this.mode = "EMERGENCY_STOP"; this.path = []; this.ev(2, "ESTOP", "emergency stop"); }
    if (fault && !["SAFE_STOP", "EMERGENCY_STOP"].includes(this.mode)) { this.resumeMode = this.mode; this.mode = "SAFE_STOP"; this.path = []; this.ev(2, "SENSOR_FAULT", "sensor fault: lidar"); }
    if (!this.estop && !fault && ["SAFE_STOP", "EMERGENCY_STOP"].includes(this.mode)) { this.mode = "PAUSED"; this.ev(1, "SAFETY_RESTORED", "motion stays locked until RESUME"); }
    // battery policy
    if (this.batt < 20 && !this.charging && !this.chargeReq && ["IDLE", "NAVIGATING"].includes(this.mode) && !this._atDock()) {
      this.chargeReq = true; this.ev(1, "LOW_BATTERY", `battery ${this.batt.toFixed(0)}% below 20%, returning to charge`);
      if (this.task) { this.queue.unshift(this.task); this.task = null; }
      this._home();
    }
    if (this.mode === "CHARGING" && this.chargeReq && this.batt >= 80) { this.chargeReq = false; this.mode = "IDLE"; this.ev(0, "CHARGED", "back in service"); }
    // scheduling
    if (this.mode === "IDLE" && !this.task && this.queue.length && this.batt >= 30) {
      this.task = this.queue.shift(); this.mode = "NAVIGATING"; this.legHome = false;
      this.ev(0, "TASK_STARTED", `${this.task.id}: ${this.task.stops.join(" -> ")}`);
      this._leg(this.task.stops[this.task.index]);
    }
    if (this.dwell > 0) { this.dwell -= dt; if (this.dwell <= 0) this._nextStop(); }
    // motion
    let v = 0, w = 0;
    if (["NAVIGATING", "RETURNING"].includes(this.mode) && this.path.length && this.dwell <= 0) {
      this.replanT += dt;
      if (this.replanT > 1.0) { this.replanT = 0; const p = this.plan(this.goal.x, this.goal.y); if (p) this.path = p; }
      [v, w] = this._follow();
    }
    // safety gate with synthetic lidar distance ahead
    const ahead = this._rayDist(r.yaw, 3);
    let level = 0, limit = 0.7;
    if (this.estop) { level = 4; limit = 0; } else if (fault) { level = 3; limit = 0; }
    else if (ahead - 0.39 < 0.28 && v > 0.01) { level = 2; limit = 0; } else if (ahead - 0.39 < 1.2 && v > 0.01) { level = 1; limit = 0.7 * (0.25 + 0.75 * Math.max(0, ahead - 0.67) / 0.92); }
    // recovery like Nav2 BackUp: a protective stop that lasts more than 2 s -> back up 0.2 m and replan
    if (level === 2) this.blocked = (this.blocked || 0) + dt; else this.blocked = 0;
    if (this.blocked > 2 && !this.backup && this.path.length) {
      this.backup = 1.3; this.blocked = 0; this.ev(1, "RECOVERY", "protective stop too long - backing up 0.2 m");
    }
    if (this.backup > 0) {
      this.backup -= dt; v = -0.15; w = 0; level = Math.min(level, 1);
      if (this.backup <= 0) { this.backup = 0; if (this.goal) { const p = this.plan(this.goal.x, this.goal.y); if (p) this.path = p; } }
    }
    const vc = v < 0 ? v : Math.min(v, limit);
    const wc = level >= 3 ? 0 : w;
    this.safety = { level, limit, min: isFinite(ahead) ? Math.max(0, ahead - 0.39) : null };
    // acceleration limits
    const acc = vc > r.v ? 0.5 : level >= 3 ? 1.5 : 0.9;
    r.v += Math.max(-acc * dt, Math.min(acc * dt, vc - r.v));
    r.w += Math.max(-2 * dt, Math.min(2 * dt, wc - r.w));
    r.cmdv = vc; r.cmdw = wc;
    r.x += r.v * Math.cos(r.yaw) * dt; r.y += r.v * Math.sin(r.yaw) * dt; r.yaw = wrap(r.yaw + r.w * dt);
    this.odo += Math.abs(r.v) * dt;
    // battery
    this.charging = this._atDock() && Math.abs(r.v) < 0.03;
    const power = 46 + 78 * Math.abs(r.v) + 22 * Math.abs(r.w);
    if (this.charging) this.batt = Math.min(100, this.batt + 32 * dt * 40 / (40 * 3600) * 100 * (this.batt > 85 ? (100 - this.batt) / 15 : 1));
    else this.batt = Math.max(0, this.batt - (power / 48) * dt * 40 * this.drain / (40 * 3600) * 100);
    this.power = this.charging ? -48 * 32 : power;
    if (this.mode === "IDLE" && this.charging && this.batt < 99 && !this.queue.length) this.mode = "CHARGING";
    // trail
    const last = this.trail[this.trail.length - 1];
    if (!last || Math.hypot(last[0] - r.x, last[1] - r.y) > 0.15) { this.trail.push([+r.x.toFixed(2), +r.y.toFixed(2)]); if (this.trail.length > 1500) this.trail.shift(); }
    this.publishFast();
  }

  _follow() {
    const r = this.r;
    while (this.path.length > 1 && Math.hypot(this.path[0][0] - r.x, this.path[0][1] - r.y) < 0.6) this.path.shift();
    const goal = this.path[this.path.length - 1];
    const dg = Math.hypot(goal[0] - r.x, goal[1] - r.y);
    if (dg < 0.15) {
      const yawGoal = this.goal.yaw;
      const e = wrap(yawGoal - r.yaw);
      if (Math.abs(e) > 0.15) return [0, Math.sign(e) * Math.min(1.0, Math.abs(e) * 2 + 0.2)];
      this.path = []; this._arrived(); return [0, 0];
    }
    const la = this.path.find((p) => Math.hypot(p[0] - r.x, p[1] - r.y) > 0.8) || goal;
    const e = wrap(Math.atan2(la[1] - r.y, la[0] - r.x) - r.yaw);
    if (Math.abs(e) > 0.6) return [0, Math.sign(e) * 1.0];
    const v = Math.min(0.7, 0.25 + dg * 0.6) * (1 - Math.min(0.7, Math.abs(e)));
    return [v, 2.2 * e];
  }

  _arrived() {
    if (this.legHome) {
      this.legHome = false; this.ev(0, "DOCKED", "arrived at the charging dock");
      this.mode = this.chargeReq || this.batt < 80 ? "CHARGING" : "IDLE"; this.chargeReq = this.mode === "CHARGING"; this.target = null; return;
    }
    const task = this.task; if (!task) return;
    task.dist += this.legLen || 0;
    this.ev(0, "ARRIVED", `${task.id} reached ${task.stops[task.index]} (${task.index + 1}/${task.stops.length})`);
    task.index++; this.dwell = 3; this.message = "loading / unloading";
  }

  _nextStop() {
    const task = this.task; if (!task) return;
    if (task.index < task.stops.length) { this._leg(task.stops[task.index]); return; }
    this.done++; this.ev(0, "TASK_DONE", `${task.id} delivered in ${(this.t - task.t0).toFixed(0)} s, ${task.dist.toFixed(1)} m`);
    this.emit("delivery_result", { success: true, stops: task.stops.length, distance: task.dist, duration: this.t - task.t0, error: "", message: "succeeded" });
    this.task = null; this.target = null;
    if (task.return_home) this._home(); else this.mode = "IDLE";
  }

  _atDock() { const d = this.stations.HOME_DOCK; return Math.hypot(this.r.x - d.x, this.r.y - d.y) < 0.3; }

  _forklift(dt) {
    const f = this.fork, route = this.L.forklift_route;
    if (!f.enabled) { f.state = "parked"; return; }
    if (Math.hypot(this.r.x - f.x, this.r.y - f.y) < 3) { f.state = "yielding"; return; }
    if (f.wait > 0) { f.wait -= dt; f.state = "loading"; return; }
    const [tx, ty] = route[f.target];
    const d = Math.hypot(tx - f.x, ty - f.y);
    if (d < 0.25) { f.target = (f.target + 1) % route.length; f.wait = 6; return; }
    const e = wrap(Math.atan2(ty - f.y, tx - f.x) - f.yaw);
    f.state = "driving";
    if (Math.abs(e) > 0.35) f.yaw = wrap(f.yaw + Math.sign(e) * 0.5 * dt);
    else { const v = Math.min(0.6, 0.4 * d + 0.1); f.x += v * Math.cos(f.yaw) * dt; f.y += v * Math.sin(f.yaw) * dt; f.yaw = wrap(f.yaw + 1.2 * e * dt); }
  }

  _hit(x, y) {
    const c = Math.floor((x - this.ox) / RES), rr = Math.floor((y - this.oy) / RES);
    if (c < 0 || rr < 0 || c >= this.w || rr >= this.h) return true;
    if (this.occ[rr * this.w + c] === 100) return true;
    if (this.cart && Math.abs(x - this.cart.x) < 0.6 && Math.abs(y - this.cart.y) < 0.45) return true;
    const f = this.fork;
    const lx = (x - f.x) * Math.cos(f.yaw) + (y - f.y) * Math.sin(f.yaw), ly = -(x - f.x) * Math.sin(f.yaw) + (y - f.y) * Math.cos(f.yaw);
    if (lx > -1.15 && lx < 1.85 && Math.abs(ly) < 0.53) return true;
    for (const d of this.L.doors) if (!this.doors[d.name].open && Math.abs(x - d.x - 0.14) < 0.05 && Math.abs(y - d.y) < d.width / 2) return true;
    return false;
  }

  _rayDist(angle, max) {
    const r = this.r; const ox = r.x + 0.27 * Math.cos(r.yaw), oy = r.y + 0.27 * Math.sin(r.yaw);
    let best = Infinity;
    for (const off of [-0.32, 0, 0.32]) {
      const sx = ox - Math.sin(r.yaw) * off, sy = oy + Math.cos(r.yaw) * off;
      for (let d = 0.12; d < max; d += 0.05) if (this._hit(sx + Math.cos(angle) * d, sy + Math.sin(angle) * d)) { best = Math.min(best, d + 0.27); break; }
    }
    return best;
  }

  // ------------------------------------------------------------ publishing
  publishFast() {
    const r = this.r;
    this.emit("status", { t: this.t, x: r.x, y: r.y, yaw: r.yaw, localized: true, loc_err: 0.03, v: r.v, w: r.w, cmd_v: r.cmdv,
      cmd_w: r.cmdw, odometer: this.odo, battery: this.batt, voltage: 39 + 15.5 * this.batt / 100, current: this.power / 48, power: this.power,
      charging: this.charging, mode: MODES.indexOf(this.mode), mode_name: this.mode, task_id: this.task?.id || "", target: this.target || "",
      progress: this._progress(), remaining: this.path.length ? pathLen([[r.x, r.y], ...this.path]) : 0, completed: this.done, failed: this.failed,
      safety: this.safety.level, safety_reason: "", speed_limit: this.safety.limit, min_dist: this.safety.min });
    this.emit("safety", { level: this.safety.level, name: ["OK", "WARNING", "PROTECTIVE_STOP", "SENSOR_FAULT", "EMERGENCY_STOP"][this.safety.level],
      limit: this.safety.limit, min_dist: this.safety.min, estop: this.estop, lidar_ok: this.lidarFault <= 0 });
    if (this.t - this.lastScan > 0.25) { this.lastScan = this.t; this._scan(); }
  }

  _progress() {
    const task = this.task; if (!task) return 0;
    const rem = this.path.length ? pathLen([[this.r.x, this.r.y], ...this.path]) : 0;
    const leg = this.dwell > 0 ? 0 : this.legLen ? Math.max(0, 1 - rem / this.legLen) : 0;
    return Math.min(1, (task.index + leg) / task.stops.length);
  }

  _scan() {
    if (this.lidarFault > 0) return;
    const r = this.r, pts = [], obst = [];
    const ox = r.x + 0.27 * Math.cos(r.yaw), oy = r.y + 0.27 * Math.sin(r.yaw);
    for (let i = 0; i < 180; i++) {
      const a = r.yaw + (i / 180) * Math.PI * 2;
      for (let d = 0.15; d < 12; d += 0.08) {
        const x = ox + Math.cos(a) * d, y = oy + Math.sin(a) * d;
        if (this._hit(x, y)) {
          pts.push([+x.toFixed(2), +y.toFixed(2)]);
          const c = Math.floor((x - this.ox) / RES), rr = Math.floor((y - this.oy) / RES);
          if (this.occ[rr * this.w + c] !== 100 && c > 0 && rr > 0) obst.push([x, y]);
          break;
        }
      }
    }
    const clusters = [];
    for (const [x, y] of obst) {
      const c = clusters.find((k) => Math.hypot(k.x - x, k.y - y) < 1.2);
      if (c) { c.pts.push([x, y]); c.x = c.pts.reduce((s, p) => s + p[0], 0) / c.pts.length; c.y = c.pts.reduce((s, p) => s + p[1], 0) / c.pts.length; }
      else clusters.push({ x, y, pts: [[x, y]] });
    }
    const obstacles = clusters.filter((c) => c.pts.length > 1).map((c) => {
      const xs = c.pts.map((p) => p[0]), ys = c.pts.map((p) => p[1]);
      return { x: c.x, y: c.y, w: Math.max(...xs) - Math.min(...xs) + 0.1, h: Math.max(...ys) - Math.min(...ys) + 0.1, n: c.pts.length };
    });
    this.emit("scan", { origin: [ox, oy], points: pts, obstacles });
    this.emit("plan", { points: this.path.length ? [[r.x, r.y], ...this.path] : [] });
  }

  publishSlow() {
    this.emit("trail", { points: this.trail });
    const task = this.task;
    this.emit("mission", { mode: MODES.indexOf(this.mode), mode_name: this.mode, message: this.message,
      task: task ? { id: task.id, stops: task.stops, index: task.index, return_home: task.return_home, source: task.source } : null,
      target: this.target || "", progress: this._progress(), remaining: this.path.length ? pathLen([[this.r.x, this.r.y], ...this.path]) : 0,
      eta: this.path.length ? pathLen(this.path) / 0.55 : 0, completed: this.done, failed: this.failed, queue: this.queue.length, recoveries: 0 });
    this.emit("sim", { doors: this.doors, forklift: { ...this.fork, state: this.fork.state }, cart: this.cart, faults: {} });
    this.emit("heartbeat", { sim_time: this.t });
    this.emit("diagnostics", { items: [
      { name: "node demo_simulator", level: 0, message: "browser", values: {} },
      { name: "host", level: 0, message: "browser demo", values: { real_time_factor: "1.00", cpu_percent: "-", memory_percent: "-" } }] });
  }
}

const MODES = ["IDLE", "NAVIGATING", "PAUSED", "RETURNING", "CHARGING", "EMERGENCY_STOP", "SAFE_STOP", "ERROR"];
const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const pathLen = (p) => p.reduce((s, q, i) => (i ? s + Math.hypot(q[0] - p[i - 1][0], q[1] - p[i - 1][1]) : 0), 0);

class MinHeap {
  constructor() { this.k = []; this.p = []; }
  get size() { return this.k.length; }
  push(k, p) {
    this.k.push(k); this.p.push(p); let i = this.k.length - 1;
    while (i > 0) { const j = (i - 1) >> 1; if (this.p[j] <= this.p[i]) break; this._sw(i, j); i = j; }
  }
  pop() {
    const top = this.k[0], lk = this.k.pop(), lp = this.p.pop();
    if (this.k.length) {
      this.k[0] = lk; this.p[0] = lp; let i = 0;
      for (;;) { const l = 2 * i + 1, r = l + 1; let m = i;
        if (l < this.k.length && this.p[l] < this.p[m]) m = l; if (r < this.k.length && this.p[r] < this.p[m]) m = r;
        if (m === i) break; this._sw(i, m); i = m; }
    }
    return top;
  }
  _sw(a, b) { [this.k[a], this.k[b]] = [this.k[b], this.k[a]]; [this.p[a], this.p[b]] = [this.p[b], this.p[a]]; }
}
