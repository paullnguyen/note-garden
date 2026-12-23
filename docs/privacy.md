# Privacy: what goes where

**Note Garden has no server, no account and no tracking.**

| When | What leaves your computer | Where to |
|---|---|---|
| You use a command in Claude Code | The notes Claude reads for it | Anthropic, under your own Claude account's terms |
| `/research`, or a web lookup | The search words. The rules forbid personal details | The web |
| You drop in a link | A request for that page or video | That website |
| Capture Drop is in iCloud | The file, until it's processed | Your own iCloud |
| You turn on YouTube streams | A read-only request for your videos | Google |
| You turn on `identify_songs` | An audio fingerprint of a 12-second clip | Shazam |
| You install or update | Normal downloads | GitHub, Homebrew, PyPI, Hugging Face |

Transcribing speech and reading text in pictures and PDFs happen on your Mac.

**Off unless you turn them on:** YouTube streams, and song names. To name songs, install `requirements-songs.txt` and set `"identify_songs": true` in `~/.note-garden/config.json`.

## Where files live

| What | Where |
|---|---|
| Notes | Your vault |
| Original recordings, photos and PDFs | `Documents/Capture Archive` |
| Scripts, settings, log, video frames, YouTube sign-in | `~/.note-garden` |

## Ideas for keeping it safe

- Keep the vault out of public GitHub repositories.
- Put topics Claude should stay away from under **Off-limits** in `System/Context/Me.md`. That's a request to Claude, not a lock. For a lock, keep the note somewhere else.
- Back up to a USB drive or card, with every file checked: `~/.note-garden/venv/bin/python ~/.note-garden/backup.py`
