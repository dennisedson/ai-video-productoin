#!/usr/bin/env python3
"""costs.py: what a video has spent.

  python3 costs.py show NAME [--json]

HeyGen: the credits HeyGen charged for every clip made for the video (scenes and tests), from heygen/lines.json, and
the quote for the scenes still to make. Claude: the dollar figure Claude Code reports for every run on the video (the
studio's requests and chats, and the pipeline's cut, storyboard and YouTube stages), an estimate on a subscription.
videos/NAME/costs.json keeps a ledger, so a dropped clip or a rerun stage still counts, and "final": the real numbers
recorded when the video is closed. The price of a HeyGen credit, once given, is in videos/_heygen/price.json.
"""
import json, os, re, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, scenes

_lock = threading.Lock()
_seen = {}
TAIL = 1 << 20
STAGES = {"cut": "The cut", "storyboard": "The storyboard", "youtube": "The YouTube package", "music": "The music"}


def _path(name):
    return os.path.join(core.video_dir(name), "costs.json")


def _price_path():
    return os.path.join(core.videos_dir(), "_heygen", "price.json")


def price():
    p = (core._read(_price_path(), {}) or {}).get("usd_per_credit")
    return float(p) if isinstance(p, (int, float)) and p > 0 else None


def run_cost(path):
    """{usd, session, error} from the last JSON object in a claude -p --output-format json log, or None."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (st.st_mtime, st.st_size)
    hit = _seen.get(path)
    if hit and hit[0] == key:
        return hit[1]
    out = None
    try:
        with open(path, "rb") as f:
            if st.st_size > TAIL:
                f.seek(st.st_size - TAIL)
            text = f.read().decode("utf-8", "replace")
        for chunk in reversed([c for c in re.split(r"\n(?=\{)", "\n" + text.strip()) if c.strip().startswith("{")]):
            try:
                j = json.loads(chunk)
            except ValueError:
                continue
            if isinstance(j, dict) and isinstance(j.get("total_cost_usd"), (int, float)):
                out = {"usd": float(j["total_cost_usd"]), "session": str(j.get("session_id") or ""), "error": bool(j.get("is_error"))}
                break
    except OSError:
        pass
    _seen[path] = (key, out)
    return out


def _runs(name):
    d = os.path.join(core.video_dir(name), "studio", "jobs")
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith(".json"):
            continue
        m = core._read(os.path.join(d, f), None)
        if not isinstance(m, dict) or m.get("kind") not in ("request", "notes", "answers", "chat"):
            continue
        r = run_cost(os.path.join(d, f[:-5] + ".log"))
        if r:
            out.append({"id": m.get("id") or f[:-5], "label": "Chat" if m.get("kind") == "chat" else m.get("label") or "Claude run",
                        "at": m.get("started") or "", "usd": round(r["usd"], 4), "failed": r["error"] or m.get("exit") not in (0, None)})
    return out


def _stages(name, led):
    p = os.path.join(core.video_dir(name), "pipeline")
    changed = False
    for f in sorted(os.listdir(p)) if os.path.isdir(p) else []:
        m = re.match(r"^claude-([a-z0-9-]+)\.json$", f)
        r = m and run_cost(os.path.join(p, f))
        if not r:
            continue
        t = os.path.getmtime(os.path.join(p, f))
        key = r["session"] or "%s@%d" % (m.group(1), t)
        if key not in led:
            led[key] = {"stage": m.group(1), "usd": round(r["usd"], 4), "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(t)),
                        "failed": r["error"]}
            changed = True
    return changed


def _clips(name, led):
    lines = (core._read(os.path.join(core.video_dir(name), "heygen", "lines.json"), {}) or {}).get("lines") or []
    changed = False
    for l in lines:
        if not isinstance(l, dict) or not isinstance(l.get("credits_used"), (int, float)):
            continue
        key = l.get("heygen_id") or "%s@%s" % (l.get("id"), l.get("made") or "")
        row = {"line": l.get("id"), "credits": float(l["credits_used"]), "made": l.get("made") or "", "mode": l.get("mode"),
               "engine": l.get("engine"), "text": " ".join((l.get("text") or "").split())[:90]}
        if led.get(key) != row:
            led[key] = row
            changed = True
    return lines, changed


def summary(name):
    with _lock:
        c = core._read(_path(name), {}) or {}
        hl, sl = c.setdefault("heygen", {}), c.setdefault("stages", {})
        lines, ch1 = _clips(name, hl)
        ch2 = _stages(name, sl)
        if ch1 or ch2:
            core._write(_path(name), c)
    live = {l.get("heygen_id") or "%s@%s" % (l.get("id"), l.get("made") or "") for l in lines if isinstance(l, dict)}
    ms = scenes.make_state(name) if scenes.route(name) == "scenes" else None
    scene_of = {r["line"]: r["n"] for r in (ms or {}).get("rows", []) if r.get("line")}
    nkey = {r["key"]: r["n"] for r in (ms or {}).get("rows", [])}       # a line the cut uses for a beat (a mirrored "buh bye")
    for key, x in ((core._read(os.path.join(core.video_dir(name), "scenes-cut.json"), {}) or {}).get("scenes") or {}).items():
        for bt in (x.get("beats") or []) if isinstance(x, dict) else []:
            if bt.get("line") and key in nkey:
                scene_of.setdefault(bt["line"], nkey[key])
    clips = sorted(({**v, "what": "dropped" if k not in live else "scene %s" % scene_of[v["line"]] if v["line"] in scene_of else "not used"}
                    for k, v in hl.items()), key=lambda x: x["made"])
    unknown = [{"line": l["id"], "text": " ".join((l.get("text") or "").split())[:90]} for l in lines
               if isinstance(l, dict) and l.get("heygen_id") and l.get("credits_used") is None and l.get("status") not in ("making",)]
    making = [l["id"] for l in lines if isinstance(l, dict) and l.get("status") == "making"]
    runs = _runs(name) + [{"id": k, "label": "%s (pipeline)" % STAGES.get(v["stage"], v["stage"].capitalize()), "at": v["at"], "usd": v["usd"],
                           "failed": v.get("failed", False)} for k, v in sl.items()]
    runs.sort(key=lambda x: x["at"])
    credits = round(sum(x["credits"] for x in clips), 1)
    usd_claude = round(sum(x["usd"] for x in runs), 2)
    p = price()
    h_usd = round(credits * p, 2) if p else None
    return {"heygen": {"credits": credits, "clips": clips, "unknown": unknown, "making": making, "usd_per_credit": p, "usd": h_usd,
                       "to_make": round((ms or {}).get("credits") or 0, 1), "to_make_n": (ms or {}).get("to_make") or 0},
            "claude": {"usd": usd_claude, "runs": runs, "estimate": True},
            "final": c.get("final"), "total_usd": round(usd_claude + (h_usd or 0), 2) if p or not credits else None}


def short(name):
    try:
        s = summary(name)
    except (OSError, ValueError):
        return None
    f = s["final"] or {}
    return {"credits": s["heygen"]["credits"], "claude_usd": s["claude"]["usd"], "heygen_usd": s["heygen"]["usd"],
            "final": bool(f), "final_usd": f.get("total_usd")}


def _num(v, what):
    if v in (None, ""):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: a number, please" % what)
    if not 0 <= x < 1e6:
        raise ValueError("%s: between 0 and 1,000,000" % what)
    return x


def set_final(name, b):
    """Record the real numbers at the end: HeyGen's price per credit and the real Claude cost, when known."""
    p = _num(b.get("usd_per_credit"), "the price of a credit")
    real = _num(b.get("claude_usd"), "the real Claude cost")
    if p:
        core._write(_price_path(), {"usd_per_credit": p, "set": core.now()})
    s = summary(name)
    p = p or s["heygen"]["usd_per_credit"]
    h_usd = round(s["heygen"]["credits"] * p, 2) if p else None
    claude = real if real is not None else s["claude"]["usd"]
    final = {"at": core.now(), "heygen_credits": s["heygen"]["credits"], "usd_per_credit": p, "heygen_usd": h_usd,
             "claude_usd_estimate": s["claude"]["usd"], "claude_usd": real, "claude_is_estimate": real is None,
             "total_usd": round(claude + (h_usd or 0), 2) if p or not s["heygen"]["credits"] else None,
             "note": str(b.get("note") or "").strip()[:500]}
    with _lock:
        c = core._read(_path(name), {}) or {}
        c["final"] = final
        core._write(_path(name), c)
    return summary(name)


def text(name):
    s = summary(name)
    h, c = s["heygen"], s["claude"]
    out = ["%s: HeyGen %s credits%s, Claude about $%.2f (estimate)" % (name, h["credits"], " ($%.2f)" % h["usd"] if h["usd"] is not None else "", c["usd"])]
    if h["to_make_n"]:
        out.append("still to make: %d scene%s, about %s credits" % (h["to_make_n"], "s" if h["to_make_n"] > 1 else "", h["to_make"]))
    out += ["  %-8s %-10s %5s cr  %s" % (x["line"], x["what"], x["credits"], x["text"][:60]) for x in h["clips"]]
    out += ["  %-8s may have been charged: sent to HeyGen, never collected" % x["line"] for x in h["unknown"]]
    out += ["  $%6.2f  %s  %s" % (x["usd"], x["at"], x["label"]) for x in c["runs"]]
    if s["final"]:
        f = s["final"]
        out.append("final (%s): %s credits, Claude $%.2f%s%s" % (f["at"], f["heygen_credits"], f["claude_usd"] if f["claude_usd"] is not None else f["claude_usd_estimate"],
                                                               " (estimate)" if f["claude_is_estimate"] else "", ", total $%.2f" % f["total_usd"] if f["total_usd"] is not None else ""))
    return "\n".join(out)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="costs.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show"); s.add_argument("name"); s.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.isdir(core.video_dir(a.name)):
        print("no video %s" % a.name, file=sys.stderr)
        return 1
    print(json.dumps(summary(a.name), indent=1) if a.json else text(a.name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
