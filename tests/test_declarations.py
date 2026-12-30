import html
import json
import re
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
    def test_browser_references(self):
        """Separate free references from SXML data and local bindings."""
        for expr, expected in [
            ("'save", False),
            ("`(save (@ (class save)))", False),
            ("`(button ,(save))", True),
            ("(lambda (save) save.value)", False),
            ("(let ((save (save))) save)", True),
            ("(let* ((save 1) (x save)) x)", False),
            ("(letrec ((save (lambda () (save)))) (save))", False),
            ("(define (helper save) save)", False),
            ("(begin save.value)", True),
        ]:
            with self.subTest(expr=expr):
                self.assertEqual(
                    ocotillo.eval(f"""
                      (import (scheme base) (roadrunner references))
                      (mentions? '({expr}) "save")
                    """),
                    expected,
                )

    def test_automatic_styles(self):
        """Keep shared rules cacheable and isolate render-time CSS by request."""
        client = TestClient(ocotillo.eval("""
          (import (scheme base) (roadrunner) (css))
          (define-style outside (padding 1rem))
          (define (badge color) (style (color ,color) ("&:hover" (opacity 0.8))))
          (define-app app
            (styles (rule "body" (margin 0)))
            (define-style base (display flex))
            (define-page (index request)
              (let* ((busy? (request-query-param request "busy"))
                     (tone (badge (if busy? "red" "blue"))))
                `(html (@ (lang "en"))
                   (body (p (@ (class ,(list "tag" base #f (list base (and busy? outside)) tone))))
                         (p (@ (class ,tone)))))))
            (define-page (missing)
              (sxml-response `(html (body (p (@ (class ,outside)) "Missing"))) 404))
            (define-page (about)
              `(html (head (title "About")) (body (p (@ (class ,base)))))))
          app
        """))
        first = client.get("/?busy=yes").text
        second = client.get("/").text
        self.assertIn('<html lang="en"><head>', first)
        self.assertEqual(first.count("<style "), 1)
        self.assertIn("padding: 1rem", first)
        self.assertEqual(first.count("color: red;"), 1)
        self.assertIn("&:hover", first)
        self.assertNotIn("color: red", second)
        self.assertNotIn("padding:", second)
        self.assertIn("color: blue", second)
        self.assertEqual(first, client.get("/?busy=yes").text)
        missing = client.get("/missing")
        self.assertEqual(missing.status_code, 404)
        self.assertIn("padding: 1rem", missing.text)
        static = client.get("/about").text
        self.assertIn("<head><title>About</title><link", static)
        self.assertNotIn("<style ", static)
        url = re.search(r"/_rr/[a-f0-9]+[.]css", static)[0]
        self.assertIn(url, first)
        css = client.get(url).text
        self.assertIn("margin: 0", css)
        self.assertIn("display: flex", css)
        self.assertNotIn("color:", css)
        names = re.findall(r'class="([^"]+)"', first)
        tag, base, outside, tone = names[0].split()
        self.assertEqual(tag, "tag")
        self.assertIn(f".{base} ", css)
        self.assertIn(f".{outside} ", first)
        self.assertEqual(names[1], tone)

    def test_client_views(self):
        """Stage browser arguments and reachable helpers once per page."""
        with patch.object(
            ocotillo, "compile_javascript", return_value=""
        ) as compile_js:
            client = application("""
              (define-page (index)
                `(main ,(card (+ 1 2)) ,(card (+ 1 2)) ,(client (badge 0))))
              (define-page (about) '(p "Static"))
              (define-client (card n) (badge n))
              (define-client (badge n) (import (scheme char)) `(span ,n))
              (define-client (unused) (import (unused library)) "other")
            """)
            compile_js.assert_called_once()
            source = compile_js.call_args.args[0]
            self.assertIn("(card (vector-ref rr:props 0))", source)
            self.assertIn("(define (badge n)", source)
            self.assertIn("(scheme char)", source.split("(define document")[0])
            self.assertNotIn("unused", source)
            self.assertEqual(client.get("/").text.count("<template"), 3)
            self.assertEqual(client.get("/about").text, "<p>Static</p>")

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_server_captures(self):
        """Decode setup and event snapshots without recompiling per request."""
        client = application("""
          (define-page (index request)
            (client ((initial (list (request-query-param request "q") #t)))
              (define first (car initial)))
            (let* ((name (request-query-param request "q"))
                   (label (vector "Hello " name)))
              `(html (body
                (button (@ (onclick ,(client ((parts label))
                    (set! event.target.textContent
                          (string-append (vector-ref parts 0) first
                                         (vector-ref parts 1)))))) "Go")))))
        """)
        module = client.get("/_rr/index.mjs").text
        for name in ("First user", "Second user"):
            page = client.get("/", params={"q": name}).text
            attrs = dict(re.findall(r'(data-rr-[\w-]+)="([^"]*)"', page))
            data = json.dumps({key: html.unescape(v) for key, v in attrs.items()})
            self.assertNotIn(name, module)
            result = node(
                f"const attrs = {data}\n"
                + """
                const el = {
                  getAttribute(key) { return attrs[key] },
                  addEventListener(type, fn) { this[type] = fn }
                }
                globalThis.document = {
                  querySelector() { return el },
                  querySelectorAll() { return [el] }
                }
                """
                + module
                + """
                el.click({target: el})
                console.log(el.textContent)
                """
            )
            self.assertEqual(result, f"Hello {name}{name}")
            self.assertEqual(client.get("/_rr/index.mjs").text, module)

    def test_client_inputs(self):
        """Transfer each input once and keep server expressions out of the module."""
        with patch.object(ocotillo, "compile_javascript", return_value="") as compiler:
            client = application("""
              (define-page (index)
                (let ((name "Ada") (age 30))
                  `(main
                    ,(client (name age) `(p ,name ,age ,name))
                    ,(client ((who name) (next (+ age 1))) `(p ,who ,next))
                    ,(client () (start!) (render!)))))
            """)
            source = compiler.call_args.args[0]
            self.assertNotIn("(+ age 1)", source)
            self.assertIn("(start!)", source)
            page = html.unescape(client.get("/").text)
            self.assertEqual(page.count('["vector","Ada",'), 2)
            self.assertIn("<p>Ada30Ada</p>", page)
            self.assertIn('["vector","Ada",30]', page)
            self.assertIn('["vector","Ada",31]', page)

    def test_initial_component_html(self):
        """Render request data as text without invoking handlers or browser APIs."""
        with patch.object(ocotillo, "compile_javascript", return_value=""):
            client = application("""
              (define-client (counter start)
                (define-reactive n start)
                `(button (@ (onclick ,(lambda (e) (set! n (+ n 1)))))
                   ,(number->string n)))
              (define-page (index r)
                (let ((q (request-query-param r "q")))
                  `(html (body
                    ,(counter 10) ,(counter 20)
                    ,(client (q) `(p ,q))
                    ,(client () (define x (js-global "location")) `(p ,x.host))
                    ,(client (browser-only) '(span "client only"))
                    ,(client '(script "unsafe"))))))
            """)
            page = client.get("/", params={"q": "<b>A</b>"}).text
            self.assertIn("<button>10</button>", page)
            self.assertIn("<button>20</button>", page)
            self.assertIn("<p>&lt;b&gt;A&lt;/b&gt;</p>", page)
            self.assertEqual(page.count("data-rr-hydrate"), 3)
            self.assertEqual(page.count("<template"), 6)
            for value in ("client only", "unsafe", "onclick", "js-global"):
                self.assertNotIn(value, page)

    def test_duplicate_client_inputs(self):
        with self.assertRaisesRegex(SchemeError, "duplicate or reserved input"):
            application("""
              (define-page (index)
                `(main ,(client ((who 1) (who 2)) who)))
            """)

    def test_compiled_views(self):
        """Compile Scheme once and keep page bindings out of renderer scope."""
        with (
            patch.object(ocotillo, "compile_javascript", return_value=""),
            patch.object(ocotillo, "load", wraps=ocotillo.load) as compile_view,
        ):
            client = application("""
              (define private "never send")
              (define-client (label n)
                (import (scheme char))
                (define-syntax twice (syntax-rules () ((_ x) (+ x x))))
                (define-reactive count n)
                (define-computed total
                  (let loop ((i count) (sum 0))
                    (if (zero? i) sum (loop (- i 1) (+ sum (twice i))))))
                `(p ,(string-upcase "total") " " ,total))
              (define-page (index)
                `(html (body ,(label 3) ,(label 4) ,(client `(p ,private)))))
            """)
            for _ in range(2):
                page = client.get("/").text
                self.assertIn("<p>TOTAL 12</p>", page)
                self.assertIn("<p>TOTAL 20</p>", page)
                self.assertNotIn("never send", page)
                self.assertEqual(page.count("data-rr-hydrate"), 2)
            compile_view.assert_called_once()

    def test_mutable_view_inputs_are_isolated(self):
        """A view cannot change another mount's props or a later request."""
        with patch.object(ocotillo, "compile_javascript", return_value=""):
            client = application("""
              (define shared (vector "original"))
              (define-client (edit v)
                (vector-set! v 0 "changed")
                `(p ,(vector-ref v 0)))
              (define-page (index)
                `(html (body ,(edit shared)
                             ,(client (shared) `(p ,(vector-ref shared 0))))))
            """)
            for _ in range(2):
                page = client.get("/").text
                self.assertIn("<p>changed</p>", page)
                self.assertIn("<p>original</p>", page)
                self.assertEqual(page.count("&quot;original&quot;"), 2)

    def test_server_capture_is_explicit(self):
        """Leave quoted data alone and reject non-transferable values."""
        with patch.object(ocotillo, "compile_javascript", return_value=""):
            client = application("""
              (define-page (index request)
                `(main ,(client '(server missing))))
              (define-page (bad request)
                `(main ,(client ((f (lambda () 1))) f)))
            """)
            self.assertIn('data-rr-1=""', client.get("/").text)
            with self.assertRaisesRegex(SchemeError, "unsupported value"):
                client.get("/bad")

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
                         (onfocus ,(lambda (e) (set! e.target.textContent "Ready")))) "A")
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

    def test_invalid_reactive_directives(self):
        for field, message in [
            ("(href ,(reactive url))", "unsupported reactive binding"),
            ("(value ,(bind (+ n 1)))", "invalid reactive expression"),
            ("(disabled ,(bind ready))", "unsupported reactive binding"),
        ]:
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(SchemeError, message),
            ):
                application(f"(define-page (index) `(input (@ {field})))")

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
