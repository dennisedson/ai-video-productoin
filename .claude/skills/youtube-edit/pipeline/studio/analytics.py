#!/usr/bin/env python3
"""analytics.py: how every published video is doing, for the studio's Analytics page.

The videos are the published entries in catalog/VIDEOS.md (yt published writes the link and date). Their numbers come
from the YouTube Analytics API (signed in once with Google; the refresh token is in the Keychain) and from Bitly
(the hsdev.fyi links in each video's youtube/links.tsv, the hubspot profile only). Each video's numbers are kept in
videos/_analytics/<name>.json (this Mac only, like the rest of videos/). Campaigns are tags Dennis puts on videos,
across series: catalog/campaigns.json (in git, so both Macs see them). Series come from video.json and the catalog.

  python3 analytics.py status
  python3 analytics.py client FILE.json          # the Google Cloud OAuth client (Desktop app) you downloaded
  python3 analytics.py pull [NAME]               # every published video, or one
  python3 analytics.py campaign "Title" NAME...  # make or set a campaign's videos
  python3 analytics.py show [--days 28]          # the overview as JSON
"""
import base64, datetime as dt, hashlib, json, os, re, secrets, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
CLIENT_ITEM, TOKEN_ITEM = "youtube-analytics-client", "youtube-analytics-token"
DAILY = ("views", "estimatedMinutesWatched", "averageViewDuration", "averageViewPercentage", "likes", "comments", "shares",
         "subscribersGained", "subscribersLost")
REACH = ("videoThumbnailImpressions", "videoThumbnailImpressionsClickRate")
TRAFFIC = {"ADVERTISING": "Ads", "ANNOTATION": "Annotations", "CAMPAIGN_CARD": "Campaign cards", "END_SCREEN": "End screens",
           "EXT_URL": "External sites", "HASHTAGS": "Hashtags", "NO_LINK_EMBEDDED": "Embedded, no link", "NO_LINK_OTHER": "Direct or unknown",
           "NOTIFICATION": "Notifications", "PLAYLIST": "Playlists", "PROMOTED": "Promoted", "RELATED_VIDEO": "Suggested videos",
           "SHORTS": "Shorts feed", "SOUND_PAGE": "Sound pages", "SUBSCRIBER": "Browse (subscribers)", "YT_CHANNEL": "Channel pages",
           "YT_OTHER_PAGE": "Other YouTube pages", "YT_PLAYLIST_PAGE": "Playlist pages", "YT_SEARCH": "YouTube search",
           "VIDEO_REMIXES": "Remixes", "LIVE_REDIRECT": "Live redirects", "IMMERSIVE_LIVE": "Immersive live", "PRODUCT_PAGE": "Product pages"}
_lock = threading.RLock()
_pending = {}                      # OAuth state -> (PKCE verifier, redirect, time)
_status = {"running": False, "started": 0, "last": None}


# ---- where things live ------------------------------------------------------------------------------------------
def store_dir():
    return os.path.join(core.videos_dir(), "_analytics")


def _store_path(name):
    core.video_dir(name)            # checks the name
    return os.path.join(store_dir(), name + ".json")


def load_store(name):
    return core._read(_store_path(name), {}) or {}


def _save_store(name, data):
    core._write(_store_path(name), data)


def _meta():
    return core._read(os.path.join(store_dir(), "_meta.json"), {}) or {}


def _save_meta(m):
    core._write(os.path.join(store_dir(), "_meta.json"), m)


def campaigns_path():
    return os.path.join(core.ROOT, "catalog", "campaigns.json")


# ---- the catalog: which videos are live ----------------------------------------------------------------------------
def video_id(url):
    m = re.search(r"(?:youtu\.be/|[?&]v=|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else ""


def catalog():
    """{name: {title, url, id, published, status, series, channel, length}} from catalog/VIDEOS.md."""
    try:
        text = open(os.path.join(core.ROOT, "catalog", "VIDEOS.md")).read()
    except OSError:
        return {}
    out = {}
    for m in re.finditer(r"<!-- video:([^ ]+) -->(.*?)<!-- /video:\1 -->", text, re.S):
        name, body = m.group(1), m.group(2)
        f = lambda k: (re.search(r"^- \*\*%s:\*\* (.*)$" % k, body, re.M) or [None, ""])[1].strip()
        t = re.search(r"^### (.+)$", body, re.M)
        slugline = f("Slug")
        ser = re.search(r"\*\*Series:\*\* ([^·\n]+)", slugline + " " + body)
        ch = re.search(r"\*\*Channel:\*\* ([^·\n]+)", slugline)
        url = f("YouTube")
        pub = re.match(r"\d{4}-\d{2}-\d{2}", f("Published") or "")
        out[name] = {"name": name, "title": t.group(1).strip() if t else name, "url": url if url.startswith("http") else "",
                     "id": video_id(url), "published": pub.group(0) if pub else "", "status": (f("Status").split() or [""])[0],
                     "series": [s.strip() for s in ser.group(1).split(",") if s.strip() and s.strip() != "none"] if ser else [],
                     "channel": ch.group(1).strip() if ch else "", "length": f("Length")}
    return out


def live_videos():
    """The published videos with a YouTube link, each with its series (catalog and video.json) and campaigns."""
    camp = load_campaigns()
    out = []
    for name, c in catalog().items():
        if c["status"] != "published" or not c["id"]:
            continue
        series = list(c["series"])
        if os.path.isdir(core.video_dir(name)):
            v = core.load_video(name)
            series += [s for s in v.get("series", []) if s not in series]
            c["profile"] = v.get("profile") or "hubspot"
            c["has_folder"] = True
        c["series"] = series
        c["campaigns"] = [x["title"] for x in camp if name in x.get("videos", [])]
        out.append(c)
    out.sort(key=lambda x: (x["published"], x["name"]), reverse=True)
    return out


# ---- campaigns ------------------------------------------------------------------------------------------------------
def load_campaigns():
    return (core._read(campaigns_path(), {}) or {}).get("campaigns", [])


def _save_campaigns(items):
    core._write(campaigns_path(), {"campaigns": sorted(items, key=lambda x: x["title"].lower())})


def save_campaign(title, videos=None, note=None, old_slug=None):
    title = " ".join(str(title or "").split())
    if not title:
        raise ValueError("a campaign needs a name")
    with _lock:
        items = load_campaigns()
        cur = next((x for x in items if x["slug"] == (old_slug or core.slug(title))), None)
        if cur is None:
            cur = {"slug": core.slug(title), "title": title, "videos": [], "note": ""}
            items.append(cur)
        cur["title"], cur["slug"] = title, core.slug(title)
        if videos is not None:
            for n in videos:
                core.video_dir(n)
            cur["videos"] = list(dict.fromkeys(videos))
        if note is not None:
            cur["note"] = str(note).strip()
        _save_campaigns(items)
        return cur


def tag_video(name, titles):
    """Put a video in exactly these campaigns (making any that don't exist yet)."""
    core.video_dir(name)
    want = {core.slug(t): " ".join(t.split()) for t in titles if str(t).strip()}
    with _lock:
        items = load_campaigns()
        for x in items:
            if x["slug"] in want and name not in x["videos"]:
                x["videos"].append(name)
            if x["slug"] not in want and name in x["videos"]:
                x["videos"].remove(name)
        for s, t in want.items():
            if not any(x["slug"] == s for x in items):
                items.append({"slug": s, "title": t, "videos": [name], "note": ""})
        _save_campaigns(items)


def delete_campaign(slug):
    with _lock:
        items = load_campaigns()
        if not any(x["slug"] == slug for x in items):
            raise KeyError(slug)
        _save_campaigns([x for x in items if x["slug"] != slug])


# ---- secrets: the Keychain (env vars for tests) ----------------------------------------------------------------------
def _kc_get(item):
    env = os.environ.get("YTA_" + item.upper().replace("-", "_"))
    if env is not None:
        return env
    try:
        return subprocess.run(["security", "find-generic-password", "-s", item, "-w"], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _kc_set(item, value):
    if "YTA_" + item.upper().replace("-", "_") in os.environ:
        os.environ["YTA_" + item.upper().replace("-", "_")] = value
        return
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", item, "-a", "youtube-analytics", "-w", value],
                       capture_output=True, text=True, timeout=20)
    if r.returncode:
        raise ValueError("couldn't save it in the Keychain: %s" % (r.stderr or "").strip())


def client():
    try:
        c = json.loads(_kc_get(CLIENT_ITEM) or "{}")
    except ValueError:
        return {}
    return c if c.get("client_id") and c.get("client_secret") else {}


def set_client(text):
    """The client JSON Google Cloud gives you (Desktop app): {"installed": {"client_id", "client_secret", ...}}."""
    try:
        j = json.loads(text)
    except ValueError:
        raise ValueError("that isn't the JSON file Google Cloud gives you for an OAuth client")
    j = j.get("installed") or j.get("web") or j
    if not (j.get("client_id") and j.get("client_secret")):
        raise ValueError("no client_id and client_secret in it: download the OAuth client (Desktop app) JSON again")
    _kc_set(CLIENT_ITEM, json.dumps({"client_id": j["client_id"], "client_secret": j["client_secret"]}))


def auth_status():
    m = _meta()
    return {"client": bool(client()), "signed_in": bool(_kc_get(TOKEN_ITEM)), "channel": m.get("channel", ""),
            "pulled": m.get("pulled", ""), "youtube": bool(m.get("youtube")), "error": m.get("error", ""), "running": _status["running"]}


# ---- Google sign-in (OAuth, installed app with PKCE, back to the studio's own address) ------------------------------
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"


def _token_url():
    return os.environ.get("YTA_TOKEN_URL", "https://oauth2.googleapis.com/token")


def _api():
    return os.environ.get("YTA_API", "https://youtubeanalytics.googleapis.com/v2")


def signin_url(redirect):
    c = client()
    if not c:
        raise ValueError("add the Google OAuth client first")
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with _lock:
        for k in [k for k, v in _pending.items() if time.time() - v[2] > 900]:
            _pending.pop(k)
        _pending[state] = (verifier, redirect, time.time())
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPE, "state": state,
        "access_type": "offline", "prompt": "consent select_account", "code_challenge": challenge, "code_challenge_method": "S256"})


def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read() or b"{}")
        except ValueError:
            j = {}
        raise ValueError("Google said no: %s" % (j.get("error_description") or j.get("error") or e.code))


def finish_signin(code, state):
    with _lock:
        p = _pending.pop(state or "", None)
    if not p:
        raise ValueError("that sign-in link is old or wasn't started here: try Sign in with Google again")
    c = client()
    j = _post_form(_token_url(), {"code": code, "client_id": c["client_id"], "client_secret": c["client_secret"],
                                  "redirect_uri": p[1], "grant_type": "authorization_code", "code_verifier": p[0]})
    if not j.get("refresh_token"):
        raise ValueError("Google gave no refresh token: remove the studio's access at myaccount.google.com/permissions and sign in again")
    _kc_set(TOKEN_ITEM, j["refresh_token"])
    _access["token"], _access["until"] = j.get("access_token", ""), time.time() + int(j.get("expires_in", 0)) - 60
    m = _meta(); m.pop("error", None); _save_meta(m)


def sign_out():
    if "YTA_" + TOKEN_ITEM.upper().replace("-", "_") in os.environ:
        os.environ["YTA_" + TOKEN_ITEM.upper().replace("-", "_")] = ""
    else:
        subprocess.run(["security", "delete-generic-password", "-s", TOKEN_ITEM], capture_output=True, timeout=20)
    _access["token"] = ""


_access = {"token": "", "until": 0}


def access_token():
    if _access["token"] and time.time() < _access["until"]:
        return _access["token"]
    rt, c = _kc_get(TOKEN_ITEM), client()
    if not rt or not c:
        raise ValueError("not signed in to YouTube yet: Analytics › Sign in with Google")
    j = _post_form(_token_url(), {"refresh_token": rt, "client_id": c["client_id"], "client_secret": c["client_secret"],
                                  "grant_type": "refresh_token"})
    _access["token"], _access["until"] = j["access_token"], time.time() + int(j.get("expires_in", 3600)) - 60
    return _access["token"]


class ApiError(ValueError):
    pass


def report(params):
    q = dict(params, ids="channel==MINE")
    req = urllib.request.Request(_api() + "/reports?" + urllib.parse.urlencode(q), headers={"Authorization": "Bearer " + access_token()})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = (json.loads(e.read() or b"{}").get("error") or {}).get("message", "")
        except ValueError:
            msg = ""
        raise ApiError("YouTube Analytics (%d): %s" % (e.code, msg or e.reason))
    except (urllib.error.URLError, OSError) as e:
        raise ApiError("YouTube Analytics: %s" % e)
    cols = [h["name"] for h in j.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in j.get("rows", []) or []]


# ---- pulling --------------------------------------------------------------------------------------------------------
def _bitly_token(profile):
    cfg = core._read(os.path.join(core.SK, "profiles", profile or "hubspot", "youtube.json"), {}) or {}
    item = (cfg.get("bitly") or {}).get("keychain")
    if not item:
        return ""
    tok = os.environ.get("BITLY_TOKEN")
    if tok is not None:
        return tok
    try:
        return subprocess.run(["security", "find-generic-password", "-s", item, "-w"], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _links(name):
    p = os.path.join(core.video_dir(name), "youtube", "links.tsv")
    rows = []
    if not os.path.isfile(p):
        return rows
    lines = open(p).read().splitlines()
    head = lines[0].split("\t") if lines else []
    for l in lines[1:]:
        r = dict(zip(head, l.split("\t")))
        if r.get("bitly", "").startswith("http"):
            key, _, where = r.get("key", "").partition(":")
            rows.append({"key": r.get("key", ""), "link": key, "where": {"desc": "description", "pinned": "pinned comment"}.get(where, where),
                         "label": r.get("label", ""), "bitly": r["bitly"]})
    return rows


def pull_bitly(name, profile):
    links = _links(name)
    tok = _bitly_token(profile) if links else ""
    if not links or not tok:
        return None
    api, out, err = os.environ.get("BITLY_API", "https://api-ssl.bitly.com/v4"), [], ""
    for l in links:
        bl = re.sub(r"^https?://", "", l["bitly"])
        req = urllib.request.Request("%s/bitlinks/%s/clicks?unit=day&units=-1" % (api, urllib.parse.quote(bl, safe="/")),
                                     headers={"Authorization": "Bearer " + tok})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read() or b"{}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            err = "Bitly: %s" % getattr(e, "code", e); continue
        days = {c["date"][:10]: c["clicks"] for c in j.get("link_clicks", []) if c.get("clicks")}
        out.append(dict(l, days=days, clicks=sum(days.values())))
    return {"pulled": core.now(), "links": out, "error": err}


def pull_video(v, youtube=True):
    """One video's numbers since it went live, into videos/_analytics/<name>.json (Bitly even before YouTube is signed in)."""
    name, vid = v["name"], v["id"]
    start = v["published"] or (dt.date.today() - dt.timedelta(days=365)).isoformat()
    base = {"startDate": start, "endDate": dt.date.today().isoformat(), "filters": "video==" + vid}
    st = load_store(name)
    st.update(video_id=vid, published=v["published"], title=v["title"])
    if youtube:
        _pull_youtube(st, base)
    if v.get("has_folder"):
        b = pull_bitly(name, v.get("profile"))
        if b is not None:
            st["bitly"] = b
    st["pulled"] = core.now()
    _save_store(name, st)
    return st


def _pull_youtube(st, base):
    rows = report(dict(base, dimensions="day", metrics=",".join(DAILY), sort="day"))
    daily = {r["day"]: {k: r.get(k, 0) for k in DAILY} for r in rows}
    try:
        for r in report(dict(base, dimensions="day", metrics=",".join(REACH), sort="day")):
            daily.setdefault(r["day"], {}).update(impressions=r.get("videoThumbnailImpressions") or 0, ctr=r.get("videoThumbnailImpressionsClickRate") or 0)
        st["reach"] = "api"
    except ApiError:
        st["reach"] = "manual"           # YouTube doesn't give this channel's impressions here: typed from YouTube Studio instead
    st["daily"] = [dict(daily[d], day=d) for d in sorted(daily)]
    st["traffic"] = [{"source": r["insightTrafficSourceType"], "label": TRAFFIC.get(r["insightTrafficSourceType"], r["insightTrafficSourceType"].replace("_", " ").title()),
                      "views": r.get("views", 0), "minutes": r.get("estimatedMinutesWatched", 0)}
                     for r in report(dict(base, dimensions="insightTrafficSourceType", metrics="views,estimatedMinutesWatched", sort="-views"))]
    try:
        st["retention"] = [[r["elapsedVideoTimeRatio"], r.get("audienceWatchRatio", 0), r.get("relativeRetentionPerformance")]
                           for r in report(dict(base, dimensions="elapsedVideoTimeRatio", metrics="audienceWatchRatio,relativeRetentionPerformance",
                                                audienceType="ORGANIC", sort="elapsedVideoTimeRatio"))]
    except ApiError:
        st["retention"] = st.get("retention", [])
    st["youtube_pulled"] = core.now()


def pull(only=None):
    """Every live video (or one). Returns {pulled: [...], failed: {name: why}}."""
    with _lock:
        if _status["running"]:
            raise ValueError("a pull is already running")
        _status["running"], _status["started"] = True, time.time()
    done, failed = [], {}
    try:
        vids = [v for v in live_videos() if not only or v["name"] == only]
        if only and not vids:
            raise ValueError("%s isn't published with a YouTube link in catalog/VIDEOS.md (yt published %s URL)" % (only, only))
        youtube = bool(_kc_get(TOKEN_ITEM) and client())
        for v in vids:
            try:
                pull_video(v, youtube); done.append(v["name"])
            except ApiError as e:
                failed[v["name"]] = str(e)
                if " (401)" in str(e) or " (403)" in str(e):
                    break
        m = _meta()
        m["pulled"], m["youtube"] = core.now(), youtube
        m["error"] = next(iter(failed.values()), "") if failed else ""
        _save_meta(m)
    except ValueError as e:
        m = _meta(); m["error"] = str(e); _save_meta(m)
        raise
    finally:
        _status["running"], _status["last"] = False, {"pulled": done, "failed": failed}
    return {"pulled": done, "failed": failed}


def pull_in_background(only=None):
    if _status["running"]:
        raise ValueError("a pull is already running")
    threading.Thread(target=lambda: _safe(pull, only), daemon=True).start()


def _safe(fn, *a):
    try:
        fn(*a)
    except Exception as e:        # the page shows the error from _meta
        print("analytics: %s" % e, file=sys.stderr, flush=True)


def autopull_loop(hour=7):
    """Once a day after `hour`, when signed in: the studio server runs this in a thread."""
    while True:
        try:
            m, now = _meta(), dt.datetime.now()
            last = m.get("pulled", "")
            if now.hour >= hour and not last.startswith(now.date().isoformat()) and not _status["running"]:
                _safe(pull)
        except Exception:
            pass
        time.sleep(1800)


def set_manual(name, impressions=None, ctr=None, note=None):
    """Impressions and their click-through rate from YouTube Studio, when the API doesn't give them."""
    with _lock:
        st = load_store(name); mm = st.setdefault("manual", {})
        for k, v in (("impressions", impressions), ("ctr", ctr)):
            if v is None:
                continue
            if v == "":
                mm.pop(k, None)
                continue
            x = float(v)
            if x < 0 or (k == "ctr" and x > 100):
                raise ValueError("impressions can't be negative, and CTR is a percent (0 to 100)")
            mm[k] = round(x, 2) if k == "ctr" else int(x)
        if note is not None:
            mm["note"] = str(note).strip()
        mm["at"] = core.now()
        _save_store(name, st)


# ---- adding up --------------------------------------------------------------------------------------------------------
def _cost(name):
    if not os.path.isdir(core.video_dir(name)):
        return None
    try:
        import costs
        c = costs.short(name)
    except Exception:
        return None
    if not c:
        return None
    if c.get("final") and c.get("final_usd") is not None:
        return float(c["final_usd"])
    return round((c.get("claude_usd") or 0) + (c.get("heygen_usd") or 0), 2) or None


def _since(days):
    return (dt.date.today() - dt.timedelta(days=int(days))).isoformat() if days else ""


def _numbers(v, since):
    st = load_store(v["name"])
    rows = [r for r in st.get("daily", []) if r.get("day", "") >= since]
    s = lambda k: sum(r.get(k) or 0 for r in rows)
    views, minutes = s("views"), s("estimatedMinutesWatched")
    pct_w = sum((r.get("averageViewPercentage") or 0) * (r.get("views") or 0) for r in rows)
    imp = s("impressions")
    clicks_imp = sum((r.get("impressions") or 0) * (r.get("ctr") or 0) for r in rows)
    man = st.get("manual") or {}
    if not imp and man.get("impressions") and (not since or (v.get("published") or "") >= since):
        imp, clicks_imp = man["impressions"], man["impressions"] * (man.get("ctr") or 0)
    bit = (st.get("bitly") or {}).get("links", [])
    clicks = sum(c for l in bit for d, c in (l.get("days") or {}).items() if d >= since)
    return {"views": views, "minutes": round(minutes, 1), "avg_view_s": round(minutes * 60 / views, 1) if views else None,
            "avg_pct": round(pct_w / views, 1) if views else None, "likes": s("likes"), "comments": s("comments"), "shares": s("shares"),
            "subs": s("subscribersGained") - s("subscribersLost"), "impressions": imp, "ctr": round(clicks_imp / imp, 2) if imp else None,
            "clicks": clicks, "has_bitly": bool(bit), "pulled": st.get("pulled", ""), "daily": rows}


def _total(rows):
    t = {k: sum(r[k] or 0 for r in rows) for k in ("views", "minutes", "likes", "comments", "shares", "subs", "impressions", "clicks")}
    t["minutes"] = round(t["minutes"], 1)
    t["avg_view_s"] = round(t["minutes"] * 60 / t["views"], 1) if t["views"] else None
    t["avg_pct"] = round(sum((r["avg_pct"] or 0) * r["views"] for r in rows) / t["views"], 1) if t["views"] else None
    t["ctr"] = round(sum((r["ctr"] or 0) * (r["impressions"] or 0) for r in rows) / t["impressions"], 2) if t["impressions"] else None
    costs_ = [r["cost"] for r in rows if r.get("cost") is not None]
    t["cost"] = round(sum(costs_), 2) if costs_ else None
    t["cost_views"] = sum(r["views"] for r in rows if r.get("cost") is not None)
    t["cost_per_1k"] = round(t["cost"] / t["cost_views"] * 1000, 2) if costs_ and t["cost_views"] else None
    t["videos"] = len(rows)
    return t


def _series_daily(rows, since):
    days = {}
    for r in rows:
        for d in r["daily"]:
            x = days.setdefault(d["day"], {"day": d["day"], "views": 0, "minutes": 0.0})
            x["views"] += d.get("views") or 0; x["minutes"] += d.get("estimatedMinutesWatched") or 0
    if since and days:
        cur, end = dt.date.fromisoformat(since), dt.date.today()
        while cur <= end:
            days.setdefault(cur.isoformat(), {"day": cur.isoformat(), "views": 0, "minutes": 0.0}); cur += dt.timedelta(days=1)
    return [dict(days[k], minutes=round(days[k]["minutes"], 1)) for k in sorted(days)]


def _row(v, since):
    n = _numbers(v, since)
    n["cost"] = _cost(v["name"])
    n["cost_per_1k"] = round(n["cost"] / n["views"] * 1000, 2) if n["cost"] is not None and n["views"] else None
    return dict({k: v.get(k) for k in ("name", "title", "url", "published", "series", "campaigns", "length", "channel")}, has_folder=bool(v.get("has_folder")), **n)


def _groups(rows, key, info):
    out = []
    for g in info:
        members = [r for r in rows if g["title"] in r[key]]
        t = _total(members)
        out.append(dict(g, total=t, names=[r["name"] for r in members]))
    return sorted(out, key=lambda g: -g["total"]["views"])


def overview(days=28):
    since = _since(days)
    vids = live_videos()
    rows = [_row(v, since) for v in vids]
    series_titles = list(dict.fromkeys(s for r in rows for s in r["series"]))
    series = _groups(rows, "series", [{"slug": core.slug(t), "title": t} for t in series_titles])
    camps = _groups(rows, "campaigns", [{"slug": c["slug"], "title": c["title"], "note": c.get("note", "")} for c in load_campaigns()])
    daily = _series_daily(rows, since)
    for r in rows:
        r["spark"] = [d.get("views") or 0 for d in r.pop("daily")][-60:]
    return {"days": days, "since": since, "auth": auth_status(), "total": _total(rows), "daily": daily, "videos": rows,
            "series": series, "campaigns": camps, "all_campaigns": [c["title"] for c in load_campaigns()]}


def video(name, days=28):
    v = next((x for x in live_videos() if x["name"] == name), None)
    if v is None:
        raise KeyError(name)
    since = _since(days)
    r = _row(v, since)
    st = load_store(name)
    r["daily"] = _series_daily([{"daily": r["daily"]}], since)
    r["lifetime"] = _row(v, "") if days else None
    if r["lifetime"]:
        r["lifetime"].pop("daily", None)
    r.update(traffic=st.get("traffic", []), retention=st.get("retention", []), manual=st.get("manual") or {}, reach=st.get("reach", ""),
             links=[dict({k: l[k] for k in ("link", "where", "label", "bitly")}, clicks=sum(c for d, c in (l.get("days") or {}).items() if d >= since))
                    for l in (st.get("bitly") or {}).get("links", [])])
    r["links"].sort(key=lambda l: -l["clicks"])
    r["all_campaigns"] = [c["title"] for c in load_campaigns()]
    return dict(r, days=days, since=since, auth=auth_status())


def group(kind, slug, days=28):
    o = overview(days)
    g = next((x for x in o["series" if kind == "series" else "campaigns"] if x["slug"] == slug), None)
    if g is None:
        if kind == "campaign":
            c = next((c for c in load_campaigns() if c["slug"] == slug), None)
            if c is None:
                raise KeyError(slug)
            g = {"slug": slug, "title": c["title"], "note": c.get("note", ""), "names": [], "total": _total([])}
        else:
            raise KeyError(slug)
    since = o["since"]
    rows = [x for x in o["videos"] if x["name"] in g["names"]]
    vids = {v["name"]: v for v in live_videos()}
    lines = [{"name": r["name"], "title": r["title"], "daily": _series_daily([{"daily": _numbers(vids[r["name"]], since)["daily"]}], since)} for r in rows]
    members = (next((c for c in load_campaigns() if c["slug"] == slug), {}) or {}).get("videos", []) if kind == "campaign" else g["names"]
    return dict(g, kind=kind, days=days, since=since, videos=rows, lines=lines, daily=_series_daily(
        [{"daily": _numbers(vids[n], since)["daily"]} for n in g["names"]], since), members=members,
        choices=[{"name": v["name"], "title": v["title"]} for v in vids.values()], auth=o["auth"])


# ---- command line -----------------------------------------------------------------------------------------------------
def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="analytics.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    s = sub.add_parser("client"); s.add_argument("file")
    s = sub.add_parser("pull"); s.add_argument("name", nargs="?")
    s = sub.add_parser("campaign"); s.add_argument("title"); s.add_argument("names", nargs="*")
    s = sub.add_parser("show"); s.add_argument("--days", type=int, default=28)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            s = auth_status()
            print("Google client: %s · signed in: %s · last pull: %s%s" % ("yes" if s["client"] else "no", "yes" if s["signed_in"] else "no",
                                                                        s["pulled"] or "never", " · error: " + s["error"] if s["error"] else ""))
            print("live videos: %d" % len(live_videos()))
        elif a.cmd == "client":
            set_client(open(a.file).read()); print("Google client saved in the Keychain (%s). Next: the studio's Analytics › Sign in with Google." % CLIENT_ITEM)
        elif a.cmd == "pull":
            r = pull(a.name)
            print("pulled %d video(s)%s" % (len(r["pulled"]), "".join("\n  %s: %s" % kv for kv in r["failed"].items())))
            if r["failed"]:
                sys.exit(1)
        elif a.cmd == "campaign":
            c = save_campaign(a.title, a.names or None); print("campaign %s: %s" % (c["title"], ", ".join(c["videos"]) or "no videos yet"))
        elif a.cmd == "show":
            print(json.dumps(overview(a.days), indent=1, ensure_ascii=False))
    except (KeyError, ValueError) as e:
        sys.exit(str(e).strip("'\""))


if __name__ == "__main__":
    main(sys.argv[1:])
