---
name: setup
description: First-time setup of this vault. Asks a few short questions and fills in the context notes and Spaces. Use when the owner types /setup or the context notes are empty.
disable-model-invocation: true
---

Help the owner set up in about 5 minutes. Keep it light.

1. Read `System/Context/*.md` and `System/Spaces.md`. If they already have answers, say so and ask what to update. Never overwrite an answer without showing it first.
2. Ask these **one at a time**. "Skip" is always fine.
   - What's the one thing you most want to move forward in the next 3 months?
   - What's going on in your life right now that I should know about?
   - What usually trips you up, and what gets you going again?
   - What do you save or write about most? (This becomes the Spaces.)
   - Is there anything I should never bring up or search for?
3. Show the filled-in Me, Goals, Now and Spaces in one short summary. Use the owner's own words.
4. After a yes, write them, set `status: approved` and `reviewed:` to today.
5. End with: "Type `/file` to see it sort the example notes."
