"""Batch-import saved posts from an Instagram or TikTok data export.

  venv/bin/python import_saves.py                     count everything waiting in Import Staging
  venv/bin/python import_saves.py EXPORT              count what's inside, change nothing
  venv/bin/python import_saves.py EXPORT --limit 5    import the 5 newest per platform
  venv/bin/python import_saves.py EXPORT --all        import everything not imported yet

EXPORT is the .zip or .json file. Only saved/favourited posts are read; messages,
likes and everything else in the export are ignored. Safe to stop and run again.
"""
import argparse
import html
import json
import os
import random
import re
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import process as cap

STATE = cap.BASE / "import_seen.json"
OUT = cap.INBOX / "Saved posts"
MAX_FILE = 200 * 1024 * 1024
IG = re.compile(r"https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:p|reel|reels|tv)/([\w-]+)")
TT = re.compile(r"https?://(?:[\w-]+\.)?tiktokv?\.com/[^\s\"'<>]*?(?:video|photo)/(\d+)")
log = cap.log


def local(ts):
    return datetime.fromtimestamp(ts) if ts and 9e8 < ts < 4e9 else None


def utc(text):
    try:
        return (datetime.strptime(text.strip()[:19], "%Y-%m-%d %H:%M:%S")
                .replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None))
    except ValueError:
        return None


def strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
    elif isinstance(node, str):
        yield node


def timestamps(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("timestamp", "timestamp_value") and isinstance(v, (int, float)):
                yield v
            else:
                yield from timestamps(v)
    elif isinstance(node, list):
        for v in node:
            yield from timestamps(v)


def fix(text):
    """Instagram exports write emoji and accents as mis-decoded latin-1."""
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def instagram_json(data):
    """One entry per post. A collection's name is an entry of its own, before its posts."""
    entries = data if isinstance(data, list) else [e for v in data.values() if isinstance(v, list) for e in v]
    collection = None
    for e in entries:
        links = [m for m in (IG.match(s) for s in strings(e)) if m]
        if not links:
            name = e.get("string_map_data", {}).get("Name", {}) if isinstance(e, dict) else {}
            if name.get("value"):
                collection = fix(name["value"])
            continue
        when = local(max(timestamps(e), default=0))
        for m in links:
            yield "instagram", m.group(1), m.group(0) + "/", when, collection


def tiktok_json(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k.lower() in ("favoritevideolist", "favorite videos list"):
                for e in v or []:
                    m = next((m for m in (TT.match(s) for s in strings(e)) if m), None)
                    if m:
                        when = next((d for d in map(utc, strings(e)) if d), None)
                        yield "tiktok", m.group(1), m.group(0) + "/", when, None
            else:
                yield from tiktok_json(v)


def parse(name, raw):
    """Posts found in one file of the export. File names decide what we look at."""
    base = name.lower().rsplit("/", 1)[-1]
    text = raw.decode("utf-8-sig", "replace")
    if base.endswith(".json"):
        data = json.loads(text)
        if "saved" in base:
            yield from instagram_json(data)
        else:
            yield from tiktok_json(data)
    elif base.endswith(".html") and "saved" in base:
        for m in IG.finditer(html.unescape(text)):
            yield "instagram", m.group(1), m.group(0) + "/", None, None
    elif base.endswith(".txt") and "favorite video" in base:
        when = None
        for line in text.splitlines():
            if line.lower().startswith("date:"):
                when = utc(line.split(":", 1)[1])
            m = TT.search(line)
            if m:
                yield "tiktok", m.group(1), m.group(0) + "/", when, None


def wanted(name):
    base = name.lower().rsplit("/", 1)[-1]
    return (("saved" in base and base.endswith((".json", ".html")))
            or (base.startswith("user_data") and base.endswith(".json"))
            or ("favorite video" in base and base.endswith(".txt")))


def read_export(path):
    found = {}
    if zipfile.is_zipfile(str(path)):
        with zipfile.ZipFile(str(path)) as z:  # read in memory, never unpacked
            files = [(i.filename, z.read(i)) for i in z.infolist()
                     if wanted(i.filename) and i.file_size < MAX_FILE]
    else:
        files = [(path.name, path.read_bytes())]
    for name, raw in files:
        for platform, pid, url, when, collection in parse(name, raw):
            old = found.get((platform, pid))
            if old:  # the same post is listed once overall and again per collection
                old["when"] = old["when"] or when
                if collection and collection not in old["collections"]:
                    old["collections"].append(collection)
            else:
                found[(platform, pid)] = {"platform": platform, "id": pid, "url": url, "when": when,
                                          "collections": [collection] if collection else []}
    return sorted(found.values(), key=lambda p: p["when"] or datetime.min, reverse=True), [f[0] for f in files]


def save(state):
    tmp = STATE.with_name(STATE.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(str(tmp), str(STATE))


def import_one(post, export_name):
    with tempfile.TemporaryDirectory(prefix="saves-") as t:
        extra = {"collection": ", ".join(post["collections"]), "original_file": export_name}
        raw = cap.link_note(post["url"], post["when"], Path(t), extra)
        raw["props"]["created"] = raw["props"]["created"] or datetime.now()
        made = []
        try:
            return cap.write_note(OUT, raw, made), raw["props"]
        except BaseException:
            cap.undo(made)
            raise


def count(export):
    posts, files = export
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    print("read:", files or "no saved-posts file in this export")
    for platform in ("instagram", "tiktok"):
        mine = [p for p in posts if p["platform"] == platform]
        dates = [p["when"] for p in mine if p["when"]]
        print("%s: %d saved, %d already imported%s" % (
            platform, len(mine), sum("%s:%s" % (platform, p["id"]) in state for p in mine),
            ", %s to %s" % (min(dates).date(), max(dates).date()) if dates else ""))
    return state


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("export", type=Path, nargs="?")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--pause", type=float, default=8, help="seconds between posts")
    a = ap.parse_args()
    if a.export is None:  # count only: importing always needs a named file
        if a.limit or a.all:
            ap.error("name the export file to import")
        waiting = [f for d in ("Instagram", "TikTok") for f in sorted((cap.STAGING / d).glob("*"))
                   if f.suffix.lower() in (".zip", ".json")]
        waiting += [f for f in sorted(cap.DROP.glob("*.zip"))]
        for f in waiting:
            print("==", f.name)
            count(read_export(f))
        print("%d export(s) waiting" % len(waiting))
        return
    posts, files = read_export(a.export)
    state = count((posts, files))
    if not (a.limit or a.all):
        return
    cap.setup_log()
    OUT.mkdir(parents=True, exist_ok=True)
    done, blocked = {}, {}
    for p in posts:
        key, platform = "%s:%s" % (p["platform"], p["id"]), p["platform"]
        if key in state or (a.limit and done.get(platform, 0) >= a.limit) or blocked.get(platform, 0) >= 5:
            continue
        try:
            note, meta = import_one(p, a.export.name)
        except cap.RetryLater:
            print("offline, stopping. Run again to continue.")
            break
        except Exception as e:
            log.exception("import failed, will retry next time: %s", p["url"])
            print("FAILED", p["url"], str(e)[:150])
            blocked[platform] = blocked.get(platform, 0) + 1
            continue
        problem = meta.get("fetch_error") or ""
        state[key] = {"note": note.name, "problem": problem}
        save(state)
        done[platform] = done.get(platform, 0) + 1
        # 5 rate-limit answers in a row: stop this platform instead of hammering it
        limited = re.search(r"rate.?limit|429|login required|cookies", problem, re.I)
        blocked[platform] = blocked.get(platform, 0) + 1 if limited else 0
        if blocked[platform] >= 5:
            print("%s stopped answering, pausing it. Try again in a few hours." % platform)
        print("OK " if not problem else "LINK ONLY ", note.name, "|", problem[:140])
        log.info("import %s -> %s", p["url"], note.name)
        time.sleep(a.pause * random.uniform(0.7, 1.5))
    print("imported:", done)


if __name__ == "__main__":
    main()
