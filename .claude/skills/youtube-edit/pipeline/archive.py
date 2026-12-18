#!/usr/bin/env python3
"""archive.py: move a finished video's whole project to Drive, beside its finished video, and free the space here.

  python3 archive.py videos/NAME --dry-run     what would go where, and what stays
  python3 archive.py videos/NAME --yes         do it
  python3 archive.py videos/NAME --restore     the files back from Drive (never over a file kept here)

The finished video, thumbnails, captions and YOUTUBE.md go first, through drive.py (`yt drive`), as they always did.
Everything else in videos/NAME/ (the recordings, HeyGen clips, demo takes, builds, review videos, documents) goes into
NAME-project.zip in that same Drive folder: the finished video stays outside it, so it downloads on its own. The zip is
written into the Drive folder under a temporary name, read back in full (every file's CRC and size), and only then
renamed. Then the media here is deleted, the finished video too once its Drive copy has the same size. What stays: the
text files (documents, JSON, logs, captions; under 5 MB each), about a megabyte, so the studio's board, Results,
`yt published` and `yt cost` keep working. video.json "archived" says where the zip is; youtube/drive.json lists it.
"""
import argparse, json, os, re, subprocess, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "studio"))
import core

KEEP = (".md", ".json", ".txt", ".tsv", ".srt", ".vtt", ".html", ".log", ".csv", ".yml", ".yaml")
KEEP_MAX = 5 * 1024 * 1024
STORED = (".mp4", ".mov", ".mkv", ".m4v", ".webm", ".wav", ".mp3", ".m4a", ".aac", ".png", ".jpg", ".jpeg", ".gif",
          ".webp", ".zip", ".woff2", ".heic")                      # already compressed: stored as they are
BUSY = ("queued", "cutting", "storyboarding", "rendering", "transcribing", "drafting")

ap = argparse.ArgumentParser()
ap.add_argument("project")
g = ap.add_mutually_exclusive_group()
g.add_argument("--dry-run", action="store_true")
g.add_argument("--yes", action="store_true", help="pack, check, and delete the media here")
g.add_argument("--restore", action="store_true", help="unpack the project zip from Drive into videos/NAME")
ap.add_argument("--force", action="store_true", help="archive before the upload is recorded (yt published)")
a = ap.parse_args()
W = os.path.abspath(a.project.rstrip("/"))
NAME = os.path.basename(W)
Y = os.path.join(W, "youtube")
ZIPNAME = "%s-project.zip" % NAME
mb = lambda n: "%.0f MB" % (n / 1e6) if n < 1e9 else "%.1f GB" % (n / 1e9)


def load(p, d=None):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return d


def is_final(rel):
    return "/" not in rel and rel.lower().endswith((".mp4", ".mov"))


def kept(rel, size):
    return os.path.splitext(rel)[1].lower() in KEEP and size < KEEP_MAX


def files():
    out = []
    for d, ds, fs in os.walk(W):                            # hidden folders too (HyperFrames' .hyperframes snapshots)
        ds.sort()
        for f in sorted(fs):
            if f == ".DS_Store" or f.endswith((".part", ".tmp", ".lock")):
                continue
            p = os.path.join(d, f)
            if os.path.isfile(p) and not os.path.islink(p):
                out.append((os.path.relpath(p, W), os.path.getsize(p)))
    return out


def drive(*extra):
    return subprocess.run([sys.executable, os.path.join(HERE, "drive.py"), W, *extra], capture_output=True, text=True)


if not os.path.isdir(W):
    sys.exit("no video folder %s" % W)
v = core.load_video(NAME)

# ---- restore --------------------------------------------------------------------------------------------------------
if a.restore:
    arc = v.get("archived") or {}
    z = os.path.join(arc.get("folder") or "", arc.get("zip") or ZIPNAME)
    if not arc or not os.path.isfile(z):
        sys.exit("no project zip to bring back%s" % (": %s isn't there (is Drive for desktop running?)" % z if arc else " (not archived)"))
    put = skip = 0
    with zipfile.ZipFile(z) as zf:
        for info in zf.infolist():
            rel = info.filename.split("/", 1)[1] if "/" in info.filename else ""
            if not rel or info.is_dir() or rel.startswith("/") or ".." in rel.split("/"):
                continue
            dst = os.path.join(W, rel)
            if os.path.exists(dst):
                skip += 1; continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with zf.open(info) as src, open(dst + ".tmp", "wb") as out:
                while True:
                    b = src.read(1 << 20)
                    if not b:
                        break
                    out.write(b)
            os.replace(dst + ".tmp", dst); put += 1
    v = core.load_video(NAME); v.pop("archived", None); v["restored"] = time.strftime("%Y-%m-%d %H:%M")
    core.save_video(NAME, v)
    print("brought back %d files from %s (%d kept here were left as they are)" % (put, z, skip))
    sys.exit(0)

# ---- pack -----------------------------------------------------------------------------------------------------------
if v.get("archived") and not a.dry_run:
    sys.exit("already archived to Drive on %s: %s (yt archive %s --restore brings it back)"
             % (v["archived"].get("at", "?"), os.path.join(v["archived"].get("folder", ""), v["archived"].get("zip", "")), NAME))
stage = (load(os.path.join(W, "state.json"), {}) or {}).get("stage", "")
if stage in BUSY:
    sys.exit("the pipeline is %s for %s: archive once it's done" % (stage, NAME))
if subprocess.run(["pgrep", "-f", r"stage\.sh %s( |$)" % re.escape(NAME)], capture_output=True).returncode == 0:
    sys.exit("a stage is running for %s: archive once it's done" % NAME)

r = drive("--where")
if r.returncode:
    sys.exit((r.stderr or r.stdout).strip() or "drive.py found no Drive folder")
dest = r.stdout.strip().splitlines()[-1]
fl = files()
finals = [(rel, s) for rel, s in fl if is_final(rel)]
if not finals:
    sys.exit("no finished video at the top of %s (yt import %s VIDEO first)" % (W, NAME))
pack = [(rel, s) for rel, s in fl if not is_final(rel)]
stay = [(rel, s) for rel, s in pack if kept(rel, s)]
gone = [(rel, s) for rel, s in pack if not kept(rel, s)] + finals
print("Drive: %s" % dest)
print("  the finished video%s: %s (yt drive copies %s)" % ("s" if len(finals) > 1 else "", ", ".join(f for f, _ in finals), "them" if len(finals) > 1 else "it"))
print("  %s: %d files, %s (everything else in videos/%s/)" % (ZIPNAME, len(pack), mb(sum(s for _, s in pack)), NAME))
print("  stays here: %d text files, %s (documents, JSON, logs, captions)" % (len(stay), mb(sum(s for _, s in stay))))
print("  deleted here once the copies are checked: %d files, %s" % (len(gone), mb(sum(s for _, s in gone))))
live = core.catalog_status(NAME)
if not live:
    print("  not published yet (yt published records it): the upload needs the video and thumbnails here, so archive after it%s"
          % ("" if a.dry_run else "; --force archives now"))
if a.dry_run:
    print("dry run: nothing copied or deleted")
    sys.exit(0)
if not live and not a.force:
    sys.exit("%s isn't published yet: archive once `yt published %s <url>` has recorded it (or --force)" % (NAME, NAME))
if not a.yes:
    sys.exit("this deletes %s here after the copies in Drive are checked: run again with --yes" % mb(sum(s for _, s in gone)))

r = drive()                                                 # the finished video and its files, as yt drive does
print(r.stdout.rstrip())
if r.returncode:
    sys.exit((r.stderr or "").strip() or "yt drive failed: nothing deleted")
for rel, s in finals:                                       # its Drive copy: the same size (drive.py checks names and sizes)
    there = [os.path.join(dest, x) for x in os.listdir(dest) if os.path.isfile(os.path.join(dest, x)) and os.path.getsize(os.path.join(dest, x)) == s]
    if not there:
        sys.exit("%s isn't in %s with the same size: nothing deleted" % (rel, dest))

fl = files()                                                # again: drive.py has just rewritten youtube/drive.json
pack = [(rel, s) for rel, s in fl if not is_final(rel)]
stay = [(rel, s) for rel, s in pack if kept(rel, s)]
gone = [(rel, s) for rel, s in pack if not kept(rel, s)] + [(rel, s) for rel, s in fl if is_final(rel)]
final = os.path.join(dest, ZIPNAME)
tmp = os.path.join(dest, "." + ZIPNAME + ".part")
t0 = time.time()
if os.path.isfile(final):                                   # a zip from an earlier try: reuse it when it holds the media as it is now
    try:
        with zipfile.ZipFile(final) as zf:
            had = {i.filename: i.file_size for i in zf.infolist() if not i.is_dir()}
        same = all(had.get("%s/%s" % (NAME, rel)) == s for rel, s in gone if not is_final(rel)) and \
            all("%s/%s" % (NAME, rel) in had for rel, _ in pack)
    except (OSError, zipfile.BadZipFile):
        same = False
    if not same:
        os.remove(final)
if not os.path.isfile(final):
    print("packing %d files (%s) into %s ..." % (len(pack), mb(sum(s for _, s in pack)), final)); sys.stdout.flush()
    with zipfile.ZipFile(tmp, "w", allowZip64=True) as zf:
        for rel, s in pack:
            ct = zipfile.ZIP_STORED if os.path.splitext(rel)[1].lower() in STORED else zipfile.ZIP_DEFLATED
            zf.write(os.path.join(W, rel), "%s/%s" % (NAME, rel), compress_type=ct)
        wrote = {i.filename: (i.file_size, i.CRC) for i in zf.infolist() if not i.is_dir()}
    print("reading it back ..."); sys.stdout.flush()
    with zipfile.ZipFile(tmp) as zf:                        # every byte read again: CRCs, and every file as it was written
        bad = zf.testzip()
        got = {i.filename: (i.file_size, i.CRC) for i in zf.infolist() if not i.is_dir()}
    if bad or got != wrote:
        os.remove(tmp)
        sys.exit("the zip in Drive didn't read back right (%s): nothing deleted" % (bad or "files differ"))
    os.replace(tmp, final)
with zipfile.ZipFile(final) as zf:
    inzip = {i.filename: i.file_size for i in zf.infolist() if not i.is_dir()}
zsize = os.path.getsize(final)
print("%s: %s, checked in %.0f s" % (ZIPNAME, mb(zsize), time.time() - t0))

freed = 0
for rel, s in gone:
    p = os.path.join(W, rel)
    if not is_final(rel) and inzip.get("%s/%s" % (NAME, rel)) != os.path.getsize(p):   # changed since it was packed: keep it
        print("  kept %s: it changed after it was packed" % rel); continue
    try:
        os.remove(p); freed += s
    except OSError as e:
        print("  couldn't delete %s: %s" % (rel, e))
for d, ds, fs in os.walk(W, topdown=False):                 # the folders left empty
    if d != W and not os.listdir(d):
        os.rmdir(d)
v = core.load_video(NAME)
v["archived"] = {"at": time.strftime("%Y-%m-%d %H:%M"), "folder": dest, "zip": ZIPNAME, "zip_mb": round(zsize / 1e6),
                 "freed_mb": round(freed / 1e6), "kept": "documents, JSON, logs and captions"}
core.save_video(NAME, v)
dj = load(os.path.join(Y, "drive.json"), {}) or {}
dj["project"] = {"file": ZIPNAME, "mb": round(zsize / 1e6), "at": v["archived"]["at"], "files": len(pack)}
os.makedirs(Y, exist_ok=True)
json.dump(dj, open(os.path.join(Y, "drive.json"), "w"), indent=1)
print("archived: %s in Drive beside the finished video; %s freed here, %d text files kept (yt archive %s --restore brings the rest back)"
      % (ZIPNAME, mb(freed), len(stay), NAME))
