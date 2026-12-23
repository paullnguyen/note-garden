# Turn YouTube streams into notes

**Once it's set up:** stream, talk, stop. A note with the transcript shows up in your inbox. Your Mac checks every 15 minutes while it's awake.

> **Unlisted means anyone with the link can watch.** For something truly private, use a voice memo instead.

## A. Turn on live streaming

1. Go to [youtube.com/verify](https://www.youtube.com/verify) and verify your phone.
2. Go to [studio.youtube.com](https://studio.youtube.com) → **Create** → **Go live**. The first time can take up to 24 hours. Do part C while you wait.

## B. Connect OBS

1. **Settings → Stream → YouTube - RTMPS → Connect Account.**
2. Click **Start Streaming**, and set **Privacy: Unlisted**. Check this every time.

## C. Make your own read-only key

It can see your videos. It can't post, change or delete anything.

1. Go to [console.cloud.google.com](https://console.cloud.google.com) with the account that owns the channel.
2. Project menu → **New project** → name it `note garden` → **Create**, then select it.
3. Search for **YouTube Data API v3** → **Enable**.
4. Search for **Google Auth Platform** → **Get started**. Audience: **External**.
5. **Audience** page → **Publish app**. If it stays on Testing, the sign-in stops working every 7 days.
6. **Clients** page → **Create client** → **Desktop app** → **Create** → **Download JSON**.
7. Rename the file to `youtube_client_secret.json`. In Finder, press Cmd+Shift+G, paste `~/.note-garden`, and move the file there.

**Never share that file or put it in your vault.**

## D. Sign in and switch it on

One at a time:

```bash
~/.note-garden/venv/bin/python -m pip install -r ~/.note-garden/requirements-youtube.txt
```

```bash
~/.note-garden/venv/bin/python ~/.note-garden/youtube_auth.py
```

Google says it "hasn't verified this app". That's expected, because the app is your own. Click **Advanced**, then continue.

```bash
~/.note-garden/venv/bin/python ~/.note-garden/jobs.py on youtube
```

## How it behaves

- **Public videos** are ignored. **Private videos** can't be read. **Unlisted** ones become notes, uploads included.
- The first check goes back 7 days, not through your whole channel.
- No captions after 6 hours? Your Mac transcribes the audio itself.

## Switch it off

```bash
~/.note-garden/venv/bin/python ~/.note-garden/jobs.py off youtube
```

To cut off access on Google's side too, remove the app at [myaccount.google.com/connections](https://myaccount.google.com/connections).
