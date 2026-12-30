"""Exercise service forms without a JavaScript runtime."""

import unittest

import ocotillo
from starlette.testclient import TestClient
from test_staging import IMPORTS


class FormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(
            ocotillo.eval(
                IMPORTS
                + """
          (define-app app
            (define-service (send email note)
              (cond ((equal? email "bad") (invalid 'email note))
                    ((equal? email "fail") (error "private"))
                    (else (string-append email ":" note))))
            (define-service (login password) (invalid 'password "Try again."))
            (define-service (other) "not on this page")
            (define-service (save) #t)
            (define-service (go target) (redirect target))
            (define (shell body) `(html (body ,body)))
            (define-page (start)
              (shell `(main (form (@ (action ,go)) (input (@ (name "target")))))))
            (define-page (settings)
              `(html (body
                 (form (@ (action ,save)) (button "Save"))
                 (button (@ (onclick ,(lambda (e) (set! e.target.textContent "clicked")))) "Extra"))))
            (define-page (index)
              `(html (body
                 (form (@ (action ,send))
                   (textarea (@ (name "note")) "")
                   (input (@ (name "email"))))
                 (form (@ (action ,send))
                   (input (@ (name "email")))
                   (textarea (@ (name "note")) ""))
                 (form (@ (action ,login))
                   (input (@ (type "password") (name "password"))))
                 (form (@ (action "/ordinary") (method "get")) (button "Go")))))
            (define-page (about) '(p "About")))
          app
        """
            )
        )

    def post(self, body, **headers):
        return self.client.post(
            "/",
            content=body,
            headers={
                "origin": "http://testserver",
                "content-type": "application/x-www-form-urlencoded",
                **headers,
            },
        )

    def test_page_scope_and_order(self):
        page = self.client.get("/")
        self.assertIn('action="/ordinary" method="get"', page.text)
        self.assertNotIn("script", self.client.get("/about").text)
        self.assertEqual(405, self.client.post("/about").status_code)
        result = self.post(
            "__rr_action=send&note=%F0%9F%8C%B5+abc&email=a%2Bb",
            accept="application/json",
        )
        self.assertEqual(result.json(), {"message": "a+b:🌵 abc", "field": ""})
        self.assertEqual(result.headers["cache-control"], "no-store")
        self.assertIn("a:", self.post("__rr_action=send&email=a&note=").text)
        self.assertEqual(400, self.post("__rr_action=other").status_code)
        self.assertEqual(
            415, self.client.post("/_rpc/send", data={"email": "x"}).status_code
        )
        self.assertEqual(
            422, self.client.post("/_rpc/send", json=["bad", "message"]).status_code
        )

    def test_redirects(self):
        def submit(target, accept="text/html"):
            return self.client.post(
                "/start",
                headers={"origin": "http://testserver", "accept": accept},
                data={"__rr_action": "go", "target": target},
                follow_redirects=False,
            )

        target = "/about?from=home"
        self.assertIn("data-rr-navigation", self.client.get("/start").text)
        native = submit(target)
        self.assertEqual(native.status_code, 303)
        self.assertEqual(native.headers["location"], target)
        self.assertEqual(
            submit(target, "application/json").json(), {"redirect": target}
        )
        self.assertEqual(self.client.post("/_rpc/go", json=[target]).json(), target)
        for url in (
            "//example.org",
            "/\\example.org",
            "https://example.org",
            "/a\nb",
            "about",
        ):
            with self.subTest(url=url):
                self.assertEqual(submit(url).status_code, 500)

    def test_combined_page(self):
        page = self.client.get("/settings")
        self.assertEqual(page.text.count("<script"), 1)
        module = self.client.get("/_rr/settings.mjs")
        self.assertIn("data-rr-feedback", module.text)
        self.assertIn("clicked", module.text)
        result = self.client.post(
            "/settings",
            data={"__rr_action": "save"},
            headers={"origin": "http://testserver"},
        )
        self.assertEqual(result.status_code, 200)
        self.assertIn("Submitted.", result.text)

    def test_repeated_actions(self):
        response = self.post("__rr_action=send%3A2&email=bad&note=Oops")
        self.assertEqual(response.status_code, 422)
        first, second, *_ = response.text.split("</form>")
        self.assertIn('data-rr-state="idle"', first)
        self.assertNotIn("Oops", first)
        self.assertIn('data-rr-state="invalid"', second)
        self.assertIn("Oops", second)

    def test_validation_and_privacy(self):
        response = self.post(
            "__rr_action=send&email=bad&note=%3C%2Ftextarea%3E%3Cscript%3E"
        )
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("</textarea><script>", response.text)
        self.assertIn("&lt;script", response.text)
        self.assertEqual(response.text.count('aria-invalid="true"'), 1)
        password = self.post("__rr_action=login&password=secret")
        self.assertEqual(password.status_code, 422)
        self.assertNotIn("secret", password.text)
        failed = self.post("__rr_action=send&email=fail&note=x")
        self.assertEqual(failed.status_code, 500)
        self.assertNotIn("private", failed.text)

    def test_request_contract(self):
        body = "__rr_action=send&note=x&email=y"
        for origin in ("https://elsewhere.example", "null", "http://testserver:81"):
            self.assertEqual(403, self.post(body, origin=origin).status_code)
        self.assertEqual(403, self.client.post("/", content=body).status_code)
        self.assertEqual(
            415, self.post(body, **{"content-type": "application/json"}).status_code
        )
        for bad in (
            "",
            "__rr_action=send",
            "note=x&email=y",
            body + "&x=z",
            body + "&email=x",
            body + "&__rr_action=login",
            body + "%FF",
            body + "%xy",
        ):
            with self.subTest(body=bad):
                self.assertEqual(400, self.post(bad).status_code)
