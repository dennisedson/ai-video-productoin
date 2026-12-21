Dennis reviewed {review_title} for videos/{name}/ in the studio and sent these notes. Each has the moment in the
video (seconds on the review video's clock), an optional box on the frame (x, y, w, h in the frame's pixels), an
optional still it points at, and an image of the frame (review/comments/<id>.png; look at it when the note is about
something on screen).

{notes}

Do what CLAUDE.md says for notes at this checkpoint (at A: the cut; at B: the storyboard, the checks and the preview;
the checkpoints work at 1080p). A scenes video (it has scenes-cut.json: HeyGen lines and takes, no camera file): at A
the notes change scenes-cut.json, then rebuild with `python3 .claude/skills/youtube-edit/pipeline/studio/scenes_cut.py
build {name}` (the skill's "Scenes route"; a line to remake is a question for Dennis with its quote, never made unasked).
At B, rebuild the preview with `python3 .claude/skills/youtube-edit/scripts/preview.py --project videos/{name}` once
every note is in (one run for all of them, never a full `npx hyperframes render`): it re-renders only the frames the
changes touched and copies the rest, bookends spliced in. Its last lines (and work/preview-cache/last.json) say what
was re-rendered; card-check the main video, look at snapshots only where it re-rendered, and say in the write-up how
many seconds were re-rendered. Back up the write-up first (work/). Rebuild the review page. Then write in
{doc} a "Notes, one by one" section: each note and what changed. Ask with yt ask if a note is ambiguous; don't guess
at a big change. End with a short reply for the page.
