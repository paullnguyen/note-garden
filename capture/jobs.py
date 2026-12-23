"""Switch the background jobs on or off. macOS runs them; nothing else stays open.

  venv/bin/python jobs.py on capture health     start these jobs
  venv/bin/python jobs.py on youtube            start the YouTube check (after youtube_auth.py)
  venv/bin/python jobs.py off                   stop and remove every Note Garden job
"""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
AGENTS = Path.home() / "Library/LaunchAgents"
PREFIX = "com.notegarden"
APP = BASE / "Note Garden.app/Contents/MacOS/note-garden"
WHEN = {
    "capture": {"StartInterval": 120},
    "health": {"StartCalendarInterval": [{"Minute": 10}, {"Minute": 40}]},
    "youtube": {"StartInterval": 900},
}


def plist(name):
    env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"}
    if name != "capture":
        env["CAPTURE_JOB"] = name
    return dict(Label="%s.%s" % (PREFIX, name), ProgramArguments=[str(APP)], EnvironmentVariables=env,
                AssociatedBundleIdentifiers=PREFIX, RunAtLoad=True, ProcessType="Standard",
                StandardOutPath=str(BASE / "launchd.log"), StandardErrorPath=str(BASE / "launchd.log"), **WHEN[name])


def off(name):
    label = "%s.%s" % (PREFIX, name)
    subprocess.call(["launchctl", "bootout", "gui/%d/%s" % (os.getuid(), label)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    f = AGENTS / (label + ".plist")
    if f.exists():
        f.unlink()


def on(name):
    off(name)
    AGENTS.mkdir(parents=True, exist_ok=True)
    f = AGENTS / ("%s.%s.plist" % (PREFIX, name))
    with open(str(f), "wb") as out:
        plistlib.dump(plist(name), out)
    return subprocess.call(["launchctl", "bootstrap", "gui/%d" % os.getuid(), str(f)])


def main(args):
    names = args[1:] or list(WHEN)
    if not args or args[0] not in ("on", "off") or any(n not in WHEN for n in names) or args == ["on"]:
        print(__doc__)
        return 2
    bad = 0
    for n in names:
        if args[0] == "off":
            off(n)
        elif on(n):
            print("macOS didn't start the %s job. Log out and back in, then try again." % n)
            bad = 1
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
