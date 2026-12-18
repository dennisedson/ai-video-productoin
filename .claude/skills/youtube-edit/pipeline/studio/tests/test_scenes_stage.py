import json, os, shutil, subprocess, sys, tempfile, unittest
from helpers import STUDIO

SK = os.path.dirname(os.path.dirname(STUDIO))
CLAUDE = """printf '%s' "$2" > videos/sv/work/prompt.txt
printf '{"face": "left", "scenes": {}}' > videos/sv/scenes-cut.json
printf '{"result": "cut planned", "is_error": false, "total_cost_usd": 0.01, "num_turns": 1}\\n'"""


def drawtext():
    try:
        return "drawtext" in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    except OSError:
        return False


def numpy_ok():
    try:
        return bool(__import__("numpy"))
    except ImportError:
        return False


def tool(path, name, body):
    p = os.path.join(path, name)
    open(p, "w").write("#!/bin/sh\n" + body + "\n")
    os.chmod(p, 0o755)
    return p


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + list(args), check=True)


@unittest.skipUnless(shutil.which("ffmpeg") and drawtext() and numpy_ok(), "needs ffmpeg with drawtext, and numpy")
class ScenesStageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scenes-stage-")
        self.sk = os.path.join(self.tmp, ".claude", "skills", "youtube-edit")
        shutil.copytree(os.path.join(SK, "pipeline"), os.path.join(self.sk, "pipeline"),
                        ignore=shutil.ignore_patterns("__pycache__", ".playwright-cli", "tests", "web", "demo"))
        b = os.path.join(self.tmp, "bin"); os.makedirs(b)
        os.symlink(sys.executable, os.path.join(b, "python3"))
        for n in ("osascript", "terminal-notifier"):
            tool(b, n, "exit 0")
        claude = tool(b, "claude", CLAUDE)
        open(os.path.join(self.sk, "pipeline", "config.sh"), "w").write(
            'CLAUDE_BIN="%s"\nEXTRA_PATH="%s:%s"\nBUDGET_USD="1"\nMODEL=""\nRENDER_HOST_DIR=""\nPRIORITY="normal"\n'
            % (claude, b, os.path.dirname(shutil.which("ffmpeg"))))
        self.w = w = os.path.join(self.tmp, "videos", "sv")
        for d in ("heygen", "scenes/files", "raw", "work", "pipeline"):
            os.makedirs(os.path.join(w, d))
        for lid in ("h1", "h2"):
            ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=2", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
               "-shortest", "-pix_fmt", "yuv420p", os.path.join(w, "heygen", lid + ".mp4"))
        ff("-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=3", "-pix_fmt", "yuv420p", os.path.join(w, "scenes", "files", "take.mp4"))
        json.dump({"name": "sv", "title": "T", "origin": "problem", "profile": "hubspot", "phase": "recording", "phases": {}},
                  open(os.path.join(w, "video.json"), "w"))
        open(os.path.join(w, "SCRIPT.md"), "w").write("# Script: T\n\n## Hook\n> Hey there, this is the hook.\n\n→ demo: the post on screen\n\n→ demo: the end card\n")
        json.dump({"who": "avatar", "scenes": {"hook-read-1": {"heygen": {"line": "h1"}},
                                               "hook-demo-1": {"says": "Here is the post.", "files": [{"file": "scenes/files/take.mp4", "note": "the post"}],
                                                               "heygen": {"line": "h2"}}}}, open(os.path.join(w, "scenes.json"), "w"))
        self.lines = [{"id": "h1", "text": "Hey there, this is the hook.", "mode": "avatar", "status": "made", "file": "heygen/h1.mp4", "duration": 2.0},
                      {"id": "h2", "text": "Here is the post.", "mode": "avatar", "status": "made", "file": "heygen/h2.mp4", "duration": 2.0}]
        self.save_lines()
        for lid, words in (("h1", "Hey there, this is the hook."), ("h2", "Here is the post.")):
            d = os.path.join(w, "work", "scenes-cut", "tx", lid); os.makedirs(d)
            json.dump([{"text": t, "start": round(0.1 + i * 0.3, 2), "end": round(0.35 + i * 0.3, 2)} for i, t in enumerate(words.split())],
                      open(os.path.join(d, "transcript.json"), "w"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def save_lines(self):
        json.dump({"lines": self.lines}, open(os.path.join(self.w, "heygen", "lines.json"), "w"))

    def stage(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
        return subprocess.run(["/bin/bash", os.path.join(self.sk, "pipeline", "stage.sh"), "sv", "cut"], capture_output=True, text=True,
                              env=env, timeout=900)

    def state(self):
        return json.load(open(os.path.join(self.w, "state.json")))

    def test_a_scenes_video_cuts_to_checkpoint_a(self):
        r = self.stage()
        st = self.state()
        self.assertEqual(st["stage"], "awaiting-A", r.stdout[-3000:] + r.stderr[-2000:])
        self.assertEqual([h["stage"] for h in st["history"]], ["cutting", "awaiting-A"])
        for f in ("PAPER-CUT.md", "layout.json", "transcript.json", "public/input-video.mp4", "public/screen.mp4", "review/cut-review.mp4", "REVIEW-A.html"):
            self.assertTrue(os.path.isfile(os.path.join(self.w, f)), f)
        self.assertIn("Left out of the cut: scene 3, Hook (nothing to say).", open(os.path.join(self.w, "PAPER-CUT.md")).read())
        prompt = open(os.path.join(self.w, "work", "prompt.txt")).read()
        self.assertIn("videos/sv/scenes-cut.json", prompt)
        self.assertNotIn("{NAME}", prompt); self.assertNotIn("{W}", prompt)
        self.assertIn("claude: ok", r.stdout)

    def test_a_scene_still_to_make_stops_it_and_says_why(self):
        self.lines[1].update(status="draft", quote={"credits": 1.5})
        self.save_lines()
        self.stage()
        st = self.state()
        self.assertEqual(st["stage"], "failed")
        self.assertEqual(st["history"][-1]["note"], "cut: not ready: Scene 2 is still to make, about 1.5 credits: Make it")
        sys.path.insert(0, STUDIO)
        import core
        self.assertEqual(core.derive_phase({"phase": "recording"}, st), "recording")
        self.assertFalse(os.path.exists(os.path.join(self.w, "work", "prompt.txt")))


if __name__ == "__main__":
    unittest.main()
