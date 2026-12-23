#!/bin/bash
# Note Garden installer. Safe to run again: it never overwrites a note.
#
#   ./install.sh                     ask what to set up
#   ./install.sh --vault-only        just the Obsidian vault (works on any Mac or Linux computer)
#   ./install.sh --all               vault + automatic capture (Mac only)
#   ./install.sh --vault "PATH"      put the vault somewhere else, or add to a vault you already have
#   ./install.sh --yes               don't ask, use the defaults
set -euo pipefail

REPO="paullnguyen/note-garden"
VAULT="$HOME/Documents/Note Garden"
BASE="${NOTE_GARDEN_HOME:-$HOME/.note-garden}"
ICLOUD="$HOME/Library/Mobile Documents/com~apple~CloudDocs"
MODE=""; YES=0; START_JOBS=1

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
stop() { printf '\n\033[31mStopped:\033[0m %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --vault-only) MODE=vault ;;
    --all) MODE=all ;;
    --vault) [ $# -gt 1 ] || stop "--vault needs a folder after it."; VAULT="$2"; shift ;;
    --yes|-y) YES=1 ;;
    --no-jobs) START_JOBS=0 ;;   # for testing: set everything up, start nothing
    --help|-h) echo "Options: --vault-only, --all, --vault \"PATH\", --yes. Details: https://github.com/$REPO"; exit 0 ;;
    *) stop "I don't know the option $1. Try --help." ;;
  esac
  shift
done
case "$VAULT" in "~/"*) VAULT="$HOME/${VAULT#\~/}" ;; /*) ;; *) VAULT="$PWD/$VAULT" ;; esac

ask() {  # ask "question" -> yes (default) or no
  [ "$YES" = 1 ] && return 0
  local a=""
  printf '\n%s [Y/n] ' "$1"
  read -r a < /dev/tty || stop "I can't ask questions here. Run again with --yes."
  case "$a" in [Nn]*) return 1 ;; *) return 0 ;; esac
}

# ---------------------------------------------------------------- the files

HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ ! -f "$HERE/vault/CLAUDE.md" ] || [ ! -f "$HERE/capture/process.py" ]; then
  say "Downloading Note Garden"
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$TMP" --strip-components 1 \
    || stop "the download didn't work. Check your internet and run this again."
  HERE="$TMP"; ok "downloaded"
fi

# ---------------------------------------------------------------- 1. the vault

say "1. Your vault"
echo "  Folder: $VAULT"
if [ -d "$VAULT" ] && [ -n "$(ls -A "$VAULT" 2>/dev/null)" ]; then
  echo "  This folder already has files. I'll only add what's missing. Nothing you have gets changed."
fi
ask "Set up the vault there?" || stop "nothing was changed. To pick another folder: ./install.sh --vault \"PATH\""

added=0; kept=0
while IFS= read -r -d '' f; do
  rel="${f#"$HERE/vault/"}"
  if [ -e "$VAULT/$rel" ]; then kept=$((kept + 1)); continue; fi
  mkdir -p "$VAULT/$(dirname "$rel")"
  cp "$f" "$VAULT/$rel"; added=$((added + 1))
done < <(find "$HERE/vault" -type f ! -name .DS_Store ! -name .gitkeep -print0)
while IFS= read -r -d '' d; do mkdir -p "$VAULT/${d#"$HERE/vault/"}"; done < <(find "$HERE/vault" -mindepth 1 -type d -print0)
ok "$added files added, $kept already there and left alone"

next_steps() {
  say "Done. What to do next"
  echo "  1. Obsidian: Open folder as vault, then pick: $VAULT"
  echo "  2. Claude Code: open that same folder and type  /setup"
  echo "  3. Then type  /file  to watch it sort the two example notes"
  [ "${1:-}" = capture ] && echo "  4. Put any photo, voice memo or PDF in: $DROP" \
    && echo "     A note shows up in 00 Inbox within a few minutes. If macOS asks for permission, click Allow."
  echo
  echo "  Stuck? https://github.com/$REPO/blob/main/docs/troubleshooting.md"
}

# ---------------------------------------------------------------- 2. automatic capture (Mac)

if [ "$(uname)" != Darwin ]; then
  [ "$MODE" = all ] && echo "  Automatic capture needs a Mac, so I set up the vault only."
  next_steps; exit 0
fi
if [ -z "$MODE" ]; then
  say "2. Automatic capture (optional)"
  echo "  Turns voice memos, photos, videos, PDFs and links into notes by itself."
  echo "  Needs about 3 GB and 10 to 20 minutes, mostly downloading. You can add it later."
  if ask "Set it up now?"; then MODE=all; else MODE=vault; fi
fi
[ "$MODE" = vault ] && { next_steps; exit 0; }

say "2. Automatic capture"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v brew >/dev/null; then
  echo '  You need Homebrew first. It is the usual free installer for Mac tools. Paste this, then run me again:'
  # shellcheck disable=SC2016
  echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  stop "Homebrew is missing. Your vault is ready to use either way."
fi
xcode-select -p >/dev/null 2>&1 || stop "Apple's command line tools are missing. Run  xcode-select --install  and then run me again."

for tool in whisper-cli:whisper-cpp ffmpeg:ffmpeg yt-dlp:yt-dlp; do
  if command -v "${tool%%:*}" >/dev/null; then ok "${tool%%:*} is already here"
  else echo "  Installing ${tool##*:}..."; brew install "${tool##*:}" || stop "Homebrew couldn't install ${tool##*:}."; fi
done

mkdir -p "$BASE/models"
cp "$HERE"/capture/*.py "$HERE"/capture/requirements*.txt "$HERE"/capture/launcher.c "$BASE/"
ok "scripts are in $BASE"

[ -x "$BASE/venv/bin/python" ] || /usr/bin/python3 -m venv "$BASE/venv"
"$BASE/venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$BASE/venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$BASE/requirements.txt" \
  || stop "the Python tools didn't install. Run me again, and if it still fails, open an issue with the text above."
ok "Python tools"

get_model() {  # name url sha256
  local f="$BASE/models/$1"
  if [ -f "$f" ] && [ "$(shasum -a 256 "$f" | cut -d' ' -f1)" = "$3" ]; then ok "$1 is already here"; return; fi
  echo "  Downloading $1..."
  curl -fL --progress-bar -C - -o "$f.part" "$2" || stop "the download was cut off. Run me again and it picks up where it left off."
  if [ "$(shasum -a 256 "$f.part" | cut -d' ' -f1)" != "$3" ]; then rm -f "$f.part"; stop "$1 arrived damaged, so I threw it away. Run me again."; fi
  mv "$f.part" "$f"; ok "$1"
}
get_model ggml-silero-v5.1.2.bin "https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v5.1.2.bin" \
  29940d98d42b91fbd05ce489f3ecf7c72f0a42f027e4875919a28fb4c04ea2cf
get_model ggml-large-v3-turbo.bin "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin" \
  1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69

if [ -f "$BASE/config.json" ]; then
  DROP="$("$BASE/venv/bin/python" -c 'import json,os,sys; print(os.path.expanduser(json.load(open(sys.argv[1]))["drop"]))' "$BASE/config.json")"
  ok "kept your settings in $BASE/config.json"
  echo "  (Capture still writes to the vault named in that file.)"
else
  if [ -d "$ICLOUD" ]; then DROP="$ICLOUD/Capture Drop"; else DROP="$HOME/Documents/Capture Drop"; fi
  DROP="${NOTE_GARDEN_DROP:-$DROP}"
  "$BASE/venv/bin/python" - "$BASE/config.json" "$VAULT" "$DROP" <<'PY'
import json, sys
out, vault, drop = sys.argv[1:]
json.dump({"vault": vault, "drop": drop, "archive": "~/Documents/Capture Archive",
           "staging": "~/Documents/Import Staging", "identify_songs": False},
          open(out, "w"), indent=2, ensure_ascii=False)
PY
  ok "settings are in $BASE/config.json"
fi
mkdir -p "$DROP"

APP="$BASE/Note Garden.app/Contents"
if [ ! -x "$APP/MacOS/note-garden" ]; then
  mkdir -p "$APP/MacOS"
  cat > "$APP/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.notegarden</string>
<key>CFBundleName</key><string>Note Garden</string>
<key>CFBundleExecutable</key><string>note-garden</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
<key>NSDocumentsFolderUsageDescription</key><string>Writes your capture notes into your vault and files the originals in Capture Archive.</string>
<key>NSFileProviderDomainUsageDescription</key><string>Reads the files you put in Capture Drop.</string>
</dict></plist>
PLIST
  cc -O2 -DPYTHON="\"$BASE/venv/bin/python\"" -DSCRIPT="\"$BASE/process.py\"" -o "$APP/MacOS/note-garden" "$BASE/launcher.c"
  codesign --force --sign - "$BASE/Note Garden.app" 2>/dev/null
fi
ok "Note Garden app (this is the name macOS shows when it asks for permission)"

if [ "$START_JOBS" = 1 ]; then
  "$BASE/venv/bin/python" "$BASE/jobs.py" on capture health || stop "the background job didn't start."
  ok "background job is on: it checks Capture Drop every 2 minutes"
fi
next_steps capture
