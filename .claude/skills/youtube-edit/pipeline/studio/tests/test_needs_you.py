import json, os, stat, tempfile, unittest
from helpers import temp_root, cleanup


def script(path, name, body):
    p = os.path.join(path, name)
    open(p, "w").write("#!/bin/sh\n" + body + "\n")
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


class NeedsYouTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        self.bin = tempfile.mkdtemp()
        import importlib, server
        importlib.reload(server)
        self.server = server
        self.core.scaffold("v1", "problem", title="Video one")

    def tearDown(self):
        cleanup(self.root)

    def run_job(self, kind, body, label="Make the scenes"):
        argv = [script(self.bin, "job-%s" % kind, body)]
        jid = self.core.start_job("v1", kind, argv, label=label, where={"phase": "recording", "step": "make"})
        self.core.wait_job("v1", jid, 10)
        import time
        for _ in range(100):                    # the callbacks run just after the record says it ended
            if any(q.get("failed_job") == jid for q in self.core.questions("v1")) or self.core.job("v1", jid)["exit"] == 0:
                break
            time.sleep(0.05)
        time.sleep(0.1)
        return jid

    def test_failed_action_becomes_a_question_once(self):
        jid = self.run_job("action", 'echo "scene 6 (h3)"; echo "ValueError: 1 scene failed: scene 6: HeyGen could not make it" >&2; exit 1')
        qs = [q for q in self.core.questions("v1") if q.get("failed_job") == jid]
        self.assertEqual(len(qs), 1)
        q = qs[0]
        self.assertEqual(q["from"], "studio")
        self.assertEqual(q["job"], jid)
        self.assertIn('"Make the scenes" failed: 1 scene failed: scene 6: HeyGen could not make it', q["text"])
        self.assertEqual(q["options"], ["Try it again", "Leave it"])
        self.server.flag_failed_run("v1", self.core.job("v1", jid))
        self.assertEqual(len([q for q in self.core.questions("v1") if q.get("failed_job") == jid]), 1)
        row = next(v for v in self.core.list_videos() if v["name"] == "v1")
        self.assertEqual(row["needs_you"], 1)

    def test_ok_run_and_stopped_run_are_not_failures(self):
        ok = self.run_job("action", "echo fine; exit 0")
        self.assertFalse([q for q in self.core.questions("v1") if q.get("failed_job") == ok])
        self.assertEqual(self.server.run_failure({"exit": -15, "kind": "action"}, "Terminated"), "")
        self.assertEqual(self.server.run_failure({"exit": 1, "kind": "chat"}, "boom"), "")

    def test_claude_error_result_is_a_failure_even_at_exit_0(self):
        log = json.dumps({"type": "result", "is_error": True, "subtype": "error_max_budget_usd", "result": ""})
        self.assertEqual(self.server.run_failure({"exit": 0, "kind": "request"}, log), "error max budget usd")
        good = json.dumps({"type": "result", "is_error": False, "result": "Recorded scene 6"})
        self.assertEqual(self.server.run_failure({"exit": 0, "kind": "request"}, good), "")

    def test_leave_it_goes_nowhere_try_again_goes_to_claude(self):
        a = self.core.flag_failure("v1", "20261216-000000-aaaa", "Make the scenes", "boom")
        b = self.core.flag_failure("v1", "20261216-000001-bbbb", "Put the preview together", "boom")
        self.core.answer("v1", a["id"], "Leave it")
        self.core.answer("v1", b["id"], "Try it again")
        self.assertEqual([q["id"] for q in self.core.pending_answers("v1")], [b["id"]])

    def test_stage_failed_counts(self):
        os.makedirs(os.path.join(self.root, "videos", "v1"), exist_ok=True)
        json.dump({"stage": "failed"}, open(os.path.join(self.root, "videos", "v1", "state.json"), "w"))
        row = next(v for v in self.core.list_videos() if v["name"] == "v1")
        self.assertEqual(row["needs_you"], 1)

    def test_every_run_but_the_chat_gets_the_needs_you_rule(self):
        self.assertIn("yt ask \"$STUDIO_VIDEO\"", self.server.claude_argv("do the thing")[2])
        self.assertEqual(self.server.claude_argv("hello", needs=False)[2], "hello")

    def test_notification_text_and_link(self):
        sent = []
        self.server.notify = lambda t, m, u: sent.append((t, m, u))
        q = self.core.flag_failure("v1", "20261216-000002-cccc", "Record the screens: scene 6", "the take failed")
        self.server.notify_needs_you("v1", {"id": "20261216-000002-cccc", "kind": "request", "phase": "recording", "step": "scenes"})
        self.assertEqual(len(sent), 1)
        t, m, u = sent[0]
        self.assertEqual(t, "Video one")
        self.assertTrue(m.startswith('Needs you: "Record the screens: scene 6" failed'))
        self.assertTrue(u.endswith("/#/v/v1/recording/scenes"))
        self.server.notify_needs_you("v1", {"id": "other", "kind": "request"})
        self.server.notify_needs_you("v1", {"id": "20261216-000002-cccc", "kind": "chat"})
        self.assertEqual(len(sent), 1)
        self.assertTrue(q)


if __name__ == "__main__":
    unittest.main()
