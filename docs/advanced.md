# Advanced

Everything here is optional. Python means `~/.note-garden/venv/bin/python`.

| Script | What it does |
|---|---|
| `process.py` | Reads Capture Drop once. The background job runs this |
| `jobs.py on` / `off` | Starts and stops background jobs |
| `health.py --now` | Writes `00 Inbox/_Health.md` right away |
| `backup.py` | Copies the vault to a plugged-in drive and checks every file |
| `import_saves.py` | [Imports saved posts](import-saves.md) |
| `voice_memos.py` | Transcribes a folder of old voice memos, and suggests which ones belong together |
| `readparts.py FILE` | Splits a long note into parts, and proves none is missing |

## Old voice memos, all at once

1. In the Voice Memos app, select your recordings and drag them into `Documents/Import Staging/Voice Memos`.
2. Run `voice_memos.py`. It pauses on low battery and picks up where it left off.
3. Read `_proposal.md` in that folder. Your vault isn't touched.

To leave some out, make `~/.note-garden/import_exclude.json`:

```json
{ "titles_containing": ["therapy", "work call"] }
```

## Settings

`~/.note-garden/config.json` holds the paths for `vault`, `drop`, `archive` and `staging`, and `identify_songs`.

## What's in this repository

```text
vault/      the starter vault: rules, templates, examples, and commands in .claude/skills
capture/    the Mac tool that turns files into notes
docs/       these guides
tests/      run with: python3 -m unittest discover tests
```
