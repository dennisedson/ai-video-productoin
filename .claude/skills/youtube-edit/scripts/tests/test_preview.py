"""preview.py: lining frames up with the last preview, planning what to copy and what to render, and the joins."""
import importlib.util, json, os, re, subprocess, unittest
import numpy as np
from .helpers import SCRIPTS, needs_ffmpeg, scratch, ffmpeg

spec = importlib.util.spec_from_file_location("preview", os.path.join(SCRIPTS, "preview.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


def pictures(ids, seed=0):
    """A picture per id ([n, 1, 36, 64]): the same id is the same picture, give or take encoder noise."""
    out = np.zeros((len(ids), 1, P.SH, P.SW), np.uint8)
    for k, i in enumerate(ids):
        r = np.random.default_rng(1000 + i)
        out[k, 0] = r.integers(0, 255, (P.SH, P.SW), dtype=np.uint8)
    noise = np.random.default_rng(seed).integers(-1, 2, out.shape)
    return np.clip(out.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def one_segment_cache(M, every=30, bframes=0):
    return {"segments": [{"file": "a.mp4", "start": 0, "n": M}],
            "chunks": {"a.mp4": {"frames": M, "keys": list(range(0, M, every)), "bframes": bframes}}}


class Matching(unittest.TestCase):
    def test_trimmed_pause_moves_the_rest(self):
        # old: 300 frames; new: frames 100-159 cut out (a 2 s pause trimmed), everything after moves up by 60
        old = list(range(300))
        new = old[:100] + old[160:]
        dom_o = ["s%d" % (i // 5) for i in old]                  # states change every 5 frames
        dom_n = ["s%d" % (i // 5) for i in new]
        m = P.match_frames(dom_o, pictures(old), np.zeros((300, 1), np.int64) + 1, dom_n, pictures(new, 1),
                           np.zeros((240, 1), np.int64) + 1)
        self.assertEqual(list(m[:100]), list(range(100)))
        self.assertEqual(list(m[100:]), list(range(160, 300)))

    def test_changed_overlay_is_not_matched(self):
        old = list(range(200))
        dom_o = ["s%d" % i for i in old]
        dom_n = list(dom_o)
        for k in range(80, 120):
            dom_n[k] = "new%d" % k                                # a lower third changed its text
        m = P.match_frames(dom_o, pictures(old), np.ones((200, 1), np.int64), dom_n, pictures(old, 2), np.ones((200, 1), np.int64))
        self.assertTrue(all(m[k] == -1 for k in range(80, 120)))
        self.assertTrue(all(m[k] == k for k in list(range(80)) + list(range(120, 200))))

    def test_changed_picture_under_the_same_state_is_not_matched(self):
        old = list(range(200))
        new = list(old)
        for k in range(50, 90):
            new[k] = 5000 + k                                     # a HeyGen line remade: same overlays, new pictures
        dom = ["same"] * 200
        m = P.match_frames(dom, pictures(old), np.ones((200, 1), np.int64), dom, pictures(new, 3), np.ones((200, 1), np.int64))
        self.assertTrue(all(m[k] == -1 for k in range(50, 90)))

    def test_one_frame_slip_of_a_moving_picture_is_refused(self):
        old = list(range(200))
        new = [i + 1 for i in old[:-1]] + [199]
        dom = ["same"] * 200
        m = P.match_frames(dom, pictures(old), np.ones((200, 1), np.int64), dom, pictures(new, 4), np.ones((200, 1), np.int64))
        for k in range(199):                                      # it may find the true offset (+1), never offset 0
            self.assertIn(m[k], (-1, k + 1))


class Planning(unittest.TestCase):
    def test_copies_start_on_old_keyframes_and_short_copies_merge(self):
        M = 300
        match = np.array(list(range(100)) + [-1] * 20 + list(range(150, 300)), np.int64)   # 270 new frames
        pieces = P.plan(match, one_segment_cache(M), merge_frames=0)
        self.assertEqual(pieces[0], ("copy", 0, 100, 0))
        self.assertEqual(pieces[1][0], "render")
        # the copy after the gap starts where the old render has a keyframe (150 is one: every 30)
        self.assertEqual(pieces[2], ("copy", 120, 270, 150))
        self.assertEqual(pieces[1], ("render", 100, 120))

    def test_gap_snaps_out_to_a_keyframe(self):
        match = np.array(list(range(100)) + [-1] * 20 + list(range(140, 300)), np.int64)   # resumes at old 140
        pieces = P.plan(match, one_segment_cache(300), merge_frames=0)
        # old 140 is mid-GOP: the copy waits for old 150 (new 130); frames 120-129 are rendered
        self.assertEqual(pieces, [("copy", 0, 100, 0), ("render", 100, 130), ("copy", 130, 280, 150)])

    def test_merge_renders_through_a_short_copy(self):
        match = np.array([-1] * 30 + list(range(30, 60)) + [-1] * 30 + list(range(90, 300)), np.int64)
        pieces = P.plan(match, one_segment_cache(300), merge_frames=60)
        self.assertEqual(pieces[0], ("render", 0, 90))

    def test_nothing_cached_renders_everything(self):
        self.assertEqual(P.plan(np.full(50, -1, np.int64), None, 10), [("render", 0, 50)])


@needs_ffmpeg
class Joining(unittest.TestCase):
    """The copy-without-re-encoding path on real H.264: pieces cut on keyframes, joined, checked."""

    def test_pieces_join_frame_exact(self):
        d = scratch(self)
        C = os.path.join(d, "cache")
        os.makedirs(os.path.join(C, "chunks"))
        for name, src in (("a.mp4", "testsrc2"), ("b.mp4", "mandelbrot")):
            ffmpeg("-f", "lavfi", "-i", "%s=size=320x180:rate=30" % src, "-t", "4", "-c:v", "libx264", "-profile:v", "baseline",
                   "-g", "30", "-pix_fmt", "yuv420p", os.path.join(C, "chunks", name))
        segs = [{"file": "a.mp4", "start": 30, "n": 45}, {"file": "b.mp4", "start": 0, "n": 20}, {"file": "a.mp4", "start": 90, "n": 30}]
        parts = []
        for k, s in enumerate(segs):
            part = os.path.join(C, "p%d.h264" % k)
            ffmpeg("-ss", "%.6f" % ((s["start"] + 0.5) / 30), "-i", os.path.join(C, "chunks", s["file"]), "-map", "0:v:0", "-c", "copy",
                   "-frames:v", str(s["n"]), "-bsf:v", "h264_mp4toannexb", "-f", "h264", part)
            parts.append(part)
        joined = os.path.join(C, "j.h264")
        with open(joined, "wb") as out:
            for p in parts:
                with open(p, "rb") as f:
                    out.write(f.read())
        main = os.path.join(d, "main.mp4")
        ffmpeg("-framerate", "30", "-f", "h264", "-i", joined, "-c", "copy", main)
        self.assertEqual(P.probe_video(main)["frames"], 95)
        P.check_joins(main, segs, C, 30)                      # raises when a piece is off by a frame

    def test_audio_mix_places_each_sound(self):
        d = scratch(self)
        pub = os.path.join(d, "public")
        os.makedirs(pub)
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "1", os.path.join(pub, "s.wav"))
        with open(os.path.join(pub, "index.html"), "w") as f:
            f.write('<div id="stage" data-duration="3"><audio id="x" src="s.wav" data-start="1.5" data-duration="0.5" data-volume="0.5"></audio></div>')
        out = os.path.join(d, "a.wav")
        self.assertEqual(P.mix_audio(pub, 90, 30, out), 1)
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-f", "s16le", "-ac", "1", "-"], capture_output=True)
        a = np.frombuffer(r.stdout, np.int16).astype(np.float32)
        self.assertAlmostEqual(len(a) / 48000, 3.0, places=2)
        loud = np.flatnonzero(np.abs(a) > 1000) / 48000
        self.assertAlmostEqual(loud[0], 1.5, places=2)
        self.assertAlmostEqual(loud[-1], 2.0, places=2)
        self.assertLess(np.abs(a).max(), 0.55 * 32768)


@needs_ffmpeg
class Window(unittest.TestCase):
    def test_videos_cut_to_the_window_keep_their_frames(self):
        d = scratch(self)
        pub = os.path.join(d, "public")
        os.makedirs(os.path.join(pub, "img"))
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30", "-t", "20", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               os.path.join(pub, "input-video.mp4"))
        with open(os.path.join(pub, "img", "x.png"), "wb") as f:
            f.write(b"png")
        with open(os.path.join(pub, "index.html"), "w") as f:
            f.write('<div id="stage" data-duration="20"><video id="bg" src="input-video.mp4" data-start="2" data-duration="18" '
                    'data-media-start="1.5"></video><img src="img/x.png"></div>')
        dst = P.window_public(pub, 10.0, 12.0, 30, os.path.join(d, "win", "public"))
        with open(os.path.join(dst, "index.html")) as f:
            html = f.read()
        src = re.search(r'src="(win/[^"]+)"', html).group(1)
        ms = float(re.search(r'data-media-start="([0-9.]+)"', html).group(1))
        self.assertTrue(os.path.isfile(os.path.join(dst, "img", "x.png")))
        self.assertFalse(os.path.exists(os.path.join(dst, "input-video.mp4")))
        st = float(re.search(r'<video[^>]*data-start="([0-9.]+)"', html).group(1))
        self.assertLessEqual(st, 10.0)
        for t in (10.0, 11.0, 11.9667):          # composition time t shows media time 1.5 + (t - 2) in the original
            a = P.frame_md5(os.path.join(pub, "input-video.mp4"), round((1.5 + t - 2) * 30), 30)
            b = P.frame_md5(os.path.join(dst, src), round((ms + t - st) * 30), 30)
            self.assertEqual(a, b, t)


if __name__ == "__main__":
    unittest.main()
