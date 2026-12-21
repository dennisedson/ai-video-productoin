#!/usr/bin/env python3
"""import-render.py: bring a render from the home Mac back into its project after a hand-off.

  python3 import-render.py videos/NAME FILE.mp4|FOLDER [chapters.txt]

FILE is the finished video from the home Mac's videos/_render-outbox/NAME/ (dragged over by hand, e.g. through
Screen Sharing), or that whole folder: then its video with music when there is one, else its video, and everything
beside it (the no-music twin, MUSIC.md, chapters.txt) come along. A chapters.txt next to FILE comes along when not
named. After a good import the hand-off zip this Mac made (pipeline/bundle.out) is deleted. The video is checked (it opens, has picture
and sound, and lasts about as long as the composition plus any bookends), copied into the project and delivered to
render.json's "deliver" folder, as a local render would be. Exit 1 when the check fails.
"""
import json, os, re, shutil, subprocess, sys

if len(sys.argv) < 3:
    sys.exit(__doc__)
W = os.path.abspath(sys.argv[1].rstrip("/"))
src = os.path.abspath(os.path.expanduser(sys.argv[2]))
extra = []
if os.path.isdir(src):                                   # the outbox folder: the music version first, else the video
    vids = sorted(f for f in os.listdir(src) if f.lower().endswith((".mp4", ".mov")))
    if not vids:
        sys.exit("no video in %s" % src)
    pick = next((f for f in vids if f.endswith("-music.mp4")), None) or max(vids, key=lambda f: os.path.getsize(os.path.join(src, f)))
    extra = [os.path.join(src, f) for f in sorted(os.listdir(src))
             if f != pick and f != "chapters.txt" and f.lower().endswith((".mp4", ".mov", ".md"))]
    src = os.path.join(src, pick)
chap = os.path.abspath(os.path.expanduser(sys.argv[3])) if len(sys.argv) > 3 else os.path.join(os.path.dirname(src), "chapters.txt")
name = os.path.basename(W)
if not os.path.isfile(os.path.join(W, "render.json")):
    sys.exit("%s has no render.json (is this the right project?)" % W)
if not os.path.isfile(src):
    sys.exit("no such file: %s" % src)
cfg = json.load(open(os.path.join(W, "render.json")))

# ---- the check ------------------------------------------------------------------------------------------------------
pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                     "-of", "json", src], capture_output=True, text=True)
try:
    j = json.loads(pr.stdout or "{}")
except ValueError:
    j = {}
kinds = [s.get("codec_type") for s in j.get("streams", [])]
dur = float(j.get("format", {}).get("duration") or 0)
problems = []
if "video" not in kinds:
    problems.append("no picture")
if "audio" not in kinds:
    problems.append("no sound")
vid = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
expect = None
idx = os.path.join(W, "public", "index.html")
if os.path.isfile(idx):
    m = re.search(r'data-composition-id="[^"]*" data-start="0" data-duration="([0-9.]+)"', open(idx, errors="replace").read())
    if m:
        expect = float(m.group(1))
if expect and cfg.get("bookends"):
    expect += 3 + 15 - 0.1                                     # the 3 s sting and the 15 s end card, roughly
if expect and abs(dur - expect) > max(3.0, 0.03 * expect):
    problems.append("%.1f s long, expected about %.1f s (is it %s's render?)" % (dur, expect, name))
print("%s: %sx%s, %.1f s%s" % (os.path.basename(src), vid.get("width", "?"), vid.get("height", "?"), dur,
                                ", expected about %.1f s" % expect if expect else ""))
if problems:
    sys.exit("not imported: " + "; ".join(problems))

# ---- deliver --------------------------------------------------------------------------------------------------------
deliver = os.path.expanduser(cfg.get("deliver") or "~/Movies/YouTube Renders/%s" % cfg.get("name", name))
os.makedirs(deliver, exist_ok=True)
items = [src] + ([chap] if os.path.isfile(chap) else []) + extra
for f in items:
    for d in (W, deliver):
        dst = os.path.join(d, os.path.basename(f))
        if os.path.abspath(dst) != f:
            shutil.copyfile(f, dst)
print("DELIVERED\t%s" % deliver)
print("VIDEO\t%s" % os.path.basename(src))
bo = os.path.join(W, "pipeline", "bundle.out")             # the hand-off zip did its job
if os.path.isfile(bo):
    for line in open(bo):
        if line.startswith("BUNDLE\t"):
            z = line.split("\t", 1)[1].strip()
            if z.endswith("-render.zip") and os.path.isfile(z):
                os.remove(z); print("removed the hand-off zip %s" % z)
