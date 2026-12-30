import shutil
import unittest
from pathlib import Path

import ocotillo
from starlette.testclient import TestClient
from test_staging import IMPORTS, node


def greeting_app():
    """Load the example without starting a blocking server."""
    example = Path(__file__).resolve().parents[1] / "examples/greeting.scm"
    return ocotillo.eval(example.read_text().split("(serve app)")[0] + "app")


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(
            ocotillo.eval(
                IMPORTS
                + """
          (define-service (echo value) value)
          (define-service (add a b) (+ a b))
          (define-service (secret) "private")
          (define-service (fail) (error "sensitive detail"))
          (define-service (bad) 'unsupported)
          (define-service (ping) #t)
          (make-app (list (service-route echo) (service-route add)
                          (service-route fail) (service-route bad)
                          (service-route ping)) 128)
        """
            )
        )

    def test_values(self):
        for value in ['"</script> 🌵', False, True, 0, -(2**53 - 1), 2**53 - 1]:
            reply = self.client.post("/_rpc/echo", json=[value])
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.headers["content-type"], "application/json")
            self.assertEqual(reply.headers["cache-control"], "no-store")
            self.assertIs(type(reply.json()), type(value))
            self.assertEqual(reply.json(), value)
        self.assertEqual(self.client.post("/_rpc/add", json=[3, 4]).json(), 7)
        self.assertIs(self.client.post("/_rpc/ping", json=[]).json(), True)

    def test_nested_values(self):
        for value in [
            ["list"],
            ["vector"],
            ["list", ["vector", 2, False], ["list", "🌵"]],
        ]:
            reply = self.client.post("/_rpc/echo", json=[value])
            self.assertEqual(reply.json(), value)
        for value in [["bogus"], ["record", "unknown"], ["list", None], ["vector", {}]]:
            self.assertEqual(
                self.client.post("/_rpc/echo", json=[value]).status_code, 400
            )

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_record_codec_on_both_targets(self):
        declaration = """
          (define-record-type point (point-at x y) point? (x point-x) (y point-y))
          (register-rpc-record! "point-v1" point?
            (lambda (p) (list (point-x p) (point-y p))) point-at)
        """
        app = ocotillo.eval(
            "(import (scheme base) (roadrunner) (roadrunner wire))"
            + declaration
            + """
            (define-service (flip p)
              (list (point-at (point-y p) (point-x p)) (vector "ok" #t)))
            (make-app (service-route flip))"""
        )
        client = TestClient(app)
        reply = client.post("/_rpc/flip", json=[["record", "point-v1", 3, 7]])
        self.assertEqual(
            reply.json(), ["list", ["record", "point-v1", 7, 3], ["vector", "ok", True]]
        )
        bad = client.post("/_rpc/flip", json=[["record", "point-v1", 1]])
        self.assertEqual(bad.status_code, 400)
        program = ocotillo.compile_javascript(
            "(import (scheme base) (ocotillo futures) (roadrunner rpc) (roadrunner wire))"
            + declaration
            + """
            (define flip (remote-service "flip"))
            (define result (await (flip (point-at 3 7))))
            (unless (and (= 7 (point-x (car result))) (vector? (cadr result)))
              (error "invalid structured reply"))"""
        )
        output = node(
            """
            globalThis.location = {origin:"https://example.test"};
            globalThis.fetch = async (url, options) => {
              console.log(new TextDecoder().decode(options.body));
              return new Response("""
            + repr(reply.text)
            + ") };\n"
            + program
        )
        self.assertEqual(output, '[["record","point-v1",3,7]]')

    def test_exposure(self):
        self.assertEqual(self.client.post("/_rpc/secret", json=[]).status_code, 404)
        self.assertEqual(self.client.get("/_rpc/echo").status_code, 405)
        self.assertEqual(self.client.post("/_rpc/echo", content="[]").status_code, 415)
        self.assertEqual(
            self.client.post("/_rpc/echo", json=["x" * 129]).status_code, 413
        )
        with self.assertRaisesRegex(ValueError, "identifier"):
            ocotillo.eval(IMPORTS + "(define-service (invalid/path) #t)")

    def test_invalid_requests(self):
        for body in [
            b"[]",
            b"[1,2]",
            b"{}",
            b"[null]",
            b"[[]]",
            b"[{}]",
            b"[1.5]",
            b"[9007199254740992]",
            b"[NaN]",
            b'["\\ud800"]',
            b"[1] []",
            b"\xff",
        ]:
            with self.subTest(body=body):
                reply = self.client.post(
                    "/_rpc/echo",
                    content=body,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(reply.status_code, 400)

    def test_private_errors(self):
        for name in ("fail", "bad"):
            reply = self.client.post("/_rpc/" + name, json=[])
            self.assertEqual(reply.status_code, 500)
            self.assertEqual(reply.json(), "Service failed")

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_multiple_proxies(self):
        app = ocotillo.eval(
            IMPORTS
            + """
          (define-service (ping) #t)
          (define-service (add a b) (+ a b))
          (define module
            (service-module "/calls.mjs" (ping add)
              (import (scheme base) (ocotillo futures))
              (unless (and (await (ping))
                           (= 42 (await (add 19 23)))
                           (guard (e (else #t)) (await (add 1 'unsupported)) #f))
                (error "Unexpected RPC result"))))
          (make-app (list (client-route module)))
        """
        )
        module = TestClient(app).get("/calls.mjs").text
        result = node(
            """
          globalThis.location = {origin:"https://example.test"};
          globalThis.fetch = async (url, options) => {
            console.log(new URL(url).pathname, new TextDecoder().decode(options.body));
            return new Response(url.endsWith("/ping") ? "true" : "42")
          };
        """
            + module
        )
        self.assertEqual(result.splitlines(), ["/_rpc/ping []", "/_rpc/add [19,23]"])

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_browser_procedure(self):
        client = TestClient(greeting_app())
        module = client.get("/_rr/index.mjs").text
        self.assertNotIn("Expected a name", module)
        result = node(
            """
          globalThis.location = {origin:"https://example.test"};
          globalThis.document = {
            value: "Ada",
            getElementById() { return this },
            querySelectorAll() { return [this] },
            addEventListener(type, listener) { this[type] = listener }
          };
          globalThis.fetch = async (url, options) => {
            console.log(url, options.method, new TextDecoder().decode(options.body));
            return new Response('"Hello, Ada!"')
          };
        """
            + module
            + """
          await document.click({});
          console.log(document.textContent);
          globalThis.fetch = async () => new Response(null, {status:500});
          await document.click({});
          console.log(document.textContent);
        """
        )
        self.assertEqual(
            result.splitlines(),
            [
                'https://example.test/_rpc/greet POST ["Ada"]',
                "Hello, Ada!",
                "Could not greet you.",
            ],
        )
