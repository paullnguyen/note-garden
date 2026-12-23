# Troubleshooting

## Nothing shows up in my inbox

1. Wait 3 minutes. It checks every 2, and only while your Mac is awake and you're logged in. Long recordings take longer.
2. Check for a permission pop-up from **Note Garden** and click **Allow**. If you missed it: System Settings → Privacy & Security → Files & Folders → **Note Garden**.
3. Look at the log:

```bash
tail -20 ~/.note-garden/capture.log
```

| It says | It means |
|---|---|
| `OK` | The note was made |
| `FAILED` | The original is safe in `Capture Drop/_failed`. Fix it and drag it back |
| `macOS is blocking access` | Do step 2 |
| `waiting for iCloud` | The file is still downloading |
| nothing at all | Start the job again: `~/.note-garden/venv/bin/python ~/.note-garden/jobs.py on capture health` |

## Links stopped working

YouTube and the others change often. Update the tool that reads them:

```bash
brew upgrade yt-dlp
```

Instagram, and sometimes TikTok, want a login. You still get a note with the link, marked `needs_login: true`.

## Claude doesn't know `/file`

Claude Code has to be opened **in the vault folder**, the one that contains `Start here.md`. If it's open somewhere else, close it and pick that folder.

`.claude` is a hidden folder. On a Mac, press Cmd+Shift+. (period) in Finder to see it. If it's missing, copy it over from the download.

## I want my vault, or Capture Drop, somewhere else

Move the folder, then change its path in `~/.note-garden/config.json`.

## My recording was silent, and there's no transcript

That's on purpose. Speech tools make up words when nobody is talking, so silence and music are skipped.

## Still stuck

[Open an issue](https://github.com/paullnguyen/note-garden/issues/new/choose) with the last lines of the log. **Read them first and remove anything private.** File names can give a lot away.
