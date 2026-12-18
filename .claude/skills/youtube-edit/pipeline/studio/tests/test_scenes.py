import json, os, shutil, subprocess, threading, unittest, urllib.parse, urllib.request
from helpers import temp_root, cleanup

SCRIPT = """# Script: T

Intro text that isn't a scene.

## Hook
> Hey y'all, Dennis Edson here.
> This is the hook.

→ demo: (~10s) the blog post title on screen

## Day 1: plug in
> Day one: connect Claude.

→ demo: (~60s) Settings, Connectors, HubSpot

```copy: Day 1, say hello
What's in my HubSpot account?
```

→ demo: the contacts list, hold 2 s
"""


class ScenesTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        import importlib, scenes
        importlib.reload(scenes); self.sc = scenes
        self.core.scaffold("v", "colleague", title="T", presenter="Caitlin")
        self.w = self.core.video_dir("v")
        open(os.path.join(self.w, "SCRIPT.md"), "w").write(SCRIPT)

    def tearDown(self):
        cleanup(self.root)

    def test_scenes_from_the_script(self):
        b = self.sc.load("v")
        self.assertEqual([(s["key"], s["kind"]) for s in b["scenes"]],
                         [("hook-read-1", "read"), ("hook-demo-1", "demo"), ("day-1-plug-in-read-1", "read"),
                          ("day-1-plug-in-demo-1", "demo"), ("day-1-plug-in-demo-2", "demo")])
        self.assertEqual(b["scenes"][0]["text"], "Hey y'all, Dennis Edson here. This is the hook.")
        self.assertEqual(b["scenes"][3]["text"], "(~60s) Settings, Connectors, HubSpot")
        self.assertEqual((b["who"], b["mode"], self.sc.route("v")), ("me", "files", "record"))

    def test_who_files_route_and_approval(self):
        self.sc.set_who("v", "*", "avatar")
        self.sc.set_who("v", "day-1-plug-in-demo-1", "me")
        b = self.sc.load("v")
        self.assertEqual([s["who"] for s in b["scenes"]], ["avatar", "avatar", "avatar", "me", "avatar"])
        self.assertEqual(self.sc.route("v"), "scenes")
        with self.assertRaises(KeyError):
            self.sc.set_who("v", "nope", "voice")
        with self.assertRaises(ValueError):
            self.sc.set_who("v", "*", "robot")
        os.makedirs(os.path.join(self.w, "materials"), exist_ok=True)
        open(os.path.join(self.w, "materials", "shot.png"), "wb").write(b"png")
        self.sc.attach("v", "hook-demo-1", "materials/shot.png", note="the post title")
        self.sc.attach("v", "hook-demo-1", "materials/shot.png", frm=1, to=3)
        f = self.sc.load("v")["scenes"][1]["files"]
        self.assertEqual(f, [{"file": "materials/shot.png", "note": "the post title", "from": 1.0, "to": 3.0}])
        with self.assertRaises(ValueError):
            self.sc.attach("v", "hook-demo-1", "../../etc/passwd")
        self.assertTrue(self.sc.set_need("v", "hook-read-1", "Dennis's avatar"))
        self.assertFalse(self.sc.set_need("v", "hook-read-1", "something else"))
        self.sc.approve("v")
        self.assertTrue(self.sc.load("v")["approved"])
        open(os.path.join(self.w, "SCRIPT.md"), "a").write("\n## Sign-off\n> Bye bye.\n")
        b = self.sc.load("v")
        self.assertEqual((b["approved"], b["stale"]), ("", True))
        self.sc.approve("v")
        self.sc.set_need("v", "hook-demo-1", "a title card")
        self.assertEqual(self.sc.load("v")["approved"], "")

    def test_who_records_the_screens(self):
        b = self.sc.load("v")
        self.assertEqual((b["screen"], {s["screen"] for s in b["scenes"]}), ("me", {"me"}))
        self.assertEqual(self.sc.to_record("v"), [])
        self.sc.set_screen("v", "*", "claude")
        self.sc.set_screen("v", "day-1-plug-in-demo-2", "me")
        self.assertEqual([s["key"] for s in self.sc.to_record("v")], ["hook-demo-1", "day-1-plug-in-demo-1"])
        self.sc.set_who("v", "day-1-plug-in-read-1", "voice")
        self.assertIn("day-1-plug-in-read-1", [s["key"] for s in self.sc.to_record("v")])
        os.makedirs(os.path.join(self.w, "scenes", "files"), exist_ok=True)
        open(os.path.join(self.w, "scenes", "files", "hook-demo-1.mp4"), "wb").write(b"mp4")
        self.sc.attach("v", "hook-demo-1", "scenes/files/hook-demo-1.mp4", note="Claude's take", by="claude")
        self.assertEqual(self.sc.load("v")["scenes"][1]["recorded"], 1)
        self.assertNotIn("hook-demo-1", [s["key"] for s in self.sc.to_record("v")])
        self.sc.set_screen("v", "*", "me")
        self.assertEqual(self.sc.to_record("v"), [])
        with self.assertRaises(ValueError):
            self.sc.set_screen("v", "*", "robot")
        with self.assertRaises(ValueError):
            self.sc.attach("v", "hook-demo-1", "scenes/files/hook-demo-1.mp4", by="someone")
        self.sc.approve("v")
        self.sc.set_screen("v", "hook-demo-1", "claude")
        self.assertTrue(self.sc.load("v")["approved"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_demo_match_and_frames(self):
        os.makedirs(os.path.join(self.w, "materials"), exist_ok=True)
        demo = os.path.join(self.w, "materials", "demo.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=6", demo], check=True)
        self.sc.set_demo("v", "materials/demo.mp4", "her video")
        self.sc.match("v", "hook-demo-1", "materials/demo.mp4", 1, 3, "the title")
        with self.assertRaises(ValueError):
            self.sc.match("v", "hook-read-1", "materials/demo.mp4", 3, 1)
        self.assertEqual(self.sc.frames("v"), 2)
        b = self.sc.load("v")
        self.assertEqual((b["mode"], b["demo"]["note"]), ("demo", "her video"))
        fr = b["scenes"][1]["frames"]
        self.assertEqual(len(fr), 2)
        self.assertTrue(all(os.path.isfile(os.path.join(self.w, f)) for f in fr))
        self.assertEqual(self.sc.route("v"), "scenes")


def has_drawtext():
    try:
        return "drawtext" in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    except OSError:
        return False


class PlaceholderTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        import importlib, scenes
        importlib.reload(scenes); self.sc = scenes
        self.core.scaffold("v", "problem", title="T")
        open(os.path.join(self.core.video_dir("v"), "SCRIPT.md"), "w").write(SCRIPT)

    def tearDown(self):
        cleanup(self.root)

    @unittest.skipUnless(has_drawtext(), "needs ffmpeg with drawtext")
    def test_placeholder_card(self):
        rel = self.sc.placeholder("v", "day-1-plug-in-demo-1", "Write tools set to Needs approval")
        self.assertTrue(os.path.getsize(os.path.join(self.core.video_dir("v"), rel)) > 1000)
        f = self.sc.load("v")["scenes"][3]["files"]
        self.assertEqual(f, [{"file": rel, "note": "Placeholder: Write tools set to Needs approval"}])
        with self.assertRaises(ValueError):
            self.sc.placeholder("v", "day-1-plug-in-demo-1", "  ")

    def test_a_waiting_scene_leaves_record_with_claude_until_its_day(self):
        k = "day-1-plug-in-demo-1"
        self.sc.set_screen("v", k, "claude")
        self.assertIn(k, [s["key"] for s in self.sc.to_record("v")])
        self.sc.set_wait("v", k, "2999-01-04", "needs Monday's scheduled run")
        s = next(x for x in self.sc.load("v")["scenes"] if x["key"] == k)
        self.assertEqual(s["wait"], {"until": "2999-01-04", "why": "needs Monday's scheduled run"})
        self.assertNotIn(k, [s["key"] for s in self.sc.to_record("v")])
        self.sc.set_wait("v", k, "2000-01-03", "its day has come")
        self.assertIsNone(next(x for x in self.sc.load("v")["scenes"] if x["key"] == k)["wait"])
        self.assertIn(k, [s["key"] for s in self.sc.to_record("v")])
        self.sc.set_wait("v", k, "", "until Dennis says")
        self.assertNotIn(k, [s["key"] for s in self.sc.to_record("v")])
        self.sc.set_wait("v", k)
        self.assertIn(k, [s["key"] for s in self.sc.to_record("v")])
        with self.assertRaises(ValueError):
            self.sc.set_wait("v", k, "next monday")

    def test_a_real_take_replaces_the_placeholder(self):
        self.sc.placeholder("v", "day-1-plug-in-demo-1", "Write tools set to Needs approval")
        os.makedirs(os.path.join(self.core.video_dir("v"), "scenes", "files"), exist_ok=True)
        open(os.path.join(self.core.video_dir("v"), "scenes", "files", "take.mp4"), "wb").write(b"x")
        self.sc.attach("v", "day-1-plug-in-demo-1", "scenes/files/take.mp4", note="Claude's take", by="claude")
        f = self.sc.load("v")["scenes"][3]["files"]
        self.assertEqual([x["file"] for x in f], ["scenes/files/take.mp4"])


class ScenesServerTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        import importlib, scenes, server
        importlib.reload(scenes); importlib.reload(server)
        self.server = server.make_server(0); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.core.scaffold("v", "problem", title="T")
        self.w = self.core.video_dir("v")
        open(os.path.join(self.w, "SCRIPT.md"), "w").write(SCRIPT)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        cleanup(self.root)

    def call(self, path, body=None, data=None):
        h = {"X-Studio": "1", "Content-Type": "application/octet-stream" if data is not None else "application/json"}
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), method="POST" if body is not None or data is not None else "GET",
                                     data=data if data is not None else (json.dumps(body).encode() if body is not None else None), headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_avatar_on_a_silent_demo_scene_writes_its_voice_over(self):
        import server, stat, tempfile, time
        b = tempfile.mkdtemp(); c = os.path.join(b, "claude")
        open(c, "w").write('#!/bin/sh\nprintf \'{"result": "ok", "is_error": false}\\n\'\n'); os.chmod(c, 0o755)
        os.environ.update(STUDIO_CLAUDE=c, STUDIO_TEST_VOICEOVER="1")
        server.VOICEOVER_DELAY = 0.2
        try:
            self.call("/api/videos/v/scenes", {"key": "day-1-plug-in-demo-1", "who": "avatar"})
            self.call("/api/videos/v/scenes", {"key": "*", "who": "avatar"})          # a row of clicks: one run
            self.assertFalse([j for j in self.core.jobs("v") if j["label"] == server.VOICEOVER_LABEL])
            for _ in range(60):
                runs = [j for j in self.core.jobs("v") if j["label"] == server.VOICEOVER_LABEL]
                if runs:
                    break
                time.sleep(0.05)
            self.assertEqual(len(runs), 1)
            prompt = runs[0]["argv"][2]
            self.assertIn("day-1-plug-in-demo-1", prompt)
            self.assertNotIn("-read-", prompt.split("The scenes:")[1].splitlines()[0])
            self.sc_set = __import__("scenes")
            for s in server.needs_voiceover("v"):
                self.sc_set.set_says("v", s["key"], "Here's the Connect click.")
            self.assertEqual(server.needs_voiceover("v"), [])
            self.call("/api/videos/v/scenes", {"key": "*", "who": "me"})
            self.assertEqual(server.needs_voiceover("v"), [])
        finally:
            for k in ("STUDIO_CLAUDE", "STUDIO_TEST_VOICEOVER"):
                os.environ.pop(k, None)

    def test_board_over_http(self):
        st, d = self.call("/api/videos/v")
        self.assertEqual((d["route"], len(d["scenes"]["scenes"])), ("record", 5))
        st, b = self.call("/api/videos/v/scenes", {"key": "*", "who": "avatar"})
        self.assertEqual({s["who"] for s in b["scenes"]}, {"avatar"})
        st, b = self.call("/api/videos/v/scenes/file?scene=day-1-plug-in-demo-1&file=" + urllib.parse.quote("connect.mov"), data=b"movie")
        self.assertEqual(b["scenes"][3]["files"][0]["file"], "scenes/files/connect.mov")
        st, b = self.call("/api/videos/v/scenes/file-note", {"scene": "day-1-plug-in-demo-1", "file": "scenes/files/connect.mov", "note": "the Connect click"})
        self.assertEqual(b["scenes"][3]["files"][0]["note"], "the Connect click")
        st, b = self.call("/api/videos/v/scenes/demo?file=demo.mp4", data=b"demo")
        self.assertEqual((b["mode"], b["demo"]["file"]), ("demo", "scenes/files/demo.mp4"))
        st, b = self.call("/api/videos/v/scenes/file-remove", {"scene": "day-1-plug-in-demo-1", "file": "scenes/files/connect.mov"})
        self.assertEqual(b["scenes"][3]["files"], [])
        self.assertFalse(os.path.exists(os.path.join(self.w, "scenes", "files", "connect.mov")))
        st, b = self.call("/api/videos/v/scenes/approve", {"yes": True})
        self.assertTrue(b["approved"])
        self.assertEqual(self.call("/api/videos/v/scenes", {"key": "*", "who": "robot"})[0], 400)
        self.assertEqual(self.call("/api/videos/v/scenes/file?scene=x&file=" + urllib.parse.quote("../../x"), data=b"x")[0] in (400, 404), True)
        st, d = self.call("/api/videos/v")
        self.assertEqual(d["route"], "scenes")

    def test_record_with_claude_over_http(self):
        os.environ["STUDIO_CLAUDE"] = "true"
        try:
            self.assertEqual(self.call("/api/videos/v/scenes/record", {})[0], 400)
            st, b = self.call("/api/videos/v/scenes/screen", {"key": "*", "screen": "claude"})
            self.assertEqual({s["screen"] for s in b["scenes"]}, {"claude"})
            self.assertEqual(self.call("/api/videos/v/scenes/screen", {"key": "*", "screen": "robot"})[0], 400)
            st, r = self.call("/api/videos/v/scenes/record", {})
            self.assertEqual(st, 200)
            j = self.core.job("v", r["job"])
            self.assertEqual((j["label"], j["phase"], j["step"]), ("Record the screens: 3 scenes", "recording", "scenes"))
            self.assertIn("scene 2 (hook-demo-1), scene 4 (day-1-plug-in-demo-1)", j["argv"][2])
            self.assertIn("demo.mjs", j["argv"][2])
            self.assertNotIn("{name}", j["argv"][2])
        finally:
            os.environ.pop("STUDIO_CLAUDE", None)


if __name__ == "__main__":
    unittest.main()


FAKE_YT = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
a = sys.argv[1:]
if a[:1] != ["heygen"]:
    print(json.dumps({"ok": True})); sys.exit(0)
op, name = a[1], a[2]
w = os.path.join(os.environ["STUDIO_ROOT"], "videos", name)
p = os.path.join(w, "heygen", "lines.json"); os.makedirs(os.path.dirname(p), exist_ok=True)
store = json.load(open(p)) if os.path.exists(p) else {"lines": []}
if op == "say":
    text, mode = a[3], a[a.index("--mode") + 1]
    n = max([int(l["id"][1:]) for l in store["lines"]] + [0]) + 1
    line = {"id": "h%d" % n, "text": text, "mode": mode, "status": "draft", "quote": {"seconds": 2.0, "credits": 0.7 if mode == "avatar" else 1, "free": False}, "file": None, "duration": None}
    for k in ("--motion", "--gestures"):
        if k in a:
            line[k[2:]] = a[a.index(k) + 1]
    store["lines"].append(line)
elif op == "make":
    line = next(l for l in store["lines"] if l["id"] == a[3])
    out = os.path.join(w, "heygen", "%s.%s" % (line["id"], "mp4" if line["mode"] == "avatar" else "wav"))
    src = ["-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=2", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest"] if line["mode"] == "avatar" else ["-f", "lavfi", "-i", "sine=frequency=330:duration=2"]
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + src + [out], check=True)
    line.update(status="made", file=os.path.relpath(out, w), duration=2.0)
elif op == "drop":
    store["lines"] = [l for l in store["lines"] if l["id"] != a[3]]; line = {"id": a[3]}
json.dump(store, open(p, "w"))
print(json.dumps({"ok": True, "line": line}))
'''


class ScenesMakeTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        import importlib, scenes
        importlib.reload(scenes); self.sc = scenes
        self.yt = os.path.join(self.root, "fake-yt"); open(self.yt, "w").write(FAKE_YT); os.chmod(self.yt, 0o755)
        os.environ["STUDIO_YT"] = self.yt
        self.core.scaffold("v", "problem", title="T")
        self.w = self.core.video_dir("v")
        open(os.path.join(self.w, "SCRIPT.md"), "w").write(SCRIPT)

    def tearDown(self):
        os.environ.pop("STUDIO_YT", None)
        cleanup(self.root)

    @unittest.skipUnless(has_drawtext(), "needs ffmpeg with drawtext")
    def test_quote_make_and_preview(self):
        self.sc.set_who("v", "*", "avatar")
        self.sc.set_who("v", "day-1-plug-in-demo-2", "voice")
        self.sc.set_says("v", "hook-demo-1", "Here is her post.")
        self.sc.set_says("v", "day-1-plug-in-demo-1", "Settings, Connectors, Connect.")
        m = self.sc.make_state("v")
        self.assertEqual((len(m["rows"]), m["unquoted"], m["silent"]), (5, 4, [5]))
        self.assertEqual(self.sc.heygen_quote("v"), 4)
        m = self.sc.make_state("v")
        self.assertEqual((m["to_make"], m["credits"], m["unquoted"]), (4, 2.8, 0))
        with self.assertRaises(ValueError):
            self.sc.heygen_make("v", "1")
        self.assertEqual(self.sc.heygen_make("v", self.sc.credits_text(m["credits"])), 4)
        m = self.sc.make_state("v")
        self.assertEqual((m["made"], m["to_make"]), (4, 0))
        self.sc.set_says("v", "hook-demo-1", "Here is her blog post.")
        m = self.sc.make_state("v")
        self.assertEqual([r["stale"] for r in m["rows"]], [False, True, False, False, False])
        out = os.path.join(self.w, self.sc.preview("v"))
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(d, 2 + 2.5 + 2 + 2 + 2.5, delta=0.6)
        m = self.sc.make_state("v")
        self.assertEqual((m["preview"], m["poster"]), ("review/scenes-preview.mp4", "review/scenes-preview.jpg"))
        self.assertTrue(os.path.isfile(os.path.join(self.w, m["poster"])))

    def _row(self, key):
        return {r["key"]: r for r in self.sc.make_state("v")["rows"]}[key]

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_the_cut_waits_for_every_scene_to_be_made(self):
        import io, contextlib, start_cut
        self.sc.set_who("v", "*", "avatar")
        self.sc.set_says("v", "hook-demo-1", "Here is her post.")
        self.sc.set_says("v", "day-1-plug-in-demo-1", "Settings, Connectors, Connect.")
        g = self.sc.cut_ready("v")
        self.assertFalse(g["ready"])
        self.assertEqual(g["blockers"], ["Scenes 1, 2, 3 and 4 need a quote (free), then making: Make it"])
        self.assertEqual(g["warnings"], ["Scene 5 has nothing to say, so the cut leaves it out",
                                         "Scenes 2 and 4 have no footage, so the cut shows your avatar there"])
        self.sc.heygen_quote("v")
        self.assertEqual(self.sc.cut_ready("v")["blockers"], ["Scenes 1, 2, 3 and 4 are still to make, about 2.8 credits: Make it"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            start_cut.assign("v")
        self.assertIn("not ready for the cut: Scenes 1, 2, 3 and 4 are still to make", out.getvalue())
        self.sc.heygen_make("v", self.sc.credits_text(self.sc.make_state("v")["credits"]))
        g = self.sc.cut_ready("v")
        self.assertEqual((g["ready"], g["summary"]), (True, "4 of 4 lines made"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            start_cut.assign("v")
        self.assertEqual(out.getvalue().strip(), "scenes: 4 of 4 lines made")
        self.assertEqual(self.core.load_video("v")["phase"], "ideation")
        self.sc.set_who("v", "day-1-plug-in-read-1", "me")
        self.assertIn("Scene 3 is set to you (Me)", self.sc.cut_ready("v")["blockers"][0])
        self.sc.set_who("v", "day-1-plug-in-read-1", "voice")
        self.assertEqual([b.split(" is set")[0] for b in self.sc.cut_ready("v")["blockers"]][:1], ["Scene 3"])
        self.sc.set_who("v", "day-1-plug-in-read-1", "avatar")
        self.assertTrue(self.sc.cut_ready("v")["ready"])
        self.assertEqual(self.sc.cut_route("v"), "scenes")
        open(os.path.join(self.w, "raw", "camera.mov"), "wb").write(b"x")
        self.assertEqual(self.sc.cut_route("v"), "record")

    def test_a_scene_keeps_its_own_heygen_direction(self):
        self.sc.set_who("v", "*", "avatar")
        key = "hook-read-1"
        self.sc.set_scene_heygen("v", key, motion="Hands  low, no wave.")
        self.sc.heygen_quote("v")
        r = self._row(key)
        self.assertEqual(self.sc.heygen_lines("v")[r["line"]].get("motion"), "Hands low, no wave.")
        self.assertEqual((r["stale"], r["own"]), (False, {"motion": "Hands low, no wave."}))
        self.assertEqual(self.sc._state("v")["scenes"][key]["heygen"], {"motion": "Hands low, no wave.", "line": r["line"]})
        self.assertNotIn("motion", self.sc.heygen_lines("v")[self._row("day-1-plug-in-read-1")["line"]])
        self.sc.set_scene_heygen("v", key, motion="")
        self.assertTrue(self._row(key)["stale"])
        with self.assertRaises(ValueError):
            self.sc.set_scene_heygen("v", key, gestures="more")

    def test_a_reworded_note_or_a_beat_spoken_by_another_line_is_no_change(self):
        self.sc.set_who("v", "*", "avatar")
        key = "hook-demo-1"
        self.sc.set_says("v", key, 'Hi there. [Only if live: "Link below."] Bye now.')
        self.sc.heygen_quote("v")
        self.sc.set_says("v", key, 'Hi there. [Only if live: "The link is below."] Bye now.')
        self.assertFalse(self._row(key)["stale"])
        self.sc.set_says("v", key, "Hello there. Bye now.")
        self.assertTrue(self._row(key)["stale"])
        other = self.sc._yt("heygen", "say", "v", "Hello there.", "--mode", "avatar", "--json")["line"]["id"]
        json.dump({"scenes": {key: {"beats": [{"s": [1, 1], "line": other}, {"s": [2, 2], "drop": True}, {"s": [3, 3]}]}}},
                  open(os.path.join(self.w, "scenes-cut.json"), "w"))
        self.assertFalse(self._row(key)["stale"])
        self.sc.set_says("v", key, "Hello there. See you.")
        self.assertTrue(self._row(key)["stale"])

    @unittest.skipUnless(has_drawtext(), "needs ffmpeg with drawtext")
    def test_attached_clips_play_in_order_instead_of_the_match(self):
        d = os.path.join(self.w, "scenes", "files"); os.makedirs(d, exist_ok=True)
        for n, color in (("a", "red"), ("b", "blue")):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=%s:size=320x180:rate=30:duration=1" % color, "-pix_fmt", "yuv420p",
                            os.path.join(d, n + ".mp4")], check=True)
        self.sc.set_who("v", "day-1-plug-in-demo-1", "avatar")
        self.sc.attach("v", "day-1-plug-in-demo-1", "scenes/files/a.mp4")
        self.sc.attach("v", "day-1-plug-in-demo-1", "scenes/files/b.mp4")
        self.sc.preview("v")
        n = [s for s in self.sc.load("v")["scenes"] if s["key"] == "day-1-plug-in-demo-1"][0]["n"]
        reel = os.path.join(self.w, "work", "scenes-preview", "reel-%02d.mp4" % n)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", reel], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(d, 2.0, delta=0.2)

    def _reel_secs(self, key):
        n = [s for s in self.sc.load("v")["scenes"] if s["key"] == key][0]["n"]
        reel = os.path.join(self.w, "work", "scenes-preview", "reel-%02d.mp4" % n)
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", reel], capture_output=True, text=True).stdout)

    def test_a_clips_trim_is_kept_in_the_preview(self):
        d = os.path.join(self.w, "scenes", "files"); os.makedirs(d, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:size=320x180:rate=30:duration=3", "-pix_fmt", "yuv420p",
                        os.path.join(d, "a.mp4")], check=True)
        self.sc.set_who("v", "day-1-plug-in-demo-1", "avatar")
        self.sc.attach("v", "day-1-plug-in-demo-1", "scenes/files/a.mp4", frm=1, to=2)
        self.sc.preview("v")
        self.assertAlmostEqual(self._reel_secs("day-1-plug-in-demo-1"), 1.0, delta=0.2)

    def test_clips_longer_than_the_line_play_faster_to_fit_it(self):
        key = "day-1-plug-in-demo-1"
        self.sc.set_who("v", key, "avatar")
        s = [s for s in self.sc.load("v")["scenes"] if s["key"] == key][0]
        line = max(2.5, len((s.get("says") or "").split()) / 3.0)
        d = os.path.join(self.w, "scenes", "files"); os.makedirs(d, exist_ok=True)
        for n, color in (("a", "red"), ("b", "blue")):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=%s:size=320x180:rate=30:duration=%.2f" % (color, line * 1.5),
                            "-pix_fmt", "yuv420p", os.path.join(d, n + ".mp4")], check=True)
            self.sc.attach("v", key, "scenes/files/%s.mp4" % n)
        self.sc.preview("v")
        self.assertAlmostEqual(self._reel_secs(key), line, delta=0.25)

    @unittest.skipUnless(has_drawtext(), "needs ffmpeg with drawtext")
    def test_a_gif_on_a_scene_goes_in_the_preview(self):
        g = os.path.join(self.w, "scenes", "files", "screen.gif"); os.makedirs(os.path.dirname(g), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10:duration=0.6", "-loop", "0", g], check=True)
        self.sc.attach("v", "hook-demo-1", "scenes/files/screen.gif")
        out = os.path.join(self.w, self.sc.preview("v"))
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout)
        self.assertGreater(d, 5)
