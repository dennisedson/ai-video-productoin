#!/usr/bin/env node
// demo.mjs: Claude follows a guide in a separate Chrome and records the page, for a video's demo beats.
// Node 22 or newer, no packages: it talks to Chrome over the DevTools protocol on 127.0.0.1 only.
//
//   node demo.mjs launch [url]              the demo Chrome: its own profile (~/.yt-demo/profile), Dennis signs in there once
//   node demo.mjs look [match]              the page (URL containing match): its address, title and what can be clicked or typed in
//   node demo.mjs shot out.png [match]      a screenshot of that page at the recording size
//   node demo.mjs run steps.json outdir [match]   run the steps; each "record" ... "stop" pair becomes outdir/<name>.mp4
//   node demo.mjs encode name.frames [out.mp4] [--clean]   encode frames a take kept (DEMO_NO_ENCODE=1) into a clip
//   node demo.mjs quit                      close the demo Chrome
//
// A frame the page held still lasts at most DEMO_MAX_HOLD seconds (3) in the clip: waits for his click don't show.
//
// Steps: {"go": url} {"wait": ms} {"waitText": "...", "timeout": ms} {"waitGone": "css", "timeout": ms}
//   {"click": target} {"hover": target} {"type": "text", "into": target, "cps": 16} {"key": "Enter"} {"scroll": px}
//   {"record": "name"} {"stop": true} {"hold": ms} {"shot": "file.png"} {"hide": "css"} {"eval": "js"}
//   A target is {"text": "Connectors"} (a button, link, menu item, tab or switch with that label), {"css": "..."},
//   {"label": "..."} (aria-label or placeholder), optionally with "near": "text" and "nth": 0, or {"at": [x, y]} (page pixels).
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const PORT = Number(process.env.DEMO_PORT || 9333);
const PROFILE = process.env.DEMO_PROFILE || path.join(os.homedir(), ".yt-demo", "profile");
const W = Number(process.env.DEMO_W || 1920), H = Number(process.env.DEMO_H || 1080), DSF = Number(process.env.DEMO_DSF || 2);
const FFMPEG = process.env.FFMPEG || "/opt/homebrew/bin/ffmpeg";
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);

class CDP {
  static async open(url) {
    const ws = new WebSocket(url);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("no DevTools connection: is the demo Chrome running? (node demo.mjs launch)")); });
    return new CDP(ws);
  }
  constructor(ws) {
    this.ws = ws; this.n = 0; this.wait = new Map(); this.subs = {};
    ws.onmessage = ev => {
      const m = JSON.parse(ev.data);
      if (m.id && this.wait.has(m.id)) { const { res, rej } = this.wait.get(m.id); this.wait.delete(m.id); m.error ? rej(new Error(m.error.message)) : res(m.result); }
      else if (m.method) (this.subs[m.method] || []).forEach(f => f(m.params));
    };
  }
  send(method, params = {}) { const id = ++this.n; this.ws.send(JSON.stringify({ id, method, params })); return new Promise((res, rej) => this.wait.set(id, { res, rej })); }
  on(method, f) { (this.subs[method] = this.subs[method] || []).push(f); }
  close() { try { this.ws.close(); } catch (e) { } }
}

async function pageFor(match) {
  const r = await fetch(`http://127.0.0.1:${PORT}/json/list`).catch(() => null);
  if (!r) throw new Error("the demo Chrome isn't running: node demo.mjs launch");
  const pages = (await r.json()).filter(t => t.type === "page" && !t.url.startsWith("devtools://"));
  const p = pages.find(t => match ? t.url.includes(match) : true);
  if (!p) throw new Error(`no tab with ${match} in its address; open: ${pages.map(t => t.url).join(", ")}`);
  const c = await CDP.open(p.webSocketDebuggerUrl);
  await c.send("Page.enable"); await c.send("Runtime.enable");
  await c.send("Page.bringToFront");
  await c.send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: DSF, mobile: false });
  await c.send("Page.addScriptToEvaluateOnNewDocument", { source: CURSOR });
  await evaluate(c, CURSOR);
  return c;
}

// A frame the page held still (Claude waiting on Dennis's Allow once, the quiet a settle waits out) lasts at most
// DEMO_MAX_HOLD seconds in the clip, so a five-minute wait for a click is a beat, not five minutes.
function encodeFrames(dir, mp4) {
  const max = Number(process.env.DEMO_MAX_HOLD || 3); let secs = 0;
  const lines = fs.readFileSync(path.join(dir, "list.txt"), "utf8").split("\n").map(l => {
    if (!l.startsWith("duration ")) return l; const d = Math.min(max, Number(l.slice(9))); secs += d; return `duration ${d.toFixed(4)}`; });
  const list = path.join(dir, "list-held.txt"); fs.writeFileSync(list, lines.join("\n"));
  execFileSync(FFMPEG, ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", list, "-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
    "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-movflags", "+faststart", "-t", secs.toFixed(3), mp4]);
  return secs;
}

async function evaluate(c, expr) {
  const r = await c.send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error("page script: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
}

// The stand-in pointer: the recording shows the page only, so the page draws its own arrow where the mouse is.
const CURSOR = `(() => { if (window.__demoCursor) return; window.__demoCursor = true;
  const add = () => { if (document.getElementById("__demo_cursor")) return;
    const d = document.createElement("div"); d.id = "__demo_cursor";
    d.style.cssText = "position:fixed;left:-50px;top:-50px;width:26px;height:26px;z-index:2147483647;pointer-events:none;transform:translate(-3px,-2px);transition:none";
    d.innerHTML = '<svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8.2 16.4 L11.6 24 L15 22.5 L11.7 15 L19 15 Z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    const ring = document.createElement("div"); ring.id = "__demo_ring";
    ring.style.cssText = "position:fixed;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;border:3px solid #FF4800;opacity:0;z-index:2147483646;pointer-events:none;transition:opacity .35s,transform .35s;transform:scale(.4)";
    (document.body || document.documentElement).append(ring, d); };
  addEventListener("mousemove", e => { add(); const d = document.getElementById("__demo_cursor"); d.style.left = e.clientX + "px"; d.style.top = e.clientY + "px"; }, true);
  addEventListener("mousedown", e => { add(); const r = document.getElementById("__demo_ring"); r.style.left = e.clientX + "px"; r.style.top = e.clientY + "px";
    r.style.transition = "none"; r.style.opacity = "1"; r.style.transform = "scale(.4)"; requestAnimationFrame(() => { r.style.transition = "opacity .45s, transform .45s"; r.style.opacity = "0"; r.style.transform = "scale(1.3)"; }); }, true);
  if (document.readyState !== "loading") add(); else addEventListener("DOMContentLoaded", add);
})();`;

// What can be clicked or typed in, with labels, for planning steps.
const LOOK = `(() => { const out = [], seen = new Set();
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    if (!(r.width > 2 && r.height > 2 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth && s.visibility !== "hidden" && s.display !== "none" && +s.opacity > 0.05)) return false;
    const hit = document.elementFromPoint(Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2)));
    return !!hit && (hit === el || el.contains(hit) || hit.contains(el) || hit.id === "__demo_cursor"); };
  const label = el => (el.getAttribute("aria-label") || el.innerText || el.value || el.getAttribute("placeholder") || el.getAttribute("title") || el.getAttribute("data-testid") || "").trim().replace(/\\s+/g, " ").slice(0, 80);
  const q = 'a,button,input,textarea,select,[role=button],[role=link],[role=menuitem],[role=menuitemradio],[role=switch],[role=tab],[role=option],[role=combobox],[role=checkbox],[contenteditable=true],summary';
  for (const el of document.querySelectorAll(q)) { if (!vis(el) || seen.has(el)) continue; seen.add(el);
    const r = el.getBoundingClientRect(); out.push({ tag: el.tagName.toLowerCase(), role: el.getAttribute("role") || "", text: label(el), state: el.getAttribute("aria-checked") || el.getAttribute("aria-pressed") || el.getAttribute("aria-selected") || el.getAttribute("aria-expanded") || (el.checked ? "checked" : ""), x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) }); }
  const heads = [...document.querySelectorAll("h1,h2,h3")].filter(vis).map(h => h.innerText.trim().slice(0, 80));
  return { url: location.href, title: document.title, heads, items: out.slice(0, 160) }; })()`;

function findJS(t) {
  return `(() => { const t = ${JSON.stringify(t)};
    const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
      if (!(r.width > 2 && r.height > 2 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth && s.visibility !== "hidden" && s.display !== "none")) return false;
      const cx = Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), cy = Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2));
      const hit = document.elementFromPoint(cx, cy); return !!hit && (hit === el || el.contains(hit) || hit.contains(el) || hit.id === "__demo_cursor" || hit.id === "__demo_ring"); };
    const norm = s => (s || "").trim().replace(/\\s+/g, " ").toLowerCase();
    const root = t.in ? (document.querySelectorAll(t.in)[t.inNth || 0] || document) : document;
    let els = [];
    if (t.css) els = [...root.querySelectorAll(t.css)];
    else { const q = 'a,button,input,textarea,select,label,[role=button],[role=link],[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],[role=switch],[role=tab],[role=option],[role=combobox],[role=checkbox],[contenteditable=true],summary,li,span,div';
      const want = norm(t.text || t.label);
      els = [...root.querySelectorAll(q)].filter(el => { const a = norm(el.getAttribute("aria-label")), p = norm(el.getAttribute("placeholder")), x = norm(el.innerText);
        return t.label ? (a === want || p === want || a.includes(want) || p.includes(want)) : t.starts ? (x.startsWith(want) || a.startsWith(want)) : (x === want || a === want); });
      els = els.filter(el => !els.some(o => o !== el && el.contains(o))); }
    const all = els; els = els.filter(vis);
    if (!els.length && all.length && t.scroll !== false) { const c = all[Math.min(t.nth || 0, all.length - 1)]; const r = c.getBoundingClientRect();
      if (r.width > 0 && (r.top < 0 || r.bottom > innerHeight)) c.scrollIntoView({ block: "center", behavior: "instant" }); return null; }
    if (t.near) { const n = [...document.querySelectorAll("*")].find(el => norm(el.innerText) === norm(t.near) && vis(el));
      if (n) { const nr = n.getBoundingClientRect(), cy = r => r.top + r.height / 2, d = r => Math.hypot((cy(r) - cy(nr)) * 4, r.left - nr.left);
        els.sort((a, b) => d(a.getBoundingClientRect()) - d(b.getBoundingClientRect())); } }
    const el = els[t.nth || 0]; if (!el) return null;
    el.scrollIntoView({ block: "nearest", inline: "nearest" });
    const r = el.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height }; })()`;
}

class Runner {
  constructor(c, out) { this.c = c; this.out = path.resolve(out); this.mx = W * 0.6; this.my = H * 0.6; this.rec = null; }
  async find(t, timeout = 10000) {
    if (t.at) return { x: t.at[0], y: t.at[1], w: 8, h: 8 };
    const end = Date.now() + timeout;
    for (;;) { const r = await evaluate(this.c, findJS(t)); if (r) return r; if (Date.now() > end) throw new Error("can't find " + JSON.stringify(t)); await sleep(300); }
  }
  async moveTo(x, y, ms = 650) {
    const steps = Math.max(8, Math.round(ms / 16)), x0 = this.mx, y0 = this.my;
    for (let i = 1; i <= steps; i++) { const k = i / steps, e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      await this.c.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: x0 + (x - x0) * e, y: y0 + (y - y0) * e }); await sleep(ms / steps); }
    this.mx = x; this.my = y;
  }
  async approach(t, ms) {
    const r = await this.find(t);
    if (t.via === "x") await this.moveTo(Math.min(r.x, r.x - r.w / 2 + 24), this.my, (ms || 650) * 0.6);
    await this.moveTo(r.x, r.y, ms); return r;
  }
  async click(t, pause = 350) {
    const r = await this.approach(t); await sleep(pause);
    for (const type of ["mousePressed", "mouseReleased"]) { await this.c.send("Input.dispatchMouseEvent", { type, x: r.x, y: r.y, button: "left", clickCount: 1 }); await sleep(70); }
  }
  async type(text, cps = 16) {
    for (const ch of text) {
      if (ch === "\n") await this.key("Enter", true);
      else { await this.c.send("Input.dispatchKeyEvent", { type: "keyDown", text: ch, unmodifiedText: ch, key: ch }); await this.c.send("Input.dispatchKeyEvent", { type: "keyUp", key: ch }); }
      const base = 1000 / cps; await sleep(base * (0.55 + Math.random() * 0.9) + (/[ ,.?]/.test(ch) ? base * 0.8 : 0));
    }
  }
  async key(k, shift = false) {
    const codes = { Enter: 13, Tab: 9, Escape: 27, Backspace: 8, ArrowDown: 40, ArrowUp: 38 };
    const p = { key: k, code: k, windowsVirtualKeyCode: codes[k] || 0, modifiers: shift ? 8 : 0 };
    await this.c.send("Input.dispatchKeyEvent", { type: "keyDown", ...p, text: k === "Enter" ? "\r" : undefined });
    await this.c.send("Input.dispatchKeyEvent", { type: "keyUp", ...p });
  }
  async topOf(t) {
    const q = { ...t, scroll: false };
    return evaluate(this.c, `(() => { const t = ${JSON.stringify(q)}; const norm = s => (s || "").trim().replace(/\\s+/g, " ").toLowerCase();
      const want = norm(t.text || t.label); let els = t.css ? [...document.querySelectorAll(t.css)] : [...document.querySelectorAll("button,a,h1,h2,h3,h4,[role=button],div,span")].filter(el => {
        const a = norm(el.getAttribute("aria-label")), x = norm(el.innerText); return t.label ? a.includes(want) : (x === want || a === want); });
      els = els.filter(el => !els.some(o => o !== el && el.contains(o))); const el = els[t.nth || 0]; return el ? el.getBoundingClientRect().top : null; })()`);
  }
  async scrollTo(t, y = 250, ms = 1500) {
    for (let pass = 0; pass < 3; pass++) {
      const top = await this.topOf(t); if (top == null) throw new Error("can't find " + JSON.stringify(t));
      const dy = top - y; if (Math.abs(dy) < 24) return;
      await this.scroll(dy, pass ? 350 : ms); await sleep(250);
    }
  }
  async scroll(dy, ms = 900) {
    const steps = Math.max(6, Math.round(ms / 30));
    for (let i = 0; i < steps; i++) { await this.c.send("Input.dispatchMouseEvent", { type: "mouseWheel", x: this.mx, y: this.my, deltaX: 0, deltaY: dy / steps }); await sleep(ms / steps); }
  }
  async startRec(name) {
    const dir = path.join(this.out, name + ".frames"); fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir, { recursive: true });
    const rec = this.rec = { name, dir, frames: [], t0: Date.now() / 1000 };
    this.c.on("Page.screencastFrame", p => {
      if (this.rec !== rec) return;
      const f = path.join(dir, String(rec.frames.length).padStart(5, "0") + ".jpg");
      fs.writeFileSync(f, Buffer.from(p.data, "base64")); rec.frames.push([f, p.metadata.timestamp]);
      this.c.send("Page.screencastFrameAck", { sessionId: p.sessionId }).catch(() => { });
    });
    await this.c.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: W * DSF, maxHeight: H * DSF, everyNthFrame: 1 });
    await sleep(250);
  }
  async stopRec() {
    const rec = this.rec; if (!rec) return; const end = Date.now() / 1000;
    await this.c.send("Page.stopScreencast"); this.rec = null; await sleep(200);
    if (!rec.frames.length) throw new Error("no frames recorded for " + rec.name);
    const lines = [];
    rec.frames.forEach(([f, ts], i) => { const next = i + 1 < rec.frames.length ? rec.frames[i + 1][1] : end; lines.push(`file '${f}'`, `duration ${Math.max(0.001, next - ts).toFixed(4)}`); });
    lines.push(`file '${rec.frames[rec.frames.length - 1][0]}'`);
    const list = path.join(rec.dir, "list.txt"); fs.writeFileSync(list, lines.join("\n") + "\n");
    if (process.env.DEMO_NO_ENCODE) { log(`recorded ${rec.name}: ${rec.frames.length} frames kept in ${rec.dir} (not encoded)`); return; }
    const mp4 = path.join(this.out, rec.name + ".mp4"); const secs = encodeFrames(rec.dir, mp4);
    log(`recorded ${rec.name}.mp4: ${secs.toFixed(1)} s (${(end - rec.frames[0][1]).toFixed(1)} s live), ${rec.frames.length} frames`);
    fs.rmSync(rec.dir, { recursive: true, force: true });
  }
  async waitText(text, timeout = 15000) {
    const end = Date.now() + timeout;
    while (!(await evaluate(this.c, `document.body && document.body.innerText.includes(${JSON.stringify(text)})`))) { if (Date.now() > end) throw new Error("never saw: " + text); await sleep(300); }
  }
  async settle(quiet = 4000, timeout = 240000) {
    const end = Date.now() + timeout; let last = -1, since = Date.now();
    for (;;) {
      const n = await evaluate(this.c, `(document.body.innerText.length) + (document.querySelector('[aria-label*="Stop" i], [data-is-streaming="true"]') ? 1e9 : 0)`);
      if (n !== last) { last = n; since = Date.now(); }
      else if (Date.now() - since >= quiet && n < 1e9) return;
      if (Date.now() > end) throw new Error("the page never settled");
      await sleep(400);
    }
  }
  async waitGone(css, timeout = 120000) {
    const end = Date.now() + timeout; await sleep(800);
    while (await evaluate(this.c, `!!document.querySelector(${JSON.stringify(css)})`)) { if (Date.now() > end) throw new Error("still there: " + css); await sleep(500); }
  }
  async shot(file) {
    const r = await this.c.send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(file, Buffer.from(r.data, "base64")); log("shot " + file);
  }
  async step(s) {
    if (s.go) { await this.c.send("Page.navigate", { url: s.go }); await sleep(s.settle ?? 2500); }
    else if (s.wait) await sleep(s.wait);
    else if (s.waitText) await this.waitText(s.waitText, s.timeout);
    else if (s.waitGone) await this.waitGone(s.waitGone, s.timeout);
    else if (s.settle) await this.settle(s.settle, s.timeout);
    else if (s.click) await this.click(s.click, s.pause);
    else if (s.hover) await this.approach(s.hover, s.ms);
    else if (s.move) await this.moveTo(s.move[0], s.move[1], s.ms);
    else if (s.type !== undefined) { if (s.into) await this.click(s.into, 250); await this.type(s.type, s.cps || 16); }
    else if (s.key) await this.key(s.key);
    else if (s.paste) { if (s.into) await this.click(s.into, 250); await this.c.send("Input.insertText", { text: s.paste }); }
    else if (s.clear) {
      await this.click(s.clear, 150);
      await this.c.send("Input.dispatchKeyEvent", { type: "keyDown", key: "a", code: "KeyA", windowsVirtualKeyCode: 65, modifiers: 4, commands: ["selectAll"] });
      await this.c.send("Input.dispatchKeyEvent", { type: "keyUp", key: "a", code: "KeyA", windowsVirtualKeyCode: 65, modifiers: 4 });
      await this.key("Backspace"); await sleep(200);
    }
    else if (s.scroll) await this.scroll(s.scroll, s.ms);
    else if (s.scrollTo) await this.scrollTo(s.scrollTo, s.y ?? 250, s.ms);
    else if (s.scrollTop) await evaluate(this.c, `(() => { for (const el of [document.scrollingElement, ...document.querySelectorAll("*")]) { if (el && el.scrollHeight > el.clientHeight + 4 && el.scrollTop > 0) el.scrollTop = 0; } return true; })()`);
    else if (s.record) await this.startRec(s.record);
    else if (s.stop) await this.stopRec();
    else if (s.hold) await sleep(s.hold);
    else if (s.shot) await this.shot(path.join(this.out, s.shot));
    else if (s.hide) await evaluate(this.c, `(() => { let st = document.getElementById("__demo_hide"); if (!st) { st = document.createElement("style"); st.id = "__demo_hide"; document.head.append(st); } st.textContent += ${JSON.stringify(s.hide)} + "{visibility:hidden!important}"; })()`);
    else if (s.eval) log(JSON.stringify(await evaluate(this.c, s.eval)));
    else throw new Error("unknown step " + JSON.stringify(s));
  }
}

async function main() {
  const [cmd, a1, a2, a3] = process.argv.slice(2);
  if (cmd === "launch") {
    fs.mkdirSync(PROFILE, { recursive: true });
    const args = ["-na", "Google Chrome", "--args", `--user-data-dir=${PROFILE}`, `--remote-debugging-port=${PORT}`, "--remote-allow-origins=http://127.0.0.1",
      "--no-first-run", "--no-default-browser-check", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
      "--disable-background-timer-throttling", "--window-size=1500,960", "--window-position=60,60", a1 || "https://claude.ai/new"];
    spawn("open", args, { detached: true, stdio: "ignore" }).unref();
    for (let i = 0; i < 40; i++) { await sleep(500); const r = await fetch(`http://127.0.0.1:${PORT}/json/version`).catch(() => null); if (r) { log("demo Chrome is up: " + (await r.json()).Browser); return; } }
    throw new Error("the demo Chrome didn't come up");
  }
  if (cmd === "quit") { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`).catch(() => null); if (!r) return log("not running");
    const c = await CDP.open((await r.json()).webSocketDebuggerUrl); await c.send("Browser.close").catch(() => { }); c.close(); return log("closed"); }
  if (cmd === "look") { const c = await pageFor(a1); console.log(JSON.stringify(await evaluate(c, LOOK), null, 1)); c.close(); return; }
  if (cmd === "tab") {
    const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURI(a1 || "about:blank")}`, { method: "PUT" });
    if (!r.ok) throw new Error("couldn't open a tab: " + r.status); return log("opened " + (await r.json()).url);
  }
  if (cmd === "peek") {
    // Read the page while a take records, without touching its viewport or pointer: node demo.mjs peek <match> "<js expression>"
    const r = await fetch(`http://127.0.0.1:${PORT}/json/list`); const p = (await r.json()).find(t => t.type === "page" && t.url.includes(a1 || ""));
    if (!p) throw new Error("no tab with " + a1); const c = await CDP.open(p.webSocketDebuggerUrl);
    console.log(JSON.stringify(await evaluate(c, a2 || "location.href"))); c.close(); return;
  }
  if (cmd === "shot") { const c = await pageFor(a2); await new Runner(c, ".").shot(a1); c.close(); return; }
  if (cmd === "encode") {
    const dir = path.resolve(a1), mp4 = a2 || dir.replace(/\.frames\/?$/, "") + ".mp4";
    const secs = encodeFrames(dir, mp4); log(`encoded ${mp4}: ${secs.toFixed(1)} s`); if (a3 === "--clean") fs.rmSync(dir, { recursive: true, force: true }); return;
  }
  if (cmd === "run") {
    const steps = JSON.parse(fs.readFileSync(a1, "utf8")); fs.mkdirSync(a2, { recursive: true });
    const c = await pageFor(a3); const r = new Runner(c, a2);
    try { for (const [i, s] of steps.entries()) { log(`step ${i + 1}/${steps.length}: ${JSON.stringify(s).slice(0, 110)}`); await r.step(s); } }
    catch (e) { if (r.rec) await r.stopRec().catch(() => { }); await r.shot(path.join(a2, "failed.png")).catch(() => { }); throw e; }
    finally { if (r.rec) await r.stopRec().catch(() => { }); c.close(); }
    return;
  }
  log("node demo.mjs launch | look [match] | shot out.png [match] | run steps.json outdir [match] | encode name.frames [out.mp4] | quit");
}
main().then(() => process.exit(0), e => { console.error("demo: " + e.message); process.exit(1); });
