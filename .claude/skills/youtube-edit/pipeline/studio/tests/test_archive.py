import json, os, subprocess, sys, tempfile, unittest, zipfile
from helpers import temp_root, cleanup

ARCHIVE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "archive.py")


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        self.drive = tempfile.mkdtemp(prefix="drive-")
        self.core.scaffold("v", "problem", title="T")
        self.w = self.core.video_dir("v")
        put = lambda rel, data: (os.makedirs(os.path.dirname(os.path.join(self.w, rel)), exist_ok=True),
                                 open(os.path.join(self.w, rel), "wb").write(data))
        put("v-full-4k-music.mp4", b"final" * 1000)
        put("heygen/h1.mp4", b"clip" * 500); put("heygen/lines.json", b'{"lines": []}')
        put("work/parts/face-001.mkv", b"part" * 300); put("work/huge.log", b"x" * (6 * 1024 * 1024))
        put("public/.hyperframes/snap/frame-01.png", b"png"); put("heygen/.lines.lock", b"")
        put("youtube/timeline.json", json.dumps({"profile": "hubspot"}).encode())
        put("youtube/metadata.json", json.dumps({"campaign": "hubspot-headless"}).encode())
        put("youtube/thumbnail-1.jpg", b"jpg"); put("youtube/captions.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHi\n")
        put("youtube/YOUTUBE.md", b"# YouTube: v\n"); put("SCRIPT.md", b"## Hook\n> Hi.\n"); put(".DS_Store", b"x")
        put("youtube/drive.json", b'{"folder": "an earlier yt drive", "files": []}')   # rewritten mid-run (that broke the first real archive)
        put("state.json", json.dumps({"stage": "done", "history": [{"stage": "done", "at": "2026-12-14 21:09:56", "note": ""}]}).encode())
        self.catalog("published")

    def catalog(self, status):
        os.makedirs(os.path.join(self.root, "catalog"), exist_ok=True)
        open(os.path.join(self.root, "catalog", "VIDEOS.md"), "w").write(
            "# Video catalog\n\n<!-- video:v -->\n### T\n\n- **Status:** %s\n<!-- /video:v -->\n" % status)

    def tearDown(self):
        cleanup(self.root)
        subprocess.run(["rm", "-rf", self.drive])

    def run_(self, *args):
        env = dict(os.environ, DRIVE_ROOT=self.drive, STUDIO_ROOT=self.root)
        return subprocess.run([sys.executable, ARCHIVE, self.w, *args], capture_output=True, text=True, env=env)

    def test_archive_then_restore(self):
        r = self.run_("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("v-project.zip", r.stdout); self.assertIn("dry run", r.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.w, "heygen", "h1.mp4")))
        r = self.run_()
        self.assertNotEqual(r.returncode, 0); self.assertIn("--yes", r.stderr)

        r = self.run_("--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dest = os.path.join(self.drive, "2026", "12_December", "headless")
        self.assertTrue(os.path.isfile(os.path.join(dest, "v-full-4k-music.mp4")))
        with zipfile.ZipFile(os.path.join(dest, "v-project.zip")) as z:
            names = set(z.namelist())
            self.assertIsNone(z.testzip())
        self.assertIn("v/heygen/h1.mp4", names); self.assertIn("v/SCRIPT.md", names); self.assertIn("v/work/huge.log", names)
        self.assertNotIn("v/v-full-4k-music.mp4", names); self.assertNotIn("v/.DS_Store", names)
        self.assertIn("v/public/.hyperframes/snap/frame-01.png", names); self.assertNotIn("v/heygen/.lines.lock", names)
        self.assertFalse(os.path.exists(os.path.join(self.w, "public", ".hyperframes", "snap", "frame-01.png")))
        for gone in ("v-full-4k-music.mp4", "heygen/h1.mp4", "work/parts/face-001.mkv", "work/huge.log", "youtube/thumbnail-1.jpg"):
            self.assertFalse(os.path.exists(os.path.join(self.w, gone)), gone)
        for stays in ("SCRIPT.md", "heygen/lines.json", "youtube/YOUTUBE.md", "youtube/captions.srt", "video.json", "state.json"):
            self.assertTrue(os.path.isfile(os.path.join(self.w, stays)), stays)
        self.assertFalse(os.path.isdir(os.path.join(self.w, "work", "parts")))
        arc = self.core.load_video("v")["archived"]
        self.assertEqual((arc["zip"], arc["folder"]), ("v-project.zip", dest))
        self.assertEqual(json.load(open(os.path.join(self.w, "youtube", "drive.json")))["project"]["file"], "v-project.zip")
        self.assertIn("already archived", self.run_("--yes").stderr)

        open(os.path.join(self.w, "SCRIPT.md"), "w").write("## Hook\n> Changed after the archive.\n")
        r = self.run_("--restore")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(open(os.path.join(self.w, "heygen", "h1.mp4"), "rb").read(), b"clip" * 500)
        self.assertTrue(os.path.isfile(os.path.join(self.w, "work", "parts", "face-001.mkv")))
        self.assertIn("Changed after the archive", open(os.path.join(self.w, "SCRIPT.md")).read())
        self.assertNotIn("archived", self.core.load_video("v"))

    def test_waits_for_the_upload_unless_forced(self):
        self.catalog("drafted, not published")
        r = self.run_("--yes")
        self.assertNotEqual(r.returncode, 0); self.assertIn("isn't published yet", r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.w, "v-full-4k-music.mp4")))
        self.assertIn("not published yet", self.run_("--dry-run").stdout)
        r = self.run_("--yes", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.isfile(os.path.join(self.w, "v-full-4k-music.mp4")))

    def test_refuses_while_a_stage_runs_or_without_the_finished_video(self):
        json.dump({"stage": "rendering", "history": []}, open(os.path.join(self.w, "state.json"), "w"))
        self.assertIn("rendering", self.run_("--yes").stderr)
        json.dump({"stage": "done", "history": []}, open(os.path.join(self.w, "state.json"), "w"))
        os.remove(os.path.join(self.w, "v-full-4k-music.mp4"))
        r = self.run_("--yes")
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.w, "heygen", "h1.mp4")))


if __name__ == "__main__":
    unittest.main()
