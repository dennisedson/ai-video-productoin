import json, os, stat, tempfile, threading, time, unittest, urllib.parse, urllib.request, urllib.error
from helpers import temp_root, cleanup


def stand_in(path, name):
    """A stand-in for claude or yt: prints its arguments as JSON (claude-style result) and exits 0."""
    p = os.path.join(path, name)
    open(p, "w").write('#!/bin/sh\nprintf \'{"result": "stand-in ran: %s", "total_cost_usd": 0.01}\\n\' "$*"\n')
    os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
    return p


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        self.bin = tempfile.mkdtemp()
        os.environ["STUDIO_CLAUDE"] = stand_in(self.bin, "claude")
        os.environ["STUDIO_YT"] = stand_in(self.bin, "yt")
        import importlib, server
        importlib.reload(server)
        self.server = server.make_server(0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.core.scaffold("v1", "problem", title="Video one")

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        cleanup(self.root)
        for k in ("STUDIO_CLAUDE", "STUDIO_YT"):
            os.environ.pop(k, None)

    def call(self, method, path, body=None, header=True, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        h = {"Content-Type": "application/json"}
        if header:
            h["X-Studio"] = "1"
        h.update(headers or {})
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if r.headers.get("Content-Type", "").startswith("application/json") else raw)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw

    def upload(self, fn, data, header=True):
        h = {"Content-Type": "application/octet-stream"}
        if header:
            h["X-Studio"] = "1"
        req = urllib.request.Request("http://127.0.0.1:%d/api/videos/v1/materials?file=%s" % (self.port, urllib.parse.quote(fn)), data=data, method="POST", headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_materials_upload_link_note_remove(self):
        st, b = self.upload("Brooke's draft.pdf", b"%PDF-1.4 hello")
        self.assertEqual((st, b["saved"]), (200, "Brooke's draft.pdf"))
        st, b = self.upload("Brooke's draft.pdf", b"again")
        self.assertEqual(b["saved"], "Brooke's draft (2).pdf")
        st, b = self.upload("../../escape.txt", b"x")
        self.assertEqual(b["saved"], "escape.txt")
        self.assertTrue(os.path.isfile(os.path.join(self.core.video_dir("v1"), "materials", "escape.txt")))
        self.assertEqual(self.upload("x.txt", b"x", header=False)[0], 403)
        st, b = self.call("POST", "/api/videos/v1/materials/link", {"url": "https://github.com/x/y", "label": "Exercise repo", "note": "the sample app"})
        self.assertEqual(b["materials"]["links"][0]["label"], "Exercise repo")
        self.assertIn("| Exercise repo | https://github.com/x/y | material: the sample app | unchecked |", open(os.path.join(self.core.video_dir("v1"), "references.md")).read())
        self.assertEqual(self.call("POST", "/api/videos/v1/materials/link", {"url": "javascript:alert(1)"})[0], 400)
        self.call("POST", "/api/videos/v1/materials/note", {"file": "escape.txt", "note": "ignore this"})
        readme = open(os.path.join(self.core.video_dir("v1"), "materials", "README.md")).read()
        self.assertIn("- escape.txt: ignore this", readme); self.assertIn("[Exercise repo](https://github.com/x/y): the sample app", readme)
        st, b = self.call("POST", "/api/videos/v1/materials/remove", {"file": "escape.txt"})
        self.assertNotIn("escape.txt", [f["file"] for f in b["materials"]["files"]])
        st, b = self.call("GET", "/api/videos/v1")
        self.assertEqual(sorted(f["file"] for f in b["materials"]["files"]), ["Brooke's draft (2).pdf", "Brooke's draft.pdf"])
        st, raw = self.call("GET", "/media/v1/materials/Brooke's%20draft.pdf")
        self.assertEqual(raw, b"%PDF-1.4 hello")

    def test_board(self):
        st, body = self.call("GET", "/api/videos")
        self.assertEqual(st, 200)
        self.assertEqual([v["name"] for v in body["videos"]], ["v1"])
        self.assertEqual(body["phases"][0]["id"], "ideation")

    def test_index_served(self):
        st, body = self.call("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(b"<html", body)

    def test_new_video(self):
        st, body = self.call("POST", "/api/videos", {"title": "Agents 3: CLI", "origin": "feature"})
        self.assertEqual(st, 200)
        self.assertEqual(body["name"], "agents-3-cli")
        st, body = self.call("POST", "/api/videos", {"name": "v1", "origin": "feature"})
        self.assertEqual(st, 409)

    def test_post_needs_header(self):
        st, _ = self.call("POST", "/api/videos", {"title": "x", "origin": "feature"}, header=False)
        self.assertEqual(st, 403)

    def test_video_detail(self):
        st, v = self.call("GET", "/api/videos/v1")
        self.assertEqual(st, 200)
        self.assertEqual(v["phase"], "ideation")
        self.assertIn("BRIEF.md", v["docs"])

    def test_doc_round_trip_and_escape(self):
        st, _ = self.call("PUT", "/api/videos/v1/doc?path=BRIEF.md", {"text": "# New brief\n"})
        self.assertEqual(st, 200)
        st, d = self.call("GET", "/api/videos/v1/doc?path=BRIEF.md")
        self.assertEqual(d["text"], "# New brief\n")
        st, _ = self.call("PUT", "/api/videos/v1/doc?path=../../etc.md", {"text": "x"})
        self.assertEqual(st, 400)
        st, _ = self.call("PUT", "/api/videos/v1/doc?path=state.json", {"text": "x"})
        self.assertEqual(st, 400)

    def test_media_range(self):
        p = os.path.join(self.root, "videos", "v1", "review", "clip.mp4")
        open(p, "wb").write(bytes(range(256)) * 4)
        st, body = self.call("GET", "/media/v1/review/clip.mp4", headers={"Range": "bytes=10-19"})
        self.assertEqual(st, 206)
        self.assertEqual(body, bytes(range(10, 20)))
        st, _ = self.call("GET", "/media/v1/../../x")
        self.assertIn(st, (400, 404))

    def test_questions_and_comments(self):
        q = self.core.ask("v1", "Which face?", ["Dennis", "guest"])
        st, body = self.call("POST", "/api/videos/v1/questions", {"id": q["id"], "answer": "guest"})
        self.assertEqual(st, 200)
        self.assertEqual(self.core.questions("v1")[0]["answer"], "guest")
        items = [{"id": "c1", "t": 3.2, "text": "off centre"}]
        st, _ = self.call("POST", "/api/videos/v1/comments/B", {"items": items})
        self.assertEqual(st, 200)
        st, body = self.call("GET", "/api/videos/v1/comments/B")
        self.assertEqual(body["items"], items)

    def _asking_run(self, *texts, wait=0):
        import sys
        core_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core.py")
        cmd = " && ".join("%s %s ask v1 %s --options 'a|b'" % (sys.executable, core_py, json.dumps(t)) for t in texts)
        return self.core.start_job("v1", "notes", ["sh", "-c", cmd + (" && sleep %s" % wait if wait else "")], label="notes for A",
                                   where={"phase": "cut", "step": "watch"})

    def _wait(self, test, secs=10):
        end = time.time() + secs
        while time.time() < end and not test():
            time.sleep(0.05)
        return test()

    def test_answers_to_a_finished_run_go_back_to_claude(self):
        jid = self._asking_run("Remake the hook?", "Which wording?")
        self.core.wait_job("v1", jid, 10)
        qs = self.core.questions("v1")
        self.assertEqual([q["job"] for q in qs], [jid, jid])
        st, b = self.call("POST", "/api/videos/v1/questions", {"id": qs[0]["id"], "answer": "a"})
        self.assertNotIn("sent_run", b)
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["pending_answers"], [{"id": qs[0]["id"], "waiting": False}])
        st, b = self.call("POST", "/api/videos/v1/questions", {"id": qs[1]["id"], "answer": "your leads"})
        sent = b["sent_run"]["job"]
        j = self.core.wait_job("v1", sent, 10)
        self.assertEqual((j["kind"], j["phase"], j["step"], j["label"]), ("answers", "cut", "watch", "Your answers (2)"))
        prompt = j["argv"][2]
        self.assertIn("Remake the hook?", prompt); self.assertIn("His answer", prompt); self.assertIn("your leads", prompt)
        self.assertEqual([q["sent_job"] for q in self.core.questions("v1")], [sent, sent])
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["pending_answers"], [])
        self.assertEqual(self.call("POST", "/api/videos/v1/answers", {})[0], 400)

    def test_answers_given_while_the_run_works_go_when_it_ends(self):
        jid = self._asking_run("Which face?", wait=1.5)
        self.assertTrue(self._wait(lambda: self.core.questions("v1")))
        q = self.core.questions("v1")[0]
        st, b = self.call("POST", "/api/videos/v1/questions", {"id": q["id"], "answer": "b"})
        self.assertNotIn("sent_run", b)
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["pending_answers"], [{"id": q["id"], "waiting": True}])
        self.core.wait_job("v1", jid, 10)
        self.assertTrue(self._wait(lambda: self.core.questions("v1")[0].get("sent_job")))
        self.assertEqual(self.core.job("v1", self.core.questions("v1")[0]["sent_job"])["kind"], "answers")

    def test_answers_without_a_run_are_sent_by_hand(self):
        old = self.core.ask("v1", "Asked before runs were tracked")
        qs = self.core.questions("v1"); qs[0].pop("job"); self.core._write(self.core._qpath("v1"), qs)
        self.core.answer("v1", old["id"], "fine")
        q = self.core.ask("v1", "From a thread")
        self.assertEqual(q["job"], "")
        st, b = self.call("POST", "/api/videos/v1/questions", {"id": q["id"], "answer": "yes"})
        self.assertNotIn("sent_run", b)
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual([x["id"] for x in d["pending_answers"]], [q["id"]])
        st, b = self.call("POST", "/api/videos/v1/answers", {"phase": "cut", "step": "watch"})
        self.assertEqual((st, b["sent"]), (200, 1))
        self.assertEqual(self.core.job("v1", b["job"])["step"], "watch")

    def test_action_whitelist_and_job(self):
        st, _ = self.call("POST", "/api/videos/v1/action", {"action": "rm-rf"})
        self.assertEqual(st, 400)
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "youtube"})
        self.assertEqual(st, 200)
        j = self.core.wait_job("v1", body["job"], 10)
        self.assertEqual(j["exit"], 0)
        self.assertIn("youtube v1", j["log"])

    def test_an_approval_starts_its_stage_once(self):
        p = os.path.join(self.core.videos_dir(), "v1", "state.json")
        json.dump({"stage": "awaiting-B", "history": []}, open(p, "w"))
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "approve-b"})
        self.assertEqual(st, 200)
        j = self.core.wait_job("v1", body["job"], 10)
        self.assertIn("run v1 render", j["log"]); self.assertIn("run v1 youtube", j["log"])
        json.dump({"stage": "rendering", "history": []}, open(p, "w"))
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "approve-b"})
        self.assertEqual(st, 400)
        self.assertIn("the pipeline is rendering", body["error"])
        self.assertEqual(self.call("POST", "/api/videos/v1/action", {"action": "approve-a"})[0], 400)
        self.assertEqual(open(os.path.join(self.core.videos_dir(), "v1", "approvals", "B.md")).read().count("approve v1"), 1)

    def test_archive_actions_follow_where_the_media_is(self):
        p = os.path.join(self.core.videos_dir(), "v1", "state.json")
        json.dump({"stage": "rendering", "history": []}, open(p, "w"))
        self.assertEqual(self.call("POST", "/api/videos/v1/action", {"action": "archive"})[0], 400)
        json.dump({"stage": "done", "history": []}, open(p, "w"))
        self.assertEqual(self.call("POST", "/api/videos/v1/action", {"action": "unarchive"})[0], 400)
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "archive"})
        self.assertEqual(st, 400); self.assertIn("isn't published yet", body["error"])
        os.makedirs(os.path.join(self.root, "catalog"), exist_ok=True)
        open(os.path.join(self.root, "catalog", "VIDEOS.md"), "w").write("<!-- video:v1 -->\n- **Status:** published\n<!-- /video:v1 -->\n")
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "archive"})
        self.assertEqual(st, 200)
        self.assertIn("archive v1 --yes", self.core.wait_job("v1", body["job"], 10)["log"])
        v = self.core.load_video("v1"); v["archived"] = {"at": "2026-12-15 09:30", "folder": "/d", "zip": "v1-project.zip"}
        self.core.save_video("v1", v)
        self.assertEqual(self.call("POST", "/api/videos/v1/action", {"action": "archive"})[0], 400)
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "unarchive"})
        self.assertIn("archive v1 --restore", self.core.wait_job("v1", body["job"], 10)["log"])
        self.assertTrue([x for x in self.call("GET", "/api/videos")[1]["videos"] if x["name"] == "v1"][0]["archived"])

    def test_request_runs_claude(self):
        st, body = self.call("POST", "/api/videos/v1/request", {"phase": "ideation", "form": "freeform", "fields": {"text": "hello there"}})
        self.assertEqual(st, 200)
        j = self.core.wait_job("v1", body["job"], 10)
        self.assertIn("hello there", j["log"])
        self.assertIn("--max-budget-usd", j["log"])

    def test_first_pass_runs_once_and_never_over_an_edit(self):
        first = lambda b: self.call("POST", "/api/videos/v1/first", b)[1]
        r = first({"phase": "ideation", "step": "research", "auto": True})
        j = self.core.wait_job("v1", r["job"], 10)
        self.assertEqual((j["label"], j["phase"], j["step"], j["first"]), ("First pass: Research this", "ideation", "research", True))
        self.assertIn("This is the first pass on this step", j["log"])
        self.assertIn("who has the problem", j["log"])
        self.assertNotIn("backup", j)
        self.assertEqual(self.core.load_video("v1")["phases"]["ideation"]["first"]["research"], r["job"])
        self.assertEqual(first({"phase": "ideation", "step": "research", "auto": True}), {"skipped": "it ran already"})
        self.assertEqual(first({"phase": "script", "step": "draft", "auto": True}), {"skipped": "the video isn't in this stage"})
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["first"]["ideation/research"]["job"], r["job"])
        self.assertTrue(d["first"]["ideation/brief"]["auto"])

        self.call("POST", "/api/videos/v1/phase", {"phase": "script", "set": "script"})
        self.call("PUT", "/api/videos/v1/doc?path=SCRIPT.md", {"text": "# Mine\n\n> my own words, kept\n"})
        r = first({"phase": "script", "step": "voice", "auto": True})
        self.assertEqual(r, {"skipped": "you've changed SCRIPT.md since Claude last wrote it"})
        r = first({"phase": "script", "step": "voice", "auto": False})
        j = self.core.wait_job("v1", r["job"], 10)
        self.assertEqual(j["restore"], ["SCRIPT.md"])
        p = os.path.join(self.root, "videos", "v1", "SCRIPT.md")
        open(p, "w").write("# Claude's rewrite\n")
        st, out = self.call("POST", "/api/videos/v1/restore", {"job": r["job"]})
        self.assertEqual(out["restored"], ["SCRIPT.md"])
        self.assertIn("my own words, kept", open(p).read())
        self.assertEqual(self.call("POST", "/api/videos/v1/restore", {"job": "nope"})[0], 400)

    def test_fix_works_from_the_check_and_chat_sees_the_step(self):
        st, out = self.call("POST", "/api/videos/v1/fix", {"phase": "ideation", "step": "approve"})
        self.assertEqual((st, out["error"]), (400, "there's no check on this step yet"))
        r = self.call("POST", "/api/videos/v1/first", {"phase": "ideation", "step": "approve", "auto": True})[1]
        self.core.wait_job("v1", r["job"], 10)
        st, d = self.call("GET", "/api/videos/v1")
        self.assertIn("stand-in ran", d["first"]["ideation/approve"]["reply"])
        self.assertNotIn("fix", d["first"]["ideation/approve"])
        p = os.path.join(self.root, "videos", "v1", "BRIEF.md")
        self.call("PUT", "/api/videos/v1/doc?path=BRIEF.md", {"text": "# My brief\n\nCaitlin, no title yet.\n"})
        r = self.call("POST", "/api/videos/v1/fix", {"phase": "ideation", "step": "approve", "note": "Her title is Principal PM"})[1]
        j = self.core.wait_job("v1", r["job"], 10)
        self.assertEqual((j["label"], j["step"], j["fix"], j["restore"]), ("Fix what the check found", "approve", True, ["BRIEF.md"]))
        self.assertIn("Her title is Principal PM", j["log"])
        self.assertIn("stand-in ran", j["log"])
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["first"]["ideation/approve"]["fix"]["job"], r["job"])
        open(p, "w").write("# Claude's fix\n")
        self.assertEqual(self.call("POST", "/api/videos/v1/restore", {"job": r["job"]})[1]["restored"], ["BRIEF.md"])
        self.assertIn("no title yet", open(p).read())
        self.assertEqual(self.call("POST", "/api/videos/v1/fix", {"phase": "ideation", "step": "brief"})[0], 400)
        r = self.call("POST", "/api/videos/v1/chat", {"text": "fix item 2", "phase": "ideation", "step": "approve"})[1]
        log = self.core.wait_job("v1", r["job"], 10)["log"]
        self.assertIn('Dennis is looking at the studio step "Approve the brief"', log)
        self.assertIn("Fix what the check found", log)

    def test_working_lists_running_runs(self):
        slow = os.path.join(self.bin, "slow")
        open(slow, "w").write("#!/bin/sh\nsleep 3\nprintf '{\"result\": \"slow done\"}\\n'\n"); os.chmod(slow, 0o755)
        os.environ["STUDIO_CLAUDE"] = slow
        r = self.call("POST", "/api/videos/v1/request", {"phase": "ideation", "step": "research", "form": "research", "fields": {"focus": "x"}})[1]
        st, d = self.call("GET", "/api/videos/v1")
        w = d["working"]
        self.assertEqual([(x["id"], x["label"], x["step"]) for x in w], [(r["job"], "Research this", "research")])
        self.assertTrue(w[0]["t0"] > 0)
        j = self.core.wait_job("v1", r["job"], 10)
        self.assertTrue(j["t1"] >= j["t0"])
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["working"], [])

    def test_a_running_stage_estimates_from_earlier_runs(self):
        import json as _json
        for nm, hist in (("old1", [("storyboarding", "2026-11-23 21:00:00"), ("awaiting-B", "2026-11-23 22:20:00")]),
                         ("old2", [("storyboarding", "2026-11-24 08:00:00"), ("awaiting-B", "2026-11-24 09:30:00"),
                                   ("storyboarding", "2026-11-24 10:00:00"), ("failed", "2026-11-24 10:05:00")])):
            d = os.path.join(self.core.videos_dir(), nm); os.makedirs(d, exist_ok=True)
            _json.dump({"stage": hist[-1][0], "history": [{"stage": s, "at": t, "note": ""} for s, t in hist]}, open(os.path.join(d, "state.json"), "w"))
        p = os.path.join(self.core.videos_dir(), "v1", "state.json")
        _json.dump({"stage": "storyboarding", "history": [{"stage": "storyboarding", "at": time.strftime("%Y-%m-%d %H:%M:%S"), "note": ""}]}, open(p, "w"))
        st, d = self.call("GET", "/api/videos/v1")
        row = [x for x in d["working"] if x["kind"] == "stage"][0]
        self.assertEqual((row["typical"], row["runs"]), (85 * 60, 2))      # the median of 80 and 90 min; the failed run is left out
        d = os.path.join(self.core.videos_dir(), "old3"); os.makedirs(d, exist_ok=True)
        _json.dump({"stage": "awaiting-import", "history": [{"stage": "rendering", "at": "2026-12-14 18:32:08", "note": "making the hand-off bundle"},
                                                            {"stage": "awaiting-import", "at": "2026-12-14 18:34:44", "note": ""}]}, open(os.path.join(d, "state.json"), "w"))
        self.assertEqual(self.core.stage_typical("rendering"), (156.0, 1))  # the bundle: rendering hands on to awaiting-import

    def test_teleprompter_first_pass_only_when_stale(self):
        self.call("POST", "/api/videos/v1/phase", {"phase": "script", "set": "script"})
        r = self.call("POST", "/api/videos/v1/first", {"phase": "script", "step": "sheets", "auto": True})[1]
        self.assertEqual(r, {"skipped": "SCRIPT.md is still the template"})
        self.call("PUT", "/api/videos/v1/doc?path=SCRIPT.md", {"text": "## Hook\n> Hello there, this is the hook line.\n"})
        r = self.call("POST", "/api/videos/v1/first", {"phase": "script", "step": "sheets", "auto": True})[1]
        self.assertEqual(self.core.wait_job("v1", r["job"], 10)["exit"], 0)
        time.sleep(0.2)
        r = self.call("POST", "/api/videos/v1/first", {"phase": "script", "step": "sheets", "auto": True})[1]
        self.assertEqual(r, {"skipped": "it's up to date with SCRIPT.md"})

    def test_runs_remember_their_step(self):
        st, body = self.call("POST", "/api/videos/v1/request", {"phase": "ideation", "step": "research", "form": "research", "fields": {"focus": "stale deals"}})
        self.assertEqual(st, 200)
        j = self.core.wait_job("v1", body["job"], 10)
        self.assertEqual((j["phase"], j["step"]), ("ideation", "research"))
        self.assertIn("Phase: Ideation (step: Research)", j["log"])
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "youtube", "phase": "packaging", "step": "nope"})
        j = self.core.wait_job("v1", body["job"], 10)
        self.assertEqual(j["phase"], "packaging")
        self.assertNotIn("step", j)
        st, body = self.call("POST", "/api/videos/v1/action", {"action": "youtube", "phase": "../x", "step": "draft"})
        self.assertNotIn("phase", self.core.wait_job("v1", body["job"], 10))
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["length"]["source"], "script")

    def test_chat_keeps_one_session(self):
        st, b1 = self.call("POST", "/api/videos/v1/chat", {"text": "first"})
        self.core.wait_job("v1", b1["job"], 10)
        sid = self.core.load_video("v1")["chat_session"]
        self.assertIn("--session-id %s" % sid, self.core.job("v1", b1["job"])["log"])
        st, b2 = self.call("POST", "/api/videos/v1/chat", {"text": "second"})
        self.core.wait_job("v1", b2["job"], 10)
        self.assertIn("--resume %s" % sid, self.core.job("v1", b2["job"])["log"])
        st, chat = self.call("GET", "/api/videos/v1/chat")
        self.assertEqual([m["role"] for m in chat["messages"]], ["dennis", "claude", "dennis", "claude"])
        self.assertIn("stand-in ran", chat["messages"][1]["text"])

    def test_series_api_and_split_by_answer(self):
        st, _ = self.call("POST", "/api/videos/v1/series", {"titles": ["Headless", "Auth"]})
        self.assertEqual(st, 200)
        st, body = self.call("GET", "/api/series")
        self.assertEqual(sorted(s["title"] for s in body["series"]), ["Auth", "Headless"])
        st, s = self.call("GET", "/api/series/auth")
        self.assertEqual(s["parts"], ["v1"])
        st, _ = self.call("PUT", "/api/series/auth", {"playlist": "https://www.youtube.com/playlist?list=X", "parts": ["v1"]})
        self.assertEqual(self.core.get_series("auth")["playlist"], "https://www.youtube.com/playlist?list=X")
        self.core.propose_split("v1", "Auth", [{"name": "v1"}, {"name": "v2", "title": "Second"}])
        q = self.core.questions("v1")[-1]
        st, _ = self.call("POST", "/api/videos/v1/questions", {"id": q["id"], "answer": "Make it a series"})
        self.assertEqual(st, 200)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "videos", "v2")))

    def test_cost_counts_runs_and_records_the_final(self):
        st, out = self.call("POST", "/api/videos/v1/request", {"phase": "ideation", "form": "freeform", "fields": {"text": "hello"}})
        self.assertEqual(st, 200, out)
        self.core.wait_job("v1", out["job"], 10)
        open(os.path.join(self.core.video_dir("v1"), "studio", "jobs", out["job"] + ".log"), "w").write('{"result": "ok", "total_cost_usd": 0.01}\n')
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual((d["cost"]["claude"]["usd"], d["cost"]["heygen"]["credits"]), (0.01, 0))
        st, v = self.call("GET", "/api/videos")
        self.assertEqual(v["videos"][0]["cost"]["claude_usd"], 0.01)
        st, out = self.call("POST", "/api/videos/v1/cost", {"usd_per_credit": "lots"})
        self.assertEqual(st, 400)
        st, out = self.call("POST", "/api/videos/v1/cost", {"claude_usd": "0.02"})
        self.assertEqual((st, out["final"]["claude_usd"], out["final"]["total_usd"]), (200, 0.02, 0.02))

    def test_delete_needs_the_name(self):
        os.environ["STUDIO_TRASH"] = os.path.join(self.root, "Trash")
        try:
            st, _ = self.call("POST", "/api/videos/v1/delete", {"confirm": "nope"})
            self.assertEqual(st, 400)
            st, body = self.call("POST", "/api/videos/v1/delete", {"confirm": "v1"})
            self.assertEqual(st, 200)
            self.assertFalse(os.path.exists(os.path.join(self.root, "videos", "v1")))
        finally:
            os.environ.pop("STUDIO_TRASH", None)

    def test_step_done_and_approve(self):
        st, _ = self.call("POST", "/api/videos/v1/phase", {"phase": "ideation", "step": "brief", "done": True})
        self.assertEqual(st, 200)
        self.assertEqual(self.core.load_video("v1")["phases"]["ideation"]["done"], ["brief"])
        st, v = self.call("POST", "/api/videos/v1/phase", {"phase": "ideation", "approve": True})
        self.assertEqual(self.core.load_video("v1")["phase"], "script")

    def test_the_stage_moves_with_the_work_never_ahead_of_it(self):
        st, b = self.call("POST", "/api/videos/v1/phase", {"phase": "cut", "set": "cut"})
        self.assertEqual(st, 400); self.assertIn("Start the cut", b["error"])
        st, b = self.call("POST", "/api/videos/v1/phase", {"phase": "script", "approve": True})
        self.assertEqual(st, 400); self.assertIn("Ideation", b["error"])
        self.call("POST", "/api/videos/v1/phase", {"phase": "ideation", "approve": True})
        self.call("POST", "/api/videos/v1/phase", {"phase": "script", "approve": True})
        self.assertEqual(self.core.current_phase("v1"), "recording")
        self.call("POST", "/api/videos/v1/phase", {"phase": "ideation", "approve": True})
        self.assertEqual(self.core.current_phase("v1"), "recording")
        st, d = self.call("GET", "/api/videos/v1")
        g = d["cut_gate"]
        self.assertEqual((d["can_move"], g["route"], g["ready"], g["started"], d["derived"]), ("", "record", False, False, {}))
        st, b = self.call("POST", "/api/videos/v1/action", {"action": "start-cut"})
        self.assertEqual(st, 400); self.assertIn("nothing in raw/", b["error"])
        self.assertEqual(self.call("POST", "/api/videos/v1/action", {"action": "rerun-cut"})[0], 400)
        w = self.core.video_dir("v1")
        open(os.path.join(w, "raw", "camera.mov"), "wb").write(b"x")
        v = self.core.load_video("v1"); v["phases"]["cut"] = {"done": ["heygen", "watch"]}; self.core.save_video("v1", v)
        st, b = self.call("POST", "/api/videos/v1/action", {"action": "start-cut", "phase": "recording", "step": "start"})
        self.assertEqual(st, 200, b)
        j = self.core.wait_job("v1", b["job"], 10)
        self.assertEqual((j["label"], j["step"]), ("Start the cut", "start")); self.assertIn("start v1", j["log"])
        self.assertEqual(self.core.load_video("v1")["phases"]["cut"]["done"], [])
        p = os.path.join(w, "state.json")
        json.dump({"stage": "queued", "history": [{"stage": "queued", "at": "2026-12-16 10:00:00", "note": ""}]}, open(p, "w"))
        st, b = self.call("POST", "/api/videos/v1/action", {"action": "start-cut"})
        self.assertEqual(st, 400); self.assertIn("started already", b["error"])
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual((d["phase"], d["cut_gate"]["started"]), ("cut", True))
        json.dump({"stage": "failed", "history": [{"stage": "queued"}, {"stage": "cutting"}, {"stage": "failed", "note": "cut: Claude stopped (exit 1)"}]}, open(p, "w"))
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual((d["phase"], d["cut_gate"]["failed"], d["cut_gate"]["ready"], d["cut_gate"]["started"]), ("recording", "cut: Claude stopped (exit 1)", True, False))
        json.dump({"stage": "done", "history": []}, open(p, "w"))
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual((d["phase"], d["can_move"]), ("packaging", "publish"))
        self.assertEqual(self.call("POST", "/api/videos/v1/phase", {"phase": "publish", "set": "publish"})[0], 200)
        self.assertEqual(self.core.current_phase("v1"), "publish")

    def test_approving_a_scenes_cut_needs_no_grade_and_starts_the_storyboard_unwatched(self):
        w = self.core.video_dir("v1")
        json.dump({"stage": "awaiting-A", "history": [{"stage": "awaiting-A", "at": "2026-12-16 10:00:00", "note": "the scenes cut"}]}, open(os.path.join(w, "state.json"), "w"))
        json.dump({"scenes": {}}, open(os.path.join(w, "scenes-cut.json"), "w"))
        v = self.core.load_video("v1"); v["phases"] = {"cut": {"done": ["watch"]}, "storyboard": {"done": ["heygen", "watch"]}}; self.core.save_video("v1", v)
        st, b = self.call("POST", "/api/videos/v1/action", {"action": "approve-a", "args": {"grade": "punchier"}})
        self.assertEqual(st, 200, b)
        self.assertIn("run v1 storyboard", self.core.wait_job("v1", b["job"], 10)["log"])
        self.assertIn("approve v1 (a scenes video: no camera grade)", open(os.path.join(w, "approvals", "A.md")).read())
        p = self.core.load_video("v1")["phases"]
        self.assertEqual((p["cut"]["done"], p["storyboard"]["done"]), (["watch"], []))
        json.dump({"stage": "storyboarding", "history": []}, open(os.path.join(w, "state.json"), "w"))
        st, b = self.call("POST", "/api/videos/v1/action", {"action": "rerun-storyboard"})
        self.assertEqual(st, 400); self.assertIn("storyboarding right now", b["error"])

    def test_a_first_pass_waits_for_the_run_that_feeds_it(self):
        slow = os.path.join(self.bin, "slow")
        open(slow, "w").write("#!/bin/sh\nsleep 1.2\nprintf '{\"result\": \"slow done\"}\\n'\n"); os.chmod(slow, 0o755)
        chat = self.core.start_job("v1", "chat", [slow], label="chat")
        r = self.call("POST", "/api/videos/v1/first", {"phase": "ideation", "step": "brief", "auto": True})[1]
        self.assertIn("job", r)
        self.core.wait_job("v1", r["job"], 10); self.core.wait_job("v1", chat, 10)
        vo = self.core.start_job("v1", "request", [slow], label="Write the voice-over")
        r = self.call("POST", "/api/videos/v1/first", {"phase": "ideation", "step": "research", "auto": True})[1]
        self.assertEqual(r["waiting"], "Write the voice-over")
        st, d = self.call("GET", "/api/videos/v1")
        self.assertEqual(d["first"]["ideation/research"]["waiting"], "Write the voice-over")
        self.core.wait_job("v1", vo, 10)
        self.assertTrue(self._wait(lambda: (self.core.load_video("v1")["phases"]["ideation"].get("first") or {}).get("research")))
        ph = self.core.load_video("v1")["phases"]["ideation"]
        self.assertEqual(self.core.job("v1", ph["first"]["research"])["label"], "First pass: Research this")
        self.assertEqual(ph.get("waits"), {})
        import server
        self.core.wait_job("v1", ph["first"]["research"], 10)
        self.core.scaffold("v2", "problem", title="Two")
        os.makedirs(os.path.join(self.core.video_dir("v2"), "studio"), exist_ok=True)
        busy = self.core.start_job("v2", "request", [slow], label="Record the screens: 3 scenes")
        open(os.path.join(self.core.video_dir("v2"), "SCRIPT.md"), "w").write("## Hook\n> Hi.\n\n→ demo: the page\n")
        __import__("scenes").set_who("v2", "*", "avatar")
        self.assertIsNone(server.start_voiceover("v2"))
        self.core.wait_job("v2", busy, 10)
        jid = server.start_voiceover("v2")
        self.assertTrue(jid)
        self.core.wait_job("v2", jid, 10)


if __name__ == "__main__":
    unittest.main()
