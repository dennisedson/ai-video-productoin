# ai-video-production

Dennis's YouTube editing setup: the youtube-edit skill (WeAreNoCode's, customised) with its hands-off pipeline, the
`hubspot` and `devs-after-dark` profiles, and the shared sound effects and images. It runs locally in Claude Code on a
Mac and renders 4K with HyperFrames.

The repo is the Claude Code project folder. Clone it, open Claude Code on it, and the skill and `CLAUDE.md` load.
`videos/` is ignored, so footage, edits and renders never leave the machine that made them.

| Path | What it is |
|---|---|
| `.claude/skills/youtube-edit/` | the skill: `SKILL.md`, `scripts/`, `pipeline/`, `profiles/`, `formats/`, `assets/` |
| `CLAUDE.md` | how Claude Code handles approvals and notes, and what differs between the two Macs |
| `shared/` | the `--shared` folder every edit uses: `sfx/`, `img/`, `DAD-Audio/` |
| `WeAreNoCode-YouTube-Editor/` | the style guide (with the "Yours" column), setup notes and licences |
| `videos/` | one folder per video (`videos/<name>/raw/`) and the pipeline inbox `videos/_inbox/`; not in git |

Connectors are optional. Tella and Epidemic Sound help when they're there; without them you record the screen with
anything and use `shared/sfx` and music you're licensed to use.

## The studio

Every video is a project from the idea to the results, followed on one page at `http://127.0.0.1:4040`.

```sh
yt new agents-3            # a new video (asks for the name and where the idea comes from when you leave them out)
yt app                     # open the studio (install.sh keeps it running with launchd)
yt start agents-3          # recordings are in raw/: start the cut (the studio's "Start the cut")
```

- **Board:** every video by phase (ideation, script and direction, recording, cut, storyboard, render and music,
  packaging, publish, results) and what it waits on.
- **A video's page:** one step at a time. Each step has its instructions and, right under them, what it needs: its
  documents in an editor with a preview, its requests to Claude, its buttons, and a free-form request. The bar at the
  bottom shows the stages and the steps of the stage you're in; Next marks the step done and moves on, on an
  approve step it approves, and on Start the cut it starts the cut (or says what's left). The video's stage follows
  the work: approving the brief or the script, the cut starting, approving A or B, the render coming back; between
  Packaging, Publish and Results, where nothing else marks the move, Next takes the video along. Looking at a later
  stage says what moves the video there. Open questions show at the top of every step; once you've answered all of a finished
  run's questions, the answers go to a new Claude run that acts on them (otherwise "Send them to Claude now"). The chat
  with Claude for that video only, its runs and the answered questions open in a drawer from the bar. Each step's
  tools are listed in `phases.json`.
- **Claude first:** arriving at a step with Next (or by approving the stage before) starts Claude's first pass on it,
  in your voice (`profiles/<profile>/VOICE.md`): the research, the brief, one video or several, a check before you
  approve, the script draft, a voice pass, the direction, the teleprompter, the link check, the metrics, the voice-file
  lesson. It runs once per step and never over a document you've changed since a studio run wrote it (the step says
  so and offers "Let Claude go first"); what it touches is backed up, and "Undo it" puts it back. Where it came from,
  recording, the approvals and the upload stay yours; the cut, storyboard, render and YouTube package were already
  Claude first.
- **Recording, scene by scene:** "Plan the scenes" has one card per read and demo beat in the script: who says it
  (you, your avatar or your voice), and the screens or clips for it, each with a note on what you want from it; or
  one full demo video that Claude matches to the scenes. "Check the footage" shows frames from the footage with the
  words under them, to approve. Choosing your avatar, your voice or files moves the video to that route; recording
  yourself keeps the camera-and-screen steps. "Make the scenes and watch them" quotes each avatar or voice scene with
  HeyGen (free), makes them only on your yes to the total or to one scene, and puts a rough preview together. "Start
  the cut" then builds the cut from the board in the background (`scenes_cut.py` and a Claude run that plans each
  beat, Checkpoint A) in the headless tutorial look: your twin full frame for the reads, its card beside the screen for
  asides, the screen full frame while demoing.
- **Reviews (Checkpoint A, Checkpoint B, packaging):** the review is the step itself: just type while you watch and
  the note pins that moment (the frame is kept; Enter saves it and plays on), drag on the frame to box what you mean,
  drag a still onto a note; "Send notes" hands them to Claude. Approving is the next step, with the camera grade
  picked there; the title and thumbnail picks are buttons.

- **Series:** a video can be in several series or playlists ("Series…" on its page). Each series has a page with the
  videos in order, their phases and lengths, the playlist link, description and cover.
- **Length:** under 6 minutes is the target, 10 the limit. Scripts and cuts show their length; when an idea is too
  big, Claude proposes a split ("Make this a series?"), and accepting it creates the other videos.
- **Cost:** each video's page and board card show what it has spent: the HeyGen credits charged for every clip made
  (scenes and tests, a dropped clip still counts) and Claude's estimate for every run (the studio's requests and chats,
  the pipeline's cut, storyboard and YouTube stages, as Claude Code reports them). The pill at the top opens the
  breakdown; Results › Close the video records the real numbers at the end (HeyGen's price per credit, the real Claude
  cost when you have it). `yt cost agents-3` prints the same. Chats in a Claude thread outside the studio aren't
  counted.

Code: `.claude/skills/youtube-edit/pipeline/studio/` (Python standard library and plain HTML/JS; no npm). Tests:
`cd .claude/skills/youtube-edit/pipeline/studio/tests && python3 -m unittest discover`. Design:
`docs/superpowers/specs/2026-11-24-video-studio-design.md`. Load or reload the agent on its own with
`bash .claude/skills/youtube-edit/pipeline/studio/install-agent.sh`.

---

## Set up a new Mac (the work Mac)

### 0. Check with IT first
Find out whether you're allowed to:
- clone a private repo from your personal GitHub account
- install Homebrew, and packages from npm and pip
- download the Parakeet speech-to-text model (`npx hyperframes models install parakeet`)
- run Google Chrome (HyperFrames renders through it, in the background)
- use Claude Code on this machine, and with which account (probably HubSpot's, not your personal one)
- add a LaunchAgent (only for the hands-off pipeline in step 8; everything else works without it)

### 1. Clone the repo

    git clone https://github.com/dennisedson/ai-video-production.git ~/Video

Any folder works; the rest of this guide calls it the Video folder. If git asks for a password, sign in with
`gh auth login` or a personal access token.

### 2. Open Claude Code on the folder
- Claude desktop app → New → **Claude Code**
- **Local**, not cloud, so footage and renders stay on the machine
- Folder: the Video folder
- Permissions: **Auto** if your work setup allows it, otherwise **Ask**
- Model: the latest Opus for setup

### 3. Turn on the browser and install Chrome
Settings → Claude Code → turn on the browser setting. Install Google Chrome if it isn't there.

### 4. Install the dependencies and run the tests
Paste this into Claude Code:

> The youtube-edit skill is already installed in .claude/skills/youtube-edit. Run its setup check: verify Node 22+,
> HyperFrames (npx hyperframes --version and npx hyperframes doctor), FFmpeg/ffprobe, Python 3 with numpy, auto-editor,
> Parakeet (npx hyperframes models install parakeet) and Chrome. Install whatever is missing with Homebrew and pip, and
> ask me before anything that needs admin rights. Also download the local GSAP copy and the HyperFrames media skill
> (npx hyperframes skills update media-use). The sound effects are already in shared/sfx; don't copy them again. Then
> run the tests from the scripts folder: cd .claude/skills/youtube-edit/scripts && python3 -m unittest tests

- If Homebrew's Python refuses `pip install numpy`, use `brew install numpy`.
- `hyperframes doctor` may flag Kokoro TTS, MusicGen and Docker. The skill uses none of them; ignore those.
- You're done when the tests end with **OK**.

### 5. Start a new thread
Skills load when a thread starts. Open a new Claude Code thread on the Video folder and ask "what skills do you
have?" `youtube-edit` should be in the list.

### 6. Smoke test with a 30–60 s hook
- Record a talking-head hook (4K, 30 fps, nothing baked in). Fluffed a line? Pause about 2 s and restart the sentence.
- Put it in `videos/test-hook/raw/`
- Prompt: "Use the HubSpot profile. Please use my YouTube editing skill to edit this hook: videos/test-hook/raw/<file>"
- **Checkpoint A:** `PAPER-CUT.md` (what gets cut) and the camera grade sheet. The home camera wants `blacks`; with a
  different camera or room, look at the sheet before choosing.
- **Checkpoint B:** `storyboard.json` and `snaps/sheet.png` (the planned overlays). Claude also writes `render.json`.

### 7. Render
In Terminal, from the Video folder:

    bash .claude/skills/youtube-edit/scripts/render-mac.sh videos/test-hook

One command, no AI in the loop. It builds the graded 4K cut, renders, levels to -14 LUFS, checks the result, adds the
intro sting and end card when `render.json` has `bookends`, and copies the file to `~/Movies/YouTube Renders/<name>/`.
On a failure it prints the step to resume from (`--from STEP`); `--dry-run` shows the commands.

### 8. Optional: the hands-off pipeline
Needs the `claude` command line signed in once and permission to add a LaunchAgent. From the Video folder:

    bash .claude/skills/youtube-edit/pipeline/install.sh

Then drop recordings into `videos/_inbox/<name>/` (camera file, screen file for a tutorial, optional `notes.txt` such
as "HubSpot profile"). A notification comes at each checkpoint; approve or send notes in a Claude Code thread
("approve <name>, grade blacks"). `yt status` (every video with its progress; `yt watch` keeps it on screen), `yt log <name>`,
`yt run <name> cut|storyboard|render`.
`--budget N` caps each Claude stage (default $20); `uninstall.sh` removes it. `install.sh` writes
`pipeline/config.sh` for that machine; it isn't in git.

If IT blocks LaunchAgents, skip this step: run the same stages by hand in a Claude Code thread and render with step 7.

---

## Render work videos on the home Mac

The home Mac renders much faster, so the work Mac does the edit (the cut, the storyboard, both checkpoints) and the
home Mac does the 4K render. Nothing AI runs on the home Mac for this, so the personal Claude account isn't involved.
Only what the render needs goes over (about 1.3 GB for a tutorial; the 4K flat cut is built on the home Mac).

**On the HubSpot work Mac this is a hand-off by hand**, because company software blocks file sharing and SSH to the
home network (check with your manager or IT that carrying renders over this way is fine):

1. Approve Checkpoint B as usual. Instead of rendering, the work Mac packs the render bundle into
   `~/Desktop/<name>-render.zip` and notifies you; the video waits in **awaiting-import** (`yt bundle <name>` makes the
   zip again any time).
2. Drag the zip through Screen Sharing into the home Mac's `videos/_render-inbox/` (open that folder in Finder on the
   home Mac, inside the Screen Sharing window).
3. The home Mac's render agent waits until the zip has finished copying, unpacks it and renders. Its notification
   opens `videos/_render-inbox/<name>/out/`.
4. Drag the video (and `chapters.txt`) back to the work Mac, then `yt import <name> <video>` there: it checks the file
   (picture, sound, length), delivers it to `~/Movies/YouTube Renders/<name>/` and marks the video done. Or tell the
   Claude Code thread where you put it.
5. On the home Mac, `yt clean-renders` removes finished jobs, so no work footage stays there.

`yt run <name> render --here` renders on the work Mac instead. Devs:After Dark doesn't use any of this: it's edited
and rendered on the home Mac only.

### Home Mac (once)
1. `git pull` in the Video folder, then `bash .claude/skills/youtube-edit/pipeline/install.sh --serve-renders`.
   That loads a second agent that watches `videos/_render-inbox/` and checks in every minute.
2. The home Mac renders only while it's awake and you're logged in. Battery → Options: prevent automatic sleeping on
   power adapter when the display is off.

### Work Mac (once)
1. `git pull && git fetch --tags` in the Video folder.
2. `bash .claude/skills/youtube-edit/pipeline/install.sh --render-host handoff --priority utility`
   (`--render-host none` renders on the work Mac again). `--priority utility` runs the cut and storyboard stages at
   nearly full speed while other apps keep priority. `--priority background` puts them on the efficiency cores so the
   fans stay down, but the video steps take about 13x longer (a cut pass: ~45 min instead of ~4). `--priority normal`
   undoes either. In a rush:
   `yt run <name> cut --fast` runs that stage on all cores (a stage already running can't be sped up). The checkpoints
   work at 1080p on both Macs: only the final render builds 4K.
3. `yt host` should say renders are handed off by hand.

### Where the network allows it: automatic over SSH or a mounted share
On a Mac that may reach the home Mac directly, the work Mac can send the bundle, wait, and fetch the result on its own
(not on the HubSpot work Mac, where both are blocked):
- **SSH:** Remote Login on the home Mac; on the other Mac a key (`ssh-keygen -t ed25519 -f ~/.ssh/homemac -N ""`,
  `ssh-copy-id -i ~/.ssh/homemac.pub you@<home address>`), a `Host homemac` entry in `~/.ssh/config` with `HostName`,
  `User` and `IdentityFile ~/.ssh/homemac`, then `install.sh --render-host homemac:/Users/<you>/AI/claude-cowork/Video`.
- **Mounted share:** File Sharing on the home Mac with the Video folder shared; mount `smb://<home address>` → Video,
  then `install.sh --render-host /Volumes/Video`.

When the home Mac can't be reached the render asks (from a Claude Code thread, or a dialog: Check again / Render on
this Mac / Later -> awaiting-host) and never falls back on its own. `yt host` says what's missing.

### If something goes wrong
- A render that fails on the home Mac: its log is `videos/_render-inbox/<name>/render.log` there (and, in the
  automatic modes, comes back as `videos/<name>/render-remote.log`). Resume on the home Mac with
  `render-mac.sh videos/_render-inbox/<name> --from STEP`, or send the bundle again.
- `yt import` refuses a file without picture or sound, or whose length doesn't match the composition: check you
  dragged back the right video.
- A zip in the render inbox that isn't a render bundle is renamed `.rejected`, with a notification.

### Going back to the known-good version
The tag `before-remote-render` (commit `dfbf480`) is the setup both Macs ran on 2026-11-22: renders on each Mac, 4K
checkpoints, the inbox agent only. `videos/` isn't in git, so going back or forward never touches footage or edits,
and a video started on either version renders on the other. On either Mac, from the Video folder, with no stage
running (`yt status`):

    bash .claude/skills/youtube-edit/pipeline/uninstall.sh      # stops both agents (this version knows both)
    git checkout before-remote-render
    bash .claude/skills/youtube-edit/pipeline/install.sh        # the old installer: inbox agent only, fresh config

Forward again: `git checkout main && git pull`, then `install.sh` with the flags you use on that Mac. If the tag
isn't there (`git tag` shows nothing), use `dfbf480` in its place, or create it once: `git tag before-remote-render
dfbf480 && git push origin before-remote-render`.

---

## Turn the home Mac's folder into a clone (once)

The home folder (`~/AI/claude-cowork/Video`) already has these files, so connect it to the repo instead of cloning
again. Don't change the skill until this is done. In Terminal:

    cd ~/AI/claude-cowork/Video
    git init -b main
    git remote add origin https://github.com/dennisedson/ai-video-production.git
    git fetch origin
    git reset origin/main          # points at the repo; your files are untouched
    git status                     # expect only CLAUDE.md (the repo adds a "Machines" section)
    git checkout -- .              # take the repo's versions
    git branch --set-upstream-to=origin/main
    rm .repo-export.tgz            # left over from building the repo

`videos/`, `Claude outputs/` and the upstream `WeAreNoCode-YouTube-Editor/youtube-edit/` copy are ignored and stay
as they are.

## Keeping the two Macs in step

- After a change to the skill or a profile (including "save this to the skill"): ask Claude Code to commit and push,
  or run `git add -A && git commit -m "..." && git push`.
- Before an edit on the other Mac: `git pull`. Threads load the skill when they start, so pull before opening one.
- If both Macs changed the skill, `git pull` merges; `SKILL.md` is long, so commit small and often to avoid conflicts.

## YouTube metadata

Approving Checkpoint B also starts `yt run <name> youtube` beside the render (a notification when it's ready; `yt
status` shows "YouTube: ready"). It writes `videos/<name>/youtube/`:

- `YOUTUBE.md`: everything to paste, in the order YouTube Studio's upload screens ask for it, each piece in its own
  box with a Copy button in the studio: three title options, the description (search-first opening, CTA links with
  the short links already in, "In this video" questions, chapters, key terms, hashtags), the thumbnail files, the
  playlist, the audience, "Altered content" (Yes when a HeyGen line is in the video), tags, the captions file, the end
  screen, the cards (the video link and teaser to paste), the pinned comment; a checklist on top, and at the end where
  each short link goes. Times are on the published video's clock (the intro sting and end card accounted for).
- `thumbnail-N.jpg`: two or three thumbnail options in the profile's brand (3840x2160; `-mobile.jpg` is a 1280x720
  copy under the YouTube app's 2 MB limit), side by side in `thumbnails.jpg`. The draft picks the words (2 to 5, one
  key word in the accent colour) and a camera frame from `frames.jpg`; `scripts/thumbnail.py` takes that frame from
  the 4K camera file with the video's grade, cuts you out (`hyperframes remove-background`; if that fails, the photo
  fades into the background instead and YOUTUBE.md says so) and lays it out from `profiles/<profile>/thumbnail/`:
  HubSpot's Deep Teal, HubSpot Serif headline in Cream with the key word in Orange, Sage series line, Orange ring and
  rule, sprocket lockup; Devs:After Dark's Night and amber glow, Playfair headline with the key word in amber italic,
  JetBrains Mono label, the logo. Change the words or frame ("thumbnail 2: 'Skip the HubSpot UI', the frame at 1:40")
  and a thread edits `metadata.json` and runs `yt thumb <name> [N]`; `yt thumb <name> frames` makes a fresh frame sheet.
  The first cutout on a Mac downloads the background-removal runtime once.
  **A headshot instead of a frame:** put it in `shared/img/headshots/` on each Mac (git-ignored, so your photo stays
  off GitHub; a guest's goes in `videos/<name>/`). Ask for it per video ("thumbnail 1: use dennis.jpg"), or make it a
  profile's default with `"face": "dennis.jpg"` in `profiles/<profile>/thumbnail/config.json`. A PNG with a
  transparent background is used as it is; anything else is cut out.
- `captions.srt`: your own captions with transcription fixes; upload it in Studio (Subtitles → Upload file → With
  timing). AI search reads captions, chapter titles and descriptions, not the video.
- `links.tsv`: every tracked link with its full UTM URL (`utm_source=youtube&utm_medium=video&utm_campaign=<series>&
  utm_content=<video>_<placement>_<link>`) and its Bitly link. The pipeline shortens them through Bitly's API after
  each draft (`yt shorten <name>` does it by hand), titled "video · link · placement" and tagged in Bitly, then
  rebuilds YOUTUBE.md with them. A short link is reused on every rebuild and replaced only if its long link changes
  (a renamed campaign). Without a token, or past the plan's monthly cap, the rest stay long and YOUTUBE.md says so.

**The Bitly account is HubSpot's and is used only for HubSpot content.** It belongs to the `hubspot` profile; other
profiles (Devs:After Dark) have none, so their links stay long. It's used only when a video is explicitly HubSpot: an
edited video on the `hubspot` profile, or an inbox video whose `notes.txt` says HubSpot. An inbox video with no notes is
only assumed to be HubSpot, so it's skipped, and YOUTUBE.md says so; if it is HubSpot content, `yt shorten <name>
--hubspot` confirms it.

**Bitly setup, once per Mac:** create a token in the HubSpot Bitly account (Settings → API) and store it in the
Keychain as `bitly-hubspot` (it asks for the token; nothing goes in the repo or your shell history):

    security add-generic-password -U -a "$USER" -s bitly-hubspot -w

Settings are in `profiles/hubspot/youtube.json` under `bitly`: `keychain` (the Keychain item), `auto` (shorten after
each draft), `domain` (`bit.ly`, or a branded domain the plan has: the hubspot profile uses `hsdev.fyi`; links stored on another domain are remade), `group_guid` (empty = the default group),
`per_placement` (`false` = the description and pinned comment share one link per destination, about one fewer link
per video, for a plan's monthly cap).

Links come only from the profile's library (`profiles/hubspot/LINKS.md`, pages opened and checked) or pages the run
opens and verifies; anything it can't confirm is listed for you. Ask a Claude Code thread for changes ("make the
second title the first", "add the Agent CLI blog") and it edits `metadata.json` and rebuilds.

**Finished videos that need only the metadata** (no edit): drop the video into `videos/_youtube-inbox/`, either the
file itself (its name becomes the video's name) or a folder `<name>/` with the video and a `notes.txt` saying what it is
("series: HubSpot Is Going Headless", "next: the Agent CLI", "Devs:After Dark", names to spell right, links to use).
Once it stops growing it moves to `videos/<name>/`, is transcribed, and the same draft lands in `videos/<name>/youtube/`
(`yt status`: transcribing -> drafting -> youtube-ready; a notification opens YOUTUBE.md). It works on either Mac;
after a `git pull`, run `install.sh` once with your usual flags so the agent also watches this folder.

When the video is live: `yt published <name> <url>`. The catalog, `catalog/VIDEOS.md`, keeps one entry per video
(summary, topics, questions it answers, chapters, links, URL); the next videos' metadata uses it for cards and
related links. Commit and push it when it changes; a copy lives in the Claude project.

When the work is done, move it to the team Drive (the studio's Publish › Drive step does both):

```bash
yt drive agents-3              # the finished video, thumbnails, captions and YOUTUBE.md, by year, month and series
yt archive agents-3 --dry-run  # what goes where, and what stays
yt archive agents-3 --yes      # everything else as agents-3-project.zip beside the video; checked, then deleted here
yt archive agents-3 --restore  # the zip unpacked again (never over a file kept here)
```

The archive waits until `yt published` has recorded the upload (the upload needs the video and thumbnails here;
`--force` archives sooner). The finished video stays outside the zip, so it downloads on its own. Only the documents and studio records stay on
the Mac (about a megabyte), so Results, `yt published` and `yt cost` keep working; a stage won't run on an archived
video until it's restored.

## Music and sound
- Sound effects inside the edit: `shared/sfx` (the free HyperFrames library), on both Macs.
- **Music: picked while the render runs, mixed in at its end** (the home Mac only: the Epidemic Sound connector isn't
  allowed on the work Mac).
  1. When a render starts on the home Mac (a hand-off zip, or a local render), a notification says to pick the music.
  2. In a Claude Code thread on the home Mac's Video folder: "music for <name>". Claude picks five Epidemic Sound
     tracks in different directions, has Epidemic edit each one so its drop lands on the sting's hit and it ends with
     the video, and puts each under the same 30 s (the end of the hook, the sting, the start of the body) at the final
     levels. `MUSIC-REVIEW.html` opens with the five side by side.
  3. Pick: "music 3 for <name>" (or "no music for <name>"; "3, but quieter" reruns the samples). `yt music <name> N`
     does the same in Terminal.
  4. The render waits for the pick at its end (`yt status`: "pick the music"), then mixes it: every track levelled to the
     same loudness, under the hook and on the sting at -16 dB, the body at -19 dB, the end card at -14 dB, ducked under
     your voice but not under the sting or end card, -1 dB limiter. `out/` gets `<name>-full-4k-music.mp4`, the no-music
     twin and `MUSIC.md`; drag the music version back and `yt import` it.
  - Levels and the brief for picking are in `profiles/<profile>/music.json`; Devs:After Dark has the pass off (its intro
    carries the theme). A Mac that hands its renders on doesn't wait for music (`install.sh --music on|off`).
  - Videos over 5 minutes take two Epidemic edits, joined on a beat at a pause in the talk.
  - Check that your Epidemic Sound plan covers videos on HubSpot's channel; a personal or creator licence may not.

## Licences
The skill started as WeAreNoCode's starter kit (MIT, see `WeAreNoCode-YouTube-Editor/LICENSES/`). The HubSpot fonts in
`profiles/hubspot/fonts/` are HubSpot's and the Devs:After Dark assets are Dennis's; keep the repo private.

---

## Context for a Claude project on the work account

Claude Code gets its context from `CLAUDE.md`. A Claude project on the work account is for planning chats (scripts,
video ideas, review notes) that should know about the setup.

**Name:** HubSpot Video Production

**Description:** Editing HubSpot developer videos locally with Claude Code and the youtube-edit skill.

**Instructions** (paste into the project's instructions):

> I'm Dennis, a Senior Developer Advocate on HubSpot's builder relations team. I make developer videos (talking-head
> hooks and screen tutorials) and edit them with Claude Code on this Mac, using the youtube-edit skill (originally
> WeAreNoCode's, customised by me). The setup lives in my private repo dennisedson/ai-video-production, cloned on my home
> Mac and this work Mac.
>
> How the setup works:
> - Edits run locally in Claude Code on the Video folder; renders always run on the Mac with
>   `.claude/skills/youtube-edit/scripts/render-mac.sh`, never in the cloud. Footage stays on the machine.
> - Every HubSpot video uses the `hubspot` profile: Orange #FF4800 key words, Deep Teal #042729 background, Cream cards
>   with Neutral text, HubSpot Sans for words and HubSpot Serif for headlines. A 3 s intro sting goes after the hook
>   (never before it), and a 15 s end card ("Up next" plus YouTube end-screen placeholders) goes after the sign-off.
> - No connectors on this machine: no Tella, no Epidemic Sound. Screen recordings come in as plain files; music must be
>   HubSpot-licensed; sound effects come from `shared/sfx`.
> - Each edit stops at two checkpoints for my approval: A (the paper cut plus the camera grade, usually `blacks`) and
>   B (the storyboard with its overlay sheet and a 1080p preview).
> - Tutorials are two files (face + screen). The face card goes on the side I look toward, never facing off-screen.
>   The video opens full frame on me until the screen matters, and any stretch of 8 s or more with nothing worth
>   watching on screen goes full frame too.
>
> When I ask for help in this project: write scripts and hooks for camera (short sentences, a clear first line that
> names the topic), plan tutorials so the screen is worth watching, and turn my review notes into timestamped
> instructions I can paste into Claude Code. Keep answers short.

**Knowledge:** add this README and `WeAreNoCode-YouTube-Editor/STYLE-GUIDE.md`.
