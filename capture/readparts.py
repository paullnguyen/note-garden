"""Split a long note or transcript into parts small enough to read whole, and prove none is missing.

  python3 readparts.py FILE            list the parts and their word counts
  python3 readparts.py FILE --part 3   print part 3

Parts break between paragraphs (or between words inside a huge paragraph). Nothing is skipped:
the parts must add back up to the exact words of the file, or this stops with an error.
"""
import argparse, re, sys

SIZE = 2500  # words per part


def split(text, size=SIZE):
    pieces = []
    for para in re.split(r"\n", text):
        words = para.split()
        if not words:
            continue
        for i in range(0, len(words), size):
            pieces.append(words[i:i + size])
    parts, now = [], []
    count = 0
    for p in pieces:
        if now and count + len(p) > size:
            parts.append(now)
            now, count = [], 0
        now.append(" ".join(p))
        count += len(p)
    if now:
        parts.append(now)
    parts = ["\n".join(p) for p in parts]
    if " ".join(parts).split() != text.split():
        raise RuntimeError("parts do not add up to the original")
    return parts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--part", type=int)
    a = ap.parse_args()
    parts = split(open(a.file, encoding="utf-8").read())
    if a.part is None:
        for n, p in enumerate(parts, 1):
            print("part %d of %d: %d words" % (n, len(parts), len(p.split())))
        print("total %d words, all accounted for" % sum(len(p.split()) for p in parts))
    elif 1 <= a.part <= len(parts):
        p = parts[a.part - 1]
        print(p)
        print("[END of part %d of %d, %d words]" % (a.part, len(parts), len(p.split())))
    else:
        sys.exit("there are %d parts" % len(parts))
