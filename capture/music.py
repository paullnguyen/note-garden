"""Names the song in a saved video.

Uses the platform's own data. If you turn on "identify_songs" in config.json (off
by default), a video with no named song has a 12-second clip fingerprinted, and the
fingerprint is sent to Shazam. The video itself is never sent. Never blocks the note."""
import asyncio
import logging
import re
import subprocess
from pathlib import Path

log = logging.getLogger("capture")
ORIGINAL = re.compile(r"^(original sound|sonido original|som original|son original|оригінальний звук|оригинальный звук|original audio|originalton)\b", re.I)


def _shazam(video, tmp):
    clip = Path(tmp) / "music-clip.wav"
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(video)], capture_output=True, text=True, timeout=30).stdout or 0)
    from shazamio import Shazam
    for start in sorted({0.0, max(0.0, min(dur - 12, dur * 0.3))}):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(start), "-t", "12", "-i", str(video),
                        "-vn", "-ac", "1", "-ar", "16000", str(clip)], check=True, timeout=60)
        result = asyncio.run(asyncio.wait_for(Shazam().recognize(str(clip)), 30))
        track = result.get("track")
        if track:
            return {"music_track": track.get("title"), "music_artist": track.get("subtitle"),
                    "music_genre": ((track.get("genres") or {}).get("primary") or "").lower() or None,
                    "music_source": "Shazam", "music_url": track.get("url")}
    return {"music_source": "Shazam, no match"}


def identify(info, video, tmp, shazam=False):
    """-> properties for the note. info: yt-dlp metadata; video: local file or None."""
    track, artist = (info.get("track") or "").strip(), (info.get("artist") or "").strip()
    props = {"music_track": track or None, "music_artist": artist or None,
             "original_sound": bool(ORIGINAL.match(track)) if track else None,
             "music_source": "platform" if track else None}
    if track and not props["original_sound"]:
        return props
    if not video or not shazam:
        return props
    try:
        props.update(_shazam(video, tmp))
    except Exception as e:
        log.warning("song not identified: %s", e)
    return props
