Fix what this check found, in {docs}. The check, as Dennis sees it on the page:

<<<
{check}
>>>

Dennis adds: {note}

Change only what the check flags, and keep his wording everywhere else. For an item only Dennis can settle (a fact,
a name, a title, a choice) that his note doesn't answer, don't guess: ask him with yt ask, one question per item, and
leave a short [TODO: what's missing] where it goes. If the check says teleprompter.txt or recording-sheet.md is older
than SCRIPT.md, rebuild them with: python3 .claude/skills/youtube-edit/pipeline/studio/script_sheets.py {name}

End with what you changed, item by item, and what you asked him.
