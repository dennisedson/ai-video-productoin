import os, shutil, subprocess, tempfile, unittest
from helpers import temp_root, cleanup


class ScenesCutTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        import importlib, scenes, scenes_cut
        importlib.reload(scenes); self.sc = importlib.reload(scenes_cut)
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        cleanup(self.root)

    def clip(self, name, secs):
        p = os.path.join(self.tmp, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=%s" % secs,
                        "-pix_fmt", "yuv420p", p], check=True)
        return p

    def test_the_words_are_spelled_as_written_and_timed_from_the_transcript(self):
        tx = [{"text": "Thanks", "start": 0.1, "end": 0.4}, {"text": "to", "start": 0.4, "end": 0.5},
              {"text": "Caitlin", "start": 0.5, "end": 0.9}, {"text": "Seegerist.", "start": 0.9, "end": 1.5}]
        w = self.sc.align("Thanks to Caitlin Siegrist.".split(), tx)
        self.assertEqual([x["text"] for x in w], ["Thanks", "to", "Caitlin", "Siegrist."])
        self.assertEqual((w[0]["start"], w[2]["end"]), (0.1, 0.9))
        self.assertAlmostEqual(w[3]["start"], 0.9, places=2)       # the misheard word fills the transcript's gap
        self.assertAlmostEqual(w[3]["end"], 1.5, places=2)

    def test_a_line_the_transcriber_cant_hear_spreads_its_words(self):
        import json
        v = os.path.join(self.root, "videos", "v")
        os.makedirs(os.path.join(v, "heygen")); os.makedirs(os.path.join(v, "work", "scenes-cut", "tx", "h9"))
        json.dump({"lines": [{"id": "h9", "text": "Buh bye.", "status": "made", "duration": 2.0}]}, open(os.path.join(v, "heygen", "lines.json"), "w"))
        json.dump([], open(os.path.join(v, "work", "scenes-cut", "tx", "h9", "transcript.json"), "w"))
        w = self.sc.words("v", "h9")
        self.assertEqual([(x["text"], x["start"], x["end"]) for x in w], [("Buh", 0.0, 1.0), ("bye.", 1.0, 2.0)])

    def test_the_heygen_list_says_which_scene_each_line_is(self):
        import json, importlib, server
        importlib.reload(server)
        v = os.path.join(self.root, "videos", "v"); os.makedirs(os.path.join(v, "heygen"))
        json.dump({"name": "v", "profile": "hubspot"}, open(os.path.join(v, "video.json"), "w"))
        open(os.path.join(v, "SCRIPT.md"), "w").write("# Script: T\n\n## Hook\n> Hey y'all.\n\n## Sign-off\n> Bye bye.\n")
        rows = [{"key": "hook-read-1", "n": 1, "section": "Hook", "line": "h15"}, {"key": "sign-off-read-1", "n": 2, "section": "Sign-off", "line": "h27"}]
        json.dump({"scenes": {"sign-off-read-1": {"beats": [{"s": [1, 1], "line": "h37"}]}}}, open(os.path.join(v, "scenes-cut.json"), "w"))
        orig_route, orig_state = server.scenes.route, server.scenes.make_state
        server.scenes.route = lambda n: "scenes"; server.scenes.make_state = lambda n: {"rows": rows}
        try:
            uses = server.heygen_uses("v")
        finally:
            server.scenes.route, server.scenes.make_state = orig_route, orig_state
        self.assertEqual(uses["h15"], (1, "Scene 1 · Hook"))
        self.assertEqual(uses["h37"][0], 2)
        self.assertNotIn("h1", uses)                      # an old test line: listed under "not in the video"

    def test_a_silent_or_skipped_scene_is_left_out_of_the_cut(self):
        import json
        v = os.path.join(self.root, "videos", "v"); os.makedirs(os.path.join(v, "heygen"))
        json.dump({"name": "v", "profile": "hubspot"}, open(os.path.join(v, "video.json"), "w"))
        open(os.path.join(v, "SCRIPT.md"), "w").write("# Script: T\n\n## Hook\n> Hey y'all.\n\n→ demo: the end card\n\n## Sign-off\n> Bye bye.\n")
        json.dump({"who": "avatar", "scenes": {"hook-read-1": {"heygen": {"line": "h1"}}, "sign-off-read-1": {"heygen": {"line": "h2"}}}},
                  open(os.path.join(v, "scenes.json"), "w"))
        lines = [{"id": "h1", "text": "Hey y'all.", "mode": "avatar", "status": "made", "file": "heygen/h1.mp4", "duration": 1.0},
                 {"id": "h2", "text": "Bye bye.", "mode": "avatar", "status": "made", "file": "heygen/h2.mp4", "duration": 1.0}]
        json.dump({"lines": lines}, open(os.path.join(v, "heygen", "lines.json"), "w"))
        left = []
        self.assertEqual([s["key"] for s in self.sc.board("v", left)], ["hook-read-1", "sign-off-read-1"])
        self.assertEqual([(s["n"], why) for s, why in left], [(2, "nothing to say")])
        json.dump({"scenes": {"sign-off-read-1": {"skip": True}}}, open(os.path.join(v, "scenes-cut.json"), "w"))
        left = []
        self.assertEqual([s["key"] for s in self.sc.board("v", left)], ["hook-read-1"])
        self.assertEqual([why for s, why in left], ["nothing to say", "skipped in scenes-cut.json"])
        lines[0]["status"] = "draft"
        json.dump({"lines": lines}, open(os.path.join(v, "heygen", "lines.json"), "w"))
        with self.assertRaises(SystemExit):
            self.sc.board("v")

    def test_a_sentence_ends_on_its_punctuation(self):
        ws = [{"text": t, "start": i, "end": i + 1} for i, t in enumerate("One thing: ten at a time. Got questions? Bye.".split())]
        self.assertEqual(self.sc.sentences(ws), [(0, 6), (6, 8), (8, 9)])

    def test_fitted_footage_shares_what_the_fixed_moment_leaves(self):
        p = self.clip("a.mp4", 6)
        bt = dict(a=0.0, b=3.0, pad=0.0, flags=[], spec=[{"clip": p, "in": 0, "out": 4}, {"clip": p, "in": 4, "out": 5, "speed": 1}])
        self.sc.fit_pieces(bt, self.tmp, 16)
        fit, fixed = bt["pieces"][:2]
        self.assertEqual(fixed["frames"], 30)
        self.assertAlmostEqual(fit["speed"], 2.0, places=2)         # 4 s of footage in the 2 s the fixed second leaves
        self.assertEqual(sum(q["frames"] for q in bt["pieces"]), 90)

    def test_too_much_footage_grows_the_beat_and_says_so(self):
        p = self.clip("b.mp4", 6)
        bt = dict(a=0.0, b=0.2, pad=0.0, flags=[], spec=[{"clip": p, "in": 0, "out": 6}])
        self.sc.fit_pieces(bt, self.tmp, 4)
        self.assertEqual(bt["pieces"][0]["speed"], 4)
        self.assertAlmostEqual(bt["pad"], 1.3, places=1)            # 6 s at 4x is 1.5 s: 1.3 s more than the words
        self.assertEqual(bt["slot"], 45)
        self.assertTrue(any("too much footage" in f for f in bt["flags"]))

    def test_short_footage_plays_at_one_x_and_holds_its_last_frame(self):
        p = self.clip("c.mp4", 2)
        bt = dict(a=0.0, b=4.0, pad=0.0, flags=[], spec=[{"clip": p, "in": 0, "out": 2}])
        self.sc.fit_pieces(bt, self.tmp, 16)
        self.assertEqual(bt["pieces"][0]["speed"], 1.0)
        self.assertEqual(bt["pieces"][-1]["kind"], "freeze")
        self.assertEqual(sum(q["frames"] for q in bt["pieces"]), 120)
        self.assertTrue(any("holds" in f for f in bt["flags"]))


if __name__ == "__main__":
    unittest.main()
