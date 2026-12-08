// PROJECT AURORA - interactive 3D preview (three.js). Uses the same meshes as the
// Gazebo world and the browser demo model of the robot software.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { DemoSource } from "../../ros2_ws/src/aurora_dashboard/web/js/demo-sim.js?v=101";

const $ = (id) => document.getElementById(id);
const ros = (x, y, z = 0) => new THREE.Vector3(x, z, -y);          // ROS (Z up) -> three (Y up)

// ------------------------------------------------------------------ renderer
const canvas = $("view");
const RECORD = new URLSearchParams(location.search).has("record");
const recEvents = [];
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: RECORD });
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x9fb3c6);
scene.fog = new THREE.Fog(0x9fb3c6, 60, 160);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.45;

const camera = new THREE.PerspectiveCamera(50, 1, 0.05, 400);
camera.position.set(-26, 18, 22);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.target.copy(ros(0, 0, 0));
controls.maxPolarAngle = Math.PI * 0.495;

const hemi = new THREE.HemisphereLight(0xdfeaff, 0x3a3f45, 0.55);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff2e0, 2.4);
sun.position.copy(ros(-14, 10, 30));
sun.castShadow = true;
sun.shadow.camera.left = -22; sun.shadow.camera.right = 22; sun.shadow.camera.top = 16; sun.shadow.camera.bottom = -16;
sun.shadow.camera.near = 1; sun.shadow.camera.far = 80;
sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03;
scene.add(sun);
// warm interior fill from the high-bay fixtures
for (const [x, y] of [[-10, -4], [-2, 4], [-2, -4], [10, 0]]) {
  const l = new THREE.PointLight(0xfff1dc, 9, 20, 1.8);
  l.position.copy(ros(x, y, 6.6));
  scene.add(l);
}

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), 0.38, 0.4, 0.9);
composer.addPass(bloom);
composer.addPass(new OutputPass());

let quality = "ultra";
function applyQuality() {
  const ultra = quality === "ultra";
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, ultra ? 1.75 : 1));
  sun.shadow.mapSize.set(ultra ? 4096 : 1024, ultra ? 4096 : 1024);
  if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; }
  renderer.shadowMap.enabled = ultra;
  bloom.enabled = ultra;
  scene.traverse((o) => { if (o.material) o.material.needsUpdate = true; });
  resize();
}
function resize() {
  const w = RECORD ? 1920 : window.innerWidth, h = RECORD ? 1080 : window.innerHeight;
  if (RECORD) renderer.setPixelRatio(1);
  renderer.setSize(w, h, false);
  composer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);

// ------------------------------------------------------------------ assets
const loader = new GLTFLoader();
const ASSETS = ["floor", "yard", "building", "racks", "props", "forklift", "pallet_cart", "door_leaf",
  "aurora_body", "aurora_wheel", "aurora_lidar", "aurora_camera"];
const glb = {};
let loaded = 0;
await Promise.all(ASSETS.map((name) => new Promise((res, rej) => {
  loader.load(`assets/${name}.glb`, (g) => {
    glb[name] = g.scene;
    loaded++;
    $("load-bar").style.width = `${(100 * loaded) / ASSETS.length}%`;
    $("load-text").textContent = `loading ${name}`;
    res();
  }, undefined, rej);
})));
const layout = await (await fetch("assets/layout.json")).json();

function prep(obj, { cast = true, receive = true } = {}) {
  obj.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = cast; o.receiveShadow = receive;
    const m = o.material;
    if (m && m.emissive && m.emissive.getHex() !== 0) m.emissiveIntensity = /led_white|sign_|headlight/.test(m.name) ? 0.8 : 1.6;
    if (m && m.map) m.map.anisotropy = renderer.capabilities.getMaxAnisotropy();
  });
  return obj;
}
scene.add(prep(glb.floor, { cast: false }));
scene.add(prep(glb.yard, { cast: false }));
scene.add(prep(glb.building));
scene.add(prep(glb.racks));
scene.add(prep(glb.props));

// doors: two leaves per door
const doors = {};
for (const d of layout.doors) {
  const leaves = [1, -1].map((sgn) => {
    const leaf = prep(glb.door_leaf.clone());
    leaf.position.copy(ros(d.x + 0.14, d.y + (sgn * d.width) / 4, 0.01));
    scene.add(leaf);
    return { leaf, sgn, base: d.y + (sgn * d.width) / 4, open: 0 };
  });
  doors[d.name] = { d, leaves };
}

// forklift and pallet cart
const forklift = prep(glb.forklift);
scene.add(forklift);
const beacon = new THREE.PointLight(0xffa020, 4, 6, 2);
beacon.position.set(-0.85, 2.45, 0);
forklift.add(beacon);
const cart = prep(glb.pallet_cart);
cart.visible = false;
scene.add(cart);

// ------------------------------------------------------------------ robot
const robot = new THREE.Group();
const AXLE = 0.085;
const body = prep(glb.aurora_body);
body.position.y = AXLE;
robot.add(body);
const wheels = [0.215, -0.215].map((y) => {
  const w = prep(glb.aurora_wheel.clone());
  const holder = new THREE.Group();
  holder.position.set(0, AXLE, -y);
  holder.add(w);
  robot.add(holder);
  return holder;
});
const lidar = prep(glb.aurora_lidar);
lidar.position.set(0.27, 0.515, 0);
robot.add(lidar);
const cam = prep(glb.aurora_camera);
cam.position.set(0.381, 0.425, 0);
robot.add(cam);
const statusLight = new THREE.PointLight(0x19b6ff, 1.2, 2.2, 2);
statusLight.position.set(0, 0.3, 0);
robot.add(statusLight);
const headlight = new THREE.SpotLight(0xfff6e8, 4, 7, 0.45, 0.7, 1.8);
headlight.position.set(0.39, 0.425, 0);
headlight.target.position.set(3, 0, 0);
robot.add(headlight, headlight.target);
scene.add(robot);
const ledMaterials = [];
robot.traverse((o) => { if (o.isMesh && /status_led/.test(o.material.name)) ledMaterials.push(o.material); });

// ------------------------------------------------------------------ overlays
const pathGeo = new THREE.BufferGeometry();
const pathLine = new THREE.Line(pathGeo, new THREE.LineBasicMaterial({ color: 0x19b6ff, transparent: true, opacity: 0.95 }));
scene.add(pathLine);
const pathGlow = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ color: 0x19b6ff, transparent: true, opacity: 0.35, depthWrite: false }));
scene.add(pathGlow);
const trailLine = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x2fd27c, transparent: true, opacity: 0.8 }));
scene.add(trailLine);
const scanPts = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: 0xff3b3b, size: 0.07, sizeAttenuation: true }));
scene.add(scanPts);
const scanFan = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ color: 0x19b6ff, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
scene.add(scanFan);
const goalRing = new THREE.Mesh(new THREE.RingGeometry(0.35, 0.45, 48), new THREE.MeshBasicMaterial({ color: 0x19b6ff, transparent: true, opacity: 0.9, side: THREE.DoubleSide }));
goalRing.rotation.x = -Math.PI / 2;
goalRing.visible = false;
scene.add(goalRing);

function ribbon(points, width = 0.12) {
  // flat strip on the floor along a polyline
  const pos = [], idx = [];
  for (let i = 0; i < points.length; i++) {
    const p = points[i], q = points[Math.min(points.length - 1, i + 1)], o = points[Math.max(0, i - 1)];
    const dx = q[0] - o[0], dy = q[1] - o[1], n = Math.hypot(dx, dy) || 1;
    const nx = (-dy / n) * width, ny = (dx / n) * width;
    pos.push(p[0] + nx, 0.02, -(p[1] + ny), p[0] - nx, 0.02, -(p[1] - ny));
    if (i) idx.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i - 1, 2 * i + 1, 2 * i);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  return g;
}

// ------------------------------------------------------------------ demo model
const S = { status: null, safety: null, mission: null, plan: [], trail: [], scan: null, sim: null };
const sim = new DemoSource((kind, d) => {
  if (RECORD && kind === "event") recEvents.push(d);
  if (kind === "event") logEvent(d);
  else if (kind === "delivery_result") return;
  else S[kind] = kind === "plan" || kind === "trail" ? d.points : d;
}, layout, { manual: RECORD });

function logEvent(e) {
  const el = document.createElement("div");
  el.className = `e ${e.severity === 2 ? "x" : e.severity === 1 ? "w" : ""}`;
  el.innerHTML = `<b>${e.code}</b>`;
  el.appendChild(document.createTextNode(e.message));
  $("log").prepend(el);
  while ($("log").children.length > 9) $("log").lastChild.remove();
}

// ------------------------------------------------------------------ cameras
let camMode = "cinematic";
let camT = 0;
const tmp = new THREE.Vector3();
function setCam(mode) {
  camMode = mode;
  controls.enabled = mode === "free";
  document.querySelectorAll("#cams button").forEach((b) => b.classList.toggle("on", b.dataset.cam === mode));
}
document.querySelectorAll("#cams button").forEach((b) => { b.onclick = () => setCam(b.dataset.cam); });
window.addEventListener("keydown", (e) => {
  const map = { Digit1: "cinematic", Digit2: "chase", Digit3: "fpv", Digit4: "top", Digit5: "free" };
  if (map[e.code]) setCam(map[e.code]);
});

const HALL = { x0: -14.3, x1: 14.3, y0: -9.4, y1: 9.4 };
function clampInside(v) {
  // keep interior cameras inside the building (three: x = ros x, z = -ros y)
  v.x = Math.max(HALL.x0, Math.min(HALL.x1, v.x));
  v.z = Math.max(-HALL.y1, Math.min(-HALL.y0, v.z));
  return v;
}
function updateCamera(dt) {
  camT += dt;
  if (camMode === "director") return;
  camera.up.set(0, camMode === "top" ? 0 : 1, camMode === "top" ? -1 : 0);
  const rp = robot.position, yaw = robot.rotation.y;
  const fwd = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
  if (camMode === "chase") {
    tmp.copy(rp).addScaledVector(fwd, -2.6).add(new THREE.Vector3(0, 1.35, 0));
    camera.position.lerp(clampInside(tmp), 1 - Math.exp(-dt * 3));
    camera.lookAt(tmp.copy(rp).addScaledVector(fwd, 1.2).add(new THREE.Vector3(0, 0.35, 0)));
    camera.fov = 55;
  } else if (camMode === "fpv") {
    camera.position.copy(rp).addScaledVector(fwd, 0.4).add(new THREE.Vector3(0, 0.425, 0));
    camera.lookAt(tmp.copy(camera.position).addScaledVector(fwd, 5).add(new THREE.Vector3(0, -0.15, 0)));
    camera.fov = 72;
  } else if (camMode === "top") {
    tmp.set(rp.x * 0.35, 34, rp.z * 0.35);
    camera.position.lerp(tmp, 1 - Math.exp(-dt * 2));
    camera.lookAt(rp.x * 0.35, 0, rp.z * 0.35);
    camera.fov = 45;
  } else if (camMode === "cinematic") {
    // slow orbit around the robot with height and distance breathing
    const a = camT * 0.12;
    const dist = 7.5 + 2.5 * Math.sin(camT * 0.07);
    tmp.set(rp.x + Math.cos(a) * dist, 2.4 + 1.6 * Math.sin(camT * 0.05), rp.z + Math.sin(a) * dist);
    camera.position.lerp(clampInside(tmp), 1 - Math.exp(-dt * 1.2));
    camera.lookAt(rp.x, 0.4, rp.z);
    camera.fov = 42;
  } else {
    controls.update();
  }
  camera.updateProjectionMatrix();
}

// ------------------------------------------------------------------ HUD + controls
const MODE_CLASS = { NAVIGATING: "run", RETURNING: "run", PAUSED: "warn", EMERGENCY_STOP: "bad", SAFE_STOP: "bad", ERROR: "bad" };
const SAFE = ["OK", "WARNING", "STOP", "FAULT", "E-STOP"];
for (const s of layout.stations) {
  const b = document.createElement("button");
  b.textContent = s.name.replace("_", " ");
  b.onclick = () => sim.command({ type: "goto", station: s.name });
  $("stations").appendChild(b);
}
$("b-home").onclick = () => sim.command({ type: "home" });
$("b-estop").onclick = () => sim.command({ type: "estop", engage: !S.safety?.estop }).then(async () => {
  if (!S.safety?.estop) return;
  setTimeout(() => sim.command({ type: "resume" }), 300);
});
document.querySelectorAll(".scen button").forEach((b) => {
  b.onclick = () => runScenario(b.dataset.s);
});
$("q-ultra").onclick = () => { quality = "ultra"; $("q-ultra").classList.add("on"); $("q-light").classList.remove("on"); applyQuality(); };
$("q-light").onclick = () => { quality = "light"; $("q-light").classList.add("on"); $("q-ultra").classList.remove("on"); applyQuality(); };

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(cond, ms = 60000) { const t0 = performance.now(); while (!cond() && performance.now() - t0 < ms) await wait(200); }
function caption(text, sub = "", ms = 4000) {
  const c = $("caption");
  c.innerHTML = `${text}${sub ? `<small>${sub}</small>` : ""}`;
  c.classList.add("show");
  clearTimeout(caption.t);
  caption.t = setTimeout(() => c.classList.remove("show"), ms);
}

async function runScenario(kind) {
  if (kind === "obstacle") {
    await sim.command({ type: "mission", stops: ["RACK_C", "DISPATCH_1"], return_home: false });
    setCam("chase");
    caption("B · DYNAMIC OBSTACLE", "a pallet cart is dropped on the planned route");
    await until(() => (S.status?.v || 0) > 0.4, 20000);
    await wait(5000);
    await sim.command({ type: "fault", fault: "obstacle", active: true });
    await wait(9000);
    caption("Route rebuilt", "the planner finds another aisle");
    await wait(15000);
    await sim.command({ type: "fault", fault: "obstacle", active: false });
  } else if (kind === "battery") {
    caption("C · LOW BATTERY", "energy drain ×60 - the robot must return to charge");
    await sim.command({ type: "fault", fault: "battery_drain", active: true, value: 60 });
    await sim.command({ type: "goto", station: "DISPATCH_3" });
    setCam("top");
    await until(() => S.status?.mode_name === "RETURNING", 60000);
    await sim.command({ type: "fault", fault: "battery_drain", active: false });
    caption("Battery below 20 %", "task deferred, returning to the dock");
  } else if (kind === "lidar") {
    await sim.command({ type: "goto", station: "RACK_B" });
    setCam("chase");
    await until(() => (S.status?.v || 0) > 0.3, 20000);
    await wait(2000);
    caption("E · SENSOR FAILURE", "lidar data stops - safe stop");
    await sim.command({ type: "fault", fault: "lidar_dropout", active: true });
    await until(() => S.status?.mode_name === "PAUSED", 20000);
    caption("Sensor restored", "operator confirms - mission resumes");
    await wait(2000);
    await sim.command({ type: "resume" });
  } else if (kind === "unreach") {
    caption("F · UNREACHABLE GOAL", "HAZMAT cage is closed - planner rejects the goal");
    setCam("top");
    await sim.command({ type: "goto", station: "HAZMAT_CAGE" });
  }
}

let touring = false;
$("tour").onclick = async () => {
  if (touring) return;
  touring = true;
  setCam("cinematic");
  caption("PROJECT AURORA", "autonomous delivery robot · ROS 2 Jazzy · Nav2 · Gazebo Harmonic", 5000);
  await wait(6000);
  setCam("top");
  caption("Smart warehouse W1", "racks, automatic doors, charging dock, forklift traffic", 5000);
  await wait(5000);
  await sim.command({ type: "mission", stops: ["RACK_A", "DISPATCH_2"], return_home: true });
  setCam("chase");
  caption("Order T-0001", "RACK A → DISPATCH 2, then back to the dock", 5000);
  await wait(12000);
  setCam("fpv");
  caption("Robot camera", "", 3000);
  await wait(8000);
  setCam("chase");
  await until(() => S.status?.mode_name === "RETURNING" || S.status?.mode_name === "IDLE", 120000);
  caption("Delivered", "returning to the charging dock", 4000);
  setCam("cinematic");
  touring = false;
};

// ------------------------------------------------------------------ frame loop
const clock = new THREE.Clock();
let wheelAngle = 0;
let scanT = 0;
const LED = { 0: 0x2fd27c, 1: 0x19b6ff, 2: 0xffb020, 3: 0x19b6ff, 4: 0x2fd27c, 5: 0xff2020, 6: 0xff2020, 7: 0xff2020 };

function frame(fixedDt) {
  const dt = fixedDt ?? Math.min(0.05, clock.getDelta());
  if (RECORD) sim.tick(dt);
  const st = S.status;
  if (st) {
    const target = ros(st.x, st.y, 0);
    robot.position.lerp(target, 0.35);
    let dy = st.yaw - robot.rotation.y; dy = Math.atan2(Math.sin(dy), Math.cos(dy));
    robot.rotation.y += dy * 0.35;
    wheelAngle += (st.v * dt) / 0.085;
    wheels[0].rotation.z = -wheelAngle - (st.w * 0.215 * dt) / 0.085;
    wheels[1].rotation.z = -wheelAngle;
    const col = LED[st.mode] ?? 0x19b6ff;
    const blink = st.mode >= 5 ? (Math.sin(performance.now() / 120) > 0 ? 1 : 0.15) : 1;
    ledMaterials.forEach((m) => { m.emissive.setHex(col); m.color.setHex(col); m.emissiveIntensity = 2.5 * blink; });
    statusLight.color.setHex(col);
    statusLight.intensity = 1.2 * blink;
    // HUD
    const mode = st.mode_name;
    $("mode").textContent = mode.replace("_", " ");
    $("mode").className = `mode ${MODE_CLASS[mode] || ""}`;
    $("msg").textContent = S.mission?.message || "";
    $("s-batt").textContent = `${st.battery.toFixed(0)}%`;
    $("s-speed").textContent = Math.abs(st.v).toFixed(2);
    $("s-safety").textContent = SAFE[st.safety] || "OK";
    $("s-safety").style.color = st.safety ? (st.safety > 2 ? "#ff3b3b" : "#ffb020") : "#2fd27c";
    $("s-done").textContent = st.completed;
    $("s-prog").style.width = `${(st.progress * 100).toFixed(0)}%`;
    if (st.target) {
      const s = layout.stations.find((x) => x.name === st.target);
      if (s) { goalRing.visible = true; goalRing.position.copy(ros(s.x, s.y, 0.025)); goalRing.scale.setScalar(1 + 0.15 * Math.sin(performance.now() / 200)); }
    } else goalRing.visible = false;
  }
  // world actors
  const simState = S.sim;
  if (simState) {
    const f = simState.forklift;
    if (f) { forklift.position.copy(ros(f.x, f.y, 0)); forklift.rotation.y = f.yaw; }
    for (const [name, door] of Object.entries(doors)) {
      const open = simState.doors?.[name]?.open;
      for (const l of door.leaves) {
        l.open += ((open ? 0.98 : 0) - l.open) * Math.min(1, dt * 2.5);
        l.leaf.position.z = -(l.base + l.sgn * l.open);
      }
    }
    cart.visible = !!simState.cart;
    if (simState.cart) cart.position.copy(ros(simState.cart.x, simState.cart.y, 0));
  }
  // overlays
  const showPath = $("ly-path").checked, showTrail = $("ly-trail").checked, showScan = $("ly-scan").checked;
  if (showPath && S.plan.length > 1) {
    pathGeo.setFromPoints(S.plan.map((p) => ros(p[0], p[1], 0.03)));
    pathGlow.geometry.dispose();
    pathGlow.geometry = ribbon(S.plan, 0.09);
    pathLine.visible = pathGlow.visible = true;
  } else pathLine.visible = pathGlow.visible = false;
  if (showTrail && S.trail.length > 1) {
    trailLine.geometry.setFromPoints(S.trail.map((p) => ros(p[0], p[1], 0.015)));
    trailLine.visible = true;
  } else trailLine.visible = false;
  scanT += dt;
  if (S.scan && scanT > 0.2) {
    scanT = 0;
    scanPts.geometry.setFromPoints(S.scan.points.map((p) => ros(p[0], p[1], 0.515)));
    const o = S.scan.origin;
    const fan = [o, ...S.scan.points];
    const pos = [], idx = [];
    fan.forEach((p) => pos.push(p[0], 0.03, -p[1]));
    for (let i = 1; i < fan.length - 1; i++) idx.push(0, i, i + 1);
    scanFan.geometry.dispose();
    scanFan.geometry = new THREE.BufferGeometry();
    scanFan.geometry.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    scanFan.geometry.setIndex(idx);
  }
  scanPts.visible = scanFan.visible = showScan && !!S.scan;
  updateCamera(dt);
  if (RECORD) return;
  composer.render(dt);
  requestAnimationFrame(frame);
}

applyQuality();
if (RECORD) {
  document.body.classList.add("rec");
  const { runDirector } = await import("./director.js?v=1");
  $("loading").remove();
  runDirector({ THREE, scene, camera, composer, renderer, robot, sim, S, layout, ros, frame, setCam: (m) => { camMode = m; }, getCamMode: () => camMode, recEvents });
} else {
$("loading").style.opacity = 0;
setTimeout(() => $("loading").remove(), 900);
setTimeout(() => caption("PROJECT AURORA", "press ▶ GUIDED TOUR or pick a delivery order", 5000), 900);
frame();
}
