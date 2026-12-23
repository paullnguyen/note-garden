# Import your saved Instagram and TikTok posts

Only posts you **saved** or **favorited** are read. Messages, likes and everything else in the export are ignored.

## 1. Ask for your data

- **Instagram:** Accounts Center → Your information and permissions → Download your information. Pick **Saved**, and the format **JSON**.
- **TikTok:** Settings → Account → Download your data. Pick **JSON**.

It can take from minutes to a few days. Menus move around, so search the app's help page if yours look different.

## 2. Put the ZIP in Capture Drop

Leave it zipped. It moves to `Documents/Import Staging` and waits. Nothing is imported yet.

## 3. Count, try five, then do the rest

Count what's waiting. This changes nothing:

```bash
~/.note-garden/venv/bin/python ~/.note-garden/import_saves.py
```

Import the 5 newest. Type the first part, then drag the ZIP onto the Terminal window to fill in its path:

```bash
~/.note-garden/venv/bin/python ~/.note-garden/import_saves.py "/path/to/export.zip" --limit 5
```

Happy with them? Use `--all` in place of `--limit 5`.

## Good to know

- Notes land in `00 Inbox/Saved posts`. The same post is never imported twice.
- It's slow on purpose, a few seconds between posts, and it pauses if a site asks it to stop.
- You can stop it with Ctrl+C and run it again later.
- Instagram often wants a login. You still get a note with the link.
- Save only what you have the right to keep, and follow each site's terms.
