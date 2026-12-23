"""Key frames from a video, kept outside the vault in frames/<id>/, next to this script.

12 frames: one per twelfth of the video, at that stretch's biggest scene change.
sheet.jpg shows 6 of them in one picture (quick look); deep.jpg shows all 12.
"""
import re
import shutil
from pathlib import Path

import process as cap

ROOT = cap.BASE / "frames"


def scene_times(video, seconds, n):
    p = cap.run(["ffmpeg", "-nostdin", "-v", "error", "-i", video, "-an", "-vf",
                 "fps=2,scale=160:-2,select='gte(scene,0)',metadata=print:file=-", "-f", "null", "-"],
                check=False)
    points = [(float(t), float(s)) for t, s in re.findall(
        r"pts_time:([\d.]+)\s*\n(?:.*\n)*?lavfi\.scene_score=([\d.]+)", p.out)]
    times = []
    for i in range(n):
        lo, hi = seconds * i / n, seconds * (i + 1) / n
        here = [(s, t) for t, s in points if lo <= t < hi]
        best = max(here) if here else (0, 0)
        # a little after the cut, so the new shot has settled; mid-stretch when nothing changes
        times.append(min(best[1] + 0.3, seconds - 0.1) if best[0] > 0.08 else (lo + hi) / 2)
    return times


def extract(video, item_id, n=12):
    """Save frames and sheets; return the text seen on screen, each line once."""
    from PIL import Image
    from ocrmac import ocrmac

    info = cap.probe(video)
    if not any(s.get("codec_type") == "video" for s in info.get("streams", [])):
        return ""
    seconds = float(info["format"].get("duration") or 0)
    if seconds < 0.5:
        return ""
    folder = ROOT / item_id
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for i, t in enumerate(scene_times(video, seconds, n), 1):
        out = folder / ("%02d.jpg" % i)
        # text is read from a full-size copy, which is deleted below;
        # the frame that stays is 540 px wide to save space
        full = folder / "full" / ("%02d.jpg" % i)
        full.parent.mkdir(exist_ok=True)
        cap.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", video,
                 "-frames:v", "1", "-vf", "scale='min(1080,iw)':-2", "-q:v", "3", full], check=False)
        if full.exists():
            cap.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", full,
                     "-vf", "scale='min(540,iw)':-2", "-q:v", "8", out], check=False)
        if out.exists():
            files.append(full if full.exists() else out)
    seen, lines = set(), []
    for f in files:
        with Image.open(str(f)) as im:
            for text, sure, _ in ocrmac.OCR(im.convert("RGB"), recognition_level="accurate").recognize():
                key = re.sub(r"\W", "", text.lower())
                if sure >= 0.4 and len(key) > 2 and key not in seen:
                    seen.add(key)
                    lines.append(text.strip())
    sheet(files[::2], folder / "sheet.jpg", 3)
    sheet(files, folder / "deep.jpg", 4)
    shutil.rmtree(str(folder / "full"), ignore_errors=True)
    return "\n".join(lines)


def sheet(files, out, across):
    from PIL import Image
    pics = [Image.open(str(f)).convert("RGB") for f in files]
    if not pics:
        return
    w = 420
    h = int(w * pics[0].height / pics[0].width)
    page = Image.new("RGB", (w * across, h * -(-len(pics) // across)), "white")
    for i, p in enumerate(pics):
        page.paste(p.resize((w, h)), (w * (i % across), h * (i // across)))
    page.save(str(out), quality=80)
