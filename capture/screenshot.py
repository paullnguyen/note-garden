"""Tell screenshots from camera photos, and split phone clutter from the words that matter.

The Mac only reads text. Claude looks at the picture later, so every photo note is
marked needs_visual_read and gets a plain provisional title until then.
"""
import re

APPS = {  # words that only show up in that app's buttons and menus
    "instagram": r"^your story$|original audio|^reels\b|^reels friends|^follow$|^followed by |^suggested for you$|^send message$",
    "tiktok": r"^for you$|^following$|^inbox$|^add comment\b.*tiktok|^find similar$",
    "youtube": r"^subscribe$|^shorts$|\bsubscribers$|^up next$",
    "pinterest": r"^more like this$|^visit site$|^more to explore$",
}
CHROME = re.compile(
    r"^(your story|follow(ing)?|reels( friends)?|friends|add comment\.*|reply\.*|send message\.*|share|save|like|ad|"
    r"sponsored|see translation|original audio|for you|inbox|profile|home|search|shop|messages?|"
    r"\d+ (second|minute|hour|day|week)s? ago|(a )?followed by .*|\d+/\d+|[=+\-•·|<>©@&\W]+|"
    r"(5g\+?|5guc|lte|wi-?fi|4g))$", re.I)
COUNT = re.compile(r"^[©®°\W]*\d[\d.,]*\s?[km]?[\W]*(\s+\d[\d.,]*\s?[km]?)*[\W]*$", re.I)
STATUS = 0.055  # the strip with the clock and battery, as a share of the screen height


def is_screenshot(comment, maker, size, lines):
    """(True/False, how we know). iPhones write "Screenshot" into the file; the rest is a fallback."""
    if isinstance(comment, bytes):
        comment = comment.decode("ascii", "ignore")
    if "screenshot" in str(comment or "").lower():
        return True, "marked by the iPhone"
    if maker:
        return False, "camera details in the file"
    w, h = size
    clock = any(top < STATUS and re.match(r"^\d{1,2}:\d\d", t) for t, top, left in lines)
    if h > w * 1.7 and clock:
        return True, "clock at the top (guess)"
    return False, "no camera details (guess)"


def app_of(lines):
    text = [t.strip().lower() for t, _, _ in lines]
    score = {a: sum(bool(re.search(p, t)) for t in text) for a, p in APPS.items()}
    best = max(score, key=score.get)
    return best if score[best] else ""


def split(lines, app=""):
    """lines: [(text, top, left)], 0 = top/left edge. Returns (words that matter, clutter). Nothing is dropped."""
    keep, clutter = [], []
    for text, top, left in lines:
        story_row = app == "instagram" and 0.085 < top < 0.125 and re.match(r"^[\w.]+$", text)
        junk = top < STATUS or CHROME.match(text) or story_row or (
            COUNT.match(text) and (top > 0.45 or len(text) < 3))
        (clutter if junk else keep).append(text)
    return keep, clutter
