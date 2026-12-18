import importlib.util, json, os, stat, subprocess, sys, unittest

from .helpers import SCRIPTS, ffmpeg, load, needs_ffmpeg, scratch, write

spec = importlib.util.spec_from_file_location("heygen", os.path.join(SCRIPTS, "heygen.py"))
heygen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(heygen)

FAKE = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
a = sys.argv[1:]
LOG = os.environ["FAKE_LOG"]
open(LOG, "a").write(json.dumps(a) + "\n")
if os.environ.get("HEYGEN_API_KEY"):
    print(json.dumps({"error": {"message": "api key leaked"}})); sys.exit(1)
def out(o, rc=0):
    print(json.dumps(o)); sys.exit(rc)
state = os.environ["FAKE_STATE"]
credits = int(open(state).read()) if os.path.exists(state) else 200
if a[:3] == ["user", "me", "get"]:
    out({"data": {"billing_type": "subscription", "first_name": "Dennis", "last_name": "Edson", "username": "u1",
                  "subscription": {"plan": "enterprise", "credits": {"premium_credits": {"remaining": credits}}}}})
if a[:2] == ["avatar", "list"]:
    fails, cnt = int(os.environ.get("FAKE_TLS_FAILS", "0")), os.environ["FAKE_STATE"] + ".tls"
    n = int(open(cnt).read()) if os.path.exists(cnt) else 0
    if n < fails:
        open(cnt, "w").write(str(n + 1))
        out({"error": {"code": "timeout", "message": 'request timed out after 30s: Get "https://api.heygen.com/v3/avatars?'
             'limit=50&ownership=private&token=eyJ0c2VjcmV0": net/http: TLS handshake timeout'}}, 1)
    out({"data": [{"id": "gx", "name": "colleague@x.com", "preview_image_url": "https://h/upload/other/a.jpg"},
                  {"id": "g1", "name": "Dennis Edson", "preview_image_url": "https://h/upload/u1/a.jpg", "created_at": 10},
                  {"id": "g2", "name": "Dennis Edson v3", "preview_image_url": "https://h/upload/u1/b.jpg", "created_at": 20}],
         "has_more": False})
if a[:2] == ["avatar", "get"]:
    g = {"g1": {"id": "g1", "name": "Dennis Edson", "consent_status": "accepted", "status": "completed", "default_voice_id": "lv1", "created_at": 10},
         "g2": {"id": "g2", "name": "Dennis Edson v3", "consent_status": "accepted", "status": "completed", "default_voice_id": "lv2", "created_at": 20}}
    out({"data": g[a[2]]})
if a[:3] == ["avatar", "looks", "list"]:
    gid = a[a.index("--group-id") + 1]
    out({"data": [{"id": "look-" + gid, "name": "Dennis Edson" + (" v3" if gid == "g2" else ""), "avatar_type": "digital_twin",
                   "status": "completed", "group_id": gid, "supported_api_engines": ["avatar_v", "heygen-avatar-6-turbo"]},
                  {"id": "photo-" + gid, "name": "Studio " + gid, "avatar_type": "photo_avatar", "status": "completed", "group_id": gid}],
         "has_more": False})
if a[:4] == ["model", "audio", "voices", "list"]:
    out({"data": [{"voice_id": "mv1", "name": "Dennis Speaking", "mode": "instant", "status": "ACTIVE", "language": "en", "created_at": 30},
                  {"voice_id": "mvx", "name": "Voice Clone", "mode": "instant", "status": "ACTIVE", "language": "ja", "created_at": 40}]})
media = os.environ["FAKE_MEDIA"]
if a[:2] == ["video", "create"]:
    open(state, "w").write(str(credits - 2))
    out({"data": {"video_id": "vid1", "status": "waiting"}})
if a[:2] == ["video", "get"]:
    import time
    time.sleep(float(os.environ.get("FAKE_GET_SLEEP", "0")))
    out({"data": {"id": a[2], "status": "completed", "duration": 2.0}})
if a[:2] == ["video", "download"]:
    p = a[a.index("--output-path") + 1]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25", "-f", "lavfi", "-i",
                    "sine=frequency=880:sample_rate=44100", "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", p], check=True)
    out({"message": "Downloaded video to " + p})
if a[:4] == ["model", "audio", "tts", "create"]:
    p = os.path.join(media, "tts.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=500:sample_rate=44100", "-t", "1.5", p], check=True)
    out({"data": {"audio_url": "file://" + p, "duration": 1.5}})
if a[:2] == ["asset", "create"]:
    p = a[a.index("--file") + 1]
    out({"data": {"asset_id": "asset-" + os.path.basename(p), "url": "https://h/a", "mime_type": "audio/wav", "size_bytes": os.path.getsize(p)}})
if a[:4] == ["model", "audio", "sts", "create"]:
    p = os.path.join(media, "sts.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000", "-t", "2", p], check=True)
    open(state, "w").write(str(credits - 1))
    out({"data": {"audio_url": "file://" + p, "duration": 2.0}})
out({"error": {"message": "unknown %s" % a}}, 2)
'''


class HeyGenFlow(unittest.TestCase):
    def setUp(self):
        self.root = scratch(self)
        self.v = os.path.join(self.root, "videos", "demo")
        write(os.path.join(self.v, "video.json"), {"name": "demo", "profile": "hubspot"})
        self.cli = write(os.path.join(self.root, "fake-heygen"), FAKE)
        os.chmod(self.cli, os.stat(self.cli).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.root, "log.jsonl")
        os.makedirs(os.path.join(self.root, "media"))
        self.env = dict(os.environ, STUDIO_ROOT=self.root, HEYGEN_CLI=self.cli, FAKE_LOG=self.log,
                        FAKE_STATE=os.path.join(self.root, "credits"), FAKE_MEDIA=os.path.join(self.root, "media"),
                        HEYGEN_API_KEY="must-not-reach-the-cli", HEYGEN_RETRY_WAITS="0,0")

    def hg(self, *args):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "heygen.py")] + list(args), capture_output=True, text=True,
                           env=self.env)
        last = [ln for ln in r.stdout.strip().splitlines() if ln.startswith("{")]
        return r.returncode, (json.loads(last[-1]) if last else None), r

    def test_list_picks_newest_of_yours_and_hides_colleagues(self):
        rc, out, r = self.hg("list", "demo", "--json")
        self.assertEqual(rc, 0, r.stderr)
        self.assertEqual(out["choice"]["mode"], "voice")
        self.assertEqual(out["choice"]["avatar"], "look-g2")
        self.assertEqual(out["choice"]["voice"], "mv1")
        self.assertNotIn("colleague", json.dumps(out))
        self.assertEqual([v["id"] for v in out["voices"]], ["mv1"])
        self.assertEqual({e["id"] for e in out["engines"]}, {"turbo", "avatar_v", "avatar_iv", "avatar_iii"})

    def test_a_slow_moment_is_retried(self):
        self.env["FAKE_TLS_FAILS"] = "2"
        rc, out, r = self.hg("list", "demo", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        self.assertIsNone(out["error"])

    def test_no_answer_falls_back_to_the_last_list_without_urls(self):
        rc, out, _ = self.hg("list", "demo", "--json")
        self.assertEqual(rc, 0)
        cache = os.path.join(self.root, "videos", "_heygen", "choices.json")
        c = load(cache); c["ts"] = 0; write(cache, c)
        self.env["FAKE_TLS_FAILS"] = "99"
        rc, out, _ = self.hg("list", "demo", "--json")
        self.assertEqual(rc, 0)
        self.assertEqual(out["choice"]["voice"], "mv1")
        self.assertIn("showing your list from", out["error"])
        self.assertIn("didn't answer (tls handshake timeout)", out["error"])
        self.assertNotIn("token=", out["error"]); self.assertNotIn("https://", out["error"])

    def test_no_answer_and_no_list_yet_is_one_plain_line(self):
        self.env["FAKE_TLS_FAILS"] = "99"
        rc, out, _ = self.hg("list", "demo", "--json")
        self.assertEqual(rc, 1)
        self.assertTrue(out["error"].startswith("HeyGen didn't answer"))
        self.assertNotIn("token=", out["error"])

    def test_other_profiles_are_refused(self):
        write(os.path.join(self.v, "video.json"), {"name": "demo", "profile": "devs-after-dark"})
        rc, out, _ = self.hg("list", "demo", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("hubspot profile only", out["error"])

    def test_use_say_quote_and_the_yes_gate(self):
        rc, out, r = self.hg("use", "demo", "--mode", "avatar", "--avatar", "Dennis Edson", "--engine", "avatar_v", "--json")
        self.assertEqual(rc, 0, r.stderr)
        self.assertEqual((out["choice"]["mode"], out["choice"]["avatar"], out["choice"]["engine"]), ("avatar", "look-g1", "avatar_v"))
        rc, out, _ = self.hg("say", "demo", "Hey y'all, this is a line from my digital twin.", "--json")
        line = out["line"]
        self.assertEqual((line["id"], line["mode"], line["avatar"], line["status"]), ("h1", "avatar", "look-g1", "draft"))
        self.assertGreater(line["quote"]["credits"], 0)
        rc, out, _ = self.hg("say", "demo", "A voice line instead.", "--mode", "voice", "--json")
        self.assertEqual((out["line"]["id"], out["line"]["voice"]), ("h2", "mv1"))
        rc, out, _ = self.hg("make", "demo", "h1", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("--yes", out["error"])
        with open(self.log) as f:
            self.assertFalse(any('"create"' in ln for ln in f))

    @needs_ffmpeg
    def test_make_place_cover_unplace_drop(self):
        os.makedirs(os.path.join(self.v, "raw"), exist_ok=True)
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
               "-t", "8", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "1", os.path.join(self.v, "raw", "cam.mp4"))
        write(os.path.join(self.v, "cut-list.json"), {"source_duration": 8.0, "kept": [{"start": 0.5, "end": 3.0}, {"start": 4.0, "end": 7.5}]})
        os.makedirs(os.path.join(self.v, "public"), exist_ok=True)
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "apply-cut.py"), "--input", os.path.join(self.v, "raw", "cam.mp4"),
                            "--cut-list", os.path.join(self.v, "cut-list.json"), "--out", os.path.join(self.v, "public", "input-video.mp4"),
                            "--grade", "blacks", "--vf", "scale=-2:360"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        write(os.path.join(self.v, "storyboard.json"), {"id": "demo", "duration": 6.0, "video": "input-video.mp4",
              "beats": [{"type": "line", "id": "early", "in": 0.5, "out": 1.5}, {"type": "line", "id": "late", "in": 4.0, "out": 5.0,
                         "items": [["A", 4.2, "-"]]}],
              "camera": [["set", 2.5, 1.0], ["creep", 3.0, 5.5, 1.1]]})
        self.hg("say", "demo", "A voice line for the gap.", "--mode", "voice")
        rc, out, r = self.hg("make", "demo", "h1", "--yes", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        self.assertEqual((out["line"]["status"], out["line"]["file"]), ("made", os.path.join("heygen", "h1.wav")))
        rc, out, r = self.hg("place", "demo", "h1", "--at", "2.4", "--no-transcribe", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        self.assertEqual(out["line"]["status"], "placed")
        self.assertAlmostEqual(out["line"]["place"]["at"], 2.5, places=2)
        cm = load(os.path.join(self.v, "cut-map.json"))
        self.assertAlmostEqual(cm["flat_duration"], 7.5, places=2)
        self.assertEqual([s.get("insert") for s in cm["segments"]], [None, "h1", None])
        sb = load(os.path.join(self.v, "storyboard.json"))
        self.assertEqual(sb["beats"][0]["in"], 0.5)
        self.assertAlmostEqual(sb["beats"][1]["in"], 5.5, places=2)
        self.assertAlmostEqual(sb["beats"][1]["items"][0][1], 5.7, places=2)
        self.assertAlmostEqual(sb["camera"][0][1], 4.0, places=2)
        self.assertAlmostEqual(sb["duration"], 7.5, places=2)
        rc, out, _ = self.hg("lines", "demo", "--json")
        self.assertEqual(out["cover"][0]["covered_by"], None)
        sb["beats"].append({"type": "clip", "id": "cover", "src": "broll/x.mp4", "in": 2.4, "out": 4.1})
        write(os.path.join(self.v, "storyboard.json"), sb)
        rc, out, _ = self.hg("lines", "demo", "--json")
        self.assertEqual(out["cover"][0]["covered_by"], "cover")
        rc, out, _ = self.hg("drop", "demo", "h1", "--json")
        self.assertEqual(rc, 1)
        rc, out, r = self.hg("unplace", "demo", "h1", "--no-transcribe", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        self.assertAlmostEqual(load(os.path.join(self.v, "cut-map.json"))["flat_duration"], 6.0, places=2)
        self.assertNotIn("inserts", load(os.path.join(self.v, "cut-list.json")))
        self.assertAlmostEqual(load(os.path.join(self.v, "storyboard.json"))["beats"][1]["in"], 4.0, places=2)
        rc, out, _ = self.hg("drop", "demo", "h1", "--json")
        self.assertEqual(rc, 0)
        self.assertFalse(os.path.exists(os.path.join(self.v, "heygen", "h1.wav")))

    @needs_ffmpeg
    def test_avatar_make_records_credits_and_uses_the_engine(self):
        self.hg("use", "demo", "--mode", "avatar", "--engine", "avatar_v")
        self.hg("say", "demo", "An avatar line.")
        rc, out, r = self.hg("make", "demo", "h1", "--yes", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        self.assertEqual(out["line"]["credits_used"], 2)
        body = load(os.path.join(self.v, "heygen", "h1.request.json"))
        self.assertEqual((body["avatar_id"], body["engine"]), ("look-g2", {"type": "avatar_v"}))

    @needs_ffmpeg
    def test_mirror_revoices_a_recording_and_the_twin_lip_syncs_it(self):
        self.hg("use", "demo", "--mode", "avatar")
        rec = os.path.join(self.root, "buh-bye.wav")
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=260:sample_rate=48000", "-t", "3", rec)
        rc, out, r = self.hg("mirror", "demo", rec, "--text", "Buh bye.", "--start", "0.5", "--end", "2.75", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        line = out["line"]
        self.assertEqual((line["voice"], line["mirror"]["voice_name"]), ("mv1", "Dennis Speaking"))
        self.assertAlmostEqual(line["quote"]["seconds"], 2.25, places=1)
        self.assertGreater(line["quote"]["credits"], 1)
        rc, out, r = self.hg("make", "demo", line["id"], "--json")
        self.assertNotEqual(rc, 0)                              # nothing is spent without the yes
        rc, out, r = self.hg("make", "demo", line["id"], "--yes", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        sts = load(os.path.join(self.v, "heygen", "%s.sts.request.json" % line["id"]))
        self.assertEqual(sts["audio"], {"type": "asset_id", "asset_id": "asset-%s.source.wav" % line["id"]})
        body = load(os.path.join(self.v, "heygen", "%s.request.json" % line["id"]))
        self.assertEqual(body["audio_asset_id"], "asset-%s.sts.wav" % line["id"])
        self.assertNotIn("script", body); self.assertNotIn("voice_id", body)
        calls = [json.loads(x) for x in open(self.log)]
        sts_call = [c for c in calls if c[:4] == ["model", "audio", "sts", "create"]][0]
        self.assertEqual(sts_call[sts_call.index("--voice-id") + 1], "mv1")
        self.assertEqual(out["line"]["credits_used"], 3)          # 1 for speech to speech, 2 for the video
        self.assertTrue(os.path.exists(os.path.join(self.v, out["line"]["file"])))

    @needs_ffmpeg
    def test_listen_is_a_free_voice_take_in_the_avatars_voice(self):
        self.hg("use", "demo", "--mode", "avatar", "--avatar", "Dennis Edson")
        self.hg("say", "demo", "An avatar line to hear first.")
        rc, out, r = self.hg("listen", "demo", "h1", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        li = out["line"]["listen"]
        self.assertEqual((li["voice"], li["model"], li["credits_used"]), ("lv1", "heygen-voice-1-turbo-free", 0))
        self.assertEqual(out["line"]["status"], "draft")              # still quoted: the real clip is made as before
        self.assertTrue(os.path.exists(os.path.join(self.v, li["file"])))
        body = load(os.path.join(self.v, "heygen", "h1.listen.request.json"))
        self.assertEqual((body["voice_id"], body["model"]), ("lv1", "heygen-voice-1-turbo-free"))
        rc, out, r = self.hg("listen", "demo", "h1", "--json")
        self.assertEqual(rc, 0)
        self.assertEqual(sum(1 for x in open(self.log) if '"tts"' in x), 1)

    @needs_ffmpeg
    def test_a_make_keeps_what_was_written_meanwhile(self):
        import threading
        self.hg("use", "demo", "--mode", "avatar", "--engine", "avatar_v")
        self.hg("say", "demo", "The long one.")
        self.env["FAKE_GET_SLEEP"] = "2"
        res = {}
        t = threading.Thread(target=lambda: res.update(r=self.hg("make", "demo", "h1", "--yes", "--json")))
        t.start()
        import time
        time.sleep(0.8)
        self.env.pop("FAKE_GET_SLEEP")
        self.hg("say", "demo", "Drafted while h1 was being made.")
        self.hg("use", "demo", "--blink", "on")
        t.join(30)
        self.assertEqual(res["r"][0], 0, res["r"][2].stderr)
        store = load(os.path.join(self.v, "heygen", "lines.json"))
        self.assertEqual({l["id"]: l["status"] for l in store["lines"]}, {"h1": "made", "h2": "draft"})
        self.assertTrue(store["choice"].get("blink"))

    @needs_ffmpeg
    def test_fewer_gestures_on_turbo(self):
        self.hg("use", "demo", "--mode", "avatar", "--engine", "turbo", "--gestures", "less", "--motion", "Hands low and mostly still.")
        self.hg("say", "demo", "A calm line.")
        self.hg("say", "demo", "A V line.", "--engine", "avatar_v")
        rc, out, _ = self.hg("lines", "demo", "--json")
        lines = {l["id"]: l for l in out["lines"]}
        self.assertEqual(lines["h1"].get("gestures"), "less")
        self.assertNotIn("gestures", lines["h2"])
        rc, out, r = self.hg("make", "demo", "h1", "--yes", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        body = load(os.path.join(self.v, "heygen", "h1.request.json"))
        self.assertEqual(body["engine"], {"type": "heygen-avatar-6-turbo", "motion_expressiveness": "less"})
        self.assertEqual(body["motion_prompt"], "Hands low and mostly still.")
        self.hg("use", "demo", "--gestures", "default")
        self.hg("say", "demo", "Back to normal.")
        rc, out, _ = self.hg("lines", "demo", "--json")
        self.assertNotIn("gestures", [l for l in out["lines"] if l["id"] == "h3"][0])

    @needs_ffmpeg
    def test_blink_reaches_avatar_v_only(self):
        self.hg("use", "demo", "--mode", "avatar", "--engine", "avatar_v", "--blink", "on")
        self.hg("say", "demo", "A blinking line.")
        self.hg("say", "demo", "A turbo line.", "--engine", "turbo")
        rc, out, _ = self.hg("lines", "demo", "--json")
        lines = {l["id"]: l for l in out["lines"]}
        self.assertTrue(lines["h1"].get("blink"))
        self.assertNotIn("blink", lines["h2"])
        rc, out, r = self.hg("make", "demo", "h1", "--yes", "--json")
        self.assertEqual(rc, 0, r.stdout + r.stderr)
        body = load(os.path.join(self.v, "heygen", "h1.request.json"))
        self.assertEqual(body["engine"], {"type": "avatar_v", "more_blinking": True})
        self.hg("use", "demo", "--blink", "off")
        self.hg("say", "demo", "No blink now.")
        rc, out, _ = self.hg("lines", "demo", "--json")
        self.assertNotIn("blink", [l for l in out["lines"] if l["id"] == "h3"][0])


class ShiftStoryboard(unittest.TestCase):
    def test_shift_known_time_fields_only(self):
        sb = {"duration": 30.0, "tag": {"in": 1.0, "out": 20.0}, "loops": [{"planted": 2.0, "payoff": 25.0}],
              "beats": [{"type": "list", "id": "ls", "in": 9.0, "out": 14.0, "items": [["A", 9.5, "-"], ["B", 12.0]]},
                        {"type": "world", "id": "wd", "in": 15.0, "out": 22.0, "cam": [[15.5, 960, 540, 1.2]],
                         "nodes": [{"id": "n1", "x": 100, "at": 16.0, "lit": 17.0, "dim": [18.0, 0.4]}]},
                        {"type": "clip", "id": "cl", "media_start": 3.0, "in": 23.0, "out": 26.0, "click_at": 24.0}],
              "camera": [["set", 9.0, 1.0], ["creep", 10.0, 12.0, 1.1], ["release", 21.0, 0.5]],
              "layout": {"plate_in": 5.0, "full": [[11.0, 13.0], [24.0, None]], "zooms": [{"at": 12.0, "dur": 0.7, "out": None}]}}
        n, inside = heygen.shift_storyboard(sb, 10.0, 2.0, gone=None)
        self.assertEqual(sb["beats"][0]["in"], 9.0)
        self.assertEqual(sb["beats"][0]["items"], [["A", 9.5, "-"], ["B", 14.0]])
        self.assertEqual(sb["beats"][1]["cam"], [[17.5, 960, 540, 1.2]])
        self.assertEqual(sb["beats"][1]["nodes"][0], {"id": "n1", "x": 100, "at": 18.0, "lit": 19.0, "dim": [20.0, 0.4]})
        self.assertEqual((sb["beats"][2]["media_start"], sb["beats"][2]["click_at"]), (3.0, 26.0))
        self.assertEqual(sb["camera"], [["set", 9.0, 1.0], ["creep", 12.0, 14.0, 1.1], ["release", 23.0, 0.5]])
        self.assertEqual(sb["layout"]["full"], [[13.0, 15.0], [26.0, None]])
        self.assertEqual(sb["layout"]["zooms"][0], {"at": 14.0, "dur": 0.7, "out": None})
        self.assertEqual((sb["tag"]["out"], sb["loops"][0]["payoff"], sb["duration"]), (22.0, 27.0, 32.0))

    def test_times_inside_a_replaced_range_are_reported(self):
        sb = {"beats": [{"type": "line", "id": "gone", "in": 10.5, "out": 11.0}, {"type": "line", "id": "after", "in": 13.0, "out": 14.0}]}
        n, inside = heygen.shift_storyboard(sb, 12.0, -1.0, gone=[10.0, 12.0])
        self.assertEqual(inside, ["gone"])
        self.assertEqual(sb["beats"][1]["in"], 12.0)


@needs_ffmpeg
class ApplyCutInserts(unittest.TestCase):
    def test_avatar_voice_and_replace_splice_on_the_frame_grid(self):
        d = scratch(self)
        os.makedirs(os.path.join(d, "heygen")); os.makedirs(os.path.join(d, "public"))
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
               "-t", "8", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "1", os.path.join(d, "raw.mp4"))
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=640x480:rate=25", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100",
               "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", os.path.join(d, "heygen", "h1.mp4"))
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:sample_rate=44100", "-t", "1.5", os.path.join(d, "heygen", "h2.wav"))
        write(os.path.join(d, "cut-list.json"), {"source_duration": 8.0, "kept": [{"start": 0.5, "end": 3.0}, {"start": 4.0, "end": 7.5}],
              "inserts": [{"id": "h1", "after_src": 4.0, "file": "heygen/h1.mp4", "mode": "avatar", "duration": 2.0},
                          {"id": "h2", "after_src": 6.0, "file": "heygen/h2.wav", "mode": "voice", "duration": 1.5},
                          {"id": "h3", "after_src": 1.0, "file": "heygen/h2.wav", "mode": "voice", "duration": 1.5, "replace_src": [1.0, 2.0]}]})
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "apply-cut.py"), "--input", os.path.join(d, "raw.mp4"),
                            "--cut-list", os.path.join(d, "cut-list.json"), "--out", os.path.join(d, "public", "input-video.mp4")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        cm = load(os.path.join(d, "cut-map.json"))
        self.assertAlmostEqual(cm["flat_duration"], 10.0, places=3)
        self.assertEqual([s.get("insert") for s in cm["segments"]], [None, "h3", None, "h1", None, "h2", None])
        self.assertEqual([s["frames"] for s in cm["segments"]], [15, 45, 30, 60, 60, 45, 45])
        self.assertEqual(cm["input"], "raw.mp4")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "patch-cut.py"), "--cut-list", os.path.join(d, "cut-list.json"),
                            "--drop-flat", "3.5-4.0"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("h1", r.stdout + r.stderr)
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30", "-t", "8", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               os.path.join(d, "screen.mp4"))
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "screen-cut.py"), "--screen", os.path.join(d, "screen.mp4"),
                            "--cut-map", os.path.join(d, "cut-map.json"), "--out", os.path.join(d, "public", "screen.mp4")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("300 frames", r.stdout)
        sm = load(os.path.join(d, "screen-map.json"))
        self.assertEqual(sum(1 for p in sm["pieces"] if p.get("hold")), 3)


if __name__ == "__main__":
    unittest.main()
