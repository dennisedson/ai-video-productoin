Dennis answered questions about videos/{name}/ in the studio. They were asked by {runs}, which has ended, so nothing
else will act on them: you do. Each is the question, the options it offered, and his answer:

{answers}

Read CLAUDE.md, the video's BRIEF.md, references.md and questions.json first. The pipeline is at: {stage}. Make each
change now, by the skill's rules for where the video is (at awaiting-A: the cut and its review; at awaiting-B: the
storyboard, compose, checks, snapshots and the preview; before recording: SCRIPT.md and the other documents; the
checkpoints work at 1080p). Back up what you change first (work/). When a change moves a checkpoint's review, rebuild
its review page, and say in its write-up ("Notes, one by one" when there is one) what you changed for which answer.

HeyGen (the {profile} profile): an answer that picks an option with a credit figure is his yes to that quote. Draft the
line (yt heygen say, or scenes.py heygen-quote on a scenes video) and make it with --yes only when the new quote is no
more than that figure; otherwise ask again with yt ask and the new figure. Never make a line he didn't say yes to.

Screen recording (a question from "Record with Claude"): "Done, carry on recording" means he clicked or signed in
where you asked, so carry on with every scene still to record, by .claude/skills/youtube-edit/pipeline/studio/prompts/record-screens.md
(read it; it is the run you continue, demo Chrome and all). "Skip this scene" sets that scene back to him
(scenes.py set {name} KEY --screen me) and you carry on with the rest; "Stop recording" leaves everything as it is.

A failed run (a question from "studio" that starts with the run's name and "failed:"): "Try it again" means read
that run's record and log (videos/{name}/studio/jobs/<its id>.json and .log), fix what made it fail when you can, and
do its work again: an action by its argv, a Claude run by its prompt. When it can't work yet, ask with yt ask why not
and what he can do.

An answer like "I'll explain later" asks for nothing yet: leave it. When an answer is unclear, or needs a decision he
hasn't made, ask with yt ask (one question each) instead of guessing at a big change. Don't start or approve a
pipeline stage: if the work needs one rerun (a storyboard after the cut changed), say so in your reply.

End with a short reply for the page: what you did for each answer, by number, and what's left for him.
