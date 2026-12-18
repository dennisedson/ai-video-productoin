// Video Studio: board, video page, review. Plain JS, no build. Talks to server.py.
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#app");
let timers = [], pvJust = false;
const following = new Set();
const clearTimers = () => { timers.forEach(clearInterval); timers = []; };

async function api(path, opts = {}) {
  const o = { method: opts.method || "GET", headers: { "Content-Type": "application/json" } };
  if (o.method !== "GET") o.headers["X-Studio"] = "1";
  if (opts.body !== undefined) o.body = JSON.stringify(opts.body);
  const r = await fetch(path, o);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(msg) {
  const t = document.createElement("div"); t.className = "toast"; t.textContent = msg; document.body.append(t);
  setTimeout(() => t.remove(), 2600);
}
const media = (name, rel) => `/media/${encodeURIComponent(name)}/${rel.split("/").map(encodeURIComponent).join("/")}`;

// ---- markdown (enough for briefs, scripts, write-ups) ----------------------------------------------------------
function md(src) {
  const lines = String(src || "").split("\n"); let out = [], i = 0;
  const LI = /^(\s*)([-*•]|\d+[.)]) +(.*)$/, ind = x => x.replace(/\t/g, "    ").length;
  const list = () => {
    const m0 = lines[i].match(LI), base = ind(m0[1]), ord = /\d/.test(m0[2]), items = [];
    while (i < lines.length) {
      const l = lines[i], m = l.match(LI);
      if (!l.trim()) {
        let j = i + 1; while (j < lines.length && !lines[j].trim()) j++;
        const n = j < lines.length && lines[j].match(LI);
        if (n && ind(n[1]) >= base && (ind(n[1]) > base || /\d/.test(n[2]) === ord)) { i = j; continue; }
        break;
      }
      if (m && ind(m[1]) > base && items.length) { items[items.length - 1] += list(); continue; }
      if (m && ind(m[1]) === base && /\d/.test(m[2]) === ord) {
        const t = m[3].match(/^\[( |x)\] +(.*)$/i);          // "- [ ] ..." a checklist item, ticked here as you go
        items.push(t ? `<label class="todo"><input type="checkbox"${t[1].trim() ? " checked" : ""}> ${inline(t[2])}</label>` : inline(m[3])); i++; continue;
      }
      if (!m && ind(l.match(/^\s*/)[0]) > base && items.length) { items[items.length - 1] += " " + inline(l.trim()); i++; continue; }
      break;
    }
    const n0 = ord ? parseInt(m0[2], 10) : 1, tag = ord ? "ol" : "ul";
    return `<${tag}${n0 > 1 ? ` start="${n0}"` : ""}>` + items.map(x => `<li>${x}</li>`).join("") + `</${tag}>`;
  };
  const inline = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*])\*([^*]+)\*/g, "$1<i>$2</i>").replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2" target="_blank">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s)<]+)/g, '$1<a href="$2" target="_blank">$2</a>');
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) { const lab = l.replace(/^```/, "").trim(); const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++;
      out.push((lab ? `<div class="small muted">${esc(lab)}</div>` : "") + `<div class="copybox"><button type="button" class="copy" title="Copy this box">Copy</button><pre><code>${esc(buf.join("\n"))}</code></pre></div>`); continue; }
    if (/^#{1,4} /.test(l)) { const n = l.match(/^#+/)[0].length; out.push(`<h${n + 1}>${inline(l.replace(/^#+ /, ""))}</h${n + 1}>`); i++; continue; }
    if (/^\s*>/.test(l)) { const buf = []; while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*> ?/, "")); out.push(`<blockquote>${inline(buf.join(" "))}</blockquote>`); continue; }
    if (/^\|/.test(l)) { const rows = []; while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const body = rows.filter(r => !/^\|\s*-/.test(r));
      out.push("<table>" + body.map((r, k) => "<tr>" + cells(r).map(c => k ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join("") + "</tr>").join("") + "</table>"); continue; }
    if (LI.test(l)) { out.push(list()); continue; }
    if (/^\s*(→|->)\s*demo:/i.test(l)) { out.push(`<p><span class="pill">demo</span> ${inline(l.replace(/^\s*(→|->)\s*demo:\s*/i, ""))}</p>`); i++; continue; }
    if (!l.trim()) { i++; continue; }
    const buf = []; while (i < lines.length && lines[i].trim() && !/^(#|```|\||\s*>|\s*([-*•]|\d+[.)]) )/.test(lines[i])) buf.push(lines[i++]);
    out.push(`<p>${inline(buf.join(" "))}</p>`);
  }
  return out.join("\n");
}

// Every box in a rendered document copies as it is (YOUTUBE.md's title, description, tags, the script's copy blocks).
document.addEventListener("click", async ev => {
  const b = ev.target.closest(".copybox > .copy");
  if (!b) return;
  const text = b.parentElement.querySelector("code").textContent;
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const ta = document.createElement("textarea"); ta.value = text; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove(); }
  b.textContent = "Copied"; b.classList.add("done");
  setTimeout(() => { b.textContent = "Copy"; b.classList.remove("done"); }, 1400);
});

// ---- router -----------------------------------------------------------------------------------------------------
let PH = [], editors = [];
const leaving = [], onLeave = fn => leaving.push(fn);
const flushSaves = () => Promise.all(editors.filter(e => e.dirty()).map(e => e.save().catch(() => {})));
async function route() {
  clearTimers();
  while (leaving.length) { try { leaving.pop()(); } catch (e) { } }
  await flushSaves(); editors = [];
  const [hp, hq] = location.hash.replace(/^#\/?/, "").split("?");
  const h = hp.split("/").map(decodeURIComponent);
  document.querySelector("#nav-an")?.classList.toggle("on", h[0] === "a");
  try {
    if (h[0] === "a") return await analyticsPage(h, new URLSearchParams(hq || ""));
    if (h[0] === "s" && h[1]) return await seriesPage(h[1]);
    if (h[0] === "v" && h[1]) return h[2] === "review" ? await videoPage(h[1], "", "", h[3] || "B") : await videoPage(h[1], h[2], h[3]);
    return await board();
  } catch (e) { plainPage(); app.innerHTML = `<div class="panel">Something went wrong: ${esc(e.message)}</div>`; }
}
window.addEventListener("hashchange", route);
const crumbs = html => { $("#crumbs").innerHTML = html; };
const plainPage = () => { document.body.classList.remove("has-bar", "drawer-open"); app.style.minHeight = ""; lastStep = ""; };
function measure() {
  const r = document.documentElement.style, bar = $("#stepbar"), top = $("#top");
  if (bar) r.setProperty("--bar-h", bar.offsetHeight + "px");
  if (top) r.setProperty("--top-h", top.offsetHeight + "px");
}
window.addEventListener("resize", measure);

// ---- board ------------------------------------------------------------------------------------------------------
let boardSeries = "";
try { boardSeries = localStorage.getItem("studio-series") || ""; } catch (e) { /* private window */ }
const boardCost = c => c.final && c.final_usd != null ? `Cost $${Number(c.final_usd).toFixed(2)}`
  : [c.credits ? `${Math.round(c.credits * 10) / 10} HeyGen credits` : "", c.claude_usd ? `Claude ~$${Number(c.claude_usd).toFixed(2)}` : ""].filter(Boolean).join(" · ");
const lenBadge = (m, t = 6, mx = 10) => m == null ? "" : `<span class="pill len ${m > mx ? "over" : m > t ? "warn" : "okay"}">${m} min</span>`;
async function board() {
  plainPage(); crumbs("");
  let { videos, phases } = await api("/api/videos"); PH = phases;
  const { series } = await api("/api/series");
  if (boardSeries) videos = videos.filter(v => (v.series || []).includes(boardSeries));
  const byPhase = Object.fromEntries(phases.map(p => [p.id, []]));
  videos.forEach(v => (byPhase[v.phase] || (byPhase[v.phase] = [])).push(v));
  app.innerHTML = `<div class="row" style="margin-bottom:12px;justify-content:flex-start;gap:12px">
      <select id="sfilter" style="max-width:320px"><option value="">Every video</option>${series.map(x => `<option ${x.title === boardSeries ? "selected" : ""}>${esc(x.title)}</option>`).join("")}</select>
      ${series.map(x => `<a class="pill" href="#/s/${x.slug}">${esc(x.title)}</a>`).join(" ")}<span style="flex:1"></span></div>
    <div class="board">${phases.map(p => `<section class="col"><h3><span>${esc(p.title)}</span><span>${byPhase[p.id].length || ""}</span></h3>
    ${byPhase[p.id].map(v => `<a class="card ${v.waiting_on.startsWith("you") || v.needs_you ? "you" : ""}" href="#/v/${encodeURIComponent(v.name)}">
      <div class="t">${esc(v.title)} ${v.needs_you ? `<span class="badge" title="${v.needs_you} thing${v.needs_you === 1 ? "" : "s"} waiting on you">${v.needs_you}</span>` : ""}</div>
      <div class="small muted">${esc(v.name)} ${lenBadge(v.minutes)}${v.archived ? ' <span class="pill">archived</span>' : ""}</div>
      ${v.cost && (v.cost.credits || v.cost.claude_usd) ? `<div class="small muted cost-line">${esc(boardCost(v.cost))}</div>` : ""}
      ${(v.series || []).length ? `<div class="small">${v.series.map(x => `<span class="pill">${esc(x)}</span>`).join(" ")}</div>` : ""}
      <div class="w">Waiting on ${esc(v.waiting_on)}</div></a>`).join("")}</section>`).join("")}</div>`;
  $("#sfilter").onchange = e => { boardSeries = e.target.value; try { localStorage.setItem("studio-series", boardSeries); } catch (er) { /* fine */ } board(); };
  timers.push(setInterval(async () => { if (!document.hidden && location.hash.replace(/^#\/?/, "") === "" && !document.activeElement.matches("select")) board(); }, 15000));
}

$("#new-video").onclick = () => {
  const d = $("#dlg");
  d.innerHTML = `<form method="dialog" class="stack"><h2>New video</h2>
    <div><label>Working title</label><input name="title" required placeholder="Find stale deals with the Agent CLI"></div>
    <div><label>Folder name (optional; made from the title)</label><input name="name" placeholder="agents-3"></div>
    <div><label>Where the idea comes from</label><select name="origin">
      <option value="colleague">A colleague's work (an exercise, a post, a demo)</option>
      <option value="problem">A problem to solve</option>
      <option value="feature">A new feature</option>
      <option value="finished">A finished video that only needs packaging</option></select></div>
    <div class="row"><div><label>Series (comma-separated; a video can be in several)</label><input name="series" placeholder="HubSpot Is Going Headless"></div>
      <div><label>Presenter or colleague</label><input name="presenter" placeholder="Dennis"></div></div>
    <div class="row"><button class="btn" value="cancel">Cancel</button><button class="btn primary" value="ok">Create</button></div></form>`;
  d.showModal();
  d.querySelector("form").onsubmit = async ev => {
    if (ev.submitter?.value !== "ok") return;
    ev.preventDefault();
    const f = Object.fromEntries(new FormData(ev.target)); f.series = (f.series || "").split(",").map(x => x.trim()).filter(Boolean);
    try { const r = await api("/api/videos", { method: "POST", body: f }); d.close(); location.hash = `#/v/${r.name}`; }
    catch (e) { toast(e.message); }
  };
};

// ---- video page -------------------------------------------------------------------------------------------------
const ACTION_LABELS = {
  sheets: "Make teleprompter and recording sheet", "finder-raw": "Open raw/ in Finder", "start-cut": "Start the cut",
  "start-cut-fast": "Start the cut (rush)", "approve-a": "Approve the cut", "rerun-cut": "Rerun the cut stage",
  "approve-b": "Approve the storyboard", "rerun-storyboard": "Rerun the storyboard stage", import: "Import the render",
  youtube: "Rebuild the YouTube package", shorten: "Shorten links", thumb: "Redraw thumbnails", drive: "Copy to Drive",
  archive: "Archive the project to Drive", unarchive: "Bring the project back from Drive",
  "scenes-quote": "Quote the scenes with HeyGen", "scenes-preview": "Put the preview together",
};
const STAGES = {
  queued: "queued for the cut", cutting: "cutting", "awaiting-A": "waiting for you at Checkpoint A", storyboarding: "building the storyboard",
  "awaiting-B": "waiting for you at Checkpoint B", rendering: "rendering", "awaiting-music": "waiting for the music pick",
  "awaiting-import": "waiting for the render to come back", "awaiting-host": "waiting for the home Mac", transcribing: "transcribing",
  drafting: "drafting the YouTube package", "youtube-ready": "done (the YouTube package is ready)", done: "done (rendered)",
  failed: "stopped (the last stage failed; yt log shows why)",
};
const TOOLS = ["review", "panels", "forms", "actions", "docs", "show", "approve"];
let cur = null, here = {}, lastStep = "", navId = 0, drawerTab = "", drawerLast = "chat", arriving = "";
try { drawerTab = localStorage.getItem("studio-drawer") || ""; drawerLast = localStorage.getItem("studio-drawer-last") || "chat"; } catch (e) { }
const vurl = (name, pid, sid) => `#/v/${encodeURIComponent(name)}` + (pid ? `/${pid}` + (sid ? `/${sid}` : "") : "");
const slugOf = x => String(x).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const pIdx = (d, id) => d.phases.findIndex(x => x.id === id);
const stepsOf = (d, p) => p.steps.filter(s => (!s.profile || s.profile === d.video.profile) && (!s.route || s.route === (d.route || "record")));
const allSteps = d => d.phases.flatMap(p => stepsOf(d, p).map(s => [p, s]));
const derivedOf = (d, p, s) => (d.derived || {})[`${p.id}/${s.id}`];
const isDone = (d, p, s) => pIdx(d, p.id) < pIdx(d, d.phase) || (derivedOf(d, p, s) !== undefined ? derivedOf(d, p, s) : ((d.progress[p.id] || {}).done || []).includes(s.id));
const gateStep = t => (t.actions || []).includes("start-cut");
const cap1 = x => String(x || "").replace(/^./, c => c.toUpperCase());
const openStep = (d, p) => { const ss = stepsOf(d, p); return p.id === d.phase ? ss.find(s => !isDone(d, p, s)) || ss[ss.length - 1] : ss[0]; };
const stageText = st => STAGES[st] || st;
function toolsOf(d, p, s) {
  if (d.phases.some(x => x.steps.some(y => TOOLS.some(k => k in y)))) return s;
  const k = p.steps.indexOf(s);
  return { ...s, ...(k === 0 && p.review ? { review: p.review } : {}), forms: (p.forms || []).map(f => f.id).filter(f => f !== "freeform"),
    actions: p.actions || [], docs: p.docs || [], ...(k === p.steps.length - 1 && ["ideation", "script", "results"].includes(p.id) ? { approve: true } : {}) };
}
const busy = () => {
  const a = document.activeElement;
  return editors.some(e => e.dirty()) || (a && a.matches("input:not([readonly]), textarea:not([readonly]), select")) || $("#dlg").open || [...document.querySelectorAll("video")].some(x => !x.paused);
};
const stale = () => $("#stale")?.removeAttribute("hidden");
const refreshAfter = (t, act) => t.review || act === "finder-raw" ? stale : () => (busy() ? stale() : route());

async function videoPage(name, pid, sid, review) {
  const me = ++navId;
  const d = await api(`/api/videos/${encodeURIComponent(name)}`);
  if (me !== navId) return;
  cur = d; PH = d.phases;
  const v = d.video, all = allSteps(d);
  const hit = review && all.find(([x, y]) => toolsOf(d, x, y).review === review);
  const p = hit ? hit[0] : d.phases.find(x => x.id === pid) || d.phases[pIdx(d, d.phase)] || d.phases[0];
  const ss = stepsOf(d, p), s = hit ? hit[1] : ss.find(x => x.id === sid) || openStep(d, p);
  const url = vurl(name, p.id, s.id);
  if (location.hash !== url) history.replaceState(null, "", url);
  here = { phase: p.id, step: s.id };
  const t = toolsOf(d, p, s), at = all.findIndex(([x, y]) => x === p && y === s), k = ss.indexOf(s);
  const past = pIdx(d, p.id) < pIdx(d, d.phase), done = isDone(d, p, s), cp = d.phases[pIdx(d, d.phase)] || p;
  const act = (t.actions || []).find(a => a === "approve-a" || a === "approve-b");
  const clicked = act && approving[`${name}/${act}`] && Date.now() - approving[`${name}/${act}`] < 15 * 60000;
  const g = d.cut_gate || {}, gate = gateStep(t) && p.id === d.phase && !g.started;
  const go = t.approve && p.id === d.phase && !(d.progress[p.id] || {}).approved ? ["approve", t.title]
    : act && d.stage === (act === "approve-a" ? "awaiting-A" : "awaiting-B") ? (clicked ? ["started", "Approved, starting"] : ["act", ACTION_LABELS[act]])
    : gate ? (g.running ? ["started", "Starting the cut"] : g.ready ? ["cut", "Start the cut"] : ["wait", "Start the cut", cap1((g.blockers || [])[0] || "not ready yet")]) : null;
  const mine = d.jobs.filter(j => j.phase === p.id && j.step === s.id);
  const fs = (d.first || {})[`${p.id}/${s.id}`] || {}, locked = !!fs.running || !!(fs.fix && fs.fix.running) || mine.some(j => j.running);
  const say = x => esc(String(x || "").replace(/<this video's name>|<name>/g, name));
  crumbs(`<a href="#/">Board</a> › ${esc(v.title || name)}`);
  const keep = lastStep === url ? window.scrollY : null;
  if (keep != null) app.style.minHeight = app.offsetHeight + "px";
  app.innerHTML = `<div class="vpage${t.review ? " wide" : ""}">${vheadHtml(d)}${workingHtml(d)}${noticesHtml(d, t)}
    <section class="step">
      <div class="step-head">
        <div class="eyebrow"><span>${esc(p.title)} · step ${k + 1} of ${ss.length}</span>${p.where === "home" ? '<span class="pill">home Mac</span>' : ""}
          ${past || t.approve || act || gateStep(t) || derivedOf(d, p, s) !== undefined ? "" : `<label class="donebox"><input type="checkbox" id="step-done" ${done ? "checked" : ""}> Done</label>`}</div>
        <h1>${esc(s.title)}</h1>
        <p class="lead">${say(s.instructions)}</p>
        ${k === 0 && p.goal ? `<p class="goal"><span>The stage</span>${esc(p.goal)}</p>` : ""}
        ${p.id !== d.phase ? elsewhereHtml(d, p, cp) : ""}
      </div>
      <div class="tools">${s.first ? firstHtml(s.first, fs) : ""}${toolsHtml(d, p, t, go)}</div>
      ${t.review ? "" : `<div class="runs"><h3>Runs on this step</h3><div id="jobs"></div></div>`}
      ${freeformHtml(p)}
    </section></div>
    ${barHtml(d, p, s, all[at - 1], all[at + 1], go)}${drawerHtml(d)}`;
  document.body.classList.add("has-bar");
  bindVhead(name, d);
  bindQuestions(name);
  bindSplit(name);
  bindTools(name, d, p, s, t, locked);
  bindFirst(name, p, s, fs);
  bindAsks(name, t);
  bindBar(name, p, s, t, all[at + 1], done || past, d);
  bindDrawer();
  if (t.review) reviewUI($("#review"), name, t.review, d, mine);
  else renderJobs($("#jobs"), name, mine, refreshAfter(t));
  chat(name);
  measure();
  if (keep != null) { window.scrollTo(0, keep); setTimeout(() => { app.style.minHeight = ""; }, 1500); }
  else { app.style.minHeight = ""; window.scrollTo(0, 0); lastStep = url; }
  watchVideo(name, d, p);
  tickWorking(d);
  const came = arriving === "*" || arriving === url; arriving = "";
  if (came && s.first && fs.auto) autoFirst(name, p, s);
}

function checkHtml(f, st) {
  const fx = st.fix, ready = /^\W*ready\b/i.test((st.reply || "").trim());
  const head = (txt, right = "") => `<div class="go"><span class="who">Claude first</span>${txt}<span style="flex:1"></span>${right}</div>`;
  const found = open => st.reply ? `<details class="first-check"${open ? " open" : ""}><summary>What the check found <span class="muted small">${esc(st.started || "")}</span></summary><div class="first-reply">${md(st.reply)}</div></details>` : "";
  const fixRow = label => `<div class="fixrow go"><input name="fixnote" placeholder="Anything Claude should know first (optional): a name, a title, what to skip" autocomplete="off"><button class="btn primary" data-fix>${label}</button></div>`;
  const wrap = (run, inner) => `<div class="panel first${run ? " running" : ""}" data-first-job="${esc(st.job)}" data-fix-job="${esc(fx ? fx.job : "")}">${inner}</div>`;
  if (st.running) return wrap(true, head('<b>Claude is checking it…</b><span class="small muted">Its notes show here.</span>'));
  if (fx && fx.running) return wrap(true, head(`<b>Claude is fixing what the check found…</b><span class="small muted">This step's documents unlock when it's done.</span>`) + found(false));
  if (fx && fx.exit != null && fx.exit !== 0) return wrap(false, head(`The fix stopped (exit ${esc(fx.exit)}): its log is under Runs.`) + fixRow("Try again") + found(true));
  if (fx) return wrap(false, head(`Claude fixed what it could <span class="muted small">${esc(fx.started || "")}</span>`,
    `${fx.undo ? '<button class="btn small" data-fix-undo>Undo the fixes</button>' : ""}<button class="btn small" data-first-go>Check again</button>`)
    + (fx.reply ? `<div class="first-reply">${md(fx.reply)}</div>` : "") + found(false));
  return wrap(false, head(`${ready ? "Claude checked it: ready." : "Claude checked it first:"} <span class="muted small">${esc(st.started || "")}</span>`, '<button class="btn small" data-first-go>Check again</button>')
    + `<div class="first-reply">${md(st.reply)}</div>` + (ready ? "" : fixRow("Fix these")));
}
function firstHtml(f, st) {
  if (f.fix && st.job && !(st.exit != null && st.exit !== 0) && (st.running || st.reply)) return checkHtml(f, st);
  const act = f.action && esc(ACTION_LABELS[f.action] || f.action), failed = st.exit != null && st.exit !== 0;
  if (f.quiet && !st.running && !st.waiting && !failed) return "";
  const check = !act && !(f.writes || []).length && !(f.adds || []).length;
  const body = st.running ? `<b>${act ? act + "…" : check ? "Claude is going first…" : "Claude is taking the first pass…"}</b><span class="small muted">${check ? "Its reply shows under Runs on this step." : `This step's documents unlock when it's done${act ? "" : "; then it's yours to refine"}.`}</span>`
    : st.waiting ? `<span>${act || "Claude's first pass"} starts on its own when “${esc(st.waiting)}” is done, so it works from what that run leaves.</span><span style="flex:1"></span><button class="btn small" data-first-go>Start it now</button>`
    : st.job && st.auto && f.stale_from ? `<span>Out of date: ${esc(f.stale_from)} changed since.</span><span style="flex:1"></span><button class="btn small primary" data-first-go>Rebuild</button>`
    : st.job ? `<span>${failed ? `${act || "Claude's first pass"} stopped (exit ${esc(st.exit)}): its log is under Runs.` : act ? act + ": done" : check ? (st.reply ? "Claude went first:" : "Claude went first; its reply is under Runs on this step.") : "Claude took the first pass; refine what you like."}
        <span class="muted small">${esc(st.started || "")}</span></span><span style="flex:1"></span>
        ${st.undo && !failed ? '<button class="btn small" data-first-undo>Undo it</button>' : ""}<button class="btn small" data-first-go>${failed ? "Try again" : act || check ? "Run it again" : "Redo the first pass"}</button>`
    : f.stale_from && /^it's up to date/.test(st.why || "") ? `<span>Up to date with ${esc(f.stale_from)}.</span><span style="flex:1"></span><button class="btn small" data-first-go>Rebuild anyway</button>`
    : `<button class="btn primary" data-first-go>${act || "Let Claude go first"}</button>
        <span class="small muted">${st.why ? `It didn't start on its own: ${esc(st.why)}.` : "It starts on its own when you get here with Next."}</span>`;
  return `<div class="panel first${st.running ? " running" : ""}" data-first-job="${esc(st.job || "")}"><div class="go"><span class="who">${act ? "Automatic" : "Claude first"}</span>${body}</div>
    ${check && st.reply && !st.running ? `<div class="first-reply">${md(st.reply)}</div>` : ""}</div>`;
}
function bindFirst(name, p, s, st) {
  const box = app.querySelector("[data-first-job]"); if (!box) return;
  const base = `/api/videos/${encodeURIComponent(name)}`;
  box.querySelector("[data-first-go]")?.addEventListener("click", async ev => {
    const b = ev.currentTarget, writes = (s.first.writes || []).join(" and ");
    if ((st.job || /^you've changed/.test(st.why || "")) && writes && !s.first.action
      && !confirm(`Claude rewrites ${writes}. What's there now is kept, and Undo puts it back.`)) return;
    b.disabled = true;
    try { await api(`${base}/first`, { method: "POST", body: { phase: p.id, step: s.id, auto: false } }); toast(s.first.action ? "Started" : "Claude is on it"); route(); }
    catch (e) { toast(e.message); b.disabled = false; }
  });
  const fixb = box.querySelector("[data-fix]"), note = box.querySelector("[name=fixnote]");
  fixb?.addEventListener("click", async () => {
    fixb.disabled = true;
    try { await api(`${base}/fix`, { method: "POST", body: { phase: p.id, step: s.id, note: note ? note.value : "" } }); toast("Claude is fixing what the check found"); route(); }
    catch (e) { toast(e.message); fixb.disabled = false; }
  });
  note?.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); fixb.click(); } });
  box.querySelector("[data-fix-undo]")?.addEventListener("click", async () => {
    if (!confirm("Put the documents back the way they were before the fixes? Changes since then are lost.")) return;
    try { const r = await api(`${base}/restore`, { method: "POST", body: { job: box.dataset.fixJob } }); toast(r.restored.length ? `Put back: ${r.restored.join(", ")}` : "Nothing to put back"); route(); }
    catch (e) { toast(e.message); }
  });
  box.querySelector("[data-first-undo]")?.addEventListener("click", async () => {
    if (!confirm("Put this step's documents back the way they were before Claude's first pass? Changes since then are lost.")) return;
    try { const r = await api(`${base}/restore`, { method: "POST", body: { job: box.dataset.firstJob } }); toast(r.restored.length ? `Put back: ${r.restored.join(", ")}` : "Nothing to put back"); route(); }
    catch (e) { toast(e.message); }
  });
}
async function autoFirst(name, p, s) {
  const r = await api(`/api/videos/${encodeURIComponent(name)}/first`, { method: "POST", body: { phase: p.id, step: s.id, auto: true } }).catch(() => null);
  if (r && r.job) { toast(s.first.action ? `${ACTION_LABELS[s.first.action] || s.first.action}: started` : "Claude is taking the first pass"); route(); }
  else if (r && r.waiting) { toast(`Claude goes first here when “${r.waiting}” is done`); route(); }
}

function workingHtml(d) {
  const w = d.working || [];
  if (!w.length) return "";
  return `<div class="working">${w.map(x => {
    const ph = d.phases.find(p => p.id === x.phase), st = ph && ph.steps.find(s => s.id === x.step);
    const what = x.kind === "stage" ? `The pipeline is ${esc(stageText(x.stage))}` : `${x.kind === "request" ? "Claude: " : ""}${esc(x.label.replace(/^First pass: /, ""))}`;
    return `<div class="wrow${x.typical ? " est" : ""}" data-t0="${x.t0 || 0}" data-typical="${x.typical || 0}" data-kind="${esc(x.kind)}" data-runs="${x.runs || 0}">
      <div class="go"><span class="wdot"></span><b>${what}</b>${st ? `<a class="small" href="${vurl(d.video.name, x.phase, x.step)}">on ${esc(st.short || st.title)}</a>` : ""}
        <span style="flex:1"></span><span class="small muted welapsed"></span>${x.kind === "stage" ? "" : '<button class="btn small" data-wlog>Log</button>'}</div>
      <div class="wbar"><i></i></div></div>`;
  }).join("")}</div>`;
}
function tickWorking(d) {
  const rows = [...app.querySelectorAll(".wrow")];
  if (!rows.length) return;
  const skew = (d.now || Date.now() / 1000) - Date.now() / 1000, mm = x => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}`;
  const about = s => s < 60 ? "under a minute" : s < 5400 ? `about ${Math.round(s / 60)} min` : `about ${(s / 3600).toFixed(1).replace(/\.0$/, "")} h`;
  const tick = () => rows.forEach(r => {
    const t0 = +r.dataset.t0, typ = +r.dataset.typical, el = Math.max(0, Date.now() / 1000 + skew - t0);
    const stage = r.dataset.kind === "stage", n = +r.dataset.runs, left = typ - el;
    const est = !typ ? "" : stage
      ? (left > 60 ? ` · ${about(left)} left` : " · nearly done, or running long") + ` (${n === 1 ? "the one earlier run" : `earlier runs`} here took ${about(typ)})`
      : ` · runs like this take ${about(typ)}`;
    r.querySelector(".welapsed").textContent = !t0 ? "" : `${mm(el)} so far${est}`;
    if (typ) r.querySelector(".wbar i").style.width = Math.min(95, Math.max(3, 100 * el / typ)) + "%";
  });
  tick(); timers.push(setInterval(tick, 1000));
  app.querySelectorAll("[data-wlog]").forEach(b => b.onclick = () => setDrawer("runs"));
}
function watchVideo(name, d, p) {
  const sig = x => JSON.stringify([x.phase, x.stage, x.raw, x.questions.map(q => [q.id, q.answer, q.sent]), x.pending_answers, x.split && x.split.status, x.progress, x.reviews, x.route, x.scenes, x.make, (x.working || []).map(w => w.id),
    x.cut_gate && [x.cut_gate.ready, x.cut_gate.started, x.cut_gate.running, x.cut_gate.blockers]]);
  const was = sig(d), mine = p.id === d.phase;
  timers.push(setInterval(async () => {
    if (document.hidden) return;
    const x = await api(`/api/videos/${encodeURIComponent(name)}`).catch(() => null);
    if (!x || sig(x) === was) return;
    const on = mine && pIdx(x, x.phase) > pIdx(x, p.id), sb = $("#stale");
    if (on && sb) { sb.dataset.go = vurl(name); sb.textContent = `Moved on to ${(x.phases[pIdx(x, x.phase)] || {}).short || x.phase} ›`; }
    if (busy()) stale(); else if (on) location.hash = vurl(name); else route();
  }, 8000));
}
async function goWith(name, from, at) {
  for (let k = 0; k < 15; k++) {
    const x = await api(`/api/videos/${encodeURIComponent(name)}`).catch(() => null);
    if (location.hash !== at) return;
    if (x && pIdx(x, x.phase) > pIdx(x, from)) { arriving = "*"; location.hash = vurl(name); return; }
    await new Promise(r => setTimeout(r, 1000));
  }
  route();
}

function vheadHtml(d) {
  const v = d.video, name = v.name, cp = d.phases[pIdx(d, d.phase)] || {};
  return `<div class="vhead"><div class="vt"><div class="vtitle"><h1>${esc(v.title || name)}</h1><button class="btn small" id="stale" hidden>Updated: refresh</button></div>
      <div class="muted small">${esc(name)} · ${esc(v.origin || "made before the studio")}${v.part ? ` · part ${v.part}` : ""} · in <b>${esc(cp.title || d.phase)}</b>${d.stage ? ` · pipeline ${esc(stageText(d.stage))}` : ""}</div></div>
    <div class="vtools">${(v.series || []).map(x => `<a class="pill" href="#/s/${encodeURIComponent(slugOf(x))}">${esc(x)}</a>`).join("")}
      <button class="btn small" id="edit-series">Series…</button>
      ${d.length.minutes != null ? lenBadge(d.length.minutes, d.length.target, d.length.max) : ""}
      ${d.cost ? `<button class="pill cost" id="cost-pill" title="What this video has spent: the breakdown">${esc(costLine(d.cost))}</button>` : ""}
      ${v.archived ? `<span class="pill" title="${esc(v.archived.folder + "/" + v.archived.zip)}">Archived to Drive</span>` : ""}
      <button class="btn small danger" id="del-video">Delete…</button></div></div>`;
}
function bindVhead(name, d) {
  const v = d.video;
  $("#stale").onclick = e => e.currentTarget.dataset.go ? (location.hash = e.currentTarget.dataset.go) : route();
  $("#cost-pill")?.addEventListener("click", () => setDrawer(drawerTab === "cost" ? "" : "cost"));
  $("#edit-series").onclick = () => editSeries(name, v.series || [], d.all_series || []);
  $("#del-video").onclick = () => {
    const dl = $("#dlg");
    dl.innerHTML = `<form method="dialog" class="stack"><h2>Delete ${esc(v.title || name)}?</h2>
      <p>The whole folder <code>videos/${esc(name)}/</code> goes to the Trash: recordings, cuts, renders, the YouTube package and its notes.
      You can put it back from the Trash. It's also taken out of its series.</p>
      <div><label>Type <b>${esc(name)}</b> to confirm</label><input name="c" autocomplete="off"></div>
      <div class="row"><button class="btn" value="cancel">Cancel</button><button class="btn danger" value="ok">Move to Trash</button></div></form>`;
    dl.showModal();
    dl.querySelector("form").onsubmit = async ev => {
      if (ev.submitter?.value !== "ok") return; ev.preventDefault();
      try { await api(`/api/videos/${name}/delete`, { method: "POST", body: { confirm: dl.querySelector("[name=c]").value.trim() } }); dl.close(); toast("Moved to the Trash"); location.hash = "#/"; }
      catch (e) { toast(e.message); }
    };
  };
}

const MOVES_ON = { ideation: "it moves on when you approve the brief", script: "it moves on when you approve the script",
  packaging: "Next from its last step moves it on", publish: "it moves on to Results once you record it as live (Record it)" };
function aheadWhy(d) {
  if (MOVES_ON[d.phase]) return MOVES_ON[d.phase];
  if (d.phase === "recording") return (d.cut_gate || {}).failed ? "its cut stopped, and Start the cut says why" : "it moves on to Cut when the cut starts (Start the cut)";
  if (d.stage === "awaiting-A") return "it moves on when you approve the cut";
  if (d.stage === "awaiting-B") return "it moves on when you approve the storyboard";
  return ["cut", "storyboard", "render"].includes(d.phase) && d.stage ? `the pipeline is ${stageText(d.stage)}` : "";
}
function elsewhereHtml(d, p, cp) {
  const ahead = pIdx(d, p.id) > pIdx(d, d.phase), why = ahead ? aheadWhy(d) : "";
  return `<p class="elsewhere small">This video is in <b>${esc(cp.title)}</b>${why ? `: ${esc(why)}` : ""}. <a href="${vurl(d.video.name, d.phase)}">Go there</a>${ahead && d.can_move === p.id
    ? ` or <button class="linkbtn" data-setphase>move it on to ${esc(p.short || p.title)}</button>` : ""}.</p>`;
}

function noticesHtml(d, t) {
  const prop = d.split && d.split.status === "proposed";
  const at = prop && allSteps(d).find(([x, y]) => (toolsOf(d, x, y).panels || []).includes("split"));
  const open = d.questions.filter(q => !q.answer && !(q.action === "split" && at));
  return (open.length ? `<div class="panel qbox"><h2>Questions for you</h2>${open.map(qHtml).join("")}</div>` : "") + answersNotice(d)
    + (at && !(t.panels || []).includes("split") ? `<div class="panel banner"><span>Claude proposes making this a series of ${d.split.parts.length} videos.</span>
      <a class="btn small" href="${vurl(d.video.name, at[0].id, at[1].id)}">See the proposal</a></div>` : "");
}

function toolsHtml(d, p, t, go) {
  return Object.keys(t).filter(k => TOOLS.includes(k)).map(k => {
    const val = t[k];
    if (k === "review") return '<div id="review"></div>';
    if (k === "panels") return val.map(x => panelHtml(d, x)).join("");
    if (k === "forms") return val.filter(id => !(t.first && t.first.form === id)).map(id => (p.forms || []).find(f => f.id === id)).filter(Boolean).map(askHtml).join("");
    if (k === "actions") return actionsHtml(d, val, go);
    if (k === "docs" || k === "show") return val.length ? docsHtml(d, val, k) : "";
    if (k === "approve" && val) return go ? "<button hidden data-approve></button>" : approveHtml(d, p, t);
    return "";
  }).join("");
}
function panelHtml(d, x) {
  const name = d.video.name;
  if (x === "materials") return `<div class="panel" id="materials">${materialsHtml(name, d.materials)}</div>`;
  if (x === "heygen") return d.video.profile === "hubspot" ? '<div class="panel" id="heygen"></div>' : '<div class="panel muted small">HeyGen lines are for HubSpot videos only.</div>';
  if (x === "split") return splitPanelHtml(d);
  if (x === "raw") return `<div class="panel"><div class="go"><h2 style="margin:0">raw/</h2><button class="btn small" data-act="finder-raw">Open raw/ in Finder</button></div>
    ${d.raw.length ? `<ul class="files">${d.raw.map(f => `<li>${esc(f)}</li>`).join("")}</ul>` : '<p class="muted small" style="margin:8px 0 0">Nothing in raw/ yet.</p>'}</div>`;
  if (x === "scenes") return scenesHtml(d);
  if (x === "storyboard") return storyboardHtml(d);
  if (x === "make") return makeHtml(d);
  if (x === "start") return startPanelHtml(d);
  if (x === "cost") return costPanelHtml(d);
  if (x === "length") return `<div class="panel" id="lenp">${lenLine(d, d.length.minutes)}</div>`;
  if (x === "thumbs") {
    const th = (d.reviews.package || {}).thumbs || [];
    return `<div class="panel"><h2>The thumbnails now</h2>${th.length ? `<div class="thumbs">${th.map(f => `<img src="${media(name, f)}" alt="${esc(f)}">`).join("")}</div>` : '<p class="muted small">None yet: redraw them below.</p>'}</div>`;
  }
  return "";
}
function startPanelHtml(d) {
  const g = d.cut_gate, name = d.video.name;
  if (!g) return "";
  const cp = d.phases[pIdx(d, d.phase)] || {};
  if (g.started) return `<div class="panel cutgate"><p style="margin:0">The cut has started: the video is in <b>${esc(cp.title || d.phase)}</b>${d.stage ? `, and the pipeline is ${esc(stageText(d.stage))}` : ""}. <a href="${vurl(name, d.phase)}">Go there</a>.</p></div>`;
  const sc = g.route === "scenes";
  const head = sc ? (g.ready ? `Every scene is made: ${esc(g.summary)}.` : `${esc(cap1(g.summary))} so far.`) : g.ready ? `In raw/: ${esc(g.summary)}.` : "Nothing in raw/ yet.";
  const what = sc ? "Claude transcribes each line, plans what's on screen under every sentence from your takes (the skill's scenes route), and builds the cut at 1080p with its review. It runs in the background, and its cost shows in the Cost pill."
    : "The cut stage runs in the background: the transcript, the paper cut and the camera check, then Claude for the judgment calls and the review.";
  return `<div class="panel cutgate"><h2>${g.ready ? "Ready for the cut" : "Before the cut"}</h2><p style="margin-top:0">${head}</p>
    ${g.failed ? `<div class="hg-err small">The last try stopped: ${esc(g.failed.replace(/^cut:\s*/, ""))}.${sc && /talking-head/.test(g.failed) ? " That was the camera cut, which a scenes video doesn't use: the cut that starts here is built from your scenes." : ""} ${g.ready ? "Start it again when you're ready." : "Fix what's below first."}</div>` : ""}
    ${(g.blockers || []).map(x => `<div class="hg-warn small">${esc(cap1(x))}.</div>`).join("")}
    ${(g.warnings || []).map(x => `<div class="small muted">${esc(cap1(x))}.</div>`).join("")}
    ${sc && !g.ready ? `<p class="small"><a href="${vurl(name, "recording", "make")}">Go to Make it ›</a></p>` : ""}
    ${sc && (g.blockers || []).some(x => /\(Me\)/.test(x)) ? `<div class="go"><span class="small muted">Recording yourself instead? Put the camera file in raw/ and the cut takes the camera route.</span><button class="btn small" data-act="finder-raw">Open raw/ in Finder</button></div>` : ""}
    <p class="small muted">${what} The video moves on to Cut, and a notification comes when Checkpoint A is ready to watch.</p>
    ${sc ? "" : `<div class="go"><button class="btn small" data-act="finder-raw">Open raw/ in Finder</button>${d.raw.length ? `<span class="small muted">${d.raw.map(esc).join(", ")}</span>` : ""}</div>`}</div>`;
}
const lenLine = (d, m) => m == null ? '<span class="muted small">No length yet: it comes from the read-aloud lines in SCRIPT.md (150 words a minute, 45 s a demo beat).</span>'
  : `${lenBadge(m, d.length.target, d.length.max)} <span class="small muted">${d.length.source === "cut" ? "the cut" : "estimated from SCRIPT.md"} · target under ${d.length.target} min, never over ${d.length.max}</span>`;
function scriptMinutes(text) {
  let words = 0, secs = 0;
  String(text || "").split("\n").forEach(l => {
    const t = l.trim();
    if (t.startsWith(">")) words += t.slice(1).split(/\s+/).filter(Boolean).length;
    const m = t.match(/^(?:→|->)\s*demo:(.*)$/i);
    if (m) { const x = m[1].match(/\(~\s*(\d+(?:\.\d+)?)\s*(s|sec|m|min)\w*\)/); secs += x ? +x[1] * (x[2].startsWith("m") ? 60 : 1) : 45; }
  });
  return words < 20 ? null : Math.round(Math.round(words / 150 * 60 + secs) / 6) / 10;
}
const WHO_LABEL = { me: "Me", avatar: "Avatar", voice: "Voice" };
const mclock = t => t == null ? "" : `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
const clockOf = t => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const isVid = f => /\.(mp4|mov|m4v|webm|mkv)$/i.test(f), isImg = f => /\.(png|jpe?g|gif|webp)$/i.test(f), base1 = f => String(f).split("/").pop();
const whoHtml = (cur, key) => `<div class="seg">${["me", "avatar", "voice"].map(w => `<button class="${cur === w ? "sel" : ""}" data-who="${w}" data-scene="${esc(key)}">${WHO_LABEL[w]}</button>`).join("")}</div>`;
const SCREEN_LABEL = { me: "Me", claude: "Claude" };
const screenHtml = (cur, key) => `<div class="seg">${["me", "claude"].map(w => `<button class="${cur === w ? "sel" : ""}" data-screen="${w}" data-scene="${esc(key)}">${SCREEN_LABEL[w]}</button>`).join("")}</div>`;
const waitDay = u => { const d = new Date(u + "T12:00:00"); return isNaN(d) ? u : d.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" }); };
const hasScreens = s => s.kind === "demo" || s.who === "voice";
const recordingNow = d => (d.working || []).some(w => /^Record the screens/.test(w.label || ""));
function sceneFileHtml(name, key, f) {
  return `<div class="sfile" data-file="${esc(f.file)}" data-scene="${esc(key)}">
    ${isImg(f.file) ? `<img src="${media(name, f.file)}" alt="">` : `<span class="sthumb">${isVid(f.file) ? "▶" : "≡"}</span>`}
    <div class="sfile-b"><div class="small"><a href="${media(name, f.file)}" target="_blank" rel="noopener">${esc(base1(f.file))}</a>
      <span class="muted">${f.from != null ? ` · ${mclock(f.from)}–${mclock(f.to)}` : ""}</span></div>
      <input class="sfile-note" placeholder="What it is, and what you want from it" value="${esc(f.note || "")}" autocomplete="off"></div>
    <button class="btn small" data-file-remove title="Take it off this scene">×</button></div>`;
}
function scenesHtml(d) {
  const b = d.scenes || { scenes: [] }, name = d.video.name;
  if (!b.scenes.length) return '<div class="panel muted">No scenes yet: they come from the read-aloud lines and demo beats in SCRIPT.md.</div>';
  const vids = (d.materials.files || []).filter(f => isVid(f.file)), same = b.scenes.every(s => s.who === b.who);
  const screened = b.scenes.filter(hasScreens), sameScreen = screened.every(s => s.screen === (b.screen || "me"));
  const todo = screened.filter(s => s.screen === "claude" && !s.recorded && !s.wait), rec = recordingNow(d), files = b.mode !== "demo";
  const held = screened.filter(s => s.screen === "claude" && !s.recorded && s.wait);
  const heldText = held.length ? ` ${held.length === 1 ? "Scene" : "Scenes"} ${held.map(s => s.n).join(", ")} ${held.length === 1 ? "waits" : "wait"}${(u => u ? ` until ${waitDay(u)}` : "")(held.map(s => s.wait.until).filter(Boolean).sort()[0])}: ${esc(held[0].wait.why || "not ready yet")}.` : "";
  const recBar = !files || !screened.some(s => s.screen === "claude") ? "" : `<div class="panel srec go">${rec
    ? '<span class="small"><b>Claude is recording the screens</b> in the demo Chrome window. Keep your mouse off it; when it needs you to sign in or click Allow, a question shows here.</span>'
    : todo.length ? `<button class="btn primary" data-record-all>Record with Claude</button><span class="small muted">${todo.length} scene${todo.length === 1 ? "" : "s"} to record: ${todo.map(s => s.n).join(", ")}. Claude opens its own Chrome window, records each take and adds it to the scene; sign-ins and Allow clicks stay yours.${heldText}</span>`
    : held.length ? `<span class="small muted">Nothing to record yet.${heldText} They come back here on their day, or use Record now on a scene.</span>`
    : '<span class="small muted">Every scene set to Claude has a take of Claude\'s. Remove a take to record it again, or use Record again on a scene.</span>'}</div>`;
  const demo = b.mode !== "demo" ? "" : `<div class="panel sdemo">${b.demo
    ? `<div class="go"><span class="who">Full demo</span><a href="${media(name, b.demo.file)}" target="_blank" rel="noopener">${esc(base1(b.demo.file))}</a><span style="flex:1"></span><button class="btn small" data-demo-remove>Remove</button></div>
       <input class="demo-note" placeholder="What it is, and what you want from it" value="${esc(b.demo.note || "")}" autocomplete="off">`
    : `<div class="dropzone" data-demo-drop>Drop the full demo video here, or <label class="linklike">choose a file<input type="file" accept="video/*" hidden data-demo-file></label></div>
       ${vids.length ? `<div class="go" style="margin-top:8px"><span class="small muted">Or use one from Materials:</span>${vids.map(f => `<button class="btn small" data-demo-use="${esc(f.path)}">${esc(f.file)}</button>`).join("")}</div>` : ""}`}
    <p class="small muted" style="margin:8px 0 0">On the next step, Check the footage, Claude matches its parts to the scenes and shows frames from each.</p></div>`;
  return `<div class="sboard"><div class="go sb-top"><div class="seg">${[["files", "Add files to each scene"], ["demo", "One full demo video"]].map(([m, l]) => `<button class="${b.mode === m ? "sel" : ""}" data-mode="${m}">${l}</button>`).join("")}</div>
      <span style="flex:1"></span><span class="small muted">Who says every scene</span>${whoHtml(same ? b.who : "", "*")}
      ${files && screened.length ? `<span class="small muted">Who records the screens</span>${screenHtml(sameScreen ? b.screen || "me" : "", "*")}` : ""}</div>
    ${demo}${recBar}<div class="scards">${b.scenes.map(s => `<div class="panel scard ${s.kind}" data-scene-card="${esc(s.key)}">
      <div class="scard-h"><span>${s.n} · ${esc(s.section)}</span><span class="pill">${s.kind}</span></div>
      <p class="stext" title="${esc(s.text)}">${esc(s.text.length > 240 ? s.text.slice(0, 240) + "…" : s.text)}</p>
      ${whoHtml(s.who, s.key)}
      ${files && hasScreens(s) ? `<div class="go sscreen"><span class="small muted">Screens by</span>${screenHtml(s.screen, s.key)}${s.screen === "claude"
        ? `<span class="small ${s.recorded ? "" : "muted"}">${s.recorded ? `${s.recorded} take${s.recorded === 1 ? "" : "s"} by Claude` : s.wait ? `Waits${s.wait.until ? ` until ${waitDay(s.wait.until)}` : ""}${s.wait.why ? `: ${esc(s.wait.why)}` : ""}` : "Claude records it"}</span>${rec ? "" : `<button class="btn small" data-record-one="${esc(s.key)}">${s.recorded ? "Record again" : s.wait ? "Record now" : "Record this one"}</button>`}${s.recorded ? "" : s.wait ? `<button class="btn small" data-wait-clear="${esc(s.key)}" title="Put it back in Record with Claude">Don't wait</button>` : `<button class="btn small" data-wait="${esc(s.key)}" title="Keep it out of Record with Claude until a day, like a scheduled run's">Not yet…</button>`}` : ""}</div>` : ""}
      ${s.need ? `<div class="small sneed"><span class="muted">Needs:</span> ${esc(s.need)}</div>` : ""}
      ${s.kind === "demo" && s.who !== "me" ? `<label class="ssays-l">What your ${s.who} says here</label><textarea class="ssays" data-says="${esc(s.key)}" rows="3" placeholder="Claude writes this on its first pass, in your voice">${esc(s.says || "")}</textarea>` : ""}
      ${(s.files || []).map(f => sceneFileHtml(name, s.key, f)).join("")}
      <div class="sdrop small"><label class="linklike">+ Add screens<input type="file" multiple hidden data-scene-file="${esc(s.key)}"></label> <span class="muted">or drop them on the card</span></div>
    </div>`).join("")}</div></div>`;
}
const isPlaceholder = f => /^scenes\/placeholders\//.test(f.file || "");
function missingAsset(s, b) {
  if (!hasScreens(s)) return false;                         // Dennis or his avatar on camera: nothing to add
  return !s.match && !(s.files || []).some(f => !isPlaceholder(f));   // only a placeholder card, or nothing
}
function storyboardHtml(d) {
  const b = d.scenes || { scenes: [] }, name = d.video.name;
  if (!b.scenes.length) return "";
  const tile = s => {
    const miss = missingAsset(s, b);
    const fr = (s.frames || []).slice(0, 2), from = s.match ? `${esc(base1(s.match.file))} ${mclock(s.match.from)}–${mclock(s.match.to)}` : (s.files || []).map(f => esc(base1(f.file))).join(", ");
    return `<div class="stile${miss ? " missing" : ""}"${miss ? ` title="Missing: ${esc(s.need || "its footage")}"` : ""}>${miss ? `<div class="smiss small">Missing: ${esc(s.need || "its footage")}</div>` : ""}<div class="sframes${fr.length > 1 ? " two" : ""}">${fr.length ? fr.map(f => `<img src="${media(name, f)}" alt="">`).join("")
        : `<div class="snone">${s.who === "avatar" ? "Your avatar on camera" : s.who === "voice" ? "Your voice, over the screen" : "No footage yet"}</div>`}</div>
      <div class="small"><b>${s.n}</b> · ${esc(s.section)} <span class="pill">${WHO_LABEL[s.who]}</span></div>
      ${s.who !== "me" && s.says ? `<div class="small ssaid">“${esc(s.says.length > 140 ? s.says.slice(0, 140) + "…" : s.says)}”</div>` : ""}
      ${from ? `<div class="small muted">${from}</div>` : ""}${s.match && s.match.why ? `<div class="small">${esc(s.match.why)}</div>` : ""}</div>`;
  };
  const nMiss = b.scenes.filter(s => missingAsset(s, b)).length;
  return `<div class="panel">${nMiss ? `<div class="hg-warn small" style="margin-bottom:12px">${nMiss} scene${nMiss === 1 ? " is" : "s are"} missing footage: ${b.scenes.filter(s => missingAsset(s, b)).map(s => s.n).join(", ")}. ${nMiss === 1 ? "It's" : "They're"} outlined in red.</div>` : ""}<div class="stiles">${b.scenes.map(tile).join("")}</div>
    <div class="go" style="margin-top:14px">${b.approved ? `<span class="small">You approved the footage ${esc(b.approved)}.</span><button class="btn small" data-sb-unapprove>Take the approval back</button>`
      : `<button class="btn primary" data-sb-approve>Approve the footage</button>${b.stale ? '<span class="small muted">The script changed since you approved it.</span>' : ""}`}</div></div>`;
}
function bindScenes(name) {
  if (!app.querySelector(".sboard, .stiles")) return;
  const base = `/api/videos/${encodeURIComponent(name)}/scenes`;
  const post = (op, body) => api(base + (op ? "/" + op : ""), { method: "POST", body }).then(() => route()).catch(e => toast(e.message));
  const quiet = (op, body) => api(`${base}/${op}`, { method: "POST", body }).then(() => toast("Note saved")).catch(e => toast(e.message));
  const upload = async (op, files, scene) => {
    for (const f of files) {
      toast(`Uploading ${f.name}…`);
      const r = await fetch(`${base}/${op}?file=${encodeURIComponent(f.name)}${scene ? `&scene=${encodeURIComponent(scene)}` : ""}`,
        { method: "POST", headers: { "X-Studio": "1", "Content-Type": "application/octet-stream" }, body: f });
      if (!r.ok) { const j = await r.json().catch(() => ({})); toast(`${f.name}: ${j.error || r.statusText}`); }
    }
    route();
  };
  app.querySelectorAll("[data-who]").forEach(b => b.onclick = () => post("", { key: b.dataset.scene, who: b.dataset.who }));
  app.querySelectorAll("[data-screen]").forEach(b => b.onclick = () => post("screen", { key: b.dataset.scene, screen: b.dataset.screen }));
  const record = async (btn, key) => {
    btn.disabled = true;
    try {
      const r = await api(`${base}/record`, { method: "POST", body: { key } });
      toast("Claude is recording: its Chrome window opens in a moment"); route();
      followJob(name, r.job, false, () => route());
    } catch (e) { toast(e.message); btn.disabled = false; }
  };
  app.querySelector("[data-record-all]")?.addEventListener("click", e => record(e.target, ""));
  app.querySelectorAll("[data-record-one]").forEach(b => b.onclick = () => record(b, b.dataset.recordOne));
  app.querySelectorAll("[data-wait-clear]").forEach(b => b.onclick = () => post("wait", { key: b.dataset.waitClear }));
  app.querySelectorAll("[data-wait]").forEach(b => b.onclick = () => {
    const until = prompt("Hold this scene out of Record with Claude until which day? (YYYY-MM-DD, or leave empty to hold it until you say)", "");
    if (until === null) return;
    const why = prompt("Why? (what has to happen first)", "") ?? "";
    post("wait", { key: b.dataset.wait, until: until.trim(), why: why.trim() || "not ready yet" });
  });
  app.querySelectorAll("[data-mode]").forEach(b => b.onclick = () => post("mode", { mode: b.dataset.mode }));
  app.querySelectorAll("[data-demo-use]").forEach(b => b.onclick = () => post("demo-use", { file: b.dataset.demoUse }));
  app.querySelector("[data-demo-remove]")?.addEventListener("click", () => { if (confirm("Take the full demo video off the board?")) post("demo-remove", {}); });
  app.querySelector(".demo-note")?.addEventListener("change", e => quiet("demo-note", { note: e.target.value }));
  app.querySelector("[data-demo-file]")?.addEventListener("change", e => upload("demo", [...e.target.files].slice(0, 1)));
  const dz = app.querySelector("[data-demo-drop]");
  if (dz) {
    dz.ondragover = e => { e.preventDefault(); dz.classList.add("over"); };
    dz.ondragleave = () => dz.classList.remove("over");
    dz.ondrop = e => { e.preventDefault(); dz.classList.remove("over"); if (e.dataTransfer.files.length) upload("demo", [e.dataTransfer.files[0]]); };
  }
  app.querySelectorAll(".sfile").forEach(el => {
    el.querySelector(".sfile-note").onchange = e => quiet("file-note", { scene: el.dataset.scene, file: el.dataset.file, note: e.target.value });
    el.querySelector("[data-file-remove]").onclick = () => { if (confirm(`Take ${base1(el.dataset.file)} off this scene?`)) post("file-remove", { scene: el.dataset.scene, file: el.dataset.file }); };
  });
  app.querySelectorAll("[data-scene-file]").forEach(i => i.onchange = () => upload("file", [...i.files], i.dataset.sceneFile));
  app.querySelectorAll("[data-says]").forEach(t => t.onchange = () => api(`${base}/says`, { method: "POST", body: { scene: t.dataset.says, says: t.value } }).then(() => toast("Saved")).catch(e => toast(e.message)));
  app.querySelectorAll("[data-scene-card]").forEach(c => {
    c.ondragover = e => { e.preventDefault(); c.classList.add("over"); };
    c.ondragleave = () => c.classList.remove("over");
    c.ondrop = e => { e.preventDefault(); c.classList.remove("over"); if (e.dataTransfer.files.length) upload("file", [...e.dataTransfer.files], c.dataset.sceneCard); };
  });
  app.querySelector("[data-sb-approve]")?.addEventListener("click", () => post("approve", { yes: true }));
  app.querySelector("[data-sb-unapprove]")?.addEventListener("click", () => post("approve", { yes: false }));
}
const MAKE_STATUS = { "": "no quote yet", draft: "quoted", making: "making…", made: "made", placed: "made", failed: "failed" };
function makeHtml(d) {
  const m = d.make, name = d.video.name;
  if (!m) return "";
  if (!m.rows.length) return '<div class="panel muted">No scene is set to your avatar or your voice: pick who says each scene on Plan the scenes.</div>';
  const busy = (d.working || []).some(w => /Quote the scenes|Make the scenes|Hear the scenes|HeyGen: make|Put the preview together/.test(w.label));
  const unheard = m.rows.filter(r => r.line && !r.stale && ["draft", "failed"].includes(r.status) && !r.listen).length;
  const credits = q => !q ? "" : q.free ? "free" : `about ${Math.round(q.credits * 10) / 10} credits`;
  const rows = m.rows.map(r => {
    const st = r.stale ? "changed since: quote again" : MAKE_STATUS[r.status] || r.status, src = r.file ? media(name, r.file) : "";
    return `<tr data-row="${esc(r.key)}"><td class="n">${r.n}</td><td><div class="small muted">${esc(r.section)} · ${r.kind}</div><div class="msays">${esc(r.says ? (r.says.length > 150 ? r.says.slice(0, 150) + "…" : r.says) : "Nothing to say yet")}</div>
        ${r.error && r.status === "failed" ? `<div class="hg-err small">${esc(r.error)}</div>` : ""}</td>
      <td><span class="pill">${WHO_LABEL[r.who]}</span></td><td class="small">${r.words} words${r.duration ? `<br>${Math.round(r.duration * 10) / 10} s` : ""}</td>
      <td class="small">${esc(credits(r.quote))}</td><td><span class="pill mst ${esc(r.stale ? "stale" : r.status || "none")}">${esc(st)}</span></td>
      <td>${src && ["made", "placed"].includes(r.status) && !r.stale ? (/\.(mp4|mov|m4v|webm)$/i.test(r.file) ? `<video controls preload="none" src="${src}"></video>` : `<audio controls preload="none" src="${src}"></audio>`)
        : `${r.listen && !r.stale ? `<audio controls preload="none" src="${media(name, r.listen.file)}" title="Free voice take: the words and timing, not the final clip"></audio><div class="small muted">free voice take</div>` : ""}${["draft", "failed"].includes(r.status) && !r.stale && !busy ? `<button class="btn small" data-make-one="${esc(r.line)}" data-quote="${esc(credits(r.quote))}">Make this one</button>` : ""}`}</td></tr>`;
  }).join("");
  const one = m.silent.length === 1, said = m.rows.filter(r => r.says).length, s_ = n => n === 1 ? "" : "s";
  const silent = m.silent.length ? `<div class="hg-warn small">Scene${one ? "" : "s"} ${m.silent.join(", ")} ${one ? "has" : "have"} nothing to say, so the cut leaves ${one ? "it" : "them"} out. To put ${one ? "it" : "them"} in, write what ${one ? "it says" : "they say"} on Plan the scenes.</div>` : "";
  const working = (d.working || []).find(w => /Quote the scenes|Make the scenes|Hear the scenes|HeyGen: make|Put the preview together/.test(w.label));
  const top = working ? `<b>${/Make the scenes|HeyGen: make/.test(working.label) ? "HeyGen is making the scenes…" : esc(working.label.replace(/^First pass: /, "")) + "…"}</b><span class="small muted">${m.made} of ${said} made so far; each one shows below when it's ready.</span>`
    : m.unquoted ? `<b>${m.unquoted} scene${s_(m.unquoted)} need${m.unquoted === 1 ? "s" : ""} a quote first.</b><button class="btn primary" data-mk="quote">Get the quotes (free)</button><span class="small muted">Quotes cost nothing.</span>`
    : m.to_make ? `<b>${m.made} of ${said} made.</b><button class="btn primary" data-mk="make" data-credits="${scenesCredits(m.credits)}">Make ${m.to_make} scene${s_(m.to_make)} · about ${scenesCredits(m.credits)} credits</button>
        ${unheard ? `<button class="btn" data-mk="listen" title="Your voice reading each quoted line, free, under the footage in the preview: hear the words and timing before you spend credits">Hear them first (free)</button>` : ""}<span class="small muted">Nothing is spent until you say yes.</span>`
    : `<b>All ${said} scene${s_(said)} made.</b>${m.preview ? '<a href="#pvpanel" data-pv-go class="small">Watch the preview ↓</a>' : ""}<span class="small muted">Next: Start the cut, in the bar below.</span>`;
  const pv = m.preview ? `<div class="panel pvpanel" id="pvpanel"><h2>The preview</h2><video controls preload="metadata" src="${media(name, m.preview)}?v=${Math.round(m.preview_at)}"
        ${m.poster ? `poster="${media(name, m.poster)}?v=${Math.round(m.preview_at)}"` : ""}></video>
      <p class="small muted" style="margin:8px 0 0">Put together ${esc(clockOf(m.preview_at))}. Ask for changes below, scene by scene: what a scene says, what's on screen, or which footage to use.</p></div>` : "";
  const pick = m.rows.some(r => r.who === "avatar") ? `<div class="mk-avatar" id="mk-avatar" data-busy="${busy ? 1 : ""}"><p class="muted small">Reading your avatars from HeyGen…</p></div>` : "";
  return `<div class="panel make-top" id="mk-top"><div class="go">${top}</div>${silent}</div>${pv}<div class="panel make">${pick}<table class="mtable"><thead><tr><th></th><th>Scene</th><th>Who</th><th>Length</th><th>Quote</th><th>Status</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    <div class="go" style="margin-top:12px"><button class="btn" data-mk="preview" ${busy ? "disabled" : ""}>${m.preview ? "Put the preview together again" : "Put the preview together"}</button><span class="small muted">The preview uses what's made; the rest show as cards marked "Not made yet".</span></div></div>`;
}
const scenesCredits = x => String(Math.round(Number(x || 0) * 10) / 10);
function bindMake(name, d) {
  const box = app.querySelector(".make"); if (!box) return;
  const pv = app.querySelector("#pvpanel");
  const showPv = () => { if (!pv) return; pv.scrollIntoView({ behavior: "smooth", block: "start" }); pv.classList.remove("flash"); void pv.offsetWidth; pv.classList.add("flash"); };
  if (pvJust) { pvJust = false; setTimeout(showPv, 60); }
  const top = app.querySelector("#mk-top") || box;
  top.querySelector("[data-pv-go]")?.addEventListener("click", ev => { ev.preventDefault(); showPv(); });
  const act = (action, args, note, after) => api(`/api/videos/${encodeURIComponent(name)}/action`, { method: "POST", body: { ...here, action, args } })
    .then(r => { toast(note); followJob(name, r.job, false, j => { if (after) after(j); busy() ? stale() : route(); }); route(); }).catch(e => toast(e.message));
  top.querySelector('[data-mk="quote"]')?.addEventListener("click", () => act("scenes-quote", {}, "Getting the quotes"));
  top.querySelector('[data-mk="listen"]')?.addEventListener("click", () => act("scenes-listen", {}, "Making free voice takes: the preview puts itself together with them",
    j => { if (j.exit === 0) pvJust = true; }));
  box.querySelector('[data-mk="preview"]')?.addEventListener("click", () => act("scenes-preview", {}, "Putting the preview together: it shows near the top of this page when it's ready",
    j => { if (j.exit === 0) pvJust = true; }));
  top.querySelector('[data-mk="make"]')?.addEventListener("click", ev => {
    const c = ev.currentTarget.dataset.credits, n = d.make.to_make;
    if (!confirm(`Make ${n} scene${n > 1 ? "s" : ""} with HeyGen? This spends about ${c} credits on HubSpot's HeyGen license. It runs one scene at a time, in the background, and each one shows here when it's made.`)) return;
    act("scenes-make", { confirm: c }, "HeyGen is making the scenes");
  });
  box.querySelectorAll("[data-make-one]").forEach(b => b.onclick = () => {
    if (!confirm(`Make this scene with HeyGen? It spends ${b.dataset.quote} on HubSpot's HeyGen license.`)) return;
    act("heygen-make", { line: b.dataset.makeOne, confirm: b.dataset.makeOne }, "HeyGen is making the scene");
  });
  makeAvatarPick(name, d);
}
async function makeAvatarPick(name, d, refresh) {
  const el = app.querySelector("#mk-avatar"); if (!el) return;
  const base = `/api/videos/${encodeURIComponent(name)}/heygen`;
  let L;
  if (refresh) el.innerHTML = '<p class="muted small">Reading your avatars from HeyGen again…</p>';
  try { L = await api(base + (refresh ? "?refresh=1" : "")); } catch (e) { el.innerHTML = `<div class="hg-err small">HeyGen: ${hgText(e.message)}</div>`; return; }
  if (L.allowed === false) { el.innerHTML = `<div class="hg-err small">${hgText(L.error || "HeyGen isn't allowed for this video.")}</div>`; return; }
  const c = L.choice || {}, all = L.avatars || [], sel = c.avatar, a = all.find(x => x.id === sel), img = a && hgUrl(a.preview_image);
  const by = HG_BY[c.set_by?.avatar] || "", known = HG_TYPES.map(t => t[0]);
  const opt = x => `<option value="${esc(x.id)}" ${x.id === sel ? "selected" : ""}>${esc(x.name || x.id)}${x.group && x.group !== x.name ? ` (${esc(x.group)})` : ""}</option>`;
  const groups = [...HG_TYPES, ["", "Other avatars"]].map(([t, title]) => [title, all.filter(x => t ? x.type === t : !known.includes(x.type))]).filter(g => g[1].length);
  const made = d.make.rows.filter(r => r.who === "avatar" && ["made", "placed"].includes(r.status) && !r.stale).length;
  el.innerHTML = `<div class="row hg-pick"><div><label>Your avatar for these scenes${by ? ` <span class="muted">· ${esc(by)}${c.set_by?.avatar === "auto" ? ": pick one" : ""}</span>` : ""}</label>
      <select data-mk-avatar ${el.dataset.busy ? "disabled" : ""}>${sel && !a ? `<option value="${esc(sel)}" selected>${esc(sel)} (not in the list)</option>` : sel ? "" : '<option value="" selected disabled>Pick an avatar</option>'}
      ${groups.map(([title, items]) => `<optgroup label="${esc(title)}">${items.map(opt).join("")}</optgroup>`).join("")}</select></div>
      <div style="flex:0;align-self:flex-end;white-space:nowrap"><button class="btn small" data-mk-refresh title="Read your avatars from HeyGen again: a look you just made shows up">Refresh</button>
      <span class="small muted">${L.fetched ? ` list from ${esc(L.fetched)}` : ""}</span></div></div>
    ${a ? `<div class="hg-pv">${img ? `<img src="${esc(img)}" alt="${esc(a.name || a.id)}">` : ""}<span class="small muted">${esc([HG_TYPE[a.type] || a.type, a.group].filter(Boolean).join(" · "))}${made ? ` · changing it sends ${made} made scene${made === 1 ? "" : "s"} back to quote; remaking spends credits` : ""}</span></div>` : ""}`;
  el.querySelector("[data-mk-refresh]").onclick = () => makeAvatarPick(name, d, true);
  el.querySelector("[data-mk-avatar]").onchange = async ev => {
    const v = ev.target.value; ev.target.disabled = true;
    try { await api(`${base}/use`, { method: "POST", body: { mode: c.mode || "avatar", avatar: v } }); }
    catch (e) { toast(e.message); ev.target.disabled = false; return; }
    const q = await api(`/api/videos/${encodeURIComponent(name)}/action`, { method: "POST", body: { ...here, action: "scenes-quote", args: {} } }).catch(e => { toast(e.message); return null; });
    if (q) { toast("Avatar saved: getting the new quotes (free)"); followJob(name, q.job, false, () => busy() ? stale() : route()); }
    route();
  };
}
const money = x => x == null ? "" : "$" + (Math.abs(x) < 100 ? Number(x).toFixed(2) : Math.round(x).toLocaleString());
const fmtCredits = x => { const n = Math.round(Number(x || 0) * 10) / 10; return `${n} credit${n === 1 ? "" : "s"}`; };
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
function costLine(c) {
  const h = c.heygen, parts = [];
  if (h.credits) parts.push(`HeyGen ${fmtCredits(h.credits)}${h.usd != null ? ` (${money(h.usd)})` : ""}`);
  if (c.claude.usd) parts.push(`Claude ~${money(c.claude.usd)}`);
  return c.final && c.final.total_usd != null ? `Cost ${money(c.final.total_usd)}` : parts.length ? parts.join(" · ") : "No spend yet";
}
function costHtml(c) {
  if (!c) return '<p class="muted small">Nothing spent yet.</p>';
  const h = c.heygen, cl = c.claude, f = c.final;
  const top = `<div class="cost-top"><div><div class="ck">HeyGen</div><div class="cv">${fmtCredits(h.credits)}</div>
      <div class="small muted">${h.usd != null ? `${money(h.usd)} at ${money(h.usd_per_credit)} a credit` : "what HeyGen charged"}</div></div>
    <div><div class="ck">Claude</div><div class="cv">~${money(cl.usd)}</div><div class="small muted">estimate, ${plural(cl.runs.length, "run")}</div></div></div>`;
  const now = [h.making.length ? `Being made now: ${esc(h.making.join(", "))}.` : "",
    h.to_make_n ? `Still to make: ${plural(h.to_make_n, "scene")}, about ${fmtCredits(h.to_make)} (the quote).` : ""].filter(Boolean).map(x => `<p class="small">${x}</p>`).join("");
  const unk = h.unknown.length ? `<p class="hg-warn small">${esc(h.unknown.map(x => x.line).join(", "))} went to HeyGen and never came back: HeyGen may have charged ${h.unknown.length > 1 ? "them" : "it"}.</p>` : "";
  const fin = f ? `<div class="cost-final"><b>Final</b>, recorded ${esc(f.at)}: ${fmtCredits(f.heygen_credits)}${f.heygen_usd != null ? ` (${money(f.heygen_usd)})` : ""}, Claude ${money(f.claude_usd ?? f.claude_usd_estimate)}${f.claude_is_estimate ? " (estimate)" : ""}${f.total_usd != null ? `: <b>${money(f.total_usd)}</b> in all` : ""}.
      ${h.credits > f.heygen_credits || cl.usd > f.claude_usd_estimate + 0.005 ? '<div class="small hg-warn">More was spent since: record it again on Close the video.</div>' : ""}${f.note ? `<div class="small muted">${esc(f.note)}</div>` : ""}</div>`
    : '<p class="small muted">When the video is done, Results › Close the video records the real numbers.</p>';
  const clips = h.clips.length ? `<h3>HeyGen clips</h3><table class="ctable">${h.clips.slice().reverse().map(x => `<tr title="${esc(x.text)}"><td>${esc(x.line)}</td><td class="small">${esc(x.what)}</td>
      <td class="small muted">${esc(x.engine || x.mode || "")}</td><td class="small muted">${esc((x.made || "").slice(5))}</td><td class="num">${x.credits}</td></tr>`).join("")}</table>` : "";
  const runs = cl.runs.length ? `<h3>Claude runs</h3><table class="ctable">${cl.runs.slice().reverse().map(x => `<tr><td class="small">${esc(x.label)}${x.failed ? ' <span class="muted">(failed)</span>' : ""}</td>
      <td class="small muted">${esc((x.at || "").slice(5))}</td><td class="num">${money(x.usd)}</td></tr>`).join("")}</table>` : "";
  return `<div class="cost">${top}${now}${unk}${fin}${clips}${runs}
    <p class="small muted">Claude's figure is what Claude Code reports for each run (studio runs and the pipeline's stages); runs from a chat thread outside the studio aren't counted.</p></div>`;
}
function costPanelHtml(d) {
  const c = d.cost; if (!c) return "";
  const h = c.heygen, f = c.final || {};
  return `<div class="panel" id="costp"><h2>What this video cost</h2>
    <p style="margin-top:0">HeyGen charged <b>${fmtCredits(h.credits)}</b> for ${plural(h.clips.length, "clip")}, and Claude Code estimates <b>${money(c.claude.usd)}</b> for ${plural(c.claude.runs.length, "run")}.
      ${h.making.length ? "Some clips are still being made." : ""} <a href="#" data-open-cost>The breakdown</a></p>
    <form class="stack" id="cost-final"><div class="row">
      <div><label>HeyGen: price of a credit ($)</label><input name="usd_per_credit" inputmode="decimal" value="${h.usd_per_credit ?? ""}" placeholder="from the HeyGen plan"></div>
      <div><label>Claude: the real cost ($), if you know it</label><input name="claude_usd" inputmode="decimal" value="${f.claude_usd ?? ""}" placeholder="empty keeps the estimate, ${money(c.claude.usd)}"></div></div>
      <div><label>Note (optional)</label><input name="note" value="${esc(f.note || "")}"></div>
      <div class="go"><button class="btn primary">${c.final ? "Record it again" : "Record the final cost"}</button>
        ${c.final ? `<span class="small muted">Recorded ${esc(c.final.at)}${c.final.total_usd != null ? `: ${money(c.final.total_usd)} in all` : ""}.</span>` : ""}</div></form></div>`;
}
function bindCost(name) {
  app.querySelector("[data-open-cost]")?.addEventListener("click", ev => { ev.preventDefault(); setDrawer("cost"); });
  const f = app.querySelector("#cost-final"); if (!f) return;
  f.onsubmit = async ev => {
    ev.preventDefault();
    const b = Object.fromEntries(new FormData(f)), btn = f.querySelector("button"); btn.disabled = true;
    try { await api(`/api/videos/${encodeURIComponent(name)}/cost`, { method: "POST", body: b }); toast("Final cost recorded"); route(); }
    catch (e) { toast(e.message); btn.disabled = false; }
  };
}
function splitPanelHtml(d) {
  const sp = d.split;
  if (sp && sp.status === "proposed") return splitHtml(sp);
  if (sp && sp.status === "accepted") return `<div class="panel">This video is part 1 of <a href="#/s/${encodeURIComponent(slugOf(sp.series))}">${esc(sp.series)}</a>.</div>`;
  return `<div class="panel muted small">${sp && sp.status === "declined" ? "You kept this as one video." : "No split proposed. If Claude finds more than one video here, its proposal shows up here, to change and accept."}</div>`;
}
const approving = {};   // "name/approve-b" -> when Approve was clicked: until the stage says it started, the box says so
function actionsHtml(d, acts, go) {
  const plain = [], boxes = [];
  acts.forEach(a => {
    if (a === "approve-a" || a === "approve-b") {
      const A = a === "approve-a", ready = d.stage === (A ? "awaiting-A" : "awaiting-B"), inBar = go && go[0] === "act", label = A ? "Approve the cut" : "Approve the storyboard";
      const at = approving[`${d.video.name}/${a}`], started = ready && at && Date.now() - at < 15 * 60000;
      const when = started ? new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "";
      boxes.push(`<div class="panel approve" data-approve-box="${a}">
        ${A && (d.cut_gate || {}).route !== "scenes" ? `<div class="grades"><span>Camera grade</span>${["blacks", "punchier", "none"].map(g => `<label><input type="radio" name="grade" value="${g}" ${g === "blacks" ? "checked" : ""}> ${g}</label>`).join("")}</div>` : ""}
        <input name="note" placeholder="Anything to add (optional)" autocomplete="off">
        <div class="go"><button class="btn primary" data-approve-act="${a}" ${ready && !started ? "" : "disabled"} ${inBar ? "hidden" : ""}>${started ? "Approved" : label}</button>
          <span class="small muted">${started ? `Approved at ${esc(when)}: ${A ? "the storyboard is starting in the background" : "the render is starting (on the work Mac it builds the 4K screen and the bundle, a few minutes) and the YouTube package beside it"}. A notification comes when it's ready.`
            : ready ? `${inBar ? `Then approve with “${label}” in the bar below. ` : ""}${A ? "The storyboard starts in the background." : "The render starts, and the YouTube package is drafted beside it."}` : `Not waiting for you: the pipeline is ${esc(stageText(d.stage) || "not started")}.`}</span></div>
        <div class="unsent hg-warn small" hidden></div>
        ${(d.pending_answers || []).length ? `<div class="hg-warn small">${pendingText(d.pending_answers.length)}: send ${d.pending_answers.length === 1 ? "it" : "them"} first (the note above the step), or approve without ${d.pending_answers.length === 1 ? "it" : "them"}.</div>` : ""}</div>`);
    } else if (a === "start-cut") {
      const g = d.cut_gate || {}, inBar = go && go[0] === "cut", can = g.ready && !g.started && !g.running;
      if (!g.started) boxes.push(`<div class="panel approve" data-start-box><div class="go">
        <button class="btn primary" data-start-act="start-cut" ${can ? "" : "disabled"} ${inBar ? "hidden" : ""}>${g.running ? "Starting the cut…" : "Start the cut"}</button>
        <button class="btn" data-start-act="start-cut-fast" ${can ? "" : "disabled"} title="All cores, louder and quicker, whatever the background priority">${esc(ACTION_LABELS["start-cut-fast"])}</button>
        <span class="small muted">${g.running ? "Starting: the video moves on to Cut in a moment." : !can ? `Not yet: ${esc(cap1((g.blockers || [])[0] || "it isn't ready"))}.`
          : inBar ? "Or with “Start the cut” in the bar below." : ""}</span></div></div>`);
    } else if (a === "start-cut-fast") {
      return;
    } else if (a === "import") {
      boxes.push(`<div class="panel approve"><label>Where the finished video is on this Mac</label>
        <div class="go"><input name="path" value="~/Desktop/" autocomplete="off" style="flex:1"><button class="btn primary" data-import>Import the render</button></div></div>`);
    } else if ((a === "archive" && d.video.archived) || (a === "unarchive" && !d.video.archived)) {
      return;                                              // one of the two, by where the media is
    } else plain.push(`<button class="btn" data-act="${esc(a)}">${esc(ACTION_LABELS[a] || a)}</button>`);
  });
  const arc = d.video.archived;
  return boxes.join("") + (plain.length ? `<div class="actions">${plain.join("")}</div>` : "")
    + (arc && acts.includes("unarchive") ? `<p class="small muted">Archived ${esc(arc.at)}: <code>${esc(arc.zip)}</code> (${arc.zip_mb} MB) in ${esc(arc.folder.split("/").slice(-4).join("/"))}; ${arc.freed_mb} MB freed on this Mac.</p>` : "");
}
function docsHtml(d, paths, mode) {
  const label = x => `${esc(x)}${d.docs[x] ? "" : " (new)"}`;
  return `<div class="panel docs" data-mode="${mode}">${paths.length > 1 ? `<div class="tabs">${paths.map((x, k) => `<button data-doc="${esc(x)}" class="${k ? "" : "sel"}">${label(x)}</button>`).join("")}</div>`
    : `<div class="docname">${label(paths[0])}</div>`}<div class="ed" data-first="${esc(paths[0])}"></div></div>`;
}
function approveHtml(d, p, t) {
  const nx = d.phases[pIdx(d, p.id) + 1], when = (d.progress[p.id] || {}).approved, ahead = pIdx(d, p.id) > pIdx(d, d.phase);
  return `<div class="panel approve"><div class="go"><button class="btn primary" data-approve ${ahead ? "disabled" : ""}>${esc(t.title)}</button>
    <span class="small muted">${ahead ? `Not yet: this video is in ${esc((d.phases[pIdx(d, d.phase)] || {}).title || d.phase)}, which comes first.`
      : `${when ? `Approved ${esc(when)}. ` : ""}${nx ? (pIdx(d, nx.id) > pIdx(d, d.phase) ? `The video moves on to ${esc(nx.title)}.` : `The video is in ${esc((d.phases[pIdx(d, d.phase)] || {}).title)} already.`) : "Marks the video finished."}`}</span></div></div>`;
}
const fieldHtml = x => `<div><label>${esc(x.label)}</label>${x.type === "textarea" ? `<textarea name="${x.id}" rows="4" placeholder="${esc(x.placeholder || "")}"></textarea>` : `<input name="${x.id}" placeholder="${esc(x.placeholder || "")}" autocomplete="off">`}</div>`;
function askHtml(f) {
  const fl = f.fields || [], who = f.action ? "Record" : "Ask Claude";
  return `<div class="panel ask" data-form="${esc(f.id)}">${fl.length ? `<div class="ask-l"><span class="who">${who}</span>${esc(f.label)}</div>${fl.map(fieldHtml).join("")}` : ""}
    <div class="go">${fl.length ? "" : `<span class="who">${who}</span>`}<button class="btn${f.action ? " primary" : ""}" data-run>${fl.length ? who : esc(f.label)}</button>
      ${f.action ? "" : '<span class="small muted">Claude works on it in the background; the reply shows under Runs on this step.</span>'}</div></div>`;
}
function freeformHtml(p) {
  if (!(p.forms || []).some(x => x.id === "freeform")) return "";
  return `<details class="ask-more" data-form="freeform"><summary>Ask Claude to change or add something</summary>
    <div class="stack" style="margin-top:8px"><textarea name="text" rows="3" placeholder="What you need"></textarea><div><button class="btn primary" data-run>Ask Claude</button></div></div></details>`;
}
function bindTools(name, d, p, s, t, locked) {
  const base = `/api/videos/${encodeURIComponent(name)}`;
  app.querySelectorAll(".tools [data-act]").forEach(b => b.onclick = () => runAction(name, b.dataset.act, undefined, refreshAfter(t, b.dataset.act)));
  app.querySelectorAll("[data-approve-act]").forEach(b => b.onclick = async () => {
    const box = b.closest("[data-approve-box]"), g = box.querySelector("[name=grade]:checked"), act = b.dataset.approveAct, at = location.hash;
    if (b.disabled) return;
    b.disabled = true; b.textContent = "Approving…";
    if (await runAction(name, act, { grade: g ? g.value : undefined, note: box.querySelector("[name=note]").value.trim() }, j => j.exit === 0 ? goWith(name, p.id, at) : route())) {
      approving[`${name}/${act}`] = Date.now(); route();
    } else route();
  });
  app.querySelectorAll("[data-start-act]").forEach(b => b.onclick = async () => {
    if (b.disabled) return;
    app.querySelectorAll('[data-start-act], #next[data-go="cut"]').forEach(x => { x.disabled = true; });
    b.textContent = "Starting…";
    const moved = j => { if (j.exit === 0) { arriving = "*"; location.hash = vurl(name); } else route(); };
    if (!await runAction(name, b.dataset.startAct, undefined, moved)) route();
  });
  app.querySelector("[data-import]")?.addEventListener("click", ev => {
    const pth = ev.target.closest(".approve").querySelector("[name=path]").value.trim();
    if (pth) runAction(name, "import", { path: pth }, () => route());
  });
  app.querySelector("[data-approve]")?.addEventListener("click", async ev => {
    ev.target.disabled = true;
    try { await api(`${base}/phase`, { method: "POST", body: { phase: p.id, step: s.id, done: true, approve: true } }); toast("Approved"); arriving = "*"; location.hash = vurl(name); }
    catch (e) { toast(e.message); ev.target.disabled = false; }
  });
  app.querySelector("#step-done")?.addEventListener("change", async e => {
    await api(`${base}/phase`, { method: "POST", body: { phase: p.id, step: s.id, done: e.target.checked } }).catch(er => toast(er.message)); route(); });
  app.querySelector("[data-setphase]")?.addEventListener("click", async () => {
    await api(`${base}/phase`, { method: "POST", body: { phase: p.id, set: p.id } }).catch(e => toast(e.message)); route(); });
  app.querySelectorAll(".docs").forEach(box => {
    const ed = box.querySelector(".ed"), tabs = box.querySelectorAll("[data-doc]");
    tabs.forEach(b => b.onclick = async () => { tabs.forEach(x => x.classList.remove("sel")); b.classList.add("sel"); await flushSaves(); openDoc(ed, name, b.dataset.doc, box.dataset.mode, locked); });
    openDoc(ed, name, ed.dataset.first, box.dataset.mode, locked);
  });
  wireMaterials(name);
  bindScenes(name);
  bindMake(name, d);
  bindCost(name);
  if ($("#heygen")) heygenBox(name);
  const un = app.querySelector("[data-approve-box] .unsent");
  if (un) api(`${base}/comments/${un.closest("[data-approve-box]").dataset.approveBox === "approve-a" ? "A" : "B"}`).then(r => {
    const n = r.items.filter(c => !c.sent && (c.text || "").trim()).length;
    if (n) { un.hidden = false; un.textContent = `${n} note${n === 1 ? "" : "s"} on the review ${n === 1 ? "isn't" : "aren't"} sent yet: send ${n === 1 ? "it" : "them"} from the step before, or approve without ${n === 1 ? "it" : "them"}.`; }
  }).catch(() => {});
}
function bindAsks(name, t) {
  app.querySelectorAll(".step [data-form]").forEach(el => el.querySelector("[data-run]").onclick = async ev => {
    const fields = {}; el.querySelectorAll("[name]").forEach(i => fields[i.name] = i.value);
    if (el.dataset.form === "freeform" && !(fields.text || "").trim()) return toast("Write what you need first");
    ev.target.disabled = true;
    try {
      const r = await api(`/api/videos/${encodeURIComponent(name)}/request`, { method: "POST", body: { ...here, form: el.dataset.form, fields } });
      toast("Started"); if (el.tagName === "DETAILS") { el.open = false; el.querySelector("textarea").value = ""; }
      followJob(name, r.job, false, refreshAfter(t));
    } catch (e) { toast(e.message); }
    ev.target.disabled = false;
  });
}
function bindSplit(name) {
  const partsBody = app.querySelector("[data-parts]");
  const renumber = () => partsBody.querySelectorAll("[data-num]").forEach((c, k) => c.textContent = k + 1);
  partsBody?.addEventListener("click", ev => { if (ev.target.matches("[data-part-del]")) { ev.target.closest("tr").remove(); renumber(); } });
  app.querySelector("[data-part-add]")?.addEventListener("click", () => {
    partsBody.insertAdjacentHTML("beforeend", partRow({}, partsBody.children.length)); partsBody.lastElementChild.querySelector("[name=t]").focus(); });
  app.querySelector("[data-split-accept]")?.addEventListener("click", async () => {
    const parts = [...app.querySelectorAll("[data-part]")].map(r => ({ name: r.querySelector("[name=n]").value, title: r.querySelector("[name=t]").value,
      promise: r.querySelector("[name=p]").value, minutes: r.querySelector("[name=m]").value }));
    const series = app.querySelector("[name=split-series]").value;
    try { const r = await api(`/api/videos/${name}/split`, { method: "POST", body: { accept: true, parts, series } }); toast(`Series made: ${r.parts.length} videos`); location.hash = `#/s/${r.series}`; }
    catch (e) { toast(e.message); } });
  app.querySelector("[data-split-dismiss]")?.addEventListener("click", async () => { await api(`/api/videos/${name}/split`, { method: "POST", body: { accept: false } }); route(); });
}

function barHtml(d, p, s, prev, next, go) {
  const name = d.video.name, ci = pIdx(d, d.phase);
  const stages = d.phases.map((x, i) => {
    const st = i < ci ? "done" : i === ci ? "cur" : "";
    return `<a class="stage ${st}${x.id === p.id ? " sel" : ""}" href="${vurl(name, x.id)}" title="${esc(x.goal || x.title)}"><i>${st === "done" ? "✓" : st === "cur" ? "●" : "○"}</i>${esc(x.short || x.title)}</a>`;
  }).join('<span class="sep">›</span>');
  const steps = stepsOf(d, p).map((x, k) => {
    const dn = isDone(d, p, x);
    return `<a class="crumb${dn ? " done" : ""}${x.id === s.id ? " sel" : ""}" href="${vurl(name, p.id, x.id)}" title="${esc(x.title)}"><i>${dn ? "✓" : k + 1}</i>${esc(x.short || x.title)}</a>`;
  }).join('<span class="sep">›</span>');
  const label = next && (next[0] === p ? next[1].short || next[1].title : next[0].short || next[0].title);
  return `<footer class="stepbar" id="stepbar"><nav class="stages">${stages}</nav>
    <div class="steprow">${prev ? `<a class="btn ghost" href="${vurl(name, prev[0].id, prev[1].id)}" title="${esc(prev[1].title)}">‹ Back</a>` : '<span class="btn ghost off">‹ Back</span>'}
      <nav class="steps-nav" id="steps-nav"><span class="ptitle">${esc(p.short || p.title)}</span>${steps}</nav>
      <button class="btn" id="drawer-toggle" title="Chat, runs and answered questions for this video">Chat</button>
      ${go ? `${go[0] === "wait" ? `<span class="small muted gate-why" title="${esc(go[2])}">${esc(go[2])}</span>` : ""}<button class="btn primary" id="next" data-go="${go[0]}" ${["started", "wait"].includes(go[0]) ? "disabled" : ""}>${esc(go[1])}${go[0] === "started" ? "…" : " ›"}</button>`
        : next ? `<button class="btn primary" id="next" title="${esc(next[1].title)}">Next: ${esc(label)} ›</button>` : ""}</div></footer>`;
}
function bindBar(name, p, s, t, next, done, d) {
  const nav = $("#steps-nav"), sel = nav.querySelector(".sel");
  if (sel) nav.scrollLeft = sel.offsetLeft - nav.clientWidth / 2 + sel.offsetWidth / 2;
  $("#next")?.addEventListener("click", async ev => {
    const go = ev.currentTarget.dataset.go;
    if (go === "started" || go === "wait") return;
    if (go === "act") { ev.currentTarget.disabled = true; ev.currentTarget.textContent = "Approving…"; }
    if (go === "cut") return app.querySelector('[data-start-act="start-cut"]')?.click();
    if (go) return app.querySelector(go === "approve" ? "[data-approve]" : "[data-approve-act]")?.click();
    ev.currentTarget.disabled = true;
    const ahead = pIdx(d, p.id) > pIdx(d, d.phase), unwatched = t.review && !(d.reviews[t.review] || {}).video;
    if (!done && !ahead && !unwatched && derivedOf(d, p, s) === undefined && !t.approve && !(t.actions || []).some(a => a.startsWith("approve-")))
      await api(`/api/videos/${encodeURIComponent(name)}/phase`, { method: "POST", body: { phase: p.id, step: s.id, done: true } }).catch(e => toast(e.message));
    if (next[0] !== p && p.id === d.phase && d.can_move === next[0].id)
      await api(`/api/videos/${encodeURIComponent(name)}/phase`, { method: "POST", body: { phase: next[0].id, set: next[0].id } }).catch(e => toast(e.message));   // Next into a stage nothing else starts takes the video with you
    arriving = vurl(name, next[0].id, next[1].id);
    location.hash = arriving;
  });
  $("#drawer-toggle").onclick = () => setDrawer(drawerTab ? "" : drawerLast);
}

function drawerHtml(d) {
  const ans = d.questions.filter(q => q.answer);
  return `<aside class="drawer" id="drawer"><div class="tabs dhead">${[["chat", "Chat"], ["runs", "Runs"], ["cost", "Cost"], ["answered", `Answered${ans.length ? ` (${ans.length})` : ""}`]]
      .map(([k, l]) => `<button data-dt="${k}">${l}</button>`).join("")}<span style="flex:1"></span><button class="x" data-dclose title="Close">×</button></div>
    <div class="dpane chat" data-dp="chat"><div class="msgs" id="msgs"></div>
      <textarea id="chat-in" rows="3" placeholder="Anything about this video. Enter sends, Shift+Enter for a new line."></textarea></div>
    <div class="dpane" data-dp="runs"><div id="all-jobs"></div></div>
    <div class="dpane" data-dp="cost">${costHtml(d.cost)}</div>
    <div class="dpane" data-dp="answered">${ans.length ? ans.slice(-12).reverse().map(qHtml).join("") : '<p class="muted small">No answered questions yet.</p>'}</div></aside>`;
}
function bindDrawer() {
  app.querySelectorAll("[data-dt]").forEach(b => b.onclick = () => setDrawer(b.dataset.dt));
  app.querySelector("[data-dclose]").onclick = () => setDrawer("");
  setDrawer(drawerTab, true);
}
function setDrawer(tab, quiet) {
  drawerTab = tab; if (tab) drawerLast = tab;
  try { localStorage.setItem("studio-drawer", tab); if (tab) localStorage.setItem("studio-drawer-last", tab); } catch (e) { }
  document.body.classList.toggle("drawer-open", !!tab);
  app.querySelectorAll("[data-dt]").forEach(b => b.classList.toggle("sel", b.dataset.dt === tab));
  app.querySelectorAll("[data-dp]").forEach(x => { x.hidden = x.dataset.dp !== tab; });
  $("#drawer-toggle")?.classList.toggle("on", !!tab);
  const aj = $("#all-jobs");
  if (tab === "runs" && cur && aj && !aj.dataset.drawn) { aj.dataset.drawn = "1"; renderJobs(aj, cur.video.name, cur.jobs); }
  if (tab === "chat" && !quiet) $("#chat-in")?.focus();
  measure();
}

const fmtSize = n => n > 1 << 30 ? (n / (1 << 30)).toFixed(1) + " GB" : n > 1 << 20 ? (n / (1 << 20)).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
function materialsHtml(name, m) {
  const item = (kind, key, label, href, extra, note) => `<li class="mat" data-${kind}="${esc(key)}"><a href="${esc(href)}" target="_blank" rel="noopener">${esc(label)}</a> <span class="small muted">${extra}</span>
    <input class="mat-note" placeholder="What it is, what to use it for" value="${esc(note || "")}"><button class="btn small" data-mat-del title="Remove">×</button></li>`;
  return `<h2>Materials</h2><p class="muted small">What a colleague (or anyone) already made: drafts, slides, PDFs, screenshots, a repo, a post.
    Every Claude run on this video reads them first. Links also go into references.md.</p>
    <div class="dropzone" id="mat-drop">Drop files here, or <label class="linklike">choose files<input type="file" multiple hidden id="mat-file"></label></div>
    <div class="row" style="margin-top:8px;gap:6px"><input id="mat-url" placeholder="https://… (a repo, a post, a doc)" style="flex:2">
      <input id="mat-label" placeholder="Label" style="flex:1"><input id="mat-lnote" placeholder="Note (optional)" style="flex:1"><button class="btn" id="mat-add" style="flex:0">Add link</button></div>
    <ul class="mats">${m.files.map(f => item("file", f.file, f.file, media(name, f.path), fmtSize(f.size), f.note)).join("")}
      ${m.links.map(l => item("url", l.url, l.label || l.url, l.url, "link", l.note)).join("")}</ul>
    ${m.files.length || m.links.length ? "" : '<p class="muted small">Nothing yet.</p>'}
    <p class="small muted">Google Docs: paste the text into research.md as well; runs from the studio may not be able to open them.</p>`;
}
function wireMaterials(name) {
  const box = app.querySelector("#materials"); if (!box) return;
  const base = `/api/videos/${encodeURIComponent(name)}/materials`;
  const redraw = m => { box.innerHTML = materialsHtml(name, m); wireMaterials(name); };
  const upload = async files => {
    let m;
    for (const f of files) {
      toast(`Uploading ${f.name}…`);
      const r = await fetch(`${base}?file=${encodeURIComponent(f.name)}`, { method: "POST", headers: { "X-Studio": "1", "Content-Type": "application/octet-stream" }, body: f });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { toast(`${f.name}: ${j.error || r.statusText}`); continue; }
      m = j.materials;
    }
    if (m) { redraw(m); toast("Saved to materials/"); }
  };
  const dz = box.querySelector("#mat-drop");
  dz.ondragover = e => { e.preventDefault(); dz.classList.add("over"); };
  dz.ondragleave = () => dz.classList.remove("over");
  dz.ondrop = e => { e.preventDefault(); dz.classList.remove("over"); if (e.dataTransfer.files.length) upload([...e.dataTransfer.files]);
    else { const t = e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain"); if (/^https?:\/\//.test(t)) box.querySelector("#mat-url").value = t.trim(); } };
  box.querySelector("#mat-file").onchange = e => upload([...e.target.files]);
  box.querySelector("#mat-add").onclick = async () => {
    try { const j = await api(`${base}/link`, { method: "POST", body: { url: box.querySelector("#mat-url").value, label: box.querySelector("#mat-label").value, note: box.querySelector("#mat-lnote").value } });
      redraw(j.materials); toast("Link added (and to references.md)"); } catch (e) { toast(e.message); } };
  box.querySelectorAll("li.mat").forEach(li => {
    const key = li.dataset.file ? { file: li.dataset.file } : { url: li.dataset.url };
    li.querySelector(".mat-note").onchange = async ev => { try { await api(`${base}/note`, { method: "POST", body: { ...key, note: ev.target.value } }); toast("Note saved"); } catch (e) { toast(e.message); } };
    li.querySelector("[data-mat-del]").onclick = async () => {
      if (!confirm(`Remove ${li.dataset.file || li.dataset.url}?${li.dataset.file ? " The file is deleted." : ""}`)) return;
      try { redraw((await api(`${base}/remove`, { method: "POST", body: key })).materials); } catch (e) { toast(e.message); } };
  });
}

const HG_MODES = ["avatar", "voice"];
const HG_BY = { video: "this video", profile: "profile default", auto: "automatic" };
const HG_TYPES = [["digital_twin", "Digital twins"], ["photo_avatar", "Photo avatars"]];
const HG_TYPE = { digital_twin: "Digital twin", photo_avatar: "Photo avatar" };
const hgUrl = u => /^https?:\/\//i.test(u || "") ? u : "";
const hgText = t => esc(t).replace(/heygen auth login --oauth/g, "<code>$&</code>");
const hgNum = n => String(Math.round(Number(n) * 10) / 10);
function hgClock(t) {
  if (t == null || isNaN(t)) return "";
  const r = Math.round(t * 10) / 10, m = Math.floor(r / 60), s = (r - m * 60).toFixed(1).replace(/\.0$/, "");
  return `${m}:${s.padStart(s.includes(".") ? 4 : 2, "0")}`;
}
function hgSecs(s) {
  s = String(s ?? "").trim(); if (!s) return null;
  const m = s.match(/^(?:(\d+):)?(\d+(?:\.\d+)?)$/);
  return !m || (m[1] != null && +m[2] >= 60) ? NaN : (m[1] ? +m[1] * 60 : 0) + +m[2];
}
function hgWhere(at, rep) {
  const p = String(rep ?? "").trim() ? String(rep).trim().split(/\s*[-–—]\s*/) : null;
  const r = p && p.length === 2 ? [hgSecs(p[0]), hgSecs(p[1])] : null;
  if (p && !(r && r[0] != null && r[1] != null && r[0] < r[1])) throw new Error("Replace: A-B in M:SS or seconds, A before B, like 2:08-2:11.5");
  let a = hgSecs(at);
  if (Number.isNaN(a)) throw new Error("Place at: M:SS or seconds, like 2:10 or 130");
  if (a == null && r) a = r[0];
  const round = x => Math.round(x * 1000) / 1000;
  return { at: a == null ? undefined : round(a), replace: r ? r.map(round).join("-") : undefined };
}
async function heygenBox(name) {
  const box = $("#heygen"); if (!box) return;
  const base = `/api/videos/${encodeURIComponent(name)}/heygen`;
  let L = null, lines = { lines: [], cover: [], running: {} }, sig = "", poll = null, loading = true;
  const msgs = {}, q = s => box.querySelector(s);
  box.innerHTML = `<div class="row"><h2 style="margin:0;flex:0">HeyGen</h2>
      <div class="tabs hg-mode">${[["avatar", "Avatar"], ["voice", "Voice"], ["off", "Off"]].map(([m, t]) => `<button data-hg-mode="${m}" disabled>${t}</button>`).join("")}</div>
      <span class="small muted" id="hg-by" style="flex:0;white-space:nowrap"></span><span style="flex:1"></span>
      <span class="small muted" id="hg-fetched" style="flex:0;white-space:nowrap"></span><button class="btn small" id="hg-refresh" title="Read your avatars and voices from HeyGen again">Refresh</button></div>
    <p class="muted small">Lines said by your digital twin (Avatar) or in your cloned voice (Voice), placed into the cut. Adding a line is free and shows its quote; making it spends HeyGen credits (HubSpot's license).</p>
    <div id="hg-msg"></div><div id="hg-choice"><p class="muted small">Reading your avatars and voices from HeyGen…</p></div>
    <details class="hg-new" id="hg-new" hidden><summary>New line</summary><div class="stack" id="hg-form" style="margin-top:8px"></div></details>
    <h3 style="margin-top:14px">Lines</h3><div id="hg-lines"><p class="muted small">Loading…</p></div>`;
  const note = (key, text, kind = "err") => {
    msgs[key] = text ? { text, kind } : null;
    q("#hg-msg").innerHTML = Object.values(msgs).filter(Boolean).map(m => `<div class="hg-${m.kind} small">${hgText(m.text)}</div>`).join("");
  };
  const ok = () => !!L && L.allowed !== false;
  const find = (kind, id) => ((L && L[kind]) || []).find(x => x.id === id);
  const nameOf = (kind, id) => { const x = find(kind, id); return x ? x.name || x.label || id : id; };
  const who = l => l.mode === "voice" ? `Voice · ${esc(l.voice ? nameOf("voices", l.voice) : "the video's voice")}`
    : `Avatar · ${esc(l.avatar ? nameOf("avatars", l.avatar) : "the video's avatar")}${l.engine ? ` · ${esc(nameOf("engines", l.engine))}` : ""}`;
  const price = l => !l.quote ? "" : l.quote.free ? "free" : `about ${hgNum(l.quote.credits)} credits`;
  const cost = l => l.credits_used != null ? `used ${hgNum(l.credits_used)} credits` : l.quote ? `${price(l)}, about ${Math.round(l.quote.seconds)} seconds` : "no quote yet";
  const head = (items, sel, placeholder) => sel && !items.some(x => x.id === sel) ? `<option value="${esc(sel)}" selected>${esc(sel)} (not in the list)</option>`
    : sel ? "" : `<option value="" selected disabled>${esc(placeholder)}</option>`;
  const plain = (items, sel, label) => items.map(x => `<option value="${esc(x.id)}" ${x.id === sel ? "selected" : ""}>${label(x)}</option>`).join("");
  const engLabel = e => `${esc(e.label || e.id)}${e.credits_per_min != null ? ` (${esc(e.credits_per_min)} credits/min)` : ""}`;
  const voiceLabel = v => `${esc(v.name || v.id)}${v.language ? ` · ${esc(v.language)}` : ""}${v.kind ? ` · ${esc(v.kind)}` : ""}`;
  const avatarOpts = (sel, first) => {
    const all = L.avatars || [], known = HG_TYPES.map(t => t[0]);
    const groups = [...HG_TYPES, ["", "Other avatars"]].map(([t, title]) => [title, all.filter(a => t ? a.type === t : !known.includes(a.type))]).filter(g => g[1].length);
    return first + groups.map(([title, items]) => `<optgroup label="${esc(title)}">${plain(items, sel, a => `${esc(a.name || a.id)}${a.group && a.group !== a.name ? ` (${esc(a.group)})` : ""}`)}</optgroup>`).join("");
  };

  const drawChoice = () => {
    const el = q("#hg-choice"), c = (L && L.choice) || {}, by = k => HG_BY[c.set_by?.[k]] || c.set_by?.[k] || "";
    const lab = (t, k) => `${t}${by(k) ? ` <span class="muted">· ${esc(by(k))}</span>` : ""}`;
    box.querySelectorAll("[data-hg-mode]").forEach(b => { b.disabled = !ok(); b.classList.toggle("sel", ok() && b.dataset.hgMode === c.mode); });
    q("#hg-by").textContent = ok() && by("mode") ? by("mode") : "";
    q("#hg-fetched").textContent = L?.fetched ? `list from ${L.fetched}` : "";
    q("#hg-new").hidden = !ok() || !HG_MODES.includes(c.mode);
    if (!ok()) { el.innerHTML = loading ? '<p class="muted small">Reading your avatars and voices from HeyGen…</p>' : ""; return; }
    if (c.mode === "avatar") {
      const a = find("avatars", c.avatar), img = a && hgUrl(a.preview_image);
      el.innerHTML = `<div class="row hg-pick"><div><label>${lab("Avatar", "avatar")}</label><select data-hg-use="avatar">${avatarOpts(c.avatar, head(L.avatars || [], c.avatar, "Pick an avatar"))}</select></div>
        <div><label>${lab("Engine", "engine")}</label><select data-hg-use="engine">${head(L.engines || [], c.engine, "Pick an engine")}${plain(L.engines || [], c.engine, engLabel)}</select></div></div>
        ${a ? `<div class="hg-pv">${img ? `<img src="${esc(img)}" alt="${esc(a.name || a.id)}">` : ""}<span class="small muted">${esc([HG_TYPE[a.type] || a.type, a.group, a.status, a.voice && "voice " + nameOf("voices", a.voice)].filter(Boolean).join(" · "))}</span></div>` : ""}`;
    } else if (c.mode === "voice") {
      const vo = find("voices", c.voice), au = vo && hgUrl(vo.preview_audio);
      el.innerHTML = `<div class="row hg-pick"><div><label>${lab("Voice", "voice")}</label><select data-hg-use="voice">${head(L.voices || [], c.voice, "Pick a voice")}${plain(L.voices || [], c.voice, voiceLabel)}</select></div></div>
        ${vo ? `<div class="hg-pv">${au ? `<audio controls preload="none" src="${esc(au)}"></audio>` : ""}<span class="small muted">${esc([vo.language, vo.kind && vo.kind + " clone", vo.status].filter(Boolean).join(" · "))}</span></div>` : ""}`;
    } else el.innerHTML = '<p class="muted small">Off: this video has no HeyGen lines. Pick Avatar or Voice to add one.</p>';
    el.querySelectorAll("[data-hg-use]").forEach(s => s.onchange = () => use({ [s.dataset.hgUse]: s.value }));
    syncForm();
  };
  const use = async change => {
    const body = { mode: (L.choice || {}).mode, ...change };
    box.querySelectorAll("#hg-choice select, [data-hg-mode]").forEach(x => x.disabled = true);
    try { const r = await api(`${base}/use`, { method: "POST", body }); if (r.choice) L.choice = r.choice; note("act", ""); toast("HeyGen: saved for this video"); }
    catch (e) { note("act", e.message); }
    drawChoice();
  };

  const syncForm = () => {
    const f = q("#hg-form"), m = f.querySelector("[name=mode]")?.value || L?.choice?.mode;
    f.querySelectorAll("[data-hg-for]").forEach(x => x.hidden = x.dataset.hgFor !== m);
  };
  const drawForm = () => {
    const f = q("#hg-form"); if (!ok()) return;
    const keep = {}, open = f.querySelector(".hg-ovr")?.open, dflt = '<option value="">Video default</option>';
    f.querySelectorAll("[name]").forEach(i => keep[i.name] = i.value);
    f.innerHTML = `<div><label>What the line says</label><textarea name="text" rows="3" placeholder="One or two sentences, the way you'd say them."></textarea></div>
      <details class="hg-ovr"><summary class="small">Override for this line</summary><div class="row" style="margin-top:6px">
        <div><label>Mode</label><select name="mode">${dflt}<option value="avatar">Avatar</option><option value="voice">Voice</option></select></div>
        <div data-hg-for="avatar"><label>Avatar</label><select name="avatar">${avatarOpts("", dflt)}</select></div>
        <div data-hg-for="avatar"><label>Engine</label><select name="engine">${dflt}${plain(L.engines || [], "", engLabel)}</select></div>
        <div data-hg-for="voice"><label>Voice</label><select name="voice">${dflt}${plain(L.voices || [], "", voiceLabel)}</select></div></div></details>
      <div class="row"><div><label>Place at (optional: M:SS or seconds)</label><input name="at" placeholder="2:10" autocomplete="off"></div>
        <div><label>Replace (optional: A-B, the part this line stands in for)</label><input name="replace" placeholder="2:08-2:11.5" autocomplete="off"></div></div>
      <div class="row"><span class="small muted">Adding is free: it gives you the quote. Making it, from the list below, spends the credits.</span><button class="btn primary" data-hg-say style="flex:0">Add the line</button></div>
      <div data-hg-added></div>`;
    f.querySelectorAll("[name]").forEach(i => { if (keep[i.name] != null) { i.value = keep[i.name]; if (i.tagName === "SELECT" && i.selectedIndex < 0) i.selectedIndex = 0; } });
    if (open) f.querySelector(".hg-ovr").open = true;
    f.querySelector("[name=mode]").onchange = syncForm;
    f.querySelector("[data-hg-say]").onclick = sayLine;
    syncForm();
  };
  const sayLine = async () => {
    const f = q("#hg-form"), g = k => f.querySelector(`[name=${k}]`).value.trim(), out = f.querySelector("[data-hg-added]"), btn = f.querySelector("[data-hg-say]");
    const bad = t => { out.innerHTML = `<div class="hg-err small">${hgText(t)}</div>`; };
    const body = { text: g("text") }, m = g("mode") || L.choice?.mode;
    if (!body.text) return bad("Write what the line says first.");
    try { Object.assign(body, hgWhere(g("at"), g("replace"))); } catch (e) { return bad(e.message); }
    if (g("mode")) body.mode = g("mode");
    if (m === "avatar") { if (g("avatar")) body.avatar = g("avatar"); if (g("engine")) body.engine = g("engine"); }
    if (m === "voice" && g("voice")) body.voice = g("voice");
    btn.disabled = true;
    try {
      const l = (await api(`${base}/say`, { method: "POST", body })).line || {};
      out.innerHTML = `<div class="hg-ok small">Added ${esc(l.id)}: ${esc(cost(l))}. Make it from the list below when it reads right.</div>`;
      ["text", "at", "replace"].forEach(k => { f.querySelector(`[name=${k}]`).value = ""; });
      await loadLines();
    } catch (e) { bad(e.message); }
    btn.disabled = false;
  };

  const lineHtml = l => {
    const job = (lines.running || {})[l.id], busy = !!job || l.status === "making";
    const label = job ? ({ make: "making", place: "placing", unplace: "unplacing" }[job] || job) : l.status;
    const cov = (lines.cover || []).filter(c => c.line === l.id), pl = l.place && l.place.at != null ? l.place : null;
    const src = l.file && ["made", "placed"].includes(l.status) ? `${media(name, l.file)}?v=${encodeURIComponent(l.made || "")}` : "";
    const sv = !!lines.scenes_video;
    return `<div class="hg-line" data-hg-line="${esc(l.id)}">
      <div class="row"><b style="flex:0">${esc(l.id)}</b><span>${esc(l.text)}</span>${sv && l.in_cut ? `<span class="pill hg-scene">${esc(l.in_cut)}</span>` : ""}<span class="pill hg-st ${busy ? "making" : esc(l.status)}">${esc(label)}${busy ? "…" : ""}</span></div>
      <div class="small muted">${who(l)} · ${esc(cost(l))}${l.duration != null ? ` · ${hgNum(l.duration)} s long` : ""}${l.made ? ` · made ${esc(l.made)}` : ""}</div>
      ${l.status === "failed" && l.error ? `<div class="hg-err small">${hgText(l.error)}</div>` : ""}
      ${pl ? `<div class="small">${l.status === "placed" ? "Placed at" : "To place at"} ${hgClock(pl.at)}${pl.replace ? `, replacing ${hgClock(pl.replace[0])}–${hgClock(pl.replace[1])}` : ""}</div>` : ""}
      ${cov.map(c => c.covered_by == null ? `<div class="hg-warn small">Needs a full-frame cutaway in the storyboard from ${hgClock(c.start)} to ${hgClock(c.end)} (a screen or b-roll beat): it's your voice only, so the camera can't show there.</div>`
        : `<div class="small muted">Covered in the storyboard by ${esc(c.covered_by)}.</div>`).join("")}
      ${src ? (/\.(mp4|mov|m4v|webm)$/i.test(l.file) ? `<video controls preload="metadata" src="${src}"></video>` : `<audio controls preload="metadata" src="${src}"></audio>`) : ""}
      ${busy ? `<div class="small muted">${job === "make" || (!job && l.status === "making") ? "Making it at HeyGen: a few minutes." : "Rebuilding the flat cut: a minute or more."}</div>`
        : `<div class="actions">${["draft", "failed"].includes(l.status) ? `<button class="btn small primary" data-hg-make>Make${price(l) ? ` (${esc(price(l))})` : ""}</button>` : ""}
        ${l.status === "made" && !sv ? `<button class="btn small" data-hg-place>Place at…</button>` : ""}${l.status === "placed" ? `<button class="btn small" data-hg-unplace>Unplace</button>` : ""}
        ${["draft", "made", "failed"].includes(l.status) ? `<button class="btn small danger" data-hg-drop>Drop</button>` : ""}</div>`}</div>`;
  };
  const drawLines = force => {
    const s = JSON.stringify(lines); if (!force && s === sig) return; sig = s;
    const el = q("#hg-lines"), ls = lines.lines || [];
    if (lines.scenes_video && ls.length) {        // a scenes video: the lines in the video in scene order, the rest folded away
      const used = ls.filter(l => l.in_cut).sort((a, b) => a.scene - b.scene || a.id.localeCompare(b.id, undefined, { numeric: true }));
      const rest = ls.filter(l => !l.in_cut);
      el.innerHTML = (used.length ? used.map(lineHtml).join("") : '<p class="muted small">No line is in the video yet.</p>')
        + (rest.length ? `<details class="hg-rest"><summary class="small">Not in the video: ${rest.length} line${rest.length === 1 ? "" : "s"} (tests, older takes and drafts)</summary>${rest.map(lineHtml).join("")}</details>` : "");
    } else el.innerHTML = ls.length ? ls.map(lineHtml).join("") : '<p class="muted small">No lines yet.</p>';
    el.querySelectorAll("[data-hg-line]").forEach(row => {
      const l = ls.find(x => x.id === row.dataset.hgLine);
      row.querySelector("[data-hg-make]")?.addEventListener("click", () => confirmMake(l));
      row.querySelector("[data-hg-place]")?.addEventListener("click", () => placeLine(l));
      row.querySelector("[data-hg-unplace]")?.addEventListener("click", () => {
        if (confirm(`Take ${l.id} out of the cut? The flat cut is rebuilt (a minute or more). The line stays made, so you can place it again.`)) run("heygen-unplace", { line: l.id }); });
      row.querySelector("[data-hg-drop]")?.addEventListener("click", () => dropLine(l));
    });
  };
  const confirmMake = l => {
    const d = $("#dlg"), pr = price(l), secs = l.quote && l.quote.seconds;
    d.innerHTML = `<form method="dialog" class="stack"><h2>Make ${esc(l.id)}?</h2>
      <blockquote class="hg-quote">${esc(l.text)}</blockquote>
      <p>${who(l)}${secs ? `, about ${Math.round(secs)} seconds` : ""}.</p>
      <p>${l.quote?.free ? "HeyGen quotes this one as free." : pr ? `This spends <b>${esc(pr)}</b> on HubSpot's HeyGen license.` : "There's no quote for this line; making it spends HeyGen credits."}
        It runs in the background for a few minutes, and the line shows here when it's made.</p>
      <div class="row"><button class="btn" value="cancel">Cancel</button><button class="btn primary" value="ok">${pr && !l.quote?.free ? `Spend ${esc(pr)}` : "Make it"}</button></div></form>`;
    d.showModal();
    d.querySelector("form").onsubmit = ev => { if (ev.submitter?.value !== "ok") return; ev.preventDefault(); d.close(); run("heygen-make", { line: l.id, confirm: l.id }); };
  };
  const placeLine = l => {
    const d = $("#dlg"), p = l.place || {};
    d.innerHTML = `<form method="dialog" class="stack"><h2>Place ${esc(l.id)} in the cut</h2>
      <blockquote class="hg-quote">${esc(l.text)}</blockquote>
      <div class="row"><div><label>At (M:SS or seconds)</label><input name="at" value="${esc(p.at != null ? hgClock(p.at) : "")}" placeholder="2:10" autocomplete="off"></div>
        <div><label>Replace (optional: A-B)</label><input name="replace" value="${esc(p.replace ? `${hgClock(p.replace[0])}-${hgClock(p.replace[1])}` : "")}" placeholder="2:08-2:11.5" autocomplete="off"></div></div>
      <p class="small muted">Times are on the flat cut's clock, as in the Checkpoint A review. Replace is the part of the cut this line stands in for (a flubbed take); leave it empty to add the line without taking anything out. The flat cut is rebuilt, which takes a minute or more.${l.mode === "voice" ? " A voice line also needs a full-frame cutaway over it in the storyboard." : ""}</p>
      <div class="hg-err small" hidden></div>
      <div class="row"><button class="btn" value="cancel">Cancel</button><button class="btn primary" value="ok">Place it</button></div></form>`;
    d.showModal();
    d.querySelector("form").onsubmit = ev => {
      if (ev.submitter?.value !== "ok") return; ev.preventDefault();
      const err = d.querySelector(".hg-err");
      try {
        const w = hgWhere(d.querySelector("[name=at]").value, d.querySelector("[name=replace]").value);
        if (w.at == null) throw new Error("Place at: the time on the cut, like 2:10 or 130");
        d.close(); run("heygen-place", { line: l.id, ...w });
      } catch (e) { err.hidden = false; err.textContent = e.message; }
    };
  };
  const dropLine = async l => {
    if (!confirm(`Drop ${l.id}?${l.status === "made" ? ` It's made${l.credits_used != null ? ` (${hgNum(l.credits_used)} credits)` : ""}; making it again would spend again.` : ""}`)) return;
    try { await api(`${base}/drop`, { method: "POST", body: { line: l.id } }); note("act", ""); toast(`HeyGen: dropped ${l.id}`); } catch (e) { note("act", e.message); }
    loadLines();
  };
  const run = async (act, args) => {
    const op = act.replace("heygen-", "");
    lines.running = { ...(lines.running || {}), [args.line]: op }; drawLines();
    try {
      const r = await api(`/api/videos/${encodeURIComponent(name)}/action`, { method: "POST", body: { ...here, action: act, args } });
      note("act", ""); watch();
      toast(`HeyGen: ${op} ${args.line} started`);
      followJob(name, r.job, false, done);
    } catch (e) { note("act", e.message); loadLines(); }
  };
  const done = j => {
    const r = j.heygen || {};
    if (j.exit !== 0 || r.ok === false) note("act", r.error || `${j.label} failed (exit ${j.exit}); its log is under Recent runs.`);
    else if ((r.notes || []).length) note("act", r.notes.join("\n"), "ok");
    loadLines();
  };
  const loadLines = async () => {
    try { lines = await api(`${base}/lines`); note("lines", lines.error ? `Lines: ${lines.error}` : "", "warn"); }
    catch (e) { note("lines", e.message); }
    drawLines(); watch();
  };
  const watch = () => {
    const need = (lines.lines || []).some(l => l.status === "making") || Object.keys(lines.running || {}).length > 0;
    if (need && !poll) { poll = setInterval(() => { if (!document.hidden) loadLines(); }, 5000); timers.push(poll); }
    else if (!need && poll) { clearInterval(poll); poll = null; }
  };
  const loadList = async refresh => {
    const b = q("#hg-refresh"); b.disabled = true; b.textContent = refresh ? "Refreshing…" : "Refresh";
    try {
      L = await api(base + (refresh ? "?refresh=1" : ""));
      note("list", L.allowed === false ? L.error || "HeyGen isn't allowed for this video." : L.error ? `HeyGen: ${L.error}` : "", L.allowed === false ? "err" : "warn");
    } catch (e) { note("list", e.message); }
    loading = false; b.disabled = false; b.textContent = "Refresh";
    drawChoice(); drawForm(); drawLines(true);
  };
  box.querySelectorAll("[data-hg-mode]").forEach(b => b.onclick = () => { if (ok() && L.choice?.mode !== b.dataset.hgMode) use({ mode: b.dataset.hgMode }); });
  q("#hg-refresh").onclick = () => loadList(true);
  loadLines(); loadList(false);
}

function partRow(p, k) {
  return `<tr data-part><td data-num>${k + 1}</td><td><input name="n" value="${esc(p.name || "")}" ${k ? "" : "readonly"}></td><td><input name="t" value="${esc(p.title || "")}"></td>
    <td><input name="p" value="${esc(p.promise || "")}"></td><td style="width:70px"><input name="m" value="${esc(p.minutes || "")}"></td>
    <td style="width:36px">${k ? `<button class="btn" data-part-del title="Remove this part">×</button>` : ""}</td></tr>`;
}
function splitHtml(sp) {
  return `<div class="panel" style="border:2px solid var(--orange)"><h2>Make this a series?</h2>
    ${sp.why ? `<p class="muted">${esc(sp.why)}</p>` : ""}
    <label>Series</label><input name="split-series" value="${esc(sp.series)}">
    <table style="width:100%;margin-top:10px;border-collapse:collapse"><tr class="small muted"><th align="left">#</th><th align="left">Folder</th><th align="left">Title</th><th align="left">Promise</th><th align="left">Min</th></tr>
    <tbody data-parts>${sp.parts.map((p, k) => partRow(p, k)).join("")}</tbody></table>
    <button class="btn" data-part-add style="margin-top:8px">+ Add a part</button>
    <p class="small muted">Part 1 is this video. The others are created as studio projects with this video's research and links, and every part is linked to the others. Leave a folder blank to name it from the title.</p>
    <div class="actions"><button class="btn primary" data-split-accept>Make it a series</button><button class="btn" data-split-dismiss>Keep one video</button></div></div>`;
}
function editSeries(name, mine, known) {
  const d = $("#dlg"); const all = [...new Set([...known, ...mine])];
  d.innerHTML = `<form method="dialog" class="stack"><h2>Series and playlists</h2><p class="small muted">A video can be in several.</p>
    ${all.map(t => `<label style="display:flex;gap:8px;align-items:center;color:var(--ink)"><input type="checkbox" style="width:auto" value="${esc(t)}" ${mine.includes(t) ? "checked" : ""}>${esc(t)}</label>`).join("") || '<p class="muted small">No series yet.</p>'}
    <div><label>New series</label><input name="new" placeholder="Agent auth"></div>
    <div class="row"><button class="btn" value="cancel">Cancel</button><button class="btn primary" value="ok">Save</button></div></form>`;
  d.showModal();
  d.querySelector("form").onsubmit = async ev => {
    if (ev.submitter?.value !== "ok") return; ev.preventDefault();
    const titles = [...d.querySelectorAll("input[type=checkbox]:checked")].map(i => i.value);
    const nw = d.querySelector("[name=new]").value.trim(); if (nw) titles.push(nw);
    await api(`/api/videos/${name}/series`, { method: "POST", body: { titles } }); d.close(); route();
  };
}

// ---- series page ----------------------------------------------------------------------------------------------------
async function seriesPage(slugName) {
  const s = await api(`/api/series/${encodeURIComponent(slugName)}`);
  plainPage(); crumbs(`<a href="#/">Board</a> › ${esc(s.title)}`);
  const total = s.videos.reduce((a, v) => a + (v.minutes || 0), 0);
  app.innerHTML = `<div class="vgrid" style="grid-template-columns:minmax(0,1fr) 420px"><section class="stack">
      <div class="panel"><h1>${esc(s.title)}</h1><div class="muted small">${s.videos.length} video${s.videos.length === 1 ? "" : "s"}${total ? ` · about ${Math.round(total)} min in all` : ""}</div></div>
      <div class="panel"><h2>The videos, in order</h2>${s.videos.map((v, k) => `<div class="row" style="margin-bottom:8px"><span style="flex:0 0 28px">${k + 1}.</span>
        <a href="#/v/${encodeURIComponent(v.name)}" style="flex:3">${esc(v.title)}</a><span class="pill" style="flex:0">${esc((PH.find(p => p.id === v.phase) || {}).title || v.phase)}</span>
        ${lenBadge(v.minutes)}<span style="flex:0;white-space:nowrap"><button class="btn small" data-up="${k}" ${k ? "" : "disabled"}>↑</button> <button class="btn small" data-down="${k}" ${k < s.videos.length - 1 ? "" : "disabled"}>↓</button></span></div>`).join("") || '<p class="muted">No videos yet: add one from its page (Series…).</p>'}</div>
      <div class="panel"><h2>About the series</h2><div id="editor"></div></div></section>
    <aside class="stack"><div class="panel stack"><div><label>Playlist link</label><input id="pl" value="${esc(s.playlist || "")}" placeholder="https://www.youtube.com/playlist?list=…"></div>
      <div><label>Playlist description</label><textarea id="pd" rows="5" style="font-family:inherit">${esc(s.description || "")}</textarea></div>
      <div><label>Cover image (path on this Mac)</label><input id="pc" value="${esc(s.cover || "")}" placeholder="videos/_playlists/${esc(s.slug)}/playlist-cover.jpg"></div>
      <button class="btn primary" id="ssave">Save</button></div>
      <div class="panel"><button class="btn danger" id="sdel">Delete this series</button><p class="small muted">Removes the series page and takes the series off its videos. The videos stay.</p></div></aside></div>`;
  const order = s.videos.map(v => v.name);
  const put = body => api(`/api/series/${s.slug}`, { method: "PUT", body });
  app.querySelectorAll("[data-up],[data-down]").forEach(b => b.onclick = async () => {
    const k = +(b.dataset.up ?? b.dataset.down), j = b.dataset.up != null ? k - 1 : k + 1; [order[k], order[j]] = [order[j], order[k]];
    await put({ parts: order }); route(); });
  $("#sdel").onclick = async () => {
    if (!confirm(`Delete the series "${s.title}"? Its ${s.videos.length} video(s) stay; only the series page and the label go.`)) return;
    await api(`/api/series/${s.slug}`, { method: "POST", body: { delete: true } }); toast("Series deleted"); location.hash = "#/";
  };
  $("#ssave").onclick = async () => { await put({ playlist: $("#pl").value, description: $("#pd").value, cover: $("#pc").value }); toast("Saved"); };
  const ed = $("#editor");
  ed.innerHTML = `<div class="editor"><textarea></textarea><div class="preview"></div></div>`;
  const ta = ed.querySelector("textarea"), pv = ed.querySelector(".preview"); ta.value = s.md; pv.innerHTML = md(s.md);
  let tm = null; ta.oninput = () => { pv.innerHTML = md(ta.value); clearTimeout(tm); tm = setTimeout(() => put({ md: ta.value }), 1200); };
}

function qHtml(q) {
  const went = q.sent ? ` · sent to Claude ${esc(q.sent)}` : q.answer && "job" in q && ["claude", "studio"].includes(q.from) && !q.action && !(q.failed_job && q.answer === "Leave it") ? " · not sent to Claude yet" : "";
  return `<div class="q ${q.answer ? "answered" : ""}" data-q="${q.id}"><div>${esc(q.text)}</div>
    ${q.answer ? `<div class="small"><b>You:</b> ${esc(q.answer)}</div>` : `<div class="actions" style="margin-top:6px">${(q.options || []).map(o => `<button class="btn small" data-ans="${esc(o)}">${esc(o)}</button>`).join("")}</div>
    <div class="row" style="margin-top:6px"><input placeholder="Or your own answer"><button class="btn small" data-own style="flex:0">Answer</button></div>`}
    <div class="small muted">${esc(q.from)} · ${esc(q.asked)}${went}</div></div>`;
}
const pendingText = n => `${n} of your answers ${n === 1 ? "hasn't" : "haven't"} gone to Claude yet`;
function answersNotice(d) {
  const p = d.pending_answers || [];
  if (!p.length) return "";
  const ready = p.filter(x => !x.waiting).length, left = d.questions.filter(q => !q.answer && "job" in q && ["claude", "studio"].includes(q.from)).length;
  return `<div class="panel banner answers-note"><span>${pendingText(p.length)}${left ? `; ${left} still open above. They go on their own once every question from that run is answered` : ""}${ready < p.length ? ". The run that asked is still going: they go when it ends" : ""}.</span>
    ${ready ? `<button class="btn small" data-send-answers>Send ${ready === p.length ? (ready === 1 ? "it" : "them") : ready} to Claude now</button>` : ""}</div>`;
}
function bindQuestions(name, root = app) {
  root.querySelectorAll(".q:not(.answered)").forEach(el => {
    const send = async a => {
      const r = await api(`/api/videos/${name}/questions`, { method: "POST", body: { id: el.dataset.q, answer: a } });
      if (r.sent_run) { const n = r.sent_run.sent; toast(`Answered. Claude has ${n === 1 ? "it" : `all ${n} answers`} and is on it`); followJob(name, r.sent_run.job, false, () => route()); }
      else toast("Answered");
      route();
    };
    el.querySelectorAll("[data-ans]").forEach(b => b.onclick = () => send(b.dataset.ans));
    el.querySelector("[data-own]")?.addEventListener("click", () => { const t = el.querySelector("input").value.trim(); if (t) send(t); });
  });
  root.querySelectorAll("[data-send-answers]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { const r = await api(`/api/videos/${encodeURIComponent(name)}/answers`, { method: "POST", body: { ...here } }); toast(`Sent ${r.sent} answer${r.sent === 1 ? "" : "s"} to Claude`); followJob(name, r.job, false, () => route()); route(); }
    catch (e) { toast(e.message); b.disabled = false; }
  });
}

async function runAction(name, act, args, done) {
  if (act === "shorten" && !args && cur?.video?.legacy) args = { hubspot: confirm("Is this HubSpot content? (Bitly is HubSpot's account, for HubSpot videos only)") };
  if (act === "archive" && !confirm(`Archive ${name} to Drive?\n\nThe finished video goes to the team Drive (if it isn't there yet), and everything else in its folder goes into ${name}-project.zip beside it. Once both copies are checked, the media on this Mac is deleted; the documents and studio records stay.`)) return false;
  try { const r = await api(`/api/videos/${encodeURIComponent(name)}/action`, { method: "POST", body: { ...here, action: act, args } }); toast("Started: " + (ACTION_LABELS[act] || act)); followJob(name, r.job, false, done); return true; }
  catch (e) { toast(e.message); return false; }
}

function jobHtml(j) {
  return `<div class="job" data-job="${j.id}"><div class="row"><b>${esc(j.label || j.kind)}</b><span class="small muted" style="text-align:right">${esc(j.started)} · ${j.running ? "running…" : j.exit === 0 ? "done" : "exit " + j.exit}${j.cost ? ` · $${Number(j.cost).toFixed(2)}` : ""}</span></div>
    ${j.reply ? `<div class="reply">${esc(j.reply)}</div>` : ""}<details ${j.running ? "open" : ""}><summary class="small">Log</summary><pre>${esc(j.log || "")}</pre></details></div>`;
}
async function renderJobs(box, name, list, done) {
  if (!box) return;
  if (!list.length && box.id === "all-jobs") box.innerHTML = '<p class="muted small">Nothing yet.</p>';
  for (const j of list.slice(0, 6)) {
    const full = await api(`/api/videos/${encodeURIComponent(name)}/jobs/${j.id}`).catch(() => j);
    if (!box.isConnected) return;
    box.insertAdjacentHTML("beforeend", jobHtml(full));
    if (full.running) followJob(name, j.id, true, done);
  }
}
function followJob(name, id, existing, done) {
  const box = $("#jobs");
  if (box && !existing && !box.querySelector(`[data-job="${id}"]`)) box.insertAdjacentHTML("afterbegin", `<div class="job" data-job="${id}">starting…</div>`);
  if (following.has(id)) return;
  following.add(id);
  let misses = 0;
  const t = setInterval(async () => {
    const j = await api(`/api/videos/${encodeURIComponent(name)}/jobs/${id}`).catch(() => null);
    if (!j) { if (++misses > 60) { clearInterval(t); following.delete(id); } return; }
    misses = 0;
    document.querySelectorAll(`[data-job="${id}"]`).forEach(el => { el.outerHTML = jobHtml(j); });
    document.querySelectorAll(`[data-job="${id}"] pre`).forEach(pre => { pre.scrollTop = pre.scrollHeight; });
    if (!j.running) {
      clearInterval(t); following.delete(id);
      if (j.kind !== "chat") toast(`${j.label}: ${j.exit === 0 ? "done" : "failed"}`);
      if (done && location.hash.startsWith(`#/v/${encodeURIComponent(name)}`)) done(j);
    }
  }, 2000);
}

async function openDoc(el, name, path, mode, locked) {
  const d = await api(`/api/videos/${encodeURIComponent(name)}/doc?path=${encodeURIComponent(path)}`);
  if (!el.isConnected) return;
  const view = x => path.endsWith(".txt") ? `<pre>${esc(x)}</pre>` : md(x), ro = d.read_only || locked;
  if (mode === "show") {
    el.innerHTML = `<div class="doc-view">${d.text.trim() ? view(d.text) : '<p class="muted">Nothing here yet.</p>'}</div>
      ${ro ? "" : '<div class="go" style="margin-top:10px"><button class="btn small" data-edit>Edit</button></div>'}`;
    el.querySelector("[data-edit]")?.addEventListener("click", () => openDoc(el, name, path, "docs"));
    return;
  }
  el.innerHTML = `<div class="editor"><textarea ${ro ? "readonly" : ""} spellcheck="true"></textarea><div class="preview"></div></div>
    <div class="go" style="margin-top:8px"><span class="small muted savestate" style="flex:1">${locked ? "Claude is working on this step; the editor unlocks when it's done." : d.read_only ? "Generated: change it with a request or an action" : d.exists ? "Saved" : "Not created yet: it saves when you type"}</span>
    ${ro ? "" : '<button class="btn" data-save>Save <span class="kbd">⌘S</span></button>'}</div>`;
  const ta = el.querySelector("textarea"), pv = el.querySelector(".preview"), ss = el.querySelector(".savestate");
  ta.value = d.text; pv.innerHTML = view(d.text);
  let dirty = false, tm = null;
  const save = async () => {
    if (!dirty) return; clearTimeout(tm);
    const text = ta.value;
    await api(`/api/videos/${encodeURIComponent(name)}/doc?path=${encodeURIComponent(path)}`, { method: "PUT", body: { text } });
    if (ta.value === text) dirty = false; ss.textContent = "Saved " + new Date().toLocaleTimeString();
  };
  editors.push({ dirty: () => dirty, save });
  const live = path === "SCRIPT.md" && cur && cur.length.source !== "cut";
  ta.oninput = () => {
    dirty = true; ss.textContent = "Editing…"; pv.innerHTML = view(ta.value);
    if (live && $("#lenp")) $("#lenp").innerHTML = lenLine(cur, scriptMinutes(ta.value));
    clearTimeout(tm); tm = setTimeout(save, 1500);
  };
  ta.onkeydown = e => { if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); } };
  el.querySelector("[data-save]")?.addEventListener("click", save);
}

async function chat(name) {
  const box = $("#msgs"), inp = $("#chat-in"); if (!box) return;
  const draw = async () => {
    const { messages } = await api(`/api/videos/${encodeURIComponent(name)}/chat`);
    if (!box.isConnected) return false;
    box.innerHTML = messages.length ? messages.map(m => `<div class="m ${m.role}">${m.text ? (m.role === "claude" ? md(m.text) : esc(m.text)) : "<i>thinking…</i>"}</div>`).join("")
      : '<p class="muted small">Ask anything about this video. Claude works in this video only, in its own session.</p>';
    box.scrollTop = box.scrollHeight;
    const thinking = messages.some(m => m.role === "claude" && !m.text);
    $("#drawer-toggle")?.classList.toggle("busy", thinking);
    return thinking;
  };
  let pending = await draw();
  const t = setInterval(async () => { if (pending) pending = await draw(); }, 2500); timers.push(t);
  inp.onkeydown = async e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); const text = inp.value.trim(); if (!text) return; inp.value = "";
      try { await api(`/api/videos/${encodeURIComponent(name)}/chat`, { method: "POST", body: { text, ...here } }); pending = await draw(); } catch (er) { toast(er.message); } }
  };
}

// ---- review ------------------------------------------------------------------------------------------------------
async function reviewUI(box, name, which, d, mine) {
  const rv = d.reviews[which] || {}, vid = rv.video;
  let items = (await api(`/api/videos/${encodeURIComponent(name)}/comments/${which}`)).items;
  if (!box.isConnected) return;
  box.innerHTML = `<div class="rgrid"><section class="stack">
      ${vid ? `<div class="panel"><video id="vid" src="${media(name, vid)}" controls preload="metadata"></video><div class="timeline" id="tl"><div class="ph" id="ph"></div></div>
        <div class="qnote"><span class="qt" id="qt" title="The moment the note is pinned to">0:00.0</span><input id="qn" autocomplete="off" placeholder="Type a note: it pins to the moment you start typing">
          <span class="small muted">Enter saves · Esc drops</span></div></div>`
        : `<div class="panel muted">No video for this review yet${d.stage ? `: the pipeline is ${esc(stageText(d.stage))}` : ""}.</div>`}
      ${(rv.stills || []).concat(rv.variants || []).length ? `<div class="panel"><h3>Stills and variants</h3><div class="stills">${(rv.stills || []).map(s => `<img draggable="true" data-still="${esc(s)}" src="${media(name, s)}" title="${esc(s)} (click to comment on it)">`).join("")}</div>
        ${(rv.variants || []).map(x => `<div style="margin-top:10px"><div class="small muted">${esc(x)}</div><video src="${media(name, x)}" controls preload="metadata"></video></div>`).join("")}</div>` : ""}
      ${which === "package" ? `<div class="panel"><h2>Thumbnails</h2><div class="thumbs">${(rv.thumbs || []).map((t, k) => `<figure><img draggable="true" data-still="${esc(t)}" src="${media(name, t)}"><button class="btn small" data-pick-thumb="${k}">Use this one</button></figure>`).join("") || '<p class="muted">None yet: "Redraw thumbnails" on the Thumbnail step.</p>'}</div>
        <h2 style="margin-top:16px">Titles</h2>${(rv.titles || []).map((t, k) => `<div class="row" style="margin-bottom:6px"><span>${k === 0 ? "<b>" : ""}${esc(t)}${k === 0 ? "</b> (first: the one used)" : ""}</span><button class="btn small" style="flex:0" data-pick-title="${k}">Use this</button></div>`).join("")}</div>` : ""}
      ${rv.doc ? `<div class="panel"><details><summary><b>${esc(rv.doc)}</b></summary><div class="preview" id="wdoc" style="margin-top:8px"></div></details></div>` : ""}
    </section>
    <aside class="stack"><div class="panel"><div class="go"><h2 style="margin:0;flex:1">Your notes</h2><button class="btn small" id="add">+ Note</button></div>
      <p class="small muted" style="margin:6px 0 0">Just type while you watch: the note pins to the moment you start (the video pauses and the frame is kept; <span class="kbd">Enter</span> saves it and plays on, <span class="kbd">Esc</span> drops it). <span class="kbd">Space</span> plays and pauses. Drag on a frame to box what you mean; drag a still onto a note to attach it.</p>
      <div id="cms" style="margin-top:10px"></div>
      <div class="actions" style="margin-top:10px"><button class="btn primary" id="send">Send notes to Claude</button></div>
      <div id="jobs" style="margin-top:10px"></div></div></aside></div>`;

  if (rv.doc) api(`/api/videos/${name}/doc?path=${encodeURIComponent(rv.doc)}`).then(x => { const w = $("#wdoc"); if (w) w.innerHTML = md(x.text); }).catch(() => {});
  box.querySelectorAll("[data-pick-thumb]").forEach(b => b.onclick = () => runAction(name, "pick-thumb", { index: +b.dataset.pickThumb }, () => route()));
  box.querySelectorAll("[data-pick-title]").forEach(b => b.onclick = () => runAction(name, "pick-title", { index: +b.dataset.pickTitle }, () => route()));
  const video = $("#vid"), tl = $("#tl"), cms = $("#cms");
  let saveT = null;
  const persist = () => { clearTimeout(saveT); saveT = setTimeout(() => api(`/api/videos/${name}/comments/${which}`, { method: "POST", body: { items } }), 600); };
  const fmt = t => t == null ? "still" : `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}.${Math.floor((t % 1) * 10)}`;

  function drawMarkers() {
    if (!tl || !video || !video.duration) return;
    tl.querySelectorAll(".mk").forEach(m => m.remove());
    items.filter(c => c.t != null).forEach(c => { const m = document.createElement("div"); m.className = "mk"; m.style.left = (100 * c.t / video.duration) + "%"; m.title = c.text;
      m.onclick = e => { e.stopPropagation(); video.currentTime = c.t; }; tl.append(m); });
  }
  function drawComments() {
    cms.innerHTML = items.length ? "" : '<p class="muted small">No notes yet. Type while you watch, or click a still.</p>';
    items.forEach((c, k) => {
      const el = document.createElement("div"); el.className = "cm" + (c.sent ? " sent" : "");
      const img = c.frame || c.still;
      el.innerHTML = `<div class="head"><a href="#" data-jump>${esc(fmt(c.t))}</a><span>${c.sent ? "sent " + esc(c.sent) : ""} <button class="btn small" data-del>✕</button></span></div>
        ${img ? `<div class="frame"><img src="${media(name, img)}" draggable="false">${c.box ? `<div class="box"></div>` : ""}</div>` : ""}
        ${c.still && c.frame ? `<div class="small muted">with still ${esc(c.still)}</div>` : ""}
        <textarea placeholder="What should change?">${esc(c.text)}</textarea>`;
      el.querySelector("[data-jump]").onclick = e => { e.preventDefault(); if (video && c.t != null) { video.currentTime = c.t; video.scrollIntoView({ block: "center" }); } };
      el.querySelector("[data-del]").onclick = () => { items.splice(k, 1); persist(); drawComments(); drawMarkers(); };
      el.querySelector("textarea").oninput = e => { c.text = e.target.value; persist(); };
      const fr = el.querySelector(".frame");
      if (fr) {
        const im = fr.querySelector("img");
        const place = () => { const b = fr.querySelector(".box"); if (!b || !c.box || !im.naturalWidth) return; const s = im.clientWidth / im.naturalWidth;
          Object.assign(b.style, { left: c.box[0] * s + "px", top: c.box[1] * s + "px", width: c.box[2] * s + "px", height: c.box[3] * s + "px" }); };
        im.onload = place; place();
        let st = null;
        fr.onmousedown = e => { const r = im.getBoundingClientRect(); st = [e.clientX - r.left, e.clientY - r.top]; };
        fr.onmouseup = e => { if (!st) return; const r = im.getBoundingClientRect(); const en = [e.clientX - r.left, e.clientY - r.top]; const s = im.naturalWidth / im.clientWidth;
          const x = Math.min(st[0], en[0]) * s, y = Math.min(st[1], en[1]) * s, w = Math.abs(en[0] - st[0]) * s, h = Math.abs(en[1] - st[1]) * s; st = null;
          if (w < 6 || h < 6) return; c.box = [x, y, w, h].map(Math.round); persist(); drawComments(); };
      }
      el.ondragover = e => { e.preventDefault(); el.classList.add("drop"); };
      el.ondragleave = () => el.classList.remove("drop");
      el.ondrop = e => { e.preventDefault(); const s = e.dataTransfer.getData("text/still"); if (s) { c.still = s; persist(); drawComments(); } };
      cms.append(el);
    });
    drawMarkers();
  }
  const grab = async id => {      // the frame on screen, kept with the note (the note still works without it)
    try {
      const cv = document.createElement("canvas"); cv.width = video.videoWidth; cv.height = video.videoHeight;
      cv.getContext("2d").drawImage(video, 0, 0);
      return (await api(`/api/videos/${name}/frame`, { method: "POST", body: { id, png: cv.toDataURL("image/png") } })).frame;
    } catch (e) { return null; }
  };
  const sortItems = () => items.sort((a, b) => (a.t ?? 1e9) - (b.t ?? 1e9));
  async function addAtNow() {
    if (!video) return addFromStill(null);
    video.pause();
    const id = "c" + Date.now().toString(36);
    const c = { id, t: Math.round(video.currentTime * 100) / 100, text: "" };
    const f = await grab(id); if (f) c.frame = f;
    items.push(c); sortItems(); persist(); drawComments();
    const ta = [...cms.querySelectorAll(".cm")][items.indexOf(c)]?.querySelector("textarea"); ta?.focus();
  }
  // Type-to-note: the first key pins the moment (the video pauses there and its frame is grabbed); Enter saves the note
  // and plays on, Esc or emptying the box drops it. Typing anywhere on the page outside a field lands in the box.
  const qn = $("#qn"), qt = $("#qt");
  let draft = null;
  const showT = () => { if (qt && video) { qt.textContent = fmt(draft ? draft.t : video.currentTime); qt.classList.toggle("pinned", !!draft); } };
  function startDraft() {
    if (draft || !video) return;
    const id = "c" + Date.now().toString(36);
    draft = { id, t: Math.round(video.currentTime * 100) / 100, wasPlaying: !video.paused && !video.ended };
    video.pause(); draft.frame = grab(id); showT();
  }
  function endDraft(save) {
    if (!draft) return;
    const d0 = draft, text = qn.value.trim(); draft = null; qn.value = "";
    if (save && text) {
      const c = { id: d0.id, t: d0.t, text }; items.push(c); sortItems(); persist(); drawComments();
      d0.frame.then(f => { if (f && items.includes(c)) { c.frame = f; persist(); drawComments(); } });
    }
    showT();
    if (d0.wasPlaying) video.play().catch(() => {});
  }
  if (qn && video) {
    qn.oninput = () => { if (qn.value.trim() && !draft) startDraft(); else if (!qn.value.trim() && draft) endDraft(false); };
    qn.onkeydown = e => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); endDraft(true); }
      else if (e.key === "Escape") { e.preventDefault(); qn.value = ""; endDraft(false); qn.blur(); }
    };
  }
  function addFromStill(s) { items.push({ id: "c" + Date.now().toString(36), t: null, still: s, text: "" }); persist(); drawComments(); [...cms.querySelectorAll("textarea")].pop()?.focus(); }
  box.querySelectorAll("[data-still]").forEach(im => {
    im.ondragstart = e => e.dataTransfer.setData("text/still", im.dataset.still);
    im.onclick = () => addFromStill(im.dataset.still);
  });
  $("#add").onclick = addAtNow;
  const key = e => {
    const a = document.activeElement;
    if (!video || !qn || e.metaKey || e.ctrlKey || e.altKey || e.isComposing || /INPUT|TEXTAREA|SELECT/.test(a.tagName) || a.isContentEditable) return;
    if (e.key === " ") { if (a !== video) { e.preventDefault(); video.paused ? video.play().catch(() => {}) : video.pause(); } return; }
    if (e.key.length === 1) { e.preventDefault(); qn.focus(); qn.value += e.key; qn.oninput(); }
  };
  document.addEventListener("keydown", key); onLeave(() => document.removeEventListener("keydown", key));
  if (video) {
    video.onloadedmetadata = () => { drawMarkers(); showT(); };
    video.ontimeupdate = () => { const ph = $("#ph"); if (ph && video.duration) ph.style.left = (100 * video.currentTime / video.duration) + "%"; showT(); };
    tl.onclick = e => { const r = tl.getBoundingClientRect(); if (video.duration) video.currentTime = video.duration * (e.clientX - r.left) / r.width; };
  }
  $("#send").onclick = async () => {
    const unsent = items.filter(c => !c.sent && c.text.trim());
    if (!unsent.length) return toast("Write a note first");
    clearTimeout(saveT);
    await api(`/api/videos/${name}/comments/${which}`, { method: "POST", body: { items } });
    try { const r = await api(`/api/videos/${name}/notes`, { method: "POST", body: { ...here, review: which } }); toast("Notes sent"); followJob(name, r.job, false, stale);
      items = (await api(`/api/videos/${name}/comments/${which}`)).items; drawComments(); } catch (e) { toast(e.message); }
  };
  drawComments();
  renderJobs($("#jobs"), name, mine, stale);
}

route();
