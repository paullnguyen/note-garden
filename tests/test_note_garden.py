"""Quick checks that need nothing installed. Run: python3 -m unittest discover tests"""
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "capture"))

import import_saves  # noqa: E402
import intake  # noqa: E402
import jobs  # noqa: E402
import process as cap  # noqa: E402
import readparts  # noqa: E402
import screenshot  # noqa: E402


class Install(unittest.TestCase):
    def install(self, home, *extra):
        return subprocess.run([str(ROOT / "install.sh"), "--vault-only", "--yes", *extra], check=True,
                              env=dict(os.environ, HOME=home), stdout=subprocess.PIPE).stdout.decode()

    def test_fresh_vault_has_everything(self):
        with tempfile.TemporaryDirectory() as home:
            self.install(home)
            v = Path(home, "Documents/Note Garden")
            for need in ("00 Inbox", "Attachments", "02 Sources/Recordings", "CLAUDE.md", ".claude/skills/file/SKILL.md"):
                self.assertTrue((v / need).exists(), need)

    def test_never_overwrites(self):
        with tempfile.TemporaryDirectory() as home:
            v = Path(home, "My Notes")
            v.mkdir()
            (v / "Start here.md").write_text("mine")
            self.install(home, "--vault", str(v))
            self.install(home, "--vault", str(v))
            self.assertEqual((v / "Start here.md").read_text(), "mine")
            self.assertTrue((v / "System/Filing Rules.md").exists())


class Vault(unittest.TestCase):
    notes = [p for p in (ROOT / "vault").rglob("*") if p.is_file()]

    def test_every_command_is_listed(self):
        listed = (ROOT / "vault/System/Commands.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        skills = sorted((ROOT / "vault/.claude/skills").iterdir())
        self.assertEqual(len(skills), 15)
        for s in skills:
            head = (s / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
            self.assertIn("name: %s\n" % s.name, head)
            self.assertIn("description: ", head)
            self.assertIn("`/" + s.name, listed)
            self.assertIn("`/" + s.name, readme)

    def test_links_go_somewhere(self):
        names = {p.name for p in self.notes} | {p.stem for p in self.notes}
        for p in self.notes:
            if p.suffix == ".md":
                for link in re.findall(r"\[\[([^\]|#]+)", p.read_text(encoding="utf-8")):
                    self.assertIn(link, names, p.name)

    def test_readme_and_docs_links_exist(self):
        for page in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
            for link in re.findall(r"(?:\]\(|src=\"|href=\")(?!https?:|#)([^)\"#]+)", page.read_text(encoding="utf-8")):
                self.assertTrue((page.parent / link).exists(), "%s -> %s" % (page.name, link))


class Capture(unittest.TestCase):
    def test_note_keeps_every_word(self):
        text = "line one\n\n> quoted: [[x]]\nlast"
        self.assertEqual(intake.uncallout(intake.callout("Transcript", text)), text)
        note = intake.render({"type": "voice", "created": datetime(2026, 1, 2, 3, 4), "status": "raw"},
                             [("Transcript", text)], "made")
        self.assertIn("created: 2026-01-02T03:04", note)

    def test_names_are_safe(self):
        self.assertEqual(cap.safe_name('a/b: "c" [d]#e'), "a b c d e")

    def test_never_reuses_a_name(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "a.md").touch()
            self.assertEqual(cap.free_path(Path(t), "a", ".md").name, "a (2).md")

    def test_link_and_reason(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "link 2026-01-02 030405.txt")
            f.write_text("https://www.tiktok.com/@a/video/123\nlove the lighting")
            self.assertEqual(cap.platform_of(cap.read_link(f)), "tiktok")
            self.assertEqual(cap.read_my_note(f), "love the lighting")

    def test_phone_clutter_is_set_aside(self):
        keep, clutter = screenshot.split([("9:41", 0.01, 0.1), ("Follow", 0.2, 0.8), ("How to sew", 0.5, 0.1)])
        self.assertEqual((keep, clutter), (["How to sew"], ["9:41", "Follow"]))

    def test_reads_only_saved_posts(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "export.zip")
            with zipfile.ZipFile(str(f), "w") as z:
                z.writestr("your_instagram_activity/saved/saved_posts.json", json.dumps({"saved": [
                    {"href": "https://www.instagram.com/reel/ABC123/", "timestamp": 1760000000}]}))
                z.writestr("messages/inbox.json", json.dumps({"x": "https://www.instagram.com/p/PRIVATE/"}))
            posts, read = import_saves.read_export(f)
            self.assertEqual([p["id"] for p in posts], ["ABC123"])
            self.assertEqual(read, ["your_instagram_activity/saved/saved_posts.json"])
            self.assertEqual(cap.export_source(f), "Instagram")

    def test_parts_add_up(self):
        text = "word " * 6000
        self.assertEqual(" ".join(readparts.split(text)).split(), text.split())

    def test_job_files_are_valid(self):
        for name in jobs.WHEN:
            self.assertEqual(plistlib.loads(plistlib.dumps(jobs.plist(name)))["Label"], "com.notegarden." + name)


if __name__ == "__main__":
    unittest.main()
