// Gauges and time-series charts drawn on canvas (no external libraries).

const DPR = () => Math.min(2, window.devicePixelRatio || 1);

export function fitCanvas(canvas) {
  const r = canvas.getBoundingClientRect();
  const w = Math.max(10, Math.round(r.width * DPR()));
  const h = Math.max(10, Math.round(r.height * DPR()));
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  return [w, h];
}

export function drawGauge(canvas, { value, max = 1, text, sub, color = "#19b6ff", marker = null, ring = false }) {
  const ctx = canvas.getContext("2d");
  const [w, h] = fitCanvas(canvas);
  ctx.clearRect(0, 0, w, h);
  const cx = w / 2, cy = ring ? h * 0.5 : h * 0.62, r = Math.min(w * 0.4, ring ? h * 0.42 : h * 0.55);
  const a0 = ring ? -Math.PI / 2 : Math.PI * 0.8, span = ring ? Math.PI * 2 : Math.PI * 1.4;
  const f = Math.max(0, Math.min(1, value / max));
  ctx.lineCap = "round";
  ctx.lineWidth = r * 0.17;
  ctx.strokeStyle = "#1c2530";
  ctx.beginPath(); ctx.arc(cx, cy, r, a0, a0 + span); ctx.stroke();
  if (f > 0.001) {
    const grad = ctx.createLinearGradient(cx - r, cy, cx + r, cy);
    grad.addColorStop(0, color + "88"); grad.addColorStop(1, color);
    ctx.strokeStyle = grad;
    ctx.shadowColor = color; ctx.shadowBlur = 12 * DPR();
    ctx.beginPath(); ctx.arc(cx, cy, r, a0, a0 + span * f); ctx.stroke();
    ctx.shadowBlur = 0;
  }
  if (marker !== null && marker !== undefined) {
    const am = a0 + span * Math.max(0, Math.min(1, marker / max));
    ctx.strokeStyle = "#ffb020"; ctx.lineWidth = 3 * DPR(); ctx.lineCap = "butt";
    ctx.beginPath();
    ctx.moveTo(cx + Math.cos(am) * (r - r * 0.17), cy + Math.sin(am) * (r - r * 0.17));
    ctx.lineTo(cx + Math.cos(am) * (r + r * 0.17), cy + Math.sin(am) * (r + r * 0.17));
    ctx.stroke();
  }
  ctx.fillStyle = "#eef2f6";
  ctx.textAlign = "center";
  ctx.font = `700 ${Math.round(r * 0.46)}px Bahnschrift, Segoe UI, sans-serif`;
  ctx.fillText(text, cx, cy + (ring ? r * 0.12 : -r * 0.02));
  if (sub) {
    ctx.fillStyle = "#8a96a4";
    ctx.font = `${Math.round(r * 0.24)}px Bahnschrift, Segoe UI, sans-serif`;
    ctx.fillText(sub, cx, cy + (ring ? r * 0.45 : r * 0.36));
  }
}

export class TimeChart {
  constructor(canvas, series, { window = 60, yMin = 0, yMax = null, right = null } = {}) {
    this.canvas = canvas;
    this.series = series;          // [{key, color, width, fill, axis:'right'}]
    this.window = window;
    this.yMin = yMin;
    this.yMax = yMax;
    this.right = right;            // {min, max} for right axis series
    this.data = [];                // [{t, key: value...}]
  }

  push(sample) {
    this.data.push(sample);
    const tMin = sample.t - this.window - 2;
    while (this.data.length && this.data[0].t < tMin) this.data.shift();
  }

  draw() {
    const c = this.canvas, ctx = c.getContext("2d");
    const [w, h] = fitCanvas(c);
    const d = DPR();
    ctx.clearRect(0, 0, w, h);
    const pad = { l: 34 * d, r: (this.right ? 30 : 8) * d, t: 6 * d, b: 16 * d };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    const left = this.series.filter((s) => s.axis !== "right");
    let yMax = this.yMax;
    if (yMax === null) {
      yMax = 0.1;
      for (const p of this.data) for (const s of left) if (p[s.key] != null) yMax = Math.max(yMax, p[s.key]);
      yMax *= 1.15;
    }
    const yMin = this.yMin;
    const tEnd = this.data.length ? this.data[this.data.length - 1].t : 0;
    const tStart = tEnd - this.window;
    ctx.strokeStyle = "#1b222b"; ctx.lineWidth = 1;
    ctx.fillStyle = "#5f6b79"; ctx.font = `${10 * d}px Bahnschrift, Segoe UI, sans-serif`; ctx.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + ph - (ph * i) / 4;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(pad.l + pw, y); ctx.stroke();
      ctx.fillText(formatTick(yMin + ((yMax - yMin) * i) / 4), pad.l - 5 * d, y + 3 * d);
      if (this.right) {
        ctx.textAlign = "left";
        ctx.fillText(formatTick(this.right.min + ((this.right.max - this.right.min) * i) / 4), pad.l + pw + 5 * d, y + 3 * d);
        ctx.textAlign = "right";
      }
    }
    ctx.textAlign = "center";
    for (let s = 0; s <= this.window; s += 15) {
      const x = pad.l + (pw * (this.window - s)) / this.window;
      ctx.fillText(s ? `-${s}s` : "now", x, h - 3 * d);
    }
    if (this.data.length < 2) return;
    for (const s of this.series) {
      const [lo, hi] = s.axis === "right" ? [this.right.min, this.right.max] : [yMin, yMax];
      ctx.beginPath();
      let started = false;
      for (const p of this.data) {
        const v = p[s.key];
        if (v == null) continue;
        const x = pad.l + ((p.t - tStart) / this.window) * pw;
        const y = pad.t + ph - ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * ph;
        if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = s.color; ctx.lineWidth = (s.width || 1.6) * d;
      if (s.dash) ctx.setLineDash(s.dash.map((v) => v * d)); else ctx.setLineDash([]);
      ctx.shadowColor = s.color; ctx.shadowBlur = s.glow ? 8 * d : 0;
      ctx.stroke();
      ctx.shadowBlur = 0; ctx.setLineDash([]);
      if (s.fill && started) {
        ctx.lineTo(pad.l + pw, pad.t + ph); ctx.lineTo(pad.l + ((this.data[0].t - tStart) / this.window) * pw, pad.t + ph);
        ctx.closePath();
        const g = ctx.createLinearGradient(0, pad.t, 0, pad.t + ph);
        g.addColorStop(0, s.color + "40"); g.addColorStop(1, s.color + "00");
        ctx.fillStyle = g; ctx.fill();
      }
    }
  }
}

function formatTick(v) {
  const a = Math.abs(v);
  if (a >= 100) return v.toFixed(0);
  if (a >= 10) return v.toFixed(0);
  return v.toFixed(1);
}
