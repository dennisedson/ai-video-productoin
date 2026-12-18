// Analytics: every published video, one video, a series, a campaign. Uses app.js's api, esc, app, crumbs, toast.
"use strict";
let anDays = 28, anTab = "videos", anSort = { key: "views", dir: -1 };
try { anDays = +(localStorage.getItem("an-days") ?? 28); anTab = localStorage.getItem("an-tab") || "videos"; } catch (e) { /* private window */ }
const AN_COLORS = ["#FF4800", "#0A3A3C", "#1F7A4D", "#B45309", "#6D28D9", "#0E7490", "#BE185D", "#4D7C0F"];
const fmtN = n => n == null ? "–" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? Math.round(n / 1e3) + "K" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(Math.round(n));
const fmtDur = s => s == null ? "–" : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
const fmtH = m => m == null ? "–" : m >= 600 ? fmtN(m / 60) + " h" : (m / 60).toFixed(1) + " h";
const fmtPct = p => p == null ? "–" : `${Math.round(p * 10) / 10}%`;
const fmtUsd = u => u == null ? "–" : `$${u >= 100 ? Math.round(u) : u.toFixed(2)}`;
const rangeLabel = d => d ? `last ${d} days` : "since each video went live";
const anQuery = () => `?days=${anDays || "all"}`;

function tilesHtml(t, opts = {}) {
  const tiles = [
    ["Views", fmtN(t.views)], ["Watch time", fmtH(t.minutes)], ["Avg view", fmtDur(t.avg_view_s)], ["Avg % viewed", fmtPct(t.avg_pct)],
    ["Subscribers", t.subs == null ? "–" : (t.subs > 0 ? "+" : "") + t.subs], ["Link clicks", fmtN(t.clicks)],
    ["Impressions CTR", t.ctr == null ? "–" : fmtPct(t.ctr), t.impressions ? `${fmtN(t.impressions)} impressions` : "not in the API yet"],
    ["Cost per 1K views", fmtUsd(t.cost_per_1k), t.cost != null ? `${fmtUsd(t.cost)} spent` : "no cost recorded"],
  ];
  return `<div class="an-tiles">${tiles.map(([l, v, s]) => `<div class="an-tile"><div class="an-l">${l}</div><div class="an-v">${v}</div>${s ? `<div class="an-s">${esc(s)}</div>` : ""}</div>`).join("")}</div>`;
}

// A line chart: series [{label, color, points: [{x: "YYYY-MM-DD" or number, y}]}]. Plain SVG, scales to its box.
function lineChart(series, { h = 220, yFmt = fmtN, xKind = "day", area = false, xMax = null, refLine = null, yMax = null } = {}) {
  const W = 900, H = h, L = 44, R = 12, T = 12, B = 26;
  const xs = [...new Set(series.flatMap(s => s.points.map(p => p.x)))].sort();
  if (!xs.length) return '<div class="an-empty">No numbers for this range yet.</div>';
  const num = xKind !== "day", xi = x => num ? x : xs.indexOf(x);
  const xmax = num ? (xMax ?? Math.max(...xs)) : Math.max(1, xs.length - 1);
  const top = Math.max(1e-9, ...series.flatMap(s => s.points.map(p => p.y || 0)), refLine || 0), ymax = yMax && top <= yMax ? yMax : top * 1.08;
  const X = x => L + (W - L - R) * (xi(x) / xmax), Y = y => T + (H - T - B) * (1 - (y || 0) / ymax);
  const ticks = [0, .25, .5, .75, 1].map(f => f * ymax);
  const xt = num ? [0, .25, .5, .75, 1].map(f => f * xmax) : [...new Set([0, Math.round(xs.length / 3), Math.round(2 * xs.length / 3), xs.length - 1])].map(i => xs[Math.min(i, xs.length - 1)]);
  const xlab = x => num ? `${Math.round(x * 100)}%` : new Date(x + "T12:00").toLocaleDateString([], { month: "short", day: "numeric" });
  const path = s => s.points.map((p, k) => `${k ? "L" : "M"}${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join("");
  return `<svg class="an-chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img">
    ${ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" class="an-grid"/><text x="${L - 6}" y="${Y(v) + 4}" class="an-ax" text-anchor="end">${esc(yFmt(v))}</text>`).join("")}
    ${xt.map(x => `<text x="${X(x)}" y="${H - 6}" class="an-ax" text-anchor="middle">${esc(xlab(x))}</text>`).join("")}
    ${refLine != null ? `<line x1="${L}" x2="${W - R}" y1="${Y(refLine)}" y2="${Y(refLine)}" class="an-ref"/>` : ""}
    ${series.map(s => `${area && s.points.length ? `<path d="${path(s)}L${X(s.points[s.points.length - 1].x)},${Y(0)}L${X(s.points[0].x)},${Y(0)}Z" fill="${s.color}" opacity=".12"/>` : ""}
      <path d="${path(s)}" fill="none" stroke="${s.color}" stroke-width="2.2" vector-effect="non-scaling-stroke" ${s.dash ? 'stroke-dasharray="5 4"' : ""}><title>${esc(s.label)}</title></path>`).join("")}
  </svg>${series.length > 1 ? `<div class="an-legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.label)}</span>`).join("")}</div>` : ""}`;
}
const spark = vals => {
  if (!vals || vals.length < 2) return "";
  const m = Math.max(1, ...vals), w = 90, h = 22;
  return `<svg class="an-spark" viewBox="0 0 ${w} ${h}"><path d="${vals.map((v, i) => `${i ? "L" : "M"}${(i / (vals.length - 1) * w).toFixed(1)},${(h - 2 - v / m * (h - 4)).toFixed(1)}`).join("")}" fill="none" stroke="#FF4800" stroke-width="1.5"/></svg>`;
};

function setupHtml(a) {
  if (a.client && a.signed_in) return "";
  return `<div class="panel an-setup"><h2>Connect YouTube</h2>
    <p class="small">The studio pulls views, watch time, retention and traffic sources for every published video from the YouTube Analytics API, once a day. Bitly link clicks already work without this.</p>
    <ol class="small">
      <li${a.client ? ' class="done"' : ""}>In <a href="https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com" target="_blank" rel="noopener">Google Cloud</a>, turn on the <b>YouTube Analytics API</b> for a project, set up the OAuth consent screen (Internal is fine at HubSpot), and create an <b>OAuth client ID</b> of type <b>Desktop app</b>. Download its JSON.
        ${a.client ? "<b>Done.</b>" : `<div class="an-client"><textarea id="an-client" rows="3" placeholder='Paste the JSON here: {"installed": {"client_id": …}}'></textarea><button class="btn small" id="an-client-save">Save it in the Keychain</button></div>`}</li>
      <li>${a.client ? `<a class="btn primary" href="/api/analytics/signin">Sign in with Google</a>` : "Sign in with Google"}: pick the account that manages the channel (for HubSpot Developers, the brand account you're a manager on).</li>
    </ol></div>`;
}
function statusHtml(a) {
  const err = a.error ? `<span class="an-err small">${esc(a.error)}</span>` : "";
  return `<span class="small muted">${a.running ? "Pulling now…" : a.pulled ? `Pulled ${esc(a.pulled)} · again each morning` : "Never pulled"}</span>${err}`;
}
const rangeHtml = () => `<div class="seg">${[[7, "7 days"], [28, "28 days"], [90, "90 days"], [0, "All time"]].map(([d, l]) => `<button class="${anDays === d ? "sel" : ""}" data-an-days="${d}">${l}</button>`).join("")}</div>`;
function bindTop(again, name) {
  app.querySelectorAll("[data-an-days]").forEach(b => b.onclick = () => { anDays = +b.dataset.anDays; try { localStorage.setItem("an-days", anDays); } catch (e) { } again(); });
  app.querySelector("[data-an-pull]")?.addEventListener("click", async e => {
    e.target.disabled = true;
    try { await api("/api/analytics/pull", { method: "POST", body: name ? { name } : {} }); toast("Pulling the numbers…"); setTimeout(again, 4000); }
    catch (er) { toast(er.message); e.target.disabled = false; }
  });
  app.querySelector("#an-client-save")?.addEventListener("click", async () => {
    try { await api("/api/analytics/client", { method: "POST", body: { json: $("#an-client").value } }); toast("Saved in the Keychain"); again(); } catch (e) { toast(e.message); }
  });
}
const topHtml = (title, a, sub) => `<div class="an-top"><div><h1>${esc(title)}</h1><div class="small muted">${sub || ""}</div></div><span style="flex:1"></span>
  ${statusHtml(a)}<button class="btn small" data-an-pull ${a.running ? "disabled" : ""}>${a.signed_in ? "Pull now" : "Pull link clicks"}</button>${rangeHtml()}</div>`;

function sortRows(rows) {
  const k = anSort.key;
  return [...rows].sort((a, b) => {
    const x = k === "title" ? a.title.toLowerCase() : k === "published" ? a.published : (a[k] ?? -1), y = k === "title" ? b.title.toLowerCase() : k === "published" ? b.published : (b[k] ?? -1);
    return (x > y ? 1 : x < y ? -1 : 0) * anSort.dir;
  });
}
function videoTable(rows) {
  const cols = [["title", "Video"], ["published", "Live since"], ["views", "Views"], ["minutes", "Watch time"], ["avg_view_s", "Avg view"], ["avg_pct", "Avg %"],
    ["subs", "Subs"], ["clicks", "Clicks"], ["cost_per_1k", "$ / 1K views"]];
  if (!rows.length) return '<p class="muted small">No published videos here yet. `yt published NAME URL` puts one in the catalog.</p>';
  return `<table class="an-table"><thead><tr>${cols.map(([k, l]) => `<th data-an-sort="${k}" class="${anSort.key === k ? "on" : ""}">${l}${anSort.key === k ? (anSort.dir < 0 ? " ↓" : " ↑") : ""}</th>`).join("")}<th></th></tr></thead>
    <tbody>${sortRows(rows).map(r => `<tr><td><a href="#/a/v/${encodeURIComponent(r.name)}">${esc(r.title)}</a>
        <div class="small muted">${[...r.series, ...r.campaigns.map(c => "# " + c)].map(esc).join(" · ")}</div></td>
      <td class="small">${esc(r.published)}</td><td>${fmtN(r.views)}</td><td>${fmtH(r.minutes)}</td><td>${fmtDur(r.avg_view_s)}</td><td>${fmtPct(r.avg_pct)}</td>
      <td>${r.subs > 0 ? "+" : ""}${r.subs}</td><td>${r.has_bitly ? fmtN(r.clicks) : "–"}</td><td>${fmtUsd(r.cost_per_1k)}</td><td>${spark(r.spark)}</td></tr>`).join("")}</tbody></table>`;
}
function groupTable(groups, kind) {
  if (!groups.length) return kind === "campaign" ? '<p class="muted small">No campaigns yet. A campaign is a tag on any videos, across series: a launch, a theme, a quarter.</p>' : '<p class="muted small">No series on a published video yet.</p>';
  return `<table class="an-table"><thead><tr><th>${kind === "campaign" ? "Campaign" : "Series"}</th><th>Videos</th><th>Views</th><th>Watch time</th><th>Avg %</th><th>Subs</th><th>Clicks</th><th>$ / 1K views</th></tr></thead>
    <tbody>${groups.map(g => `<tr><td><a href="#/a/${kind === "campaign" ? "c" : "s"}/${encodeURIComponent(g.slug)}">${esc(g.title)}</a>${g.note ? `<div class="small muted">${esc(g.note)}</div>` : ""}</td>
      <td>${g.total.videos}</td><td>${fmtN(g.total.views)}</td><td>${fmtH(g.total.minutes)}</td><td>${fmtPct(g.total.avg_pct)}</td><td>${g.total.subs > 0 ? "+" : ""}${g.total.subs}</td>
      <td>${fmtN(g.total.clicks)}</td><td>${fmtUsd(g.total.cost_per_1k)}</td></tr>`).join("")}</tbody></table>`;
}
function newCampaignHtml(choices) {
  return `<details class="an-new"><summary class="btn small">New campaign</summary><div class="panel stack" style="margin-top:8px">
    <div><label>Name</label><input id="an-ctitle" placeholder="e.g. Agent CLI beta launch"></div>
    <div><label>What it's for (optional)</label><input id="an-cnote" placeholder="The goal, the dates, who it's for"></div>
    <div><label>Videos</label><div class="an-picks">${choices.map(v => `<label class="an-pick"><input type="checkbox" value="${esc(v.name)}"> ${esc(v.title)}</label>`).join("")}</div></div>
    <div><button class="btn primary" id="an-csave">Make the campaign</button></div></div></details>`;
}

async function analyticsPage(h, qs) {
  plainPage();
  if (qs.get("error")) toast(qs.get("error"));
  if (qs.get("signed-in")) toast("Signed in: pulling the numbers now");
  if (h[1] === "v" && h[2]) return anVideo(h[2]);
  if ((h[1] === "s" || h[1] === "c") && h[2]) return anGroup(h[1] === "s" ? "series" : "campaign", h[2]);
  return anOverview();
}

async function anOverview() {
  const d = await api("/api/analytics" + anQuery());
  crumbs(`<a href="#/">Board</a> › Analytics`);
  const tabs = [["videos", `Videos (${d.videos.length})`], ["series", `Series (${d.series.length})`], ["campaigns", `Campaigns (${d.campaigns.length})`]];
  app.innerHTML = `<div class="an stack">${topHtml("Analytics", d.auth, `${d.total.videos} published video${d.total.videos === 1 ? "" : "s"} · ${rangeLabel(d.days)}`)}
    ${setupHtml(d.auth)}${tilesHtml(d.total)}
    <div class="panel"><h2>Views a day, every video</h2>${lineChart([{ label: "Views", color: AN_COLORS[0], points: d.daily.map(x => ({ x: x.day, y: x.views })) }], { area: true })}</div>
    <div class="panel"><div class="an-tabs"><div class="tabs">${tabs.map(([k, l]) => `<button data-an-tab="${k}" class="${anTab === k ? "sel" : ""}">${l}</button>`).join("")}</div>
      <span style="flex:1"></span>${anTab === "campaigns" ? newCampaignHtml(d.videos.map(v => ({ name: v.name, title: v.title }))) : ""}</div>
      ${anTab === "series" ? groupTable(d.series, "series") : anTab === "campaigns" ? groupTable(d.campaigns, "campaign") : videoTable(d.videos)}</div>
    <p class="small muted">Views, watch time and subscribers come from YouTube Analytics (a day or two behind), link clicks from Bitly (the hsdev.fyi links in each video's description and pinned comment), cost from each video's Cost tab (the final figure when you recorded one).</p></div>`;
  bindTop(anOverview);
  app.querySelectorAll("[data-an-tab]").forEach(b => b.onclick = () => { anTab = b.dataset.anTab; try { localStorage.setItem("an-tab", anTab); } catch (e) { } anOverview(); });
  app.querySelectorAll("[data-an-sort]").forEach(th => th.onclick = () => { const k = th.dataset.anSort; anSort = { key: k, dir: anSort.key === k ? -anSort.dir : (k === "title" ? 1 : -1) }; anOverview(); });
  $("#an-csave")?.addEventListener("click", async () => {
    const videos = [...app.querySelectorAll(".an-picks input:checked")].map(i => i.value);
    try { const c = await api("/api/analytics/campaign", { method: "POST", body: { title: $("#an-ctitle").value, note: $("#an-cnote").value, videos } }); location.hash = `#/a/c/${c.slug}`; }
    catch (e) { toast(e.message); }
  });
  if (d.auth.running) timers.push(setInterval(async () => { const a = (await api("/api/analytics" + anQuery())).auth; if (!a.running) anOverview(); }, 5000));
}

async function anVideo(name) {
  const d = await api(`/api/analytics/video/${encodeURIComponent(name)}` + anQuery());
  crumbs(`<a href="#/">Board</a> › <a href="#/a">Analytics</a> › ${esc(d.title)}`);
  const lt = d.lifetime;
  const tr = d.traffic.slice(0, 8), trMax = Math.max(1, ...tr.map(t => t.views)), trSum = d.traffic.reduce((a, t) => a + t.views, 0) || 1;
  const ret = d.retention || [];
  const man = d.manual || {};
  app.innerHTML = `<div class="an stack">${topHtml(d.title, d.auth, `Live since ${esc(d.published)} · ${rangeLabel(d.days)}${lt ? ` · ${fmtN(lt.views)} views in all` : ""}
      · <a href="${esc(d.url)}" target="_blank" rel="noopener">YouTube</a>${d.has_folder ?` · <a href="#/v/${encodeURIComponent(name)}">Studio page</a>` : ""}`)}
    ${setupHtml(d.auth)}${tilesHtml({ ...d, cost_per_1k: d.cost_per_1k, cost: d.cost })}
    <div class="an-two">
      <div class="panel"><h2>Views and watch time a day</h2>${lineChart([{ label: "Views", color: AN_COLORS[0], points: d.daily.map(x => ({ x: x.day, y: x.views })) },
        { label: "Minutes watched", color: AN_COLORS[1], dash: true, points: d.daily.map(x => ({ x: x.day, y: x.minutes })) }])}</div>
      <div class="panel"><h2>Audience retention</h2>${ret.length ? lineChart([{ label: "Still watching (share of views)", color: AN_COLORS[0], points: ret.map(r => ({ x: r[0], y: r[1] })) }],
        { xKind: "ratio", xMax: 1, yMax: 1, yFmt: v => Math.round(v * 100) + "%", area: true })
        + (ret.some(r => r[2] != null) ? `<p class="small muted">Against videos of the same length on YouTube: ${fmtPct(ret.reduce((a, r) => a + (r[2] || 0), 0) / ret.length * 100)} (50% is the middle). Lifetime, organic views only.</p>` : "")
        : '<div class="an-empty">YouTube shows retention once a video has enough views.</div>'}</div>
    </div>
    <div class="an-two">
      <div class="panel"><h2>Where the views came from</h2>${tr.length ? tr.map(t => `<div class="an-bar"><span>${esc(t.label)}</span><div><i style="width:${(t.views / trMax * 100).toFixed(1)}%"></i></div><b>${fmtN(t.views)}</b><span class="muted small">${Math.round(t.views / trSum * 100)}%</span></div>`).join("")
        : '<div class="an-empty">No traffic sources yet.</div>'}<p class="small muted">Since it went live.</p></div>
      <div class="panel"><h2>Link clicks</h2>${d.links.length ? `<table class="an-table"><thead><tr><th>Link</th><th>Where</th><th>Clicks</th></tr></thead><tbody>${d.links.map(l => `<tr><td><a href="${esc(l.bitly)}" target="_blank" rel="noopener">${esc(l.label || l.link)}</a></td><td class="small">${esc(l.where)}</td><td>${fmtN(l.clicks)}</td></tr>`).join("")}</tbody></table>`
        : '<div class="an-empty">No Bitly links for this video (hubspot profile videos only).</div>'}</div>
    </div>
    <div class="an-two">
      <div class="panel"><h2>Campaigns</h2><p class="small muted">Tags on this video, across series. Type a new one to make it.</p>
        <div class="an-chips">${d.campaigns.map(c => `<span class="pill an-chip">${esc(c)} <button data-an-untag="${esc(c)}" title="Take it off">×</button></span>`).join("") || '<span class="small muted">None yet.</span>'}</div>
        <div class="row" style="margin-top:8px"><input id="an-tag" list="an-camps" placeholder="Add to a campaign"><datalist id="an-camps">${d.all_campaigns.filter(c => !d.campaigns.includes(c)).map(c => `<option value="${esc(c)}">`).join("")}</datalist>
          <button class="btn small" id="an-tag-add" style="flex:0">Add</button></div>
        <p class="small muted" style="margin-top:10px">Series: ${d.series.map(s => `<a href="#/a/s/${encodeURIComponent(slugOf(s))}">${esc(s)}</a>`).join(", ") || "none"}</p></div>
      <div class="panel"><h2>Impressions</h2>${d.reach === "api" ? `<p class="small">${fmtN(d.impressions)} impressions, ${fmtPct(d.ctr)} click-through (from YouTube).</p>`
        : `<p class="small muted">YouTube's API doesn't give this channel's thumbnail impressions, so type them from YouTube Studio (Analytics › this video › Reach, lifetime).</p>
        <div class="row"><div><label>Impressions</label><input id="an-imp" inputmode="numeric" value="${man.impressions ?? ""}"></div><div><label>Impressions CTR (%)</label><input id="an-ctr" inputmode="decimal" value="${man.ctr ?? ""}"></div></div>
        <div style="margin-top:8px"><button class="btn small" id="an-man">Save</button>${man.at ? ` <span class="small muted">Saved ${esc(man.at)}</span>` : ""}</div>`}</div>
    </div></div>`;
  bindTop(() => anVideo(name), name);
  const tag = list => api("/api/analytics/tags", { method: "POST", body: { name, campaigns: list } }).then(() => anVideo(name)).catch(e => toast(e.message));
  app.querySelectorAll("[data-an-untag]").forEach(b => b.onclick = () => tag(d.campaigns.filter(c => c !== b.dataset.anUntag)));
  $("#an-tag-add")?.addEventListener("click", () => { const v = $("#an-tag").value.trim(); if (v) tag([...d.campaigns, v]); });
  $("#an-tag")?.addEventListener("keydown", e => { if (e.key === "Enter") $("#an-tag-add").click(); });
  $("#an-man")?.addEventListener("click", () => api("/api/analytics/manual", { method: "POST", body: { name, impressions: $("#an-imp").value.trim(), ctr: $("#an-ctr").value.trim() } })
    .then(() => { toast("Saved"); anVideo(name); }).catch(e => toast(e.message)));
}

async function anGroup(kind, slug) {
  const d = await api(`/api/analytics/${kind}/${encodeURIComponent(slug)}` + anQuery());
  crumbs(`<a href="#/">Board</a> › <a href="#/a">Analytics</a> › ${esc(d.title)}`);
  const lines = d.lines.map((l, k) => ({ label: l.title, color: AN_COLORS[k % AN_COLORS.length], points: l.daily.map(x => ({ x: x.day, y: x.views })) }));
  app.innerHTML = `<div class="an stack">${topHtml(d.title, d.auth, `${kind === "campaign" ? "Campaign" : "Series"} · ${d.videos.length} published video${d.videos.length === 1 ? "" : "s"} · ${rangeLabel(d.days)}${kind === "series" ? ` · <a href="#/s/${encodeURIComponent(slug)}">Series page</a>` : ""}`)}
    ${d.note ? `<p class="small">${esc(d.note)}</p>` : ""}${tilesHtml(d.total)}
    <div class="panel"><h2>Views a day, by video</h2>${lineChart(lines.length ? lines : [{ label: "Views", color: AN_COLORS[0], points: d.daily.map(x => ({ x: x.day, y: x.views })) }])}</div>
    <div class="panel"><h2>The videos</h2>${videoTable(d.videos.map(v => ({ ...v })))}</div>
    ${kind === "campaign" ? `<div class="panel stack"><h2>Edit the campaign</h2>
      <div class="row"><div><label>Name</label><input id="an-ctitle" value="${esc(d.title)}"></div><div><label>What it's for</label><input id="an-cnote" value="${esc(d.note || "")}"></div></div>
      <div><label>Videos</label><div class="an-picks">${d.choices.map(v => `<label class="an-pick"><input type="checkbox" value="${esc(v.name)}" ${d.members.includes(v.name) ? "checked" : ""}> ${esc(v.title)}</label>`).join("")}</div></div>
      <div class="go"><button class="btn primary" id="an-csave">Save</button><span style="flex:1"></span><button class="btn danger" id="an-cdel">Delete the campaign</button></div></div>` : ""}</div>`;
  bindTop(() => anGroup(kind, slug));
  app.querySelectorAll("[data-an-sort]").forEach(th => th.onclick = () => { const k = th.dataset.anSort; anSort = { key: k, dir: anSort.key === k ? -anSort.dir : (k === "title" ? 1 : -1) }; anGroup(kind, slug); });
  $("#an-csave")?.addEventListener("click", async () => {
    const videos = [...app.querySelectorAll(".an-picks input:checked")].map(i => i.value);
    try { const c = await api("/api/analytics/campaign", { method: "POST", body: { slug, title: $("#an-ctitle").value, note: $("#an-cnote").value, videos } }); toast("Saved"); location.hash = `#/a/c/${c.slug}`; if (c.slug === slug) anGroup(kind, slug); }
    catch (e) { toast(e.message); }
  });
  $("#an-cdel")?.addEventListener("click", async () => {
    if (!confirm(`Delete the campaign "${d.title}"? The videos and their numbers stay.`)) return;
    await api("/api/analytics/campaign/delete", { method: "POST", body: { slug } }); location.hash = "#/a";
  });
}
