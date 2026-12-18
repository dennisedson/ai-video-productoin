import json, os, time, unittest
from helpers import temp_root, cleanup


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_scaffold_writes_every_file(self):
        w = self.core.scaffold("agents-3", "problem", title="Stale deals")
        for f in ("video.json", "BRIEF.md", "research.md", "references.md", "SCRIPT.md", "results.md"):
            self.assertTrue(os.path.isfile(os.path.join(w, f)), f)
        self.assertTrue(os.path.isdir(os.path.join(w, "raw")))
        v = json.load(open(os.path.join(w, "video.json")))
        self.assertEqual((v["name"], v["origin"], v["phase"], v["title"]), ("agents-3", "problem", "ideation", "Stale deals"))
        self.assertIn("The problem", open(os.path.join(w, "BRIEF.md")).read())
        self.assertIn("Stale deals", open(os.path.join(w, "BRIEF.md")).read())

    def test_scaffold_refuses_existing(self):
        self.core.scaffold("x", "feature")
        with self.assertRaises(FileExistsError):
            self.core.scaffold("x", "feature")

    def test_finished_origin_starts_at_packaging(self):
        self.core.scaffold("done-video", "finished")
        self.assertEqual(self.core.load_video("done-video")["phase"], "packaging")

    def test_slug(self):
        self.assertEqual(self.core.slug("Agents 3: The CLI!"), "agents-3-the-cli")

    def test_video_dir_refuses_escape(self):
        for bad in ("../x", "a/b", "", ".hidden", "_inbox"):
            with self.assertRaises(ValueError):
                self.core.video_dir(bad)

    def test_derive_phase_from_state(self):
        v = {"phase": "recording", "origin": "problem"}
        d = self.core.derive_phase
        self.assertEqual(d(v, {"stage": "cutting"}), "cut")
        self.assertEqual(d(v, {"stage": "awaiting-A"}), "cut")
        self.assertEqual(d(v, {"stage": "storyboarding"}), "storyboard")
        self.assertEqual(d(v, {"stage": "awaiting-B"}), "storyboard")
        self.assertEqual(d(v, {"stage": "awaiting-import"}), "render")
        self.assertEqual(d(v, {"stage": "done"}), "packaging")
        self.assertEqual(d({"phase": "publish"}, {"stage": "done"}), "publish")
        self.assertEqual(d({"phase": "script"}, None), "script")
        self.assertEqual(d({}, {"stage": "youtube-ready"}), "packaging")

    def test_the_stage_follows_the_work_not_a_label(self):
        d = self.core.derive_phase
        self.assertEqual(d({"phase": "cut"}, None), "recording")
        self.assertEqual(d({"phase": "render"}, None), "recording")
        self.assertEqual(d({"phase": "storyboard"}, {"stage": "awaiting-A"}), "cut")
        self.assertEqual(d({"phase": "recording"}, {"stage": "awaiting-music"}), "render")
        self.assertEqual(d({"phase": "packaging"}, {"stage": "awaiting-import"}), "packaging")
        first = {"stage": "failed", "history": [{"stage": "cutting", "note": ""}, {"stage": "failed", "note": "cut: no raw/talking-head.*"}]}
        self.assertEqual((d({"phase": "recording"}, first), self.core.cut_failure(first)), ("recording", "cut: no raw/talking-head.*"))
        setup = {"stage": "failed", "history": [{"stage": "failed", "note": "cut: setup: ffmpeg has no drawtext"}]}
        self.assertEqual(d({}, setup), "recording")
        rerun = {"stage": "failed", "history": [{"stage": "awaiting-A"}, {"stage": "cutting"}, {"stage": "failed", "note": "cut: Claude stopped"}]}
        self.assertEqual((d({"phase": "recording"}, rerun), self.core.cut_failure(rerun)), ("cut", ""))
        board = {"stage": "failed", "history": [{"stage": "awaiting-A"}, {"stage": "storyboarding"}, {"stage": "failed", "note": "storyboard: x"}]}
        self.assertEqual(d({"phase": "recording"}, board), "storyboard")
        self.assertEqual([self.core.can_move(p) for p in ("ideation", "recording", "cut", "render", "packaging", "publish", "results")],
                         ["", "", "", "packaging", "publish", "results", ""])

    def test_a_stage_that_starts_again_starts_unwatched(self):
        self.core.scaffold("m", "problem")
        v = self.core.load_video("m")
        v["phases"] = {"recording": {"done": ["scenes"]}, "cut": {"done": ["heygen", "watch"]}, "storyboard": {"done": ["watch"]}}
        self.core.save_video("m", v)
        self.core.fresh_marks("m", self.core.PIPELINE_PHASES)
        p = self.core.load_video("m")["phases"]
        self.assertEqual((p["recording"]["done"], p["cut"]["done"], p["storyboard"]["done"]), (["scenes"], [], []))

    def test_existing_pipeline_video_without_video_json(self):
        w = os.path.join(self.root, "videos", "old")
        os.makedirs(w)
        json.dump({"stage": "awaiting-B"}, open(os.path.join(w, "state.json"), "w"))
        v = self.core.load_video("old")
        self.assertEqual(v["name"], "old")
        rows = self.core.list_videos()
        self.assertEqual([(r["name"], r["phase"]) for r in rows], [("old", "storyboard")])

    def test_questions_round_trip(self):
        self.core.scaffold("q", "feature")
        q = self.core.ask("q", "Which face?", options=["Dennis", "guest"])
        self.assertEqual(len(self.core.questions("q")), 1)
        self.assertEqual(self.core.list_videos()[0]["open_questions"], 1)
        self.core.answer("q", q["id"], "guest")
        self.assertEqual(self.core.questions("q")[0]["answer"], "guest")
        self.assertEqual(self.core.list_videos()[0]["open_questions"], 0)

    def test_comments_round_trip(self):
        self.core.scaffold("c", "feature")
        items = [{"id": "1", "t": 12.5, "text": "off centre", "box": [10, 20, 30, 40]}]
        self.core.save_comments("c", "B", items)
        self.assertEqual(self.core.comments("c", "B"), items)
        with self.assertRaises(ValueError):
            self.core.comments("c", "../x")

    def test_list_skips_underscore_folders(self):
        os.makedirs(os.path.join(self.root, "videos", "_inbox"))
        self.core.scaffold("v", "problem")
        self.assertEqual([r["name"] for r in self.core.list_videos()], ["v"])

    def test_phases_content(self):
        ids = [p["id"] for p in self.core.PHASES]
        self.assertEqual(ids, ["ideation", "script", "recording", "cut", "storyboard", "render", "packaging", "publish", "results"])
        for p in self.core.PHASES:
            self.assertEqual(p["forms"][-1]["id"], "freeform", p["id"])

    def test_blank_and_untouched(self):
        self.core.scaffold("u", "colleague", title="Uses", presenter="Sam")
        w = self.core.video_dir("u")
        self.assertTrue(self.core.blank("u", "BRIEF.md"))
        self.assertTrue(self.core.untouched("u", "BRIEF.md"))
        self.assertTrue(self.core.blank("u", "teleprompter.txt"))
        jid = self.core.start_job("u", "request", ["/bin/sh", "-c", "echo drafted >> '%s'" % os.path.join(w, "BRIEF.md")])
        self.core.wait_job("u", jid, 10); time.sleep(0.2)
        self.assertFalse(self.core.blank("u", "BRIEF.md"))
        self.assertTrue(self.core.untouched("u", "BRIEF.md"))
        self.core.mark_edited("u", "BRIEF.md")
        self.assertFalse(self.core.untouched("u", "BRIEF.md"))
        jid = self.core.start_job("u", "request", ["/bin/sh", "-c", "echo more >> '%s'" % os.path.join(w, "research.md")])
        self.core.wait_job("u", jid, 10); time.sleep(0.2)
        self.assertTrue(self.core.untouched("u", "research.md"))
        time.sleep(0.05); open(os.path.join(w, "research.md"), "a").write("an edit in another editor\n")
        self.assertFalse(self.core.untouched("u", "research.md"))

    def test_steps_name_their_tools(self):
        panels = {"materials", "split", "raw", "length", "heygen", "thumbs", "scenes", "storyboard", "make", "start", "cost"}
        for p in self.core.PHASES:
            ids = [s["id"] for s in p["steps"]]
            self.assertEqual(len(ids), len(set(ids)), p["id"])
            self.assertTrue(p.get("short"), p["id"])
            forms = [f["id"] for f in p["forms"]]
            for s in p["steps"]:
                where = "%s/%s" % (p["id"], s["id"])
                self.assertTrue(s.get("short"), where)
                for d in s.get("docs", []) + s.get("show", []):
                    self.assertIn(d, p["docs"], where)
                for f in s.get("forms", []):
                    self.assertIn(f, forms, where)
                    self.assertNotEqual(f, "freeform", where)
                for a in s.get("actions", []):
                    self.assertIn(a, p.get("actions", []), where)
                self.assertTrue(set(s.get("panels", [])) <= panels, where)
                if "review" in s:
                    self.assertEqual(s["review"], p.get("review"), where)
                self.assertIn(s.get("route", ""), ("", "record", "scenes"), where)
                f = s.get("first")
                if f:
                    self.assertTrue(f.get("form") in forms or f.get("action") in {a for x in self.core.PHASES for a in x.get("actions", [])}, where)
                    self.assertNotEqual(f.get("form"), "freeform", where)
                    for d in f.get("writes", []) + f.get("adds", []) + f.get("fix", []) + ([f["stale_from"]] if f.get("stale_from") else []):
                        self.assertIn(d, self.core.DOCS, where)
                    form = next((x for x in p["forms"] if x["id"] == f.get("form")), None)
                    for fld in (form or {}).get("fields", []):
                        self.assertIn(fld["id"], f.get("fields", {}), where)
            self.assertEqual(sum(1 for s in p["steps"] if s.get("approve")), 1 if p["id"] in ("ideation", "script", "results") else 0, p["id"])

    def test_catalog_status_moves_the_phase(self):
        self.core.scaffold("pub", "problem")
        os.makedirs(os.path.join(self.root, "catalog"))
        open(os.path.join(self.root, "catalog", "VIDEOS.md"), "w").write(
            "<!-- video:pub -->\n### T\n\n- **Status:** scheduled (private until 2026-12-01)\n<!-- /video:pub -->\n")
        self.assertEqual(self.core.current_phase("pub"), "publish")
        self.assertEqual(self.core.list_videos()[0]["waiting_on"], "its go-live date")

    def test_series_is_a_list(self):
        self.core.scaffold("m", "problem", series="HubSpot Is Going Headless")
        self.assertEqual(self.core.load_video("m")["series"], ["HubSpot Is Going Headless"])
        w = self.core.video_dir("m"); v = json.load(open(os.path.join(w, "video.json"))); v["series"] = "Old string"
        json.dump(v, open(os.path.join(w, "video.json"), "w"))
        self.assertEqual(self.core.load_video("m")["series"], ["Old string"])

    def test_set_series_makes_pages_and_orders(self):
        self.core.scaffold("a", "problem"); self.core.scaffold("b", "problem")
        self.core.set_series("a", ["Headless", "Auth"]); self.core.set_series("b", ["Auth"])
        self.assertEqual(self.core.get_series("auth")["parts"], ["a", "b"])
        self.assertEqual(sorted(s["title"] for s in self.core.all_series()), ["Auth", "Headless"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "catalog", "series", "auth.md")))

    def test_split_proposal_and_apply(self):
        self.core.scaffold("auth", "problem", title="Authenticating", series="Headless")
        open(os.path.join(self.core.video_dir("auth"), "research.md"), "w").write("routes: tokens, OAuth\n")
        prop = self.core.propose_split("auth", "Agent auth", [
            {"name": "auth", "title": "Why auth", "promise": "choose a route", "minutes": "5"},
            {"name": "auth-devs", "title": "Auth for builders", "promise": "tokens and scopes", "minutes": "6"}])
        q = self.core.questions("auth")[-1]
        self.assertEqual((q["action"], q["options"][0]), ("split", "Make it a series"))
        r = self.core.apply_split("auth")
        self.assertEqual(r["made"], ["auth-devs"])
        d = self.core.load_video("auth-devs")
        self.assertEqual((d["part"], d["related"]), (2, ["auth"]))
        self.assertIn("Agent auth", d["series"]); self.assertIn("Headless", d["series"])
        self.assertIn("Part 2 of Agent auth", open(os.path.join(self.core.video_dir("auth-devs"), "BRIEF.md")).read())
        self.assertIn("tokens, OAuth", open(os.path.join(self.core.video_dir("auth-devs"), "research.md")).read())
        self.assertEqual(self.core.get_series("agent-auth")["parts"], ["auth", "auth-devs"])
        self.assertEqual(self.core.split_proposal("auth")["status"], "accepted")

    def test_split_with_an_added_part_named_from_its_title(self):
        self.core.scaffold("auth", "problem", title="Authenticating")
        self.core.propose_split("auth", "Agent auth", [{"name": "auth"}, {"name": "auth-devs", "title": "Builders"}])
        r = self.core.apply_split("auth", [{"name": "auth"}, {"name": "auth-devs"}, {"name": "", "title": "Re-auth and expiry"}, {"name": "", "title": ""}])
        self.assertEqual(r["parts"], ["auth", "auth-devs", "re-auth-and-expiry"])
        self.assertEqual(self.core.load_video("re-auth-and-expiry")["part"], 3)
        self.assertEqual(len(self.core.split_proposal("auth")["parts"]), 3)
        with self.assertRaises(ValueError):
            self.core.apply_split("auth", [{"name": "auth"}, {"name": "x"}, {"name": "x"}])

    def test_length_estimate(self):
        script = "> " + " ".join(["word"] * 150) + "\n→ demo: log in\n→ demo: run it (~30s)\n→ demo: long one (~2m)\n"
        self.assertEqual(self.core.estimate_seconds(script), 60 + 45 + 30 + 120)
        self.assertEqual(self.core.profile_length("hubspot"), (6.0, 10.0))

    def test_delete_video_goes_to_trash_and_leaves_series(self):
        trash = os.path.join(self.root, "Trash"); os.environ["STUDIO_TRASH"] = trash
        try:
            self.core.scaffold("a", "problem"); self.core.scaffold("b", "problem")
            self.core.set_series("a", ["S"]); self.core.set_series("b", ["S"])
            v = self.core.load_video("b"); v["related"] = ["a"]; self.core.save_video("b", v)
            dest = self.core.delete_video("a")
            self.assertTrue(os.path.isfile(os.path.join(dest, "video.json")))
            self.assertFalse(os.path.exists(self.core.video_dir("a")))
            self.assertEqual(self.core.get_series("s")["parts"], ["b"])
            self.assertEqual(self.core.load_video("b")["related"], [])
        finally:
            os.environ.pop("STUDIO_TRASH", None)

    def test_delete_refuses_while_a_stage_runs(self):
        self.core.scaffold("busy", "problem")
        json.dump({"stage": "cutting"}, open(os.path.join(self.core.video_dir("busy"), "state.json"), "w"))
        with self.assertRaises(ValueError):
            self.core.delete_video("busy")

    def test_delete_series_keeps_videos(self):
        self.core.scaffold("a", "problem"); self.core.set_series("a", ["S", "T"])
        self.core.delete_series("s")
        self.assertEqual(self.core.load_video("a")["series"], ["T"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "catalog", "series", "s.json")))
        self.assertTrue(os.path.isdir(self.core.video_dir("a")))

    def test_job_runs_and_records(self):
        self.core.scaffold("j", "problem")
        jid = self.core.start_job("j", "test", ["/bin/echo", "hello"])
        self.core.wait_job("j", jid, 10)
        j = self.core.job("j", jid)
        self.assertEqual(j["exit"], 0)
        self.assertIn("hello", j["log"])


if __name__ == "__main__":
    unittest.main()
