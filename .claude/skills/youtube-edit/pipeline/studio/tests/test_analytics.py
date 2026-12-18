import datetime as dt, json, os, threading, unittest, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from helpers import temp_root, cleanup

TODAY = dt.date.today()
D = lambda n: (TODAY - dt.timedelta(days=n)).isoformat()
CATALOG = """# Video catalog

<!-- video:one -->
### First video

- **Slug:** `one` · **Channel:** HubSpot Developers · **Series:** Going Headless
- **Status:** published
- **YouTube:** https://youtu.be/AAAAAAAAAAA
- **Published:** %s
- **Length:** 06:44
<!-- /video:one -->

<!-- video:two -->
### Second video

- **Slug:** `two` · **Channel:** HubSpot Developers · **Series:** Going Headless
- **Status:** published
- **YouTube:** https://www.youtube.com/watch?v=BBBBBBBBBBB
- **Published:** %s
<!-- /video:two -->

<!-- video:draft -->
### Not live

- **Slug:** `draft` · **Channel:** HubSpot Developers
- **Status:** draft
- **YouTube:**
<!-- /video:draft -->
""" % (D(40), D(5))


class Fake(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *a):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
        Fake.calls.append(("token", body))
        if body.get("grant_type") == ["authorization_code"]:
            return self.reply(200, {"access_token": "at1", "refresh_token": "rt1", "expires_in": 3600})
        return self.reply(200, {"access_token": "at2", "expires_in": 3600})

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        Fake.calls.append(("get", u.path, q))
        if u.path.startswith("/bitly/bitlinks/"):
            return self.reply(200, {"link_clicks": [{"date": D(2) + "T00:00:00+0000", "clicks": 5}, {"date": D(60) + "T00:00:00+0000", "clicks": 3}]})
        vid = q.get("filters", "").split("==")[-1]
        dims, mets = q.get("dimensions"), q.get("metrics", "").split(",")
        if "videoThumbnailImpressions" in mets:
            return self.reply(400, {"error": {"message": "Unknown identifier (videoThumbnailImpressions)"}})
        if dims == "day":
            n = 10 if vid == "AAAAAAAAAAA" else 3
            rows = [[D(k)] + [100 if m == "views" else 200.0 if m == "estimatedMinutesWatched" else 50.0 if m == "averageViewPercentage" else 1 for m in mets]
                    for k in range(n, 0, -1)]
            rows[0][1 + mets.index("views")] = 1000 if vid == "AAAAAAAAAAA" else 100
        elif dims == "insightTrafficSourceType":
            rows = [["YT_SEARCH", 700, 10.0], ["RELATED_VIDEO", 300, 5.0]]
        else:
            rows = [[i / 10, 1 - i / 20, 0.6] for i in range(11)]
        return self.reply(200, {"columnHeaders": [{"name": dims}] + [{"name": m} for m in mets], "rows": rows})


class AnalyticsTest(unittest.TestCase):
    def setUp(self):
        self.root, self.core = temp_root()
        os.makedirs(os.path.join(self.root, "catalog"))
        open(os.path.join(self.root, "catalog", "VIDEOS.md"), "w").write(CATALOG)
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake); Fake.calls = []
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % self.fake.server_address[1]
        self.env = {"YTA_API": base + "/v2", "YTA_TOKEN_URL": base + "/token", "BITLY_API": base + "/bitly", "BITLY_TOKEN": "bt",
                    "YTA_YOUTUBE_ANALYTICS_CLIENT": "", "YTA_YOUTUBE_ANALYTICS_TOKEN": ""}
        os.environ.update(self.env)
        import importlib, analytics
        importlib.reload(analytics); self.an = analytics
        self.core.scaffold("one", "problem", title="First video")
        os.makedirs(os.path.join(self.core.video_dir("one"), "youtube"))
        open(os.path.join(self.core.video_dir("one"), "youtube", "links.tsv"), "w").write(
            "key\tlabel\tback_half\tbitly\tlong\nexercise:desc\tTry it\tx\thttps://hsdev.fyi/abc\thttps://x\nother:pinned\tNo short\ty\t\thttps://y\n")

    def tearDown(self):
        self.fake.shutdown(); self.fake.server_close()
        for k in self.env:
            os.environ.pop(k, None)
        cleanup(self.root)

    def test_catalog_and_campaigns(self):
        live = {v["name"]: v for v in self.an.live_videos()}
        self.assertEqual(sorted(live), ["one", "two"])
        self.assertEqual((live["one"]["id"], live["two"]["id"], live["one"]["series"]), ("AAAAAAAAAAA", "BBBBBBBBBBB", ["Going Headless"]))
        self.an.save_campaign("Beta launch", ["one", "two"], "December push")
        self.an.tag_video("one", ["Beta launch", "Q1 theme"])
        self.an.tag_video("two", [])
        c = {x["slug"]: x for x in self.an.load_campaigns()}
        self.assertEqual((c["beta-launch"]["videos"], c["q1-theme"]["videos"], c["beta-launch"]["note"]), (["one"], ["one"], "December push"))
        self.an.save_campaign("Beta launch v2", old_slug="beta-launch")
        self.assertIn("beta-launch-v2", [x["slug"] for x in self.an.load_campaigns()])
        self.an.delete_campaign("q1-theme")
        self.assertEqual([x["slug"] for x in self.an.load_campaigns()], ["beta-launch-v2"])
        with self.assertRaises(ValueError):
            self.an.save_campaign("  ")
        with self.assertRaises(ValueError):
            self.an.tag_video("../x", ["a"])

    def test_link_clicks_before_youtube_sign_in(self):
        r = self.an.pull()
        self.assertEqual(sorted(r["pulled"]), ["one", "two"])
        st = self.an.load_store("one")
        self.assertEqual((st["bitly"]["links"][0]["clicks"], "daily" in st), (8, False))
        self.assertFalse(any(c[0] == "get" and c[1].startswith("/v2") for c in Fake.calls))
        self.assertEqual(self.an.overview(0)["total"]["clicks"], 8)

    def test_signin_pull_and_overview(self):
        with self.assertRaises(ValueError):
            self.an.signin_url("http://127.0.0.1:4040/api/analytics/oauth")
        with self.assertRaises(ValueError):
            self.an.set_client('{"installed": {}}')
        self.an.set_client(json.dumps({"installed": {"client_id": "cid", "client_secret": "sec"}}))
        url = self.an.signin_url("http://127.0.0.1:4040/api/analytics/oauth")
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.assertEqual((q["client_id"], q["access_type"], q["code_challenge_method"]), ("cid", "offline", "S256"))
        with self.assertRaises(ValueError):
            self.an.finish_signin("code", "not-the-state")
        self.an.finish_signin("code", q["state"])
        self.assertTrue(self.an.auth_status()["signed_in"])
        tok = next(c[1] for c in Fake.calls if c[0] == "token")
        self.assertEqual((tok["code_verifier"][0] != "", tok["redirect_uri"][0]), (True, "http://127.0.0.1:4040/api/analytics/oauth"))
        r = self.an.pull()
        self.assertEqual((sorted(r["pulled"]), r["failed"]), (["one", "two"], {}))
        st = self.an.load_store("one")
        self.assertEqual((st["reach"], len(st["daily"]), st["traffic"][0]["label"], st["bitly"]["links"][0]["clicks"]), ("manual", 10, "YouTube search", 8))
        self.assertEqual(len(st["bitly"]["links"]), 1)
        self.assertNotIn("bitly", self.an.load_store("two"))                 # no folder here, so no links
        o = self.an.overview(0)
        self.assertEqual((o["total"]["views"], o["total"]["clicks"], o["total"]["videos"]), (1900 + 300, 8, 2))
        self.assertEqual(o["total"]["avg_pct"], 50.0)
        self.assertEqual(o["series"][0]["title"], "Going Headless")
        w = self.an.overview(7)
        self.assertEqual((w["total"]["views"], w["total"]["clicks"]), (700 + 300, 5))
        self.assertEqual(len(w["daily"]), 8)
        self.an.set_manual("one", impressions="20000", ctr="4.5")
        v = self.an.video("one", 0)
        self.assertEqual((v["impressions"], v["ctr"], len(v["retention"]), v["links"][0]["clicks"]), (20000, 4.5, 11, 8))
        with self.assertRaises(ValueError):
            self.an.set_manual("one", ctr="140")
        self.an.save_campaign("Launch", ["one"])
        g = self.an.group("campaign", "launch", 0)
        self.assertEqual((g["total"]["views"], g["members"], len(g["lines"])), (1900, ["one"], 1))
        with self.assertRaises(KeyError):
            self.an.video("draft")
        with self.assertRaises(ValueError):
            self.an.pull("draft")

    def test_over_http(self):
        import importlib, server
        importlib.reload(server)
        s = server.make_server(0); port = s.server_address[1]
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            def call(path, body=None, follow=True):
                req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method="POST" if body is not None else "GET",
                                             data=json.dumps(body).encode() if body is not None else None, headers={"X-Studio": "1", "Content-Type": "application/json"})
                opener = urllib.request.build_opener(*([] if follow else [NoRedirect()]))
                try:
                    with opener.open(req, timeout=10) as r:
                        return r.status, json.loads(r.read() or b"{}"), r.headers
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read() or b"{}") if e.code != 302 else {}, e.headers
            st, d, _ = call("/api/analytics?days=28")
            self.assertEqual((st, len(d["videos"]), d["auth"]["client"]), (200, 2, False))
            self.assertEqual(call("/api/analytics/client", {"json": "nope"})[0], 400)
            self.assertEqual(call("/api/analytics/client", {"json": json.dumps({"installed": {"client_id": "c", "client_secret": "s"}})})[0], 200)
            st, _, h = call("/api/analytics/signin", follow=False)
            self.assertEqual(st, 302)
            self.assertTrue(h["Location"].startswith("https://accounts.google.com/"))
            self.assertIn(urllib.parse.quote("http://127.0.0.1:%d/api/analytics/oauth" % port, safe=""), h["Location"])
            st, _, h = call("/api/analytics/oauth?state=bad&code=x", follow=False)
            self.assertTrue(h["Location"].startswith("/#/a?error="))
            st, c, _ = call("/api/analytics/campaign", {"title": "Launch", "videos": ["one"]})
            self.assertEqual(c["slug"], "launch")
            self.assertEqual(call("/api/analytics/campaign/launch?days=all")[0], 200)
            self.assertEqual(call("/api/analytics/video/one?days=7")[0], 200)
            self.assertEqual(call("/api/analytics/video/draft")[0], 404)
            self.assertEqual(call("/api/analytics/tags", {"name": "two", "campaigns": ["Launch"]})[0], 200)
            self.assertEqual(sorted(call("/api/analytics/campaign/launch")[1]["members"]), ["one", "two"])
            self.assertEqual(call("/api/analytics/series/going-headless")[1]["total"]["videos"], 2)
        finally:
            s.shutdown(); s.server_close()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


if __name__ == "__main__":
    unittest.main()
