#!/usr/bin/env node
// frame-states.mjs: what every frame of a composed project shows, as a fingerprint, without rendering it.
// For preview.py: two frames with the same fingerprint (and the same video pictures under them) render the same.
//
//   node frame-states.mjs --public videos/<p>/public --out states.json [--hashes assets.json] [--fps 30]
//
// It serves public/ on localhost (videos and sounds left out: their pictures are compared by preview.py), loads
// index.html in HyperFrames' own headless Chrome, and for each frame k seeks the registered GSAP timeline to k/fps
// and hashes the stage: every element's attributes but data-*, its text (not <script>/<style>: never drawn, and the
// timeline's script holds every time, so a retimed card would change every frame), which timed clips are on (a clip that is
// off is one token: its contents can't show), numbers rounded to 4 places (GSAP's own precision: coarser rounding
// would call a slow zoom's frames equal when they are pixels apart), and asset paths replaced by the file's
// hash (--hashes). Each <video>'s frame is written out separately: [slot, media frame] (-1 while it is off).
// Output: {"fps", "frames", "duration", "videos": [{"id", "src"}], "dom": [hash per frame], "media": [[f0, f1..]]}
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";

const argv = process.argv.slice(2);
const opt = (k, d) => { const i = argv.indexOf("--" + k); return i >= 0 ? argv[i + 1] : d; };
const PUB = path.resolve(opt("public", "")), OUT = opt("out", ""), FPS = Number(opt("fps", "30"));
if (!PUB || !OUT || !fs.existsSync(path.join(PUB, "index.html"))) { console.error("usage: --public <dir with index.html> --out states.json"); process.exit(2); }
const HASHES = opt("hashes") ? JSON.parse(fs.readFileSync(opt("hashes"), "utf8")) : {};

function newest(globDir, rel) {          // the newest install of a package in npx's cache (what `npx hyperframes` runs)
  const out = [];
  if (!fs.existsSync(globDir)) return null;
  for (const d of fs.readdirSync(globDir)) {
    const p = path.join(globDir, d, "node_modules", rel);
    if (fs.existsSync(path.join(p, "package.json"))) out.push([fs.statSync(path.join(p, "package.json")).mtimeMs, p]);
  }
  out.sort((a, b) => b[0] - a[0]);
  return out.length ? out[0][1] : null;
}
const NPX = path.join(os.homedir(), ".npm", "_npx");
const pptrDir = process.env.PUPPETEER_CORE_DIR || newest(NPX, "puppeteer-core");
if (!pptrDir) { console.error("puppeteer-core not found (run `npx hyperframes --version` once, or set PUPPETEER_CORE_DIR)"); process.exit(2); }
const require = createRequire(path.join(pptrDir, "package.json"));
const puppeteer = require(pptrDir);

function chromePath() {
  if (process.env.HF_CHROME) return process.env.HF_CHROME;
  const roots = [path.join(os.homedir(), ".cache", "hyperframes", "chrome", "chrome-headless-shell"),
                 path.join(os.homedir(), ".cache", "puppeteer", "chrome-headless-shell")];
  const found = [];
  for (const r of roots) {
    if (!fs.existsSync(r)) continue;
    for (const v of fs.readdirSync(r)) {
      for (const sub of ["chrome-headless-shell-mac-arm64", "chrome-headless-shell-mac-x64", "chrome-headless-shell-linux64"]) {
        const exe = path.join(r, v, sub, "chrome-headless-shell");
        if (fs.existsSync(exe)) found.push([fs.statSync(exe).mtimeMs, exe]);
      }
    }
  }
  found.sort((a, b) => b[0] - a[0]);
  return found.length ? found[0][1] : null;
}

const MEDIA = /\.(mp4|mov|webm|m4v|mkv|mp3|wav|m4a|aac|ogg)$/i;
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".svg": "image/svg+xml", ".webp": "image/webp",
  ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf" };
const server = http.createServer((req, res) => {
  const rel = decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/+/, "");
  const p = path.resolve(PUB, rel || "index.html");
  if (!p.startsWith(PUB) || MEDIA.test(p) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "content-type": TYPES[path.extname(p).toLowerCase()] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});
await new Promise(r => server.listen(0, "127.0.0.1", r));
const base = "http://127.0.0.1:" + server.address().port + "/";

const exe = chromePath();
const browser = await puppeteer.launch({ headless: true, executablePath: exe || undefined,
  args: ["--no-sandbox", "--mute-audio", "--autoplay-policy=no-user-gesture-required", "--window-size=1920,1080"] });
let code = 0;
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080 });
  page.on("pageerror", e => console.error("page error:", e.message));
  await page.goto(base + "index.html", { waitUntil: "load", timeout: 120000 });
  await page.waitForFunction(() => window.__timelines && Object.keys(window.__timelines).length > 0, { timeout: 30000 });
  await page.evaluate(() => document.fonts && document.fonts.ready);
  const setup = await page.evaluate((hashes, fps, dumpAt) => {
    const stage = document.getElementById("stage") || document.querySelector("[data-composition-id]");
    const tl = Object.values(window.__timelines)[0];
    tl.pause();
    const dur = Number(stage.getAttribute("data-duration")) || tl.duration();
    const num = (el, k) => { const v = el.getAttribute(k); return v === null || v === "" ? null : Number(v); };
    const clips = [], videos = [];
    for (const el of stage.querySelectorAll("[data-start]")) {
      const s = num(el, "data-start"), d = num(el, "data-duration");
      if (s === null) continue;
      const end = d === null ? Infinity : s + d;
      if (el.tagName === "VIDEO") {
        const ms = num(el, "data-playback-start") ?? num(el, "data-media-start") ?? 0;
        let rate = num(el, "data-playback-rate"); rate = rate && rate > 0 ? Math.max(0.1, Math.min(10, rate)) : 1;
        videos.push({ el, s, end, ms, rate, id: el.id || ("video-" + videos.length), src: el.getAttribute("src") || "" });
      } else if (el.tagName !== "AUDIO") clips.push({ el, s, end });
    }
    const clipOf = new Map(clips.map((c, i) => [c.el, i]));
    window.__fs = { stage, tl, dur, clips, videos, clipOf, hashes, fps, dump: dumpAt };
    return { dur, videos: videos.map(v => ({ id: v.id, src: v.src })), clips: clips.length };
  }, HASHES, FPS, process.env.FS_DUMP ? Number(process.env.FS_DUMP) : -1);
  const N = Math.ceil(setup.dur * FPS - 1e-6);
  const dom = new Array(N), media = new Array(N);
  const BATCH = 300;
  const t0 = Date.now();
  for (let k0 = 0; k0 < N; k0 += BATCH) {
    const part = await page.evaluate((k0, k1) => {
      const F = window.__fs, out = [], med = [];
      const SKIP = new Set(["SCRIPT", "STYLE", "TEMPLATE", "NOSCRIPT", "AUDIO"]);
      const round = s => s.replace(/-?\d+\.\d{5,}/g, m => String(Math.round(Number(m) * 10000) / 10000));
      const mapSrc = v => { const k = v.replace(/^\.?\//, "").split(/[?#]/)[0]; return F.hashes[k] || v; };
      const h53 = (str, seed) => {        // cyrb53
        let h1 = 0xdeadbeef ^ seed, h2 = 0x41c6ce57 ^ seed;
        for (let i = 0; i < str.length; i++) { const c = str.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); }
        h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
        h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
        return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
      };
      for (let k = k0; k < k1; k++) {
        const t = k / F.fps;
        F.tl.totalTime(t, false);
        const on = F.clips.map(c => t >= c.s - 1e-9 && t < c.end - 1e-9);
        const parts = [];
        const walk = el => {
          if (SKIP.has(el.tagName)) return;             // never drawn (and the timeline's own script holds every time)
          const ci = F.clipOf.get(el);
          if (ci !== undefined && !on[ci]) { parts.push("<off#" + ci + ">"); return; }
          let s = "<" + el.tagName;
          for (const a of el.attributes) {
            const n = a.name;
            if (n.startsWith("data-")) continue;
            let v = a.value;
            if (n === "src" || n === "href" || n === "xlink:href" || n === "poster") v = mapSrc(v);
            else if (v.indexOf("url(") >= 0) v = v.replace(/url\((['"]?)([^'")]+)\1\)/g, (m, q, u) => "url(" + mapSrc(u) + ")");
            s += " " + n + "=" + round(v);
          }
          parts.push(s + ">");
          for (const c of el.childNodes) {
            if (c.nodeType === 1) walk(c);
            else if (c.nodeType === 3 && c.data.trim()) parts.push(c.data);
          }
          parts.push("</>");
        };
        walk(F.stage);
        const str = parts.join("");
        if (k === F.dump) window.__fsDump = str;
        out.push(h53(str, 1) + h53(str, 7));
        med.push(F.videos.map(v => (t >= v.s - 1e-9 && t < v.end - 1e-9) ? Math.floor((v.ms + (t - v.s) * v.rate) * F.fps + 1e-6) : -1));
      }
      return { out, med };
    }, k0, Math.min(N, k0 + BATCH));
    for (let i = 0; i < part.out.length; i++) { dom[k0 + i] = part.out[i]; media[k0 + i] = part.med[i]; }
    if (process.env.FS_DUMP && Number(process.env.FS_DUMP) >= k0 && Number(process.env.FS_DUMP) < k0 + BATCH)
      fs.writeFileSync(OUT + ".frame-" + process.env.FS_DUMP + ".txt", await page.evaluate(() => window.__fsDump || ""));
    if (process.env.FS_PROGRESS) process.stderr.write(`\r${Math.min(N, k0 + BATCH)}/${N}`);
  }
  if (process.env.FS_PROGRESS) process.stderr.write("\n");
  fs.writeFileSync(OUT, JSON.stringify({ fps: FPS, frames: N, duration: setup.dur, videos: setup.videos, dom, media,
    seconds: Math.round((Date.now() - t0) / 100) / 10 }));
  console.log(`${N} frames fingerprinted in ${((Date.now() - t0) / 1000).toFixed(1)} s (${setup.clips} clips, ${setup.videos.length} videos)`);
} catch (e) {
  console.error("frame-states failed:", e && e.stack || e); code = 1;
} finally {
  await browser.close(); server.close();
}
process.exit(code);
