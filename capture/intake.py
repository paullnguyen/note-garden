"""The one note format every capture uses (see "Intake Processing Spec" in the vault).

Raw notes hold what the Mac extracted, word for word, in collapsed callouts.
/file later adds the summary sections and fills the empty properties.
"""
import json
import re
from datetime import datetime

PLAIN = {"type", "source", "created", "captured", "saved", "status", "idea_potential", "confidence"}
ORDER = ["type", "source", "created", "captured", "saved", "creator", "my_note", "url", "cover", "location",
         "space", "topics", "status", "idea_potential", "confidence", "flags"]
BLANK = ("space", "topics", "idea_potential", "confidence", "flags")  # filled in by /file


def frontmatter(props):
    """props: dict. Empty values are dropped, except the ones /file fills in."""
    keys = [k for k in ORDER if k in props or k in BLANK] + [k for k in props if k not in ORDER]
    lines = ["---"]
    for k in keys:
        v = props.get(k)
        if v in (None, "", []):
            if k in BLANK:
                lines.append("%s:%s" % (k, " []" if k in ("topics", "flags") else ""))
            continue
        if isinstance(v, datetime):
            v = v.strftime("%Y-%m-%dT%H:%M")
        elif isinstance(v, (list, tuple)):
            v = "[%s]" % ", ".join(json.dumps(str(x), ensure_ascii=False) for x in v)
        elif isinstance(v, bool):
            v = "true" if v else "false"
        elif k not in PLAIN:
            v = json.dumps(str(v), ensure_ascii=False)
        lines.append("%s: %s" % (k, v))
    return "\n".join(lines + ["---", ""])


def callout(title, text, kind="quote"):
    """Collapsed callout with the text unchanged, one '> ' in front of each line."""
    return "> [!%s]- %s\n%s" % (kind, title, "\n".join("> " + l if l else ">" for l in text.strip("\n").split("\n")))


def uncallout(block):
    """The exact text back out of a callout (used to prove nothing was lost)."""
    return "\n".join(re.sub(r"^> ?", "", l) for l in block.split("\n")[1:])


def render(props, originals, change, sections=(), cover=None, pictures=()):
    """originals: [(title, text)], sections: [(heading, text)]; blanks are skipped."""
    out = [frontmatter(props)]
    if cover:
        out.append("![[%s]]\n" % cover)
    for heading, text in sections:
        if text:
            out.append("## %s\n\n%s\n" % (heading, text.strip()))
    for title, text in originals:
        if text and text.strip():
            out.append(callout(title, text) + "\n")
    if pictures:
        out.append("> [!example]- All pictures\n" + "\n".join("> ![[%s]]" % p for p in pictures) + "\n")
    changes = [change] if isinstance(change, str) else change
    out.append("## Change log\n\n" + "\n".join("- " + c for c in changes) + "\n")
    return "\n".join(out)


def today():
    return datetime.now().strftime("%Y-%m-%d")
