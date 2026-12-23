#!/bin/bash
# Removes the capture tool. Your vault, Capture Drop and Capture Archive are never touched.
set -euo pipefail
BASE="${NOTE_GARDEN_HOME:-$HOME/.note-garden}"
[ -f "$BASE/jobs.py" ] || { echo "The capture tool isn't installed at $BASE. Nothing to do."; exit 0; }
echo "This removes: $BASE"
echo "That includes the speech model, saved video frames, and your YouTube sign-in if you made one."
echo "Your notes, Capture Drop and Capture Archive stay where they are."
if [ "${1:-}" != "--yes" ]; then
  printf 'Go ahead? [y/N] '
  read -r a < /dev/tty
  case "$a" in [Yy]*) ;; *) echo "Nothing was changed."; exit 0 ;; esac
fi
/usr/bin/python3 "$BASE/jobs.py" off
rm -r "$BASE"
echo "Done. Homebrew tools stay, in case something else uses them. To remove those too:"
echo "  brew uninstall whisper-cpp ffmpeg yt-dlp"
