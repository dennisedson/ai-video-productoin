import json, os, unittest
from helpers import temp_root, cleanup


def put(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(data if isinstance(data, str) else json.dumps(data))


class CostsTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        import importlib, scenes, costs
        importlib.reload(scenes); importlib.reload(costs); self.costs = costs
        self.core.scaffold("v", "colleague", title="T", presenter="Caitlin")
        self.w = self.core.video_dir("v")
        self.lines = [
            {"id": "h1", "status": "made", "mode": "avatar", "engine": "turbo", "text": "One.", "credits_used": 6, "heygen_id": "a", "made": "2026-12-11 10:00"},
            {"id": "h2", "status": "made", "mode": "avatar", "engine": "avatar_v", "text": "Two.", "credits_used": 3, "heygen_id": "b", "made": "2026-12-11 10:05"},
            {"id": "h3", "status": "failed", "mode": "avatar", "text": "Three.", "credits_used": None, "heygen_id": "c"},
            {"id": "h4", "status": "draft", "mode": "voice", "text": "Four.", "credits_used": None},
        ]
        self.save_lines()
        jobs = os.path.join(self.w, "studio", "jobs")
        put(os.path.join(jobs, "20261211-090000-aaaa.json"), {"id": "20261211-090000-aaaa", "kind": "request", "label": "First pass: Draft the script", "started": "2026-12-11 09:00", "exit": 0})
        put(os.path.join(jobs, "20261211-090000-aaaa.log"), 'some stderr\n{"type": "result", "result": "done", "total_cost_usd": 0.5, "session_id": "s1"}\n')
        put(os.path.join(jobs, "20261211-091000-bbbb.json"), {"id": "20261211-091000-bbbb", "kind": "chat", "label": "chat", "started": "2026-12-11 09:10", "exit": 0})
        put(os.path.join(jobs, "20261211-091000-bbbb.log"), '{"result": "hi", "total_cost_usd": 0.25, "session_id": "s2"}')
        put(os.path.join(jobs, "20261211-092000-cccc.json"), {"id": "20261211-092000-cccc", "kind": "action", "label": "HeyGen: make h1", "exit": 0})
        put(os.path.join(jobs, "20261211-092000-cccc.log"), '{"total_cost_usd": 9}')
        put(os.path.join(self.w, "pipeline", "claude-cut.json"), json.dumps({"total_cost_usd": 2.0, "session_id": "p1", "is_error": False}, indent=1))

    def tearDown(self):
        cleanup(self.root)

    def save_lines(self):
        put(os.path.join(self.w, "heygen", "lines.json"), {"choice": {}, "lines": self.lines})

    def test_heygen_credits_and_claude_runs(self):
        s = self.costs.summary("v")
        self.assertEqual(s["heygen"]["credits"], 9.0)
        self.assertEqual([x["line"] for x in s["heygen"]["clips"]], ["h1", "h2"])
        self.assertEqual([x["what"] for x in s["heygen"]["clips"]], ["not used", "not used"])
        self.assertEqual([x["line"] for x in s["heygen"]["unknown"]], ["h3"])
        self.assertEqual(s["claude"]["usd"], 2.75)
        self.assertEqual(sorted(x["label"] for x in s["claude"]["runs"]), ["Chat", "First pass: Draft the script", "The cut (pipeline)"])
        self.assertIsNone(s["heygen"]["usd"])
        self.assertIsNone(s["total_usd"])
        self.assertIsNone(s["final"])

    def test_a_dropped_clip_and_a_rerun_stage_still_count(self):
        self.costs.summary("v")
        self.lines = [l for l in self.lines if l["id"] != "h2"]
        self.save_lines()
        put(os.path.join(self.w, "pipeline", "claude-cut.json"), json.dumps({"total_cost_usd": 1.0, "session_id": "p2"}))
        s = self.costs.summary("v")
        self.assertEqual(s["heygen"]["credits"], 9.0)
        self.assertEqual({x["line"]: x["what"] for x in s["heygen"]["clips"]}["h2"], "dropped")
        self.assertEqual(s["claude"]["usd"], 3.75)

    def test_final_records_the_real_numbers(self):
        s = self.costs.set_final("v", {"usd_per_credit": "0.1", "claude_usd": "3", "note": "from the invoices"})
        f = s["final"]
        self.assertEqual((f["heygen_credits"], f["heygen_usd"], f["claude_usd"], f["claude_is_estimate"], f["total_usd"]), (9.0, 0.9, 3.0, False, 3.9))
        self.assertEqual(f["claude_usd_estimate"], 2.75)
        self.assertEqual(s["heygen"]["usd"], 0.9)
        self.assertEqual(self.costs.price(), 0.1)
        s = self.costs.set_final("v", {})
        self.assertTrue(s["final"]["claude_is_estimate"])
        self.assertEqual(s["final"]["total_usd"], 3.65)
        sh = self.costs.short("v")
        self.assertEqual((sh["final"], sh["final_usd"], sh["credits"]), (True, 3.65, 9.0))

    def test_bad_numbers_are_refused(self):
        with self.assertRaises(ValueError):
            self.costs.set_final("v", {"usd_per_credit": "lots"})
        with self.assertRaises(ValueError):
            self.costs.set_final("v", {"claude_usd": "-4"})
        self.assertIsNone(self.costs.summary("v")["final"])

    def test_nothing_spent(self):
        self.core.scaffold("empty", "problem", title="E")
        s = self.costs.summary("empty")
        self.assertEqual((s["heygen"]["credits"], s["claude"]["usd"], s["total_usd"]), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
