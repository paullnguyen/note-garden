"""Checks that the note tool is alive. Writes "00 Inbox/_Health.md" and a status line for the iPhone.

Runs twice an hour, and right after the Mac wakes up. The note is rewritten once a day, or sooner when a problem starts or clears.
On demand:  ~/.note-garden/venv/bin/python ~/.note-garden/health.py --now
Reads only; the two files it writes are its own.
"""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import jobs
import process as cap

NOTE = cap.INBOX / "_Health.md"
STATUS = cap.DROP / "_health/status.txt"  # read by the iPhone Shortcut
STATE = cap.BASE / "health.json"
BEATS = cap.BASE / "last_ok"  # process.py touches a file here after every clean run
JOBS = {"capture": ("Capture Drop", 1)}  # hours before it counts as stuck
if (cap.BASE / "youtube_token.json").exists():  # only watched once you've switched it on
    JOBS["youtube"] = ("YouTube check", 6)
DISK_RED, DISK_YELLOW = 10, 20  # GB free
NAMES = {"saved-post": "saved posts", "voice": "voice memos", "photo": "photos", "video": "videos",
         "link": "links", "stream": "streams", "expression": "expressions", "note": "notes", "doc": "docs"}


def beat(job):
    BEATS.mkdir(exist_ok=True)
    (BEATS / job).touch()


def ago(t, now):
    m = max(0, int((now - t).total_seconds() // 60))
    return "just now" if m < 2 else "%d min ago" % m if m < 60 else "%d h ago" % (m // 60) if m < 2880 \
        else "%d days ago" % (m // 1440)


def last_ok(job):
    f = BEATS / job
    return datetime.fromtimestamp(f.stat().st_mtime) if f.exists() else None


def running(job):
    out = subprocess.run(["launchctl", "list"], stdout=subprocess.PIPE, universal_newlines=True).stdout
    m = re.search(r"^(\S+)\t\S+\t%s\.%s$" % (re.escape(jobs.PREFIX), job), out, re.M)
    return None if not m else m.group(1) != "-"  # None = not installed


def stuck(job, now):
    state = running(job)
    if state is None:
        return "isn't switched on"
    t = last_ok(job)
    if state or (t and now - t < timedelta(hours=JOBS[job][1])):
        return ""
    return "hasn't run cleanly since %s" % ("%s" % t.strftime("%b %-d, %H:%M") if t else "setup")


def failures():
    """Files that could not be read, with the reason from the log."""
    if not cap.FAILED.is_dir():
        return []
    logged = cap.LOG.read_text(encoding="utf-8", errors="replace") if cap.LOG.exists() else ""
    out = []
    for f in sorted(cap.FAILED.iterdir()):
        if f.name.startswith("."):
            continue
        stem = re.sub(r" \(?\d+\)?$", "", f.stem)
        why = re.findall(r"FAILED %s[^:\n]*: (.+)" % re.escape(stem), logged)
        out.append((f.name, why[-1][:120] if why else "reason not logged"))
    return out


def unread(now):
    """Files in Capture Drop of a kind the tool can't read. They used to be skipped without a word."""
    known = cap.AUDIO | cap.VIDEO | cap.IMAGE | cap.LINK | cap.EXPORT | cap.DOC
    return [f.name for f in sorted(cap.DROP.iterdir())
            if f.is_file() and not f.name.startswith(".") and f.suffix.lower() not in known
            and now.timestamp() - f.stat().st_mtime > 600] if cap.DROP.is_dir() else []


def notes(now):
    """(items captured in the last 24 hours by type, raw count, waiting-for-approval count)"""
    new, raw, waiting = {}, 0, 0
    for root, dirs, files in os.walk(str(cap.VAULT)):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_")) and d not in ("System", "Capture tests")]
        for n in files:
            if not n.endswith(".md") or n.startswith("_"):
                continue
            with open(os.path.join(root, n), encoding="utf-8", errors="replace") as f:
                head = f.read(3000)
            if not head.startswith("---"):
                continue
            p = dict(re.findall(r"^(type|captured|status): *\"?([^\"\n]+)", head.split("\n---", 1)[0], re.M))
            if root.startswith(str(cap.INBOX)):
                raw += p.get("status") == "raw"
                waiting += p.get("status") == "proposed"
            try:
                t = datetime.strptime(p.get("captured", "")[:16], "%Y-%m-%dT%H:%M")
            except ValueError:
                continue
            if timedelta(0) <= now - t <= timedelta(hours=24):
                new[p.get("type", "other")] = new.get(p.get("type", "other"), 0) + 1
    return new, raw, waiting


def staging():
    out = []
    for d in sorted(cap.STAGING.iterdir()) if cap.STAGING.is_dir() else []:
        if not d.is_dir() or d.name.startswith((".", "_")):
            continue
        if d.name == "Voice Memos":
            n = len(list(d.glob("_audio/*.m4a")))
            done = len(list(d.glob("_transcripts/*.json")))
            out.append((d.name, n - done, "left to transcribe" if n else ""))
        else:
            out.append((d.name, sum(1 for f in d.rglob("*") if f.is_file() and not f.name.startswith((".", "_"))
                                    and "attachments" not in f.parts), "files"))
    return [x for x in out if x[1]]


def drive():
    """Name of a plugged-in card or external drive. Installer disk images don't count."""
    for v in Path("/Volumes").iterdir():
        p = subprocess.run(["diskutil", "info", "-plist", str(v)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            i = plistlib.loads(p.stdout)
        except Exception:
            continue
        if i.get("RemovableMediaOrExternalDevice") and i.get("BusProtocol") != "Disk Image":
            return v.name
    return ""


def look(now):
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    red, yellow, r = [], [], {}
    r["jobs"] = {}
    for job, (name, _) in JOBS.items():
        bad = stuck(job, now)
        r["jobs"][name] = (last_ok(job), bad)
        if bad:
            red.append("%s %s" % (name, bad))
    r["failed"] = failures()
    if r["failed"]:
        red.append("%d file%s couldn't be read" % (len(r["failed"]), "s" * (len(r["failed"]) != 1)))
    r["unread"] = unread(now)
    if r["unread"]:
        yellow.append("%d file%s in Capture Drop of a kind I can't read yet"
                      % (len(r["unread"]), "s" * (len(r["unread"]) != 1)))
    r["free"] = shutil.disk_usage(str(cap.HOME)).free / 1e9
    if r["free"] < DISK_RED:
        red.append("only %.0f GB free on the Mac" % r["free"])
    elif r["free"] < DISK_YELLOW:
        yellow.append("%.0f GB free on the Mac" % r["free"])
    r["new"], r["raw"], r["waiting"] = notes(now)
    r["staging"] = staging()
    d = drive()
    if d:
        state["drive"] = {"name": d, "seen": now.strftime("%Y-%m-%d %H:%M")}
    r["drive"] = state.get("drive")
    r["backup"] = state.get("backup") and datetime.strptime(state["backup"], "%Y-%m-%d %H:%M")  # set by backup.py
    if not r["backup"]:
        yellow.append("no checked backup yet")
    elif now - r["backup"] > timedelta(days=14):
        yellow.append("last backup was %s" % ago(r["backup"], now))
    r["red"], r["yellow"] = red, yellow
    return r, state


def page(r, now):
    color, word, list_ = ("🔴", "Needs a fix", r["red"] + r["yellow"]) if r["red"] else \
        ("🟡", "Working, with a heads-up", r["yellow"]) if r["yellow"] else ("🟢", "All good", [])
    o = ["---", "type: system", "updated: %s" % now.strftime("%Y-%m-%dT%H:%M"), "---", "",
         "# %s %s" % (color, word + (": " + "; ".join(list_) if list_ else "")), "",
         "*Checked %s*" % now.strftime("%b %-d, %H:%M"), ""]
    new = ", ".join("%d %s" % (n, NAMES.get(t, t)) for t, n in sorted(r["new"].items(), key=lambda x: -x[1]))
    o += ["| | |", "|---|---|", "| **New in the last 24 hours** | %s |" % (new or "Nothing")]
    o.append("| **Inbox** | %d new, %d waiting for your OK |" % (r["raw"], r["waiting"]))
    o.append("| **Held for import** | %s |" % (", ".join("%s: %d %s" % x for x in r["staging"]) or "Nothing"))
    for name, (t, bad) in r["jobs"].items():
        o.append("| **%s** | %s |" % (name, "⚠️ " + bad if bad else "Last clean run %s" % (ago(t, now) if t else "now")))
    o.append("| **Space on the Mac** | %.0f GB free |" % r["free"])
    dr = r["drive"]
    o.append("| **Last checked backup** | %s |" % (r["backup"].strftime("%b %-d, %H:%M") if r["backup"] else "None yet"))
    o.append("| **Backup drive** | %s |" % ("%s, last plugged in %s" % (
        dr["name"].replace("|", " "), ago(datetime.strptime(dr["seen"], "%Y-%m-%d %H:%M"), now)) if dr else "Not seen yet"))
    if r["failed"]:
        o += ["", "## Couldn't be read", ""] + ["- `%s`: %s" % x for x in r["failed"]] + [
            "", "The files are safe in `Capture Drop/_failed`."]
    if r["unread"]:
        o += ["", "## In Capture Drop, not readable yet", ""] + ["- `%s`" % n for n in r["unread"]]
    return "\n".join(o) + "\n"


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / (".%s.tmp" % path.name)
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def main(force=False):
    cap.setup_log()
    now = datetime.now()
    if not force and any(stuck(j, now) for j in JOBS):
        time.sleep(240)  # the Mac may have just woken up: give the jobs a chance first
        now = datetime.now()
    r, state = look(now)
    save(STATUS, ("PROBLEM: " + "; ".join(r["red"]) if r["red"] else "OK " + now.strftime("%Y-%m-%d")) + "\n")
    if force or state.get("day") != now.strftime("%Y-%m-%d") or state.get("red") != r["red"] or not NOTE.exists():
        save(NOTE, page(r, now))
        state.update(day=now.strftime("%Y-%m-%d"), red=r["red"])
    save(STATE, json.dumps(state, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(force="--now" in sys.argv))
