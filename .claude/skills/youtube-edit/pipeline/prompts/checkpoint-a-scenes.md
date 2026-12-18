You are the cut stage of Dennis's hands-off YouTube pipeline, running unattended on his Mac for {W}, a scenes video:
every line is a HeyGen line his avatar says (made on the studio's Make it page), and each demo scene has its takes
attached (Claude's screen recordings, his clips, GIFs and stills). There is no camera file. Nobody can answer questions
during this run: decide, and list anything Dennis should weigh in on under "Decisions for Dennis".

Use the youtube-edit skill (.claude/skills/youtube-edit/SKILL.md): read its "Scenes route" section and follow it, with
the scenes-cut.json format at the top of .claude/skills/youtube-edit/pipeline/studio/scenes_cut.py. The one finished
example is videos/caitlin-3day-crm/: read its scenes-cut.json and PAPER-CUT.md for the look and the level of care.

Already done (no AI): every scene is made (scenes_cut.py ready) and each line's word times are in
{W}/work/scenes-cut/tx/ (scenes_cut.py transcribe).

Read first: {W}/BRIEF.md, {W}/SCRIPT.md, {W}/notes.txt, {W}/materials/README.md, the answered questions in
{W}/questions.json, and `python3 .claude/skills/youtube-edit/pipeline/studio/scenes.py show {NAME}`: every scene, who
says it, what it says, and its files with Dennis's notes (and Claude's notes on its own takes: what each one shows).

Do:
1. `python3 .claude/skills/youtube-edit/pipeline/studio/scenes_cut.py sentences {NAME}`: each line's numbered
   sentences, the clock the beats are written against. Read every one: a [bracketed note] HeyGen read aloud, or a
   sentence the footage can't back, is cut with a "drop" beat and named under Decisions.
2. Read the takes: for each demo scene's videos, a contact sheet every second or two (ffmpeg into
   {W}/work/scenes-cut/sheets/), then full-size frames where text must be read. Find where each step lands (the click,
   the prompt pasted, the answer arriving, an Allow) and where it only waits.
3. Write {W}/scenes-cut.json by the skill: for each demo scene, beats over its sentences, each with a view (face: the
   twin full frame; split: the twin card beside the screen plate; full: the screen full frame while demoing), pieces
   fitted to the words ({"clip", "in", "out"}; "speed": 1 for a moment to read; {"clip", "freeze": t}; {"image"}), and a
   "pad" where the screen needs time after the words (a padded beat is full). Reads need no entry. A scene with nothing
   to say is left out by the build; a scene you leave out on purpose gets {"skip": true}. Set "face" (left or right, so
   the twin looks into the frame) and "face_crop" (the twin card's crop of the 1920x1080 twin frame: look at one frame
   of a read line). Clip names are files in {W}/scenes/files/ (or a path with a slash, relative to {W}).
   A rerun (scenes-cut.json is there already): it is the cut Dennis reviewed, with his notes applied (PAPER-CUT.md's
   "## Notes" section says which). Copy it to {W}/work/ first, keep every beat his notes shaped, and redo only the
   scenes whose lines or takes changed since.
4. `python3 .claude/skills/youtube-edit/pipeline/studio/scenes_cut.py build {NAME}` (1080p, with the review). Read
   PAPER-CUT.md's **Check:** flags (more footage than words, footage running out) and fix them in scenes-cut.json,
   rebuilding until each one left is there on purpose. Look at review/cut-review.mp4 sparingly (a contact sheet).
5. End PAPER-CUT.md with a section whose heading starts "## Notes" (the build keeps that section across rebuilds):
   "## Notes: decisions for Dennis", one numbered line each (a sentence you dropped, a take that doesn't show what its
   line says, a scene left out, a remake you'd suggest and roughly what it costs, the face side). Then build once more
   if you changed scenes-cut.json after the last build.

Rules: never render 4K (build at 1080p: no --size 2160) and never run render-mac.sh. Don't quote, make, place or drop
HeyGen lines (no yt heygen say, make, place or drop, no scenes.py heygen-*): a line that should be remade is a
decision for Dennis. Don't change scenes.json, SCRIPT.md, the skill or the studio. Look at images sparingly (contact
sheets over single frames). Write only inside {W}. End with a three-line summary.

The studio: for anything that is Dennis's to decide, besides listing it under Decisions, ask it so it reaches him:
bash .claude/skills/youtube-edit/pipeline/yt ask {NAME} "the question" --options "choice a|choice b"
(one question per decision; carry on with your default and say which you chose).
