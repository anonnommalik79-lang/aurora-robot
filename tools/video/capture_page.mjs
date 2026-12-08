// Records a web page (AURORA CONTROL) with Chrome DevTools screencast.
//   node tools/video/capture_page.mjs --url <url> --out <dir> --seconds 22
// Writes frame_NNNNN.jpg plus frames.txt (ffmpeg concat list with real durations).
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const args = Object.fromEntries(process.argv.slice(2).reduce((a, v, i, arr) => (v.startsWith("--") ? [...a, [v.slice(2), arr[i + 1]]] : a), []));
const url = args.url, out = args.out, seconds = parseFloat(args.seconds || "20");
const chrome = args.chrome || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const port = 9333;
mkdirSync(out, { recursive: true });
const proc = spawn(chrome, ["--headless=new", `--remote-debugging-port=${port}`, "--window-size=1920,1080",
  `--user-data-dir=${args.profile || out + "/../chrome-profile"}`, "--no-first-run", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let targets;
for (let i = 0; i < 40; i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); if (targets.length) break; } catch { /* starting */ }
  await sleep(250);
}
const page = targets.find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0;
const pending = new Map();
const frames = [];
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); }
  if (m.method === "Page.screencastFrame") {
    const { data, metadata, sessionId } = m.params;
    const name = `frame_${String(frames.length).padStart(5, "0")}.jpg`;
    writeFileSync(join(out, name), Buffer.from(data, "base64"));
    frames.push({ name, t: metadata.timestamp });
    send("Page.screencastFrameAck", { sessionId });
  }
});
function send(method, params = {}) {
  return new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
}
const js = (expr) => send("Runtime.evaluate", { expression: expr, awaitPromise: true });

await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url });
await sleep(3500);
await send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });
const script = [
  [1.5, "document.querySelector('#seg button[data-mode=route]').click()"],
  [2.6, "document.querySelector('.st[data-name=RACK_A]').click()"],
  [3.4, "document.querySelector('.st[data-name=DISPATCH_2]').click()"],
  [4.6, "document.getElementById('launch').click()"],
  [7.0, "document.querySelector('[data-act=follow]').click()"],
  [14.0, "document.querySelector('[data-fault=obstacle][data-on=\"1\"]').click()"],
];
const t0 = Date.now();
for (const [at, expr] of script) {
  const wait = at * 1000 - (Date.now() - t0);
  if (wait > 0) await sleep(wait);
  await js(expr);
}
const rest = seconds * 1000 - (Date.now() - t0);
if (rest > 0) await sleep(rest);
await send("Page.stopScreencast");
await sleep(300);
const lines = [];
for (let i = 0; i < frames.length; i++) {
  const d = i + 1 < frames.length ? frames[i + 1].t - frames[i].t : 1 / 30;
  lines.push(`file '${frames[i].name}'`, `duration ${Math.max(0.001, d).toFixed(4)}`);
}
lines.push(`file '${frames[frames.length - 1].name}'`);
writeFileSync(join(out, "frames.txt"), lines.join("\n") + "\n");
console.log(`${frames.length} frames in ${((frames.at(-1).t - frames[0].t)).toFixed(1)} s`);
ws.close();
proc.kill();
process.exit(0);
