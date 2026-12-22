# Retro: the first test run, end to end (Nov 2026)

The first test of the whole setup, concluded 11-24: **two videos made from scratch and one submitted finished video**
(YouTube packaging only), all HubSpot, series HubSpot Is Going Headless. agentcli is the one followed step by step
below: the first work video through the hands-off pipeline on the work Mac (two-file tutorial, camera plus screen
recording, `hubspot` profile), its render handed off to the home Mac. This file lists every step we took, what went
wrong, what it cost and what to change. Each machine adds its own part; times are local (ET).

## The test at a glance

| Video | Kind | Edited | Rendered | YouTube packaging | Music | Where it stands (11-24) |
| --- | --- | --- | --- | --- | --- | --- |
| agents-2: "HubSpot Is Going Headless: Run Your CRM From Claude" (4:26) | from scratch | home Mac, in a Claude thread (before the pipeline) | home Mac | the finished file through the YouTube inbox (`final-agents-2-full-4k`) | none | scheduled, private until 12-01 |
| agentcli: "HubSpot Is Going Headless: Stop Burning Credits on Repeat Agent Tasks" (6:44) | from scratch | work Mac, hands-off pipeline, checkpoints A and B | home Mac, by hand-off | youtube stage beside the render | skipped | scheduled, private until 12-01 |
| whose-permissions: "HubSpot App Permissions: Whose Access Do Apps and Agents Use?" (3:25) | submission (finished video) | n/a | n/a | the YouTube inbox, metadata only | n/a | metadata, thumbnail and Drive done; not uploaded yet |

All three are packaged the same way at the end: a chosen title, a thumbnail in the HubSpot brand (Dennis's headshot
for agentcli and agents-2, the presenter's photo for whose-permissions), captions with fixes, tracked hsdev.fyi links
including the series landing page and Brooke Bond's blog post, cards linking the series videos to each other, and
the files archived in the team Drive (`Video Content/2026/11_November/headless/`). A playlist cover for the series
was made from the intro sting.

What the test proved:
- **Both routes work end to end:** a from-scratch edit (cut, two checkpoints, render, packaging) and a finished video
  through packaging alone. Two videos are scheduled with titles, descriptions, chapters, captions, tracked short
  links and catalog entries.
- **The split between the Macs works:** the work Mac edits under HubSpot's rules, the home Mac renders, with the zip
  carried over Screen Sharing.
- **What cost the most time** was setup on a new Mac and rounds of notes at Checkpoint B (see "What went wrong").

Gaps the test left:
- **No background music on any video.** The music pass was built afterwards (see "Ideas to improve").
- **Thumbnails** were added after these videos were packaged; all three got one afterwards by hand (`yt thumb`), not
  through the youtube stage.
- **agents-2 has two catalog entries.** `agents-2` (from its edit, "drafted, not published") and
  `final-agents-2-full-4k` (from the inbox, scheduled) are the same video, because the inbox named the video after
  its file.

How to add to it: put new steps under your machine's heading in order, and add a row to "Ideas to improve" for anything
worth changing. Tag each idea with where the fix lives (skill script, prompt, pipeline, CLAUDE.md, habit).

## Summary (work Mac)

| Stage | Wall time | Claude runs (cost) | Rounds of notes |
| --- | --- | --- | --- |
| Setup fixes before the cut could run | about 1.5 h on 11-23 | interactive | n/a |
| Cut (Checkpoint A) | first run 14:06-15:15 on 11-23; rerun 20:35-21:15 | cut stage $2.85 (39 min, the rerun) | 2 (PAPER-CUT notes, enhanced audio) plus a false alarm (browser cache) |
| Storyboard (Checkpoint B) | 21:29 on 11-23 to 12:13 on 11-24 | storyboard stage $2.15 (rerun with notes), plus interactive fixes | 3 (10 notes, 4 notes, "drop a second") |
| YouTube metadata | drafted 21:31 on 11-23, redrafted 12:13 on 11-24 | youtube stage $0.39 per draft | links: Bitly, exercise repo, series links |
| Render | handed off 12:13 on 11-24, imported 13:42 | none on this Mac | none (rendered on the home Mac) |
| Packaging after the render (all three videos) | 13:45 to 16:00 on 11-24 | interactive | titles, thumbnails, links, Drive, scheduling, playlist cover |

## Steps on the work Mac

### 1. Ingest and setup (11-23)
1. Recordings dropped into `videos/_inbox/agentcli/` (camera with mic, screen recording). launchd claimed it.
2. The cut stage failed: `camera-check.py` needs ffmpeg `drawtext`, and Homebrew's ffmpeg has none. Fix: `ffmpeg-full`,
   which is keg-only, so `brew unlink ffmpeg; brew link --force ffmpeg-full`. Added to the skill as a gotcha.
3. It failed again: `screen-windows.py` needs numpy, and launchd's python (Homebrew 3.14) isn't the terminal's (pyenv
   3.11.9). Fix: install.sh now picks a python that has numpy, and a `preflight` check in lib.sh/stage.sh names what's
   missing before a stage starts.
4. Git was one behind and one ahead of the home Mac; rebased and pushed.
5. The cut looked hung: `PRIORITY=background` (efficiency cores) made apply-cut about 13x slower (about 45 min against
   4 min per pass). Measured the options, added `PRIORITY=utility` (nearly full speed, other apps first) and
   `yt run NAME STAGE --fast` (rush), and wrote the rush rule into CLAUDE.md. A running stage can't be sped up.

### 2. Checkpoint A: the cut
6. The cut stage (scripts, then an unattended Claude run) wrote PAPER-CUT.md, the review MP4 and REVIEW-A.html.
7. Dennis didn't know how to open the review page (he expected it to open on its own). Answer: the notification, or
   `yt open NAME`.
8. Dennis left notes in PAPER-CUT.md and supplied enhanced audio. The first "enhanced" MP4 was byte-identical to the
   original; the second was a WAV with no extension.
9. Synced the WAV to the camera (sync-tracks.py: +72 ms; the first mux used `adelay`, the wrong direction; fixed with
   `atrim`) and muxed it into `raw/talking-head.mp4`, so every stage and the 4K render use it.
10. Cut rerun ("our faster setup"): 385 s, 120 segments, $2.85.
11. Dennis added `raw/breel/` (the previous video) for a b-roll clip and the intro pattern (talk, sting, back to work).
12. Dennis heard clipped words after 4:00 ("apologize"). We checked all 120 joins (cross-correlation, 0 mismatches) and
    the RMS at each edge. Cause: the browser cached the old `cut-review.mp4` under the same name. Fix: the review page
    adds `?v=mtime` to every video and image (review-page.py). Lost about half an hour and some confidence.
13. edge-audit's default threshold (300 RMS) was too high for the enhanced audio (floor about 7). At about 40 it found one
    edge through sound (5:52); Dennis said it was fine.
14. Approved A ("the edge is fine / approve agentcli"), grade blacks.

### 3. Checkpoint B: storyboard
15. Storyboard stage: 1080p flat cut, storyboard, compose, checks, preview, render.json with bookends (sting at 26.72).
16. The sting title "Agent CLI" overflowed the template, so the run picked "The CLI". Fix: the sting template now fits
    its title (300 px down to 120 px).
17. The preview had no sting or end card, so Dennis couldn't see where the sting landed. Fix: the storyboard prompt
    now splices both into the preview in published order.
18. Dennis didn't know where B notes go. Answer: a "Dennis feedback" section at the end of CHECKPOINT-B.md (the stage
    rewrites that file, so it gets backed up to `work/` before a rerun).
19. Round 1, 10 notes: b-roll with your face plus the clip, sting point, two overlays white on white, zoom in at 1:34,
    zoom out at 4:11, a missing "open up Claude" line (a cut change at B), a zoom out/in at 4:22, remove an untrue
    overlay, sting title sizing. Cut changes done by hand, the rest by a storyboard rerun ($2.15).
20. Round 2, 4 notes, done interactively: two of you on screen didn't work (clip full screen, screen only); the deals
    never showed at 4:14 (in the recording they're on screen for 0.45 s before the page reloads; fixed with a screen
    ramp: loading at 3x, the table held in slow motion); cut "you never have to run an agent again" from the speech.
21. Round 3: "drop a second" from the deals hold. Took a segment split (the face is hidden there) plus new ramps.
22. Each round re-ran apply-cut, screen-cut, transcription, compose, the checks and a 15 min draft preview render.
23. Approved B; render handoff zip packed on the Desktop; YouTube stage redrafted for the new cut.

### 4. YouTube metadata
24. The youtube stage drafted titles, description, chapters, cards, end screen, tags, pinned comment and captions
    (about $0.39 each).
25. Checked every link for 404s (all 200, titles read for soft 404s).
26. Dennis added the Bitly helper on the home Mac; ran it on all three drafts (agentcli plus two inbox videos). Inbox
    videos without "HubSpot" in notes.txt need `--hubspot` each time.
27. Added the builder-exercises repo (the exercise the videos say is "linked below") to the library and both videos.
28. Added the series links (landing page `developers.hubspot.com/ai-tools/mcp`, Brooke Bond's blog post) as standard
    for HubSpot Is Going Headless (`series_links` in the profile). The blog post 404s until it's published; it was
    first held back, then put in when Dennis said it goes live before the videos, with a "check it" note per video.

### 5. After the render: finishing and archiving (11-24)
29. `yt import` from the Desktop: 403.8 s against 403.6 s expected, delivered and marked done. The YouTube draft was
    already on the final cut's clock.
30. Captions: "Ikebod" is Ichabod (the account name); "assembly" is "symlink", found from the screen (the skills
    installer's "Symlink (Recommended)").
31. Thumbnail for agentcli: frames from the video could not be cut out on this Mac (`onnxruntime-node` installs from
    the public npm registry; the company registry blocks it, and Claude was not allowed to bypass it). Dennis gave a
    transparent headshot (a 701 px one first, then a 2191 px one). The template cropped wide cutouts at the left
    shoulder; fixed in the template (natural width, a soft left fade). Dennis then wrote his own headline ("Rinse
    and Repeat | With Agent CLI") and re-rendered it himself without a Claude call.
32. Bitly links came out on bit.ly, not HubSpot's branded domain. The profile now uses `hsdev.fyi`, and `yt shorten`
    remakes a stored link on another domain; 24 links remade, every one checked to redirect to its tracked page.
33. Description opening for agentcli rewritten with a hook (three options offered, one picked).
34. `yt drive NAME`: copies the video, thumbnails, captions and YOUTUBE.md to the team Drive by year, month and series
    (Drive for desktop, reusing the month folder names that are there). `--no-video` added when the published file was
    already in Drive under another name and size (agents-2: 974 MB there against 591 MB here).
35. `yt published --scheduled`: both videos are uploaded private and scheduled for 12-01; the catalog says
    "scheduled" with the date instead of "published" on upload day. Their cards and end screens now link each other.
36. agents-2 and whose-permissions packaged the same way: links checked and added (the Claude install page, and docs
    for user-level access, service keys and scopes, now in LINKS.md), caption fixes (Dennis's name, "its own"), cards
    to the other series videos, thumbnails (three options each, one picked), chosen titles.
37. A caption fix didn't apply because the phrase was split across two caption cues ("its" / "up."); fixed with a
    phrase inside one cue, and noted as an idea below.
38. Playlist cover for HubSpot Is Going Headless from the intro sting (no headshot): "HubSpot Developers" over
    "HubSpot is Going Headless" in two lines, the sprocket beside it.

## Steps on the home Mac

Most of the home Mac's part was building the setup the work Mac ran on (11-22 to 11-24), in one long Claude thread
attached to the home Mac's Video folder. The agentcli render itself is the last block.

### Summary (home Mac)

| Piece | When | Notes |
| --- | --- | --- |
| Connectors, work/home split, the repo | 11-22 | Minimum connectors: none required; Tella and Epidemic Sound only where allowed |
| Known-good tag, render on the home Mac | 11-22 | Built for SSH and a mounted share first; both blocked by HubSpot, so a hand-off by hand |
| Quieter checkpoints | 11-22 | 1080p checkpoints, `PRIORITY` for the cut and storyboard stages |
| Home Mac install, music, `yt status` progress | 11-23 | Install "hang" was the drawtext preflight; music moved to the home Mac |
| YouTube metadata, inbox, catalog, Bitly | 11-23 to 11-24 | Bitly limited to HubSpot content after the build |
| agentcli 4K render | 11-24, 12:24 onwards | Hand-off zip 2.5 GB; 4K flat cut 15 min; render at 65% by 13:10 |
| Thumbnails, headshots | 11-24 | Added after the render had started; first real run still to come |

### 1. Connectors and the split between Macs (11-22)
1. Minimum for the skill: no connectors at all. Tella and Epidemic Sound help where they're allowed (home Mac only);
   on the work Mac screen recordings come in as plain files and sound effects come from `shared/sfx`.
2. Setup steps and the context for a work-account Claude project, then a repo for the application only (`videos/`
   ignored, no footage, tests or project files). The DAD profile lives in the same repo.
3. Turned the home Mac's existing folder into a clone (`git init`, `reset origin/main`) instead of re-cloning.
4. Synced three fixes from the work Mac (rebase, merged by hand in `yt` and CLAUDE.md).

### 2. Rendering work videos on the home Mac (11-22)
5. Goal: AI work on the work Mac, 4K compute on the home Mac. Built `remote-render.py` with two automatic routes (a
   mounted SMB share, or tar over SSH), `--check`, and a render-host agent with a heartbeat. When the home Mac isn't
   reachable the render asks (Check again / Render here / Later), never falls back silently, per Dennis.
6. Tagged the previous setup as `before-remote-render` (dfbf480) so either Mac can go back. The tag push was refused
   from Claude's environment; Dennis pushed it.
7. Connecting failed: the address first tried, 10.5.0.2, was a virtual adapter; the home Mac's LAN address is
   192.168.86.48. Port 22 answered, then HubSpot's endpoint software showed "SSH Access Denied". SMB was blocked too.
8. Asked about GitHub as a transport for footage: declined (company footage on a personal GitHub account). Screen
   Sharing file transfer works, so the route became a hand-off by hand: `yt` packs `~/Desktop/<name>-render.zip`, it
   is dragged into the home Mac's `videos/_render-inbox/`, the render-host agent waits for the copy to finish and
   renders, the video is dragged back and `yt import` checks and delivers it. Documented in the README runbook.

### 3. Quieter checkpoints (11-22)
9. The work Mac's fans ran hard during the checkpoints. Changes: checkpoints work on a 1080p flat cut
    (`--vf scale=-2:1080`); only `render-mac.sh` builds 4K, with the grade and face source in `render.json`
    (`face_raw`, `grade`); stages run under `taskpolicy` by `PRIORITY`. Dennis was mid-Checkpoint B, so the new bundle
    waited until B finished. (The work Mac's part covers how `background` turned out to be too slow.)

### 4. Home Mac install, music, progress (11-23)
10. `install.sh --serve-renders` on the home Mac "hung". It was the ffmpeg preflight failing because Homebrew's ffmpeg
    has no drawtext: `brew install ffmpeg-full && brew unlink ffmpeg && brew link --force ffmpeg-full`.
11. Epidemic Sound isn't allowed on the work Mac's Claude connectors, so music goes on at the home Mac, on the
    rendered video in `_render-inbox/<name>/out/`, before it goes back ("add music to <name> in the render inbox").
12. `yt status` got a progress column: renders from the log (steps weighted by earlier renders, HyperFrames' frame
    count inside the render step), cut and storyboard as elapsed against this Mac's median for that stage.

### 5. YouTube metadata (11-23 to 11-24)
13. A `youtube` stage beside the render: maps the flat cut's clock onto the published video (sting, end card), writes
    captions, has a headless Claude draft `metadata.json` (search-first and AI-search-first rules), and builds
    YOUTUBE.md (titles, description with tracked CTAs, chapters, cards, end screen, tags, pinned comment) with
    YouTube's limits checked. Links only from the profile's `LINKS.md` or pages opened and verified.
14. `catalog/VIDEOS.md`: one entry per video, written by the build and `yt published`; later videos use it for cards.
15. Bugs found in testing: a caption cue straddled the sting (split and clamped), an operator-precedence bug in the
    catalog's "Related" line, stacked notes in the progress column.
16. `videos/_youtube-inbox/` for finished videos that only need metadata (transcribed on the published clock).
17. Bitly: first a manual format (`links.tsv`), then the API (`yt shorten`, token in the Keychain as
    `bitly-hubspot`). After it was built Dennis said the account is HubSpot's and for HubSpot content only, so it was
    reworked: the account belongs to the `hubspot` profile, is used only when a video is explicitly HubSpot (its
    storyboard, or the inbox `notes.txt`), and `--hubspot` confirms an assumed one. Skips are written down.
18. The stage was tested against a stand-in Bitly server; the real account was first used on the three drafts (the work Mac's part, step 26).

### 6. The agentcli render (11-24)
19. The work Mac packed the zip at 12:13 (51 files, 2.49 GB). Dragged over Screen Sharing; the render host unpacked it
    at 12:24, so about 11 minutes to copy.
20. 4K flat cut: 900 s (385.6 s of video from a 627 s camera file, 123 segments, BT.709, grade blacks). Compose and
    `hyperframes check` in 17 s (17 lint warnings, one a GSAP target that doesn't exist, `#tag-glass .pip.done`).
21. Render started 12:40 (1 worker, 45M): 11,569 frames, 65% at 13:10, about 4.7 frames a second, so done around
    13:25 before the bookends and checks.
22. Still to do: bookends and checks finish, drag back, `yt import` on the work Mac, upload with the
    YouTube metadata and thumbnail, `yt published`, `yt clean-renders` on the home Mac.

Background music was skipped for agentcli: it's part of the home Mac's job, but the hand-off went straight to the
render and the music step (step 11) only runs when asked, after it. Now built in: a notification at the start of each
render on the home Mac to pick the music, five 30 s samples synced to the sting, and the render waits for the pick at
its end, so it can't be skipped by accident (a separate pass before the render would hold the 45 min render for a
person; this way the picking happens during it).

### 7. Thumbnails (11-24, during the render)
23. Thumbnails were missed in the YouTube packaging and added now: a one-frame template per profile in its brand,
    `scripts/thumbnail.py` (candidate frames for the draft, the 4K camera frame with the grade, a cutout with
    `hyperframes remove-background`, photo fallback), `yt thumb`. A HyperFrames snapshot at twice the density gives
    3840x2160 in about 6 s; rendering it as a video took 5 min.
24. Dennis can use a headshot instead of a frame. Headshots stay local (`shared/img/headshots/`, git-ignored, and the
    video's own folder for a guest) and change per person, so the default stays a frame from the video.
25. Tested on a stand-in made from an agents-2 still, not on real 4K camera footage; the first real run is agentcli.

### How the home Mac thread was tested
- The Claude environment that edits the repo can't reach the Macs' tools directly: its link to the home Mac's folder
  runs in a VM where background jobs die, ffmpeg is 4.4 (no `-fps_mode`), and installing packages was denied. Tests
  ran on short stand-in clips in the foreground, with shims. Nothing there exercised launchd, Screen Sharing, the
  Keychain or Apple-silicon timings; those were first tried for real by Dennis.

## Costs

How each Mac pays for AI:
- **Work Mac: usage-based.** Every Claude run there is billed by the token, so its rows below are real dollars.
- **Home Mac: Dennis's subscription.** Its Claude thread counts against the plan's usage limits, not a bill; its
  figure is shown at list prices only to compare the size of the work.

List prices (Claude Opus 5.5, per million tokens): $4 input, $5 cache writes, $0.20 cache reads, $20 output.

### AI on the work Mac (billed)

Every Claude session on the work Mac since 11-22, from Claude Code's session logs (`~/.claude/projects/`). The
unattended stages run on **Sonnet 5.5**; the interactive thread for this video ran on **Opus 5.5**. "Reported" is
Claude Code's own figure (the stage's `pipeline/claude-*.json`, which only keeps a stage's latest run). "Estimate" is
the run's tokens, scaled by the ratio between reported cost and list-price tokens on the same stage's reported run
(0.56 to 0.70), or, for the Opus thread, at the list prices above. Check the estimates against the billing console.

| Run | When (ET) | Model | Requests | Cost | How known |
| --- | --- | --- | --- | --- | --- |
| agentcli cut stage, first run | 11-23 15:14 | Sonnet 5.5 | 59 | about $1.50 | estimate |
| agentcli cut stage, rerun (enhanced audio, notes) | 11-23 20:39 | Sonnet 5.5 | 78 | $2.85 | reported |
| agentcli storyboard stage, first run | 11-23 21:28 | Sonnet 5.5 | 57 | about $1.95 | estimate |
| agentcli storyboard stage, rerun (10 B notes) | 11-24 08:45 | Sonnet 5.5 | 69 | $2.15 | reported |
| agentcli youtube stage, first draft | 11-23 21:31 | Sonnet 5.5 | 4 | about $0.35 | estimate |
| agentcli youtube stage, redraft after B | 11-24 12:13 | Sonnet 5.5 | 7 | $0.39 | reported |
| agents-2 youtube-only stage | 11-24 10:51 | Sonnet 5.5 | 6 | $0.33 | reported |
| whose-permissions youtube-only stage | 11-24 10:54 | Sonnet 5.5 | 5 | $0.33 | reported |
| **Unattended stages, this test** | | | | **about $9.85** | |
| This interactive thread: setup fixes, both checkpoints' notes, rounds 2 and 3 at B, import, captions, thumbnails, Bitly domain, links, Drive, scheduling, all three videos' packaging, playlist cover, this recap | 11-23 14:29 to 11-24 16:00 | Opus 5.5 | 380 | about $26.30 | estimate (list prices) |
| Three small interactive threads (npm registry, repo contents, a git sync) | 11-22 to 11-24 | Sonnet 5.5 | 73 | about $2.20 | estimate |
| An earlier pipeline trial on `videos/agents` (cut and storyboard stages, 11-22) | 11-22 17:39 to 20:12 | Sonnet 5.5 | 104 | about $3.50 | estimate |
| **Work Mac total since 11-22** | | | | **about $42** | |

What that says:
- **The interactive thread is two thirds of the bill.** It did the setup fixes, rounds 2 and 3 of B notes (each one a
  full rebuild the stages could have run) and all of the packaging. Unattended stages for one edited video cost about
  $9 with two runs of each; once setup is settled, about $5.
- **Packaging after the render** (titles, thumbnails, links, Drive, three videos) was a large share of the
  thread's 380 requests. Most of it is now scripted (`yt thumb`, `yt shorten`, `yt drive`, `yt published --scheduled`)
  and can be run by hand without Claude.

### AI on the home Mac (subscription)

| What | Measured | Cost |
| --- | --- | --- |
| The home Mac's Claude thread: setup, hand-off, YouTube metadata, Bitly, thumbnails, music pass, its retro part | 145 requests since the thread was last summarised: 310 input, 310,742 cache-write, 43.5 M cache-read and 115,466 output tokens | not billed; $12.56 at list prices |
| The same thread before its last summary (most of 11-22 and 11-23) | not on record | more than the figure above |

### Not measured

| What | Why it's missing |
| --- | --- |
| The agents-2 edit itself (home Mac, before the pipeline) | done in a home Mac thread before any of this was recorded |

Most of the home Mac thread's usage is the context it re-reads on every request (instructions, tools, files: about
60%) rather than the replies; long threads use more per step. That matters for the work Mac, where it's billed: start
a fresh thread for each video's notes rather than carrying one long thread from video to video.

### Per HubSpot video from now on (estimate, billed on the work Mac)

| Step | Where | Cost |
| --- | --- | --- |
| Cut stage | work Mac, billed | about $3 |
| Storyboard stage | work Mac, billed | about $2 |
| YouTube draft (titles, description, thumbnails' words) | work Mac, billed | about $0.40 |
| Rounds of notes at A and B, in a thread | work Mac, billed | varies with the notes; agentcli's thread (setup, notes and packaging together) was about $26 |
| Music pass (five candidates, samples, the pick) | home Mac, subscription | not billed |
| **Billed, before notes** | | **about $5.40** |

Devs:After Dark is edited on the home Mac, so all of its AI runs on the subscription.

### Services and other costs

| What | Cost | Notes |
| --- | --- | --- |
| Claude | home Mac: Dennis's subscription; work Mac: HubSpot's usage-based account | The work Mac rows above are what HubSpot is billed |
| Epidemic Sound | the existing subscription | Check that the plan covers videos on HubSpot's channel |
| Bitly | HubSpot's account | A paid plan (the branded domain hsdev.fyi). This test made about 55 links: 31 in use (9 to 11 per video, one per link and placement), the rest superseded (24 bit.ly links before the domain fix). Keep an eye on the plan's monthly cap |
| GitHub | free (private repos are free) | The repo is still public: make it private |
| HyperFrames, FFmpeg, Parakeet, background removal | free, run locally | The background-removal runtime downloads once per Mac |
| Machine time on the home Mac | electricity only | agentcli: about 11 min to copy the zip, 15 min for the 4K cut, about 45 min to render |
| Dennis's time lost to problems | at least 3.5 h | Setup failures 1.5 h, one hung cut pass 45 min, the cache false alarm 30 min, enhanced audio 20 min, three B preview renders at 15 min each; the home Mac's debugging rounds not measured |

## What went wrong, and why

| What | Cost | Root cause |
| --- | --- | --- |
| Stage failures before the first cut (drawtext, numpy) | about 1.5 h | The work Mac's toolchain wasn't checked before the first video; launchd uses a different python and ffmpeg than the terminal |
| Cut looked hung | about 45 min per pass | `PRIORITY=background` puts ffmpeg on efficiency cores |
| "Clipped words" false alarm | about 30 min | Review videos reuse the same file name; the browser served the cached one |
| Enhanced audio needed three tries | about 20 min | No format check on what was dropped in (identical file, missing extension) |
| Sting title fallback "The CLI" | one round trip | Template sized for one word |
| Couldn't judge the sting in the preview | one round trip | The preview left out the bookends |
| B notes needed a cut change | manual work outside the stage | The storyboard stage can't change the cut; the notes had to be split between cut and storyboard by hand |
| The deals shot needed three rounds | three 15 min preview renders | The recording only shows the result for 0.45 s; nothing flags "the thing he's pointing at is barely on screen" |
| Two faces in the hook | one round | The note said "talking head and a screenshare"; read literally |
| Each small B change costs a full 15 min preview | about 15 min per round | The preview always renders the whole video |
| Remote render built for SSH and SMB first | a day's design and test work (11-22), not measured | HubSpot's network policy wasn't checked before designing the transport |
| First connection attempt at the wrong address | a few rounds of ping and nc, not measured | 10.5.0.2 is a virtual adapter; the Mac's LAN address wasn't looked up first |
| Home Mac install looked hung | a debugging round (ps, bash -x), not measured | The preflight's failure (no drawtext) didn't reach the screen clearly |
| Bitly built for one account, then reworked | one rework | Whose account it was, and for which content, wasn't asked before building |
| Thumbnail missing from the YouTube package | added late, after the render had started | No checklist of everything a YouTube upload needs |
| Hand-off zip 2.49 GB, not the 1.3 GB the README says | about 11 min to copy | The bundle carries the whole 627 s camera file; only 386 s of it is used |
| 4K flat cut on the home Mac: 15 min before the render starts | 15 min per render | Every hand-off rebuilds the graded 4K cut from the raw camera file |
| New features tested on stand-ins only | risk, not time yet | No small real sample (a short 4K talking-head clip) kept for end-to-end tests |
| No background music on agentcli | skipped this time | Music is a separate step after the render, started only by asking; the hand-off renders as soon as the zip lands, so nothing prompted it |
| Repo name differs from the docs | not yet | The remote is `ai-video-productoin`; the README says `ai-video-production` |
| Bitly links on bit.ly instead of hsdev.fyi | 24 links remade | The profile's domain was left at the default; nobody checked a link against the account's branded domain |
| Frame cutouts don't work on the work Mac | the photo fallback, then Dennis supplied a headshot | `remove-background` installs `onnxruntime-node` from npm, and the company registry blocks it |
| Headshot cropped at the shoulder | one re-render | The thumbnail template capped a cutout's width and cropped from the centre |
| A guest video got Dennis's headshot | one re-render | The draft defaulted to his headshot; nobody asked whose video it was |
| A caption fix didn't apply | caught by checking | Fixes match one cue at a time; the phrase was split across two |
| A blog link that 404s | a round of back and forth | The rules leave out any link that doesn't resolve, and nothing records "scheduled, will be live" |
| agents-2's video in Drive differs from the one here | a question to Dennis | The published file and the inbox copy are different encodes with different names |

## Ideas to improve

| Idea | Where the fix lives | Status |
| --- | --- | --- |
| Run `install.sh` preflight on any new Mac before the first video | habit, README | done (preflight added) |
| Default the work Mac to `PRIORITY=utility` | config | done |
| Cache-busting on review pages | review-page.py | done |
| Bookends in the preview | prompts/checkpoint-b.md | done |
| Sting title fits any length | profiles/hubspot/intro | done |
| Check dropped-in media (identical to the original? a real audio/video file?) before using it | pipeline | idea |
| A "result on screen" check: when he says "there we go" or shows a result, measure how long it's visible and hold it if short | storyboard skill (screen ramps/holds) | idea |
| Let the storyboard stage apply small cut changes from B notes (restore a line, cut a line), so a rerun handles them | prompts/checkpoint-b.md, scripts | idea |
| Partial preview: render only the changed windows (window-patch.py) for small B rounds, the full preview only at the end | storyboard skill | idea |
| A `yt notes NAME` that backs up CHECKPOINT-B.md / PAPER-CUT.md and starts the rerun, so notes are never overwritten | pipeline/yt | idea |
| edge-audit threshold scaled to the audio's noise floor | edge-audit.py | idea |
| Mark inbox videos as HubSpot content once (notes.txt) so Bitly doesn't need `--hubspot` each time | habit or youtube-inbox.sh | idea |
| A freeze-frame piece for screen-cut (the slow-motion hold works, but the pointer can drift) | screen-cut.py | idea |
| Check company network and data rules before designing anything that moves files between Macs | habit | lesson |
| Ask whose account and what content before wiring any third-party API (Bitly) | habit | lesson |
| A YouTube upload checklist in YOUTUBE.md (video, captions, thumbnail, title, description, chapters, cards, end screen, playlist) that shows what's ready | youtube-meta.py | idea |
| Trim the camera file in the bundle to the kept segments plus a second of handles (cut-map re-timed): about 40% smaller, faster to copy | remote-render.py | idea |
| Show on the work Mac how far the home render is: the home Mac writes `status.json` into `out/`, visible over Screen Sharing; or `yt status` on the home Mac lists `_render-inbox` jobs (it does; say so in the runbook) | README, render-host-job.sh | idea |
| Preflight prints a clear one-line reason and the fix before `install.sh` exits | install.sh, lib.sh | idea |
| Keep a short real 4K sample (20 s talking head, git-ignored, on each Mac) and a `yt selftest` that runs cut, thumbnail and metadata on it | pipeline, tests | idea |
| Background music pass on the home Mac, picked while the render runs: five Epidemic candidates, each edited so its drop lands on the sting's hit, compared as 30 s samples under the video; the render waits for the pick at its end and mixes it in (Dennis's spec, 11-24) | music.py, prompts/music.md, render-mac.sh (music step), render-host-job.sh, stage.sh, yt music | done (built and tested on stand-in tracks; first real run next video) |
| First real thumbnail run on agentcli (frame and headshot), then adjust the templates | thumbnail templates | done (headshots on all three; wide cutouts fixed in the template) |
| Bitly on the branded domain, and remake links made on another domain | profiles/hubspot/youtube.json, youtube-meta.py | done |
| Archive finished videos to the team Drive by year, month and series | pipeline/drive.py, `yt drive` | done |
| Record scheduled uploads honestly in the catalog | `yt published --scheduled` | done |
| Ask whose face goes on the thumbnail (Dennis, a guest, the presenter) before drafting, and keep guests' photos in the video's folder | prompts/youtube.md | idea |
| Frame cutouts on the work Mac: install `onnxruntime-node` once by hand from the public registry (Dennis), or keep a cut-out headshot per presenter | habit, README | idea |
| A playlist cover command (the sting as a still, any title, no face) instead of a hand-staged page | thumbnail.py or bookends.py | idea |
| Keep only the chosen title and thumbnail once Dennis picks (he deletes the rest by hand today) | youtube-meta.py | idea |
| Finish small B rounds in the storyboard stage instead of the interactive thread: it is the costliest part of the bill | pipeline, habit | idea |
| Fix the repo name: rename the GitHub repo to `ai-video-production` (GitHub redirects the old URL), or correct the docs | GitHub, README | next |
| Make the repo private (it's public, with HubSpot fonts in it) | GitHub settings | next |
| A finished file for a video that already exists (agents-2's own render through the YouTube inbox) goes onto that video, not a new one: match by `notes.txt` ("video: agents-2") or a known render name (`<name>-full-4k`), and merge the two agents-2 catalog entries now | youtube-inbox.sh, catalog | next |
| Record every Claude run's cost per video (interactive threads too: paste `/cost` into the retro, or a `yt cost NAME` that totals the stage JSONs) | pipeline/yt, habit | idea |
| Lint: drop the GSAP warning for `#tag-glass .pip.done` in the composition | compose / formats | idea |
| Caption fixes only match inside one cue: "its up" split across two cues never changed; apply fixes to the word list before cues are cut | youtube-meta.py captions() | idea |
| Version history for edits: every change to a video's scenes (storyboard.json, scenes-cut.json, cut-list.json, SCRIPT.md) kept as a dated version, with who or what made it (Dennis, a studio run, a note); a history panel per scene showing earlier versions side by side (text and a still), and one click to revert a scene or the whole video. Today's backups and Undo cover only the last studio run (Dennis, 12-21) | studio core.py, server.py, web/app.js; compose.py | next |
| Clean up and simplify the studio UI overall: fewer panels and buttons per step, one clear next action, consistent layout across phases, less text on screen (Dennis, 12-21) | studio web/app.js, app.css, phases.json | next |
