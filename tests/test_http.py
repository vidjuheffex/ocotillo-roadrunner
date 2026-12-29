import json
import tempfile
import unittest
from pathlib import Path

import ocotillo
from ocotillo.runtime.control_runtime import SchemeError
from starlette.testclient import TestClient


def scheme(source):
    return ocotillo.eval("(import (scheme base) (roadrunner))\n" + source)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = scheme("""
          (make-app
            (list
              (get "/" (lambda (r)
                (sxml-response
                  '(html (body (h1 "Hello <world>")
                               (p (@ (title "a & b")) "A & B"))))))
              (get "/hello/{name}" (lambda (r)
                (text-response (request-path-param r "name"))))
              (get "/query" (lambda (r)
                (let ((values (request-query-values r "q")))
                  (text-response
                    (if (and (equal? values '("a" "b" ""))
                             (equal? (request-query-param r "q") "a")
                             (not (request-query-param r "missing"))
                             (equal? (request-path r) "/query")
                             (equal? (request-method r) "GET"))
                        "ok" "bad")))))
              (get "/headers" (lambda (r)
                (text-response
                  (if (and (equal? (request-header r "X-TEST") "one")
                           (equal? (request-header-values r "x-test") '("one" "two"))
                           (not (request-header r "missing")))
                      "ok" "bad"))))
              (post "/echo" (lambda (r)
                (make-response 201
                  '(("Content-Type" . "application/octet-stream")
                    ("Set-Cookie" . "a=1") ("Set-Cookie" . "b=2"))
                  (request-body r))))
              (get "/echo" (lambda (r) (text-response "get")))
              (post "/text" (lambda (r) (text-response (request-body-text r))))
              (get "/bad" (lambda (r) (error "private error")))
              (get "/wrong" (lambda (r) 42)))
            32)
        """)
        cls.client = TestClient(cls.app, raise_server_exceptions=False)

    def test_variadic_routes(self):
        self.assertEqual(TestClient(scheme("(make-app)")).get("/").status_code, 404)
        single = scheme('(make-app (get "/" (lambda (r) (text-response "ok"))))')
        self.assertEqual(TestClient(single).get("/").text, "ok")
        app = scheme("""
          (define (handler r) (text-response "home"))
          (define (hello-handler r) (text-response (request-path-param r "name")))
          (define (echo-handler r) (text-response (request-body-text r)))
          (make-app
            (get "/" handler)
            (get "/hello/{name}" hello-handler)
            (post "/echo" echo-handler))
        """)
        with TestClient(app) as client:
            self.assertEqual(client.get("/").text, "home")
            self.assertEqual(client.get("/hello/Ada").text, "Ada")
            self.assertEqual(client.post("/echo", content="hello").text, "hello")

    def test_sxml(self):
        reply = self.client.get("/")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers["content-type"], "text/html; charset=utf-8")
        self.assertTrue(reply.text.startswith("<!doctype html>"))
        self.assertIn("<h1>Hello &lt;world&gt;</h1>", reply.text)
        self.assertIn('title="a &amp; b"', reply.text)
        self.assertIn("A &amp; B", reply.text)

    def test_path_and_query(self):
        self.assertEqual(self.client.get("/hello/caf%C3%A9").text, "café")
        self.assertEqual(self.client.get("/query?q=a&q=b&q=").text, "ok")

    def test_headers(self):
        self.assertEqual(self.client.get("/headers", headers=[
            ("X-Test", "one"), ("X-Test", "two")
        ]).text, "ok")

    def test_binary_and_text(self):
        reply = self.client.post("/echo", content=b"\x00\xff")
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(reply.content, b"\x00\xff")
        self.assertEqual(reply.headers.get_list("set-cookie"), ["a=1", "b=2"])
        self.assertEqual(self.client.post("/text", content="café").text, "café")

    def test_methods_and_errors(self):
        self.assertEqual(self.client.get("/missing").status_code, 404)
        reply = self.client.put("/echo")
        self.assertEqual(reply.status_code, 405)
        self.assertEqual(set(reply.headers["allow"].replace(" ", "").split(",")),
                         {"GET", "HEAD", "POST"})
        reply = self.client.head("/echo")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.content, b"")
        self.assertEqual(reply.headers["content-length"], "3")
        self.assertEqual(self.client.post("/echo", content=b"x" * 33).status_code, 413)
        for path in ("/bad", "/wrong"):
            reply = self.client.get(path)
            self.assertEqual(reply.status_code, 500)
            self.assertNotIn("private", reply.text)

    def test_static(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            public = directory / "public"
            public.mkdir()
            (public / "style.css").write_text("body {}", encoding="utf-8")
            secret = directory / "private.txt"
            secret.write_text("secret", encoding="utf-8")
            (public / "link").symlink_to(secret)
            app = scheme(f'(make-app (list (static-route "/assets" {json.dumps(str(public))})))')
            with TestClient(app) as client:
                reply = client.get("/assets/style.css")
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.text, "body {}")
                self.assertIn("text/css", reply.headers["content-type"])
                self.assertEqual(client.head("/assets/style.css").content, b"")
                for path in ("/assets/nope", "/assets/%2e%2e/private.txt", "/assets/link"):
                    self.assertEqual(client.get(path).status_code, 404)

    def test_boundary_errors(self):
        for source in (
            '(route "get" "/" (lambda (r) r))',
            '(route "GET" "relative" (lambda (r) r))',
            '(route "GET" "/{id:int}" (lambda (r) r))',
            '(get "/" 42)',
            '(make-app (list (get "/" (lambda (r) r)) (get "/" (lambda (r) r))))',
            '(make-app (list) -1)',
            '(make-response 99 (list) "")',
            '(make-response 204 (list) "not empty")',
            '(make-response 200 (list) 42)',
            '(make-response 200 (list (cons "Content-Length" "1")) "x")',
            '(make-response 200 (list (cons "X-Test" "a\\nb")) "")',
        ):
            with self.subTest(source=source), self.assertRaises((ValueError, TypeError, SchemeError)):
                scheme(source)


if __name__ == "__main__":
    unittest.main()
