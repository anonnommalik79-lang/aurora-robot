// Interactive 2D map of the warehouse: occupancy grid + live robot state.
import { fitCanvas } from "./widgets.js?v=101";

const KIND_COLOR = { dock: "#2fd27c", pickup: "#19b6ff", dropoff: "#ffb020", restricted: "#ff4d4f", waypoint: "#c0c8d2" };
const MODE_COLOR = { 0: "#2fd27c", 1: "#19b6ff", 2: "#ffb020", 3: "#19b6ff", 4: "#2fd27c", 5: "#ff3b3b", 6: "#ff3b3b", 7: "#ff3b3b" };

export class MapView {
  constructor(canvas, layout, { onStation } = {}) {
    this.c = canvas;
    this.layout = layout;
    this.onStation = onStation;
    this.layers = { zones: true, scan: true, plan: true, trail: true, obstacles: true };
    this.follow = false;
    this.grid = null;
    this.cx = 0; this.cy = 0; this.scale = 30;
    this.robot = null;          // interpolated pose
    this.hover = null;
    this.selected = new Set();
    this._fitted = false;
    this._bindInput();
  }

  setGrid(g) {
    // g: {width, height, resolution, origin:[x,y], cells: Uint8Array (0 free, 100 occ, 255 unknown)}
    const off = document.createElement("canvas");
    off.width = g.width; off.height = g.height;
    const ctx = off.getContext("2d");
    const img = ctx.createImageData(g.width, g.height);
    for (let r = 0; r < g.height; r++) {
      for (let c = 0; c < g.width; c++) {
        const v = g.cells[r * g.width + c];
        const o = ((g.height - 1 - r) * g.width + c) * 4;
        let col;
        if (v === 255 || v === -1) col = [9, 12, 16, 255];
        else if (v >= 50) col = [118, 132, 150, 255];
        else col = [24, 31, 39, 255];
        img.data[o] = col[0]; img.data[o + 1] = col[1]; img.data[o + 2] = col[2]; img.data[o + 3] = col[3];
      }
    }
    ctx.putImageData(img, 0, 0);
    this.grid = { ...g, canvas: off };
  }

  fit() {
    const [w, h] = fitCanvas(this.c);
    const [x0, x1] = this.layout.hall.x, [y0, y1] = this.layout.hall.y;
    this.cx = (x0 + x1) / 2; this.cy = (y0 + y1) / 2;
    this.scale = Math.min(w / (x1 - x0 + 2.5), h / (y1 - y0 + 3));
    this._fitted = true;
  }

  zoom(f, px, py) {
    const [w, h] = [this.c.width, this.c.height];
    const before = this.toWorld(px ?? w / 2, py ?? h / 2);
    this.scale = Math.max(6, Math.min(260, this.scale * f));
    const after = this.toWorld(px ?? w / 2, py ?? h / 2);
    this.cx += before[0] - after[0]; this.cy += before[1] - after[1];
  }

  toScreen(x, y) { return [(x - this.cx) * this.scale + this.c.width / 2, this.c.height / 2 - (y - this.cy) * this.scale]; }
  toWorld(sx, sy) { return [(sx - this.c.width / 2) / this.scale + this.cx, (this.c.height / 2 - sy) / this.scale + this.cy]; }

  _bindInput() {
    let drag = null;
    const pos = (e) => { const r = this.c.getBoundingClientRect(); const d = this.c.width / r.width; return [(e.clientX - r.left) * d, (e.clientY - r.top) * d]; };
    this.c.addEventListener("wheel", (e) => { e.preventDefault(); const [x, y] = pos(e); this.zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, x, y); }, { passive: false });
    this.c.addEventListener("mousedown", (e) => { drag = { p: pos(e), cx: this.cx, cy: this.cy, moved: false }; });
    window.addEventListener("mouseup", (e) => {
      if (drag && !drag.moved) {
        const st = this._stationAt(pos(e));
        if (st && this.onStation) this.onStation(st.name);
      }
      drag = null;
    });
    this.c.addEventListener("mousemove", (e) => {
      const p = pos(e);
      this.hover = this._stationAt(p);
      this.c.style.cursor = this.hover ? "pointer" : "grab";
      this.mouseWorld = this.toWorld(...p);
      if (!drag) return;
      const dx = p[0] - drag.p[0], dy = p[1] - drag.p[1];
      if (Math.abs(dx) + Math.abs(dy) > 4) { drag.moved = true; this.follow = false; }
      this.cx = drag.cx - dx / this.scale; this.cy = drag.cy + dy / this.scale;
    });
  }

  _stationAt([sx, sy]) {
    for (const s of this.layout.stations) {
      const [x, y] = this.toScreen(s.x, s.y);
      if (Math.hypot(sx - x, sy - y) < Math.max(10, 0.4 * this.scale)) return s;
    }
    return null;
  }

  draw(S, now) {
    const ctx = this.c.getContext("2d");
    const [w, h] = fitCanvas(this.c);
    if (!this._fitted) this.fit();
    const st = S.status;
    if (st) {
      if (!this.robot) this.robot = { x: st.x, y: st.y, yaw: st.yaw };
      const k = 0.25;
      this.robot.x += (st.x - this.robot.x) * k;
      this.robot.y += (st.y - this.robot.y) * k;
      let dy = st.yaw - this.robot.yaw; dy = Math.atan2(Math.sin(dy), Math.cos(dy));
      this.robot.yaw += dy * k;
      if (this.follow) { this.cx += (this.robot.x - this.cx) * 0.12; this.cy += (this.robot.y - this.cy) * 0.12; }
    }
    ctx.fillStyle = "#0a0d11"; ctx.fillRect(0, 0, w, h);
    this._gridLines(ctx, w, h);
    if (this.grid) {
      const g = this.grid;
      const [sx, sy] = this.toScreen(g.origin[0], g.origin[1] + g.height * g.resolution);
      ctx.imageSmoothingEnabled = this.scale < 20;
      ctx.drawImage(g.canvas, sx, sy, g.width * g.resolution * this.scale, g.height * g.resolution * this.scale);
    }
    if (this.layers.zones) this._zones(ctx);
    this._blocksLabels(ctx);
    this._doors(ctx, S.sim);
    if (this.layers.trail && S.trail?.length) this._polyline(ctx, S.trail, "#2fd27c", 2.2, 0.75);
    if (this.layers.plan && S.plan?.length) this._plan(ctx, S.plan, now);
    this._stations(ctx, S, now);
    if (S.sim?.forklift) this._forklift(ctx, S.sim.forklift);
    if (this.layers.scan && S.scan) this._scan(ctx, S.scan);
    if (this.layers.obstacles && S.scan?.obstacles) this._obstacles(ctx, S.scan.obstacles, now);
    if (this.robot) this._robot(ctx, S, now);
  }

  _gridLines(ctx, w, h) {
    ctx.strokeStyle = "#11161c"; ctx.lineWidth = 1;
    const step = this.scale >= 25 ? 1 : 5;
    const [x0, y1] = this.toWorld(0, 0), [x1, y0] = this.toWorld(w, h);
    ctx.beginPath();
    for (let x = Math.floor(x0 / step) * step; x <= x1; x += step) { const [sx] = this.toScreen(x, 0); ctx.moveTo(sx, 0); ctx.lineTo(sx, h); }
    for (let y = Math.floor(y0 / step) * step; y <= y1; y += step) { const [, sy] = this.toScreen(0, y); ctx.moveTo(0, sy); ctx.lineTo(w, sy); }
    ctx.stroke();
  }

  _zones(ctx) {
    for (const z of this.layout.zones) {
      const [ax, ay] = this.toScreen(z.x0, z.y1), [bx, by] = this.toScreen(z.x1, z.y0);
      ctx.fillStyle = z.color + "14"; ctx.fillRect(ax, ay, bx - ax, by - ay);
      ctx.strokeStyle = z.color + "70"; ctx.setLineDash([6, 5]); ctx.lineWidth = 1.2;
      ctx.strokeRect(ax, ay, bx - ax, by - ay); ctx.setLineDash([]);
      if (this.scale > 14) {
        ctx.fillStyle = z.color + "cc"; ctx.font = `600 ${Math.max(10, this.scale * 0.36)}px Bahnschrift, sans-serif`;
        ctx.textAlign = "left"; ctx.fillText(z.name, ax + 6, ay + Math.max(12, this.scale * 0.45));
      }
    }
  }

  _blocksLabels(ctx) {
    if (this.scale < 16) return;
    ctx.fillStyle = "#c9d3de"; ctx.textAlign = "center";
    ctx.font = `600 ${Math.max(9, this.scale * 0.3)}px Bahnschrift, sans-serif`;
    for (const b of this.layout.blocks) {
      if (!b.name.startsWith("rack_")) continue;
      const [x, y] = this.toScreen((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2);
      ctx.fillText(b.name.slice(5).toUpperCase(), x, y + 4);
    }
  }

  _doors(ctx, sim) {
    for (const d of this.layout.doors) {
      const open = sim?.doors?.[d.name]?.open;
      const [ax, ay] = this.toScreen(d.x, d.y + d.width / 2), [bx, by] = this.toScreen(d.x, d.y - d.width / 2);
      ctx.strokeStyle = open ? "#2fd27c" : "#ffb020"; ctx.lineWidth = Math.max(3, this.scale * 0.12);
      ctx.setLineDash(open ? [4, 6] : []);
      ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke(); ctx.setLineDash([]);
      if (this.scale > 12) {
        ctx.fillStyle = open ? "#2fd27c" : "#ffb020"; ctx.font = `600 ${Math.max(9, this.scale * 0.28)}px Bahnschrift, sans-serif`;
        ctx.textAlign = "left"; ctx.fillText(d.name.slice(5).toUpperCase(), ax + 6, (ay + by) / 2 + 4);
      }
    }
  }

  _polyline(ctx, pts, color, width, alpha = 1) {
    if (pts.length < 2) return;
    ctx.globalAlpha = alpha; ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineJoin = "round"; ctx.lineCap = "round";
    ctx.beginPath();
    pts.forEach((p, i) => { const [x, y] = this.toScreen(p[0], p[1]); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
    ctx.stroke(); ctx.globalAlpha = 1;
  }

  _plan(ctx, pts, now) {
    ctx.shadowColor = "#19b6ff"; ctx.shadowBlur = 12;
    this._polyline(ctx, pts, "#19b6ff", Math.max(2.5, this.scale * 0.08));
    ctx.shadowBlur = 0;
    ctx.setLineDash([2, 14]); ctx.lineDashOffset = -((now / 40) % 16);
    this._polyline(ctx, pts, "#e8f7ff", 2.2);
    ctx.setLineDash([]);
    const g = pts[pts.length - 1];
    const [x, y] = this.toScreen(g[0], g[1]);
    const r = Math.max(6, this.scale * 0.35) * (1 + 0.15 * Math.sin(now / 200));
    ctx.strokeStyle = "#19b6ff"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
  }

  _stations(ctx, S, now) {
    const target = S.mission?.target || S.status?.target;
    for (const s of this.layout.stations) {
      const [x, y] = this.toScreen(s.x, s.y);
      const col = KIND_COLOR[s.kind] || "#c0c8d2";
      const r = Math.max(5, this.scale * 0.26);
      const isTarget = s.name === target;
      if (isTarget) {
        const pr = r * (1.6 + 0.4 * Math.sin(now / 180));
        ctx.strokeStyle = col; ctx.globalAlpha = 0.5; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, pr, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
      }
      ctx.fillStyle = "#0b0f14"; ctx.strokeStyle = col; ctx.lineWidth = this.selected.has(s.name) || this.hover === s ? 3 : 1.8;
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x, y, r * 0.38, 0, Math.PI * 2); ctx.fill();
      if (this.scale > 11) {
        ctx.font = `600 ${Math.max(9.5, this.scale * 0.3)}px Bahnschrift, sans-serif`; ctx.textAlign = "center";
        const label = s.name.replace("_", " ");
        const tw = ctx.measureText(label).width + 10;
        ctx.fillStyle = "rgba(9,12,16,.82)"; ctx.fillRect(x - tw / 2, y - r - 21, tw, 16);
        ctx.fillStyle = isTarget ? "#fff" : col; ctx.fillText(label, x, y - r - 9);
      }
    }
  }

  _scan(ctx, scan) {
    const [ox, oy] = this.toScreen(scan.origin[0], scan.origin[1]);
    ctx.fillStyle = "rgba(25,182,255,0.05)";
    ctx.beginPath(); ctx.moveTo(ox, oy);
    scan.points.forEach((p) => { const [x, y] = this.toScreen(p[0], p[1]); ctx.lineTo(x, y); });
    ctx.closePath(); ctx.fill();
    ctx.fillStyle = "#ff4d4f";
    const s = Math.max(1.6, this.scale * 0.055);
    for (const p of scan.points) { const [x, y] = this.toScreen(p[0], p[1]); ctx.fillRect(x - s / 2, y - s / 2, s, s); }
  }

  _obstacles(ctx, obs, now) {
    for (const o of obs) {
      const [x, y] = this.toScreen(o.x, o.y);
      const w = Math.max(10, o.w * this.scale + 8), h = Math.max(10, o.h * this.scale + 8);
      ctx.strokeStyle = "#ffb020"; ctx.lineWidth = 2;
      ctx.globalAlpha = 0.6 + 0.4 * Math.sin(now / 150);
      ctx.strokeRect(x - w / 2, y - h / 2, w, h);
      ctx.globalAlpha = 1;
      ctx.fillStyle = "rgba(255,176,32,.14)"; ctx.fillRect(x - w / 2, y - h / 2, w, h);
    }
  }

  _forklift(ctx, f) {
    ctx.save();
    const [x, y] = this.toScreen(f.x, f.y);
    ctx.translate(x, y); ctx.rotate(-f.yaw);
    const s = this.scale;
    ctx.fillStyle = "rgba(255,138,30,.25)"; ctx.strokeStyle = "#ff8a1e"; ctx.lineWidth = 1.5;
    ctx.fillRect(-1.15 * s, -0.53 * s, 1.85 * s, 1.06 * s); ctx.strokeRect(-1.15 * s, -0.53 * s, 1.85 * s, 1.06 * s);
    ctx.fillRect(0.7 * s, -0.4 * s, 1.15 * s, 0.8 * s);
    ctx.restore();
    if (s > 12) {
      ctx.fillStyle = "#ff8a1e"; ctx.font = `600 ${Math.max(9, s * 0.27)}px Bahnschrift, sans-serif`; ctx.textAlign = "center";
      ctx.fillText(`FORKLIFT · ${f.state || ""}`.toUpperCase(), x, y - 0.9 * s);
    }
  }

  _robot(ctx, S, now) {
    const r = this.robot, s = this.scale;
    const st = S.status || {};
    const col = MODE_COLOR[st.mode] ?? "#19b6ff";
    const [x, y] = this.toScreen(r.x, r.y);
    // safety field (warning zone) projected in front of the robot
    const safety = S.safety;
    if (safety && Math.abs(st.v || 0) > 0.02) {
      ctx.save(); ctx.translate(x, y); ctx.rotate(-r.yaw);
      const warn = 1.2 * s, stop = 0.28 * s, hw = 0.35 * s;
      ctx.fillStyle = "rgba(255,176,32,.10)"; ctx.fillRect(0.39 * s, -hw, warn, hw * 2);
      ctx.fillStyle = "rgba(255,59,59,.18)"; ctx.fillRect(0.39 * s, -hw, stop, hw * 2);
      ctx.restore();
    }
    // halo
    const halo = ctx.createRadialGradient(x, y, 0, x, y, 1.4 * s);
    halo.addColorStop(0, col + "55"); halo.addColorStop(1, col + "00");
    ctx.fillStyle = halo; ctx.beginPath(); ctx.arc(x, y, 1.4 * s, 0, Math.PI * 2); ctx.fill();
    ctx.save(); ctx.translate(x, y); ctx.rotate(-r.yaw);
    const L = 0.78 * s, W = 0.58 * s;
    ctx.fillStyle = "#e8edf2"; ctx.strokeStyle = col; ctx.lineWidth = 2;
    roundRect(ctx, -L / 2, -W / 2, L, W, 0.08 * s); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#1b2027"; roundRect(ctx, 0.17 * s, -W / 2 + 2, 0.2 * s, W - 4, 0.04 * s); ctx.fill();
    ctx.fillStyle = col; ctx.shadowColor = col; ctx.shadowBlur = 10;
    ctx.beginPath(); ctx.arc(0.27 * s, 0, Math.max(2.5, 0.06 * s), 0, Math.PI * 2); ctx.fill(); ctx.shadowBlur = 0;
    ctx.fillStyle = "#11151a"; ctx.fillRect(-0.36 * s, -W / 2 - 2, 0.06 * s, W + 4);
    ctx.restore();
    // velocity vector
    const v = st.v || 0;
    if (Math.abs(v) > 0.03) {
      const len = v * 2.2 * s;
      ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(r.yaw) * len, y - Math.sin(r.yaw) * len); ctx.stroke();
    }
    if (s > 10) {
      ctx.font = `700 ${Math.max(10, s * 0.3)}px Bahnschrift, sans-serif`; ctx.textAlign = "center";
      ctx.fillStyle = "#fff"; ctx.fillText("AURORA-01", x, y + 0.75 * s + 10);
    }
  }
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
}

export { KIND_COLOR };
