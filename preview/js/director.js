// Frame-exact recording of the 3D preview for the demo video.
// Every frame advances the demo model by exactly 1/30 s, is rendered at 1920x1080
// with a telemetry overlay and posted to tools/video/frame_server.py.
const W = 1920, H = 1080, DT = 1 / 30;

export async function runDirector(ctx) {
  const { THREE, camera, composer, renderer, sim, S, layout, ros, frame, setCam } = ctx;
  setCam("director");
  const out = document.createElement("canvas");
  out.width = W; out.height = H;
  const g = out.getContext("2d");
  const segs = [];
  let n = 0;
  const v = (x, y, z) => ros(x, y, z);
  const camPos = new THREE.Vector3(), camTgt = new THREE.Vector3();
  let snap = true;

  const R = () => ({ x: ctx.robot.position.x, y: -ctx.robot.position.z, yaw: ctx.robot.rotation.y });
  const st = () => S.status || {};
  const speed = () => Math.abs(st().v || 0);
  const ease = (u) => u * u * (3 - 2 * u);

  function place(pos, tgt, k = 1) {
    if (snap || k >= 1) { camPos.copy(pos); camTgt.copy(tgt); snap = false; }
    else { camPos.lerp(pos, k); camTgt.lerp(tgt, k); }
    camera.position.copy(camPos);
    camera.up.set(0, 1, 0);
    camera.lookAt(camTgt);
  }
  const fov = (f) => { camera.fov = f; camera.updateProjectionMatrix(); };
  const inside = (x, y) => [Math.max(-14.4, Math.min(14.4, x)), Math.max(-9.5, Math.min(9.5, y))];

  const RESUME = parseInt(new URLSearchParams(location.search).get("resume") || "0", 10);
  async function upload() {
    const blob = await new Promise((r) => out.toBlob(r, "image/jpeg", 0.9));
    for (let attempt = 0; attempt < 60; attempt++) {
      try {
        const r = await fetch(`/frame/main/${n}`, { method: "POST", body: blob });
        if (r.ok) return;
      } catch (e) { /* network hiccup: retry */ }
      await new Promise((res) => setTimeout(res, 500));
    }
    throw new Error(`frame ${n} could not be uploaded`);
  }

  function hud(label) {
    g.drawImage(renderer.domElement, 0, 0, W, H);
    const s = st();
    g.save();
    g.fillStyle = "rgba(8,11,15,0.62)";
    rr(g, 48, H - 178, 600, 130, 16); g.fill();
    g.fillStyle = "#19b6ff"; g.fillRect(48, H - 178, 6, 130);
    g.font = "600 20px Bahnschrift, Segoe UI"; g.fillStyle = "#8a96a4";
    g.fillText("AURORA-01  ·  LIVE TELEMETRY", 74, H - 144);
    const mode = (s.mode_name || "IDLE").replace("_", " ");
    const col = { IDLE: "#2fd27c", CHARGING: "#2fd27c", NAVIGATING: "#19b6ff", RETURNING: "#19b6ff", PAUSED: "#ffb020" }[s.mode_name] || "#ff3b3b";
    g.font = "700 38px Bahnschrift, Segoe UI"; g.fillStyle = col;
    g.fillText(mode, 74, H - 100);
    g.font = "600 22px Bahnschrift, Segoe UI"; g.fillStyle = "#eef2f6";
    const safety = ["OK", "WARNING", "STOP", "SENSOR FAULT", "E-STOP"][s.safety || 0];
    g.fillText(`${(Math.abs(s.v || 0)).toFixed(2)} m/s    ${(s.battery ?? 100).toFixed(0)} %    SAFETY ${safety}`, 74, H - 64);
    g.font = "600 18px Bahnschrift, Segoe UI"; g.fillStyle = "rgba(255,255,255,0.5)"; g.textAlign = "right";
    g.fillText("3D PREVIEW · three.js · browser demo model", W - 48, 56);
    g.restore();
  }

  // rec: seconds actually rendered; the rest of the phase is simulated without rendering (fast-forward)
  async function shoot(name, maxT, cam, { onStart, until, minT = 0, at = [], rec = Infinity } = {}) {
    const start = n;
    let t = 0;
    if (onStart) await onStart();
    const timed = at.map((a) => ({ ...a, done: false }));
    while (t < maxT) {
      for (const a of timed) if (!a.done && t >= a.t) { a.done = true; await a.fn(); }
      frame(DT);
      if (t < rec) {
        cam(t, maxT);
        if (n >= RESUME) {            // frames before RESUME were already recorded by an identical run
          composer.render(DT);
          hud(name);
          await upload();
        }
        n++;
      }
      t += DT;
      if (t >= minT && until && until()) break;
    }
    segs.push({ name, start, end: n, seconds: +(t.toFixed(2)) });
  }

  // let the demo model settle (scan, plan topics) without recording
  for (let i = 0; i < 30; i++) frame(DT);

  // 1. establishing crane over the warehouse
  await shoot("establish", 9, (t, T) => {
    const u = ease(t / T);
    const p = v(2 - 11 * u, -27 + 19 * u, 26 - 13 * u);
    const tg = v(-1 - 12.5 * u, -1 - 6 * u, 0);
    fov(48); place(p, tg);
  });
  // 2. robot reveal on the charging dock
  snap = true;
  await shoot("reveal", 7, (t, T) => {
    const r = R(), u = ease(t / T);
    const a = -1.25 + 2.0 * u, d = 2.5 - 0.6 * u;
    const [x, y] = inside(r.x + d * Math.cos(a), r.y + d * Math.sin(a));
    fov(40); place(v(x, y, 0.95 - 0.35 * u), v(r.x, r.y, 0.32));
  });
  // 3. order received, robot leaves the dock
  snap = true;
  const chase = (back = 2.8, up = 1.3, ahead = 1.6, k = 0.08, f = 52) => () => {
    const r = R();
    const [x, y] = inside(r.x - back * Math.cos(r.yaw), r.y - back * Math.sin(r.yaw));
    fov(f); place(v(x, y, up), v(r.x + ahead * Math.cos(r.yaw), r.y + ahead * Math.sin(r.yaw), 0.35), k);
  };
  await shoot("depart", 15, (t, T) => {
    const r = R(), u = ease(Math.min(1, t / 6));
    if (t < 6) { fov(44); place(v(r.x + 2.6, r.y - 1.2 + 0.6 * u, 0.6), v(r.x, r.y, 0.3), 0.15); }
    else chase()();
  }, { onStart: () => sim.command({ type: "mission", stops: ["RACK_C", "DISPATCH_1"], return_home: true }), minT: 10, rec: 11,
    until: () => speed() > 0.5 && Math.hypot(R().x + 13.8, R().y + 7.5) > 6 });
  // 4. robot camera
  snap = true;
  await shoot("fpv", 5, () => {
    const r = R();
    fov(70);
    place(v(r.x + 0.4 * Math.cos(r.yaw), r.y + 0.4 * Math.sin(r.yaw), 0.43),
      v(r.x + 5 * Math.cos(r.yaw), r.y + 5 * Math.sin(r.yaw), 0.3));
  });
  // 5. dynamic obstacle dropped on the route
  snap = true;
  await shoot("obstacle", 15, chase(4.2, 3.2, 2.5, 0.06, 55), {
    at: [{ t: 1.0, fn: () => sim.command({ type: "fault", fault: "obstacle", active: true }) }],
  });
  // 6. rebuilt route from above
  snap = true;
  await shoot("reroute", 9, () => {
    const r = R();
    fov(56); place(v(r.x - 3.2 * Math.cos(r.yaw), r.y - 3.2 * Math.sin(r.yaw), 5.6), v(r.x + 2.5 * Math.cos(r.yaw), r.y + 2.5 * Math.sin(r.yaw), 0), 0.05);
  }, { at: [{ t: 8.5, fn: () => sim.command({ type: "fault", fault: "obstacle", active: false }) }] });
  // 7. travel to the pick-up rack (chase, sped up in the edit)
  snap = true;
  await shoot("to_rack", 60, chase(), { minT: 3, rec: 3.5, until: () => (S.mission?.message || "").startsWith("loading") });
  // 8. loading at the rack
  snap = true;
  await shoot("rack", 12, (t, T) => {
    const r = R(), u = ease(t / T);
    const [x, y] = inside(r.x + 2.2 - 0.8 * u, r.y - 1.4);
    fov(42); place(v(x, y, 0.7 + 0.4 * u), v(r.x, r.y, 0.35), 0.1);
  }, { minT: 4, rec: 7, until: () => st().target === "DISPATCH_1" && speed() > 0.25 });
  // 9. transit to the automatic door
  snap = true;
  const nearestDoor = () => layout.doors.reduce((a, d) => (Math.hypot(d.x - R().x, d.y - R().y) < Math.hypot(a.x - R().x, a.y - R().y) ? d : a));
  await shoot("to_door", 60, chase(3.0, 1.5, 2.0), { minT: 2, rec: 3, until: () => { const d = nearestDoor(); return Math.hypot(d.x - R().x, d.y - R().y) < 5.0 && R().x < d.x; } });
  // 10. door opens, robot passes into the dispatch hall
  snap = true;
  const door = nearestDoor();
  await shoot("door", 14, () => {
    fov(50); place(v(door.x + 3.0, door.y - 2.4, 1.4), v(R().x * 0.5 + door.x * 0.5, R().y * 0.5 + door.y * 0.5, 0.9), 0.06);
  }, { minT: 4, until: () => R().x > door.x + 2.5 });
  // 11. arrival at the outbound dock
  snap = true;
  await shoot("dispatch", 30, (t) => {
    const r = R(), a = 3.4 + 0.05 * t;
    const [x, y] = inside(r.x + 3.2 * Math.cos(a), r.y + 3.2 * Math.sin(a));
    fov(46); place(v(x, y, 1.8), v(r.x, r.y, 0.3), 0.06);
  }, { minT: 6, rec: 9, until: () => st().mode_name === "RETURNING" && speed() > 0.3 });
  // 12. emergency stop on the way home
  snap = true;
  await shoot("estop", 11, () => {
    const r = R();
    const [x, y] = inside(r.x + 2.6 * Math.cos(r.yaw) + 0.6 * Math.cos(r.yaw + 1.57), r.y + 2.6 * Math.sin(r.yaw) + 0.6 * Math.sin(r.yaw + 1.57));
    fov(40); place(v(x, y, 0.45), v(r.x, r.y, 0.3), 0.08);
  }, { at: [
    { t: 1.5, fn: () => sim.command({ type: "estop", engage: true }) },
    { t: 7.0, fn: () => sim.command({ type: "estop", engage: false }) },
    { t: 8.0, fn: () => sim.command({ type: "resume" }) },
  ] });
  // 13. home run (sped up in the edit)
  snap = true;
  await shoot("home", 120, (t) => {
    const r = R();
    fov(52); const [hx, hy] = inside(r.x - 4.2 * Math.cos(r.yaw), r.y - 4.2 * Math.sin(r.yaw)); place(v(hx, hy, 4.8), v(r.x + 2 * Math.cos(r.yaw), r.y + 2 * Math.sin(r.yaw), 0), 0.04);
  }, { minT: 5, rec: 4.5, until: () => st().charging });
  // 14. finale: crane up from the docked robot
  snap = true;
  await shoot("finale", 9, (t, T) => {
    const r = R(), u = ease(t / T);
    const [x, y] = inside(r.x + 2 + 8 * u, r.y + 1.5 + 4 * u);
    fov(46); place(v(x, y, 0.8 + 9 * u), v(r.x + 4 * u, r.y + 3 * u, 0.3));
  });

  await fetch("/done/main", { method: "POST", body: JSON.stringify({ frames: n, segments: segs, events: ctx.recEvents }) });
  document.title = "DONE";
}

function rr(g, x, y, w, h, r) {
  g.beginPath();
  g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
}
