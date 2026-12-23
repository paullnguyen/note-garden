"""Copy the Obsidian vault onto a plugged-in card, then prove every file matches.

    ~/.note-garden/venv/bin/python ~/.note-garden/backup.py           use the card that's plugged in
    ~/.note-garden/venv/bin/python ~/.note-garden/backup.py --wait    wait for a card first
Only adds a new dated folder. Never erases, overwrites or formats anything.
"""
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import health
import process as cap

SKIP = {".DS_Store", ".git"}


def digest(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def listing(root):
    out = []
    for folder, dirs, files in os.walk(str(root)):
        dirs[:] = [d for d in dirs if d not in SKIP]
        out += [Path(folder, f).relative_to(root) for f in files if f not in SKIP and not f.startswith("._")]
    return sorted(out)


def backup(card):
    src = cap.VAULT
    files = listing(src)
    size = sum((src / f).stat().st_size for f in files)
    if shutil.disk_usage(str(card)).free < size * 1.2 + 50e6:
        return "STOPPED: not enough room on %s. Nothing was copied." % card.name
    name = "Vault backup " + datetime.now().strftime("%Y-%m-%d")
    dest = card / name
    n = 2
    while dest.exists():
        dest = card / ("%s (%d)" % (name, n))
        n += 1
    bad = files
    for _ in range(2):  # second pass catches notes edited during the copy
        for f in bad:
            try:
                (dest / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(str(src / f), str(dest / f))
            except OSError as e:
                print("could not copy %s: %s" % (f, e))
        os.sync()
        bad = [f for f in bad if not (dest / f).exists() or not (src / f).exists() or digest(src / f) != digest(dest / f)]
        if not bad:
            break
    copied = len(listing(dest))
    ok = not bad and copied == len(files)
    result = "%s: %d of %d files match, %.0f MB, in %s/%s" % (
        "VERIFIED" if ok else "PROBLEM", len(files) - len(bad), len(files), size / 1e6, card.name, dest.name)
    for f in bad[:20]:
        result += "\n  doesn't match: %s" % f
    if ok and "--test" not in sys.argv:
        state = json.loads(health.STATE.read_text()) if health.STATE.exists() else {}
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        state["drive"] = {"name": card.name, "seen": now}
        state["backup"] = now
        health.save(health.STATE, json.dumps(state, indent=2))
    return result


if __name__ == "__main__":
    paths = [a for a in sys.argv[1:] if not a.startswith("--")]
    card = paths[0] if paths else health.drive()
    while not card and "--wait" in sys.argv:
        time.sleep(10)
        card = health.drive()
    print(backup(Path("/Volumes") / card) if card else "No card is plugged in.")
