#!/usr/bin/env python3
"""conform.py: a finished video someone else made (any size, any frame rate) set on the profile's background as a 4K
16:9 master, so the profile's bookends and music can join it (render-mac.sh's conform step, in place of compose and
render, when render.json has "conform").

  python3 conform.py --project videos/<project> [--out FILE] [--still T [--still T ...]] [--res 1920x1080] [--range S E]

render.json:
  "conform": {"src": "public/input-video.mp4", "fps": 30, "margin": 0.05, "radius": 40, "shadow": true}
  src      the finished video (relative to the project); public/input-video.mp4 by default, so the hand-off bundle
           carries it
  fps      the master's frame rate (the bookends render at 30)
  margin   space around the video as a share of the frame's height (each side); the video keeps its aspect ratio
  radius   corner radius in pixels at 1080p (scaled with the frame)
The background is the profile's wash: the Deep Teal radial gradient and dot grain of the hubspot intro and thumbnail
(profiles/<profile>/profile.json "wash" overrides: {"inner": "#0A3A3C", "outer": "#042729", "dots": true}).

Writes <project>/output-4k.mp4 (3840x2160, H.264, BT.709 tags, AAC 48 kHz stereo); levels are left for the loudness
step. --still writes PNGs of the composite at those times (seconds) for review, without encoding the video.
"""
import argparse, json, os, subprocess, sys, tempfile

import numpy as np

SK = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ap = argparse.ArgumentParser()
ap.add_argument("--project", required=True)
ap.add_argument("--out")
ap.add_argument("--still", type=float, action="append", help="seconds: a review PNG of the composite (repeatable)")
ap.add_argument("--res", default="3840x2160", help="output size (1920x1080 for a draft)")
ap.add_argument("--range", type=float, nargs=2, metavar=("START", "END"), help="a draft of only this part of the video (seconds)")
a = ap.parse_args()

W = os.path.abspath(a.project.rstrip("/"))
R = json.load(open(os.path.join(W, "render.json")))
C = R.get("conform")
if C is None:
    sys.exit("render.json has no 'conform'")
S = (json.load(open(os.path.join(W, "storyboard.json"))) if os.path.isfile(os.path.join(W, "storyboard.json")) else {})
prof = S.get("profile") or "hubspot"
P = {}
pj = os.path.join(SK, "profiles", prof, "profile.json")
if os.path.isfile(pj):
    P = (json.load(open(pj)) or {}).get("wash") or {}
src = os.path.join(W, C.get("src", "public/input-video.mp4"))
if not os.path.isfile(src):
    sys.exit("no %s" % src)
OW, OH = (int(x) for x in a.res.split("x"))
k = OH / 1080.0
fps = int(C.get("fps", 30))
margin = float(C.get("margin", 0.05))
radius = int(round(float(C.get("radius", 40)) * k))


def probe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
                                   "-of", "json", path],
                                  capture_output=True, text=True, check=True).stdout)
    s = j["streams"][0]
    w, h = int(s["width"]), int(s["height"])
    rot = next((abs(int(float(d.get("rotation", 0)))) for d in s.get("side_data_list", []) if "rotation" in d),
               abs(int((s.get("tags") or {}).get("rotate", 0) or 0)))
    return (h, w) if rot in (90, 270) else (w, h)


def hexrgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def write_png(arr, path):
    """arr: HxWx3 or HxW uint8 -> PNG through ffmpeg (no PIL needed)."""
    h, w = arr.shape[:2]
    fmt = "rgb24" if arr.ndim == 3 else "gray"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", fmt, "-s", "%dx%d" % (w, h), "-i", "-",
                    "-frames:v", "1", path], input=np.ascontiguousarray(arr).tobytes(), check=True)


def background(path):
    inner, outer = hexrgb(P.get("inner", "#0A3A3C")), hexrgb(P.get("outer", "#042729"))
    y, x = np.mgrid[0:OH, 0:OW].astype(np.float32)
    # the intro's radial-gradient(1200px 900px at 72% 50%, inner 0%, outer 70%), centred for a video behind it
    d = np.sqrt(((x - OW * 0.5) / (1200 * k)) ** 2 + ((y - OH * 0.5) / (900 * k)) ** 2)
    t = np.clip(d / 0.70, 0, 1)[..., None]
    img = inner * (1 - t) + outer * t
    if P.get("dots", True):                              # the dot grain: 1.2 px dots every 36 px, faded out from the middle
        step, r = 36 * k, 1.25 * k
        fx, fy = (x % step) - step / 2, (y % step) - step / 2
        dot = np.clip(r + 0.5 - np.sqrt(fx ** 2 + fy ** 2), 0, 1)
        m = np.clip(1 - np.sqrt(((x - OW * 0.5) / (900 * k)) ** 2 + ((y - OH * 0.5) / (700 * k)) ** 2) / 0.75, 0, 1)
        a_ = (dot * m * 0.35 * 0.18)[..., None]
        img = img * (1 - a_) + np.array([245, 240, 238], np.float32) * a_
    write_png(np.clip(img + 0.5, 0, 255).astype(np.uint8), path)


def rounded(w, h, r, path, pad=0):
    """A white rounded rectangle on black, w x h, padded by pad on every side (for the shadow's blur)."""
    y, x = np.mgrid[0:h + 2 * pad, 0:w + 2 * pad].astype(np.float32)
    x, y = x - pad, y - pad
    cx, cy = np.clip(x, r, w - r), np.clip(y, r, h - r)
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    write_png((np.clip(r + 0.5 - d, 0, 1) * 255).astype(np.uint8), path)


vw, vh = probe(src)
bw, bh = OW - 2 * margin * OH, OH - 2 * margin * OH
s = min(bw / vw, bh / vh)
fw, fh = int(vw * s) // 2 * 2, int(vh * s) // 2 * 2
fx, fy = (OW - fw) // 2, (OH - fh) // 2
tmp = tempfile.mkdtemp(prefix="conform-")
bg, mask, sh = (os.path.join(tmp, n) for n in ("bg.png", "mask.png", "shadow.png"))
background(bg)
rounded(fw, fh, radius, mask)
pad = int(60 * k)
rounded(fw, fh, radius, sh, pad)
blur = max(1, int(28 * k))
off = int(14 * k)
fc = ("[0:v]format=rgb24[bg];"
      "[2:v]format=gray,gblur=sigma=%d,lut=y='val*0.55'[sa];"
      "color=c=black:s=%dx%d,format=rgb24[sk];[sk][sa]alphamerge[shadow];"
      "[bg][shadow]overlay=%d:%d[b1];"
      "[3:v]setpts=PTS-STARTPTS,fps=%d,scale=%d:%d:flags=lanczos,setsar=1,format=rgba[v];"
      "[1:v]format=gray,scale=%d:%d[m];[v][m]alphamerge[vr];"
      "[b1][vr]overlay=%d:%d:format=auto:shortest=1,format=yuv420p[out]") % (
    blur, fw + 2 * pad, fh + 2 * pad, fx - pad, fy - pad + off, fps, fw, fh, fw, fh, fx, fy)
st_ = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time", "-of", "json", src],
                                capture_output=True, text=True, check=True).stdout).get("streams", [])
vst = next((float(x.get("start_time") or 0) for x in st_ if x.get("codec_type") == "video"), 0.0)
ast = next((float(x.get("start_time") or 0) for x in st_ if x.get("codec_type") == "audio"), None)
amap = []
if ast is not None:                                       # the video starts at 0 (setpts); the audio moves with it
    fc += ";[3:a]atrim=start=%.4f,asetpts=PTS-STARTPTS[a]" % max(0.0, vst - ast)
    amap = ["-map", "[a]"]
if not C.get("shadow", True):
    fc = fc.replace("[bg][shadow]overlay=%d:%d[b1]" % (fx - pad, fy - pad + off), "[bg]null[b1]")
base = ["ffmpeg", "-y", "-v", "error"]
for img in (bg, mask, sh):                                # still images, looped at the master's rate
    base += ["-loop", "1", "-framerate", str(fps), "-i", img]

if a.still:
    for t in a.still:
        o = os.path.join(W, "review", "conform-%05.1f.png" % t)
        os.makedirs(os.path.dirname(o), exist_ok=True)
        subprocess.run(base + ["-ss", "%.3f" % t, "-i", src, "-filter_complex", fc.split(";[3:a]")[0], "-map", "[out]", "-frames:v", "1", o],
                       check=True)
        print("still: %s" % o)
    sys.exit(0)

out = a.out or os.path.join(W, "output-4k.mp4")
enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-g", str(fps), "-keyint_min", str(fps), "-pix_fmt", "yuv420p",
       "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
srcdur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                             capture_output=True, text=True, check=True).stdout.strip())
cut = []
if a.range:
    st, en = max(0.0, a.range[0]), min(srcdur, a.range[1])
    cut, srcdur = ["-ss", "%.3f" % st], en - st
subprocess.run(base + cut + ["-i", src, "-filter_complex", fc, "-map", "[out]"] + amap + ["-t", "%.3f" % srcdur] + enc +
               ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-movflags", "+write_colr+faststart", out], check=True)
print("conformed: %s (%dx%d at %d,%d in %dx%d, %d fps)" % (out, fw, fh, fx, fy, OW, OH, fps))
