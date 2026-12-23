"""PDFs and ebooks -> text, page by page or chapter by chapter. Nothing is cut: word counts are checked.

PDF:  Apple's own PDF reader. A page with almost no text is a scan, so its picture is read instead.
EPUB: plain zip of web pages. Books with copy protection (DRM) are refused with a clear reason.
"""
import html
import posixpath
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import process as cap

LONG = 15000            # words; anything longer keeps its text outside the vault
MAX_BOOK = 300 * 1024 * 1024
TEXTS = cap.ARCHIVE / "Book text"


def words(t):
    return len(t.split())


def page_image(page, out, width=1400):
    """Draw one PDF page as a jpeg."""
    import AppKit
    box = page.boundsForBox_(1)
    w, h = box.size.width or 612, box.size.height or 792
    pic = page.thumbnailOfSize_forBox_((width, width * h / w), 1)
    rep = AppKit.NSBitmapImageRep.imageRepWithData_(pic.TIFFRepresentation())
    rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypeJPEG, {AppKit.NSImageCompressionFactor: 0.8}) \
        .writeToFile_atomically_(str(out), True)
    return out


def ocr(image):
    from PIL import Image
    from ocrmac import ocrmac
    with Image.open(str(image)) as im:
        return "\n".join(r[0].strip() for r in ocrmac.OCR(im.convert("RGB"), recognition_level="accurate").recognize())


def read_pdf(path, tmp):
    """-> (title, author, [(heading, text)], cover, pages read as pictures)"""
    import Quartz
    from Foundation import NSURL
    doc = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(str(path)))
    if doc is None:
        raise RuntimeError("this PDF is damaged or empty")
    if doc.isLocked():
        raise RuntimeError("this PDF needs a password, so I can't read it")
    info = doc.documentAttributes() or {}
    parts, scanned = [], 0
    for i in range(doc.pageCount()):
        page = doc.pageAtIndex_(i)
        text = (page.string() or "").strip()
        if len(re.sub(r"\W", "", text)) < 25:
            seen = ocr(page_image(page, tmp / "page.jpg", 2000)).strip()
            if len(seen) > len(text):
                text, scanned = seen, scanned + 1
        parts.append(("Page %d" % (i + 1), text))
    cover = page_image(doc.pageAtIndex_(0), tmp / "cover.jpg") if doc.pageCount() else None
    return str(info.get("Title") or ""), str(info.get("Author") or ""), parts, cover, scanned


class Text(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "section", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.head, self.in_head = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "title"):
            self.skip += 1
        if tag in self.BLOCK:
            self.out.append("\n\n" if tag != "br" else "\n")
        if tag in ("h1", "h2", "h3") and not self.head.strip():
            self.in_head = True

    def handle_startendtag(self, tag, attrs):
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "title"):
            self.skip = max(0, self.skip - 1)
        if tag in self.BLOCK:
            self.out.append("\n\n")
        if tag in ("h1", "h2", "h3"):
            self.in_head = False

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))
            if self.in_head:
                self.head += data


def read_epub(path, tmp):
    """-> (title, author, [(chapter, text)], cover, 0)"""
    with zipfile.ZipFile(str(path)) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_BOOK:
            raise RuntimeError("this ebook is too big to open safely")
        names = set(z.namelist())
        if "META-INF/encryption.xml" in names:
            locked = z.read("META-INF/encryption.xml").decode("utf-8", "replace")
            refs = re.findall(r'CipherReference[^>]+URI="([^"]+)"', locked)
            if any(re.search(r"\.(x?html?|xml)$", unquote(r), re.I) for r in refs) or "META-INF/rights.xml" in names:
                raise RuntimeError("this ebook is copy-protected (DRM), so I can't read it")

        def xml(name):
            raw = z.read(name)
            if b"<!ENTITY" in raw:
                raise RuntimeError("this ebook has an unsafe file inside")
            return ET.fromstring(raw)
        opf = next(e.get("full-path") for e in xml("META-INF/container.xml").iter() if e.tag.endswith("rootfile"))
        book, base = xml(opf), posixpath.dirname(opf)
        meta = lambda k: next((e.text.strip() for e in book.iter() if e.tag.endswith("}" + k) and e.text), "")
        items = {e.get("id"): e for e in book.iter() if e.tag.endswith("}item")}
        at = lambda e: posixpath.normpath(posixpath.join(base, unquote(e.get("href"))))
        parts = []
        for ref in (e for e in book.iter() if e.tag.endswith("}itemref")):
            e = items.get(ref.get("idref"))
            if e is None or at(e) not in names:
                continue
            t = Text()
            t.feed(z.read(at(e)).decode("utf-8", "replace"))
            t.close()
            text = re.sub(r" *\n *", "\n", re.sub(r"[ \t]+", " ", "".join(t.out)))
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if text:
                parts.append((" ".join(t.head.split())[:80] or "Section %d" % (len(parts) + 1), text))
        pic = next((e for e in items.values() if "cover-image" in (e.get("properties") or "")), None)
        if pic is None:
            cid = next((e.get("content") for e in book.iter() if e.tag.endswith("}meta") and e.get("name") == "cover"), None)
            pic = items.get(cid)
        cover = None
        if pic is not None and at(pic) in names:
            raw = tmp / "cover-raw"
            raw.write_bytes(z.read(at(pic)))
            try:
                cap.run(["sips", "-s", "format", "jpeg", "-Z", "1200", raw, "--out", tmp / "cover.jpg"])
                cover = tmp / "cover.jpg"
            except RuntimeError:
                pass
    if not parts:
        raise RuntimeError("no readable text in this ebook")
    return meta("title"), meta("creator"), parts, cover, 0


def note(path, tmp):
    book = path.suffix.lower() == ".epub"
    title, author, parts, cover, scanned = (read_epub if book else read_pdf)(path, tmp)
    if not re.search(r"[^\W\d_]{3}", title) or re.match(r"(?i)microsoft word|\(?(?:anonymous|unspecified)\)?$|untitled|\S+\.(docx?|indd|pdf)$", title):
        title = re.sub(r"[_]+|%20", " ", re.sub(r"(?i)^why\b.*", "", path.stem))
    when, total = cap.file_date(path), sum(words(t) for _, t in parts)
    props = {"type": "book" if book else "doc", "source": "ebook" if book else "pdf", "created": when,
             "creator": author, "original_file": path.name, "word_count": total,
             "chapters" if book else "pages": len(parts), "needs_read": True,
             "pages_read_as_pictures": scanned or None, "flags": [] if total else ["empty"]}
    name = cap.safe_name(title) or ("book" if book else "PDF")
    whole = "\n\n".join("## %s\n\n%s" % p for p in parts)
    if total <= LONG:
        originals = [("Full text", whole)]
    else:  # long: the text stays outside the vault, one file per chapter or 25 pages, so it's read in pieces
        step = 1 if book else 25
        groups = [parts[i:i + step] for i in range(0, len(parts), step)]
        folder = cap.free_path(TEXTS, name, "")
        folder.mkdir(parents=True)
        lines, kept = [], 0
        for n, g in enumerate(groups, 1):
            head = g[0][0] if len(g) == 1 else "%s to %s" % (g[0][0], g[-1][0].split()[-1])
            text = "\n\n".join("## %s\n\n%s" % p for p in g)
            f = folder / ("%03d.md" % n)
            f.write_text(text, encoding="utf-8")
            count = sum(words(t) for _, t in g)
            kept += sum(words(t) for _, t in g if t in f.read_text(encoding="utf-8"))
            lines.append("%d. %s (%d words)" % (n, head, count))
        if kept != total:
            raise RuntimeError("some text went missing: %d of %d words kept" % (kept, total))
        props["text_folder"] = str(folder)
        originals = [("Contents", "\n".join(lines))]
    return {"title": "%s %s - %s" % (cap.stamp(when), "book" if book else "doc", name),
            "props": props, "originals": originals, "images": [cover] if cover else []}
