#!/usr/bin/env python3
"""scenes_cut.py: a scenes video (HeyGen twin lines + demo footage) to the two-file tutorial layout's flat cut.

  python3 scenes_cut.py route NAME             scenes (this cut) or record (the camera cut: a video file in raw/)
  python3 scenes_cut.py ready NAME             what's left before the cut can start; exit 1 while anything is
  python3 scenes_cut.py transcribe NAME        word times for every scene's HeyGen line (work/scenes-cut/tx/<line>/)
  python3 scenes_cut.py sentences NAME         each line split into numbered sentences, to write beats against
  python3 scenes_cut.py build NAME [--size 1080|2160] [--no-review]

build reads videos/NAME/scenes-cut.json (the beats) and writes, all on one clock:
  public/input-video.mp4  the twin: every scene's line in order, 30 fps (a beat's pad holds the twin's frame, silent)
  public/screen.mp4       the screen: each demo beat's pieces fitted to its sentences (waits sped up, key moments at 1x)
  transcript.json, audio.wav, metadata.json   the words on the flat cut's clock, for the storyboard
  layout.json             the tutorial layout: face_full (reads), full and split stretches, plate_in, face_crop
  review/cut-review.mp4   Checkpoint A: the cut in that look at 1080p
  PAPER-CUT.md            Checkpoint A: every beat, its words, the footage under it, the speed and what to check

scenes-cut.json: {"face": "left", "face_crop": {"x","y","w","h","src": [w, h]}, "tail": 0.3, "max_speed": 16,
  "scenes": {"<scene key>": {"view": "face"} | {"beats": [
     {"s": [1, 2], "view": "split|full|face", "pad": 1.5, "cut": 5.98 (end the speech there, so a pad holds a closed-mouth frame), "note": "...", "drop": false (true cuts those words), "pieces": [
        {"clip": "day1-3-first-prompt.mp4", "in": 0, "out": 7.0},              speed "fit" (the default) or a number
        {"clip": "...", "freeze": 34.6, "dur": 1.2},                          a held frame (dur "fit" by default)
        {"image": "x.png"}]}]}}}                                               a still (dur "fit")
  A beat with "line": "hN" is said by that HeyGen line instead (all of it, e.g. a mirrored "buh bye" for the last
  sentence). A scene {"skip": true} is left out of the cut, and so is a scene with nothing to say. A "drop" beat that also has pieces cuts the words but keeps the footage
  (the twin holds silent under it).
  "s" are 1-based sentence numbers of the scene's line (see `sentences`). A beat runs from its first sentence's first
  word to the next beat's first word (the last beat to the line's end + tail), plus its pad. Fit pieces share what the
  fixed ones leave at one speed; under 1x they play at 1x and the last frame holds; over max_speed the beat grows (the
  twin holds, silent) and PAPER-CUT.md flags it. Scenes not listed: reads are the twin full frame; a demo gets one
  full-screen beat with its attached videos fitted. Clip paths are in scenes/files/ unless they contain a slash.
"""
import argparse, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, scenes  # noqa: E402

FPS = 30
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
WASH = "0x0A3A3C"
VIDEOS = (".mp4", ".mov", ".m4v", ".webm", ".mkv")
HF = os.path.expanduser("~/.npm/_npx/702923228c2ce1e6/node_modules/.bin/hyperframes")


def ff(args):
    r = subprocess.run([FFMPEG, "-v", "error", "-y"] + args, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("ffmpeg failed: %s\n%s" % (" ".join(args[-3:]), r.stderr[-1500:]))


def probe(p):
    r = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def frames(t):
    return max(0, int(round(float(t) * FPS)))


def count_frames(p):
    r = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-count_packets", "-select_streams", "v:0",
                        "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", p], capture_output=True, text=True)
    return int((r.stdout.strip() or "0").split(",")[0])


def bracket_only(name, r):
    """A line is stale only because its [bracketed note] was reworded: the build cuts those words, so the made audio stands."""
    strip = lambda x: re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", "", x or "")).strip()
    made = (scenes.heygen_lines(name).get(r["line"]) or {}).get("text", "")
    return strip(made) == strip(r.get("says") or "") and "[" in made


def board(name, left=None):
    """The scenes in order with their HeyGen line (made, not stale) and its file. A scene with nothing to say, or one
    scenes-cut.json skips, is left out (and listed in left, when given)."""
    b, rows = scenes.load(name), {r["key"]: r for r in scenes.make_state(name)["rows"]}
    spec = (core._read(os.path.join(core.video_dir(name), "scenes-cut.json"), {}) or {}).get("scenes") or {}
    w, out = core.video_dir(name), []
    for s in b["scenes"]:
        r = rows.get(s["key"], {})
        why = ("skipped in scenes-cut.json" if isinstance(spec.get(s["key"]), dict) and spec[s["key"]].get("skip")
               else "nothing to say" if s["who"] in ("avatar", "voice") and not (s.get("says") or "").strip() else "")
        if why:
            if left is not None:
                left.append((s, why))
            continue
        if r.get("stale") and r.get("line") and bracket_only(name, r):
            r = dict(r, stale=False)
        if not r.get("line") or r.get("status") not in ("made", "placed") or r.get("stale"):
            raise SystemExit("scene %d has no made HeyGen line: make it first (the studio's Make it page)" % s["n"])
        out.append(dict(s, line=r["line"], clip=os.path.join(w, "heygen", r["line"] + ".mp4"), dur=float(r.get("duration") or 0)))
    return out


def tx_dir(name):
    return os.path.join(core.video_dir(name), "work", "scenes-cut", "tx")


def transcribe(name):
    for s in board(name):
        d = os.path.join(tx_dir(name), s["line"]); os.makedirs(d, exist_ok=True)
        if os.path.isfile(os.path.join(d, "transcript.json")):
            continue
        wav = os.path.join(tx_dir(name), s["line"] + ".wav")
        ff(["-i", s["clip"], "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav])
        r = subprocess.run([HF if os.path.exists(HF) else "npx", *([] if os.path.exists(HF) else ["--yes", "hyperframes"]),
                            "transcribe", wav, "-d", d, "--engine", "parakeet", "--json"], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("transcribe failed for %s: %s" % (s["line"], r.stderr[-800:]))
        print("transcribed", s["line"])


def transcribe_line(name, line, clip):
    d = os.path.join(tx_dir(name), line); os.makedirs(d, exist_ok=True)
    if os.path.isfile(os.path.join(d, "transcript.json")):
        return
    wav = os.path.join(tx_dir(name), line + ".wav")
    ff(["-i", clip, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav])
    r = subprocess.run([HF if os.path.exists(HF) else "npx", *([] if os.path.exists(HF) else ["--yes", "hyperframes"]),
                        "transcribe", wav, "-d", d, "--engine", "parakeet", "--json"], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("transcribe failed for %s: %s" % (line, r.stderr[-800:]))
    print("transcribed", line)


def words(name, line):
    """The line's own words (as sent to HeyGen, so captions spell names right) with the transcript's times. A line the
    transcriber hears nothing in (a sung "buh bye") spreads its words over the line's length."""
    p = os.path.join(tx_dir(name), line, "transcript.json")
    if not os.path.isfile(p):
        raise SystemExit("no transcript for %s: run `scenes_cut.py transcribe %s`" % (line, name))
    tx = json.load(open(p)); tx = tx if isinstance(tx, list) else tx.get("words", [])
    hl = scenes.heygen_lines(name).get(line) or {}
    text = hl.get("text", "")
    if not tx and text.strip():
        toks, dur = text.split(), float(hl.get("duration") or 1.0)
        return [{"text": t, "start": round(dur * i / len(toks), 3), "end": round(dur * (i + 1) / len(toks), 3)} for i, t in enumerate(toks)]
    return align(text.split(), tx) if text.strip() else tx


def align(tokens, tx):
    import difflib
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    a, b = [norm(t) for t in tokens], [norm(x["text"]) for x in tx]
    out = [None] * len(tokens)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            x = tx[blk.b + k]; out[blk.a + k] = (x["start"], x["end"])
    end = tx[-1]["end"] if tx else 0.0
    i = 0
    while i < len(out):                         # words the transcript heard differently: spread them over the gap
        if out[i] is not None:
            i += 1; continue
        j = i
        while j < len(out) and out[j] is None:
            j += 1
        t0 = out[i - 1][1] if i > 0 else 0.0
        t1 = out[j][0] if j < len(out) else end
        n = sum(len(tokens[k]) + 1 for k in range(i, j)); t = t0
        for k in range(i, j):
            d = (t1 - t0) * (len(tokens[k]) + 1) / max(1, n); out[k] = (t, t + d); t += d
        i = j
    return [{"text": tokens[k], "start": round(out[k][0], 3), "end": round(out[k][1], 3)} for k in range(len(tokens))]


def sentences(ws, split_after=None):
    """Word index ranges [i, j) of each sentence: a word ending in . ? or ! (before closing quotes) ends one, and so does
    any word in split_after (a scene's "split_after": ["coffee"], to give a beat or a pause a place inside a long sentence)."""
    out, i = [], 0
    cut = {re.sub(r"[^a-z0-9']", "", c.lower()) for c in (split_after or [])}
    for k, x in enumerate(ws):
        if re.search(r"[.?!][\"'”’)\]]*$", x["text"].strip()) or re.sub(r"[^a-z0-9']", "", x["text"].lower()) in cut:
            out.append((i, k + 1)); i = k + 1
    if i < len(ws):
        out.append((i, len(ws)))
    return out


def src_path(w, rel):
    return os.path.join(w, rel) if "/" in rel else os.path.join(w, "scenes", "files", rel)


def plan_scene(name, s, spec, tail, maxv, w):
    """A scene's beats with times on the line's clock: (a, b, pad, view, pieces-with-frames, words, flags)."""
    ws = words(name, s["line"]); sents = sentences(ws, (spec.get(s["key"]) or {}).get("split_after")); end = (ws[-1]["end"] if ws else s["dur"]) + tail
    end = max(end, s["dur"] + tail * 0.5)
    sc = spec.get(s["key"])
    if sc is None:
        if s["kind"] == "read":
            sc = {"view": "face"}
        else:
            vids = [f["file"] for f in s.get("files", []) if f["file"].lower().endswith(VIDEOS)]
            sc = {"beats": [{"s": [1, len(sents)], "view": "full", "pieces": [{"clip": v} for v in vids]}]} if vids else {"view": "face"}
    if "beats" not in sc:
        return [dict(a=0.0, b=end, pad=0.0, view=sc.get("view", "face"), pieces=[], words=ws, flags=[], note="", drop=False)]
    beats, out = sc["beats"], []
    for k, bt in enumerate(beats):
        s0, s1 = bt["s"]
        if not (1 <= s0 <= s1 <= len(sents)):
            raise SystemExit("scene %d: beat %d's sentences %s, the line has %d" % (s["n"], k + 1, bt["s"], len(sents)))
        a = 0.0 if k == 0 else ws[sents[s0 - 1][0]]["start"]
        b = end if k == len(beats) - 1 else ws[sents[beats[k + 1]["s"][0] - 1][0]]["start"]
        bw = ws[sents[s0 - 1][0]:sents[s1 - 1][1]]
        clip = None
        if bt.get("line"):                              # another HeyGen line says these sentences (a mirrored "buh bye")
            hl = scenes.heygen_lines(name).get(bt["line"]) or {}
            if hl.get("status") not in ("made", "placed") or not hl.get("file"):
                raise SystemExit("scene %d: beat %d's line %s isn't made" % (s["n"], k + 1, bt["line"]))
            clip = os.path.join(core.video_dir(name), hl["file"])
            transcribe_line(name, bt["line"], clip)
            bw = words(name, bt["line"]); a, b = 0.0, float(hl.get("duration") or probe(clip)) + tail
        if bt.get("cut") is not None:                   # the twin's speech ends here (line seconds); a pad holds this frame
            b = min(b, float(bt["cut"]))
        out.append(dict(a=a, b=b, pad=float(bt.get("pad", 0)), view=bt.get("view", "full"), spec=bt.get("pieces", []),
                        words=bw, flags=[], note=bt.get("note", ""), drop=bool(bt.get("drop")), clip=clip, line=bt.get("line")))
    for bt in out:
        if bt["drop"] and bt["spec"]:                   # words cut, footage kept: it plays over the twin held silent
            bt["a"] = bt["b"]; bt["words"] = []
        elif bt["drop"]:
            continue
        if bt["spec"]:
            fit_pieces(bt, w, maxv)
        else:
            bt["pieces"] = []
    return out


def fit_pieces(bt, w, maxv):
    """Frames for each piece so the beat fills (b - a + pad); grows the pad when the footage can't fit at max_speed."""
    slot = frames(bt["b"] - bt["a"] + bt["pad"])
    ps = []
    for p in bt["spec"]:
        q = dict(p)
        if "clip" in q:
            q["path"] = src_path(w, q["clip"]); full = probe(q["path"])
            q["in"] = float(q.get("in", 0)); q["out"] = min(full, float(q["out"])) if q.get("out") is not None else full
            if "freeze" in q:
                q["kind"] = "freeze"; q["freeze"] = min(float(q["freeze"]), max(0.0, full - 0.05))
            else:
                q["kind"] = "clip"
        elif "image" in q:
            q["path"] = src_path(w, q["image"]); q["kind"] = "image"
        else:
            raise SystemExit("a piece needs clip or image: %s" % p)
        ps.append(q)
    fixed = sum(frames((q["out"] - q["in"]) / float(q["speed"])) for q in ps if q["kind"] == "clip" and q.get("speed", "fit") != "fit")
    fixed += sum(frames(q["dur"]) for q in ps if q["kind"] in ("freeze", "image") and q.get("dur", "fit") != "fit")
    fitc = [q for q in ps if q["kind"] == "clip" and q.get("speed", "fit") == "fit"]
    fill = [q for q in ps if q["kind"] in ("freeze", "image") and q.get("dur", "fit") == "fit"]
    room = slot - fixed
    src = sum(q["out"] - q["in"] for q in fitc)
    if fitc:
        v = src * FPS / room if room > 0 else float("inf")
        if v > maxv:
            need = frames(src / maxv) - room
            bt["pad"] += need / FPS; slot += need; room += need; v = maxv
            bt["flags"].append("too much footage for the words: %.1f s more, the twin holds silent" % (need / FPS))
        v = max(v, 1.0)
        for q in fitc:
            q["speed"] = v
    for q in ps:
        if q["kind"] == "clip":
            q["frames"] = frames((q["out"] - q["in"]) / float(q["speed"]))
        elif q.get("dur", "fit") != "fit":
            q["frames"] = frames(q["dur"])
    used = sum(q.get("frames", 0) for q in ps)
    left = slot - used
    if fill:
        for i, q in enumerate(fill):
            q["frames"] = left // len(fill) + (1 if i < left % len(fill) else 0)
    elif left > 0 and ps:
        last = ps[-1]
        hold = dict(kind="freeze", path=last["path"], freeze=(last["out"] - 0.05) if last["kind"] == "clip" else last.get("freeze", 0),
                    frames=left, auto=True)
        if last["kind"] == "image":
            hold = dict(kind="image", path=last["path"], frames=left, auto=True)
        ps.append(hold)
        if left > FPS * 1.5:
            bt["flags"].append("the footage runs out: the last frame holds %.1f s" % (left / FPS))
    elif left < 0 and ps:
        ps[-1]["frames"] = max(1, ps[-1]["frames"] + left)
    bt["slot"] = sum(q["frames"] for q in ps) if ps else slot
    if ps and bt["slot"] != slot:                     # rounding: trim or extend the last piece to the slot exactly
        ps[-1]["frames"] += slot - bt["slot"]; bt["slot"] = slot
    bt["slot"] = slot
    bt["pieces"] = ps


def render_piece(q, out, W, H, frames_n):
    vf = "scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=%s,setsar=1,format=yuv420p" % (W, H, W, H, WASH)
    hold = frames_n / FPS + 1
    if q["kind"] == "clip":
        ins = ["-ss", "%.3f" % q["in"], "-t", "%.3f" % (q["out"] - q["in"] + 0.1)]
        if q["path"].lower().endswith(".gif"):
            ins = ["-ignore_loop", "0"] + ins
        chain = "setpts=(PTS-STARTPTS)/%.5f,fps=%d,%s,tpad=stop_mode=clone:stop_duration=%.2f" % (float(q["speed"]), FPS, vf, hold)
        ff(ins + ["-i", q["path"], "-an", "-vf", chain, "-frames:v", str(frames_n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                  "-g", "30", "-r", str(FPS), out])
    elif q["kind"] == "freeze":
        ff(["-ss", "%.3f" % q["freeze"], "-i", q["path"], "-an", "-vf", "trim=end_frame=1,%s,fps=%d,tpad=stop_mode=clone:stop_duration=%.2f" % (vf, FPS, hold),
            "-frames:v", str(frames_n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-g", "30", "-r", str(FPS), out])
    else:
        ff(["-loop", "1", "-t", "%.2f" % hold, "-i", q["path"], "-an", "-vf", "fps=%d,%s" % (FPS, vf), "-frames:v", str(frames_n),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-g", "30", "-r", str(FPS), out])


def render_face(clip, a, b, pad_frames, total_frames, out):
    """The twin from a to b on its line, then held (silent) to total_frames; video and PCM audio, 1920x1080 30 fps."""
    vf = "fps=%d,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p," \
         "tpad=stop_mode=clone:stop_duration=%.2f" % (FPS, total_frames / FPS + 1)
    af = "aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration=%.5f" % (total_frames / FPS)
    ff(["-ss", "%.3f" % a, "-t", "%.3f" % max(0.04, b - a), "-i", clip, "-vf", vf, "-af", af, "-frames:v", str(total_frames),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", "30", "-r", str(FPS), "-c:a", "pcm_s16le", out])


def concat(parts, out, audio):
    lst = out + ".txt"
    open(lst, "w").write("".join("file '%s'\n" % p.replace("'", "'\\''") for p in parts))
    a = ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"] if audio else ["-an"]
    ff(["-f", "concat", "-safe", "0", "-i", lst, "-c:v", "copy"] + a + ["-movflags", "+faststart", out])


def ranges_of(timeline, view):
    out = []
    for t0, t1, v in timeline:
        if v != view:
            continue
        if out and abs(out[-1][1] - t0) < 1e-6:
            out[-1][1] = t1
        else:
            out.append([t0, t1])
    return [[round(a, 3), round(b, 3)] for a, b in out]


def mmss(t):
    return "%d:%04.1f" % (int(t // 60), t % 60)


def build(name, size, review=True):
    w = core.video_dir(name)
    spec = json.load(open(os.path.join(w, "scenes-cut.json")))
    tail, maxv = float(spec.get("tail", 0.3)), float(spec.get("max_speed", 16))
    W, H = (3840, 2160) if size == 2160 else (1920, 1080)
    work = os.path.join(w, "work", "scenes-cut", "parts"); shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
    os.makedirs(os.path.join(w, "public"), exist_ok=True); os.makedirs(os.path.join(w, "review"), exist_ok=True)
    face_parts, screen_parts, timeline, flat_words, doc, left = [], [], [], [], [], []
    t_flat, k = 0.0, 0
    for s in board(name, left):
        if spec.get("scenes", {}).get(s["key"], {}).get("skip"):
            continue
        beats = plan_scene(name, s, spec.get("scenes", {}), tail, maxv, w)
        doc.append("## %d. %s (%s, %s, line %s)\n" % (s["n"], s["section"], s["kind"], mmss(t_flat), s["line"]))
        for j, bt in enumerate(beats):
            if bt["drop"] and not bt.get("pieces"):
                doc.append("- **Cut** (%.1f s of the line, a jump cut in the twin): %s" % (bt["b"] - bt["a"], " ".join(x["text"] for x in bt["words"])))
                if bt.get("note"):
                    doc.append("    - Note: %s" % bt["note"])
                continue
            vo = frames(bt["b"] - bt["a"]); total = bt.get("slot") or frames(bt["b"] - bt["a"] + bt["pad"])
            if not bt["pieces"] and not bt["pad"]:
                total = vo
            k += 1
            fp = os.path.join(work, "face-%03d.mkv" % k)
            render_face(bt.get("clip") or s["clip"], bt["a"], bt["b"], total - vo, total, fp); face_parts.append(fp)
            if bt["pieces"]:
                for m, q in enumerate(bt["pieces"]):
                    sp = os.path.join(work, "screen-%03d-%02d.mp4" % (k, m)); render_piece(q, sp, W, H, q["frames"]); screen_parts.append(sp)
            else:                                           # the twin full frame: the screen side is never seen, so the wash
                sp = os.path.join(work, "screen-%03d-00.mp4" % k)
                ff(["-f", "lavfi", "-i", "color=c=%s:s=%dx%d:r=%d" % (WASH, W, H, FPS), "-frames:v", str(total), "-c:v", "libx264", "-preset",
                    "veryfast", "-crf", "17", "-g", "30", "-pix_fmt", "yuv420p", sp])
                screen_parts.append(sp)
            n_screen = sum(count_frames(p) for p in screen_parts[len(screen_parts) - (len(bt["pieces"]) or 1):])
            if n_screen != total or count_frames(fp) != total:
                raise SystemExit("scene %d beat %d: the screen has %d frames and the twin %d, both should have %d"
                                 % (s["n"], j + 1, n_screen, count_frames(fp), total))
            dur = total / FPS
            timeline.append((t_flat, t_flat + dur, bt["view"]))
            for x in bt["words"]:
                if bt["a"] - 0.05 <= x["start"] < bt["b"]:
                    flat_words.append({"text": x["text"], "start": round(t_flat + x["start"] - bt["a"], 3),
                                       "end": round(t_flat + min(x["end"], bt["b"]) - bt["a"], 3)})
            said = " ".join(x["text"] for x in bt["words"])
            row = "- **%s to %s** (%s, %.1f s%s%s): %s" % (mmss(t_flat), mmss(t_flat + dur), bt["view"], dur,
                                                        ", +%.1f s after the words" % bt["pad"] if bt["pad"] else "",
                                                        ", line %s" % bt["line"] if bt.get("line") else "", said)
            doc.append(row)
            for q in bt["pieces"]:
                base = os.path.basename(q["path"])
                if q["kind"] == "clip":
                    doc.append("    - %s %.1f to %.1f s at %.1fx (%.1f s)" % (base, q["in"], q["out"], float(q["speed"]), q["frames"] / FPS))
                elif q["kind"] == "freeze":
                    doc.append("    - %s held at %.1f s for %.1f s%s" % (base, q["freeze"], q["frames"] / FPS, " (the footage ran out)" if q.get("auto") else ""))
                else:
                    doc.append("    - %s, still, %.1f s" % (base, q["frames"] / FPS))
            for f in bt["flags"]:
                doc.append("    - **Check:** %s" % f)
            if bt.get("note"):
                doc.append("    - Note: %s" % bt["note"])
            t_flat += dur
        doc.append("")
    face = os.path.join(w, "public", "input-video.mp4"); screen = os.path.join(w, "public", "screen.mp4")
    concat(face_parts, face, True); concat(screen_parts, screen, False)
    for i, x in enumerate(flat_words):
        x["id"] = "w%d" % i
    json.dump(flat_words, open(os.path.join(w, "transcript.json"), "w"), indent=1)
    ff(["-i", face, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", os.path.join(w, "audio.wav")])
    total = probe(face)
    json.dump({"format": {"duration": total}, "streams": [{"width": 1920, "height": 1080, "r_frame_rate": "30/1"}]},
              open(os.path.join(w, "metadata.json"), "w"), indent=1)
    split = [r for r in timeline if r[2] == "split"]
    plate_in = min([r[0] for r in timeline if r[2] in ("split", "full")] or [0])
    layout = {"type": "tutorial", "face": spec.get("face", "left"), "screen": "screen.mp4", "plate_in": round(plate_in, 3),
              "full": ranges_of(timeline, "full"), "face_full": ranges_of(timeline, "face"),
              "face_crop": spec.get("face_crop") or {"x": 660, "y": 0, "w": 620, "h": 1080, "src": [1920, 1080]}}
    json.dump(layout, open(os.path.join(w, "layout.json"), "w"), indent=1)
    head = ["# Checkpoint A: the cut (%s)" % mmss(total), "",
            "Scenes video: the HeyGen twin is the face file (public/input-video.mp4), the demo footage the screen file",
            "(public/screen.mp4), both on one clock; layout.json has the tutorial layout for the storyboard. Built by",
            "scenes_cut.py from scenes-cut.json. Views: face = the twin full frame, split = the twin card beside the screen plate,",
            "full = the screen full frame. Times are on the flat cut's clock. %d split stretches, %d full, %d face." % (
                len(ranges_of(timeline, "split")), len(layout["full"]), len(layout["face_full"])), ""]
    if left:
        head += ["Left out of the cut: %s." % "; ".join("scene %d, %s (%s)" % (s["n"], s["section"], why) for s, why in left), ""]
    pc = os.path.join(w, "PAPER-CUT.md")             # a "## Notes" section (Dennis's notes and what came of them) survives rebuilds
    old = open(pc).read() if os.path.isfile(pc) else ""
    m = re.search(r"^## Notes\b.*", old, re.M | re.S)
    open(pc, "w").write("\n".join(head + doc) + "\n" + ("\n" + m.group(0).rstrip() + "\n" if m else ""))
    if review:
        review_mp4(w, timeline, layout, total)
    print("cut: %s, %d beats, %s" % (mmss(total), len(timeline), os.path.join(w, "PAPER-CUT.md")))


def review_mp4(w, timeline, layout, total):
    """The cut in the tutorial look at 1080p: the twin full frame, the twin card beside the screen plate, or the screen full."""
    fc = layout["face_crop"]; sx = 1920.0 / fc["src"][0]
    cx, cy, cw, ch = [int(round(v * sx)) for v in (fc["x"], fc["y"], fc["w"], fc["h"])]
    left = layout.get("face", "left") == "left"
    card_x = 24 if left else 1920 - 24 - 592
    plate_w, plate_h = 1232, 693
    plate_x = (640 + (1280 - plate_w) // 2) if left else ((1280 - plate_w) // 2)
    plate_y = (1080 - plate_h) // 2
    en = lambda view: "+".join("between(t,%.3f,%.3f)" % (a, b - 0.001) for a, b, v in timeline if v == view) or "0"
    fcx = ("[0:v]split=2[fa][fb];[fb]crop=%d:%d:%d:%d,scale=592:1032,setsar=1[card];[1:v]scale=1920:1080,split=2[sa][sb];"
           "[sb]scale=%d:%d[plate];color=c=%s:s=1920x1080:r=30:d=%.3f[bg];"
           "[bg][card]overlay=%d:24:enable='%s'[o1];[o1][plate]overlay=%d:%d:enable='%s'[o2];"
           "[o2][sa]overlay=0:0:enable='%s'[o3];[o3][fa]overlay=0:0:enable='%s'[v]") % (
        cw, ch, cx, cy, plate_w, plate_h, WASH, total, card_x, en("split"), plate_x, plate_y, en("split"), en("full"), en("face"))
    ff(["-i", os.path.join(w, "public", "input-video.mp4"), "-i", os.path.join(w, "public", "screen.mp4"), "-filter_complex", fcx,
        "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-t", "%.3f" % total, "-movflags", "+faststart", os.path.join(w, "review", "cut-review.mp4")])


def main(argv):
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["transcribe", "sentences", "build", "route", "ready"]); ap.add_argument("name")
    ap.add_argument("--size", type=int, default=1080, choices=[1080, 2160]); ap.add_argument("--no-review", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "route":
        print(scenes.cut_route(a.name))
    elif a.cmd == "ready":
        g = scenes.cut_ready(a.name)
        for x in g["warnings"]:
            print("note: %s" % x, flush=True)
        if not g["ready"]:
            print("not ready: %s" % "; ".join(g["blockers"]), flush=True)
            sys.exit(1)
        print("ready: %s" % g["summary"])
    elif a.cmd == "transcribe":
        transcribe(a.name)
    elif a.cmd == "sentences":
        for s in board(a.name):
            ws = words(a.name, s["line"])
            print("## %d %s (%s, %s, %.1f s)" % (s["n"], s["key"], s["kind"], s["line"], s["dur"]))
            for i, (p, q) in enumerate(sentences(ws), 1):
                print("  %2d [%5.1f] %s" % (i, ws[p]["start"], " ".join(x["text"] for x in ws[p:q])))
    else:
        build(a.name, a.size, review=not a.no_review)


if __name__ == "__main__":
    main(sys.argv[1:])
