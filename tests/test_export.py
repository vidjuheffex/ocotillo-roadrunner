"""Exercise static export from the installed CLI, including failed rebuilds."""

import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from test_build import EXAMPLES, command


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "dist"

    def site(self, declarations, *args, success=True):
        """Export an independent application, optionally expecting a diagnostic."""
        (self.root / "site.scm").write_text(
            f"(import (scheme base) (roadrunner) (css))\n"
            f"(define-app app {declarations}) (serve app)"
        )
        return command(self.root, "export", "site.scm", *args, success=success)

    def test_project_site(self):
        command(self.root, "export", EXAMPLES / "site.scm", "--base-path", "/demo/")
        index = (self.output / "index.html").read_text()
        note = (self.output / "notes/first-light/index.html").read_text()
        self.assertIn('href="/demo/notes/first-light/"', index)
        self.assertIn('href="/demo/"', note)
        self.assertIn("The desert wakes", note)
        self.assertNotIn("<script", index)
        self.assertFalse(list(self.output.rglob("*.mjs")))
        self.assertFalse((self.output / ".nojekyll").exists())
        self.assertIn("User-agent", (self.output / "robots.txt").read_text())
        self.assertEqual(
            {p.name for p in self.output.iterdir()},
            {"index.html", "notes", "_rr", "robots.txt", ".roadrunner-export"},
        )
        self.site("""(define-page (index) '(html (body "Replaced")))""")
        self.assertFalse((self.output / "notes").exists())

    def test_assets(self):
        public = self.root / "public"
        public.mkdir()
        (public / "a.png").write_bytes(b"\xff\x00")
        self.site(
            """
          (define unused (static-route "/unused" "public"))
          (static-route "/media" "public")
          (styles (rule "body" (background (url "/media/a.png")))
                  (rule "p" (background "url('/media/b.png')"))
                  (rule "h1" (background "url('/media/c.png')")))
          (define-page (index)
            '(html (body
              (img (@ (src "/media/a.png") (alt "src=/untouched")))
              (a (@ (href "//example.org/")) "Away")
              (a (@ (href "/docs?q=1#part")) "Docs")
              (script "let href='/unchanged'"))))
          (define-page (docs) '(html (body "Details")))
        """,
            "--base-path",
            "/docs/v2",
        )
        index = (self.output / "index.html").read_text()
        self.assertFalse((self.output / "unused").exists())
        self.assertIn('src="/docs/v2/media/a.png"', index)
        self.assertIn('href="/docs/v2/docs/?q=1#part"', index)
        self.assertIn("src=/untouched", index)
        self.assertIn("//example.org/", index)
        self.assertIn("href='/unchanged'", index)
        self.assertEqual((self.output / "media/a.png").read_bytes(), b"\xff\x00")
        (css,) = self.output.rglob("*.css")
        for name in ("a", "b", "c"):
            self.assertIn(f"/docs/v2/media/{name}.png", css.read_text())
        self.assertEqual(css.stem, sha256(css.read_bytes()).hexdigest())
        self.assertIn(f"/docs/v2/_rr/{css.name}", index)

    def test_parameters(self):
        page = """
          (define-page (note request) "/a/{slug}"
            `(html (body ,(request-path-param request "slug"))))
        """
        self.assertIn("static-paths", self.site(page, success=False))
        self.site(page, "--path", "/a/hello%20world", "--path", "/a/b")
        self.assertIn(
            "hello world", (self.output / "a/hello world/index.html").read_text()
        )
        self.assertTrue((self.output / "a/b/index.html").exists())

    def test_invalid_exports_preserve_site(self):
        self.site("""(define-page (index) '(html (body "Original")))""")
        for declaration, error in [
            ("(define-service (greet name) name)", "GET only"),
            ('(define-page (index) (text-response "Missing" 404))', "404"),
            (
                '(define-page (index) (make-response 200 \'(("Cache-Control" . "private")) "x"))',
                "private",
            ),
            (
                '(define-page (a) "/x" \'(p "A")) (define-page (b) "/x/" \'(p "B"))',
                "conflicting",
            ),
            ('(define-page (evil) "/%2e%2e/leak" \'(p "A"))', "unsafe"),
        ]:
            with self.subTest(declaration=declaration):
                self.assertIn(error, self.site(declaration, success=False))
                self.assertIn("Original", (self.output / "index.html").read_text())
        (self.output / "index.html").write_text("Local edits")
        self.assertIn("refusing", self.site("", success=False))
        self.assertEqual((self.output / "index.html").read_text(), "Local edits")
