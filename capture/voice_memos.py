"""Voice memo backlog: transcribe, flag and group in Import Staging. The vault is never touched.

  venv/bin/python voice_memos.py            memos dragged into Import Staging/Voice Memos
  venv/bin/python voice_memos.py --backlog  memos copied from the Voice Memos library
  CAPTURE_JOB=voicememos (Note Garden app) makes that copy; only this step needs
                                            Full Disk Access for Note Garden

The Voice Memos app is only ever read. Safe to stop and run again: finished memos are kept.
"""
import difflib
import fcntl
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import process as cap

ROOT = cap.STAGING / "Voice Memos"
OUT = ROOT / "_transcripts"
AUDIO = ROOT / "_audio"          # private copies, so Full Disk Access can be switched off again
MANIFEST = ROOT / "_library.json"
PROPOSAL = ROOT / "_proposal.md"
EXCLUDE = cap.BASE / "import_exclude.json"
LIBRARY = cap.HOME / "Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings"
TYPES = cap.AUDIO | {".qta"}
MAX_GAP = timedelta(minutes=15)
log = cap.log


def excluded(title):
    words = json.loads(EXCLUDE.read_text()).get("titles_containing", []) if EXCLUDE.exists() else []
    return any(w in (title or "").lower() for w in words)


def tags(path):
    info = cap.probe(path)
    t = dict(info.get("format", {}).get("tags", {}))
    for s in info.get("streams", []):
        for k, v in s.get("tags", {}).items():
            t.setdefault(k, v)
    return info, {k.lower(): v for k, v in t.items()}


def from_library():
    """Title, folder, date and length from a private copy of the Voice Memos database."""
    with tempfile.TemporaryDirectory(prefix="memos-") as t:
        for name in ("CloudRecordings.db", "CloudRecordings.db-wal", "CloudRecordings.db-shm"):
            if (LIBRARY / name).exists():
                shutil.copyfile(str(LIBRARY / name), str(Path(t) / name))
        db = sqlite3.connect(str(Path(t) / "CloudRecordings.db"))
        db.row_factory = sqlite3.Row
        cols = {r[1] for r in db.execute("pragma table_info(ZCLOUDRECORDING)")}
        rows = [dict(r) for r in db.execute("select * from ZCLOUDRECORDING")]
        folders = {}
        if "ZFOLDER" in cols:
            folders = {r["Z_PK"]: dict(r).get("ZENCRYPTEDNAME") or dict(r).get("ZNAME")
                       for r in db.execute("select * from ZFOLDER")}
        print("columns:", " ".join(sorted(cols)))
        db.close()
    memos, deleted = [], 0
    for r in rows:
        if r.get("ZEVICTIONDATE"):
            deleted += 1  # in Recently Deleted: leave alone
            continue
        if not r.get("ZPATH"):
            continue
        start = datetime.fromtimestamp((r.get("ZDATE") or 0) + 978307200)
        memos.append({"path": LIBRARY / Path(r["ZPATH"]).name, "start": start,
                      "title": r.get("ZENCRYPTEDTITLE") or r.get("ZCUSTOMLABEL") or "",
                      "seconds": r.get("ZDURATION") or 0, "folder": folders.get(r.get("ZFOLDER")) or "",
                      "id": r.get("ZUNIQUEID") or Path(r["ZPATH"]).stem})
    print("library: %d memos, %d in Recently Deleted (skipped)" % (len(memos), deleted))
    return memos


def from_folder(folder=None):
    memos = []
    for f in sorted((folder or ROOT).iterdir()):
        if f.suffix.lower() not in TYPES or f.name.startswith("."):
            continue
        info, t = tags(f)
        memos.append({"path": f, "start": cap.recorded_date(f, info), "title": t.get("title") or f.stem,
                      "seconds": float(info["format"].get("duration") or 0), "folder": "",
                      "id": t.get("voice-memo-uuid") or f.stem})
    return memos


def copy_library(memos):
    AUDIO.mkdir(parents=True, exist_ok=True)
    rows = []
    for m in memos:
        dest = AUDIO / m["path"].name
        if not dest.exists() or dest.stat().st_size != m["path"].stat().st_size:
            part = dest.with_name(dest.name + ".part")
            shutil.copyfile(str(m["path"]), str(part))
            os.replace(str(part), str(dest))
        rows.append(dict(m, path=str(dest), start=m["start"].isoformat()))
    MANIFEST.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("copied %d memos to %s" % (len(rows), AUDIO))


def from_manifest():
    return [dict(m, path=Path(m["path"]), start=datetime.fromisoformat(m["start"]))
            for m in json.loads(MANIFEST.read_text(encoding="utf-8"))]


def wait_for_power():
    """Run on battery down to 25%, then wait for the charger."""
    told = False
    while True:
        out = cap.run(["pmset", "-g", "batt"], check=False).out
        level = re.search(r"(\d+)%", out)
        if "Battery Power" not in out or not level or int(level.group(1)) > 25:
            return
        if not told:
            print("%s paused at %s%%: waiting for the charger" % (
                datetime.now().strftime("%H:%M"), level.group(1)), flush=True)
            told = True
        time.sleep(30)


def already_captured():
    """Memos that already went through Capture Drop: id -> file name in the archive."""
    done = {}
    for f in cap.ARCHIVE.glob("*/*"):
        if f.suffix.lower() in TYPES:
            try:
                done[tags(f)[1].get("voice-memo-uuid") or f.stem] = f.name
            except RuntimeError:
                pass
    return done


def flags(text, seconds):
    words = len(text.split())
    if not words:
        return "empty: no speech"
    if seconds < 5:
        return "likely false: under 5 seconds"
    if words < 4:
        return "likely false: %d word(s)" % words
    if seconds > 30 and words / (seconds / 60) < 8:
        return "mostly noise or silence: %d words in %s" % (words, cap.hms(seconds))
    return ""


def transcribe_all(memos):
    OUT.mkdir(parents=True, exist_ok=True)
    captured, done = already_captured(), []
    for n, m in enumerate(sorted(memos, key=lambda m: m["start"]), 1):
        if excluded(m["title"]):
            print("left out:", m["title"])
            continue
        key = re.sub(r"[^\w-]", "_", m["id"])
        side = OUT / (key + ".json")
        if side.exists():
            done.append(json.loads(side.read_text(encoding="utf-8")))
            continue
        try:
            wait_for_power()
            with tempfile.TemporaryDirectory(prefix="memo-") as t:
                text = cap.transcribe(m["path"], Path(t))
        except Exception as e:
            log.exception("voice memo failed: %s", m["title"])
            print("FAILED %s: %s" % (m["title"], str(e)[:120]))
            continue
        rec = {"id": m["id"], "title": m["title"], "folder": m["folder"], "file": m["path"].name,
               "start": m["start"].isoformat(), "seconds": round(m["seconds"], 1), "text": text,
               "flag": flags(text, m["seconds"]), "captured": captured.get(m["id"], "")}
        cap_tmp = side.with_suffix(".tmp")
        cap_tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(str(cap_tmp), str(side))
        (OUT / ("%s %s.txt" % (cap.stamp(m["start"]), key[:8]))).write_text(text + "\n", encoding="utf-8")
        print("%d/%d %s %s" % (n, len(memos), cap.stamp(m["start"]), rec["flag"] or "ok"), flush=True)
        done.append(rec)
    return sorted(done, key=lambda r: r["start"])


STOP = set("the a an and or but so of to in on at it is i you we he she they that this was be have "
           "like just know yeah with for my your me do not don't it's i'm what if are as there".split())
OPENER = re.compile(r"^(and|but|so|or|because|then|also|anyway|okay so|ok so|where was i|as i was|"
                    r"continuing|back to|like i said|part two|part 2)\b", re.I)
DANGLING = re.compile(r"\b(and|but|so|or|because|the|a|to|of|with|like|then|that|if|my|for)[,.…\s]*$", re.I)


def base(title):
    return re.sub(r"[\s\d()]+$", "", title).strip().lower()


def link(a, b):
    """(score, reasons) that memo b continues memo a, or None."""
    if a["flag"] or b["flag"]:
        return None
    gap = datetime.fromisoformat(b["start"]) - (datetime.fromisoformat(a["start"])
                                               + timedelta(seconds=a["seconds"]))
    if not timedelta(seconds=-30) <= gap <= MAX_GAP:
        return None
    score, why = 1, ["starts %d min after the first ends" % max(0, round(gap.total_seconds() / 60))]
    if gap <= timedelta(minutes=2):
        score += 2
    place = base(a["title"])
    if place and place == base(b["title"]) and place not in ("new recording", "recording"):
        score += 1
        why.append("same place or name")
    if DANGLING.search(a["text"]) or not re.search(r"[.!?…\"]\s*$", a["text"]):
        score += 2
        why.append("the first stops mid-sentence")
    if OPENER.search(b["text"]) or b["text"][:1].islower():
        score += 1
        why.append("the second picks up mid-thought")

    def topic(text):
        return {w for w in re.findall(r"[a-z']{4,}", text.lower()) if w not in STOP}
    end, begin = topic(" ".join(a["text"].split()[-250:])), topic(" ".join(b["text"].split()[:250]))
    shared = len(end & begin) / max(1, min(len(end), len(begin)))
    if shared >= 0.25:
        score += 1
        why.append("similar words")
    return score, why


def group(recs):
    groups = []
    live = [r for r in recs if not r["flag"]]
    for r in live:
        l = link(groups[-1]["memos"][-1], r) if groups else None
        if l and l[0] >= 2:
            groups[-1]["memos"].append(r)
            groups[-1]["links"].append(l)
        else:
            groups.append({"memos": [r], "links": []})
    return groups


def confidence(links):
    low = min(s for s, _ in links)
    return "high" if low >= 5 else "medium" if low >= 3 else "low"


def propose(recs):
    """Draft proposal. Claude fills in titles and summaries after reading the transcripts."""
    groups, flagged = group(recs), [r for r in recs if r["flag"]]
    lines = ["# Voice memo proposal", "", "Nothing has been moved, merged or deleted.", "",
             "%d memos, %s total. %d with speech, %d empty or false, %d suggested merges." % (
                 len(recs), cap.hms(sum(r["seconds"] for r in recs)), len(recs) - len(flagged),
                 len(flagged), sum(len(g["memos"]) > 1 for g in groups)), "", "## Memos and merges", ""]
    for n, g in enumerate(groups, 1):
        first = g["memos"][0]
        lines += ["### %d. %s" % (n, cap.first_words(first["text"], "untitled", 8)), "",
                  "- **Proposed title:** TODO", "- **Summary:** TODO"]
        if g["links"]:
            lines.append("- **Merge %d memos:** %s confidence (%s)" % (
                len(g["memos"]), confidence(g["links"]), "; ".join(", ".join(w) for _, w in g["links"])))
        for r in g["memos"]:
            lines.append("- %s · %s · was \"%s\"%s · `%s`" % (
                cap.stamp(datetime.fromisoformat(r["start"])), cap.hms(r["seconds"]), r["title"],
                " · already in Inbox" if r["captured"] else "", re.sub(r"[^\w-]", "_", r["id"])))
        lines.append("")
    lines += ["## Empty or false", ""] + ["- %s · %s · \"%s\" · %s" % (
        cap.stamp(datetime.fromisoformat(r["start"])), cap.hms(r["seconds"]), r["title"], r["flag"])
        for r in flagged]
    target = PROPOSAL if not PROPOSAL.exists() else cap.free_path(ROOT, "_proposal", ".md")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", target)


def main(library=False):
    cap.setup_log()
    ROOT.mkdir(parents=True, exist_ok=True)
    if library:
        sys.stdout = open(str(ROOT / "_progress.txt"), "w", buffering=1)
    lock = open(str(cap.BASE / "voice_memos.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("already running")
        return 1
    try:
        memos = (from_library() if library else
                 from_manifest() if "--backlog" in sys.argv else from_folder())
    except PermissionError:
        print("macOS is blocking the Voice Memos library. Note Garden needs Full Disk Access.")
        log.error("Voice Memos library is blocked: Note Garden needs Full Disk Access")
        return 1
    total = sum(m["seconds"] for m in memos)
    print("%d memos, %s of audio" % (len(memos), cap.hms(total)))
    if memos:
        there = [m["path"].stat() for m in memos if m["path"].exists()]
        waiting = sum(bool(getattr(st, "st_flags", 0) & cap.SF_DATALESS) for st in there)
        print("%s to %s; %d audio files missing, %d still in iCloud only, %.1f GB" % (
            min(m["start"] for m in memos).date(), max(m["start"] for m in memos).date(),
            len(memos) - len(there), waiting, sum(st.st_size for st in there) / 1e9))
    if os.environ.get("CAPTURE_COUNT"):
        for m in sorted(memos, key=lambda m: m["start"]):
            print("%s | %s | %s | %s | %s" % (cap.stamp(m["start"]), cap.hms(m["seconds"]), m["title"],
                                              m["folder"], m["path"].suffix))
    if "--count" in sys.argv or os.environ.get("CAPTURE_COUNT"):
        return 0
    if library:
        copy_library(memos)
        return 0
    if memos:
        # keep the Mac awake only while this runs, and only on the charger
        subprocess.Popen(["caffeinate", "-s", "-w", str(os.getpid())])
        propose(transcribe_all(memos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
