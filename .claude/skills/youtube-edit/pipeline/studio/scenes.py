#!/usr/bin/env python3
"""scenes.py: a video's scene board, one scene per read-aloud group and demo beat in SCRIPT.md.

Each scene keeps who says it (me, avatar, voice), what it needs on screen, its files (each with Dennis's note and an
optional from/to in seconds), its match in the full demo video, and storyboard frames. State: videos/NAME/scenes.json.

  python3 scenes.py show NAME
  python3 scenes.py set NAME KEY [--who me|avatar|voice] [--screen me|claude] [--need TEXT] [--says TEXT] [--force]
  python3 scenes.py attach NAME KEY FILE [--note TEXT] [--from S] [--to S] [--by claude]
  python3 scenes.py to-record NAME               # the scenes whose screens Claude records and that have no take of Claude's yet
  python3 scenes.py wait NAME KEY [--until YYYY-MM-DD] [--why TEXT]   # hold a scene out of Record with Claude until then (both empty clears)
  python3 scenes.py match NAME KEY FILE --from S --to S [--why TEXT]
  python3 scenes.py placeholder NAME KEY "what's missing"
  python3 scenes.py frames NAME
  python3 scenes.py direct NAME KEY [--motion TEXT] [--gestures less|default]   # this scene's own HeyGen direction ("" clears)
  python3 scenes.py heygen-quote NAME            # a free HeyGen draft line, with its quote, for each avatar or voice scene
  python3 scenes.py heygen-listen NAME           # a free voice-only take of each quoted line, then the preview with them
  python3 scenes.py heygen-make NAME --confirm C # makes them (C: the total credits Dennis said yes to), then the preview
  python3 scenes.py preview NAME                 # review/scenes-preview.mp4, every scene in order
"""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, textwrap, threading, time, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

WHO = ("me", "avatar", "voice")
SCREEN = ("me", "claude")       # who records a scene's screens: Dennis, or Claude with the demo recorder (pipeline/demo/demo.mjs)
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
VIDEOS = (".mp4", ".mov", ".m4v", ".webm", ".mkv")
_lock = threading.RLock()
FONTS = ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


PIPE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PW, PH, FPS = 1280, 720, 30
FIT = "scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=0x0A3A3C,fps=%d,format=yuv420p,setsar=1" % (PW, PH, PW, PH, FPS)


def _path(name):
    return os.path.join(core.video_dir(name), "scenes.json")


def parse_script(text):
    scenes, section, counts, buf, in_copy = [], "", {}, [], False

    def add(kind, body):
        base = core.slug(section) or "intro"
        counts[(base, kind)] = counts.get((base, kind), 0) + 1
        scenes.append({"key": "%s-%s-%d" % (base, kind, counts[(base, kind)]), "section": section or "Intro", "kind": kind, "text": body})

    def flush():
        if buf:
            add("read", " ".join(buf)); buf.clear()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("```"):
            flush(); in_copy = not in_copy; continue
        if in_copy:
            continue
        if raw.startswith("## "):
            flush(); section = raw[3:].strip(); continue
        if line.startswith(">"):
            if line[1:].strip():
                buf.append(line[1:].strip())
            continue
        m = re.match(r"^(?:→|->)\s*demo:\s*(.*)$", line, re.I)
        if m:
            flush(); add("demo", m.group(1).strip())
        elif line:
            flush()
    flush()
    return scenes


def _state(name):
    return core._read(_path(name), None) or {}


def _save(name, st, keep_approval=False):
    if not keep_approval:
        st["approved"] = ""
    core._write(_path(name), st)


def _script(name):
    p = os.path.join(core.video_dir(name), "SCRIPT.md")
    return open(p, errors="replace").read() if os.path.isfile(p) else ""


def _sig(scenes):
    return hashlib.sha1(json.dumps([(s["key"], s["text"]) for s in scenes]).encode()).hexdigest()[:12]


def load(name):
    st, scenes = _state(name), parse_script(_script(name))
    saved, default = st.get("scenes", {}), st.get("who") if st.get("who") in WHO else "me"
    screen = st.get("screen") if st.get("screen") in SCREEN else "me"
    out = []
    for i, s in enumerate(scenes, 1):
        x = saved.get(s["key"], {})
        files = x.get("files", [])
        out.append(dict(s, n=i, who=x.get("who") if x.get("who") in WHO else default, need=x.get("need", ""), says=s["text"] if s["kind"] == "read" else x.get("says", ""),
                        screen=x.get("screen") if x.get("screen") in SCREEN else screen, recorded=sum(1 for f in files if f.get("by") == "claude"),
                        files=files, match=x.get("match"), frames=x.get("frames", []), wait=_waiting(x.get("wait"))))
    approved = st.get("approved", "") if st.get("approved_sig") == _sig(scenes) else ""
    return {"who": default, "screen": screen, "mode": st.get("mode", "files"), "demo": st.get("demo"), "scenes": out, "approved": approved,
            "stale": bool(st.get("approved")) and not approved}


def _waiting(w):
    """A scene that can't be recorded yet (a scheduled run that hasn't happened): {until, why}, or None once its day comes."""
    if not isinstance(w, dict) or not (w.get("until") or w.get("why")):
        return None
    if w.get("until") and w["until"] <= time.strftime("%Y-%m-%d"):
        return None
    return {"until": w.get("until", ""), "why": w.get("why", "")}


def set_wait(name, key, until="", why=""):
    """Hold a scene out of "Record with Claude" until a day (YYYY-MM-DD), or with a reason only; both empty clears it."""
    until, why = str(until or "").strip(), " ".join(str(why or "").split())[:200]
    if until and not re.match(r"^\d{4}-\d{2}-\d{2}$", until):
        raise ValueError("until: a date like 2026-12-21")
    with _lock:
        st = _state(name); x = st.setdefault("scenes", {}).setdefault(_scene(name, key), {})
        if until or why:
            x["wait"] = {"until": until, "why": why}
        else:
            x.pop("wait", None)
        _save(name, st, keep_approval=True)


def has_screens(s):
    """A scene that shows screens: every demo beat, and a read his voice says over the screen (not him or his avatar on camera)."""
    return s["kind"] == "demo" or s["who"] == "voice"


def to_record(name):
    """The scenes Claude records the screens for, still without a take of Claude's."""
    return [s for s in load(name)["scenes"] if s["screen"] == "claude" and has_screens(s) and not s["recorded"] and not s["wait"]]


def route(name):
    st = _state(name)
    if not st:
        return "record"
    if st.get("demo") or (st.get("who") in ("avatar", "voice")):
        return "scenes"
    return "scenes" if any(x.get("who") in ("avatar", "voice") or x.get("files") for x in st.get("scenes", {}).values()) else "record"


def cut_route(name):
    raw = os.path.join(core.video_dir(name), "raw")
    if os.path.isdir(raw) and any(f.lower().endswith(VIDEOS) for f in os.listdir(raw)):
        return "record"
    return route(name)


def _nums(ns):
    ns = [str(n) for n in ns]
    return ("Scene " + ns[0]) if len(ns) == 1 else "Scenes " + ", ".join(ns[:-1]) + " and " + ns[-1]


def cut_ready(name, ms=None):
    b, ms = load(name), ms or make_state(name)
    rows, blockers, warnings = ms["rows"], [], []
    one = lambda ns, a, b_: a if len(ns) == 1 else b_
    if not b["scenes"]:
        blockers.append("no scenes yet: they come from the read-aloud lines and demo beats in SCRIPT.md")
    mine = [s["n"] for s in b["scenes"] if s["who"] == "me"]
    if mine:
        blockers.append("%s %s set to you (Me), and a scenes cut has your avatar say every line: set %s to Avatar on Plan the scenes"
                        % (_nums(mine), one(mine, "is", "are"), one(mine, "it", "them")))
    voice = [r["n"] for r in rows if r["who"] == "voice" and r["says"]]
    if voice:
        blockers.append("%s %s set to Voice, and the scenes cut builds on your avatar's picture: set %s to Avatar on Plan the scenes"
                        % (_nums(voice), one(voice, "is", "are"), one(voice, "it", "them")))
    making = [r["n"] for r in rows if r["status"] == "making"]
    if making:
        blockers.append("%s %s being made at HeyGen: wait for %s" % (_nums(making), one(making, "is", "are"), one(making, "it", "them")))
    quote = [r["n"] for r in rows if r["says"] and (not r["line"] or r["stale"]) and r["n"] not in making]
    if quote:
        blockers.append("%s need%s a quote (free), then making: Make it" % (_nums(quote), one(quote, "s", "")))
    todo = [r for r in rows if r["line"] and not r["stale"] and r["status"] in ("draft", "failed")]
    if todo:
        blockers.append("%s %s still to make, about %s credits: Make it" % (_nums([r["n"] for r in todo]), one(todo, "is", "are"),
                                                                          credits_text(sum((r["quote"] or {}).get("credits") or 0 for r in todo))))
    if ms["silent"]:
        warnings.append("%s %s nothing to say, so the cut leaves %s out" % (_nums(ms["silent"]), one(ms["silent"], "has", "have"), one(ms["silent"], "it", "them")))
    said = [s for s in b["scenes"] if s["kind"] == "demo" and s["who"] != "me" and (s.get("says") or "").strip() and not s.get("match")]
    cards = [s["n"] for s in said if s["files"] and all(f["file"].startswith("scenes/placeholders/") for f in s["files"])]
    bare = [s["n"] for s in said if not s["files"]]
    if cards:
        warnings.append("%s %s only a placeholder card, which the cut shows as it is" % (_nums(cards), one(cards, "has", "have")))
    if bare:
        warnings.append("%s %s no footage, so the cut shows your avatar there" % (_nums(bare), one(bare, "has", "have")))
    lines = [r for r in rows if r["says"]]
    return {"ready": not blockers, "blockers": blockers, "warnings": warnings,
            "summary": "%d of %d line%s made" % (sum(1 for r in lines if r["status"] in ("made", "placed") and not r["stale"]), len(lines), "" if len(lines) == 1 else "s")}


def _scene(name, key):
    keys = [s["key"] for s in parse_script(_script(name))]
    if key not in keys:
        raise KeyError("no scene %s" % key)
    return key


def _rel(name, rel):
    rel = str(rel or "").strip().lstrip("/")
    p = core.inside(name, rel)
    if not os.path.isfile(p):
        raise ValueError("no such file in the video: %s" % rel)
    return os.path.relpath(p, os.path.realpath(core.video_dir(name)))


def _secs(x):
    if x in (None, ""):
        return None
    v = float(x)
    if v < 0:
        raise ValueError("a time can't be negative")
    return round(v, 2)


def set_who(name, key, who):
    if who not in WHO:
        raise ValueError("who: me, avatar or voice")
    with _lock:
        st = _state(name)
        if key in (None, "", "*"):
            st["who"] = who
            for x in st.get("scenes", {}).values():
                x.pop("who", None)
        else:
            st.setdefault("scenes", {}).setdefault(_scene(name, key), {})["who"] = who
        _save(name, st)


def set_screen(name, key, screen):
    """Who records a scene's screens (key "*" sets it for every scene, like who says them)."""
    if screen not in SCREEN:
        raise ValueError("screen: me or claude")
    with _lock:
        st = _state(name)
        if key in (None, "", "*"):
            st["screen"] = screen
            for x in st.get("scenes", {}).values():
                x.pop("screen", None)
        else:
            st.setdefault("scenes", {}).setdefault(_scene(name, key), {})["screen"] = screen
        _save(name, st, keep_approval=True)


def set_need(name, key, need, force=False):
    with _lock:
        st = _state(name); x = st.setdefault("scenes", {}).setdefault(_scene(name, key), {})
        if force or not x.get("need"):
            x["need"] = str(need).strip()
            _save(name, st)
            return True
    return False


def set_says(name, key, text, force=True):
    with _lock:
        st = _state(name); x = st.setdefault("scenes", {}).setdefault(_scene(name, key), {})
        if force or not x.get("says"):
            x["says"] = str(text).strip()
            _save(name, st)
            return True
    return False


def attach(name, key, rel, note=None, frm=None, to=None, by=None):
    rel = _rel(name, rel)
    if by not in (None, "", "claude"):
        raise ValueError("by: claude, or leave it out")
    with _lock:
        st = _state(name); x = st.setdefault("scenes", {}).setdefault(_scene(name, key), {})
        files = x.setdefault("files", [])
        if not rel.startswith("scenes/placeholders/"):      # real footage takes the place of the scene's placeholder card
            files[:] = [f for f in files if not f["file"].startswith("scenes/placeholders/")]
        f = next((f for f in files if f["file"] == rel), None)
        if f is None:
            f = {"file": rel, "note": ""}; files.append(f)
        if note is not None:
            f["note"] = str(note).strip()
        if by:
            f["by"] = by
        for k, val in (("from", frm), ("to", to)):
            if val not in (None, ""):
                f[k] = _secs(val)
        _save(name, st)
    return rel


def save_upload(name, filename, stream, length):
    if length > core.MAX_UPLOAD:
        raise ValueError("files over 2 GB go in the folder by hand (Finder)")
    fn = core._safe_filename(filename)
    d = os.path.join(core.video_dir(name), "scenes", "files"); os.makedirs(d, exist_ok=True)
    base, ext = os.path.splitext(fn); k = 2
    while os.path.exists(os.path.join(d, fn)):
        fn = "%s (%d)%s" % (base, k, ext); k += 1
    tmp = os.path.join(d, ".upload-" + uuid.uuid4().hex)
    try:
        with open(tmp, "wb") as f:
            left = length
            while left > 0:
                chunk = stream.read(min(1 << 20, left))
                if not chunk:
                    raise ValueError("the upload stopped part way")
                f.write(chunk); left -= len(chunk)
        os.replace(tmp, os.path.join(d, fn))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return "scenes/files/" + fn


def _in_use(st, rel):
    return (st.get("demo") or {}).get("file") == rel or any(rel in [f["file"] for f in x.get("files", [])] for x in st.get("scenes", {}).values())


def remove_file(name, key, rel):
    with _lock:
        st = _state(name); x = st.setdefault("scenes", {}).setdefault(_scene(name, key), {})
        x["files"] = [f for f in x.get("files", []) if f["file"] != rel]
        _save(name, st)
        if rel.startswith("scenes/files/") and not _in_use(st, rel):
            p = core.inside(name, rel)
            if os.path.isfile(p):
                os.remove(p)


def set_demo(name, rel, note=None):
    with _lock:
        st = _state(name)
        if rel is None:
            old = (st.get("demo") or {}).get("file", "")
            st["demo"] = None
            _save(name, st)
            if old.startswith("scenes/files/") and not _in_use(st, old) and os.path.isfile(core.inside(name, old)):
                os.remove(core.inside(name, old))
            return None
        rel = _rel(name, rel)
        st["demo"] = {"file": rel, "note": (st.get("demo") or {}).get("note", "") if note is None else str(note).strip()}
        st["mode"] = "demo"
        _save(name, st)
    return rel


def set_demo_note(name, note):
    with _lock:
        st = _state(name)
        if not st.get("demo"):
            raise ValueError("no full demo video yet")
        st["demo"]["note"] = str(note).strip()
        _save(name, st)


def set_mode(name, mode):
    if mode not in ("files", "demo"):
        raise ValueError("mode: files or demo")
    with _lock:
        st = _state(name); st["mode"] = mode
        _save(name, st, keep_approval=True)


def set_file_note(name, key, rel, note):
    with _lock:
        st = _state(name); x = st.setdefault("scenes", {}).setdefault(_scene(name, key), {})
        f = next((f for f in x.get("files", []) if f["file"] == rel), None)
        if f is None:
            raise KeyError(rel)
        f["note"] = str(note).strip()
        _save(name, st)


def match(name, key, rel, frm, to, why=""):
    rel, a, b = _rel(name, rel), _secs(frm), _secs(to)
    if a is None or b is None or b <= a:
        raise ValueError("from must come before to (seconds)")
    with _lock:
        st = _state(name)
        st.setdefault("scenes", {}).setdefault(_scene(name, key), {})["match"] = {"file": rel, "from": a, "to": b, "why": str(why).strip()}
        _save(name, st)


def approve(name, yes=True):
    with _lock:
        st = _state(name)
        st["approved"] = core.now() if yes else ""
        st["approved_sig"] = _sig(parse_script(_script(name))) if yes else ""
        _save(name, st, keep_approval=True)


def _draw_card(out, top, body, w=1920, h=1080):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    font = next((f for f in FONTS if os.path.isfile(f)), None)
    k = w / 1920.0
    with tempfile.TemporaryDirectory() as tmp:
        tf, lf = os.path.join(tmp, "t.txt"), os.path.join(tmp, "l.txt")
        open(tf, "w").write(textwrap.fill(body, 34)); open(lf, "w").write(top)
        ff = ("fontfile='%s':" % font.replace("'", "")) if font else ""
        vf = ("drawtext=%stextfile='%s':fontsize=%d:fontcolor=0xFFB27A:x=(w-text_w)/2:y=h/2-text_h-%d,"
              "drawtext=%stextfile='%s':fontsize=%d:fontcolor=white:line_spacing=%d:x=(w-text_w)/2:y=(h-text_h)/2+%d") % (
              ff, lf, 40 * k, 90 * k, ff, tf, 72 * k, 22 * k, 40 * k)
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0A3A3C:s=%dx%d" % (w, h), "-frames:v", "1", "-vf", vf, out],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    if r.returncode or not os.path.isfile(out):
        raise ValueError("ffmpeg couldn't draw the card: %s" % (r.stderr or "").strip()[-300:])


def placeholder(name, key, title, note=None):
    key, title = _scene(name, key), " ".join(str(title).split())
    if not title:
        raise ValueError("say what's missing")
    rel = "scenes/placeholders/%s-%s.png" % (key, core.slug(title)[:50] or "missing")
    _draw_card(os.path.join(core.video_dir(name), rel), "PLACEHOLDER: TO RECORD OR FIND", title)
    attach(name, key, rel, note if note is not None else "Placeholder: %s" % title)
    return rel


def _yt(*args, timeout=1800):
    yt = os.environ.get("STUDIO_YT")
    argv = ([yt] if yt else ["bash", os.path.join(PIPE, "yt")]) + [str(x) for x in args]
    r = subprocess.run(argv, capture_output=True, text=True, cwd=core.ROOT, stdin=subprocess.DEVNULL, timeout=timeout)
    j = None
    for chunk in [r.stdout] + [l for l in reversed(r.stdout.splitlines()) if l.strip().startswith("{")]:
        try:
            x = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(x, dict):
            j = x; break
    if r.returncode or not j or j.get("ok") is False:
        raise ValueError((j or {}).get("error") or (r.stderr or r.stdout).strip()[-300:] or "yt %s failed" % args[0])
    return j


def heygen_lines(name):
    data = core._read(os.path.join(core.video_dir(name), "heygen", "lines.json"), {}) or {}
    return {l["id"]: l for l in data.get("lines", []) if isinstance(l, dict) and l.get("id")}


def _pick(name):
    return (core._read(os.path.join(core.video_dir(name), "heygen", "lines.json"), {}) or {}).get("choice") or {}


def _off_pick(l, who, pick):
    if who == "avatar":
        if any(pick.get(k) and l.get(k) != pick[k] for k in ("avatar", "engine")) or (l.get("motion") or "") != (pick.get("motion") or ""):
            return True
        if l.get("engine") == "turbo" and (l.get("gestures") or "") != (pick.get("gestures") or ""):
            return True
        return l.get("engine") == "avatar_v" and ((l.get("reference") or "") != (pick.get("reference") or "")
                                                 or bool(l.get("blink")) != bool(pick.get("blink")))
    return bool(pick.get("voice")) and l.get("voice") != pick["voice"]


def _words_of(text):
    return " ".join((text or "").split())


def _spoken(name, key, text):
    """What a scene's made line says in the cut: a beat in scenes-cut.json with its own "line" says its sentences instead."""
    spec = ((core._read(os.path.join(core.video_dir(name), "scenes-cut.json"), {}) or {}).get("scenes") or {}).get(key) or {}
    subs = {b["s"][0]: (b["s"][1], b["line"]) for b in spec.get("beats", []) if b.get("line") and len(b.get("s") or []) == 2}
    if not subs:
        return text
    toks, sents, i = (text or "").split(), [], 0
    for k, t in enumerate(toks):
        if re.search(r"[.?!][\"'”’)\]]*$", t):
            sents.append(toks[i:k + 1]); i = k + 1
    if i < len(toks):
        sents.append(toks[i:])
    lines, out, k = heygen_lines(name), [], 1
    while k <= len(sents):
        if k in subs:
            last, lid = subs[k]
            out.append((lines.get(lid) or {}).get("text", "")); k = max(k, last) + 1
        else:
            out.append(" ".join(sents[k - 1])); k += 1
    return " ".join(out)


def _same_words(made, says):
    """The made line says what the scene says; a reworded [bracketed note] doesn't count (the cut drops those words)."""
    if _words_of(made) == _words_of(says):
        return True
    strip = lambda x: _words_of(re.sub(r"\[[^\]]*\]", " ", x or ""))
    return "[" in (made or "") and strip(made) == strip(says)


def _listen_of(name, l):
    """The free voice take of a line, when it still says the line's words: {file, duration}, else None."""
    li = (l or {}).get("listen") or {}
    if not li.get("file") or li.get("text") != l.get("text") or not os.path.isfile(os.path.join(core.video_dir(name), li["file"])):
        return None
    return {"file": li["file"], "duration": li.get("duration")}


def heygen_listen(name):
    """A free voice take of every quoted line that isn't made yet, then the preview with them under the footage."""
    n, failed = 0, []
    for r in make_state(name)["rows"]:
        if r["line"] and not r["stale"] and r["status"] in ("draft", "failed") and not r["listen"]:
            try:
                _yt("heygen", "listen", name, r["line"], "--json", timeout=600); n += 1
                print("scene %d: free voice take" % r["n"], flush=True)
            except ValueError as e:
                failed.append("scene %d: %s" % (r["n"], e)); print("scene %d: %s" % (r["n"], e), flush=True)
    preview(name)
    if failed:
        raise ValueError("%d free voice take%s failed: %s" % (len(failed), "" if len(failed) == 1 else "s", "; ".join(failed)))
    return n


def make_state(name):
    b, lines, st, pick = load(name), heygen_lines(name), _state(name), _pick(name)
    rows = []
    for s in b["scenes"]:
        if s["who"] not in ("avatar", "voice"):
            continue
        hg = (st.get("scenes", {}).get(s["key"]) or {}).get("heygen") or {}
        l = lines.get(hg.get("line")) or {}
        says = (s.get("says") or "").strip()
        p = dict(pick, **{k: hg[k] for k in SCENE_HEYGEN if k in hg})     # a scene's own motion or gestures (a calmer open)
        rows.append({"key": s["key"], "n": s["n"], "section": s["section"], "kind": s["kind"], "who": s["who"], "says": says,
                     "words": len(says.split()), "line": l.get("id", ""), "status": l.get("status", ""), "quote": l.get("quote"),
                     "file": l.get("file"), "duration": l.get("duration"), "error": l.get("error"),
                     "listen": _listen_of(name, l),
                     "own": {k: hg[k] for k in SCENE_HEYGEN if k in hg},
                     "stale": bool(l) and (not _same_words(_spoken(name, s["key"], l.get("text", "")), says)
                                           or l.get("mode") != s["who"] or _off_pick(l, s["who"], p))})
    todo = [r for r in rows if r["line"] and not r["stale"] and r["status"] in ("draft", "failed")]
    pv = os.path.join(core.video_dir(name), "review", "scenes-preview.mp4")
    return {"rows": rows, "to_make": len(todo), "credits": round(sum((r["quote"] or {}).get("credits") or 0 for r in todo), 1),
            "unquoted": sum(1 for r in rows if r["says"] and (not r["line"] or r["stale"])),
            "made": sum(1 for r in rows if r["status"] in ("made", "placed") and not r["stale"]),
            "silent": [r["n"] for r in rows if not r["says"]],
            "preview": "review/scenes-preview.mp4" if os.path.isfile(pv) else "", "preview_at": os.path.getmtime(pv) if os.path.isfile(pv) else 0,
            "poster": "review/scenes-preview.jpg" if os.path.isfile(pv[:-4] + ".jpg") else ""}


SCENE_HEYGEN = ("motion", "gestures")      # a scene's own HeyGen direction, over the video's pick


def _link(name, key, lid):
    with _lock:
        st = _state(name)
        hg = st.setdefault("scenes", {}).setdefault(key, {}).get("heygen") or {}
        st["scenes"][key]["heygen"] = dict({k: hg[k] for k in SCENE_HEYGEN if k in hg}, line=lid)
        _save(name, st, keep_approval=True)


def set_scene_heygen(name, key, motion=None, gestures=None):
    """A scene's own motion prompt or gestures ("less") for its next HeyGen line; "" clears one."""
    with _lock:
        st = _state(name)
        hg = st.setdefault("scenes", {}).setdefault(_scene(name, key), {}).setdefault("heygen", {})
        for k, v in (("motion", motion), ("gestures", gestures)):
            if v is None:
                continue
            if v in ("", "default"):
                hg.pop(k, None)
            elif k == "gestures" and v != "less":
                raise ValueError("gestures: less or default")
            else:
                hg[k] = " ".join(str(v).split())[:400] if k == "motion" else str(v)
        _save(name, st, keep_approval=True)


def heygen_quote(name):
    n = 0
    for r in make_state(name)["rows"]:
        if not r["says"] or (r["line"] and not r["stale"]):
            continue
        if r["line"] and r["status"] in ("draft", "failed"):
            try:
                _yt("heygen", "drop", name, r["line"], "--json", timeout=120)
            except ValueError:
                pass
        own = r.get("own") or {}
        extra = (["--motion", own["motion"]] if own.get("motion") else []) + (["--gestures", own["gestures"]] if own.get("gestures") else [])
        line = _yt("heygen", "say", name, r["says"], "--mode", r["who"], *extra, "--json", timeout=300)["line"]
        _link(name, r["key"], line["id"]); n += 1
        q = line.get("quote") or {}
        print("scene %d: %s, about %s s, %s" % (r["n"], line["id"], q.get("seconds"), "free" if q.get("free") else "about %s credits" % q.get("credits")), flush=True)
    return n


def credits_text(x):
    return "%g" % round(float(x or 0), 1)


def heygen_make(name, confirm):
    ms = make_state(name)
    if str(confirm) != credits_text(ms["credits"]):
        raise ValueError("the quote is now about %s credits: look at it again before making" % credits_text(ms["credits"]))
    failed = []
    for r in ms["rows"]:
        if r["line"] and not r["stale"] and r["status"] in ("draft", "failed"):
            print("making scene %d (%s)" % (r["n"], r["line"]), flush=True)
            try:
                _yt("heygen", "make", name, r["line"], "--yes", "--json", timeout=3600)
            except ValueError as e:
                failed.append("scene %d: %s" % (r["n"], e)); print("  failed: %s" % e, flush=True)
    if failed:
        raise ValueError("%d scene%s failed: %s" % (len(failed), "" if len(failed) == 1 else "s", "; ".join(failed)))
    return ms["to_make"]


def _ff(args, timeout=900):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout)
    if r.returncode:
        raise ValueError("ffmpeg: %s" % r.stderr.strip()[-400:])


def _probe(p, what):
    args = ["-show_entries", "format=duration"] if what == "duration" else ["-select_streams", "a", "-show_entries", "stream=index"]
    r = subprocess.run(["ffprobe", "-v", "error"] + args + ["-of", "csv=p=0", p], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if what == "audio":
        return bool(r.stdout.strip())
    try:
        return float(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return 0.0


def _footage(w, s):
    m = s.get("match")
    if m and os.path.isfile(os.path.join(w, m["file"])):
        return ("video", os.path.join(w, m["file"]), m["from"], m["to"] - m["from"])
    for f in s.get("files", []):
        p = os.path.join(w, f["file"])
        if not os.path.isfile(p):
            continue
        if f["file"].lower().endswith(IMAGES):
            return ("image", p)
        if f["file"].lower().endswith(VIDEOS):
            a = f.get("from") or 0.0
            return ("video", p, a, (f["to"] - a) if f.get("to") else max(0.5, _probe(p, "duration") - a))
    return None


def _reel(clips, out, fit=None):
    """The clips attached to a scene, one after the other in the order they were added: they win over Claude's match.
    Each keeps its from/to; when they run longer than the scene's line (fit), the reel plays faster so all of them show."""
    ins, fc, total = [], [], 0.0
    for i, (p, a, b) in enumerate(clips):
        a = a or 0.0
        d = (b - a) if b else max(0.1, (_probe(p, "duration") or 0.0) - a)
        ins += ["-ss", "%.3f" % a, "-t", "%.3f" % d, "-i", p]; total += d
        fc.append("[%d:v]%s[v%d]" % (i, FIT, i))
    speed = total / fit if fit and total > fit * 1.05 else 1.0
    fc.append("".join("[v%d]" % i for i in range(len(clips))) + "concat=n=%d:v=1:a=0%s[v]" % (
        len(clips), ",setpts=PTS/%.4f,fps=%d" % (speed, FPS) if speed > 1 else ""))
    _ff(ins + ["-filter_complex", ";".join(fc), "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", out])
    return ("video", out, 0.0, _probe(out, "duration"), speed)


def _part(out, dur, vis, audio=None, own_audio=False, pip=None, label=None):
    ins, fc, n = [], [], 0
    if vis[0] == "video":
        ins += ["-ss", "%.3f" % vis[2], "-t", "%.3f" % min(vis[3], dur), "-i", vis[1]]
        fc.append("[0:v]%s,tpad=stop_mode=clone:stop_duration=%.3f,trim=duration=%.3f[v0]" % (FIT, dur, dur))
    elif vis[1].lower().endswith(".gif"):
        ins += ["-ignore_loop", "0", "-t", "%.3f" % dur, "-i", vis[1]]
        fc.append("[0:v]%s,tpad=stop_mode=clone:stop_duration=%.3f,trim=duration=%.3f[v0]" % (FIT, dur, dur))
    else:
        ins += ["-loop", "1", "-t", "%.3f" % dur, "-i", vis[1]]
        fc.append("[0:v]%s,trim=duration=%.3f[v0]" % (FIT, dur))
    n, v = 1, "v0"
    if pip:
        ins += ["-t", "%.3f" % dur, "-i", pip]
        fc.append("[%d:v]scale=352:-2,fps=%d,format=yuv420p,setsar=1[p];[%s][p]overlay=W-w-28:H-h-28:eof_action=pass[v1]" % (n, FPS, v)); n, v = n + 1, "v1"
    if label:
        font = next((f for f in FONTS if os.path.isfile(f)), None)
        fc.append("[%s]drawbox=x=24:y=24:w=300:h=50:color=0xFF4800@0.9:t=fill,drawtext=%stext='%s':fontsize=26:fontcolor=white:x=40:y=36[v2]" % (
            v, ("fontfile='%s':" % font) if font else "", label.replace("'", "").replace(":", " "))); v = "v2"
    if own_audio:
        fc.append("[0:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration=%.3f[a0]" % dur)
    elif audio:
        ins += ["-i", audio]
        fc.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration=%.3f[a0]" % (n, dur))
    else:
        ins += ["-f", "lavfi", "-t", "%.3f" % dur, "-i", "anullsrc=r=48000:cl=stereo"]
        fc.append("[%d:a]atrim=duration=%.3f[a0]" % (n, dur))
    _ff(ins + ["-filter_complex", ";".join(fc), "-map", "[%s]" % v, "-map", "[a0]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-t", "%.3f" % dur, out])


def preview(name):
    w = core.video_dir(name)
    b, rows = load(name), {r["key"]: r for r in make_state(name)["rows"]}
    tmp = os.path.join(w, "work", "scenes-preview"); os.makedirs(tmp, exist_ok=True)
    parts = []
    for s in b["scenes"]:
        r = rows.get(s["key"], {})
        made = r.get("status") in ("made", "placed") and not r.get("stale") and r.get("file") and os.path.isfile(os.path.join(w, r["file"]))
        clip = os.path.join(w, r["file"]) if made else None
        foot = _footage(w, s)
        vids = [(os.path.join(w, f["file"]), f.get("from"), f.get("to")) for f in s.get("files", [])
                if f["file"].lower().endswith(VIDEOS) and os.path.isfile(os.path.join(w, f["file"]))]
        hear = None if made else (r.get("listen") or None)
        if hear and not os.path.isfile(os.path.join(w, hear["file"])):
            hear = None
        dur = ((r.get("duration") or _probe(clip, "duration") or 3.0) if made
               else (hear.get("duration") or _probe(os.path.join(w, hear["file"]), "duration") or 3.0) + 0.3 if hear
               else max(2.5, len((s.get("says") or "").split()) / 3.0))
        fast = None
        if vids and s["who"] != "me":
            foot = _reel(vids, os.path.join(tmp, "reel-%02d.mp4" % s["n"]), fit=dur)
            fast = "Clips at %.1fx" % foot[4] if foot[4] > 1 else None
        card = lambda: ("image", (_draw_card(os.path.join(tmp, "card-%d.png" % s["n"]), "SCENE %d · %s" % (s["n"], s["section"].upper()),
                                             s.get("need") or s.get("says") or s["text"], PW, PH) or os.path.join(tmp, "card-%d.png" % s["n"])))
        out = os.path.join(tmp, "part-%02d.mp4" % s["n"])
        if s["who"] == "me":
            vis = foot or card()
            dur = vis[3] if vis[0] == "video" else 4.0
            _part(out, dur, vis, own_audio=vis[0] == "video" and _probe(vis[1], "audio"))
        elif made:
            avatar_video = clip.lower().endswith(VIDEOS)
            if s["kind"] == "read" and avatar_video:
                _part(out, dur, ("video", clip, 0.0, dur), own_audio=_probe(clip, "audio"))
            else:
                _part(out, dur, foot or card(), audio=clip, pip=clip if avatar_video else None, label=fast)
        elif hear:
            _part(out, dur, foot or card(), audio=os.path.join(w, hear["file"]), label="Voice preview, free")
        else:
            _part(out, dur, foot or card(), label="Not made yet")
        parts.append(out)
        print("scene %d of %d" % (s["n"], len(b["scenes"])), flush=True)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join("file '%s'\n" % p.replace("'", "'\\''") for p in parts))
    final = os.path.join(w, "review", "scenes-preview.mp4"); os.makedirs(os.path.dirname(final), exist_ok=True)
    _ff(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", final])
    _ff(["-ss", "1", "-i", final, "-frames:v", "1", "-vf", "scale=1280:-2", os.path.join(w, "review", "scenes-preview.jpg")])
    return "review/scenes-preview.mp4"


def _grab(src, t, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % max(0, t), "-i", src, "-frames:v", "1", "-vf", "scale=480:-2", out],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    return r.returncode == 0 and os.path.isfile(out)


def frames(name):
    w = core.video_dir(name)
    with _lock:
        st = _state(name)
        fd = os.path.join(w, "scenes", "frames"); os.makedirs(fd, exist_ok=True)
        for f in os.listdir(fd):
            if f.endswith(".jpg"):
                os.remove(os.path.join(fd, f))
        made = 0
        for s in parse_script(_script(name)):
            x = st.setdefault("scenes", {}).setdefault(s["key"], {})
            shots, out = [], []
            if x.get("match"):
                m = x["match"]; shots.append((m["file"], m["from"], m["to"]))
            for f in x.get("files", []):
                shots.append((f["file"], f.get("from"), f.get("to")))
            for rel, a, b in shots[:3]:
                if rel.lower().endswith(IMAGES):
                    out.append(rel); continue
                if not rel.lower().endswith(VIDEOS):
                    continue
                a = a or 0.0
                times = [a + 0.4] if b is None else [a + min(0.4, (b - a) / 4), (a + b) / 2]
                for k, t in enumerate(times):
                    o = "scenes/frames/%s-%d-%d.jpg" % (s["key"], len(out), k)
                    if _grab(os.path.join(w, rel), t, os.path.join(w, o)):
                        out.append(o); made += 1
            x["frames"] = out
        _save(name, st)
    return made


def main(argv):
    ap = argparse.ArgumentParser(prog="scenes.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show"); s.add_argument("name")
    s = sub.add_parser("set"); s.add_argument("name"); s.add_argument("key"); s.add_argument("--who"); s.add_argument("--screen"); s.add_argument("--need"); s.add_argument("--says"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("attach"); s.add_argument("name"); s.add_argument("key"); s.add_argument("file"); s.add_argument("--note"); s.add_argument("--from", dest="frm"); s.add_argument("--to"); s.add_argument("--by")
    s = sub.add_parser("to-record"); s.add_argument("name")
    s = sub.add_parser("wait"); s.add_argument("name"); s.add_argument("key"); s.add_argument("--until", default=""); s.add_argument("--why", default="")
    s = sub.add_parser("match"); s.add_argument("name"); s.add_argument("key"); s.add_argument("file"); s.add_argument("--from", dest="frm", required=True); s.add_argument("--to", required=True); s.add_argument("--why", default="")
    s = sub.add_parser("placeholder"); s.add_argument("name"); s.add_argument("key"); s.add_argument("title"); s.add_argument("--note")
    s = sub.add_parser("frames"); s.add_argument("name")
    s = sub.add_parser("direct"); s.add_argument("name"); s.add_argument("key"); s.add_argument("--motion"); s.add_argument("--gestures")
    s = sub.add_parser("heygen-quote"); s.add_argument("name")
    s = sub.add_parser("heygen-listen"); s.add_argument("name")
    s = sub.add_parser("heygen-make"); s.add_argument("name"); s.add_argument("--confirm", required=True)
    s = sub.add_parser("preview"); s.add_argument("name")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "show":
            print(json.dumps(load(a.name), indent=1, ensure_ascii=False))
        elif a.cmd == "wait":
            set_wait(a.name, a.key, a.until, a.why)
            print("waiting until %s: %s" % (a.until or "you say", a.why) if (a.until or a.why) else "not waiting")
        elif a.cmd == "set":
            if a.who:
                set_who(a.name, a.key, a.who)
            if a.screen:
                set_screen(a.name, a.key, a.screen)
            if a.need is not None:
                print("need set" if set_need(a.name, a.key, a.need, a.force) else "need kept (Dennis's or already set; --force replaces it)")
            if a.says is not None:
                print("says set" if set_says(a.name, a.key, a.says, a.force) else "says kept (Dennis's or already set; --force replaces it)")
        elif a.cmd == "attach":
            print("attached %s" % attach(a.name, a.key, a.file, a.note, a.frm, a.to, a.by))
        elif a.cmd == "to-record":
            print(json.dumps([{k: s[k] for k in ("key", "n", "section", "kind", "who", "text", "need", "says", "files")} for s in to_record(a.name)], indent=1, ensure_ascii=False))
        elif a.cmd == "match":
            match(a.name, a.key, a.file, a.frm, a.to, a.why); print("matched %s" % a.key)
        elif a.cmd == "placeholder":
            print("placeholder %s" % placeholder(a.name, a.key, a.title, a.note))
        elif a.cmd == "frames":
            print("frames: %d" % frames(a.name))
        elif a.cmd == "direct":
            set_scene_heygen(a.name, a.key, a.motion, a.gestures)
            print("scene %s: %s" % (a.key, json.dumps(((_state(a.name).get("scenes") or {}).get(a.key) or {}).get("heygen") or {})))
        elif a.cmd == "heygen-listen":
            print("free voice takes: %d" % heygen_listen(a.name))
        elif a.cmd == "heygen-quote":
            print("quoted %d scene(s)" % heygen_quote(a.name))
        elif a.cmd == "heygen-make":
            try:
                print("made %d scene(s)" % heygen_make(a.name, a.confirm), flush=True)
            finally:
                if make_state(a.name)["made"]:
                    print("preview: %s" % preview(a.name), flush=True)
        elif a.cmd == "preview":
            print("preview: %s" % preview(a.name))
    except (KeyError, ValueError) as e:
        sys.exit(str(e).strip("'\""))


if __name__ == "__main__":
    main(sys.argv[1:])
