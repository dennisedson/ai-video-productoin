#!/usr/bin/env python3
import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.normpath(os.path.join(HERE, ".."))
ROOT = os.environ.get("STUDIO_ROOT") or os.path.normpath(os.path.join(SK, "..", "..", ".."))
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
LINE_RE = re.compile(r"^h\d+$")
ENGINES = [
    {"id": "turbo", "label": "Avatar 6 Turbo", "credits_per_min": 20, "photo_per_min": 20, "body": None},
    {"id": "avatar_v", "label": "Avatar V", "credits_per_min": 48, "photo_per_min": 48, "body": {"type": "avatar_v"}},
    {"id": "avatar_iv", "label": "Avatar IV", "credits_per_min": 31, "photo_per_min": 16, "body": {"type": "avatar_iv"}},
    {"id": "avatar_iii", "label": "Avatar III", "credits_per_min": 4, "photo_per_min": 7, "body": {"type": "avatar_iii"}},
]
ENGINE = {e["id"]: e for e in ENGINES}
VOICE_MODELS = ("heygen-voice-1", "heygen-voice-1-turbo", "heygen-voice-1-turbo-free")
WORDS_PER_SECOND = 3.0
CACHE_MINUTES = 30
SNAP_TO_CUT = 0.75
FULL_FRAME = {"site", "grid", "scene", "clip", "masktitle", "world", "doc"}
TIME_KEYS = {"in", "out", "pop", "at", "planted", "payoff", "plate_in", "send", "think_end", "type_t0", "type_t1", "lit"}
LIST_TIME = {"spokes": (1,), "terms": (1,), "stops": (1,), "messages": (2,), "cam": (0,), "full": (0, 1)}
CURL = "/usr/bin/curl"
RETRY_WAITS = [float(x) for x in os.environ.get("HEYGEN_RETRY_WAITS", "2,5").split(",") if x.strip()]
NET_WORDS = ("tls handshake timeout", "timed out", "timeout", "connection reset", "connection refused", "no such host",
             "network is unreachable", "unexpected eof", "rate_limit", "too many requests", "bad gateway",
             "service unavailable", "gateway timeout", "internal server error")


class Fail(Exception):
    pass


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def read_json(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, p)


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def cli_path():
    return (os.environ.get("HEYGEN_CLI") or shutil.which("heygen")
            or os.path.expanduser("~/.local/bin/heygen"))


def json_docs(text):
    dec, i, out = json.JSONDecoder(), 0, []
    while True:
        j = text.find("{", i)
        if j < 0:
            return out
        try:
            obj, end = dec.raw_decode(text, j)
            out.append(obj)
            i = end
        except ValueError:
            i = j + 1


def heygen_once(args, timeout):
    env = {k: v for k, v in os.environ.items() if k != "HEYGEN_API_KEY"}
    try:
        r = subprocess.run([cli_path()] + list(args), capture_output=True, text=True, timeout=timeout, env=env,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return 1, {"error": {"message": "the HeyGen CLI gave no answer in %d s (timed out)" % timeout}}
    except (OSError, subprocess.SubprocessError) as e:
        return 1, {"error": {"message": "can't run the HeyGen CLI (%s): install it with  curl -fsSL "
                                        "https://static.heygen.ai/cli/install.sh | bash" % e}}
    docs = json_docs((r.stdout or "") + "\n" + (r.stderr or ""))
    body = next((d for d in docs if "data" in d), None) or next((d for d in docs if "error" in d), None) or {}
    return r.returncode, body


def raw_error(body):
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        return "; ".join(str(err.get(k)) for k in ("code", "message") if err.get(k))
    return str(err) if err else ""


def transient(rc, body):
    return rc not in (0, 2, 3) and any(w in raw_error(body).lower() for w in NET_WORDS)


def heygen(*args, timeout=180):
    rc, body = heygen_once(args, timeout)
    if "create" in args:
        return rc, body
    for wait in RETRY_WAITS:
        if not transient(rc, body):
            break
        time.sleep(wait)
        rc, body = heygen_once(args, timeout)
    return rc, body


def why(rc, body):
    msg = raw_error(body)
    if rc == 3:
        return "not signed in, or not permitted (%s): sign in with  heygen auth login --oauth" % (msg or "no detail")
    low = msg.lower()
    if any(w in low for w in NET_WORDS):
        cause = next((w for w in NET_WORDS if w in low), "no answer")
        return ("HeyGen didn't answer (%s), even after %d retries. Try again in a minute; if it keeps happening, check "
                "the network or VPN." % (cause.replace("_", " "), len(RETRY_WAITS)))
    msg = re.sub(r"https?://([^/\s\"']+)[^\s\"']*", r"\1", msg)
    return msg or "the HeyGen CLI failed (exit %s)" % rc


def paged(args):
    items, token = [], None
    for _ in range(40):
        rc, body = heygen(*(args + (["--token", token] if token else [])))
        if rc != 0 or "data" not in body:
            return None, why(rc, body)
        items += body.get("data") or []
        token = body.get("next_token")
        if not body.get("has_more") or not token:
            break
    return items, None


def mine(me, group):
    full = ("%s %s" % (me.get("first_name") or "", me.get("last_name") or "")).strip().lower()
    user = me.get("username") or ""
    name = (group.get("name") or "").lower()
    return bool((full and full in name) or (user and user in (group.get("preview_image_url") or "")))


def credits_left(me):
    pools = ((me.get("subscription") or {}).get("credits") or {})
    vals = [d.get("remaining") for d in pools.values() if isinstance(d, dict) and is_num(d.get("remaining"))]
    return sum(vals) if vals else None


def cache_path():
    return os.path.join(ROOT, "videos", "_heygen", "choices.json")


def account(refresh=False):
    c = read_json(cache_path(), None)
    if c and not refresh and c.get("ts", 0) > time.time() - CACHE_MINUTES * 60:
        return c
    try:
        return fetch_account()
    except Fail as e:
        if not c:
            raise
        c = dict(c)
        c["stale"] = "showing your list from %s: %s" % (c.get("fetched"), e)
        return c


def fetch_account():
    rc, body = heygen("user", "me", "get")
    if rc != 0 or "data" not in body:
        raise Fail(why(rc, body))
    me = body["data"]
    groups, err = paged(["avatar", "list", "--ownership", "private", "--limit", "50"])
    if err:
        raise Fail(err)
    own = [g for g in groups if mine(me, g)]
    avatars, group_voices = [], set()
    for g in own:
        rc, b = heygen("avatar", "get", g["id"])
        gd = (b.get("data") if rc == 0 else None) or g
        if gd.get("default_voice_id"):
            group_voices.add(gd["default_voice_id"])
        usable = gd.get("consent_status") in (None, "accepted") and gd.get("status") in (None, "completed")
        looks, _ = paged(["avatar", "looks", "list", "--group-id", g["id"], "--limit", "50"])
        seen = set()
        for lk in looks or []:
            if not lk.get("id") or lk["id"] in seen:
                continue
            seen.add(lk["id"])
            avatars.append({"id": lk["id"], "name": lk.get("name"), "group": gd.get("name"), "group_id": g["id"],
                            "type": lk.get("avatar_type"),
                            "status": lk.get("status") if usable else "consent %s" % gd.get("consent_status"),
                            "voice": lk.get("default_voice_id") or gd.get("default_voice_id"),
                            "preview_image": lk.get("preview_image_url"), "engines": lk.get("supported_api_engines") or [],
                            "created": gd.get("created_at") or 0})
    voices_all, verr = paged(["model", "audio", "voices", "list", "--type", "private", "--limit", "50"])
    if verr:
        raise Fail(verr)
    names = [n.lower() for n in (me.get("first_name"), me.get("last_name")) if n]
    voices = []
    for v in voices_all or []:
        nm = (v.get("name") or "").lower()
        if v.get("voice_id") in group_voices or any(re.search(r"\b%s\b" % re.escape(n), nm) for n in names):
            voices.append({"id": v.get("voice_id"), "name": v.get("name"), "language": v.get("language"),
                           "kind": v.get("mode"), "status": v.get("status"), "preview_audio": v.get("preview_audio_url"),
                           "created": v.get("created_at") or 0})
    c = {"ts": time.time(), "fetched": now(),
         "me": {k: me.get(k) for k in ("first_name", "last_name", "username")},
         "plan": (me.get("subscription") or {}).get("plan"), "credits": credits_left(me),
         "avatars": avatars, "voices": voices}
    write_json(cache_path(), c)
    return c


def video_dir(name):
    if not name or not NAME_RE.match(name):
        raise Fail("not a video name: %r" % name)
    d = os.path.join(ROOT, "videos", name)
    if not os.path.isdir(d):
        raise Fail("no video folder videos/%s" % name)
    return d


def video_profile(d):
    for f in ("video.json", "storyboard.json", "state.json"):
        v = read_json(os.path.join(d, f), {})
        if isinstance(v, dict) and v.get("profile"):
            return v["profile"]
    return None


def profile_cfg(d):
    p = video_profile(d)
    cfg = read_json(os.path.join(SK, "profiles", p, "heygen.json"), None) if p else None
    if not cfg or not cfg.get("enabled", True):
        raise Fail("HeyGen is for the hubspot profile only (this video's profile: %s)" % (p or "not set"))
    return p, cfg


def store_path(d):
    return os.path.join(d, "heygen", "lines.json")


def load_store(d):
    s = read_json(store_path(d), {}) or {}
    s.setdefault("choice", {})
    s.setdefault("lines", [])
    return s


def save_store(d, s):
    write_json(store_path(d), s)


@contextlib.contextmanager
def store_lock(d):
    p = os.path.join(os.path.dirname(store_path(d)), ".lines.lock")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


@contextlib.contextmanager
def make_lock(d, lid):
    """One make at a time per video: a make's credits are the balance before minus after, and three makes side by side
    each counted all three (2026-12-14: h39 and h40 showed 10 credits each)."""
    p = os.path.join(os.path.dirname(store_path(d)), ".make.lock")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            progress("%s: waiting for the make before it (credits are counted one make at a time)" % lid)
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def save_line(d, line):
    """Write one line into the store as it is now: a make that runs for minutes must not undo what say, drop or use
    wrote meanwhile (it did: a line drafted during a make came back as the earlier draft)."""
    with store_lock(d):
        s = load_store(d)
        if any(x.get("id") == line["id"] for x in s["lines"]):
            s["lines"] = [line if x.get("id") == line["id"] else x for x in s["lines"]]
        else:
            s["lines"].append(line)
        save_store(d, s)


def get_line(s, lid):
    if not LINE_RE.match(lid or ""):
        raise Fail("not a line id: %r" % lid)
    for ln in s["lines"]:
        if ln["id"] == lid:
            return ln
    raise Fail("no line %s" % lid)


def usable(items):
    return [x for x in items if str(x.get("status") or "").lower() in ("", "none", "completed", "complete", "active", "ready")]


def find(items, val, kind):
    if not val:
        return None
    for x in items:
        if x["id"] == val:
            return x
    v = str(val).strip().lower()
    hits = [x for x in items if (x.get("name") or "").lower() == v or (x.get("group") or "").lower() == v]
    hits.sort(key=lambda x: (x.get("type") != "digital_twin", -(x.get("created") or 0)))
    if hits:
        return hits[0]
    raise Fail("no %s called %r among yours (yt heygen list NAME shows them)" % (kind, val))


def newest(items, twin=False, names=()):
    pool = [x for x in usable(items) if not twin or x.get("type") == "digital_twin"]
    named = [x for x in pool if any(n in ("%s %s" % (x.get("group") or "", x.get("name") or "")).lower() for n in names)]
    pool = named or pool
    pool.sort(key=lambda x: -(x.get("created") or 0))
    return pool[0] if pool else None


def resolve(cfg, acct, store):
    ch = store.get("choice") or {}
    out, by, warn = {}, {}, []
    for key, default in (("mode", "voice"), ("engine", "turbo")):
        if ch.get(key):
            out[key], by[key] = ch[key], "video"
        elif cfg.get(key):
            out[key], by[key] = cfg[key], "profile"
        else:
            out[key], by[key] = default, "auto"
    for key, items, kind in (("avatar", acct["avatars"], "avatar"), ("voice", acct["voices"], "voice")):
        out[key], by[key] = None, "auto"
        for src, val in (("video", ch.get(key)), ("profile", cfg.get(key))):
            if not val:
                continue
            try:
                hit = find(items, val, kind)
                out[key], by[key] = hit["id"], src
                break
            except Fail as e:
                warn.append(str(e))
        if out[key] is None:
            me = acct.get("me") or {}
            hit = newest(items, twin=(key == "avatar"),
                         names=[n.lower() for n in (me.get("first_name"), me.get("last_name")) if n])
            out[key] = hit["id"] if hit else None
    out["set_by"] = by
    return out, warn


def quote(text, mode, engine, look_type, model):
    words = len(re.findall(r"\S+", text))
    seconds = round(max(1.5, words / WORDS_PER_SECOND), 1)
    if mode == "avatar":
        e = ENGINE[engine]
        rate = e["photo_per_min"] if look_type == "photo_avatar" else e["credits_per_min"]
        return {"seconds": seconds, "credits": max(0.1, round(seconds / 60.0 * rate, 1)), "free": False}
    free = str(model).endswith("-free")
    return {"seconds": seconds, "credits": 0 if free else max(1, -(-len(text) // 1000)), "free": free}


def parse_range(spec):
    m = re.match(r"^\s*([0-9.]+)\s*-\s*([0-9.]+)\s*$", spec or "")
    try:
        a, b = float(m.group(1)), float(m.group(2))
    except (AttributeError, ValueError):
        raise Fail("--replace takes A-B in seconds, like 128.0-131.5")
    if not a < b:
        raise Fail("--replace needs A before B")
    return [a, b]


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    try:
        return round(float(r.stdout.strip()), 3)
    except ValueError:
        raise Fail("can't read the length of %s" % path)


def loudness(path):
    try:
        r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=framelog=quiet",
                            "-f", "null", "-"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
        v = float((r.stderr or "").rsplit("I:", 1)[1].split("LUFS")[0])
        return v if v > -70 else None
    except (IndexError, ValueError, subprocess.SubprocessError, OSError):
        return None


def download(url, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if sys.platform == "darwin" and os.path.exists(CURL):
        r = subprocess.run([CURL, "-sSfL", "--max-time", "300", "-o", out, url], capture_output=True, text=True)
        if r.returncode != 0:
            raise Fail("download failed: %s" % (r.stderr or "").strip()[:200])
    else:
        urllib.request.urlretrieve(url, out)


def emit(a, obj, text=None):
    if getattr(a, "json", False):
        print(json.dumps(obj))
    else:
        print(text if text is not None else json.dumps(obj, indent=1))
    sys.stdout.flush()


def progress(msg):
    print(msg)
    sys.stdout.flush()


def list_out(name, d, profile, cfg, acct, store):
    choice, warn = resolve(cfg, acct, store)
    if acct.get("stale"):
        warn.insert(0, acct["stale"])
    return {"ok": True, "video": name, "profile": profile, "allowed": True, "choice": choice,
            "avatars": [{k: x.get(k) for k in ("id", "name", "group", "type", "status", "voice", "preview_image")}
                        for x in acct["avatars"]],
            "voices": [{k: x.get(k) for k in ("id", "name", "language", "kind", "status", "preview_audio")}
                       for x in acct["voices"]],
            "engines": [{k: e[k] for k in ("id", "label", "credits_per_min")} for e in ENGINES],
            "fetched": acct.get("fetched"), "credits": acct.get("credits"), "error": "; ".join(warn) or None}


def op_list(a):
    d = video_dir(a.name)
    profile, cfg = profile_cfg(d)
    out = list_out(a.name, d, profile, cfg, account(refresh=a.refresh), load_store(d))
    if a.json:
        return emit(a, out)
    ch = out["choice"]
    name = lambda items, i: next((x["name"] for x in items if x["id"] == i), i)
    lines = ["%s (%s): mode %s (%s), avatar %s, voice %s, engine %s" % (
        a.name, profile, ch["mode"], ch["set_by"]["mode"], name(out["avatars"], ch["avatar"]), name(out["voices"], ch["voice"]),
        ch["engine"]), "", "avatars (yours):"]
    lines += ["  %s  %s [%s] %s%s" % (x["id"], x["name"], x["type"], x["status"], "  (group %s)" % x["group"]
                                      if x["group"] != x["name"] else "") for x in out["avatars"]]
    lines += ["", "voices (yours, for voice-only lines):"]
    lines += ["  %s  %s, %s, %s" % (x["id"], x["name"], x["language"], x["status"]) for x in out["voices"]] or ["  none"]
    lines += ["", "engines: " + ", ".join("%s (%s credits/min)" % (e["id"], e["credits_per_min"]) for e in out["engines"])]
    if out["error"]:
        lines += ["", "note: " + out["error"]]
    emit(a, out, "\n".join(lines))


def op_use(a):
    d = video_dir(a.name)
    profile, cfg = profile_cfg(d)
    acct = account()
    s = load_store(d)
    ch = s["choice"]
    if a.mode:
        if a.mode not in ("avatar", "voice", "off"):
            raise Fail("--mode is avatar, voice or off")
        ch["mode"] = a.mode
    if a.engine:
        if a.engine not in ENGINE:
            raise Fail("--engine is one of: %s" % ", ".join(ENGINE))
        ch["engine"] = a.engine
    if getattr(a, "motion", None) is not None:
        if a.motion.strip():
            ch["motion"] = " ".join(a.motion.split())[:400]
        else:
            ch.pop("motion", None)
    if getattr(a, "reference", None) is not None:
        if a.reference.strip():
            ch["reference"] = find(acct["avatars"], a.reference, "avatar")["id"]
        else:
            ch.pop("reference", None)
    if getattr(a, "blink", None) is not None:
        if a.blink == "on":
            ch["blink"] = True
        else:
            ch.pop("blink", None)
    if getattr(a, "gestures", None) is not None:
        if a.gestures == "less":
            ch["gestures"] = "less"
        else:
            ch.pop("gestures", None)
    for key, val, items in (("avatar", a.avatar, "avatars"), ("voice", a.voice, "voices")):
        if val:
            try:
                ch[key] = find(acct[items], val, key)["id"]
            except Fail:
                acct = account(refresh=True)
                ch[key] = find(acct[items], val, key)["id"]
    with store_lock(d):
        s = dict(load_store(d), choice=ch)
        save_store(d, s)
    choice, warn = resolve(cfg, acct, s)
    emit(a, {"ok": True, "choice": choice, "error": "; ".join(warn) or None},
         "%s: mode %s, avatar %s, voice %s, engine %s" % (a.name, choice["mode"], choice["avatar"], choice["voice"],
                                                          choice["engine"]))


def op_say(a):
    d = video_dir(a.name)
    profile, cfg = profile_cfg(d)
    text = (a.text or "").strip()
    if not text or len(text) > 2000:
        raise Fail("the line needs 1 to 2000 characters of text")
    acct = account()
    s = load_store(d)
    choice, _ = resolve(cfg, acct, s)
    mode = a.mode or choice["mode"]
    if mode == "off" or mode not in ("avatar", "voice"):
        raise Fail("HeyGen is off for this video: pick a mode (yt heygen use %s --mode voice)" % a.name)
    engine = a.engine or choice["engine"]
    if engine not in ENGINE:
        raise Fail("--engine is one of: %s" % ", ".join(ENGINE))
    avatar = voice = look = None
    if mode == "avatar":
        look = find(acct["avatars"], a.avatar, "avatar") if a.avatar else next(
            (x for x in acct["avatars"] if x["id"] == choice["avatar"]), None)
        if not look:
            raise Fail("no avatar picked: yt heygen use %s --mode avatar --avatar NAME" % a.name)
        avatar = look["id"]
        voice = find(acct["voices"], a.voice, "voice")["id"] if a.voice else None
    else:
        v = find(acct["voices"], a.voice, "voice") if a.voice else next(
            (x for x in acct["voices"] if x["id"] == choice["voice"]), None)
        if not v:
            raise Fail("no voice picked: yt heygen use %s --mode voice --voice NAME" % a.name)
        voice = v["id"]
    model = a.model or cfg.get("voice_model") or "heygen-voice-1"
    if model not in VOICE_MODELS:
        raise Fail("--model is one of: %s" % ", ".join(VOICE_MODELS))
    rep = parse_range(a.replace) if a.replace else None
    at = a.at if a.at is not None else (rep[0] if rep else None)
    n = max([int(x["id"][1:]) for x in s["lines"]] + [0]) + 1
    line = {"id": "h%d" % n, "text": text, "mode": mode, "avatar": avatar, "voice": voice,
            "engine": engine if mode == "avatar" else None, "voice_model": model if mode == "voice" else None,
            "status": "draft", "quote": quote(text, mode, engine, (look or {}).get("type"), model), "file": None,
            "duration": None, "credits_used": None, "place": {"at": at, "replace": rep} if at is not None else None,
            "error": None, "created": now(), "made": None}
    motion = a.motion if getattr(a, "motion", None) is not None else s.get("choice", {}).get("motion")
    if mode == "avatar" and motion and motion.strip():
        line["motion"] = " ".join(motion.split())[:400]
    ref = find(acct["avatars"], a.reference, "avatar")["id"] if getattr(a, "reference", None) else s.get("choice", {}).get("reference")
    if mode == "avatar" and engine == "avatar_v" and ref:
        line["reference"] = ref
    blink = a.blink == "on" if getattr(a, "blink", None) is not None else bool(s.get("choice", {}).get("blink"))
    if mode == "avatar" and engine == "avatar_v" and blink:
        line["blink"] = True
    gestures = a.gestures if getattr(a, "gestures", None) is not None else s.get("choice", {}).get("gestures")
    if mode == "avatar" and engine == "turbo" and gestures == "less":
        line["gestures"] = "less"
    with store_lock(d):
        s = load_store(d)
        line["id"] = "h%d" % (max([int(x["id"][1:]) for x in s["lines"]] + [0]) + 1)
        s["lines"].append(line)
        save_store(d, s)
    q = line["quote"]
    emit(a, {"ok": True, "line": line}, "%s: %s line, about %s s, %s. Make it with: yt heygen make %s %s --yes" % (
        line["id"], mode, q["seconds"], "free" if q["free"] else "about %s credits" % q["credits"], a.name, line["id"]))


def instant_voice(acct, cfg, want, pick):
    """Speech to speech takes an instant clone only: the one named, else the video's voice when it is one, else the profile's."""
    vs = acct["voices"]
    v = find(vs, want, "voice") if want else next((x for x in vs if x["id"] == pick), None)
    if not want and (not v or v.get("kind") != "instant") and cfg.get("mirror_voice"):
        v = find(vs, cfg["mirror_voice"], "voice")
    if not v or v.get("kind") != "instant":
        inst = ", ".join(x["name"] for x in vs if x.get("kind") == "instant") or "none"
        raise Fail("speech to speech needs one of your instant voices (HeyGen doesn't take a professional clone for it): "
                   "--voice NAME (yours: %s)" % inst)
    return v


def op_mirror(a):
    """A line from a recording: HeyGen's speech to speech re-voices it in an instant clone (same words, timing and melody),
    then the avatar lip-syncs that audio. For a delivery text can't carry, like Dennis's sing-song "buh bye"."""
    d = video_dir(a.name)
    profile, cfg = profile_cfg(d)
    src = a.recording if os.path.isabs(a.recording) else next(
        (p for p in (os.path.join(os.getcwd(), a.recording), os.path.join(ROOT, a.recording), os.path.join(d, a.recording)) if os.path.exists(p)), None)
    if not src or not os.path.isfile(src):
        raise Fail("no such recording: %s" % a.recording)
    text = (a.text or "").strip()
    if not text or len(text) > 2000:
        raise Fail("--text: the words in the recording, for the captions and the transcript")
    acct = account()
    s = load_store(d)
    choice, _ = resolve(cfg, acct, s)
    look = find(acct["avatars"], a.avatar, "avatar") if a.avatar else next((x for x in acct["avatars"] if x["id"] == choice["avatar"]), None)
    if not look:
        raise Fail("no avatar picked: yt heygen use %s --mode avatar --avatar NAME" % a.name)
    engine = a.engine or choice["engine"]
    if engine not in ENGINE:
        raise Fail("--engine is one of: %s" % ", ".join(ENGINE))
    voice = instant_voice(acct, cfg, a.voice, choice.get("voice"))
    os.makedirs(os.path.join(d, "heygen"), exist_ok=True)
    with store_lock(d):
        s = load_store(d)
        lid = "h%d" % (max([int(x["id"][1:]) for x in s["lines"]] + [0]) + 1)
        rel = os.path.join("heygen", "%s.source.wav" % lid)
        trim = (["-ss", "%.3f" % a.start] if a.start else []) + (["-t", "%.3f" % (a.end - (a.start or 0))] if a.end else [])
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y"] + trim + ["-i", src, "-vn", "-ac", "1", "-ar", "48000", os.path.join(d, rel)],
                           capture_output=True, text=True)
        if r.returncode or not os.path.exists(os.path.join(d, rel)):
            raise Fail("couldn't read the recording: %s" % r.stderr.strip()[-300:])
        secs = round(probe_duration(os.path.join(d, rel)), 2)
        e = ENGINE[engine]; rate = e["photo_per_min"] if look.get("type") == "photo_avatar" else e["credits_per_min"]
        q = {"seconds": secs, "credits": round(max(0.1, secs / 60.0 * rate) + 1, 1), "free": False,
             "note": "speech to speech (about 1 credit), then the avatar"}
        line = {"id": lid, "text": text, "mode": "avatar", "avatar": look["id"], "voice": voice["id"], "engine": engine,
                "voice_model": None, "mirror": {"source": rel, "voice_name": voice["name"], "from": os.path.basename(src)},
                "status": "draft", "quote": q, "file": None, "duration": None, "credits_used": None, "place": None,
                "error": None, "created": now(), "made": None}
        if engine == "turbo" and choice.get("gestures") == "less":
            line["gestures"] = "less"
        s["lines"].append(line)
        save_store(d, s)
    emit(a, {"ok": True, "line": line}, "%s: %.1f s of %s re-voiced in %s, then %s lip-syncs it; about %s credits. Make it with: "
         "yt heygen make %s %s --yes" % (lid, secs, os.path.basename(src), voice["name"], look.get("name"), q["credits"], a.name, lid))


def upload_asset(path, key):
    rc, b = heygen("asset", "create", "--file", path, "--idempotency-key", key, timeout=300)
    if rc != 0 or not (b.get("data") or {}).get("asset_id"):
        raise Fail("upload failed: %s" % why(rc, b))
    return b["data"]["asset_id"]


def mirror_audio(d, name, line):
    """The recording re-voiced (speech to speech, kept as hN.sts.wav) and uploaded: the asset the avatar lip-syncs."""
    m = line["mirror"]
    src = os.path.join(d, m["source"])
    tag = hashlib.sha1(open(src, "rb").read()).hexdigest()[:10]
    if not m.get("sts_file") or not os.path.exists(os.path.join(d, m["sts_file"])):
        if not m.get("source_asset"):
            m["source_asset"] = upload_asset(src, "yt-%s-%s-src-%s" % (name, line["id"], tag))
            save_line(d, line)
        req = os.path.join(d, "heygen", "%s.sts.request.json" % line["id"])
        write_json(req, {"audio": {"type": "asset_id", "asset_id": m["source_asset"]}})
        rc, b = heygen("model", "audio", "sts", "create", "--voice-id", line["voice"], "-d", req,
                       "--idempotency-key", "yt-%s-%s-sts-%s" % (name, line["id"], tag), timeout=300)
        if rc != 0 or not (b.get("data") or {}).get("audio_url"):
            raise Fail("speech to speech failed: %s" % why(rc, b))
        out = os.path.join(d, "heygen", "%s.sts.wav" % line["id"])
        download(b["data"]["audio_url"], out)
        m["sts_file"] = os.path.relpath(out, d)
        m.pop("audio_asset", None)
        save_line(d, line)
        progress("%s: re-voiced in %s" % (line["id"], m.get("voice_name") or line["voice"]))
    if not m.get("audio_asset"):
        m["audio_asset"] = upload_asset(os.path.join(d, m["sts_file"]), "yt-%s-%s-voiced-%s" % (name, line["id"], tag))
        save_line(d, line)
    return m["audio_asset"]


def make_avatar(d, name, s, line, cfg, timeout):
    body = {"type": "avatar", "avatar_id": line["avatar"],
            "resolution": cfg.get("resolution") or "1080p", "aspect_ratio": "16:9", "title": "yt %s %s" % (name, line["id"])}
    if line.get("mirror"):                     # the twin lip-syncs the re-voiced recording: no script, no voice
        body["audio_asset_id"] = mirror_audio(d, name, line)
    else:
        body["script"] = line["text"]
        if line.get("voice"):
            body["voice_id"] = line["voice"]
    eng = ENGINE[line.get("engine") or "turbo"]["body"]
    if line.get("gestures") == "less" and (line.get("engine") or "turbo") == "turbo":
        eng = {"type": "heygen-avatar-6-turbo", "motion_expressiveness": "less"}
    if eng:
        body["engine"] = dict(eng)
        if line.get("reference") and eng.get("type") == "avatar_v":
            body["engine"]["reference_look_id"] = line["reference"]
        if line.get("blink") and eng.get("type") == "avatar_v":
            body["engine"]["more_blinking"] = True
    if line.get("motion"):
        body["motion_prompt"] = line["motion"]
    req = os.path.join(d, "heygen", "%s.request.json" % line["id"])
    write_json(req, body)
    vid = line.get("heygen_id")
    if not vid:
        key = "yt-%s-%s-%s" % (name, line["id"], hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:10])
        rc, b = heygen("video", "create", "-d", req, "--idempotency-key", key)
        if rc != 0 or "data" not in b or not b["data"].get("video_id"):
            raise Fail(why(rc, b))
        vid = line["heygen_id"] = b["data"]["video_id"]
        save_line(d, line)
        progress("%s: HeyGen video %s queued" % (line["id"], vid))
    deadline = time.time() + timeout
    while True:
        rc, b = heygen("video", "get", vid)
        st = (b.get("data") or {}).get("status") if rc == 0 else None
        if st == "completed":
            break
        if st == "failed":
            line["heygen_id"] = None
            raise Fail("HeyGen could not make it: %s" % ((b.get("data") or {}).get("failure_message") or "no reason given"))
        if time.time() > deadline:
            raise Fail("still %s after %d min: run make again to keep waiting (nothing is charged twice)" % (st, timeout // 60))
        progress("%s: %s" % (line["id"], st or why(rc, b)))
        time.sleep(10)
    out = os.path.join(d, "heygen", "%s.mp4" % line["id"])
    rc, b = heygen("video", "download", vid, "--output-path", out, timeout=600)
    if rc != 0 or not os.path.exists(out):
        raise Fail("download failed: %s" % why(rc, b))
    return out


def make_voice(d, line):
    body = {"voice_id": line["voice"], "text": line["text"], "model": line.get("voice_model") or "heygen-voice-1"}
    req = os.path.join(d, "heygen", "%s.request.json" % line["id"])
    write_json(req, body)
    rc, b = heygen("model", "audio", "tts", "create", "-d", req, timeout=600)
    if rc != 0 or "data" not in b or not b["data"].get("audio_url"):
        raise Fail(why(rc, b))
    out = os.path.join(d, "heygen", "%s.wav" % line["id"])
    download(b["data"]["audio_url"], out)
    return out


def op_make(a):
    d = video_dir(a.name)
    profile, cfg = profile_cfg(d)
    s = load_store(d)
    line = get_line(s, a.line)
    if line["status"] in ("made", "placed") and line.get("file") and os.path.exists(os.path.join(d, line["file"])):
        return emit(a, {"ok": True, "line": line}, "%s is already made: %s" % (line["id"], line["file"]))
    if not a.yes and not line["quote"].get("free"):
        raise Fail("this spends about %s HeyGen credits: run again with --yes once Dennis says yes" % line["quote"]["credits"])
    with make_lock(d, line["id"]):
        s = load_store(d)
        line = get_line(s, a.line)
        if line["status"] in ("made", "placed") and line.get("file") and os.path.exists(os.path.join(d, line["file"])):
            return emit(a, {"ok": True, "line": line}, "%s is already made: %s" % (line["id"], line["file"]))
        rc, b = heygen("user", "me", "get")
        before = credits_left(b.get("data") or {}) if rc == 0 else None
        line.update(status="making", error=None)
        save_line(d, line)
        try:
            out = make_avatar(d, a.name, s, line, cfg, a.timeout) if line["mode"] == "avatar" else make_voice(d, line)
            line["duration"] = probe_duration(out)
        except Fail as e:
            line.update(status="failed", error=str(e))
            save_line(d, line)
            raise
        rc, b = heygen("user", "me", "get")
        after = credits_left(b.get("data") or {}) if rc == 0 else None
    line.update(status="made", error=None, file=os.path.relpath(out, d), made=now(),
                credits_used=round(before - after, 2) if before is not None and after is not None else None)
    save_line(d, line)
    emit(a, {"ok": True, "line": line}, "%s made: %s, %.2f s, %s credits used" % (
        line["id"], line["file"], line["duration"], line["credits_used"] if line["credits_used"] is not None else "?"))


LISTEN_MODEL = "heygen-voice-1-turbo-free"


def op_listen(a):
    """A free, voice-only take of a line before it's made, in the voice it will have: to hear the words and the timing.
    Never the real clip (an avatar line is still quoted and made as before); it's kept with the text it says."""
    d = video_dir(a.name)
    profile, cfg = profile_cfg(d)
    s = load_store(d)
    line = get_line(s, a.line)
    li = line.get("listen") or {}
    if li.get("text") == line["text"] and li.get("file") and os.path.exists(os.path.join(d, li["file"])):
        return emit(a, {"ok": True, "line": line}, "%s: already have a listen take: %s" % (line["id"], li["file"]))
    acct = account()
    voice = line.get("voice")
    if not voice and line.get("avatar"):
        voice = next((x.get("voice") for x in acct["avatars"] if x["id"] == line["avatar"]), None)
    if not voice:
        voice = resolve(cfg, acct, s)[0].get("voice")
    if not voice:
        raise Fail("no voice to read it in: yt heygen use %s --voice NAME" % a.name)
    rc, b = heygen("user", "me", "get")
    before = credits_left(b.get("data") or {}) if rc == 0 else None
    req = os.path.join(d, "heygen", "%s.listen.request.json" % line["id"])
    write_json(req, {"voice_id": voice, "text": line["text"], "model": LISTEN_MODEL})
    rc, b = heygen("model", "audio", "tts", "create", "-d", req, timeout=600)
    if rc != 0 or "data" not in b or not b["data"].get("audio_url"):
        raise Fail("the free voice take failed: %s" % why(rc, b))
    out = os.path.join(d, "heygen", "%s.listen.wav" % line["id"])
    download(b["data"]["audio_url"], out)
    rc, b = heygen("user", "me", "get")
    after = credits_left(b.get("data") or {}) if rc == 0 else None
    used = round(before - after, 2) if before is not None and after is not None else None
    with store_lock(d):
        s = load_store(d)
        cur = get_line(s, line["id"])
        cur["listen"] = {"file": os.path.relpath(out, d), "text": line["text"], "voice": voice, "model": LISTEN_MODEL,
                         "duration": probe_duration(out), "at": now(), "credits_used": used}
        save_store(d, s)
    warn = " (HeyGen charged %s credits for it)" % used if used else ""
    emit(a, {"ok": True, "line": cur}, "%s: free voice take %s, %.1f s%s" % (line["id"], cur["listen"]["file"], cur["listen"]["duration"] or 0, warn))


def seg_at(segs, t, flat_d):
    for c in segs:
        if c["flat_start"] - 1e-6 <= t < c["flat_end"] - 1e-6:
            return c
    return segs[-1] if segs and t >= flat_d - 1e-3 else None


def src_at(segs, t, flat_d):
    c = seg_at(segs, t, flat_d)
    if c is None:
        raise Fail("%.3f s is outside the flat cut (0 to %.3f s)" % (t, flat_d))
    if c.get("insert"):
        return float(c["src_start"])
    if t >= flat_d - 1e-3:
        return float(c["src_end"])
    return float(c["src_start"]) + (t - float(c["flat_start"]))


def find_input(d, cm, given):
    if given:
        p = given if os.path.isabs(given) else os.path.join(d, given)
        if os.path.exists(p):
            return p
        raise Fail("no such raw file: %s" % given)
    for cand in (cm.get("input"), (read_json(os.path.join(d, "render.json"), {}) or {}).get("face_raw")):
        if cand:
            p = cand if os.path.isabs(cand) else os.path.join(d, cand)
            if os.path.exists(p):
                return p
    src_d = float((read_json(os.path.join(d, "cut-list.json"), {}) or {}).get("source_duration") or 0)
    raw = os.path.join(d, "raw")
    hits = []
    for f in sorted(os.listdir(raw)) if os.path.isdir(raw) else []:
        p = os.path.join(raw, f)
        if f.lower().endswith((".mp4", ".mov", ".mkv", ".m4v")):
            try:
                if src_d and abs(probe_duration(p) - src_d) < 0.6:
                    hits.append(p)
            except Fail:
                pass
    hits.sort(key=lambda p: os.path.basename(p) != "talking-head.mp4")
    if hits:
        return hits[0]
    raise Fail("can't tell which raw file the cut came from: pass --input raw/<file>")


def shift_storyboard(sb, t0, delta, gone=None):
    count, inside = [0], []

    def mv(v, where):
        if gone and gone[0] - 1e-6 <= v < gone[1] - 1e-6:
            inside.append(where)
            return v
        if v >= t0 - 1e-6:
            count[0] += 1
            return round(v + delta, 3)
        return v

    def walk(o, where):
        if isinstance(o, dict):
            wid = o.get("id") or where
            for k, v in list(o.items()):
                if is_num(v) and (k in TIME_KEYS or k.endswith("_at")):
                    o[k] = mv(v, wid)
                elif k == "dim" and isinstance(v, list) and v and is_num(v[0]):
                    v[0] = mv(v[0], wid)
                elif k == "dim" and is_num(v):
                    o[k] = mv(v, wid)
                elif k == "steps" and isinstance(v, dict):
                    for sk, sv in list(v.items()):
                        if is_num(sv):
                            v[sk] = mv(sv, wid)
                elif k == "at" and isinstance(v, list):
                    o[k] = [mv(x, wid) if is_num(x) else x for x in v]
                elif k == "camera" and isinstance(v, list):
                    for op in v:
                        if isinstance(op, list) and len(op) > 1 and is_num(op[1]):
                            op[1] = mv(op[1], "camera")
                            if op[0] == "creep" and len(op) > 2 and is_num(op[2]):
                                op[2] = mv(op[2], "camera")
                elif k == "items" and isinstance(v, list):
                    for it in v:
                        if isinstance(it, list):
                            for idx in range(1, len(it)):
                                if is_num(it[idx]):
                                    it[idx] = mv(it[idx], wid)
                        else:
                            walk(it, wid)
                elif k in LIST_TIME and isinstance(v, list):
                    for it in v:
                        if isinstance(it, list):
                            for idx in LIST_TIME[k]:
                                if idx < len(it) and is_num(it[idx]):
                                    it[idx] = mv(it[idx], wid)
                        else:
                            walk(it, wid)
                elif isinstance(v, (dict, list)):
                    walk(v, wid)
        elif isinstance(o, list):
            for x in o:
                walk(x, where)

    walk(sb, "storyboard")
    if isinstance(sb, dict) and is_num(sb.get("duration")):
        sb["duration"] = round(sb["duration"] + delta, 3)
    return count[0], sorted(set(inside))


def run(cmd, what, timeout=None):
    progress("-- %s" % what)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    for ln in (r.stdout or "").strip().splitlines()[-4:]:
        progress("   " + ln)
    if r.returncode != 0:
        raise Fail("%s failed: %s" % (what, ((r.stderr or "") + (r.stdout or "")).strip()[-400:]))
    return r


def rebuild(d, name, cm_old, a, t0, gone, notes):
    cm = cm_old
    raw = find_input(d, cm, getattr(a, "input", None))
    cmd = [sys.executable, os.path.join(SK, "scripts", "apply-cut.py"), "--input", raw, "--cut-list",
           os.path.join(d, "cut-list.json"), "--out", os.path.join(d, "public", "input-video.mp4"),
           "--grade", cm.get("grade") or "none"]
    if cm.get("vf"):
        cmd += ["--vf", cm["vf"]]
    os.makedirs(os.path.join(d, "public"), exist_ok=True)
    run(cmd, "flat cut (apply-cut.py, %s)" % (cm.get("vf") or "source size"))
    new = read_json(os.path.join(d, "cut-map.json"), {})
    run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(d, "public", "input-video.mp4"), "-vn", "-acodec", "pcm_s16le",
         "-ar", "16000", "-ac", "1", os.path.join(d, "audio.wav")], "audio.wav")
    if not getattr(a, "no_transcribe", False):
        try:
            run(["npx", "--yes", "hyperframes", "transcribe", os.path.join(d, "audio.wav"), "-d", d, "--engine", "parakeet",
                 "--json"], "transcript.json (Parakeet)", timeout=1800)
        except (Fail, OSError) as e:
            notes.append("transcribe the new flat cut (it failed here: %s)" % str(e)[:160])
    delta = round(float(new.get("flat_duration", 0)) - float(cm_old.get("flat_duration", 0)), 3)
    sbp = os.path.join(d, "storyboard.json")
    sb = read_json(sbp, None)
    if sb is not None and abs(delta) > 1e-3:
        n, inside = shift_storyboard(sb, t0, delta, gone)
        write_json(sbp, sb)
        notes.append("storyboard.json: %d times after %s moved by %+.2f s; rebuild compose, the checks, snapshots and the "
                     "preview (Checkpoint B)" % (n, clock(t0), delta))
        if inside:
            notes.append("beats inside the changed range need retiming by hand: %s" % ", ".join(inside))
        if isinstance(sb, dict) and (sb.get("raw_html") or sb.get("raw_js")):
            notes.append("raw_html / raw_js keep their old times: retime the hand-built formats after %s by %+.2f s"
                         % (clock(t0), delta))
    if os.path.exists(os.path.join(d, "screen-map.json")):
        notes.append("two-file tutorial: run screen-cut.py again (it holds the screen for each HeyGen line)")
    notes.append("Checkpoint A: rebuild the review video and page (review-page.py videos/%s A)" % name)
    return new, delta


def clock(t):
    return "%d:%04.1f" % (int(t // 60), t - 60 * int(t // 60))


def op_place(a):
    d = video_dir(a.name)
    profile_cfg(d)
    s = load_store(d)
    line = get_line(s, a.line)
    if line["status"] not in ("made", "placed") or not line.get("file"):
        raise Fail("make %s first (yt heygen make %s %s --yes)" % (line["id"], a.name, line["id"]))
    clp, cmp_ = os.path.join(d, "cut-list.json"), os.path.join(d, "cut-map.json")
    cl, cm = read_json(clp, None), read_json(cmp_, None)
    if not cl or not cm:
        raise Fail("place lines after the cut: no cut-list.json / cut-map.json in videos/%s yet" % a.name)
    segs, flat_d = cm["segments"], float(cm["flat_duration"])
    notes = []
    others = [c for c in segs if c.get("insert") and c["insert"] != line["id"]]
    if any(c.get("insert") == line["id"] for c in segs):
        raise Fail("%s is already in the cut: unplace it first (yt heygen unplace %s %s)" % (line["id"], a.name, line["id"]))
    rep = parse_range(a.replace) if a.replace else None
    entry = {"id": line["id"], "file": line["file"], "mode": line["mode"], "duration": line["duration"]}
    if rep:
        A, B = rep
        if B > flat_d + 1e-3:
            raise Fail("--replace ends after the flat cut (%.3f s)" % flat_d)
        hit = [c["insert"] for c in others if A < c["flat_end"] and c["flat_start"] < B]
        if hit:
            raise Fail("that range covers HeyGen line %s" % ", ".join(hit))
        s0, s1 = src_at(segs, A, flat_d), src_at(segs, B - 1e-4, flat_d) + 1e-4
        entry.update(after_src=round(s0, 4), replace_src=[round(s0, 4), round(s1, 4)])
        t0, gone = B, [A, B]
    else:
        if a.at is None:
            raise Fail("--at SECONDS (on the flat cut's clock) or --replace A-B")
        T = float(a.at)
        if not (0 <= T <= flat_d + 1e-3):
            raise Fail("--at %.3f is outside the flat cut (0 to %.3f s)" % (T, flat_d))
        edges = [0.0] + [float(c["flat_start"]) for c in segs[1:]] + [flat_d]
        near = min(edges, key=lambda e: abs(e - T))
        if not a.exact and abs(near - T) <= SNAP_TO_CUT:
            if abs(near - T) > 1e-3:
                notes.append("moved from %s to the jump cut at %s" % (clock(T), clock(near)))
            T = near
        elif not a.exact:
            notes.append("%s is inside a take (no cut within %.2f s): the take splits there; check the join by ear"
                         % (clock(T), SNAP_TO_CUT))
        entry["after_src"] = round(src_at(segs, T, flat_d), 4)
        t0, gone = T, None
    flat_lufs = loudness(os.path.join(d, "audio.wav") if os.path.exists(os.path.join(d, "audio.wav"))
                         else os.path.join(d, "public", "input-video.mp4"))
    line_lufs = loudness(os.path.join(d, line["file"]))
    entry["gain_db"] = round(max(-30.0, min(20.0, flat_lufs - line_lufs)), 2) if flat_lufs and line_lufs else 0.0
    cl["inserts"] = [x for x in cl.get("inserts") or [] if x.get("id") != line["id"]] + [entry]
    write_json(clp, cl)
    try:
        new, delta = rebuild(d, a.name, cm, a, t0, gone, notes)
    except Fail:
        cl["inserts"] = [x for x in cl.get("inserts") or [] if x.get("id") != line["id"]]
        write_json(clp, cl)
        raise
    seg = next((c for c in new.get("segments", []) if c.get("insert") == line["id"]), None)
    line.update(status="placed", error=None, place={"at": seg["flat_start"] if seg else t0, "replace": rep})
    save_store(d, s)
    if line["mode"] == "voice" and seg:
        notes.insert(0, "voice line at %s to %s: the picture holds a frame there, so cover it with a full-frame cutaway "
                        "(B-roll, a site, a card) or the full screen in a tutorial" % (clock(seg["flat_start"]),
                                                                                      clock(seg["flat_end"])))
    emit(a, {"ok": True, "line": line, "notes": notes},
         "%s placed at %s (%+.2f s to the cut)\n%s" % (line["id"], clock(line["place"]["at"]), delta,
                                                       "\n".join("- " + n for n in notes)))


def op_unplace(a):
    d = video_dir(a.name)
    profile_cfg(d)
    s = load_store(d)
    line = get_line(s, a.line)
    clp, cmp_ = os.path.join(d, "cut-list.json"), os.path.join(d, "cut-map.json")
    cl, cm = read_json(clp, {}) or {}, read_json(cmp_, {}) or {}
    seg = next((c for c in cm.get("segments", []) if c.get("insert") == line["id"]), None)
    before = list(cl.get("inserts") or [])
    cl["inserts"] = [x for x in before if x.get("id") != line["id"]]
    if len(cl["inserts"]) == len(before):
        line.update(status="made" if line.get("file") else "draft", place=None)
        save_store(d, s)
        return emit(a, {"ok": True, "notes": ["%s was not in the cut" % line["id"]]}, "%s was not in the cut" % line["id"])
    if not cl["inserts"]:
        del cl["inserts"]
    write_json(clp, cl)
    notes = []
    t0 = float(seg["flat_end"]) if seg else 0.0
    gone = [float(seg["flat_start"]), float(seg["flat_end"])] if seg else None
    try:
        rebuild(d, a.name, cm, a, t0, gone, notes)
    except Fail:
        cl["inserts"] = before
        write_json(clp, cl)
        raise
    line.update(status="made", place=None)
    save_store(d, s)
    emit(a, {"ok": True, "notes": notes}, "%s is out of the cut\n%s" % (line["id"], "\n".join("- " + n for n in notes)))


def op_drop(a):
    d = video_dir(a.name)
    with store_lock(d):
        s = load_store(d)
        line = get_line(s, a.line)
        if line["status"] == "placed":
            raise Fail("%s is in the cut: unplace it first" % line["id"])
        if line["status"] == "making":
            raise Fail("%s is being made right now" % line["id"])
        for ext in ("mp4", "wav", "request.json"):
            p = os.path.join(d, "heygen", "%s.%s" % (line["id"], ext))
            if os.path.exists(p):
                os.remove(p)
        s["lines"] = [x for x in s["lines"] if x["id"] != line["id"]]
        save_store(d, s)
    emit(a, {"ok": True}, "dropped %s" % line["id"])


def covered(sb, start, end):
    if not isinstance(sb, dict):
        return None
    for b in sb.get("beats") or []:
        if not isinstance(b, dict) or not (is_num(b.get("in")) and is_num(b.get("out"))):
            continue
        full = b.get("type") in FULL_FRAME or (b.get("type") == "image" and b.get("frame") == "full")
        if full and b["in"] <= start + 0.05 and b["out"] >= end - 0.05:
            return b.get("id") or b.get("type")
    lay = sb.get("layout") or {}
    for r in lay.get("full") or []:
        if isinstance(r, list) and len(r) == 2 and is_num(r[0]) and r[0] <= start + 0.05 and (r[1] is None or r[1] >= end - 0.05):
            return "layout.full"
    return None


def op_lines(a):
    d = video_dir(a.name)
    s = load_store(d)
    cm = read_json(os.path.join(d, "cut-map.json"), {}) or {}
    sb = read_json(os.path.join(d, "storyboard.json"), None)
    cover = []
    for c in cm.get("segments", []):
        if c.get("insert") and c.get("mode") == "voice":
            cover.append({"line": c["insert"], "start": c["flat_start"], "end": c["flat_end"],
                          "covered_by": covered(sb, c["flat_start"], c["flat_end"])})
    out = {"ok": True, "lines": s["lines"], "choice": s.get("choice"), "cover": cover}
    if a.json:
        return emit(a, out)
    rows = []
    for ln in s["lines"]:
        q = ln.get("quote") or {}
        rows.append("%s [%s] %s: %s (%s)" % (ln["id"], ln["status"], ln["mode"], ln["text"][:70],
                                             "used %s credits" % ln["credits_used"] if ln.get("credits_used") is not None
                                             else "about %s credits" % q.get("credits")))
    for c in cover:
        rows.append("  %s voice %s-%s: %s" % (c["line"], clock(c["start"]), clock(c["end"]),
                                               "covered by %s" % c["covered_by"] if c["covered_by"] else "NOT covered yet"))
    emit(a, out, "\n".join(rows) or "no HeyGen lines yet")


def op_check(a):
    acct = account(refresh=True)
    print("HeyGen check: read only, nothing is generated or charged")
    print("\naccount\n  %s %s, plan %s, credits left %s" % (acct["me"].get("first_name"), acct["me"].get("last_name"),
                                                           acct.get("plan"), acct.get("credits")))
    print("\nyour avatars")
    for x in acct["avatars"]:
        print("  - %s [%s] %s (%s)" % (x["name"], x["type"], x["status"], x["id"]))
    print("\nyour voices (voice-only lines)")
    for x in acct["voices"]:
        print("  - %s, %s, %s (%s)" % (x["name"], x["language"], x["status"], x["id"]))
    twins = [x for x in usable(acct["avatars"]) if x.get("type") == "digital_twin"]
    print("\nverdict\n  %d digital twin look(s) and %d voice(s) ready" % (len(twins), len(usable(acct["voices"]))))
    sys.exit(0 if twins or acct["voices"] else 1)


def main():
    p = argparse.ArgumentParser(description="HeyGen lines for the pipeline (HubSpot's HeyGen license: the hubspot profile only), "
                                            "through the HeyGen CLI signed in as you.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="read only: your plan's credits, your avatars and voices")
    c = sub.add_parser("list", help="your avatars, voices and engines, and this video's choice")
    c.add_argument("name"); c.add_argument("--refresh", action="store_true"); c.add_argument("--json", action="store_true")
    c = sub.add_parser("use", help="this video's default: mode, avatar, voice, engine")
    c.add_argument("name"); c.add_argument("--mode"); c.add_argument("--avatar"); c.add_argument("--voice")
    c.add_argument("--engine"); c.add_argument("--motion", help="motion prompt for avatar lines; empty clears it")
    c.add_argument("--reference", help="Avatar V: the twin look whose motion a look borrows (same group); empty clears it")
    c.add_argument("--blink", choices=("on", "off"), help="Avatar V: HeyGen's more natural blinking")
    c.add_argument("--gestures", choices=("less", "default"), help="turbo: Avatar 6 Turbo's fewer, smaller gestures"); c.add_argument("--json", action="store_true")
    c = sub.add_parser("say", help="a new line (a draft with a credit quote; nothing is spent)")
    c.add_argument("name"); c.add_argument("text"); c.add_argument("--mode"); c.add_argument("--avatar")
    c.add_argument("--voice"); c.add_argument("--engine"); c.add_argument("--model"); c.add_argument("--motion"); c.add_argument("--reference")
    c.add_argument("--blink", choices=("on", "off")); c.add_argument("--gestures", choices=("less", "default"))
    c.add_argument("--at", type=float); c.add_argument("--replace"); c.add_argument("--json", action="store_true")
    c = sub.add_parser("mirror", help="a line from a recording: speech to speech in an instant voice, the avatar lip-syncs it (a draft with a quote)")
    c.add_argument("name"); c.add_argument("recording"); c.add_argument("--text", required=True, help="the words in it (captions)")
    c.add_argument("--voice", help="an instant voice (the profile's mirror_voice by default)"); c.add_argument("--avatar"); c.add_argument("--engine")
    c.add_argument("--start", type=float, help="seconds into the recording"); c.add_argument("--end", type=float); c.add_argument("--json", action="store_true")
    c = sub.add_parser("make", help="make a line with HeyGen (spends credits: needs --yes)")
    c.add_argument("name"); c.add_argument("line"); c.add_argument("--yes", action="store_true")
    c.add_argument("--timeout", type=int, default=1200); c.add_argument("--json", action="store_true")
    for op in ("place", "unplace"):
        c = sub.add_parser(op, help="put a made line into the cut" if op == "place" else "take a line out of the cut")
        c.add_argument("name"); c.add_argument("line"); c.add_argument("--input"); c.add_argument("--no-transcribe", action="store_true")
        c.add_argument("--json", action="store_true")
        if op == "place":
            c.add_argument("--at", type=float); c.add_argument("--replace"); c.add_argument("--exact", action="store_true")
    c = sub.add_parser("listen", help="a free voice-only take of a line before it's made (heygen-voice-1-turbo-free)")
    c.add_argument("name"); c.add_argument("line"); c.add_argument("--json", action="store_true")
    for op in ("drop", "lines"):
        c = sub.add_parser(op, help="delete a line that is not in the cut" if op == "drop" else "this video's lines")
        c.add_argument("name")
        if op == "drop":
            c.add_argument("line")
        c.add_argument("--json", action="store_true")
    a = p.parse_args()
    ops = {"check": op_check, "list": op_list, "use": op_use, "say": op_say, "mirror": op_mirror, "make": op_make, "place": op_place,
           "unplace": op_unplace, "drop": op_drop, "lines": op_lines, "listen": op_listen}
    try:
        ops[a.cmd](a)
    except Fail as e:
        if getattr(a, "json", False):
            print(json.dumps({"ok": False, "error": str(e)}))
        else:
            print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
