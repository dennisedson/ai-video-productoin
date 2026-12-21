#!/usr/bin/env python3
"""server.py: the studio, a page on http://127.0.0.1:4040 where Dennis follows every video from idea to results.

  python3 server.py [--port 4040]        (yt app starts it; launchd keeps it running after install.sh)

Reads and writes videos/<name>/ through core.py; starts `yt` commands and Claude runs as background jobs. Binds to
127.0.0.1 only. Every POST and PUT needs the header X-Studio: 1. Paths stay inside the video's folder.
"""
import base64, json, mimetypes, os, re, shlex, shutil, subprocess, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, unquote, quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analytics, core, costs, scenes

WEB = os.path.join(HERE, "web")
PIPE = os.path.dirname(HERE)
EDITABLE_EXTRA = ("notes.txt", "PAPER-CUT.md", "CHECKPOINT-B.md")
READ_ONLY = ("youtube/YOUTUBE.md",)
GATE_TEXT = {"cut": "a video moves into Cut when its cut starts: Recording › Start the cut",
             "storyboard": "a video moves into Storyboard when you approve the cut: Cut › Approve",
             "render": "a video moves into Render when you approve the storyboard: Storyboard › Approve"}
_actions = threading.Lock()


def config():
    """pipeline/config.sh as a dict (KEY="value" lines), for CLAUDE_BIN, BUDGET_USD and MODEL."""
    out = {}
    try:
        for line in open(os.path.join(PIPE, "config.sh")):
            m = re.match(r'^([A-Z_]+)="([^"]*)"', line.strip())
            if m:
                out[m.group(1)] = m.group(2)
    except OSError:
        pass
    return out


def yt_argv(*args):
    yt = os.environ.get("STUDIO_YT")
    return ([yt] if yt else ["bash", os.path.join(PIPE, "yt")]) + list(args)


def claude_argv(prompt, extra=(), needs=True):
    """A Claude run; every run but the chat also gets prompts/needs-you.md: what it needs from Dennis is a question."""
    if needs:
        try:
            prompt = prompt.rstrip() + "\n\n" + open(os.path.join(HERE, "prompts", "needs-you.md")).read()
        except OSError:
            pass
    cfg = config()
    bin_ = os.environ.get("STUDIO_CLAUDE") or cfg.get("CLAUDE_BIN") or "claude"
    model = os.environ.get("STUDIO_MODEL", "sonnet")
    return [bin_, "-p", prompt, "--permission-mode", "auto", "--permission-prompts", "none", "--output-format", "json",
            "--max-budget-usd", cfg.get("BUDGET_USD", "20"), "--model", model] + list(extra)


def claude_result(log):
    """The reply and cost from a claude -p --output-format json log (the last JSON object in it)."""
    for chunk in reversed([c for c in re.split(r"\n(?=\{)", log.strip()) if c.strip().startswith("{")]):
        try:
            j = json.loads(chunk)
            return j.get("result") or "", j.get("total_cost_usd")
        except ValueError:
            continue
    return log.strip()[-4000:], None


def all_docs():
    seen = []
    for p in core.PHASES:
        for d in p.get("docs", []):
            if d not in seen:
                seen.append(d)
    return seen + [d for d in EDITABLE_EXTRA if d not in seen]


def reviews(name):
    w = core.video_dir(name)
    rel = lambda p: p if os.path.exists(os.path.join(w, p)) else None
    snaps = sorted(f for f in os.listdir(os.path.join(w, "snaps"))) if os.path.isdir(os.path.join(w, "snaps")) else []
    meta = core._read(os.path.join(w, "youtube", "metadata.json"), {}) or {}
    thumbs = sorted(f for f in os.listdir(os.path.join(w, "youtube"))
                    if re.match(r"^thumbnail-\d+\.jpg$", f)) if os.path.isdir(os.path.join(w, "youtube")) else []
    provided = (meta.get("thumbnail") or {}).get("provided") or ""   # a finished thumbnail that came with the video: first
    if provided and os.path.isfile(os.path.join(w, "youtube", provided)):
        thumbs = [provided] + thumbs
    variants = sorted(os.listdir(os.path.join(w, "review", "variants"))) if os.path.isdir(os.path.join(w, "review", "variants")) else []
    return {
        "A": {"video": rel("review/cut-review.mp4"), "stills": ["snaps/" + s for s in snaps if s.startswith(("grade", "screen"))],
              "doc": "PAPER-CUT.md"},
        "B": {"video": rel("review/preview.mp4"), "stills": (["snaps/sheet.png"] if "sheet.png" in snaps else []),
              "variants": ["review/variants/" + v for v in variants], "doc": "CHECKPOINT-B.md"},
        "package": {"thumbs": ["youtube/" + t for t in thumbs],
                    "titles": [(t["title"] if isinstance(t, dict) else t) for t in meta.get("titles", [])],
                    "video": next((f for f in sorted(os.listdir(w)) if f.endswith((".mp4", ".mov"))), None),
                    "doc": "youtube/YOUTUBE.md"},
    }


def cut_gate(name, st=None, ms=None):
    st = core.state(name) if st is None else st
    stage, failed = (st or {}).get("stage", ""), core.cut_failure(st)
    out = {"route": scenes.cut_route(name), "stage": stage, "failed": failed, "started": bool(stage) and not failed,
           "running": any(j["running"] and j["id"] in core._procs and (j.get("label") or "").startswith("Start the cut") for j in core.jobs(name, 20))}
    if out["route"] == "scenes":
        out.update(scenes.cut_ready(name, ms))
    else:
        raw = os.path.join(core.video_dir(name), "raw")
        vids = sorted(f for f in os.listdir(raw) if f.lower().endswith(scenes.VIDEOS)) if os.path.isdir(raw) else []
        out.update(ready=bool(vids), warnings=[], summary=", ".join(vids),
                   blockers=[] if vids else ["nothing in raw/ yet: put the camera file in (the one with the mic), and the screen file for a tutorial"])
    return out


def derived_done(ms):
    if ms is None:
        return {}
    return {"recording/make": not ms["to_make"] and not ms["unquoted"] and not any(r["status"] == "making" for r in ms["rows"])}


def detail(name):
    v = core.load_video(name); st = core.state(name)
    w = core.video_dir(name)
    ph = core.current_phase(name, v, st)
    cut = (core._read(os.path.join(w, "cut-map.json"), None) or {}).get("flat_duration")
    ms = scenes.make_state(name) if scenes.route(name) == "scenes" else None
    return {"video": v, "phase": ph, "stage": (st or {}).get("stage", ""), "can_move": core.can_move(ph),
            "cut_gate": cut_gate(name, st, ms), "derived": derived_done(ms),
            "history": (st or {}).get("history", [])[-8:],
            "phases": core.PHASES, "progress": v.get("phases", {}),
            "docs": {d: os.path.exists(os.path.join(w, d)) for d in all_docs()},
            "questions": core.questions(name), "jobs": core.jobs(name, 12), "reviews": reviews(name),
            "raw": sorted(os.listdir(os.path.join(w, "raw"))) if os.path.isdir(os.path.join(w, "raw")) else [],
            "split": core.split_proposal(name), "materials": core.materials(name), "all_series": [x["title"] for x in core.all_series()],
            "length": dict(zip(("target", "max"), core.profile_length(v.get("profile"))), minutes=core.estimate_minutes(name),
                           source="cut" if cut else "script"),
            "first": {"%s/%s" % (p["id"], s["id"]): first_state(name, v, p["id"], s["id"]) for p in core.PHASES for s in p["steps"] if s.get("first")},
            "route": scenes.route(name), "scenes": scenes.load(name), "working": working(name, st), "now": time.time(),
            "make": ms, "cost": costs.summary(name),
            "pending_answers": [dict(id=q["id"], waiting=asker_running(name, q)) for q in core.pending_answers(name)]}


# ---- answers: what Dennis answers goes back to Claude ---------------------------------------------------------------
_answers = threading.Lock()


def asker_running(name, q):
    try:
        return bool(q.get("job")) and core.job(name, q["job"])["running"] and q["job"] in core._procs
    except (KeyError, ValueError):
        return False


def send_answers(name, ids=None, where=None):
    """One run that acts on answered questions (all that are waiting, or these ids); the asking run must have ended."""
    with _answers:
        qs = [q for q in core.pending_answers(name) if (ids is None or q["id"] in ids) and not asker_running(name, q)]
        if not qs:
            raise ValueError("no answers waiting to go to Claude")
        asked = {}
        for q in qs:
            try:
                asked.setdefault(q.get("job") or "", core.job(name, q["job"]) if q.get("job") else {})
            except (KeyError, ValueError):
                asked[q.get("job") or ""] = {}
        first = next((j for j in asked.values() if j), {})
        if not where:
            where = {k: first[k] for k in ("phase", "step") if first.get(k)}
        runs = "; ".join('"%s" (%s)' % (j.get("label", ""), j.get("started", "")) for j in asked.values() if j) or "a run or a stage"
        lines = []
        for i, q in enumerate(qs, 1):
            opts = " | ".join(q.get("options") or [])
            lines.append("%d. %s%s\n   His answer (%s): %s" % (i, q["text"], ("\n   Options offered: " + opts) if opts else "", q.get("answered", ""), q["answer"]))
        st = core.state(name) or {}
        prompt = fill(open(os.path.join(HERE, "prompts", "answers.md")).read(),
                      {"name": name, "runs": runs, "answers": "\n".join(lines), "stage": st.get("stage") or "not started",
                       "profile": core.load_video(name).get("profile") or "hubspot"})
        jid = core.start_job(name, "answers", claude_argv(prompt), label="Your answers (%d)" % len(qs), where=where)
        core.mark_sent(name, {q["id"] for q in qs}, jid)
    return {"job": jid, "sent": len(qs)}


def auto_answers(name, *_):
    """When every question a finished run asked has an answer, those answers go to Claude on their own."""
    by = {}
    for q in core.pending_answers(name):
        if q.get("job"):
            by.setdefault(q["job"], []).append(q)
    out = None
    for jid, qs in by.items():
        if any(asker_running(name, q) for q in qs):
            continue
        if any(x.get("job") == jid and not (x.get("answer") or "").strip() for x in core.questions(name)):
            continue
        try:
            out = send_answers(name, {q["id"] for q in qs})
        except ValueError:
            pass
    return out


core.on_job_done.append(auto_answers)


def run_failure(m, log):
    """Why a finished run failed, in a line, or "" when it didn't (a run Dennis stopped didn't fail)."""
    rc = m.get("exit")
    if rc is None or rc < 0 or m.get("kind") == "chat":
        return ""
    for chunk in reversed([c for c in re.split(r"\n(?=\{)", (log or "").strip()) if c.strip().startswith("{")]):
        try:
            j = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(j, dict) and "is_error" in j:
            if j.get("is_error") or rc:
                why = (j.get("result") or "").strip() or str(j.get("subtype") or "error").replace("_", " ")
                return " ".join(why.split())[:300]
            return ""
    if not rc:
        return ""
    lines = [l.strip() for l in (log or "").splitlines() if l.strip()]
    tail = next((l for l in reversed(lines) if re.search(r"error|fail|refus|can't|cannot|not ", l, re.I)), lines[-1] if lines else "")
    return (re.sub(r"^(\w+Error|error):\s*", "", tail) or "it stopped with exit %d" % rc)[:300]


def flag_failed_run(name, m):
    try:
        log = core.job(name, m["id"]).get("log", "")
    except (KeyError, ValueError):
        log = ""
    why = run_failure(m, log)
    if why:
        core.flag_failure(name, m["id"], m.get("label") or m.get("kind") or "a run", why)


def studio_url(name, m=None):
    port = os.environ.get("STUDIO_PORT", "4040")
    where = "/".join(quote(m[k]) for k in ("phase", "step") if m and m.get(k)) if m and m.get("phase") else ""
    return "http://127.0.0.1:%s/#/v/%s%s" % (port, quote(name), "/" + where if where else "")


def notify(title, message, url):
    """A Mac notification; a click opens the studio there (terminal-notifier), or just shows (osascript)."""
    if sys.platform != "darwin" or os.environ.get("STUDIO_NOTIFY") == "0" or "unittest" in sys.modules:
        return
    tn = shutil.which("terminal-notifier") or next((p for p in ("/opt/homebrew/bin/terminal-notifier", "/usr/local/bin/terminal-notifier") if os.path.exists(p)), None)
    try:
        if tn:
            subprocess.run([tn, "-title", title, "-message", message, "-open", url, "-group", "studio-" + title, "-sound", "default"],
                           capture_output=True, timeout=10)
            return
        esc = lambda x: x.replace("\\", "").replace('"', "'")
        subprocess.run(["osascript", "-e", 'display notification "%s" with title "%s" sound name "default"' % (esc(message), esc(title))],
                       capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def notify_needs_you(name, m):
    """When a run (not the chat) failed, tell him. (A question Claude asks with yt ask notifies on its own.)"""
    if m.get("kind") == "chat":
        return
    open_q = [q for q in core.questions(name) if q.get("failed_job") == m["id"] and not (q.get("answer") or "").strip()]
    if not open_q:
        return
    title = core.load_video(name).get("title") or name
    first = " ".join(open_q[0]["text"].split())
    more = " (+%d more)" % (len(open_q) - 1) if len(open_q) > 1 else ""
    notify(title[:60], ("Needs you: " + first)[:180] + more, studio_url(name, m))


core.on_job_done.append(flag_failed_run)
core.on_job_done.append(notify_needs_you)


def working(name, st):
    jobs, took = core.jobs(name, 40), {}
    for j in jobs:
        if j.get("t0") and j.get("t1"):
            took.setdefault(j.get("label"), []).append(j["t1"] - j["t0"])
    out = []
    for j in jobs:
        if j["running"] and j["id"] in core._procs and j.get("kind") != "chat":
            ds = sorted(took.get(j.get("label"), []))
            out.append({"id": j["id"], "kind": j["kind"], "label": j.get("label", ""), "phase": j.get("phase", ""), "step": j.get("step", ""),
                        "t0": j.get("t0") or 0, "typical": round(ds[len(ds) // 2]) if ds else None})
    stage = (st or {}).get("stage", "")
    if stage in core.BUSY:
        at = next((h.get("at", "") for h in reversed((st or {}).get("history", [])) if h.get("stage") == stage), "")
        try:
            t0 = time.mktime(time.strptime(at, "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            t0 = 0
        typ = core.stage_typical(stage)            # this Mac's earlier runs of the stage: an estimate, never a measurement
        out.append({"id": "stage-" + stage, "kind": "stage", "label": stage, "stage": stage, "t0": t0,
                    "typical": round(typ[0]) if typ else None, "runs": typ[1] if typ else 0})
    return out


def fill(template, values):
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), template)


def step_of(b):
    try:
        ph = core.phase(b.get("phase"))
    except KeyError:
        return {}
    st = next((s for s in ph.get("steps", []) if s["id"] == b.get("step")), None)
    return {"phase": ph["id"], "step": st["id"], "step_title": st["title"]} if st else {"phase": ph["id"]}


def form_job(name, ph, form, fields, where, label=None, extra=None, first=False):
    if form.get("action"):
        argv, lab = action(name, form["action"], fields)
        return core.start_job(name, "action", argv, label=label or lab, where=where, extra=extra)
    v = core.load_video(name); target, mx = core.profile_length(v.get("profile"))
    req = fill(form["prompt"], fields).replace("<name>", name).replace("<profile>", v.get("profile") or "hubspot")
    if first:
        req = "This is the first pass on this step: do the whole step so Dennis only has to refine it.\n" + req
    title = ph["title"] + (" (step: %s)" % where["step_title"] if where.get("step_title") else "")
    prompt = fill(open(os.path.join(HERE, "prompts", "form.md")).read(),
                  {"name": name, "phase_title": title, "profile": v.get("profile") or "hubspot", "request": req,
                   "target": "%g" % target, "max": "%g" % mx})
    return core.start_job(name, "request", claude_argv(prompt), label=label or form["label"], where=where, extra=extra)


VOICEOVER_LABEL = "Write the voice-over"
VOICEOVER_DELAY = 20.0          # seconds after the last Me/Avatar/Voice click, so a row of clicks makes one run
_vo_timers, _vo_lock = {}, threading.Lock()


def needs_voiceover(name):
    """Demo scenes his avatar or voice narrates that have nothing to say yet."""
    return [s for s in scenes.load(name)["scenes"] if s["kind"] == "demo" and s["who"] in ("avatar", "voice") and not (s.get("says") or "").strip()]


def feeding_run(name):
    return next((j for j in core.jobs(name, 40) if j["running"] and j["id"] in core._procs and j.get("kind") != "chat"), None)


def start_voiceover(name):
    """A Claude run that writes the voice-over for those scenes, in his voice; never over a line already there."""
    todo = needs_voiceover(name)
    if not todo:
        return None
    if feeding_run(name):
        voiceover_soon(name)                  # one at a time: look again when this one has had time to end
        return None
    v = core.load_video(name)
    which = ", ".join("scene %d (%s)" % (s["n"], s["key"]) for s in todo)
    prompt = fill(open(os.path.join(HERE, "prompts", "voiceover.md")).read(),
                  {"name": name, "scenes": which, "profile": v.get("profile") or "hubspot"})
    return core.start_job(name, "request", claude_argv(prompt), label=VOICEOVER_LABEL, where={"phase": "recording", "step": "scenes"})


def voiceover_soon(name, delay=None):
    """After a scene goes to Avatar or Voice: write what's missing once the clicking stops."""
    if "unittest" in sys.modules and not os.environ.get("STUDIO_TEST_VOICEOVER"):
        return                                # a test's clicks never start a real Claude run
    def fire():
        with _vo_lock:
            _vo_timers.pop(name, None)
        try:
            start_voiceover(name)
        except Exception as e:
            print("voice-over for %s: %s" % (name, e), file=sys.stderr)
    with _vo_lock:
        old = _vo_timers.pop(name, None)
        if old:
            old.cancel()
        t = threading.Timer(VOICEOVER_DELAY if delay is None else delay, fire)
        t.daemon = True
        _vo_timers[name] = t
        t.start()


def start_recording(name, key=""):
    """A Claude run that records the screens of the scenes set to Claude (or one of them) with the demo recorder."""
    todo = scenes.to_record(name)
    if key:
        todo = [s for s in todo if s["key"] == key] or [s for s in scenes.load(name)["scenes"] if s["key"] == key and s["screen"] == "claude"]
    if not todo:
        raise ValueError("no scene is waiting for Claude to record it: set one to Claude under Who records the screens")
    if any(j["running"] and j["id"] in core._procs and (j.get("label") or "").startswith("Record the screens") for j in core.jobs(name)):
        raise ValueError("Claude is already recording this video's screens")
    v = core.load_video(name)
    which = ", ".join("scene %d (%s)" % (s["n"], s["key"]) for s in todo)
    prompt = fill(open(os.path.join(HERE, "prompts", "record-screens.md")).read(),
                  {"name": name, "scenes": which, "profile": v.get("profile") or "hubspot"})
    label = "Record the screens: " + ("scene %d" % todo[0]["n"] if len(todo) == 1 else "%d scenes" % len(todo))
    return core.start_job(name, "request", claude_argv(prompt), label=label, where={"phase": "recording", "step": "scenes"})


_firsts = threading.Lock()


def first_pass(pid, sid):
    try:
        return next((s.get("first") for s in core.phase(pid).get("steps", []) if s["id"] == sid), None)
    except KeyError:
        return None


def first_state(name, v, pid, sid):
    f = first_pass(pid, sid) or {}
    jid = ((v.get("phases", {}).get(pid) or {}).get("first") or {}).get(sid, "")
    touched = [d for d in f.get("writes", []) if not core.untouched(name, d, v)]
    src = f.get("stale_from")
    if touched:
        why = "you've changed %s since Claude last wrote it" % " and ".join(touched)
    elif src and core.blank(name, src, v):
        why = "%s is still the template" % src
    elif src:
        st = os.path.getmtime(core.inside(name, src))
        fresh = all(os.path.isfile(core.inside(name, d)) and os.path.getmtime(core.inside(name, d)) >= st for d in f.get("writes", []))
        why = "it's up to date with %s" % src if fresh else ""
    else:
        why = "it ran already" if jid else ""
    out = {"job": jid, "auto": not why, "why": why}
    wid = ((v.get("phases", {}).get(pid) or {}).get("waits") or {}).get(sid, "")
    w = (core._read(os.path.join(core._jdir(name), wid + ".json"), None) or {}) if wid and not why and wid in core._procs else {}
    if w and w.get("exit", 0) is None:
        out["waiting"] = w.get("label") or w.get("kind") or "another run"
    if jid:
        out.update(job_brief(name, jid, with_reply=not (f.get("writes") or f.get("adds"))))
    fx = ((v.get("phases", {}).get(pid) or {}).get("fix") or {}).get(sid) or {}
    if jid and fx.get("of") == jid:
        out["fix"] = dict(job_brief(name, fx["job"], with_reply=True), job=fx["job"])
    return out


def job_brief(name, jid, with_reply=False):
    j = core._read(os.path.join(core._jdir(name), jid + ".json"), None) or {}
    out = {"running": j.get("exit", 0) is None, "started": j.get("started", ""), "exit": j.get("exit"), "undo": bool(j.get("backup"))}
    if with_reply and j.get("kind") == "request" and j.get("exit") == 0:
        try:
            out["reply"] = claude_result(open(os.path.join(core._jdir(name), jid + ".log"), errors="replace").read()[-60000:])[0][:4000]
        except OSError:
            pass
    return out


def backup_docs(name, docs, v):
    keep = [d for d in dict.fromkeys(docs) if os.path.isfile(core.inside(name, d)) and not core.blank(name, d, v)]
    if not keep:
        return {}
    backup = "studio/before/%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:4])
    for d in keep:
        dst = core.inside(name, backup + "/" + d)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(core.inside(name, d), dst)
    return {"backup": backup, "restore": keep}


def step_context(name, where):
    if not where.get("step"):
        return ""
    ph = core.phase(where["phase"])
    st = next(s for s in ph["steps"] if s["id"] == where["step"])
    out = "\n\nDennis is looking at the studio step \"%s\" (%s): %s\n" % (st["title"], ph["title"], st.get("instructions", ""))
    runs = [j for j in core.jobs(name, 40) if j.get("phase") == where["phase"] and j.get("step") == where["step"]
            and j.get("kind") in ("request", "notes", "answers") and j.get("exit") == 0][:2]
    for j in reversed(runs):
        try:
            reply = claude_result(core.job(name, j["id"])["log"])[0].strip()
        except (KeyError, ValueError):
            continue
        if reply:
            out += "\nThe page shows him this reply from \"%s\" (%s):\n<<<\n%s\n>>>\n" % (j.get("label", ""), j.get("started", ""), reply[:3000])
    if runs:
        out += "When he refers to these notes or items by number, he means the replies above.\n"
    return out


def start_fix(name, pid, sid, note):
    docs = (first_pass(pid, sid) or {}).get("fix")
    if not docs:
        raise ValueError("this step has no check to fix from")
    with _firsts:
        v = core.load_video(name)
        cid = ((v.get("phases", {}).get(pid) or {}).get("first") or {}).get(sid)
        if not cid:
            raise ValueError("there's no check on this step yet")
        c = core.job(name, cid)
        if c["running"]:
            raise ValueError("wait for the check to finish")
        check = claude_result(c["log"])[0].strip()
        if not check:
            raise ValueError("the check left no notes to fix from")
        ph, where = core.phase(pid), step_of({"phase": pid, "step": sid})
        req = fill(open(os.path.join(HERE, "prompts", "fix.md")).read(),
                   {"docs": ", ".join(docs), "check": check, "note": str(note or "").strip() or "nothing", "name": name})
        extra = dict(backup_docs(name, docs, v), fix=True)
        jid = form_job(name, ph, {"label": "Fix what the check found", "prompt": req}, {}, where, extra=extra)
        v = core.load_video(name)
        v.setdefault("phases", {}).setdefault(pid, {"done": []}).setdefault("fix", {})[sid] = {"job": jid, "of": cid}
        core.save_video(name, v)
    return {"job": jid}


def start_first(name, pid, sid, auto):
    f = first_pass(pid, sid)
    if not f:
        raise ValueError("no first pass for %s/%s" % (pid, sid))
    with _firsts:
        v = core.load_video(name)
        if auto:
            why = "the video isn't in this stage" if pid != core.current_phase(name, v) else first_state(name, v, pid, sid)["why"]
            other = None if why else feeding_run(name)
            if other:
                v.setdefault("phases", {}).setdefault(pid, {"done": []}).setdefault("waits", {})[sid] = other["id"]
                core.save_video(name, v)
                label = other.get("label") or other["kind"]
                return {"skipped": "it starts on its own when \"%s\" is done" % label, "waiting": label}
            if why:
                if ((v.get("phases", {}).get(pid) or {}).get("waits") or {}).pop(sid, None):
                    core.save_video(name, v)
                return {"skipped": why}
        ph, where = core.phase(pid), step_of({"phase": pid, "step": sid})
        extra = dict(backup_docs(name, f.get("writes", []) + f.get("adds", []), v), first=True)
        if f.get("action"):
            argv, label = action(name, f["action"], f.get("args"))
            jid = core.start_job(name, "action", argv, label="First pass: " + label, where=where, extra=extra)
        else:
            form = next(x for x in ph["forms"] if x["id"] == f["form"])
            target, mx = core.profile_length(v.get("profile"))
            fields = {k: fill(str(x), {"target": "%g" % target, "max": "%g" % mx}) for k, x in (f.get("fields") or {}).items()}
            jid = form_job(name, ph, form, fields, where, label="First pass: " + form["label"], extra=extra, first=True)
        v = core.load_video(name)
        pr = v.setdefault("phases", {}).setdefault(pid, {"done": []})
        pr.setdefault("first", {})[sid] = jid
        (pr.get("waits") or {}).pop(sid, None)
        core.save_video(name, v)
    return {"job": jid}


def run_waiting(name, m=None):
    for pid, pr in list((core.load_video(name).get("phases") or {}).items()):
        for sid in list((pr or {}).get("waits") or {}):
            try:
                if start_first(name, pid, sid, True).get("waiting"):
                    return
            except (KeyError, ValueError) as e:
                print("first pass %s/%s for %s: %s" % (pid, sid, name, e), file=sys.stderr)
                with _firsts:
                    v = core.load_video(name)
                    if ((v.get("phases", {}).get(pid) or {}).get("waits") or {}).pop(sid, None):
                        core.save_video(name, v)


core.on_job_done.append(run_waiting)


def restore(name, jid):
    j = core.job(name, jid)
    if j["running"]:
        raise ValueError("wait for the run to finish")
    if not str(j.get("backup", "")).startswith("studio/before/"):
        raise ValueError("this run kept no copy to put back")
    done = []
    for d in j.get("restore", []):
        src = core.inside(name, j["backup"] + "/" + d)
        if d in core.DOCS and os.path.isfile(src):
            shutil.copyfile(src, core.inside(name, d))
            core.mark_edited(name, d); done.append(d)
    return done


# ---- actions: the only commands the page can start ------------------------------------------------------------------
def append_approval(name, which, words):
    d = os.path.join(core.video_dir(name), "approvals"); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "%s.md" % which), "a") as f:
        f.write("\n## %s (studio)\n\n%s\n" % (core.now(), words))


def pick(name, what, index):
    p = os.path.join(core.video_dir(name), "youtube", "metadata.json")
    m = core._read(p, None)
    if m is None:
        raise ValueError("no youtube/metadata.json yet")
    if what == "title":
        t = m.get("titles", [])
        m["titles"] = [t[index]] + [x for i, x in enumerate(t) if i != index]
    else:
        th = m.setdefault("thumbnail", {})
        provided = th.get("provided") or ""
        if provided and os.path.isfile(os.path.join(os.path.dirname(p), provided)):
            if index == 0:                                 # the finished thumbnail: it's already the one used
                return
            th.pop("provided"); core._write(p, m)          # a drawn one instead: the finished one is no longer used
            index -= 1
        o = th.get("options", [])
        if not 0 <= index < len(o):
            raise ValueError("no thumbnail %d" % (index + 1))
        chosen = dict(o[index]); chosen["why"] = "Dennis's pick"
        m["thumbnail"]["options"] = [chosen]
        yd = os.path.dirname(p)
        keep = "thumbnail-%d" % (index + 1)
        for f in os.listdir(yd):                           # the chosen files become thumbnail-1, the rest go
            mm = re.match(r"^(thumbnail-\d+)(-mobile)?\.jpg$", f)
            if mm and mm.group(1) != keep:
                os.remove(os.path.join(yd, f))
        for suf in ("", "-mobile"):
            src = os.path.join(yd, keep + suf + ".jpg")
            if os.path.exists(src) and keep != "thumbnail-1":
                os.replace(src, os.path.join(yd, "thumbnail-1" + suf + ".jpg"))
        tj = core._read(os.path.join(yd, "thumbnails.json"), {}) or {}
        if str(index + 1) in tj:
            e = tj[str(index + 1)]; e["file"], e["mobile"] = "thumbnail-1.jpg", "thumbnail-1-mobile.jpg"
            core._write(os.path.join(yd, "thumbnails.json"), {"1": e})
    core._write(p, m)


HEYGEN_MODES = ("avatar", "voice")
HEYGEN_ENGINES = ("turbo", "avatar_v", "avatar_iv", "avatar_iii")
HEYGEN_MAX_TEXT = 2000
_HG_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_HG_SECS = re.compile(r"^\d+(?:\.\d+)?$")


def last_json(text):
    for chunk in [text or ""] + [l for l in reversed((text or "").splitlines()) if l.strip().startswith("{")]:
        try:
            j = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(j, dict):
            return j
    return None


def heygen_allowed(name):
    profile = core.load_video(name).get("profile") or ""
    if profile != "hubspot":
        raise ValueError("HeyGen is HubSpot's license, for hubspot videos only (this one's profile: %s)" % (profile or "none"))


def heygen(name, op, *args, timeout=60):
    try:
        r = subprocess.run(yt_argv("heygen", op, name, *args, "--json"), capture_output=True, encoding="utf-8", errors="replace",
                           timeout=timeout, cwd=core.ROOT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ValueError("yt heygen %s took over %d s" % (op, timeout))
    except OSError as e:
        raise ValueError("can't run yt heygen %s: %s" % (op, e))
    j = last_json(r.stdout)
    if r.returncode == 0 and j is not None and j.get("ok") is not False:
        return j
    if j and j.get("error"):
        raise ValueError(str(j["error"]))
    tail = ((r.stderr or "").strip() or (r.stdout or "").strip()).splitlines()
    raise ValueError("yt heygen %s %s%s" % (op, "failed (exit %d)" % r.returncode if r.returncode else "printed no JSON",
                                           (": " + tail[-1][-300:]) if tail else ""))


def heygen_id(x):
    lid = str(x or "")
    if not re.match(r"^h\d+$", lid):
        raise ValueError("not a HeyGen line: %r" % (x,))
    return lid


def heygen_secs(x, what):
    s = str(x).strip()
    if not _HG_SECS.match(s):
        raise ValueError("%s in seconds, like 130.5 (got %r)" % (what, x))
    return ("%.3f" % float(s)).rstrip("0").rstrip(".")


def heygen_range(x):
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*$", str(x))
    if not m or float(m.group(1)) >= float(m.group(2)):
        raise ValueError("the part to replace as A-B in seconds, A before B (got %r)" % (x,))
    return "%s-%s" % (heygen_secs(m.group(1), "A"), heygen_secs(m.group(2), "B"))


def heygen_pick(b, modes):
    out = []
    if b.get("mode"):
        if b["mode"] not in modes:
            raise ValueError("mode: %s" % " or ".join(modes))
        out += ["--mode", b["mode"]]
    for k in ("avatar", "voice"):
        if b.get(k):
            if not _HG_ID.match(str(b[k])):
                raise ValueError("not a HeyGen %s: %r" % (k, b[k]))
            out += ["--" + k, str(b[k])]
    if b.get("engine"):
        if b["engine"] not in HEYGEN_ENGINES:
            raise ValueError("engine: %s" % ", ".join(HEYGEN_ENGINES))
        out += ["--engine", b["engine"]]
    return out


def heygen_place(b, need_at):
    out = []
    if b.get("at") not in (None, ""):
        out += ["--at", heygen_secs(b["at"], "the time")]
    elif need_at:
        raise ValueError("the time to place it at, in seconds")
    if b.get("replace") not in (None, ""):
        out += ["--replace", heygen_range(b["replace"])]
    return out


def heygen_lines_file(name):
    data = core._read(core.inside(name, "heygen/lines.json"), {})
    lines = data.get("lines") if isinstance(data, dict) else None
    return [l for l in lines if isinstance(l, dict)] if isinstance(lines, list) else []


def heygen_running(name):
    out = {}
    for j in core.jobs(name, 40):
        a = j.get("argv") or []
        if j.get("kind") == "action" and j["running"] and j["id"] in core._procs and "heygen" in a and len(a) > a.index("heygen") + 3:
            i = a.index("heygen")
            out[a[i + 3]] = a[i + 1]
    return out


def heygen_uses(name):
    """A scenes video's lines in the cut: {line id: (scene number, label)}; the rest are tests and older takes."""
    if scenes.route(name) != "scenes":
        return None
    rows = scenes.make_state(name)["rows"]
    spec = (core._read(os.path.join(core.video_dir(name), "scenes-cut.json"), {}) or {}).get("scenes") or {}
    uses = {}
    for r in rows:
        x = spec.get(r["key"]) if isinstance(spec.get(r["key"]), dict) else {}
        if r.get("line") and not x.get("skip"):
            uses[r["line"]] = (r["n"], "Scene %d · %s" % (r["n"], r["section"]))
        for bt in x.get("beats") or []:
            if bt.get("line") and not x.get("skip"):
                uses.setdefault(bt["line"], (r["n"], "Scene %d · %s (part of it)" % (r["n"], r["section"])))
    return uses


def heygen_lines(name):
    heygen_allowed(name)
    try:
        out = heygen(name, "lines")
    except ValueError as e:
        out = {"ok": False, "lines": heygen_lines_file(name), "error": str(e)}
    out.setdefault("lines", []); out.setdefault("cover", [])
    out["running"] = heygen_running(name)
    uses = heygen_uses(name)
    if uses is not None:                     # a scenes video: say which scene each line is, and which aren't in the video
        out["scenes_video"] = True
        for l in out["lines"]:
            if isinstance(l, dict) and l.get("id") in uses:
                l["scene"], l["in_cut"] = uses[l["id"]]
    return out


def heygen_op(name, op, b):
    heygen_allowed(name)
    if op == "use":
        if b.get("mode") not in HEYGEN_MODES + ("off",):
            raise ValueError("mode: avatar, voice or off")
        return heygen(name, "use", *heygen_pick(b, HEYGEN_MODES + ("off",)))
    if op == "say":
        text = str(b.get("text") or "").strip()
        if not text:
            raise ValueError("what the line says, please")
        if text.startswith("-"):
            raise ValueError("start the line with a word, not a dash")
        if len(text) > HEYGEN_MAX_TEXT:
            raise ValueError("a HeyGen line is a sentence or two; this one is %d characters" % len(text))
        return heygen(name, "say", text, *heygen_pick(b, HEYGEN_MODES), *heygen_place(b, False))
    lid = heygen_id(b.get("line"))
    if lid in heygen_running(name):
        raise ValueError("%s is busy; wait for it to finish" % lid)
    return heygen(name, "drop", lid)


def heygen_action(name, act, a):
    heygen_allowed(name)
    lid, op = heygen_id(a.get("line")), act.split("-", 1)[1]
    if any(j["running"] and j["id"] in core._procs and "Make the scenes" in j.get("label", "") for j in core.jobs(name, 20)):
        raise ValueError("HeyGen is making this video's scenes; wait for it to finish")
    running = heygen_running(name)
    if lid in running:
        raise ValueError("%s is busy (%s); wait for it to finish" % (lid, running[lid]))
    if op == "make":
        if a.get("confirm") != lid:
            raise ValueError("making a line spends HeyGen credits: confirm it in the studio")
        line = next((l for l in heygen_lines_file(name) if l.get("id") == lid), None)
        if line is None:
            raise ValueError("no line %s" % lid)
        if line.get("status") not in ("draft", "failed"):
            raise ValueError("%s is %s; only a draft or a failed line is made" % (lid, line.get("status")))
        return yt_argv("heygen", "make", name, lid, "--yes", "--json"), "HeyGen: make %s" % lid
    if any(o in ("place", "unplace") for o in running.values()):
        raise ValueError("the cut is being rebuilt for another line; wait for it to finish")
    if op == "place":
        where = heygen_place(a, True)
        return yt_argv("heygen", "place", name, lid, *where, "--json"), "HeyGen: place %s at %s s" % (lid, where[1])
    return yt_argv("heygen", "unplace", name, lid, "--json"), "HeyGen: unplace %s" % lid


def action(name, act, args):
    """(argv, label) for an action, after any file changes it makes; ValueError for anything not on the list."""
    w = core.video_dir(name)
    a = args or {}
    simple = {"youtube": ("youtube",), "thumb": ("thumb",), "drive": ("drive",), "rerun-cut": ("run", None, "cut"),
              "rerun-storyboard": ("run", None, "storyboard")}
    if act in simple:
        parts = [name if x is None else x for x in simple[act]]
        if act in ("youtube", "thumb", "drive"):
            parts = [parts[0], name] + parts[1:]
        if act == "drive" and a.get("no_video"):
            parts.append("--no-video")
        stage = (core.state(name) or {}).get("stage", "")
        if act == "rerun-cut" and not stage:
            raise ValueError("there's no cut to rerun yet: start it on Recording › Start the cut")
        if act in ("rerun-cut", "rerun-storyboard") and stage in core.BUSY:
            raise ValueError("the pipeline is %s right now: rerun it once that's done" % stage)
        if act in ("rerun-cut", "rerun-storyboard"):
            core.fresh_marks(name, core.PIPELINE_PHASES[0 if act == "rerun-cut" else 1:])
        return yt_argv(*parts), act
    if act == "shorten":
        return yt_argv("shorten", name, *(["--hubspot"] if a.get("hubspot") or core.load_video(name).get("profile") == "hubspot" and not core.load_video(name).get("legacy") else [])), "shorten"
    if act in ("scenes-quote", "scenes-preview"):
        if act == "scenes-quote":
            heygen_allowed(name)
        busy = [j for j in core.jobs(name, 20) if j["running"] and j["id"] in core._procs and any(k in j.get("label", "") for k in ("Quote the scenes", "Make the scenes"))]
        if busy and act == "scenes-quote":
            raise ValueError("HeyGen is busy with this video's scenes; wait for it to finish")
        if act == "scenes-preview" and any(j["running"] and j["id"] in core._procs and j.get("label") == "Put the preview together" for j in core.jobs(name, 20)):
            raise ValueError("the preview is being put together already; it shows at the top of this page when it's ready")
        return ([sys.executable, os.path.join(HERE, "scenes.py"), "heygen-quote" if act == "scenes-quote" else "preview", name],
                "Quote the scenes with HeyGen" if act == "scenes-quote" else "Put the preview together")
    if act == "scenes-listen":
        heygen_allowed(name)
        if any(j["running"] and j["id"] in core._procs and any(k in j.get("label", "") for k in ("Quote the scenes", "Make the scenes", "Hear the scenes", "Put the preview together")) for j in core.jobs(name, 20)):
            raise ValueError("HeyGen is busy with this video's scenes; wait for it to finish")
        return [sys.executable, os.path.join(HERE, "scenes.py"), "heygen-listen", name], "Hear the scenes (free voice takes)"
    if act == "scenes-make":
        heygen_allowed(name)
        if any(j["running"] and j["id"] in core._procs and any(k in j.get("label", "") for k in ("Quote the scenes", "Make the scenes", "HeyGen: make")) for j in core.jobs(name, 20)):
            raise ValueError("HeyGen is busy with this video's scenes; wait for it to finish")
        ms = scenes.make_state(name)
        if not ms["to_make"]:
            raise ValueError("nothing to make: get the quotes first")
        if str(a.get("confirm")) != scenes.credits_text(ms["credits"]):
            raise ValueError("the quote is now about %s credits: look at it again before making" % scenes.credits_text(ms["credits"]))
        return [sys.executable, os.path.join(HERE, "scenes.py"), "heygen-make", name, "--confirm", scenes.credits_text(ms["credits"])], \
            "Make the scenes with HeyGen (%d, about %s credits)" % (ms["to_make"], scenes.credits_text(ms["credits"]))
    if act == "sheets":
        return [sys.executable, os.path.join(HERE, "script_sheets.py"), name], "teleprompter and recording sheet"
    if act == "finder-raw":
        os.makedirs(os.path.join(w, "raw"), exist_ok=True)
        return ["open", os.path.join(w, "raw")], "open raw/ in Finder"
    if act in ("start-cut", "start-cut-fast"):
        g = cut_gate(name)
        if g["running"]:
            raise ValueError("the cut is starting already")
        if g["started"]:
            raise ValueError("this video's cut has started already: Cut › Approve reruns it")
        if not g["ready"]:
            raise ValueError("not ready for the cut: %s" % "; ".join(g["blockers"]))
        core.fresh_marks(name, core.PIPELINE_PHASES)
        return yt_argv("start", name, *(["--fast"] if act.endswith("fast") else [])), "Start the cut" + (" (rush)" if act.endswith("fast") else "")
    if act in ("archive", "unarchive"):
        arc = core.load_video(name).get("archived")
        if act == "archive" and arc:
            raise ValueError("already archived to Drive on %s" % arc.get("at", "?"))
        if act == "unarchive" and not arc:
            raise ValueError("this video isn't archived")
        if act == "archive" and (core.state(name) or {}).get("stage", "") in core.BUSY:
            raise ValueError("the pipeline is still working on this video: archive it once it's done")
        if act == "archive" and not core.catalog_status(name):
            raise ValueError("it isn't published yet, and the upload needs the video and thumbnails here: archive after Record it")
        return yt_argv("archive", name, "--yes" if act == "archive" else "--restore"), \
            "Archive the project to Drive" if act == "archive" else "Bring the project back from Drive"
    if act in ("approve-a", "approve-b"):              # a second click (or Next after Approve) must not start the stage twice
        stage = (core.state(name) or {}).get("stage", "")
        if stage != ("awaiting-A" if act == "approve-a" else "awaiting-B"):
            raise ValueError("this isn't waiting for your approval: the pipeline is %s" % (stage or "not started"))
    if act == "approve-a":
        grade = re.sub(r"[^a-z]", "", (a.get("grade") or "blacks").lower()) or "blacks"
        what = "a scenes video: no camera grade" if os.path.isfile(os.path.join(w, "scenes-cut.json")) else "grade: %s" % grade
        append_approval(name, "A", "approve %s (%s)%s" % (name, what, (". " + a["note"]) if a.get("note") else ""))
        core.fresh_marks(name, core.PIPELINE_PHASES[1:])
        return yt_argv("run", name, "storyboard"), "approve A: storyboard"
    if act == "approve-b":
        append_approval(name, "B", "approve %s%s" % (name, (". " + a["note"]) if a.get("note") else ""))
        core.fresh_marks(name, core.PIPELINE_PHASES[2:])
        cmd = shlex.join(yt_argv("run", name, "render")) + " && " + shlex.join(yt_argv("run", name, "youtube"))
        return ["/bin/sh", "-c", cmd], "approve B: render and YouTube"
    if act == "import":
        path = os.path.expanduser(a.get("path", ""))
        if not (os.path.isfile(path) or os.path.isdir(path)):   # the video, or its folder from the home Mac's outbox
            raise ValueError("no such file or folder: %s" % path)
        return yt_argv("import", name, path), "import the render"
    if act == "published":
        url = a.get("url", "").strip()
        if not re.match(r"^https://(youtu\.be/|(www\.)?youtube\.com/)", url):
            raise ValueError("a YouTube link, please")
        sched = a.get("scheduled", "").strip()
        if sched and not re.match(r"^\d{4}-\d{2}-\d{2}$", sched):
            raise ValueError("the date as YYYY-MM-DD")
        return yt_argv("published", name, url, *(["--scheduled", sched] if sched else [])), "record the upload"
    if act in ("pick-title", "pick-thumb"):
        pick(name, "title" if act == "pick-title" else "thumb", int(a.get("index", 0)))
        return yt_argv("youtube", name), "pick and rebuild"
    if act in ("heygen-make", "heygen-place", "heygen-unplace"):
        return heygen_action(name, act, a)
    raise ValueError("not an action: %r" % act)


# ---- chat -----------------------------------------------------------------------------------------------------------
def chat_path(name):
    return os.path.join(core.video_dir(name), "studio", "chat.json")


def chat_messages(name):
    msgs = core._read(chat_path(name), []) or []
    changed = False
    for m in msgs:
        if m["role"] == "claude" and not m.get("text") and m.get("job"):
            try:
                j = core.job(name, m["job"])
            except KeyError:
                continue
            if not j["running"]:
                m["text"], m["cost"] = claude_result(j["log"]); changed = True
    if changed:
        core._write(chat_path(name), msgs)
    return msgs


class Handler(BaseHTTPRequestHandler):
    server_version = "studio"

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json"):
        data = json.dumps(body).encode() if ctype == "application/json" else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def route(self, method):
        u = urlsplit(self.path); path = unquote(u.path); qs = parse_qs(u.query)
        if method in ("POST", "PUT") and self.headers.get("X-Studio") != "1":
            return self.send(403, {"error": "missing X-Studio header"})
        try:
            if method == "GET" and (path == "/" or path.startswith("/static/")):
                return self.static("index.html" if path == "/" else path[len("/static/"):])
            if method == "GET" and path.startswith("/media/"):
                return self.media(path[len("/media/"):])
            if path == "/api/videos":
                if method == "GET":
                    vids = core.list_videos()
                    for v in vids:
                        v["cost"] = costs.short(v["name"])
                    return self.send(200, {"videos": vids, "phases": [{"id": p["id"], "title": p["title"], "where": p.get("where")} for p in core.PHASES]})
                b = self.body()
                name = core.slug(b.get("name") or b.get("title") or "")
                if not name:
                    return self.send(400, {"error": "a name or title, please"})
                try:
                    core.scaffold(name, b.get("origin", "problem"), b.get("title", ""), b.get("series", ""), b.get("profile", "hubspot"), b.get("presenter", ""))
                except FileExistsError as e:
                    return self.send(409, {"error": str(e)})
                return self.send(200, {"name": name})
            if path == "/api/series" and method == "GET":
                return self.send(200, {"series": core.all_series()})
            ms = re.match(r"^/api/series/([a-z0-9-]+)$", path)
            if ms:
                sr = core.get_series(ms.group(1))
                if method == "POST" and self.body().get("delete"):
                    return self.send(200, {"deleted": core.delete_series(ms.group(1))})
                if method == "PUT":
                    b = self.body()
                    for k in ("playlist", "description", "cover", "parts"):
                        if k in b:
                            sr[k] = b[k]
                    if "md" in b:
                        open(os.path.join(core.series_dir(), sr["slug"] + ".md"), "w").write(b["md"])
                    sr = core.save_series(sr)
                    return self.send(200, core.get_series(sr["slug"]))
                mdp = os.path.join(core.series_dir(), sr["slug"] + ".md")
                vids = []
                for n in sr["parts"]:
                    vv = core.load_video(n)
                    vids.append({"name": n, "title": vv.get("title") or n, "phase": core.current_phase(n, vv), "minutes": core.estimate_minutes(n),
                                 "part": vv.get("part")})
                sr["videos"] = vids; sr["md"] = open(mdp).read() if os.path.isfile(mdp) else ""
                return self.send(200, sr)
            if path == "/api/analytics" or path.startswith("/api/analytics/"):
                return self.analytics_route(method, path[len("/api/analytics"):].lstrip("/"), qs)
            m = re.match(r"^/api/videos/([^/]+)(?:/(.*))?$", path)
            if not m:
                return self.send(404, {"error": "not found"})
            name, rest = m.group(1), m.group(2) or ""
            core.video_dir(name)
            if not os.path.isdir(core.video_dir(name)):
                return self.send(404, {"error": "no video %s" % name})
            return self.video_route(method, name, rest, qs)
        except ValueError as e:
            return self.send(400, {"error": str(e)})
        except KeyError as e:
            return self.send(404, {"error": "not found: %s" % e})

    def redirect(self, where):
        self.send_response(302); self.send_header("Location", where); self.send_header("Content-Length", "0"); self.end_headers()

    def analytics_route(self, method, op, qs):
        days = (qs.get("days") or ["28"])[0]
        days = 0 if days in ("0", "all") else max(1, min(3650, int(days)))
        if method == "GET":
            if op == "":
                return self.send(200, analytics.overview(days))
            m = re.match(r"^(video|series|campaign)/([a-z0-9._-]+)$", op)
            if m:
                return self.send(200, analytics.video(m.group(2), days) if m.group(1) == "video" else analytics.group(m.group(1), m.group(2), days))
            if op == "signin":
                host = self.headers.get("Host") or "127.0.0.1:%d" % self.server.server_address[1]
                if not re.match(r"^(127\.0\.0\.1|localhost):\d+$", host):
                    raise ValueError("sign in from the studio on this Mac")
                return self.redirect(analytics.signin_url("http://%s/api/analytics/oauth" % host.replace("localhost", "127.0.0.1")))
            if op == "oauth":
                err = (qs.get("error") or [""])[0]
                try:
                    if err:
                        raise ValueError("Google sign-in stopped: %s" % err)
                    analytics.finish_signin((qs.get("code") or [""])[0], (qs.get("state") or [""])[0])
                    analytics.pull_in_background()
                    return self.redirect("/#/a?signed-in=1")
                except ValueError as e:
                    return self.redirect("/#/a?error=" + quote(str(e)))
            raise KeyError(op)
        b = self.body()
        if op == "pull":
            analytics.pull_in_background(b.get("name") or None)
            return self.send(200, {"started": True})
        if op == "client":
            analytics.set_client(b.get("json", ""))
        elif op == "signout":
            analytics.sign_out()
        elif op == "campaign":
            c = analytics.save_campaign(b.get("title", ""), b.get("videos"), b.get("note"), b.get("slug") or None)
            return self.send(200, c)
        elif op == "campaign/delete":
            analytics.delete_campaign(b.get("slug", ""))
        elif op == "tags":
            analytics.tag_video(b.get("name", ""), b.get("campaigns") or [])
        elif op == "manual":
            analytics.set_manual(b.get("name", ""), b.get("impressions"), b.get("ctr"), b.get("note"))
        else:
            raise KeyError(op)
        return self.send(200, {"ok": True, "auth": analytics.auth_status()})

    def video_route(self, method, name, rest, qs):
        if rest == "" and method == "GET":
            return self.send(200, detail(name))
        if rest == "cost":
            return self.send(200, costs.set_final(name, self.body()) if method == "POST" else costs.summary(name))
        if rest == "doc":
            rel = (qs.get("path") or [""])[0]
            if rel not in all_docs():
                raise ValueError("not a document the studio edits: %s" % rel)
            p = core.inside(name, rel)
            if method == "GET":
                return self.send(200, {"path": rel, "text": open(p).read() if os.path.isfile(p) else "", "exists": os.path.isfile(p),
                                       "read_only": rel in READ_ONLY})
            if rel in READ_ONLY:
                raise ValueError("%s is generated; change it with a request" % rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").write(self.body().get("text", ""))
            core.mark_edited(name, rel)
            return self.send(200, {"saved": rel})
        if rest == "phase" and method == "POST":
            b = self.body(); v = core.load_video(name); pid = b.get("phase")
            core.phase(pid)
            now_in, at = core.current_phase(name, v), core.PHASE_IDS.index
            if b.get("approve") and at(pid) > at(now_in):
                raise ValueError("this video is in %s: that comes first" % core.phase(now_in)["title"])
            if "set" in b:
                core.phase(b["set"])
                if b["set"] in core.PIPELINE_PHASES and b["set"] != now_in:
                    raise ValueError(GATE_TEXT[b["set"]])
            pr = v.setdefault("phases", {}).setdefault(pid, {"done": []})
            if "step" in b:
                done = set(pr.get("done", []))
                (done.add if b.get("done") else done.discard)(b["step"])
                pr["done"] = sorted(done)
            if b.get("approve"):
                pr["approved"] = core.now()
                i = core.PHASE_IDS.index(pid)
                if i + 1 < len(core.PHASE_IDS) and i + 1 > at(now_in):
                    v["phase"] = core.PHASE_IDS[i + 1]
            if "set" in b and b["set"] not in core.PIPELINE_PHASES:
                v["phase"] = b["set"]
            core.save_video(name, v)
            return self.send(200, detail(name))
        if rest == "questions":
            if method == "GET":
                return self.send(200, {"questions": core.questions(name)})
            b = self.body()
            if b.get("ask"):
                return self.send(200, core.ask(name, b["ask"], b.get("options"), frm="dennis"))
            q = core.answer(name, b["id"], b.get("answer", ""))
            if not q.get("action"):
                sent = auto_answers(name)
                if sent:
                    q["sent_run"] = sent
            if q.get("action") == "split":
                prop = core.split_proposal(name)
                if prop and prop.get("status") == "proposed":
                    if b.get("answer") == "Make it a series":
                        q["result"] = core.apply_split(name)
                    elif b.get("answer") == "Keep one video":
                        prop["status"] = "declined"; core._write(core._split_path(name), prop)
            return self.send(200, q)
        m = re.match(r"^comments/(\w+)$", rest)
        if m:
            if method == "GET":
                return self.send(200, {"items": core.comments(name, m.group(1))})
            core.save_comments(name, m.group(1), self.body().get("items", []))
            return self.send(200, {"saved": len(core.comments(name, m.group(1)))})
        if rest == "delete" and method == "POST":
            if self.body().get("confirm") != name:
                raise ValueError("type the video's folder name to delete it")
            return self.send(200, {"trashed": core.delete_video(name)})
        if rest == "series" and method == "POST":
            return self.send(200, core.set_series(name, self.body().get("titles", [])))
        if rest == "materials" and method == "POST":
            fn = (qs.get("file") or [""])[0]
            n = int(self.headers.get("Content-Length") or 0)
            if not fn or not n:
                raise ValueError("send a file")
            saved = core.save_material(name, fn, self.rfile, n, (qs.get("note") or [""])[0])
            return self.send(200, {"saved": saved, "materials": core.materials(name)})
        if rest == "materials/link" and method == "POST":
            b = self.body()
            return self.send(200, {"materials": core.add_material_link(name, b.get("url", ""), b.get("label", ""), b.get("note", ""))})
        if rest == "materials/note" and method == "POST":
            b = self.body()
            return self.send(200, {"materials": core.set_material_note(name, b.get("note", ""), b.get("file"), b.get("url"))})
        if rest == "materials/remove" and method == "POST":
            b = self.body()
            return self.send(200, {"materials": core.remove_material(name, b.get("file"), b.get("url"))})
        if rest == "split" and method == "POST":
            b = self.body(); prop = core.split_proposal(name)
            if not prop:
                raise ValueError("no split proposal")
            if b.get("accept"):
                r = core.apply_split(name, b.get("parts"), b.get("series"))
                if prop.get("question"):
                    try:
                        core.answer(name, prop["question"], "Make it a series")
                    except KeyError:
                        pass
                return self.send(200, r)
            prop["status"] = "declined"; core._write(core._split_path(name), prop)
            if prop.get("question"):
                try:
                    core.answer(name, prop["question"], "Keep one video")
                except KeyError:
                    pass
            return self.send(200, prop)
        if rest == "frame" and method == "POST":
            b = self.body(); cid = re.sub(r"[^a-zA-Z0-9_-]", "", b.get("id", ""))
            if not cid:
                raise ValueError("a comment id")
            data = base64.b64decode(b.get("png", "").split(",")[-1])
            d = core.inside(name, "review/comments"); os.makedirs(d, exist_ok=True)
            open(os.path.join(d, cid + ".png"), "wb").write(data)
            return self.send(200, {"frame": "review/comments/%s.png" % cid})
        if rest == "action" and method == "POST":
            b = self.body()
            with _actions:
                argv, label = action(name, b.get("action", ""), b.get("args"))
                jid = core.start_job(name, "action", argv, label=label, where=step_of(b))
            return self.send(200, {"job": jid})
        if rest == "heygen" and method == "GET":
            heygen_allowed(name)
            return self.send(200, heygen(name, "list", *(["--refresh"] if (qs.get("refresh") or [""])[0] == "1" else []), timeout=180))
        if rest == "heygen/lines" and method == "GET":
            return self.send(200, heygen_lines(name))
        m = re.match(r"^heygen/(use|say|drop)$", rest)
        if m and method == "POST":
            return self.send(200, heygen_op(name, m.group(1), self.body()))
        if rest == "request" and method == "POST":
            b = self.body(); ph = core.phase(b.get("phase", ""))
            form = next((f for f in ph.get("forms", []) if f["id"] == b.get("form")), None)
            if not form:
                raise ValueError("no such form")
            fields = {k: str(v) for k, v in (b.get("fields") or {}).items()}
            return self.send(200, {"job": form_job(name, ph, form, fields, step_of(b))})
        if rest == "first" and method == "POST":
            b = self.body()
            return self.send(200, start_first(name, b.get("phase", ""), b.get("step", ""), bool(b.get("auto"))))
        if rest == "scenes" or rest.startswith("scenes/"):
            return self.send(200, self.scenes_route(method, name, rest[len("scenes"):].lstrip("/"), qs))
        if rest == "fix" and method == "POST":
            b = self.body()
            return self.send(200, start_fix(name, b.get("phase", ""), b.get("step", ""), b.get("note", "")))
        if rest == "restore" and method == "POST":
            return self.send(200, {"restored": restore(name, str(self.body().get("job", "")))})
        if rest == "notes" and method == "POST":
            b = self.body(); review = b.get("review", "B")
            items = core.comments(name, review)
            if not items:
                raise ValueError("no comments to send")
            lines = []
            for i, c in enumerate(items, 1):
                bits = ["%d. at %.2f s" % (i, float(c.get("t", 0)))]
                if c.get("box"):
                    bits.append("box %s" % ",".join(str(int(x)) for x in c["box"]))
                if c.get("still"):
                    bits.append("still %s" % c["still"])
                if c.get("frame"):
                    bits.append("frame %s" % c["frame"])
                lines.append("%s: %s" % ("; ".join(bits), c.get("text", "")))
            rv = reviews(name).get(review, {})
            prompt = fill(open(os.path.join(HERE, "prompts", "notes.md")).read(),
                          {"name": name, "review": review, "review_title": {"A": "Checkpoint A (the cut)", "B": "Checkpoint B (the storyboard)", "package": "the YouTube package"}[review],
                           "notes": "\n".join(lines), "doc": rv.get("doc", "")})
            for c in items:
                c["sent"] = core.now()
            core.save_comments(name, review, items)
            return self.send(200, {"job": core.start_job(name, "notes", claude_argv(prompt), label="notes for %s" % review, where=step_of(b))})
        if rest == "answers" and method == "POST":
            b = self.body()
            return self.send(200, send_answers(name, set(b["ids"]) if b.get("ids") else None, step_of(b) or None))
        if rest == "chat":
            if method == "GET":
                return self.send(200, {"messages": chat_messages(name)})
            b = self.body(); text = b.get("text", "").strip()
            if not text:
                raise ValueError("an empty message")
            v = core.load_video(name)
            first = not v.get("chat_session")
            if first:
                v["chat_session"] = str(uuid.uuid4()); core.save_video(name, v)
            sid = v["chat_session"]
            ph = core.phase(core.current_phase(name, v))
            system = fill(open(os.path.join(HERE, "prompts", "chat.md")).read(), {"name": name, "phase_title": ph["title"], "profile": v.get("profile") or "hubspot",
                          "target": "%g" % core.profile_length(v.get("profile"))[0], "max": "%g" % core.profile_length(v.get("profile"))[1]})
            system += step_context(name, step_of(b))
            argv = claude_argv(text, (["--session-id", sid] if first else ["--resume", sid]) + ["--append-system-prompt", system], needs=False)
            jid = core.start_job(name, "chat", argv, label="chat")
            msgs = core._read(chat_path(name), []) or []
            msgs += [{"role": "dennis", "text": text, "at": core.now()}, {"role": "claude", "text": "", "job": jid, "at": core.now()}]
            core._write(chat_path(name), msgs)
            return self.send(200, {"job": jid})
        m = re.match(r"^jobs/([0-9a-f-]+)$", rest)
        if m and method == "GET":
            j = core.job(name, m.group(1))
            if j.get("kind") in ("request", "notes", "answers", "chat") and not j["running"]:
                j["reply"], j["cost"] = claude_result(j["log"])
            if j.get("kind") == "action" and "heygen" in (j.get("argv") or []) and not j["running"]:
                j["heygen"] = last_json(j["log"])
            return self.send(200, j)
        return self.send(404, {"error": "not found"})

    def scenes_route(self, method, name, op, qs):
        if method == "GET" and op == "":
            return scenes.load(name)
        if method != "POST":
            raise ValueError("not a scenes call")
        if op in ("file", "demo"):
            fn = (qs.get("file") or [""])[0]; n = int(self.headers.get("Content-Length") or 0)
            if not fn or not n:
                raise ValueError("send a file")
            key = (qs.get("scene") or [""])[0]
            if op == "file":
                scenes._scene(name, key)
            rel = scenes.save_upload(name, fn, self.rfile, n)
            if op == "demo":
                scenes.set_demo(name, rel)
            else:
                scenes.attach(name, key, rel, (qs.get("note") or [""])[0])
            return scenes.load(name)
        b = self.body()
        if op == "":
            scenes.set_who(name, b.get("key", ""), b.get("who", ""))
            if b.get("who") in ("avatar", "voice") and needs_voiceover(name):
                voiceover_soon(name)
        elif op == "screen":
            scenes.set_screen(name, b.get("key", ""), b.get("screen", ""))
        elif op == "wait":
            scenes.set_wait(name, b.get("key", ""), b.get("until", ""), b.get("why", ""))
        elif op == "record":
            return {"job": start_recording(name, b.get("key") or "")}
        elif op == "attach":
            scenes.attach(name, b.get("scene", ""), b.get("file", ""), b.get("note"))
        elif op == "says":
            scenes.set_says(name, b.get("scene", ""), b.get("says", ""))
        elif op == "file-note":
            scenes.set_file_note(name, b.get("scene", ""), b.get("file", ""), b.get("note", ""))
        elif op == "file-remove":
            scenes.remove_file(name, b.get("scene", ""), b.get("file", ""))
        elif op == "demo-use":
            scenes.set_demo(name, b.get("file", ""))
        elif op == "demo-note":
            scenes.set_demo_note(name, b.get("note", ""))
        elif op == "demo-remove":
            scenes.set_demo(name, None)
        elif op == "mode":
            scenes.set_mode(name, b.get("mode", ""))
        elif op == "approve":
            scenes.approve(name, bool(b.get("yes", True)))
        else:
            raise ValueError("not a scenes call: %s" % op)
        return scenes.load(name)

    def static(self, rel):
        p = os.path.realpath(os.path.join(WEB, rel))
        if not p.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(p):
            return self.send(404, {"error": "not found"})
        return self.send(200, open(p, "rb").read(), mimetypes.guess_type(p)[0] or "application/octet-stream")

    def media(self, rest):
        name, _, rel = rest.partition("/")
        p = core.inside(name, rel)
        if not os.path.isfile(p):
            return self.send(404, {"error": "not found"})
        size = os.path.getsize(p); ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        start, end = 0, size - 1
        if rng and (rng.group(1) or rng.group(2)):
            if rng.group(1):
                start = int(rng.group(1)); end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = max(0, size - int(rng.group(2)))
            end = min(end, size - 1)
            self.send_response(206); self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype); self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1)); self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(start); left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")


def make_server(port):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=int(os.environ.get("STUDIO_PORT", "4040")))
    a = ap.parse_args()
    s = make_server(a.port)
    threading.Thread(target=analytics.autopull_loop, daemon=True).start()     # YouTube and Bitly numbers, once a day
    print("studio on http://127.0.0.1:%d (videos: %s)" % (a.port, core.videos_dir()), flush=True)
    s.serve_forever()
