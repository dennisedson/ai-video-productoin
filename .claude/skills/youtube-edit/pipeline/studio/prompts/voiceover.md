Dennis set demo scenes of videos/{name}/ to his avatar or his cloned voice, and they have nothing to say yet: write
the voice-over his avatar or voice says over each one's footage. Work only inside videos/{name}/.

The scenes: {scenes}

Read first: .claude/skills/youtube-edit/profiles/{profile}/VOICE.md (his voice: write it the way he'd ad-lib the beat
live, not as a narrator), SCRIPT.md (each "→ demo:" beat is a scene: its directions and its "Aside:" and "Say ..." notes
are what he meant to say there), BRIEF.md (the facts, and what not to claim), and the answered questions in
questions.json. `python3 .claude/skills/youtube-edit/pipeline/studio/scenes.py show {name}` lists every scene: its
words, "need", "says", and the files on it with their notes. A take's note says what's on screen; read it.

For each scene:
- Length: about 2.5 words a second for the scene's time: the beat's "(~Ns)" when it has one, otherwise the attached
  take's length (`ffprobe -v error -show_entries format=duration -of csv=p=0 FILE`), less a second or two of air.
  A take that's mostly waiting (Breeze thinking) is sped up in the cut: write for about half its length.
- Say what the viewer needs while they watch: what he's clicking and why, the aside the beat asks for, the result
  when it lands. Don't repeat the read-aloud lines just before or after, and don't name things the take doesn't show.
- Only claims the script and the brief support. Keep the script's terms (a job is a scheduled prompt, a task is a
  to-do on a record).
- Write it: `python3 .claude/skills/youtube-edit/pipeline/studio/scenes.py set {name} KEY --says "..."` (no --force:
  it never replaces a line that's there).
- A beat that's better with no voice (an end card under the sign-off, a two-second hold between lines) gets no line:
  say which and why in your reply.

Don't quote or make anything with HeyGen, and don't change who says a scene, its files or its "need".

End with a short reply for the page: each scene by number with its line, or why it has none. No preamble.
