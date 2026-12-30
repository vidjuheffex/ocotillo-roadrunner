"""End-to-end checks for the installed Roadrunner commands."""

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import urlopen

from starlette.testclient import TestClient

from ocotillo_roadrunner.deployment import Deployment

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
CLI = shutil.which("roadrunner") or str(Path(sys.executable).with_name("roadrunner"))


def command(cwd, *args, success=True):
    """Run a command as an installed consumer, preserving errors on failure."""
    result = subprocess.run(
        [CLI, *args], cwd=cwd, capture_output=True, text=True, timeout=60
    )
    if (result.returncode == 0) != success:
        raise AssertionError(result.stdout + result.stderr)
    return result.stderr


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(url, expected, process):
    """Wait for the initial server or its replacement after a source edit."""
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urlopen(url, timeout=1) as reply:
                if expected in reply.read():
                    return
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(0.1)
    raise AssertionError(f"Server failed to return {expected!r} at {url}")


@contextmanager
def running(cwd, *args):
    """Stop the CLI and report server logs if a live check fails."""
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen([CLI, *args], cwd=cwd, stdout=log, stderr=log)
        try:
            yield process
        except Exception:
            log.seek(0)
            print(log.read().decode(errors="replace"))
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dist = self.root / "dist"

    def test_relocatable(self):
        source = self.root / "source"
        source.mkdir()
        (source / "shared.sld").write_text("""
          (define-library (shared)
            (export message)
            (import (scheme base))
            (begin (define message
              (cond-expand (python "server") (javascript "browser")))))
        """)
        (source / "app.scm").write_text("""
          (import (scheme base) (roadrunner) (shared))
          (define js (client-module "/client/test.mjs" (import (scheme base) (shared)) message))
          (define-app app
            (client-route js)
            (static-route "/assets" "public")
            (define-page (index) `(html (body (p ,message) ,(client-script js)))))
          (serve app)
        """)
        (source / "public").mkdir()
        (source / "public" / "hello.txt").write_text("static")
        command(source, "build", "app.scm")
        (source / "dist").rename(self.dist)
        shutil.rmtree(source)
        bundle = Deployment(self.dist)
        with patch(
            "ocotillo.compile_javascript", side_effect=AssertionError("recompiled")
        ):
            app, _, _ = bundle.initialize()
            client = TestClient(app)
            page = client.get("/").text
            self.assertIn("<p>server</p>", page)
            url = bundle.modules["/client/test.mjs"]["url"]
            self.assertRegex(url, r"^/client/test\.[a-f0-9]{16}\.mjs$")
            self.assertIn(f'src="{url}"', page)
            self.assertEqual(client.get("/assets/hello.txt").text, "static")
            js = client.get(url)
            self.assertIn("browser", js.text)
            self.assertEqual(client.head(url).content, b"")
            self.assertIn("immutable", js.headers["cache-control"])
            original = client.get("/client/test.mjs")
            self.assertEqual(original.content, js.content)
            self.assertNotIn("cache-control", original.headers)

    def test_rebuild_and_validation(self):
        entry = self.root / "app.scm"
        entry.write_text((EXAMPLES / "counter.scm").read_text())
        command(self.root, "build", "app.scm")
        manifest = self.dist / "manifest.json"
        first = json.loads(manifest.read_text())
        self.assertFalse(list(self.dist.rglob("*.scm")))
        command(self.root, "build", "app.scm")
        self.assertEqual(first, json.loads(manifest.read_text()))
        entry.write_text(entry.read_text().replace("(+ count 1)", "(+ count 2)"))
        command(self.root, "build", "app.scm")
        second = json.loads(manifest.read_text())
        self.assertNotEqual(first["modules"], second["modules"])
        self.assertEqual(len(list(self.dist.rglob("*.mjs"))), 1)
        entry.write_text("""
          (import (scheme base) (roadrunner))
          (define-app app (define-page (index) '(p "a")) (define-page (other) "/" '(p "b")))
          (serve app)
        """)
        self.assertIn(
            "duplicate route", command(self.root, "build", "app.scm", success=False)
        )
        self.assertEqual(second, json.loads(manifest.read_text()))
        next(self.dist.rglob("*.mjs")).write_text("modified")
        self.assertIn(
            "modified client module", command(self.root, "serve", "dist", success=False)
        )

    def test_no_serve_or_unrelated_output(self):
        entry = self.root / "app.scm"
        entry.write_text("(import (scheme base) (roadrunner)) (define-app app)")
        self.assertIn("must call", command(self.root, "build", entry, success=False))
        self.dist.mkdir()
        keep = self.dist / "keep.txt"
        keep.write_text("keep")
        self.assertIn("refusing", command(self.root, "build", entry, success=False))
        self.assertEqual(keep.read_text(), "keep")

    def test_static_mount_cannot_copy_links(self):
        public = self.root / "public"
        public.mkdir()
        (public / "link").symlink_to(self.root / "app.scm")
        (self.root / "app.scm").write_text("""
          (import (scheme base) (roadrunner))
          (serve (make-app (static-route "/files" "public")))
        """)
        self.assertIn(
            "unsupported static file",
            command(self.root, "build", "app.scm", success=False),
        )
        self.assertFalse(self.dist.exists())

    def test_dev_reload(self):
        port = free_port()
        lib = self.root / "lib"
        lib.mkdir()
        shared = lib / "shared.sld"
        shared.write_text("""
          (define-library (shared) (export message) (import (scheme base))
            (begin (define message "before")))
        """)
        entry = self.root / "app.scm"
        entry.write_text(f"""
          (import (scheme base) (roadrunner) (shared))
          (define js (client-module "/test.mjs" (import (scheme base) (shared)) message))
          (define-app app (client-route js) (define-page (index) `(p ,message)))
          (serve app "127.0.0.1" {port})
        """)
        url = f"http://127.0.0.1:{port}/"
        with running(self.root, "dev", entry, "--library-path", lib) as process:
            wait_for(url, b"before", process)
            wait_for(url + "test.mjs", b"before", process)
            shared.write_text(shared.read_text().replace("before", "after"))
            wait_for(url, b"after", process)
            wait_for(url + "test.mjs", b"after", process)
