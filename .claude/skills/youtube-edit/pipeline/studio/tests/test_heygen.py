import json, os, shutil, stat, sys, tempfile, threading, unittest, urllib.request, urllib.error
from helpers import temp_root, cleanup

STAND_IN = r'''
import json, os, sys, time
d = os.environ["HG_STUB"]
with open(os.path.join(d, "calls.jsonl"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
op = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "heygen" else ""
if os.path.exists(os.path.join(d, op + ".sleep")):
    time.sleep(float(open(os.path.join(d, op + ".sleep")).read()))
out = os.path.join(d, op + ".out")
sys.stdout.write(open(out).read() if os.path.exists(out) else '{"ok": true}\n')
rc = os.path.join(d, op + ".rc")
sys.exit(int(open(rc).read()) if os.path.exists(rc) else 0)
'''

LIST = {"ok": True, "video": "v1", "profile": "hubspot", "allowed": True,
        "choice": {"mode": "avatar", "avatar": "look_1", "voice": None, "engine": "turbo",
                   "set_by": {"mode": "profile", "avatar": "auto", "voice": "auto", "engine": "profile"}},
        "avatars": [{"id": "look_1", "name": "Studio", "group": "Dennis", "type": "digital_twin", "status": "completed",
                     "voice": "vo_1", "preview_image": "https://example.com/a.jpg"}],
        "voices": [{"id": "vo_1", "name": "Dennis", "language": "English", "kind": "professional", "status": "completed",
                    "preview_audio": "https://example.com/v.mp3"}],
        "engines": [{"id": "turbo", "label": "Avatar 6 Turbo", "credits_per_min": 20}],
        "fetched": "2026-12-10 09:30", "error": None}


def line(i, status, **kw):
    out = {"id": "h%d" % i, "text": "Line %d" % i, "mode": "avatar", "avatar": "look_1", "voice": None, "engine": "turbo",
           "status": status, "quote": {"seconds": 6.0, "credits": 2.0, "free": False}, "file": None, "duration": None,
           "credits_used": None, "place": None, "error": None, "created": "2026-12-10 09:00", "made": None}
    out.update(kw)
    return out


LINES = [line(1, "draft"), line(2, "made", file="heygen/h2.mp4", duration=5.97, credits_used=2, made="2026-12-10 09:10"),
         line(3, "placed", mode="voice", avatar=None, voice="vo_1", file="heygen/h3.wav", place={"at": 130.2, "replace": [128.0, 131.5]})]


class HeyGenTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        self.stub = tempfile.mkdtemp()
        yt = os.path.join(self.stub, "yt")
        open(yt, "w").write("#!%s\n%s" % (sys.executable, STAND_IN))
        os.chmod(yt, os.stat(yt).st_mode | stat.S_IEXEC)
        os.environ["STUDIO_YT"] = yt
        os.environ["HG_STUB"] = self.stub
        import importlib, server
        importlib.reload(server)
        self.srv = server
        self.server = server.make_server(0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.core.scaffold("v1", "problem", title="Video one")
        self.core.scaffold("p1", "problem", title="Not HubSpot", profile="dennis")
        os.makedirs(os.path.join(self.core.video_dir("v1"), "heygen"))
        json.dump({"lines": LINES}, open(os.path.join(self.core.video_dir("v1"), "heygen", "lines.json"), "w"))

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        cleanup(self.root); shutil.rmtree(self.stub, ignore_errors=True)
        for k in ("STUDIO_YT", "HG_STUB"):
            os.environ.pop(k, None)

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        h = {"Content-Type": "application/json", "X-Studio": "1"}
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if r.headers.get("Content-Type", "").startswith("application/json") else raw)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def act(self, action, args, video="v1"):
        return self.call("POST", "/api/videos/%s/action" % video, {"action": action, "args": args})

    def answer(self, op, out, rc=0, sleep=None):
        open(os.path.join(self.stub, op + ".out"), "w").write(out)
        open(os.path.join(self.stub, op + ".rc"), "w").write(str(rc))
        if sleep:
            open(os.path.join(self.stub, op + ".sleep"), "w").write(str(sleep))

    def calls(self):
        p = os.path.join(self.stub, "calls.jsonl")
        return [json.loads(l) for l in open(p)] if os.path.exists(p) else []

    def test_only_hubspot_videos(self):
        for method, path, body in (("GET", "/api/videos/p1/heygen", None), ("GET", "/api/videos/p1/heygen/lines", None),
                                   ("POST", "/api/videos/p1/heygen/use", {"mode": "voice"}),
                                   ("POST", "/api/videos/p1/heygen/say", {"text": "Hello there"}),
                                   ("POST", "/api/videos/p1/heygen/drop", {"line": "h1"})):
            st, b = self.call(method, path, body)
            self.assertEqual(st, 400, path)
            self.assertIn("HubSpot", b["error"])
        for action in ("heygen-make", "heygen-place", "heygen-unplace"):
            st, b = self.act(action, {"line": "h1", "confirm": "h1", "at": 10}, video="p1")
            self.assertEqual(st, 400, action)
        self.assertEqual(self.calls(), [])

    def test_list_and_refresh(self):
        self.answer("list", "reading your avatars\n" + json.dumps(LIST) + "\n")
        st, b = self.call("GET", "/api/videos/v1/heygen")
        self.assertEqual((st, b["choice"]["mode"], b["engines"][0]["credits_per_min"]), (200, "avatar", 20))
        self.call("GET", "/api/videos/v1/heygen?refresh=1")
        self.assertEqual(self.calls(), [["heygen", "list", "v1", "--json"], ["heygen", "list", "v1", "--refresh", "--json"]])

    def test_backend_errors_come_back_as_plain_messages(self):
        self.answer("list", 'checking\n{"ok": false, "error": "not signed in: sign in with  heygen auth login --oauth"}\n', rc=3)
        st, b = self.call("GET", "/api/videos/v1/heygen")
        self.assertEqual((st, b["error"]), (400, "not signed in: sign in with  heygen auth login --oauth"))
        self.answer("use", "yt heygen check\n", rc=2)
        st, b = self.call("POST", "/api/videos/v1/heygen/use", {"mode": "off"})
        self.assertEqual((st, b["error"]), (400, "yt heygen use failed (exit 2): yt heygen check"))
        self.answer("say", "nothing useful\n")
        st, b = self.call("POST", "/api/videos/v1/heygen/say", {"text": "Hello"})
        self.assertEqual((st, b["error"]), (400, "yt heygen say printed no JSON: nothing useful"))

    def test_use_validates_its_choice(self):
        self.answer("use", json.dumps({"ok": True, "choice": dict(LIST["choice"], mode="voice", voice="vo_1")}) + "\n")
        st, b = self.call("POST", "/api/videos/v1/heygen/use", {"mode": "voice", "voice": "vo_1"})
        self.assertEqual((st, b["choice"]["voice"]), (200, "vo_1"))
        for bad in ({}, {"mode": "video"}, {"mode": "avatar", "engine": "warp"}, {"mode": "avatar", "avatar": "--yes"},
                    {"mode": "voice", "voice": "vo 1"}, {"mode": "voice", "voice": "../x"}):
            self.assertEqual(self.call("POST", "/api/videos/v1/heygen/use", bad)[0], 400, bad)
        self.call("POST", "/api/videos/v1/heygen/use", {"mode": "avatar", "avatar": "look_1", "engine": "avatar_iv"})
        self.assertEqual(self.calls(), [["heygen", "use", "v1", "--mode", "voice", "--voice", "vo_1", "--json"],
                                        ["heygen", "use", "v1", "--mode", "avatar", "--avatar", "look_1", "--engine", "avatar_iv", "--json"]])

    def test_say_passes_the_text_as_one_argument(self):
        self.answer("say", json.dumps({"ok": True, "line": line(4, "draft", text="x")}) + "\n")
        text = 'It\'s "free"; $(touch /tmp/nope) `id` & that\'s it'
        st, b = self.call("POST", "/api/videos/v1/heygen/say", {"text": "  %s  " % text, "mode": "voice", "voice": "vo_1",
                                                                "at": 130.25, "replace": "128-131.5"})
        self.assertEqual((st, b["line"]["id"], b["line"]["quote"]["credits"]), (200, "h4", 2.0))
        self.call("POST", "/api/videos/v1/heygen/say", {"text": "Short one", "at": "0", "engine": "turbo"})
        self.assertEqual(self.calls(), [["heygen", "say", "v1", text, "--mode", "voice", "--voice", "vo_1", "--at", "130.25",
                                         "--replace", "128-131.5", "--json"],
                                        ["heygen", "say", "v1", "Short one", "--engine", "turbo", "--at", "0", "--json"]])

    def test_say_refuses_bad_input(self):
        for bad in ({"text": ""}, {"text": "   "}, {"text": "--yes"}, {"text": "- a dash"}, {"text": "Hi", "mode": "off"},
                    {"text": "Hi", "at": "2:10"}, {"text": "Hi", "at": "-3"}, {"text": "Hi", "replace": "5-3"},
                    {"text": "Hi", "replace": "1-2-3"}, {"text": "Hi", "replace": "2:08-2:11"}, {"text": "x" * 2001}):
            self.assertEqual(self.call("POST", "/api/videos/v1/heygen/say", bad)[0], 400, bad)
        self.assertEqual(self.calls(), [])

    def test_make_needs_the_confirm_and_a_draft(self):
        for args in ({"line": "h1"}, {"line": "h1", "confirm": "h2"}, {"line": "h1", "confirm": True}, {"line": "h2", "confirm": "h2"},
                     {"line": "h3", "confirm": "h3"}, {"line": "h9", "confirm": "h9"}, {"line": "h1; rm -rf ~", "confirm": "h1; rm -rf ~"}):
            self.assertEqual(self.act("heygen-make", args)[0], 400, args)
        self.assertEqual(self.calls(), [])
        self.answer("make", 'uploading\nrendering 40%\n{"ok": true, "line": {"id": "h1", "status": "made", "credits_used": 2}}\n')
        st, b = self.act("heygen-make", {"line": "h1", "confirm": "h1"})
        self.assertEqual(st, 200)
        self.core.wait_job("v1", b["job"], 10)
        self.assertEqual(self.calls(), [["heygen", "make", "v1", "h1", "--yes", "--json"]])
        st, j = self.call("GET", "/api/videos/v1/jobs/" + b["job"])
        self.assertEqual((j["label"], j["exit"], j["heygen"]["line"]["credits_used"]), ("HeyGen: make h1", 0, 2))

    def test_a_failed_line_can_be_made_again(self):
        lines = [line(1, "failed", error="HeyGen said no")]
        json.dump({"lines": lines}, open(os.path.join(self.core.video_dir("v1"), "heygen", "lines.json"), "w"))
        self.answer("make", '{"ok": false, "error": "not signed in: sign in with  heygen auth login --oauth"}\n', rc=3)
        st, b = self.act("heygen-make", {"line": "h1", "confirm": "h1"})
        j = self.core.wait_job("v1", b["job"], 10)
        st, j = self.call("GET", "/api/videos/v1/jobs/" + b["job"])
        self.assertEqual((j["exit"], j["heygen"]["ok"]), (3, False))
        self.assertIn("heygen auth login --oauth", j["heygen"]["error"])

    def test_place_and_unplace_run_as_jobs(self):
        self.answer("place", 'rebuilding the flat cut\n{"ok": true, "line": {"id": "h2", "status": "placed"}, "notes": ["the cut is 6:12 now"]}\n')
        st, b = self.act("heygen-place", {"line": "h2", "at": "130.20", "replace": "128-131.5"})
        self.assertEqual(st, 200)
        self.core.wait_job("v1", b["job"], 10)
        st, j = self.call("GET", "/api/videos/v1/jobs/" + b["job"])
        self.assertEqual((j["label"], j["heygen"]["notes"]), ("HeyGen: place h2 at 130.2 s", ["the cut is 6:12 now"]))
        st, b = self.act("heygen-unplace", {"line": "h3"})
        self.core.wait_job("v1", b["job"], 10)
        for args in ({"line": "h2"}, {"line": "h2", "at": "2:10"}, {"line": "h2", "at": 5, "replace": "9-4"}, {"line": "x2", "at": 5}):
            self.assertEqual(self.act("heygen-place", args)[0], 400, args)
        self.assertEqual(self.calls(), [["heygen", "place", "v1", "h2", "--at", "130.2", "--replace", "128-131.5", "--json"],
                                        ["heygen", "unplace", "v1", "h3", "--json"]])

    def test_a_busy_line_or_cut_is_refused(self):
        self.answer("make", '{"ok": true}\n', sleep=2)
        st, b = self.act("heygen-make", {"line": "h1", "confirm": "h1"})
        self.assertEqual(st, 200)
        self.answer("lines", json.dumps({"ok": True, "lines": LINES, "cover": []}) + "\n")
        st, lines = self.call("GET", "/api/videos/v1/heygen/lines")
        self.assertEqual(lines["running"], {"h1": "make"})
        st, e = self.act("heygen-make", {"line": "h1", "confirm": "h1"})
        self.assertEqual(st, 400); self.assertIn("busy", e["error"])
        self.assertEqual(self.call("POST", "/api/videos/v1/heygen/drop", {"line": "h1"})[0], 400)
        self.answer("place", '{"ok": true}\n', sleep=2)
        st, p = self.act("heygen-place", {"line": "h2", "at": 10})
        self.assertEqual(st, 200)
        st, e = self.act("heygen-unplace", {"line": "h3"})
        self.assertEqual(st, 400); self.assertIn("rebuilt", e["error"])
        self.core.wait_job("v1", b["job"], 10); self.core.wait_job("v1", p["job"], 10)
        st, lines = self.call("GET", "/api/videos/v1/heygen/lines")
        self.assertEqual(lines["running"], {})
        self.assertEqual(sorted(c[1] for c in self.calls()), ["lines", "lines", "make", "place"])

    def test_two_makes_at_once_start_one_job(self):
        self.answer("make", '{"ok": true}\n', sleep=2)
        got = []
        go = lambda: got.append(self.act("heygen-make", {"line": "h1", "confirm": "h1"}))
        ts = [threading.Thread(target=go) for _ in range(2)]
        [t.start() for t in ts]; [t.join(20) for t in ts]
        self.assertEqual(sorted(st for st, _ in got), [200, 400])
        self.core.wait_job("v1", next(b["job"] for st, b in got if st == 200), 10)
        self.assertEqual(self.calls(), [["heygen", "make", "v1", "h1", "--yes", "--json"]])

    def test_lines_with_cover_and_the_file_fallback(self):
        cover = [{"line": "h3", "start": 130.2, "end": 136.1, "covered_by": None}]
        self.answer("lines", json.dumps({"ok": True, "lines": LINES, "cover": cover}) + "\n")
        st, b = self.call("GET", "/api/videos/v1/heygen/lines")
        self.assertEqual((st, b["cover"], b["running"]), (200, cover, {}))
        self.answer("lines", "yt heygen check\n", rc=2)
        st, b = self.call("GET", "/api/videos/v1/heygen/lines")
        self.assertEqual((st, [l["id"] for l in b["lines"]], b["cover"]), (200, ["h1", "h2", "h3"], []))
        self.assertIn("exit 2", b["error"])
        os.remove(os.path.join(self.core.video_dir("v1"), "heygen", "lines.json"))
        st, b = self.call("GET", "/api/videos/v1/heygen/lines")
        self.assertEqual((st, b["lines"]), (200, []))

    def test_drop_runs_now(self):
        st, b = self.call("POST", "/api/videos/v1/heygen/drop", {"line": "h1"})
        self.assertEqual((st, b), (200, {"ok": True}))
        for bad in ({}, {"line": "../h1"}, {"line": "h"}, {"line": "H1"}):
            self.assertEqual(self.call("POST", "/api/videos/v1/heygen/drop", bad)[0], 400, bad)
        self.assertEqual(self.calls(), [["heygen", "drop", "v1", "h1", "--json"]])

    def test_a_made_file_plays_through_the_media_route(self):
        open(os.path.join(self.core.video_dir("v1"), "heygen", "h3.wav"), "wb").write(b"RIFF0000WAVEfmt ")
        st, raw = self.call("GET", "/media/v1/heygen/h3.wav?v=2026-12-10%2009%3A10")
        self.assertEqual((st, raw), (200, b"RIFF0000WAVEfmt "))

    def test_last_json(self):
        lj = self.srv.last_json
        self.assertEqual(lj('step 1\n{"a": 1}\nstep {2}\n{"ok": true, "n": 2}\n'), {"ok": True, "n": 2})
        self.assertEqual(lj('{\n "ok": false,\n "error": "x"\n}\n'), {"ok": False, "error": "x"})
        self.assertEqual(lj('{"ok": true}\n{broken\n'), {"ok": True})
        self.assertIsNone(lj("no JSON here\n[1, 2]\n"))
        self.assertIsNone(lj(""))


if __name__ == "__main__":
    unittest.main()
