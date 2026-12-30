"""Check the standalone content API, then export the same posts through HTTP pages."""

import shutil
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

import ocotillo
from test_build import EXAMPLES, command


@unittest.skipUnless(
    all(find_spec(mod) for mod in ("markdown_it", "pygments", "yaml")),
    "install the content extra",
)
class ContentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_standalone(self):
        """The reader returns editable SXML without a Roadrunner application."""
        self.assertTrue(
            ocotillo.eval("""
          (import (scheme base) (roadrunner content))
          (define post (make-post "one" "One" #f '() (markdown->sxml "**First**")))
          (and (equal? (post-body post) '((p (strong "First"))))
               (not (find-post (list post) "missing")))
        """)
        )

    def test_collection(self):
        """Sort dates and slugs, omit drafts and expose metadata to Scheme."""
        for name, text in {
            "b.md": "---\ndate: 2025-03-02\n---\nB",
            "a.markdown": "---\ndate: 2025-03-02\n---\nA",
            "old.md": "Undated",
            "draft.md": "---\ndraft: true\n---\nSecret",
            "new.md": "---\ntitle: One\nslug: custom\ntags: [x, y]\ndate: 2026-01-01\n---\nBody",
        }.items():
            (self.root / name).write_text(text)
        self.assertTrue(
            ocotillo.eval(f"""
          (import (scheme base) (roadrunner content))
          (define posts (collection "{self.root.as_posix()}"))
          (define first (find-post posts "custom"))
          (and (equal? (map post-slug posts) '("custom" "a" "b" "old"))
               (equal? (post-tags first) '("x" "y"))
               (equal? (post-date first) "2026-01-01")
               (equal? (post-title first) "One")
               (not (post-date (find-post posts "old"))))
        """)
        )

    def test_invalid_metadata(self):
        from ocotillo_roadrunner.content import collection

        (self.root / "taken.md").write_text("Existing")
        for header in (
            "slug: taken",
            "slug: ../hidden",
            "tags: x",
            "draft: maybe",
            "date: 2026-02-31",
            "title: [x]",
            "title: !!python/object:bad {}",
        ):
            with self.subTest(header=header):
                (self.root / "z.md").write_text(f"---\n{header}\n---\nBody")
                with self.assertRaisesRegex(ValueError, "z.md"):
                    collection(self.root)

    def test_journal(self):
        """Publish highlighted code while escaping HTML and rejecting script links."""
        journal = self.root / "examples/journal"
        shutil.copytree(EXAMPLES / "journal", journal)
        (journal / "posts/second.md").write_text(
            "<script>alert(1)</script>\n\n[x](javascript:alert(1))\n\n"
            "```unknown-language\na < b & c\n```\n\n![alt](/photo.jpg)\n"
        )
        command(
            self.root, "export", "examples/journal/site.scm", "--base-path", "/demo"
        )
        first = (self.root / "dist/post/first-note/index.html").read_text()
        second = (self.root / "dist/post/second/index.html").read_text()
        self.assertIn('<span class="k">define</span>', first)
        self.assertNotIn("<script", first + second)
        self.assertIn("&lt;script", second)
        self.assertNotIn('href="javascript:', second)
        self.assertIn("a &lt; b &amp; c", second)
        self.assertIn('src="/demo/photo.jpg"', second)
