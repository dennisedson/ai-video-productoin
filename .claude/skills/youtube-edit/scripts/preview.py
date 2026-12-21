#!/usr/bin/env python3
"""preview.py: the Checkpoint B preview, re-rendering only the frames that changed since the last one.

  python3 preview.py --project videos/<p>             review/preview.mp4 (and preview-nobookends.mp4 with bookends)
  python3 preview.py --project videos/<p> --dry-run   what would be re-rendered, nothing else
  python3 preview.py --project videos/<p> --full      re-render every frame (and start the cache over)
  python3 preview.py --project videos/<p> --adopt review/preview-nobookends.mp4
                      seed the cache with a full draft render made from public/ as it is now (no render)

A full draft preview of a 5-minute video is ~8,000 frames of Chrome capture, 30 to 70 minutes on one worker. After a
note, most of those frames are the same pictures as before, often only moved in time (a pause trimmed in scene 5
moves scenes 6 on). So each run:

1. Fingerprints every frame of public/ without rendering it (frame-states.mjs: the GSAP timeline seeked frame by
   frame in headless Chrome, the stage's state hashed; asset files by their contents) and reads the pictures of the
   videos under each frame (public/*.mp4 at 64x36, compared in 4x4 blocks so a re-encode's noise passes and a moved
   mouth or a changed word does not).
2. Lines those frames up against the last preview's (work/preview-cache/): the same state over the same pictures is
   the same frame, at any offset. What lines up is copied from the last render without re-encoding (whole frames from
   a keyframe on); the rest is rendered with `hyperframes render --start/--end`, at draft quality, one worker. Gaps
   shorter than --merge seconds between two renders are rendered too (a render costs ~20 s to start).
3. Joins the pieces, lays the composition's sound under them (mixed from its <video data-has-audio> and <audio>
   elements, as HyperFrames does), and writes review/preview.mp4 (one re-encode, so every player takes it). With
   render.json "bookends" and their clips (bookends.py --preview), the main video is review/preview-nobookends.mp4 and
   preview.mp4 has the sting cut in at intro.at, the video resuming at intro.resume and the end card after.
4. Keeps the new cache: the first-generation render pieces (never re-encoded), each frame's fingerprint and pictures.

The cache starts over (a full render) when the look under every frame changes: the page's CSS, fonts or vendor
scripts, the HyperFrames version, the size or the frame rate. work/preview-cache/last.json lists what was rendered
(seconds on the preview's main clock), for the write-up and for checks that only need to look at the changed parts.
"""
import argparse, difflib, glob, hashlib, json, os, re, shutil, subprocess, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SW, SH, TOL = 64, 36, 2.5            # picture fingerprint size; block-mean tolerance (re-encode noise peaks ~0.9)
CACHE_VERSION = 1
MEDIA_EXT = (".mp4", ".mov", ".webm", ".m4v", ".mkv", ".mp3", ".wav", ".m4a", ".aac", ".ogg")


def log(*a):
    print(*a, flush=True)


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise SystemExit("failed: %s\n%s" % (" ".join(map(str, cmd[:6])) + " ...", (r.stderr or r.stdout)[-2500:]))
    return r.stdout


def sha1_file(p, bs=1 << 20):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(bs), b""):
            h.update(b)
    return h.hexdigest()


def probe_video(p):
    out = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=nb_read_packets,r_frame_rate,width,height,has_b_frames,codec_name", "-of", "json", p]))["streams"][0]
    num, den = out["r_frame_rate"].split("/")
    return {"frames": int(out["nb_read_packets"]), "fps": float(num) / float(den), "w": out["width"], "h": out["height"],
            "bframes": int(out.get("has_b_frames") or 0), "codec": out["codec_name"]}


def keyframes(p):
    rows = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=flags", "-of", "csv=p=0", p]).split()
    return [i for i, f in enumerate(rows) if f.startswith("K")]


# ---------------------------------------------------------------- hyperframes
def hf_cmd():
    """The HyperFrames CLI: HYPERFRAMES_BIN, else the newest copy in npx's cache, else npx."""
    if os.environ.get("HYPERFRAMES_BIN"):
        return os.environ["HYPERFRAMES_BIN"].split()
    best = None
    for pj in glob.glob(os.path.expanduser("~/.npm/_npx/*/node_modules/hyperframes/package.json")):
        m = os.path.getmtime(pj)
        if best is None or m > best[0]:
            best = (m, os.path.join(os.path.dirname(pj), "bin", "hyperframes.mjs"))
    if best and os.path.isfile(best[1]):
        return ["node", best[1]]
    return ["npx", "--yes", "hyperframes"]


def hf_version(cmd):
    if cmd[0] == "node":
        try:
            return json.load(open(os.path.join(os.path.dirname(os.path.dirname(cmd[1])), "package.json")))["version"]
        except Exception:
            pass
    r = subprocess.run(cmd + ["--version"], capture_output=True, text=True)
    m = re.findall(r"\d+\.\d+\.\d+", r.stdout)
    return m[-1] if m else "unknown"


# ---------------------------------------------------------------- fingerprints
def asset_hashes(pub):
    """{relative path: sha1} for every file but the videos and sounds (those are compared by picture)."""
    out = {}
    for root, dirs, files in os.walk(pub):
        dirs[:] = [d for d in dirs if d not in ("renders", "snapshots", ".hyperframes") and not d.startswith("work-")]
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, pub).replace(os.sep, "/")
            if f.lower().endswith(MEDIA_EXT) or rel == "index.html":
                continue
            out[rel] = sha1_file(p)[:16]
    return out


def global_key(pub, hashes, hfv, fps, size, quality):
    """What every frame depends on: the page's CSS, fonts, vendor scripts and the renderer."""
    html = open(os.path.join(pub, "index.html")).read()
    h = hashlib.sha1()
    for s in re.findall(r"<style[^>]*>(.*?)</style>", html, re.S):
        h.update(s.encode())
    for rel in sorted(hashes):
        if rel.startswith(("fonts/", "vendor/")) or rel.endswith((".css", ".js", ".mjs")):
            h.update(("%s=%s;" % (rel, hashes[rel])).encode())
    h.update(("hf=%s fps=%s size=%s q=%s v=%d" % (hfv, fps, size, quality, CACHE_VERSION)).encode())
    return h.hexdigest()


def frame_states(pub, hashes, out):
    hp = out + ".hashes.json"
    json.dump(hashes, open(hp, "w"))
    run(["node", os.path.join(HERE, "frame-states.mjs"), "--public", pub, "--out", out, "--hashes", hp])
    return json.load(open(out))


def strips(path, cache_dir, upto=None):
    """The video's frames at 64x36 grey (the first `upto` at least), cached by the file's size and time."""
    st = os.stat(path)
    key = hashlib.sha1(("%s|%d|%d" % (os.path.abspath(path), st.st_size, int(st.st_mtime))).encode()).hexdigest()[:20]
    cp = os.path.join(cache_dir, "strips", key + ".npy")
    whole = cp + ".whole"
    if os.path.isfile(cp):
        a = np.load(cp)
        if os.path.isfile(whole) or (upto is not None and len(a) >= upto):
            return a
    os.makedirs(os.path.dirname(cp), exist_ok=True)
    vf = "scale=%d:%d:flags=area,format=gray" % (SW, SH)
    lim = ["-frames:v", str(int(upto))] if upto else []
    raw = None
    for hw in (["-hwaccel", "videotoolbox"], []) if sys.platform == "darwin" else ([],):
        r = subprocess.run(["ffmpeg", "-v", "error"] + hw + ["-i", path, "-map", "0:v:0", "-vf", vf] + lim + ["-f", "rawvideo", "-"],
                           capture_output=True)
        if r.returncode == 0 and r.stdout:
            raw = r.stdout
            break
    if raw is None:
        raise SystemExit("could not decode %s" % path)
    a = np.frombuffer(raw, np.uint8).reshape(-1, SH, SW)
    np.save(cp, a)
    if not upto or len(a) < upto:
        open(whole, "w").close()
    for old in glob.glob(os.path.join(cache_dir, "strips", "*.npy")):      # keep the strips folder small
        if old != cp and time.time() - os.path.getmtime(old) > 3 * 86400:
            os.remove(old)
            if os.path.isfile(old + ".whole"):
                os.remove(old + ".whole")
    return a


def media_pictures(states, pub, cache_dir):
    """[frames, videos, 36, 64]: the picture of each video under each frame (zeros while it is off)."""
    from concurrent.futures import ThreadPoolExecutor
    N, V = states["frames"], len(states["videos"])
    out = np.zeros((N, V, SH, SW), np.uint8)
    med = np.array(states["media"], dtype=np.int64).reshape(N, V) if N else np.zeros((0, V), np.int64)
    fps = states["fps"]
    jobs = []
    for v, info in enumerate(states["videos"]):
        p = os.path.join(pub, info["src"])
        if not os.path.isfile(p):
            raise SystemExit("video %s (%s) is missing" % (info["id"], p))
        vfps = probe_video(p)["fps"]
        idx = med[:, v]
        fidx = np.floor(idx * (vfps / fps) + 1e-6).astype(np.int64)
        jobs.append((v, p, idx >= 0, fidx, int(fidx.max()) + 2 if len(fidx) else 1))
    with ThreadPoolExecutor(max_workers=max(1, len(jobs))) as ex:        # one ffmpeg per video, side by side
        got = list(ex.map(lambda j: strips(j[1], cache_dir, j[4]), jobs))
    for (v, p, on, fidx, _), s in zip(jobs, got):
        out[on, v] = s[np.clip(fidx, 0, len(s) - 1)[on]]
    return out, med


def block_diff(a, b):
    """Largest 4x4-block mean difference per frame and video: a, b [n, V, 36, 64] uint8 -> [n, V]."""
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)).astype(np.float32)
    n, V = d.shape[:2]
    d = d.reshape(n, V, SH // 4, 4, SW // 4, 4).mean(axis=(3, 5))
    return d.max(axis=(2, 3))


# ---------------------------------------------------------------- matching
def candidate_offsets(dom_old, dom_new):
    """Offsets (old index - new index) worth trying: where runs of equal states line up, at both ends of each run."""
    def runs(seq):
        out, i = [], 0
        while i < len(seq):
            j = i
            while j < len(seq) and seq[j] == seq[i]:
                j += 1
            out.append((seq[i], i, j))
            i = j
        return out
    ro, rn = runs(dom_old), runs(dom_new)
    sm = difflib.SequenceMatcher(None, [r[0] for r in ro], [r[0] for r in rn], autojunk=False)
    offs = {0}
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            (_, o0, o1), (_, n0, n1) = ro[a + k], rn[b + k]
            offs.add(o0 - n0)
            offs.add(o1 - n1)
    return sorted(offs)


def match_frames(dom_old, pic_old, med_old, dom_new, pic_new, med_new, max_offsets=400):
    """For each new frame, the old frame that renders the same (index), or -1."""
    N, M = len(dom_new), len(dom_old)
    if not N or not M:
        return np.full(N, -1, np.int64)
    ids = {}
    do = np.array([ids.setdefault(h, len(ids)) for h in dom_old], np.int64)
    dn = np.array([ids.setdefault(h, len(ids)) for h in dom_new], np.int64)
    offs = candidate_offsets(dom_old, dom_new)
    if len(offs) > max_offsets:                      # too many to try: keep the ones under the most equal states
        def agree(o):
            i0, i1 = max(0, -o), min(N, M - o)
            return int((do[i0 + o:i1 + o] == dn[i0:i1]).sum()) if i1 > i0 else 0
        offs = sorted(offs, key=agree, reverse=True)[:max_offsets]
    ok = {}
    for o in offs:
        i0, i1 = max(0, -o), min(N, M - o)
        if i1 <= i0:
            continue
        good = np.zeros(N, bool)
        same = do[i0 + o:i1 + o] == dn[i0:i1]
        same &= np.all((med_old[i0 + o:i1 + o] >= 0) == (med_new[i0:i1] >= 0), axis=1)
        idx = np.flatnonzero(same)
        for c in range(0, len(idx), 2000):           # pictures only where the states agree
            k = idx[c:c + 2000]
            dd = block_diff(pic_old[k + i0 + o], pic_new[k + i0])
            on = med_new[k + i0] >= 0
            fine = np.all((dd <= TOL) | ~on, axis=1)
            good[k[fine] + i0] = True
        if good.any():
            ok[o] = good
    out = np.full(N, -1, np.int64)
    cur = None
    for i in range(N):
        if cur is not None and cur in ok and ok[cur][i]:
            out[i] = i + cur
            continue
        cur = None
        for o in sorted(ok, key=lambda o: abs(o - (out[i - 1] - (i - 1) if i and out[i - 1] >= 0 else 0))):
            if ok[o][i]:
                cur = o
                out[i] = i + o
                break
    return out


# ---------------------------------------------------------------- planning
def old_frame_map(cache):
    """Cache frame -> (segment index, frame in its chunk); plus which cache frames can start a copy."""
    seg_of, starts = [], set()
    for si, s in enumerate(cache["segments"]):
        ch = cache["chunks"][s["file"]]
        keys = set(ch["keys"])
        for k in range(s["n"]):
            f = s["start"] + k
            if f in keys:
                starts.add(len(seg_of))
            seg_of.append((si, f))
    return seg_of, starts


def plan(match, cache, merge_frames, min_copy=15):
    """Pieces in new-frame order: ("copy", i0, i1, j0) or ("render", i0, i1)."""
    N = len(match)
    seg_of, starts = old_frame_map(cache) if cache else ([], set())
    bfr = {f: c.get("bframes", 0) for f, c in (cache or {}).get("chunks", {}).items()}
    copies, i = [], 0
    while i < N:
        if match[i] < 0:
            i += 1
            continue
        o = match[i] - i
        j = i
        while j < N and match[j] >= 0 and match[j] - j == o:
            j += 1
        # inside [i, j): a copy starts on a keyframe of the old render and stays inside one of its segments
        k = i
        while k < j:
            while k < j and (k + o) not in starts:
                k += 1
            if k >= j:
                break
            si = seg_of[k + o][0]
            e = k + 1
            while e < j and seg_of[e + o][0] == si:
                e += 1
            seg_end = e + o >= len(seg_of) or seg_of[e + o][0] != si
            if not seg_end and bfr.get(cache["segments"][si]["file"]):   # B-frames: end on a keyframe
                while e > k and (e + o) not in starts:
                    e -= 1
            if e - k >= min_copy:
                copies.append((k, e, k + o))
            k = max(e, k + 1)
        i = j
    copies.sort()
    pieces, pos = [], 0
    for c in copies:
        if c[0] > pos:
            pieces.append(("render", pos, c[0]))
        pieces.append(("copy",) + c)
        pos = c[1]
    if pos < N:
        pieces.append(("render", pos, N))
    # a short copy between two renders costs more than it saves: render through it
    merged = [list(p) for p in pieces]
    changed = True
    while changed:
        changed = False
        for k in range(1, len(merged) - 1):
            p = merged[k]
            if p[0] == "copy" and merged[k - 1][0] == "render" and merged[k + 1][0] == "render" and p[2] - p[1] < merge_frames:
                merged[k - 1:k + 2] = [["render", merged[k - 1][1], merged[k + 1][2]]]
                changed = True
                break
    out = []
    for p in merged:                                   # join neighbouring renders
        if out and p[0] == "render" and out[-1][0] == "render":
            out[-1][2] = p[2]
        else:
            out.append(p)
    return [tuple(p) for p in out]


# ---------------------------------------------------------------- a window to render
def window_public(pub, t0, t1, fps, dst, pad=1.0):
    """A copy of public/ for rendering [t0, t1): the same page, each video cut down (losslessly, frame exact) to the
    part the window shows; the element starts at most `pad` before the window and its data-media-start is moved to match,
    so every frame inside the window shows the same picture. HyperFrames decodes every frame of every video before
    it renders (minutes for a 4-minute flat cut); a window needs a few seconds of each."""
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    with open(os.path.join(pub, "index.html")) as f:
        html = f.read()
    vids = {}
    for root, dirs, files in os.walk(pub):
        dirs[:] = [d for d in dirs if d not in ("renders", "snapshots", ".hyperframes") and not d.startswith("work-")]
        rel_root = os.path.relpath(root, pub)
        os.makedirs(os.path.join(dst, rel_root), exist_ok=True)
        for fn in files:
            rel = os.path.normpath(os.path.join(rel_root, fn))
            if rel == "index.html":
                continue
            s, d = os.path.join(root, fn), os.path.join(dst, rel)
            if fn.lower().endswith((".mp4", ".mov", ".webm", ".m4v", ".mkv")) and re.search(r'<video\b[^>]*\bsrc="(\./)?%s"' % re.escape(rel.replace(os.sep, "/")), html):
                continue                                   # replaced by its window below
            try:
                os.link(s, d)
            except OSError:
                shutil.copy2(s, d)
    os.makedirs(os.path.join(dst, "win"), exist_ok=True)

    def fix(m):
        tag = m.group(0)
        g = lambda k: (re.search(r'\b%s="([^"]*)"' % k, tag) or [None, None])[1]
        src = g("src")
        if not src or not os.path.isfile(os.path.join(pub, src)):
            return tag
        s = float(g("data-start") or 0)
        du = g("data-duration")
        end = s + float(du) if du else float("inf")
        ms = float(g("data-playback-start") or g("data-media-start") or 0)
        r = float(g("data-playback-rate") or 1) or 1
        a, b = max(t0, s), min(t1, end)
        if b <= a:
            a, b = t0, t0 + 1.0 / fps
        p = os.path.join(pub, src)
        vfps = probe_video(p)["fps"]
        fdur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip() or 0)
        a0 = max(s, a - pad)                           # the element now starts here (before the window: nothing shows)
        m0 = int(max(0.0, ms + (a0 - s) * r) * vfps + 1e-6) / vfps
        m1 = min(fdur, ms + (b - s) * r + pad)
        name = "win/%s-%d.mp4" % (re.sub(r"[^A-Za-z0-9_-]", "_", g("id") or "video"), len(vids))
        vids[name] = 1
        tags = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                               "stream=pix_fmt,color_space,color_primaries,color_transfer,color_range", "-of", "json", p]))["streams"][0]
        col = []
        for k, flag in (("color_space", "-colorspace"), ("color_primaries", "-color_primaries"), ("color_transfer", "-color_trc"), ("color_range", "-color_range")):
            if tags.get(k) and tags[k] != "unknown":
                col += [flag, tags[k]]
        has_a = "audio" in run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", p])
        run(["ffmpeg", "-v", "error", "-y", "-ss", "%.6f" % m0, "-i", p, "-t", "%.6f" % max(1.0 / vfps, m1 - m0), "-map", "0:v:0"] +
            (["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k"] if has_a else []) +
            ["-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", tags.get("pix_fmt") or "yuv420p"] + col +
            [os.path.join(dst, name)])
        ms2 = ms + (a0 - s) * r - m0                   # media time at t is unchanged: ms2 + (t - a0) r = ms + (t - s) r - m0
        tag = re.sub(r'\bsrc="[^"]*"', 'src="%s"' % name, tag)
        tag = re.sub(r'\sdata-(playback-start|media-start)="[^"]*"', "", tag)
        tag = re.sub(r'\bdata-start="[^"]*"', 'data-start="%.6f"' % a0, tag)
        if du:
            tag = re.sub(r'\bdata-duration="[^"]*"', 'data-duration="%.6f"' % (end - a0), tag)
        return tag.replace("<video", '<video data-media-start="%.6f"' % ms2, 1)
    html = re.sub(r"<video\b[^>]*>", fix, html)
    with open(os.path.join(dst, "index.html"), "w") as f:
        f.write(html)
    return dst


# ---------------------------------------------------------------- audio
def mix_audio(pub, N, fps, out):
    """The composition's sound as HyperFrames plays it: each <video data-has-audio> and <audio> at its time."""
    with open(os.path.join(pub, "index.html")) as f:
        html = f.read()
    dur = N / fps
    srcs = []
    for tag in re.findall(r"<(?:video|audio)\b[^>]*>", html):
        is_audio = tag.startswith("<audio")
        if not is_audio and 'data-has-audio="true"' not in tag:
            continue
        if re.search(r'\bdata-audio-muted="(true|1)"', tag) or (is_audio and re.search(r"\smuted\b", tag)):
            continue
        g = lambda k: (re.search(r'\b%s="([^"]*)"' % k, tag) or [None, None])[1]
        src = g("src")
        if not src or not os.path.isfile(os.path.join(pub, src)):
            continue
        st = float(g("data-start") or 0)
        du = float(g("data-duration")) if g("data-duration") else None
        ms = float(g("data-playback-start") or g("data-media-start") or 0)
        rate = float(g("data-playback-rate") or 1)
        vol = float(g("data-volume") or 1)
        srcs.append((os.path.join(pub, src), st, du, ms, rate, vol))
    if not srcs:
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "%.6f" % dur, out])
        return 0
    cmd, fil = ["ffmpeg", "-v", "error", "-y"], []
    for k, (p, st, du, ms, rate, vol) in enumerate(srcs):
        cmd += ["-i", p]
        tr = "atrim=start=%.6f%s" % (ms, (":duration=%.6f" % (du * rate)) if du else "")
        tempo = (",atempo=%.6f" % rate) if abs(rate - 1) > 1e-6 else ""
        d = int(round(st * 1000))
        fil.append("[%d:a:0]%s,asetpts=PTS-STARTPTS%s,aformat=sample_rates=48000:channel_layouts=stereo,volume=%.4f,adelay=%d|%d[a%d]"
                   % (k, tr, tempo, vol, d, d, k))
    fil.append("%samix=inputs=%d:normalize=0:dropout_transition=0,apad,atrim=end=%.6f[out]" % ("".join("[a%d]" % k for k in range(len(srcs))), len(srcs), dur))
    run(cmd + ["-filter_complex", ";".join(fil), "-map", "[out]", "-c:a", "pcm_s16le", out])
    return len(srcs)


# ---------------------------------------------------------------- encoding
def encoder_args():
    encs = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if "h264_videotoolbox" in encs:
        return ["-c:v", "h264_videotoolbox", "-b:v", "5M", "-profile:v", "high"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]


def splice_bookends(main, W, R, fps, out):
    B = (R or {}).get("bookends") or {}
    clip = lambda k: next((p for p in (os.path.join(W, "bookends", "%s-preview.mp4" % k), os.path.join(W, "review", "%s-preview.mp4" % k)) if os.path.isfile(p)), None)
    intro, outro = (clip("intro") if B.get("intro") else None), (clip("outro") if B.get("outro") else None)
    if not intro and not outro:
        return False
    md = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", main]).strip())
    inputs, parts, fil, k = [main], [], [], 0
    norm = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=%d,format=yuv420p,setsar=1" % fps
    F = 0.012

    def main_part(a, b):
        nonlocal k
        fil.append("[0:v]trim=start=%.6f:end=%.6f,setpts=PTS-STARTPTS,%s[v%d]" % (a, b, norm, k))
        fil.append("[0:a]atrim=start=%.6f:end=%.6f,asetpts=PTS-STARTPTS,afade=t=in:d=%.3f,afade=t=out:st=%.6f:d=%.3f[a%d]" % (a, b, F, max(0, b - a - F), F, k))
        parts.append(k)
        k += 1

    def clip_part(p):
        nonlocal k
        inputs.append(p)
        n = len(inputs) - 1
        has_a = "audio" in run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", p])
        d = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip())
        fil.append("[%d:v]setpts=PTS-STARTPTS,%s[v%d]" % (n, norm, k))
        if has_a:
            fil.append("[%d:a]asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo[a%d]" % (n, k))
        else:
            fil.append("anullsrc=r=48000:cl=stereo,atrim=end=%.6f[a%d]" % (d, k))
        parts.append(k)
        k += 1

    end = md
    if outro and B["outro"].get("after") is not None:
        end = min(md, float(B["outro"]["after"]))
    if intro:
        at = float(B["intro"]["at"])
        res = float(B["intro"].get("resume", at))
        main_part(0, at)
        clip_part(intro)
        main_part(res, end)
    else:
        main_part(0, end)
    if outro:
        clip_part(outro)
    fil.append("%sconcat=n=%d:v=1:a=1[v][a]" % ("".join("[v%d][a%d]" % (p, p) for p in parts), len(parts)))
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for p in inputs:
        cmd += ["-i", p]
    run(cmd + ["-filter_complex", ";".join(fil), "-map", "[v]", "-map", "[a]"] + encoder_args() +
        ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return True


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--full", action="store_true", help="re-render every frame")
    ap.add_argument("--dry-run", action="store_true", help="say what would be re-rendered and stop")
    ap.add_argument("--adopt", help="seed the cache with this full draft render of public/ as it is now")
    ap.add_argument("--force", action="store_true", help="with --adopt: even when public/ changed after the file")
    ap.add_argument("--workers", default="1")
    ap.add_argument("--quality", default="draft")
    ap.add_argument("--merge", type=float, default=6.0, help="render through copies shorter than this (seconds)")
    ap.add_argument("--no-bookends", action="store_true")
    a = ap.parse_args()

    T0 = time.time()
    W = os.path.abspath(a.project.rstrip("/"))
    pub = os.path.join(W, "public")
    C = os.path.join(W, "work", "preview-cache")
    os.makedirs(os.path.join(C, "chunks"), exist_ok=True)
    import fcntl
    lock = open(os.path.join(C, "lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("another preview.py is running on %s: wait for it" % os.path.basename(W))
    review = os.path.join(W, "review")
    os.makedirs(review, exist_ok=True)
    R = json.load(open(os.path.join(W, "render.json"))) if os.path.isfile(os.path.join(W, "render.json")) else {}

    html = open(os.path.join(pub, "index.html")).read()
    st = re.search(r'<[^>]*id="stage"[^>]*>', html) or re.search(r"<[^>]*data-composition-id[^>]*>", html)
    gv = lambda k, d: (re.search(r'\b%s="([^"]*)"' % k, st.group(0)) or [None, d])[1] if st else d
    fps = int(float(gv("data-fps", "30")))
    size = "%sx%s" % (gv("data-width", "1920"), gv("data-height", "1080"))

    HF = hf_cmd()
    hfv = hf_version(HF)
    hashes = asset_hashes(pub)
    gkey = global_key(pub, hashes, hfv, fps, size, a.quality)

    t = time.time()
    states = frame_states(pub, hashes, os.path.join(C, "states.new.json"))
    N = states["frames"]
    pic_new, med_new = media_pictures(states, pub, C)
    log("fingerprinted %d frames (%.1f s of video) in %.0f s" % (N, N / fps, time.time() - t))

    cache_path = os.path.join(C, "cache.json")
    cache = json.load(open(cache_path)) if os.path.isfile(cache_path) else None
    why_full = None
    if a.adopt:
        cache = None
    elif a.full:
        why_full = "--full"
    elif not cache:
        why_full = "no earlier preview in the cache"
    elif cache.get("global") != gkey:
        why_full = "the page's CSS, fonts, scripts or the renderer changed"
    elif [v["id"] for v in cache.get("videos", [])] != [v["id"] for v in states["videos"]]:
        why_full = "the composition's videos changed"
    if why_full:
        cache = None

    # ---- adopt an existing full render as the cache
    if a.adopt:
        src = os.path.abspath(a.adopt)
        newest = max([os.path.getmtime(os.path.join(pub, "index.html"))] +
                     [os.path.getmtime(os.path.join(pub, v["src"])) for v in states["videos"]])
        if os.path.getmtime(src) < newest and not a.force:
            raise SystemExit("%s is older than public/ (it was rendered from an earlier version): render with --full instead, or --force" % a.adopt)
        info = probe_video(src)
        if info["frames"] != N:
            raise SystemExit("%s has %d frames; public/ has %d: it isn't a render of public/ as it is now" % (a.adopt, info["frames"], N))
        name = "adopted-%s.mp4" % time.strftime("%Y%m%d-%H%M%S")
        run(["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-c", "copy", os.path.join(C, "chunks", name)])
        new_cache = {"version": CACHE_VERSION, "global": gkey, "fps": fps, "frames": N, "videos": states["videos"],
                     "dom": states["dom"], "media": states["media"],
                     "chunks": {name: {"frames": N, "keys": keyframes(os.path.join(C, "chunks", name)), "bframes": info["bframes"]}},
                     "segments": [{"file": name, "start": 0, "n": N}]}
        save_cache(C, new_cache, pic_new)
        log("adopted %s as the preview cache (%d frames, %d keyframes)" % (a.adopt, N, len(new_cache["chunks"][name]["keys"])))
        return

    # ---- line the frames up with the last preview's
    if cache:
        pic_old = np.load(os.path.join(C, "media.npy"), mmap_mode="r")
        med_old = np.array(cache["media"], np.int64).reshape(len(cache["dom"]), -1)
        t = time.time()
        match = match_frames(cache["dom"], pic_old, med_old, states["dom"], pic_new, med_new)
        pieces = plan(match, cache, int(a.merge * fps))
        log("lined up with the last preview in %.0f s" % (time.time() - t))
    else:
        log("full render: %s" % why_full)
        pieces = [("render", 0, N)]
    ren = [(p[1], p[2]) for p in pieces if p[0] == "render"]
    ren_frames = sum(e - s for s, e in ren)
    for p in pieces:
        if p[0] == "render":
            log("  render %7.2f-%7.2f s  (%5.1f s)" % (p[1] / fps, p[2] / fps, (p[2] - p[1]) / fps))
        else:
            log("  copy   %7.2f-%7.2f s  (%5.1f s, from %.2f s of the last preview)" % (p[1] / fps, p[2] / fps, (p[2] - p[1]) / fps, p[3] / fps))
    log("to render: %.1f of %.1f s (%d piece%s); copied: %.1f s" % (ren_frames / fps, N / fps, len(ren), "" if len(ren) == 1 else "s", (N - ren_frames) / fps))
    if a.dry_run:
        return

    # ---- render what changed
    stamp = time.strftime("%Y%m%d-%H%M%S")
    new_chunks = {}
    for n_, (s, e) in enumerate(ren):
        name = "r%s-%02d-%06d.mp4" % (stamp, n_, s)
        tmp = os.path.join(C, "chunks", "tmp-" + name)
        t = time.time()
        log("rendering %.2f-%.2f s ..." % (s / fps, e / fps))
        src_pub = pub
        if s > 0 or e < N:
            src_pub = window_public(pub, s / fps, e / fps, fps, os.path.join(C, "window", "public"))
        cmd = HF + ["render", src_pub, "--quality", a.quality, "--workers", str(a.workers), "--keyframe-interval", "1", "-o", tmp]
        if s > 0 or e < N:                             # a window's cut-down videos aren't worth keeping in the frame cache
            cmd += ["--start", "%.6f" % (s / fps), "--end", "%.6f" % (e / fps), "--frames-cache-dir", "off"]
        env = dict(os.environ)
        if (e - s) / fps > 120:
            env.setdefault("PRODUCER_STREAMING_ENCODE_MAX_DURATION_SECONDS", "3600")
        rlog = os.path.join(C, "render.log")
        shown = -10
        with open(rlog, "w") as lf:
            pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, bufsize=1)
            for line in pr.stdout:
                lf.write(line)
                m = re.match(r'@hf-progress (\{.*\})', line.strip())
                if m:
                    try:
                        pct = int(json.loads(m.group(1)).get("pct", 0))
                    except ValueError:
                        continue
                    if pct >= shown + 10:
                        shown = pct - pct % 10
                        log("  %d%%" % shown)
            rc = pr.wait()
        if rc or not os.path.isfile(tmp):
            with open(rlog) as lf:
                raise SystemExit("hyperframes render failed for %.2f-%.2f s (%s):\n%s" % (s / fps, e / fps, rlog, lf.read()[-3000:]))
        info = probe_video(tmp)
        want = e - s
        if info["frames"] < want:
            raise SystemExit("the render of %.2f-%.2f s has %d frames, %d wanted" % (s / fps, e / fps, info["frames"], want))
        dst = os.path.join(C, "chunks", name)
        run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-map", "0:v:0", "-c", "copy", "-frames:v", str(want), dst])
        os.remove(tmp)
        shutil.rmtree(os.path.join(C, "window"), ignore_errors=True)
        new_chunks[(s, e)] = {"file": name, "frames": want, "keys": keyframes(dst), "bframes": info["bframes"]}
        log("  done in %.0f s (%.1f frames/s)" % (time.time() - t, want / max(1e-6, time.time() - t)))

    # ---- join the pieces (no re-encode) and check each join
    segs, parts = [], []
    seg_of = old_frame_map(cache)[0] if cache else []
    for p in pieces:
        if p[0] == "render":
            c = new_chunks[(p[1], p[2])]
            segs.append({"file": c["file"], "start": 0, "n": p[2] - p[1]})
        else:
            _, i0, i1, j0 = p
            si, f0 = seg_of[j0]
            segs.append({"file": cache["segments"][si]["file"], "start": f0, "n": i1 - i0})
    for k, s in enumerate(segs):
        part = os.path.join(C, "part-%03d.h264" % k)
        run(["ffmpeg", "-v", "error", "-y", "-ss", "%.6f" % ((s["start"] + 0.5) / fps), "-i", os.path.join(C, "chunks", s["file"]),
             "-map", "0:v:0", "-c", "copy", "-frames:v", str(s["n"]), "-bsf:v", "h264_mp4toannexb", "-f", "h264", part])
        parts.append(part)
    joined = os.path.join(C, "joined.h264")
    with open(joined, "wb") as out:
        for p in parts:
            with open(p, "rb") as f:
                shutil.copyfileobj(f, out)
    audio = os.path.join(C, "audio.wav")
    nsrc = mix_audio(pub, N, fps, audio)
    has_bookends = bool(R.get("bookends")) and not a.no_bookends
    main_out = os.path.join(review, "preview-nobookends.mp4" if has_bookends else "preview-main.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-f", "h264", "-i", joined, "-i", audio, "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", main_out])
    got = probe_video(main_out)["frames"]
    if got != N:
        raise SystemExit("the joined preview has %d frames, %d wanted" % (got, N))
    check_joins(main_out, segs, C, fps)

    final = os.path.join(review, "preview.mp4")
    tmpf = final + ".new.mp4"
    if not (has_bookends and splice_bookends(main_out, W, R, fps, tmpf)):
        run(["ffmpeg", "-v", "error", "-y", "-i", main_out, "-map", "0:v", "-map", "0:a"] + encoder_args() +
            ["-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", tmpf])
        if not has_bookends:
            os.remove(main_out)
            main_out = final
    os.replace(tmpf, final)

    # ---- keep the new cache
    chunks = {}
    for s in segs:
        if s["file"] not in chunks:
            if cache and s["file"] in cache["chunks"]:
                chunks[s["file"]] = cache["chunks"][s["file"]]
            else:
                c = next(v for v in new_chunks.values() if v["file"] == s["file"])
                chunks[s["file"]] = {"frames": c["frames"], "keys": c["keys"], "bframes": c["bframes"]}
    new_cache = {"version": CACHE_VERSION, "global": gkey, "fps": fps, "frames": N, "videos": states["videos"],
                 "dom": states["dom"], "media": states["media"], "chunks": chunks, "segments": segs}
    save_cache(C, new_cache, pic_new)
    for f in os.listdir(os.path.join(C, "chunks")):
        if f not in chunks:
            os.remove(os.path.join(C, "chunks", f))
    for p in parts + [joined, audio]:
        os.remove(p)
    report = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "frames": N, "fps": fps, "full": not cache,
              "why_full": why_full, "rendered": [[round(s / fps, 3), round(e / fps, 3)] for s, e in ren],
              "rendered_s": round(ren_frames / fps, 2), "copied_s": round((N - ren_frames) / fps, 2),
              "took_s": round(time.time() - T0), "main": os.path.relpath(main_out, W), "preview": "review/preview.mp4",
              "sound_sources": nsrc}
    json.dump(report, open(os.path.join(C, "last.json"), "w"), indent=1)
    log("review/preview.mp4: %.1f s re-rendered, %.1f s copied, %.0f s in all%s" % (
        ren_frames / fps, (N - ren_frames) / fps, time.time() - T0, " (main video: %s)" % os.path.relpath(main_out, W) if main_out != final else ""))


def save_cache(C, cache, pic):
    np.save(os.path.join(C, "media.new.npy"), pic)
    os.replace(os.path.join(C, "media.new.npy"), os.path.join(C, "media.npy"))
    json.dump(cache, open(os.path.join(C, "cache.new.json"), "w"))
    os.replace(os.path.join(C, "cache.new.json"), os.path.join(C, "cache.json"))


def frame_md5(path, k, fps):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.6f" % max(0.0, (k - 0.25) / fps), "-i", path, "-map", "0:v:0", "-frames:v", "1", "-f", "framemd5", "-"],
                       capture_output=True, text=True)
    rows = [l for l in r.stdout.splitlines() if l and not l.startswith("#")]
    return rows[0].split(",")[-1].strip() if rows else None


def check_joins(main_out, segs, C, fps):
    """Each piece's first and last frame in the joined file is the frame it was copied from."""
    at = 0
    for s in segs:
        src = os.path.join(C, "chunks", s["file"])
        for a, b in ((at, s["start"]), (at + s["n"] - 1, s["start"] + s["n"] - 1)):
            x, y = frame_md5(main_out, a, fps), frame_md5(src, b, fps)
            if x != y:
                raise SystemExit("join check failed: frame %d of the preview isn't frame %d of %s" % (a, b, s["file"]))
        at += s["n"]


if __name__ == "__main__":
    main()
