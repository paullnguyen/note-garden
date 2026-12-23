"""Finished unlisted YouTube streams/uploads -> transcript notes in the Obsidian Inbox.

launchd (com.notegarden.youtube) runs this every 15 minutes through the Note Garden app.
Does nothing until youtube_auth.py has saved a token. Read-only access to YouTube.
It only ever CREATES notes; it never edits or overwrites one.
"""
import fcntl
import json
import os
import tempfile
import warnings
from datetime import datetime, timedelta
from pathlib import Path

import process as cap

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
SECRET = cap.BASE / "youtube_client_secret.json"
TOKEN = cap.BASE / "youtube_token.json"
SEEN = cap.BASE / "youtube_seen.json"
LOCK = cap.BASE / "youtube.lock"
WHISPER_AFTER = timedelta(hours=6)     # wait this long for YouTube's own captions
WHISPER_RETRY = timedelta(hours=2)     # between failed whisper attempts
GIVE_UP_AFTER = timedelta(days=3)      # then write the note without a transcript
FRAME_LIMIT = 30 * 60                  # seconds; longer streams keep their transcript only
FIRST_RUN_LOOKBACK = timedelta(days=7)  # do not import the channel's whole history

log = cap.log


def write_private(path, text):
    """Atomic write, readable by this user only."""
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(str(tmp), str(path))


def client(creds):
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def load_state():
    if SEEN.exists():
        return json.loads(SEEN.read_text(encoding="utf-8"))  # damaged file: stop, never re-import
    return {"since": (datetime.now() - FIRST_RUN_LOOKBACK).isoformat(), "seen": {}, "waiting": {}}


def save_state(state):
    write_private(SEEN, json.dumps(state, indent=2, ensure_ascii=False))


def once(state, video_id, message, *args):
    """Log a per-video message only when it changes, not every 15 minutes."""
    entry = state["waiting"].setdefault(video_id, {})
    if entry.get("said") != message:
        entry["said"] = message
        log.info(message, *args)


def list_video_ids(yt):
    """Finished broadcasts plus the channel's 50 latest uploads."""
    from googleapiclient.errors import HttpError
    ids = []
    try:
        # broadcastStatus already means "my broadcasts"; the API rejects it together with mine=True
        r = yt.liveBroadcasts().list(part="id", broadcastStatus="completed", broadcastType="all",
                                     maxResults=50).execute()
        ids += [i["id"] for i in r.get("items", [])]
    except HttpError as e:
        if "liveStreamingNotEnabled" not in str(e):
            raise
    for ch in yt.channels().list(part="contentDetails", mine=True).execute().get("items", []):
        uploads = ch["contentDetails"]["relatedPlaylists"].get("uploads")
        if not uploads:
            continue
        try:
            r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                        maxResults=50).execute()
            ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        except HttpError as e:
            if e.resp.status != 404:  # a channel with no uploads has no playlist yet
                raise
    return list(dict.fromkeys(ids))


def video_details(yt, ids):
    out = []
    for i in range(0, len(ids), 50):
        out += yt.videos().list(part="snippet,status,liveStreamingDetails",
                                id=",".join(ids[i:i + 50])).execute().get("items", [])
    return out


def make_note(video_id, visibility, started, ended, entry, folder=None):
    """Write the note and return its path, or None if it should be tried again later."""
    folder = folder or cap.INBOX
    url = "https://www.youtube.com/watch?v=" + video_id
    now = datetime.now()
    with tempfile.TemporaryDirectory(prefix="youtube-") as t:
        tmp = Path(t)
        p = cap.ytdlp(url, tmp, "--skip-download", "--ignore-no-formats-error", "--dump-single-json")
        if cap.OFFLINE.search(p.err):
            return None
        try:
            info = json.loads(p.out) or {}
        except ValueError:
            info = {}
        if info.get("live_status") in ("is_live", "is_upcoming"):
            return None

        text, source, finished = "", None, False
        if info:
            text, kind = cap.english_subs(url, tmp, info)
            if text:
                source, finished = "youtube-" + kind, True
        else:
            entry["error"] = p.err.strip()[-300:]

        last_try = entry.get("whisper_try")
        if not finished and now - ended >= WHISPER_AFTER and (
                not last_try or now - datetime.fromisoformat(last_try) >= WHISPER_RETRY):
            entry["whisper_try"] = now.isoformat()
            problems = []
            text = cap.download_and_transcribe(url, tmp, problems)
            if not problems:
                source, finished = "whisper", True
        if not finished and now - ended < GIVE_UP_AFTER:
            return None

        name = info.get("title") or entry.get("title") or video_id
        description = (info.get("description") or "").strip()
        chapters = "\n".join("%s %s" % (cap.hms(c.get("start_time") or 0), c.get("title") or "")
                             for c in info.get("chapters") or [])
        item, screen = "youtube-" + video_id, ""
        if info and 0 < (info.get("duration") or 0) <= FRAME_LIMIT:
            video = cap.download_video(url, tmp, 480)
            screen = cap.safe_frames(video, item) if video else ""
        cover = cap.cover_image(url, tmp) if info else None
        raw = {"title": "%s stream - %s" % (cap.stamp(started), cap.safe_name(name) or video_id),
               "props": {"type": "stream", "source": "youtube", "created": started,
                         "creator": info.get("channel"), "url": url,
                         "duration": cap.hms(info["duration"]) if info.get("duration") else None,
                         "visibility": visibility, "caption_source": source, "capture_id": item,
                         "fetch_error": "" if finished else
                         "no captions, and the audio could not be downloaded",
                         "flags": [] if text or screen else ["empty" if finished else "link-only"]},
               "images": [cover] if cover else [],
               "originals": [("Transcript", text or ("(no speech found)" if finished else "(no transcript)")),
                             ("On-screen text", screen), ("Chapters", chapters),
                             ("Original description", description)]}
        made = []
        try:
            return cap.write_note(folder, raw, made)
        except BaseException:
            cap.undo(made)
            raise


def check(yt, state):
    since = datetime.fromisoformat(state["since"])
    ids = [i for i in list_video_ids(yt) if i not in state["seen"]]
    for v in video_details(yt, ids):
        vid, snip, live = v["id"], v["snippet"], v.get("liveStreamingDetails", {})
        visibility = v["status"]["privacyStatus"]
        published = cap.parse_date(snip.get("publishedAt")) or datetime.now()
        started = cap.parse_date(live.get("actualStartTime")) or published
        ended = cap.parse_date(live.get("actualEndTime")) or published
        if visibility == "public" or max(ended, published) < since:
            continue
        if snip.get("liveBroadcastContent") in ("live", "upcoming"):
            continue
        if live and not live.get("actualEndTime"):
            continue  # scheduled but never streamed, or not finished
        if visibility == "private":
            once(state, vid, "YouTube video %s is private, so it can't be read. "
                             "Set it to Unlisted to get a note", vid)
            continue
        entry = state["waiting"].setdefault(vid, {})
        entry["title"] = snip.get("title")
        try:
            note = make_note(vid, visibility, started, ended, entry)
        except Exception as e:
            log.exception("YouTube video %s failed, will retry: %s", vid, e)
            save_state(state)
            continue
        if note is None:
            once(state, vid, "waiting for YouTube captions: %s", vid)
        else:
            state["seen"][vid] = {"note": note.name, "at": cap.iso(datetime.now())}
            state["waiting"].pop(vid, None)
            log.info("OK  YouTube %s -> %s", vid, note.name)
        save_state(state)
    save_state(state)


def main():
    if not TOKEN.exists():
        return 0  # not signed in yet: nothing to do
    warnings.filterwarnings("ignore")
    cap.setup_log()
    lock = open(str(LOCK), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    try:
        os.listdir(str(cap.INBOX))
        from google.auth.exceptions import RefreshError, TransportError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
        try:
            if not creds.valid:
                creds.refresh(Request())
                write_private(TOKEN, creds.to_json())
        except TransportError:
            return 0  # offline: next run
        except RefreshError as e:
            log.error("YouTube sign-in stopped working (%s). Run: ~/.note-garden/venv/bin/python "
                      "~/.note-garden/youtube_auth.py", str(e)[:150])
            return 1
        check(client(creds), load_state())
    except OSError as e:
        log.error("YouTube check skipped: %s", e)
        return 1
    except Exception as e:
        log.exception("YouTube check failed: %s", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
