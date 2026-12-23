#!/usr/bin/env python3
"""Capture Drop -> text notes in the Obsidian Inbox. Everything runs on this Mac.

A background job (see jobs.py) runs this every 2 minutes. For each finished file in Capture Drop it
writes a note to "00 Inbox", then moves the original to Capture Archive.
It only ever CREATES files in the vault; it never edits or overwrites one.
"""
import fcntl
import html
import json
import logging
import logging.handlers
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import intake
import screenshot

HOME = Path.home()
BASE = Path(__file__).resolve().parent


def load_config():
    """config.json is written by install.sh. Edit it to move a folder, then you're done."""
    f = BASE / "config.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


CONFIG = load_config()


def config_path(key, default):
    return Path(os.path.expanduser(CONFIG.get(key) or default))


DROP = config_path("drop", "~/Library/Mobile Documents/com~apple~CloudDocs/Capture Drop")
FAILED = DROP / "_failed"
ARCHIVE = config_path("archive", "~/Documents/Capture Archive")
STAGING = config_path("staging", "~/Documents/Import Staging")  # data exports wait here until asked for
VAULT = config_path("vault", "~/Documents/Note Garden")
INBOX = VAULT / "00 Inbox"
ATTACH = VAULT / "Attachments"
MODEL = BASE / "models/ggml-large-v3-turbo.bin"
VAD = BASE / "models/ggml-silero-v5.1.2.bin"  # speech detector: stops invented text over music
LOG = BASE / "capture.log"
LOCK = BASE / "process.lock"
SETTLE_SECONDS = 30

AUDIO = {".m4a", ".mp3", ".wav", ".aac"}
VIDEO = {".mov", ".mp4", ".m4v", ".mkv"}
IMAGE = {".heic", ".jpg", ".jpeg", ".png"}
EXPORT = {".zip"}
DOC = {".pdf", ".epub"}
LINK = {".txt", ".url", ".webloc", ".html"}  # .html: a page shared from an app, only its link is used

os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + os.environ.get("PATH", "")
SF_DATALESS = 0x40000000  # file exists in iCloud but is not downloaded yet

log = logging.getLogger("capture")


class RetryLater(Exception):
    """Temporary problem (e.g. offline): leave the file where it is."""


# ---------------------------------------------------------------- helpers

def run(args, check=True, timeout=None):
    p = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    p.out = p.stdout.decode("utf-8", "replace")
    p.err = p.stderr.decode("utf-8", "replace")
    if check and p.returncode != 0:
        raise RuntimeError("%s failed (%s): %s" % (args[0], p.returncode, p.err.strip()[-600:]))
    return p


def free_path(folder, stem, ext):
    """A path that does not exist yet: 'name.ext', 'name (2).ext', ..."""
    folder.mkdir(parents=True, exist_ok=True)
    p, n = folder / (stem + ext), 2
    while os.path.lexists(str(p)):
        p = folder / ("%s (%d)%s" % (stem, n, ext))
        n += 1
    return p


def safe_name(text, limit=70):
    """Safe for macOS, iOS, Obsidian links and Obsidian Sync."""
    text = re.sub(r'[\\/:*?"<>|#^\[\]\x00-\x1f]', " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].strip(" .,")
    return text


def first_words(text, fallback, n=6):
    return safe_name(" ".join(text.split()[:n])).rstrip(",;-. ") or fallback


def write_note(folder, raw, made):
    """Create the note and its pictures. Every file created is appended to `made`.

    raw: title, props, originals [(heading, text)], images (first one is the cover)."""
    note = free_path(folder, raw["title"], ".md")
    images, names = raw.get("images") or [], []
    for n, image in enumerate(images):
        pic = free_path(ATTACH, note.stem + (" %d" % (n + 1) if len(images) > 1 else ""), ".jpg")
        made.append(pic)
        shutil.copyfile(str(image), str(pic))
        names.append(pic.name)
    props = dict(raw["props"], status="raw", captured=datetime.now())
    if names:
        props["cover"] = "[[%s]]" % names[0]
    text = intake.render(props, raw["originals"], "%s captured by the Mac" % intake.today(),
                         sections=raw.get("sections", ()),
                         cover=names[0] if names else None, pictures=names[1:])
    with open(str(note), "x", encoding="utf-8") as f:
        made.append(note)
        f.write(text)
    return note


def undo(made):
    for f in made:
        if f.exists():
            f.unlink()


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def stamp(dt):
    return dt.strftime("%Y-%m-%d %H%M")


def sane(dt):
    """Reject the 1904/1970 dates that some recorders write."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt if datetime(2000, 1, 1) < dt < datetime.now() + timedelta(days=1) else None


def parse_date(text):
    text = (text or "").strip().replace("Z", "+0000")
    text = re.sub(r"([+-]\d\d):(\d\d)$", r"\1\2", text)
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M:%S"):
        try:
            return sane(datetime.strptime(text, fmt))
        except ValueError:
            pass
    return None


def file_date(path):
    p = run(["mdls", "-raw", "-name", "kMDItemContentCreationDate", path], check=False)
    st = path.stat()
    return (parse_date(p.out)
            or sane(datetime.fromtimestamp(getattr(st, "st_birthtime", st.st_mtime)))
            or datetime.now())


def hms(seconds):
    s = int(round(seconds))
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def paragraphs(segments, gap=2.0, words=90):
    """segments: [(start, end, text)]. Break on a long pause, or at a sentence
    end once the paragraph is long enough."""
    out, cur, last_end = [], [], None
    for start, end, text in segments:
        text = text.strip()
        if not text:
            continue
        count = sum(len(t.split()) for t in cur)
        if cur and ((last_end is not None and start - last_end >= gap and count >= 12)
                    or (count >= words and re.search(r"[.!?…]$", cur[-1]))
                    or count >= words * 2):
            out.append(" ".join(cur))
            cur = []
        cur.append(text)
        last_end = end
    if cur:
        out.append(" ".join(cur))
    return "\n\n".join(out)


# ---------------------------------------------------------------- audio / video

def probe(path):
    p = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path])
    return json.loads(p.out)


def has_speech(wav):
    if not VAD.exists():
        return True
    p = run(["whisper-vad-speech-segments", "-vm", VAD, "-f", wav], check=False)
    return not re.search(r"Detected 0 speech segments", p.out + p.err)


def transcribe(media, tmp, strict=False):
    """Media file -> transcript text ('' if there is no audio or no speech)."""
    if not any(s.get("codec_type") == "audio" for s in probe(media).get("streams", [])):
        return ""
    wav, out = tmp / "audio.wav", tmp / "whisper"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", media, "-vn",
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav])
    if not has_speech(wav):
        return ""  # music or silence only: whisper would invent words
    # strict also cuts music between speech. It can drop quiet words, so it is
    # used for saved posts only, never for your own recordings.
    run(["whisper-cli", "-m", MODEL, "-l", "auto", "-sns", "-np", "-oj", "-of", out]
        + (["--vad", "-vm", VAD] if strict and VAD.exists() else []) + ["-f", wav])
    result = Path(str(out) + ".json")
    data = json.loads(result.read_text(encoding="utf-8", errors="replace")) if result.exists() else {}
    segs = []
    for s in data.get("transcription", []):
        # drop non-speech tags such as [BLANK_AUDIO] and (music)
        text = re.sub(r"^\s*[\[(][^\])]*[\])]\s*$", "", s["text"])
        segs.append((s["offsets"]["from"] / 1000.0, s["offsets"]["to"] / 1000.0, text))
    wav.unlink()
    return paragraphs(segs)


def recorded_date(path, info):
    tags = dict(info.get("format", {}).get("tags", {}))
    for s in info.get("streams", []):
        for k, v in s.get("tags", {}).items():
            tags.setdefault(k, v)
    return (parse_date(tags.get("com.apple.quicktime.creationdate"))
            or parse_date(tags.get("creation_time")) or file_date(path))


def safe_frames(video, item_id):
    """On-screen text, with key frames saved outside the vault. Never blocks the note."""
    try:
        import frames
        return frames.extract(video, item_id)
    except Exception as e:
        log.warning("no key frames for %s: %s", item_id, e)
        return ""


def do_media(path, kind, tmp):
    info = probe(path)
    when = recorded_date(path, info)
    text = transcribe(path, tmp)
    props = {"type": "voice" if kind == "voice" else "stream",
             "source": "voice-memos" if kind == "voice" else "iphone", "created": when,
             "duration": hms(float(info.get("format", {}).get("duration") or 0)),
             "original_file": path.name, "flags": [] if text else ["empty"]}
    originals = [("Transcript", text or "(no speech found)")]
    if kind == "video":
        props["capture_id"] = "file-%s-%s" % (when.strftime("%Y%m%d%H%M%S"), path.stat().st_size)
        screen = safe_frames(path, props["capture_id"])
        originals.append(("On-screen text", screen))
        if screen:
            props["flags"] = []
    return {"title": "%s %s - %s" % (stamp(when), kind, first_words(text, "no speech")),
            "props": props, "originals": originals}


# ---------------------------------------------------------------- images

def do_image(path, tmp):
    from PIL import Image, ImageOps
    from ocrmac import ocrmac

    full = tmp / "full.jpg"  # sips reads HEIC, which Pillow cannot
    run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "95", path, "--out", full])
    with Image.open(str(full)) as im:
        exif = im.getexif()
        sub = exif.get_ifd(0x8769)
        taken = sub.get(36867) or exif.get(306)
        offset = sub.get(36881)
        size = max(im.size)
        comment, maker, shape = sub.get(37510), exif.get(271), im.size
        upright = ImageOps.exif_transpose(im).convert("RGB")
    when = None
    if taken:
        taken = str(taken).strip("\x00 ")
        if offset:
            try:
                when = sane(datetime.strptime(taken + str(offset).strip("\x00 ").replace(":", ""),
                                              "%Y:%m:%d %H:%M:%S%z"))
            except ValueError:
                pass
        when = when or parse_date(taken)
    when = when or file_date(path)

    found = ocrmac.OCR(upright, recognition_level="accurate").recognize()
    lines = [(t.strip(), 1 - box[1] - box[3], box[0]) for t, _, box in found if t.strip()]
    shot, how = screenshot.is_screenshot(comment, maker, shape, lines)
    app = screenshot.app_of(lines) if shot else ""
    words, clutter = screenshot.split(lines, app) if shot else ([l[0] for l in lines], [])

    small = tmp / "small.jpg"
    args = ["sips", "-s", "format", "jpeg", "-s", "formatOptions", "75"]
    if size > 1600:
        args += ["-Z", "1600"]
    run(args + [path, "--out", small])

    return {"title": "%s %s - pending read" % (stamp(when), "screenshot" if shot else "photo"),
            "props": {"type": "photo", "source": "iphone", "created": when, "original_file": path.name,
                      "image_kind": "screenshot" if shot else "photo", "image_kind_from": how,
                      "source_app": app, "needs_visual_read": True},
            "originals": [("On-screen text", "\n".join(words) or "(no text found)"),
                          ("Phone clutter, set aside", "\n".join(clutter))], "images": [small]}


# ---------------------------------------------------------------- links

SHARE = re.compile(r"\s*\bshare-(\d{14})-\d+(?:\s*\(?\d{1,2}\)?)?$")  # added by the Shortcut: one stamp per share


def shared_with(stamp):
    """Notes in the Inbox made from the same share, oldest first."""
    if not stamp:
        return []
    line = 'share_id: "%s"' % stamp
    found = []
    for n in INBOX.glob("*.md"):
        try:
            with open(str(n), encoding="utf-8") as f:
                if line in f.read(6000).split("\n---", 1)[0]:
                    found.append(n)
        except (OSError, UnicodeDecodeError):
            pass
    return [n.stem for n in sorted(found)]


def read_my_note(path):
    """Your own words: typed under the link in the Shortcut, or given as the picture's file name."""
    named = re.match(r"(?i)why\b[\s:_-]*(.*)$", SHARE.sub("", path.stem))  # the Shortcut names a file "why <your words>"
    if named:
        text = " ".join(re.sub(r"(?i)https?:\S*", "", named.group(1)).replace(":", "/").split())
        text = re.sub(r"\s*\(?\b\d{1,2}\)?$", "", text) if re.fullmatch(r"\(?\d{1,2}\)?", text) else text
        if text or path.suffix.lower() != ".txt":
            return text[:300]
    if path.suffix.lower() in IMAGE | VIDEO:
        name = " ".join(path.stem.replace("_", " ").split())
        camera = re.match(r"(screen ?shot|screen ?rec|img|image|photo|video|dsc|whatsapp|untitled|trim)", name, re.I)
        words = re.findall(r"[^\W\d_]{2,}", name)
        return "" if camera or len(words) < 2 or re.search(r"\d{3}", name) else name
    if path.suffix.lower() != ".txt":
        return ""
    raw = path.read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    after = re.split(r"https?://[^\s<>\"']+", raw.decode(enc, "replace"))[-1]
    return " ".join(after.split())[:300]


def read_link(path):
    raw = path.read_bytes()
    if path.suffix.lower() == ".webloc":
        url = plistlib.loads(raw).get("URL", "")
    elif path.suffix.lower() == ".html":  # the Shortcut saved the whole page instead of its link
        page = raw.decode("utf-8", "replace")
        m = (re.search(r'<meta[^>]+property="og:url"[^>]+content="([^"]+)"', page)
             or re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', page))
        url = html.unescape(m.group(1)) if m else ""
    else:
        enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        m = re.search(r"https?://[^\s<>\"']+", raw.decode(enc, "replace"))
        url = m.group(0).rstrip(".,;)") if m else ""
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise RuntimeError("no web link found in this file")
    return url


def platform_of(url):
    host = urlparse(url).hostname.lower()
    for name, domains in (("youtube", ("youtube.com", "youtu.be")), ("tiktok", ("tiktok.com", "tiktokv.com")),
                          ("instagram", ("instagram.com", "instagr.am"))):
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return host[4:] if host.startswith("www.") else host


def vtt_segments(path):
    """WebVTT -> segments, without YouTube's rolling repeats."""
    def secs(t):
        total = 0.0
        for part in t.split(":"):
            total = total * 60 + float(part)
        return total

    segs, start, end, last, in_cue = [], 0.0, 0.0, None, False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"\s*([\d:.]+)\s+-->\s+([\d:.]+)", line)
        if m:
            start, end, in_cue = secs(m.group(1)), secs(m.group(2)), True
            continue
        if line == "":
            in_cue = False
            continue
        if not in_cue:
            continue
        text = html.unescape(re.sub(r"<[^>]+>", "", line)).replace("​", "").replace("\xa0", " ")
        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(r"^\[[^\]]*\]$", "", text)  # [Music], [Applause]
        if text and text != last:
            segs.append((start, end, text))
            last = text
    return segs


OFFLINE = re.compile(r"Failed to resolve|nodename nor servname|Network is unreachable|"
                     r"No route to host|Temporary failure in name resolution", re.I)


def ytdlp(url, tmp, *extra):
    return run(["yt-dlp", "--ignore-config", "--no-playlist", "--no-progress", "--no-warnings",
                "--socket-timeout", "30", "--retries", "3",
                "-o", tmp / "dl.%(ext)s"] + list(extra) + ["--", url], check=False)


def download_and_transcribe(url, tmp, notes, strict=False):
    p = ytdlp(url, tmp, "-f", "ba/b")
    files = [f for f in tmp.glob("dl.*") if f.suffix.lower() not in (".json", ".vtt", ".part")]
    if p.returncode != 0 or not files:
        log.warning("audio download failed for %s: %s", url, p.err.strip()[-300:])
        notes.append("audio download failed")
        return ""
    return transcribe(files[0], tmp, strict)


def english_subs(url, tmp, info):
    """(transcript, 'manual' | 'auto'), or ('', None) when there are no English captions."""
    ytdlp(url, tmp, "--skip-download", "--write-subs", "--write-auto-subs",
          "--sub-format", "vtt", "--sub-langs", "en,en-orig,en-US,en-GB")
    subs = {f.name.split(".")[-2]: f for f in tmp.glob("dl.*.vtt")}
    manual = [l for l in subs if l in (info.get("subtitles") or {})]
    for lang in manual + ["en-orig", "en"] + sorted(subs):
        if lang in subs:
            text = paragraphs(vtt_segments(subs[lang]))
            if text:
                return text, "manual" if lang in manual else "auto"
    return "", None


def do_link(path, tmp):
    url = read_link(path)
    m = re.search(r"(\d{4}-\d\d-\d\d) (\d{6})", path.stem)  # name written by the iPhone Shortcut
    when = parse_date("%s %s:%s:%s" % (m.group(1), m.group(2)[:2], m.group(2)[2:4],
                                       m.group(2)[4:])) if m else None
    if when is None:
        st = path.stat()
        when = sane(datetime.fromtimestamp(getattr(st, "st_birthtime", st.st_mtime))) or datetime.now()

    note = link_note(url, when, tmp, {"original_file": path.name})
    return fill_from_page(note, path, tmp) if path.suffix.lower() == ".html" else note


def fill_from_page(note, path, tmp):
    """Picture posts can't be downloaded, but the shared page still holds the caption and the first picture.
    The picture's address stops working after a few days. Never blocks the note."""
    page = path.read_text(encoding="utf-8", errors="replace")

    def og(name):
        m = re.search(r'<meta[^>]+property="og:%s"[^>]+content="([^"]*)"' % name, page)
        return html.unescape(m.group(1)).strip() if m else ""

    about = re.match(r'(?s)(?:[^"]*? - )?([\w.]+) on [A-Z][a-z]+ \d+, \d{4}: "(.*?)"\.?\s*$', og("description"))
    have = dict(note["originals"])
    if about and not have.get("Original caption"):
        note["originals"] = [(k, v) for k, v in note["originals"] if k != "Original caption"]
        note["originals"].append(("Original caption", about.group(2)))
        note["title"] = "%s link - %s" % (stamp(note["props"]["saved"]), first_words(about.group(2), "saved post", 10))
        note["props"]["creator"] = note["props"].get("creator") or about.group(1)
    if not note["images"] and urlparse(og("image")).scheme == "https":
        big, small = tmp / "page-picture", tmp / "page-picture-small.jpg"
        try:
            run(["curl", "-sfL", "--max-time", "20", "--max-filesize", "20000000", "-o", big, "--", og("image")])
            run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "75", big, "--out", small])
            note["images"] = [small]
        except RuntimeError as e:
            log.warning("no picture in the shared page for %s: %s", path.name, str(e)[-150:])
    if note["props"].get("fetch_error") and (note["images"] or about):
        note["props"]["flags"] = ["first-picture-only"] if note["images"] else ["caption-only"]
    return note


def tiktok_photos(info, tmp):
    """Pictures of a TikTok photo post -> (small jpegs, text read from each)."""
    from PIL import Image
    from ocrmac import ocrmac
    folder = tmp / "photos"
    p = run([sys.executable, "-W", "ignore", "-m", "gallery_dl", "--config-ignore", "--no-part",
             "-D", folder, "-f", "{num:>03}.{extension}",
             "https://www.tiktok.com/@%s/photo/%s" % (info.get("uploader"), info["id"])], check=False)
    small, texts = [], []
    for f in sorted(folder.glob("*")) if folder.is_dir() else []:
        if f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".heic"):
            continue  # the background song
        out = tmp / (f.stem + "-small.jpg")
        run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "65", "-Z", "1200", f, "--out", out])
        with Image.open(str(out)) as im:
            lines = ocrmac.OCR(im.convert("RGB"), recognition_level="accurate").recognize()
        small.append(out)
        texts.append("\n".join(l[0].strip() for l in lines))
    if not small:
        log.warning("no pictures for TikTok %s: %s", info["id"], p.err.strip()[-300:])
    return small, texts


def cover_image(url, tmp):
    """The post's thumbnail as a small jpeg, or None. Never blocks the note."""
    folder = tmp / "cover"  # kept apart from the audio download
    folder.mkdir()
    ytdlp(url, folder, "--skip-download", "--write-thumbnail")
    for f in folder.iterdir():
        out = tmp / "cover-small.jpg"
        try:
            size = max(int(n) for n in re.findall(r"pixel(?:Width|Height): (\d+)", run(
                ["sips", "-g", "pixelWidth", "-g", "pixelHeight", f]).out))
            run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "70"]
                + (["-Z", "1200"] if size > 1200 else []) + [f, "--out", out])
            return out
        except (RuntimeError, ValueError) as e:
            log.warning("cover image not usable for %s: %s", url, e)
    return None


def download_video(url, tmp, height=1080):
    folder = tmp / "video"
    folder.mkdir(exist_ok=True)
    p = run(["yt-dlp", "--ignore-config", "--no-playlist", "--no-progress", "--no-warnings",
             "--socket-timeout", "30", "--retries", "3", "-o", folder / "v.%(ext)s", "-f",
             "bv*[height<={0}]+ba/b[height<={0}]/bv*+ba/b/ba".format(height), "--", url], check=False)
    files = [f for f in folder.iterdir() if f.suffix.lower() != ".part"]
    if p.returncode != 0 or not files:
        log.warning("video download failed for %s: %s", url, p.err.strip()[-300:])
        return None
    return max(files, key=lambda f: f.stat().st_size)


SOURCES = {"instagram": "ig", "tiktok": "tiktok", "youtube": "youtube"}
FRAME_LIMIT = 15 * 60  # longer YouTube videos keep their transcript only


def link_note(url, when, tmp, extra=None):
    """Fetch one web link -> raw note. `when` is the day it was saved."""
    platform = platform_of(url)
    p = ytdlp(url, tmp, "--skip-download", "--dump-single-json")
    photo = re.search(r"tiktok\.com/(@[^/]+)/photo/(\d+)", url + " " + p.err)
    if photo and p.returncode != 0:  # yt-dlp reads photo posts only under their /video/ address
        url = "https://www.tiktok.com/%s/photo/%s" % photo.groups()
        p = ytdlp(url.replace("/photo/", "/video/"), tmp, "--skip-download", "--dump-single-json")
    info = {}
    if p.out.strip():
        try:
            info = json.loads(p.out) or {}
        except ValueError:
            pass
    problem, needs_login, text, screen, images = "", False, "", "", []
    video = None
    source = SOURCES.get(platform, "web")
    item = "%s-%s" % (source, safe_name(str(info.get("id") or "")).replace(" ", "_")) if info else ""
    if p.returncode != 0 or not info:
        if OFFLINE.search(p.err):
            raise RetryLater("offline")
        errors = [l for l in p.err.strip().splitlines() if l.startswith("ERROR")]
        problem = (errors or ["yt-dlp returned nothing"])[-1][:300]
        # "Unsupported URL" is an ordinary web page, not a login wall
        needs_login = "Unsupported URL" not in p.err
        log.warning("no metadata for %s: %s", url, problem)
    else:
        formats = info.get("formats") or []
        if platform == "tiktok" and (photo or (formats and all(f.get("vcodec") == "none" for f in formats))):
            images, slides = tiktok_photos(info, tmp)
            screen = "\n\n".join("Slide %d\n%s" % (n, t) for n, t in enumerate(slides, 1) if t)
            keep = BASE / "frames" / item  # only the cover goes in the vault
            keep.mkdir(parents=True, exist_ok=True)
            for n, image in enumerate(images, 1):
                shutil.copyfile(str(image), str(keep / ("%02d.jpg" % n)))
            images = images[:1]
        else:
            if platform == "youtube":
                text, _ = english_subs(url, tmp, info)
            short = (info.get("duration") or 0) <= FRAME_LIMIT
            if short or not text:
                video = download_video(url, tmp, 1080 if platform != "youtube" else 480)
                if video:
                    text = text or transcribe(video, tmp, strict=True)
                    screen = safe_frames(video, item)
            cover = cover_image(url, tmp)
            images = [cover] if cover else []

    description = (info.get("description") or "").strip()
    name = info.get("title") or description or (platform + " link")
    if platform == "instagram" and description:
        name = " ".join(description.split()[:10])  # Instagram titles are only "Video by <user>"
    posted = sane(datetime.fromtimestamp(info["timestamp"])) if info.get("timestamp") else None
    if not posted and re.match(r"\d{8}$", str(info.get("upload_date") or "")):
        posted = datetime.strptime(info["upload_date"], "%Y%m%d")
    props = {"type": "saved-post" if source in ("ig", "tiktok") else "link", "source": source,
             "created": posted or when, "saved": when,
             "creator": info.get("channel") or info.get("uploader") or info.get("uploader_id"),
             "url": url, "duration": hms(info["duration"]) if info.get("duration") else None,
             "capture_id": item, "needs_login": True if needs_login else None, "fetch_error": problem,
             "flags": ["link-only"] if problem else []}
    if info and platform in ("tiktok", "instagram"):
        try:
            import music
            props.update(music.identify(info, video, tmp, shazam=bool(CONFIG.get("identify_songs"))))
        except Exception as e:
            log.warning("music step skipped for %s: %s", url, e)
    props.update(extra or {})
    return {"title": "%s link - %s" % (stamp(when or datetime.now()), safe_name(name) or platform + " link"),
            "props": props, "images": images,
            "originals": [("Transcript", text), ("On-screen text", screen), ("Original caption", description)]}


# ---------------------------------------------------------------- pipeline

def process(path):
    ext = path.suffix.lower()
    with tempfile.TemporaryDirectory(prefix="capture-") as t:
        tmp = Path(t)
        if ext in AUDIO:
            result = do_media(path, "voice", tmp)
        elif ext in VIDEO:
            result = do_media(path, "video", tmp)
        elif ext in IMAGE:
            result = do_image(path, tmp)
        elif ext in DOC:
            import docs
            result = docs.note(path, tmp)
        else:
            result = do_link(path, tmp)
        raw = result
        raw["props"]["my_note"] = read_my_note(path)
        share = SHARE.search(path.stem)
        if share:
            raw["props"]["share_id"] = share.group(1) + "s"  # the s keeps it text, so it is always quoted
            together = shared_with(raw["props"]["share_id"])
            if together:
                raw["sections"] = [("Shared together", "\n".join("- [[%s]]" % n for n in together))]
        dest = free_path(ARCHIVE / str(raw["props"].get("saved", raw["props"]["created"]).year),
                         path.stem, path.suffix)
        raw["props"]["archived"] = str(dest)
        made = []
        try:
            note = write_note(INBOX, raw, made)
            shutil.move(str(path), str(dest))
        except BaseException:
            # undo only the files this run created, so a retry makes no duplicates
            if path.exists():
                undo(made)
            raise
    log.info("OK  %s -> %s", path.name, note.name)


def export_source(path):
    """Which app a data export came from, judged by the file names inside it."""
    try:
        with zipfile.ZipFile(str(path)) as z:
            names = "\n".join(z.namelist()).lower()
    except zipfile.BadZipFile:
        return "_Unsorted"
    name = path.name.lower()
    rules = [  # first match wins
        ("Instagram", r"your_instagram_activity/|saved/saved_(posts|collections)\."),
        ("TikTok", r"user_data(_tiktok)?\.json|favorite videos?\.txt|^tiktok/"),
        ("Claude", r"(?=[\s\S]*(^|/)conversations\.json)(?=[\s\S]*(^|/)(projects|users|memories)\.json)"
                   r"(?![\s\S]*(^|/)(chat\.html|user\.json))"),
        ("ChatGPT", r"(^|/)(chat\.html|conversations(-\d+)?\.json)$"),
        ("Gemini", r"takeout/.*gemini"),
        ("YouTube", r"takeout/youtube"),
        ("Photos", r"takeout/google photos/"),
        ("Google Docs", r"takeout/drive/"),
        ("Substack", r"(^|/)posts\.csv$"),
        ("Notion", r" [0-9a-f]{32}(/|\.(md|html|csv))|(^|/)exportblock-.*\.zip$"),
    ]
    for source, pattern in rules:
        if re.search(pattern, names, re.M):
            return source
    for source in ("Instagram", "TikTok", "ChatGPT", "Claude", "Gemini", "Notion", "Substack", "Perplexity"):
        if source.lower() in name:
            return source
    return "_Unsorted"


def hold_export(path):
    """Move an export to its staging folder. Nothing inside it is imported."""
    source = export_source(path)
    dest = free_path(STAGING / source, path.stem, path.suffix)
    shutil.move(str(path), str(dest))
    log.info("HELD %s -> Import Staging/%s", path.name, source)


def signature(path):
    st = path.stat()
    return st.st_size, st.st_mtime


def being_written(path):
    """True while another app (e.g. a paused OBS recording) has the file open for writing."""
    p = run(["lsof", "-F", "a", "--", path], check=False)
    return any(l in ("aw", "au") for l in p.out.splitlines())


def candidates():
    found = []
    for path in sorted(DROP.iterdir()):
        name = path.name
        if name.startswith(".") and name.endswith(".icloud"):
            run(["brctl", "download", path], check=False)
            log.info("waiting for iCloud: %s", name)
            continue
        if name.startswith(".") or name.endswith(".icloud") or not path.is_file() or path.is_symlink():
            continue
        if path.suffix.lower() not in AUDIO | VIDEO | IMAGE | LINK | EXPORT | DOC:
            continue  # unsupported type: left alone
        if getattr(path.stat(), "st_flags", 0) & SF_DATALESS:
            run(["brctl", "download", path], check=False)
            log.info("waiting for iCloud: %s", name)
            continue
        found.append(path)
    return found


def setup_log():
    handler = logging.handlers.RotatingFileHandler(str(LOG), maxBytes=2000000, backupCount=2,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def main():
    setup_log()

    lock = open(str(LOCK), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0  # another run is still working

    if not INBOX.is_dir() or not ATTACH.is_dir():
        log.error("vault folders not found, doing nothing: %s", VAULT)
        return 1
    try:
        before = {p: signature(p) for p in candidates()}
        os.listdir(str(INBOX))
        FAILED.mkdir(parents=True, exist_ok=True)
    except PermissionError as e:
        log.error("macOS is blocking access to %s. Allow 'Note Garden' in System Settings > "
                  "Privacy & Security > Files & Folders", e.filename)
        return 1
    if not before:
        return 0
    time.sleep(SETTLE_SECONDS)
    for path, sig in before.items():
        try:
            if not path.exists() or signature(path) != sig or being_written(path):
                continue  # still copying or recording: next run
            if path.suffix.lower() in EXPORT:
                hold_export(path)
            else:
                process(path)
        except RetryLater as e:
            log.info("will retry %s (%s)", path.name, e)
        except Exception as e:
            log.exception("FAILED %s: %s", path.name, e)
            try:
                if path.exists():
                    shutil.move(str(path), str(free_path(FAILED, path.stem, path.suffix)))
            except Exception:
                log.exception("could not move %s to _failed", path.name)
    return 0


def job(name, run):
    """Run one background job and note the time if it finished cleanly (see health.py)."""
    code = run()
    if code == 0:
        import health
        health.beat(name)
    return code


if __name__ == "__main__":
    # every com.notegarden.* job uses the same Note Garden app, so none needs an extra permission
    which = os.environ.get("CAPTURE_JOB")
    if which == "youtube":
        import youtube_watch
        sys.exit(job("youtube", youtube_watch.main))
    if which == "voicememos":
        import voice_memos
        sys.exit(voice_memos.main(library=True))
    if which == "health":
        import health
        sys.exit(health.main())
    try:
        sys.exit(job("capture", main))
    except Exception:
        log.exception("run crashed")
        raise
