import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ocotillo
from starlette.testclient import TestClient

IMPORTS = "(import (scheme base) (roadrunner))"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/counter.scm"
URL = "/client/counter.mjs"


def counter_app():
    """Evaluate the runnable example up to the blocking server call."""
    return ocotillo.eval(EXAMPLE.read_text().split("(serve app)")[0] + "app")


def node(source):
    """Run a native module and surface JavaScript errors in test failures."""
    result = subprocess.run(
        ["node", "--input-type=module"],
        input=source,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


class StagingTests(unittest.TestCase):
    def test_delivery(self):
        with patch.object(
            ocotillo, "compile_javascript", wraps=ocotillo.compile_javascript
        ) as compile_js:
            client = TestClient(counter_app())
            compile_js.assert_called_once()
            script = client.get(URL)
            self.assertEqual(script.status_code, 200)
            self.assertEqual(
                script.headers["content-type"], "text/javascript; charset=utf-8"
            )
            self.assertIn("export {", script.text)
            self.assertEqual(client.get(URL).content, script.content)
            self.assertEqual(client.head(URL).content, b"")
            self.assertEqual(client.post(URL).status_code, 405)
            page = client.get(
                "/", params={"label": '"></script><script>alert(1)</script>&'}
            )
            self.assertIn('<button id="counter">0</button>', page.text)
            self.assertIn(f'<script type="module" src="{URL}"', page.text)
            self.assertIn('data-initial="&quot;', page.text)
            self.assertIn("&amp;", page.text)
            self.assertNotIn("alert(1)", script.text)
            compile_js.assert_called_once()

    def test_boundary(self):
        with self.assertRaisesRegex(
            ValueError, "cannot capture server bindings.*secret"
        ):
            ocotillo.eval(
                IMPORTS
                + """
              (define secret 41)
              (client-module "/bad.mjs" (import (scheme base)) (+ secret 1))
            """
            )

    def test_literal_paths(self):
        for path in ("//external.test/x", "/../x", "/{x}", "/x?query", "relative"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "literal"):
                ocotillo.eval(
                    IMPORTS + f'(client-module "{path}" (import (scheme base)))'
                )

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_callback(self):
        module = TestClient(counter_app()).get(URL).text
        self.assertEqual(
            node(
                """
          globalThis.document = {
            getElementById() { return this },
            querySelector() { return this },
            getAttribute() { return "Clicks" },
            addEventListener(type, listener) { this[type] = listener }
          };
        """
                + module
                + """
          document.click({});
          document.click({});
          console.log(document.textContent);
        """
            ),
            "Clicks 2",
        )

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_shared_library(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "shared.sld").write_text("""
              (define-library (shared)
                (export greeting)
                (import (scheme base))
                (begin
                  (define (greeting name)
                    (string-append
                      (cond-expand (python "server ") (javascript "browser "))
                      name))))
            """)
            app = ocotillo.eval(
                f"""
              (import (scheme base) (roadrunner) (shared))
              (define c (compile-client-module "/shared.mjs"
                '((import (scheme base) (shared)) (greeting "world")) "{root}"))
              (make-app (list (client-route c)
                (get "/" (lambda (r) (text-response (greeting "world"))))))
            """,
                library_path=[root],
            )
            client = TestClient(app)
            self.assertEqual(client.get("/").text, "server world")
            module = Path(root, "shared.mjs")
            module.write_bytes(client.get("/shared.mjs").content)
            self.assertEqual(
                node(
                    f'import value from "{module.as_uri()}"; console.log(String(value))'
                ),
                "browser world",
            )
