import shutil
import unittest
from unittest.mock import patch

import ocotillo
from ocotillo.runtime.control_runtime import SchemeError
from starlette.testclient import TestClient
from test_build import EXAMPLES
from test_rpc import greeting_app
from test_staging import IMPORTS, node


def application(body):
    """Build an isolated application from declaration forms."""
    return TestClient(ocotillo.eval(f"{IMPORTS} (define-app app {body}) app"))


class DeclarationTests(unittest.TestCase):
    def test_page_links(self):
        client = application("""
          (define-page (index)
            `(html (body
               (a (@ (href ,(url-for home))) "Home")
               (a (@ (href ,(url-for user-profile))) "Profile")
               (a (@ (href ,(url-for about))) "About"))))
          (define-page (home) `(a (@ (href ,(url-for index))) "Index"))
          (define-page (user-profile request) `(p ,(request-path request)))
          (define-page (about) "/company" '(p "About"))
        """)
        page = client.get("/").text
        for path in ["/home", "/user-profile", "/company"]:
            self.assertIn(f'href="{path}"', page)
            self.assertEqual(client.head(path).status_code, 200)
        self.assertIn('href="/"', client.get("/home").text)
        self.assertEqual(client.get("/user-profile").text, "<p>/user-profile</p>")
        self.assertEqual(client.get("/about").status_code, 404)
        self.assertEqual(client.get("/index").status_code, 404)

    def test_parameterized_links(self):
        client = application("""
          (define-page (index) "/start"
            `(a (@ (href ,(url-for file "Zoë ?" "a/b#%"))) "File"))
          (define-page (file r) "/users/{id}/{rest:path}"
            `(p ,(request-path-param r "id") " " ,(request-path-param r "rest")))
        """)
        url = "/users/Zo%C3%AB%20%3F/a/b%23%25"
        self.assertIn(f'href="{url}"', client.get("/start").text)
        self.assertEqual(client.get(url).text, "<p>Zoë ? a/b#%</p>")
        self.assertEqual(client.get("/").status_code, 404)

    def test_invalid_links(self):
        for path, args in [
            ("/users/{id}", ""),
            ("/about", '"extra"'),
            ("/users/{id}", '"a/b"'),
            ("/users/{id}", '""'),
            ("/files/{rest:path}", '"../private"'),
            ("/{rest:path}", '"/other.example"'),
        ]:
            with (
                self.subTest(path=path, args=args),
                self.assertRaisesRegex(ValueError, "url-for"),
            ):
                ocotillo.eval(
                    IMPORTS
                    + f"""
                  (define-page (target) "{path}" '(p "Target"))
                  (url-for target {args})
                """
                )
        with self.assertRaisesRegex(SchemeError, "expected a page"):
            ocotillo.eval(IMPORTS + '(url-for "about")')
        with self.assertRaisesRegex(ValueError, "duplicate route"):
            application("""
              (define-page (index) '(p "Index"))
              (define-page (other) "/" '(p "Other"))
            """)

    def test_independent_apps(self):
        applications = ocotillo.eval(
            IMPORTS
            + """
          (define-app first
            (define (private) "one")
            (define-service (value) (private))
            (define-page (home request) "/" `(html (body ,(private))))
            (get "/health" (lambda (r) (text-response "ok"))))
          (define-app second
            (define-service (value) "two")
            (define-page (home request) "/" '(html (body "two"))))
          (vector first second)
        """
        )
        first, second = map(TestClient, applications)
        for client, word in [(first, "one"), (second, "two")]:
            self.assertEqual(client.post("/_rpc/value", json=[]).json(), word)
            self.assertEqual(client.post("/_rpc/private", json=[]).status_code, 404)
            self.assertIn(f"<body>{word}</body>", client.get("/").text)
            self.assertNotIn("<script", client.get("/").text)
            self.assertEqual(client.get("/_rr/home.mjs").status_code, 404)
        self.assertEqual(first.get("/health").text, "ok")
        self.assertEqual(second.get("/health").status_code, 404)

    def test_declarations_compile_once(self):
        with patch.object(
            ocotillo, "compile_javascript", wraps=ocotillo.compile_javascript
        ) as compiler:
            client = TestClient(greeting_app())
            compiler.assert_called_once()
            page = client.get("/").text
            self.assertNotIn("onclick", page)
            self.assertNotIn("greet name", page)
            self.assertIn('data-rr-1=""', page)
            self.assertIn('src="/_rr/index.mjs"></script></body>', page)
            self.assertEqual(client.get("/").text, page)
            module = client.get("/_rr/index.mjs")
            self.assertEqual(module.status_code, 200)
            self.assertIn("text/javascript", module.headers["content-type"])
            self.assertEqual(client.get("/_rr/index.mjs").content, module.content)
            compiler.assert_called_once()

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_events_without_rpc(self):
        client = application("""
          (define-service (unused) "hidden")
          (define-page (events request) "/events"
            `(html (body
              (p ,(request-query-param request "q"))
              (button (@ (onclick ,(client (set! event.target.textContent "OK")))
                         (onfocus ,(client (set! event.target.textContent "Ready")))) "A")
              (button (@ (onclick ,(client (set! event.target.textContent "OK")))) "B"))))
        """)
        attack = "<script>window.injected=true</script>"
        page = client.get("/events", params={"q": attack}).text
        self.assertIn("&lt;script&gt;", page)
        self.assertEqual(page.count("data-rr-1"), 2)
        self.assertEqual(page.count("data-rr-2"), 1)
        module = client.get("/_rr/events.mjs").text
        self.assertNotIn(attack, module)
        self.assertNotIn("remote-service", module)
        self.assertNotIn("unused", module)
        result = node(
            """
          function button() {
            return {addEventListener(type, f) { this[type] = f }}
          }
          const a = button(), b = button();
          globalThis.document = {
            querySelectorAll(selector) { return selector === "[data-rr-1]" ? [a, b] : [a] }
          };
        """
            + module
            + """
          await a.focus({target: a});
          await b.click({target: b});
          console.log(a.textContent, b.textContent);
        """
        )
        self.assertEqual(result, "Ready OK")

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_shared_page_state(self):
        source = (EXAMPLES / "score.scm").read_text().split("(serve app)")[0]
        client = TestClient(ocotillo.eval(source + "app"))
        page = client.get("/").text
        self.assertNotIn("render!", page)
        self.assertEqual(page.count('<script type="module"'), 1)
        module = client.get("/_rr/index.mjs").text
        self.assertNotIn("remote-service", module)
        result = node(
            """
          const handlers = [], output = {};
          globalThis.document = {
            getElementById() { return output },
            querySelectorAll() {
              return [{addEventListener(type, f) {handlers.push(f)}}]
            }
          };
        """
            + module
            + """
          console.log(output.textContent);
          await handlers[0]({});
          await handlers[0]({});
          console.log(output.textContent);
          await handlers[1]({});
          console.log(output.textContent);
        """
        )
        self.assertEqual(result.splitlines(), ["SCORE 0", "SCORE 2", "SCORE 0"])

    def test_setup_without_handlers(self):
        client = application("""
          (define-service (load-title) "Welcome")
          (define-page (title-page r) "/title"
            (client (set! heading.textContent (await (load-title))))
            `(html (body (h1 (@ (id "heading")) ,(request-path r)))))
        """)
        page = client.get("/title").text
        self.assertIn('id="heading">/title', page)
        self.assertIn('src="/_rr/title-page.mjs"', page)
        self.assertIn("load-title", client.get("/_rr/title-page.mjs").text)
        with self.assertRaisesRegex(
            ValueError, "cannot capture server bindings.*secret"
        ):
            application("""
              (define secret 41)
              (define-page (index) (client (+ secret 1)) '(html (body "Hi")))
            """)

    def test_boundary_errors(self):
        with self.assertRaisesRegex(
            ValueError, "cannot capture server bindings.*secret"
        ):
            application("""
              (define secret 41)
              (define-page (home r) "/"
                `(button (@ (onclick ,(client (+ secret 1)))) "Go"))
            """)
        with self.assertRaisesRegex(SchemeError, "ambiguous browser binding"):
            application("""
              (define-service (greet) "hi")
              (define-page (home r) "/"
                `(button (@ (id "greet") (onclick ,(client (greet)))) "Go"))
            """)
        with self.assertRaisesRegex(SchemeError, "expected a client expression"):
            application("""
              (define-page (home r) "/"
                `(button (@ (onclick ,(request-query-param r "code"))) "Go"))
            """)
        with self.assertRaisesRegex(ValueError, "duplicate route"):
            application("""
              (define-page (one r) "/" '(p "one"))
              (define-page (two r) "/" '(p "two"))
            """)
