"""Exercise the example over TCP in Chromium and measure staging and delivery."""

import argparse
import shutil
import socket
import tempfile
import threading
import time
from contextlib import closing
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.testclient import TestClient
from test_build import EXAMPLES, command, free_port, running, wait_for
from test_rpc import greeting_app
from test_staging import URL, counter_app


def main():
    """Run an end-to-end check against an ephemeral loopback server."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reactive", action="store_true", help="Include (reactive dom)"
    )
    args = parser.parse_args()
    start = time.perf_counter()
    app = counter_app()
    print(f"Cold example initialization: {time.perf_counter() - start:.3f}s")
    with TestClient(app) as client:
        module = client.get(URL)
        start = time.perf_counter()
        for _ in range(100):
            assert client.get(URL).content == module.content
        print(
            f"100 cached GETs: {time.perf_counter() - start:.3f}s, {len(module.content)} bytes each"
        )

    check_browser(app, check_counter)
    check_browser(greeting_app(), check_greeting)
    check_production()
    check_development()
    check_packaged(EXAMPLES / "forms.scm", check_forms)
    check_packaged(EXAMPLES / "score.scm", check_score)
    if args.reactive:
        check_static_export()
        check_issues()
        check_view_bundle()
        check_navigation()
        check_hot_reload()
        check_reload_bindings()
        check_hydration_diagnostics()
        check_packaged(EXAMPLES / "lifecycle.scm", check_lifecycle)
        check_packaged(
            Path(__file__).with_name("lifecycle.scm").resolve(), check_boundaries
        )
        check_packaged(EXAMPLES / "reactive.scm", check_reactive)
        check_packaged(EXAMPLES / "props.scm", check_props)
        check_packaged(EXAMPLES / "clicks.scm", check_clicks)
        check_packaged(EXAMPLES / "components.scm", check_components, check_hydration)
        check_packaged(
            Path(__file__).with_name("hydration.scm").resolve(),
            check_fallback,
            check_initial_html,
        )
        check_packaged(EXAMPLES / "search.scm", check_search, check_pending_search)
        check_packaged(EXAMPLES / "tasks.scm", check_tasks, check_board_read_failure)
        check_packaged(Path(__file__).resolve().with_name("regions.scm"), check_regions)


def check_development():
    """Map browser errors to Scheme and recover live from broken source edits."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        lib = root / "shared"
        lib.mkdir()
        (root / "pyproject.toml").write_text(
            '[tool.ocotillo]\nlibrary-path = ["shared"]\n'
        )
        source = lib / "label.sld"
        source.write_text(
            "(define-library (label) (export text) (import (scheme base)) "
            '(begin (define text "Before")))'
        )
        entry = root / "app.scm"
        good = """(import (scheme base) (roadrunner))
(define-app app
  (define-page (index)
    (client (import (label)) (set! msg.textContent text))
    `(html (body (output (@ (id "msg")) " ")
                 (button (@ (onclick ,(lambda (e) (error "Broken action")))) "Break")))))
(serve app)
"""
        entry.write_text(good)
        port = free_port()
        origin = f"http://127.0.0.1:{port}/"
        with running(root, "dev", entry, "--port", str(port)) as process:
            wait_for(origin, b"/_rr/dev.js", process)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                page.goto(origin)
                expect(page.locator("output")).to_have_text("Before")
                page.get_by_text("Break").click(timeout=3000)
                panel = page.locator("#rr-dev-error")
                expect(panel).to_contain_text("app.scm:6")
                expect(panel).to_contain_text("Broken action")
                source.write_text(source.read_text().replace("Before", "After"))
                expect(page.locator("output")).to_have_text("After", timeout=18000)
                entry.write_text(
                    good.replace("msg.textContent text", "msg.textContent secret")
                )
                expect(panel).to_contain_text("secret", timeout=18000)
                expect(panel).to_contain_text("app.scm:4")
                entry.write_text(good.replace("Break", "Recovered"))
                expect(page.get_by_text("Recovered")).to_be_visible(timeout=18000)
                expect(panel).to_have_count(0)
                browser.close()


def check_production():
    """Exercise the installed builder and launcher from a different directory."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        start = time.perf_counter()
        command(root, "build", EXAMPLES / "greeting.scm", "-o", "site")
        print(f"Greeting build: {time.perf_counter() - start:.3f}s")
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        start = time.perf_counter()
        with running(root, "serve", "site", "--port", str(port)) as process:
            wait_for(origin, b"/_rr/index.", process)
            print(
                f"Production launch to first response: {time.perf_counter() - start:.3f}s"
            )
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                check_greeting(page, origin)
                browser.close()


def check_reload_bindings():
    """Recompute derived values and discard bindings absent for a generation."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        entry = root / "clicks.scm"
        source = (
            (EXAMPLES / entry.name)
            .read_text()
            .replace(
                "(define-reactive count 0)",
                "(define-reactive count 0) (define-computed total (+ count 10))",
            )
            .replace(",count))", ",total))")
        )
        entry.write_text(source)
        port = free_port()
        origin = f"http://127.0.0.1:{port}/"
        with running(root, "dev", entry, "--port", str(port)) as process:
            wait_for(origin, b"/_rr/dev.js", process)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                page.goto(origin)
                buttons = page.locator("button")
                buttons.first.click()
                expect(buttons).to_have_text(["11", "10", "Show"])
                added = source.replace(
                    "(define-computed total (+ count 10))",
                    "(define-reactive bonus 20) (define-computed total (+ count bonus))",
                ).replace("(set! count (+ count 1))", "(set! bonus (+ bonus 2))")
                entry.write_text(added)
                expect(buttons).to_have_text(["21", "20", "Show"], timeout=15000)
                buttons.nth(1).click()
                expect(buttons.nth(1)).to_have_text("22")
                entry.write_text(added.replace('"Clicks"', '"Retained"'))
                expect(page).to_have_title("Retained", timeout=15000)
                expect(buttons).to_have_text(["21", "22", "Show"])
                entry.write_text(source)
                expect(buttons).to_have_text(["11", "10", "Show"], timeout=15000)
                entry.write_text(added)
                expect(buttons).to_have_text(["21", "20", "Show"], timeout=15000)
                browser.close()


def check_navigation():
    """Keep the layout live and release every outgoing component exactly once."""
    source = (
        (EXAMPLES / "navigation.scm")
        .read_text()
        .replace(
            "(define-reactive count 0)",
            """(define-reactive count 0)
    (on-mount (.log (js-global "console") (string-append "start " label)))
    (on-dispose (.log (js-global "console") (string-append "stop " label)))""",
        )
    )
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        root = Path(temp)
        entry = root / "navigation.scm"
        entry.write_text(source)
        command(root, "build", entry)
        browser = playwright.chromium.launch()
        for mode, target in (("serve", "dist"), ("dev", entry)):
            port = free_port()
            origin = f"http://127.0.0.1:{port}/"
            with running(root, mode, target, "--port", str(port)) as process:
                wait_for(origin, b"Shared", process)
                page = browser.new_page()
                page.set_default_timeout(5000)
                events = []
                errors = []
                page.on(
                    "pageerror", lambda error, errors=errors: errors.append(str(error))
                )
                page.on(
                    "console",
                    lambda msg, events=events: (
                        events.append(msg.text) if msg.type == "log" else None
                    ),
                )
                page.goto(origin)
                page.evaluate("window.shared = document.querySelector('header button')")
                shared = page.locator("header button")
                local = page.locator("main button")
                shared.click()
                local.click()
                expect(local).to_have_text("Home 1")
                page.get_by_role("link", name="Notes").click()
                expect(local).to_have_text("Notes 0")
                local.click()
                expect(local).to_have_text("Notes 1")
                draft = page.get_by_label("Draft")
                draft.fill("A local note")
                expect(page.locator("main output")).to_have_text("A local note")
                page.go_back()
                expect(local).to_have_text("Home 0")
                page.go_forward()
                expect(local).to_have_text("Notes 0")
                expect(draft).to_have_value("")
                shared.click()
                local.click()
                expect(shared).to_have_text("Shared 2")
                expect(local).to_have_text("Notes 1")
                assert page.evaluate(
                    "window.shared === document.querySelector('header button')"
                )
                assert events == [
                    "start Shared",
                    "start Home",
                    "stop Home",
                    "start Notes",
                    "stop Notes",
                    "start Home",
                    "stop Home",
                    "start Notes",
                ], events
                if mode == "dev":
                    entry.write_text(
                        source.replace("(+ count 1)", "(+ count 3)").replace(
                            '(h1 "Notes")', '(h1 "Updated")'
                        )
                    )
                    expect(page.locator("h1")).to_have_text("Updated", timeout=15000)
                    expect(shared).to_have_text("Shared 2")
                    expect(local).to_have_text("Notes 1")
                    shared.click()
                    expect(shared).to_have_text("Shared 5")
                    page.get_by_role("link", name="Home").click()
                    expect(local).to_have_text("Home 0")
                    expect(shared).to_have_text("Shared 5")
                    expect(page.locator("#rr-dev-error")).to_have_count(0)
                assert not errors, errors
                page.close()
        browser.close()


def check_hot_reload():
    """Keep keyed state through edits and recover from a broken generation."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        entry = root / "components.scm"
        source = (EXAMPLES / entry.name).read_text()
        entry.write_text(source)
        port = free_port()
        origin = f"http://127.0.0.1:{port}/"
        with running(root, "dev", entry, "--port", str(port)) as process:
            wait_for(origin, b"/_rr/dev.js", process)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_context().new_page()
                page.goto(origin)
                other = page.context.new_page()
                other.goto(origin)
                page.evaluate("window.sameTab = true")
                page.locator("fieldset button").first.click(timeout=5000)
                page.get_by_text("Reverse").click()
                legends = page.locator("legend")
                expected = ["South: 0", "North: 1", "Spare: 0"]
                expect(legends).to_have_text(expected)
                entry.write_text(source + "(")
                panel = page.locator("#rr-dev-error")
                expect(panel).to_contain_text("Scheme startup", timeout=15000)
                source = source.replace('"Counters"', '"Updated"').replace(
                    "(+ count 1)", "(+ count 2)"
                )
                # Hold the new module while the old controls are still usable.
                pending = []
                page.route("**/*.mjs?*", pending.append, times=1)
                with page.expect_request("**/*.mjs?*", timeout=15000):
                    entry.write_text(source)
                name = page.get_by_role("textbox").last
                name.fill("Edited")
                pending[0].continue_()
                expected[-1] = "Edited: 0"
                expect(page.locator("h1")).to_have_text("Updated", timeout=15000)
                expect(legends).to_have_text(expected)
                expect(name).to_be_focused()
                expect(other.locator("h1")).to_have_text("Updated", timeout=15000)
                expect(other.locator("legend")).to_have_text(
                    ["North: 0", "South: 0", "Spare: 0"]
                )
                assert page.evaluate("window.sameTab")
                expect(panel).to_have_count(0)
                page.locator("fieldset button").nth(1).click()
                expect(legends.nth(1)).to_have_text("North: 3")
                entry.write_text(
                    source.replace("count 0", "count 7").replace('"Spare"', '"Extra"')
                )
                expect(legends).to_have_text(
                    ["South: 7", "North: 7", "Extra: 7"], timeout=15000
                )
                browser.close()


def check_hydration_diagnostics():
    """Report target drift with a Scheme location, ignoring split text nodes."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        entry = root / "drift.scm"
        entry.write_text("""(import (scheme base) (roadrunner))
(define-app app
  (define-client (counter)
    (define n (cond-expand (python 10) (else 11)))
    `(button ,n))
  (define-page (index)
    `(html (body ,(counter)
                 ,(client `(p "Hello " ,(string-append "A" "da")))))))
(serve app)
""")
        port = free_port()
        origin = f"http://127.0.0.1:{port}/"
        with running(root, "dev", entry, "--port", str(port)) as process:
            wait_for(origin, b"/_rr/dev.js", process)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                page.goto(origin)
                expect(page.locator("body > button")).to_have_text("11")
                panel = page.locator("#rr-dev-error")
                for message in (
                    "Hydration mismatch in counter",
                    "drift.scm:3",
                    'Server rendered "10"',
                    'Browser rendered "11"',
                ):
                    expect(panel).to_contain_text(message)
                expect(page.locator("p")).to_have_text("Hello Ada")
                browser.close()


def check_lifecycle(page, other):
    """Recover from repeated reactive failures without losing sibling state."""
    log = page.locator("output")
    expect(log).to_have_text("Started")
    page.get_by_text("Count 0").click()
    for n in (1, 2):
        page.get_by_text("Fail").click()
        expect(log).to_have_text(("Started Stopped " * n).strip())
        page.get_by_text("Retry").click()
        expect(page.get_by_text(f"Attempt {n + 1}")).to_be_visible()
        expect(log).to_have_text("Started Stopped " * n + "Started")
    page.get_by_text("Count 1").click()
    expect(page.get_by_text("Count 2")).to_be_visible()
    expect(other.locator("output")).to_have_text("Started")


def check_boundaries(page, other):
    """Exercise server fallbacks, nested failure and keyed scope cleanup."""
    response = page.request.get(page.url).text()
    assert "Invalid argument" in response and "Outer caught" in response
    assert "Before mount" in response and "Failed to mount" not in response
    module = page.request.get(page.locator("script").evaluate("s => s.src")).text()
    for hook in ("__rrInspect", "__rrBegin", "__rrRegister", "__rrRestore"):
        assert hook not in module
    expect(page.locator("p")).to_have_text(
        [
            "Invalid argument",
            "This component could not be displayed.",
            "Failed to mount",
            "Outer caught",
        ]
    )
    log = page.locator("output")
    expect(log).to_have_text("+A+B")
    page.get_by_text("Move").click()
    expect(page.locator("li")).to_have_text(["B", "A"])
    expect(log).to_have_text("+A+B")
    page.get_by_text("Drop").click()
    expect(log).to_have_text("+A+B-B")
    page.get_by_text("Drop").click()
    expect(log).to_have_text("+A+B-B-A")
    expect(other.locator("output")).to_have_text("+A+B")


def check_view_bundle():
    """Relocate a multi-page application with a shared, project-local library."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        source = root / "project"
        shared = source / "lib"
        shared.mkdir(parents=True)
        (source / "pyproject.toml").write_text(
            '[tool.ocotillo]\nlibrary-path = ["lib"]\n'
        )
        (shared / "labels.sld").write_text("""
          (define-library (labels)
            (export decorate)
            (import (scheme base))
            (begin (define (decorate s) (string-append "[" s "]"))))
        """)
        (source / "app.scm").write_text("""
          (import (scheme base) (roadrunner))
          (define-app app
            (define-client (badge s)
              (import (labels))
              `(p ,(decorate s)))
            (define-page (index) `(html (body ,(badge "Ada"))))
            (define-page (next) `(html (body ,(badge "Grace") ,(badge "Lin")))))
          (serve app)
        """)
        command(root, "build", source / "app.scm")
        (root / "dist").rename(root / "moved")
        shutil.rmtree(source)
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        with running(root, "serve", "moved", "--port", str(port)) as process:
            wait_for(origin, b"<p>[Ada]</p>", process)
            wait_for(origin + "/next", b"<p>[Lin]</p>", process)


def check_packaged(example, check, before=None):
    """Verify per-document state in two tabs sharing one compiled module."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        command(root, "build", example)
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        with running(root, "serve", "dist", "--port", str(port)) as process:
            wait_for(origin, b"/_rr/index.", process)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                context = browser.new_context()
                first, second = context.new_page(), context.new_page()
                if before:
                    before(root, first, origin)
                for page in (first, second):
                    page.goto(origin)
                check(first, second)
                browser.close()


def check_static_export():
    """Serve nested project sites from disk with no application server."""
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        root = Path(temp)
        for name in ("site", "navigation"):
            command(root, "export", EXAMPLES / f"{name}.scm",
                    "--base-path", f"/{name}", "-o", name)
        handler = partial(SimpleHTTPRequestHandler, directory=root)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                browser = playwright.chromium.launch()
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(origin + "/site/")
                expect(page.locator("script")).to_have_count(0)
                expect(page.locator("body")).to_have_css("color", "rgb(36, 61, 51)")
                page.get_by_text("First light").click()
                expect(page).to_have_url(origin + "/site/notes/first-light/")
                page.get_by_text("Field notes").click()
                expect(page).to_have_url(origin + "/site/")
                page.goto(origin + "/navigation/")
                page.get_by_text("Home 0").click()
                expect(page.get_by_text("Home 1")).to_be_visible()
                page.get_by_role("link", name="Notes").click()
                page.get_by_label("Draft").fill("Hello")
                expect(page.locator("output")).to_have_text("Hello")
                assert not errors, errors
                browser.close()
            finally:
                server.shutdown()
                thread.join()


def check_issues():
    """Run both submission paths against a relocated, persistent tracker."""
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        root = Path(temp)
        shutil.copytree(EXAMPLES / "issues", root / "examples/issues")
        # Exercise the development inspector before testing the relocated build.
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        with tempfile.TemporaryDirectory() as work, running(
            Path(work), "dev", root / "examples/issues/app.scm", "--port", str(port)
        ) as process:
            wait_for(origin, b"/_rr/dev.js", process)
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.goto(origin)
            bar = page.locator("main button").first
            expect(bar).to_have_css("--tone", "#ffcb74")
            expect(bar).to_have_css("background-color", "rgb(32, 40, 73)")
            scope = bar.get_attribute("class")
            assert scope.startswith("rr-") and " " not in scope
            expect(page.locator("#rr-dev-error")).to_have_count(0, timeout=500)
            bar.click()
            expect(bar).to_have_css("--tone", "#63e4be")
            base, modifier = bar.get_attribute("class").split()
            assert base == scope and modifier != base
            page.mouse.move(0, 0)
            expect(bar).to_have_css("background-color", "rgb(20, 59, 57)")
            bar.click()
            expect(bar).to_have_class(scope)
            browser.close()

        command(root, "build", "examples/issues/app.scm")
        assert not (root / "roadrunner-issues.sqlite3").exists()
        shutil.rmtree(root / "examples")
        browser = playwright.chromium.launch()
        port = free_port()
        origin = f"http://127.0.0.1:{port}"
        for enhanced in (True, False):
            with running(root, "serve", "dist", "--port", str(port)) as process:
                wait_for(origin, b"Flight", process)
                context = browser.new_context(java_script_enabled=enhanced)
                page = context.new_page()
                page.set_default_timeout(5000)
                page.goto(origin)
                sheet = page.locator('link[rel="stylesheet"]')
                expect(sheet).to_have_count(1)
                assert sheet.get_attribute("href").endswith(".css")
                expect(page.locator("body")).to_have_css("margin", "0px")
                if enhanced:
                    page.evaluate(
                        "window.shellHeader = document.querySelector('header')"
                    )
                else:
                    expect(page.locator(".row")).to_have_count(1)
                page.get_by_text("+ New issue").click()
                expect(page.locator("h1")).to_have_text("New issue")
                title = page.get_by_label("Title")
                title.fill("   ")
                page.get_by_label("Description").fill("A <sample> & notes")
                page.get_by_label("Priority").select_option("High")
                page.get_by_role("button", name="Create issue").click()
                expect(page.locator("[data-rr-field=title]")).to_contain_text("title")
                expect(page.get_by_label("Priority")).to_have_value("High")
                expect(page.get_by_label("Description")).to_have_value(
                    "A <sample> & notes"
                )
                title.fill("Broken link")
                page.get_by_role("button", name="Create issue").click()
                number = 1 if enhanced else 3
                path = f"{origin}/issues/{number}"
                expect(page).to_have_url(path)
                expect(page.locator("h1")).to_have_text(f"Issue #{number}")
                stale = context.new_page()
                stale.goto(path)
                title.fill("Repair link")
                page.get_by_role("combobox", name="Status").select_option("Active")
                page.get_by_text("Save changes").click()
                expect(page).to_have_title("Repair link · Flight")
                stale.get_by_text("Save changes").click()
                expect(
                    stale.locator("form").first.locator("[data-rr-feedback]")
                ).to_contain_text("changed")
                stale.close()
                page.get_by_text("← Issues").click()
                expect(page.locator(".row").first).to_contain_text("Repair link")
                badge = page.locator('[data-state="Active"]').first
                expect(badge).to_have_css("background-color", "rgb(255, 242, 214)")
                if enhanced:
                    bar = page.locator("main button").first
                    expect(bar).to_have_css("--share", "100%")
                    page.evaluate("window.oldBar = document.querySelector('main button')")
                    bar.click()
                    expect(bar).to_have_css("--share", "0%")
                    expect(bar).to_have_css("--tone", "#63e4be")
                page.get_by_role("link", name="Closed").click()
                expect(page.locator("h2")).to_have_text("No matching issues")
                if enhanced:
                    assert page.evaluate("oldBar.style.getPropertyValue('--share')") == ""
                page.go_back()
                expect(page.locator(".row").first).to_contain_text("Repair link")
                page.go_forward()
                expect(page.locator("h2")).to_have_text("No matching issues")
                page.get_by_role("link", name="Active").click()
                expect(page).to_have_url(origin + "/?status=Active&priority=")
                page.get_by_role("link", name="High", exact=True).click()
                expect(page).to_have_url(origin + "/?status=Active&priority=High")
                expect(page.locator(".row").first).to_contain_text("Repair link")
                page.set_viewport_size({"width": 375, "height": 760})
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                if enhanced:
                    assert page.evaluate(
                        "window.shellHeader === document.querySelector('header')"
                    )
                page.locator(".row").first.click()
                expect(page).to_have_url(path)
                page.get_by_text("Delete issue", exact=True).click()
                page.get_by_text("Confirm deletion").click()
                expect(page).to_have_url(origin + "/")
                assert page.request.get(path).status == 404
                if enhanced:
                    expect(page.locator("h2")).to_have_text("No issues yet")
                    page.get_by_text("+ New issue").click()
                    title.fill("Persist across restarts")
                    page.get_by_text("Create issue", exact=True).click()
                    expect(page).to_have_url(origin + "/issues/2")
                context.close()
        browser.close()


def check_forms(page, other):
    """Exercise the same packaged service with and without JavaScript."""
    native = page.context.browser.new_page(java_script_enabled=False)
    native.goto(page.url)
    email = native.get_by_label("Email")
    email.fill("missing")
    native.get_by_role("button").click()
    expect(native.get_by_role("status")).to_have_text("Include an @ sign.")
    expect(native.locator("form")).to_have_attribute("data-rr-state", "invalid")
    expect(email).to_have_value("missing")
    expect(email).to_have_attribute("aria-invalid", "true")
    email.fill("one@example.org")
    native.get_by_role("button").click()
    expect(native.get_by_role("status")).to_have_text("Subscribed one@example.org.")
    native.close()

    page.evaluate("window.originalPage = true")
    email = page.get_by_label("Email")
    button = page.get_by_role("button")
    status = page.get_by_role("status")
    email.fill("one@example.org")
    button.click()
    expect(status).to_have_text("Already subscribed.")
    expect(email).to_be_focused()
    expect(email).to_have_attribute("aria-invalid", "true")
    email.fill("two@example.org")
    expect(status).to_be_empty()
    expect(email).not_to_have_attribute("aria-invalid", "true")
    pending = []
    page.route(page.url, pending.append, times=1)
    with page.expect_request(page.url):
        button.click()
    expect(button).to_be_disabled()
    expect(page.locator("form")).to_have_attribute("data-rr-state", "pending")
    expect(status).to_have_text("Submitting…")
    expect(page.locator("form")).to_have_attribute("aria-busy", "true")
    pending[0].continue_()
    expect(status).to_have_text("Subscribed two@example.org.")
    expect(button).to_be_enabled()
    expect(page.locator("form")).to_have_attribute("data-rr-state", "success")
    assert page.evaluate("window.originalPage")
    expect(other.get_by_role("status")).to_be_empty()

    # A delayed response belongs to the previous input, even on failure.
    page.route(page.url, pending.append, times=1)
    with page.expect_request(page.url):
        button.click()
    email.fill("third@example.org")
    pending[-1].continue_()
    expect(button).to_be_enabled()
    expect(status).to_be_empty()
    page.route(page.url, lambda route: route.abort(), times=1)
    button.click()
    expect(status).to_have_text("Could not confirm submission.")
    expect(button).to_be_enabled()


def check_score(first, second):
    """Check the plain Scheme score example."""
    for page in (first, second):
        expect(page.locator("#score")).to_have_text("SCORE 0")
    first.get_by_role("button", name="Add").click()
    expect(first.locator("#score")).to_have_text("SCORE 1")
    expect(second.locator("#score")).to_have_text("SCORE 0")
    first.get_by_role("button", name="Reset").click()
    expect(first.locator("#score")).to_have_text("SCORE 0")


def check_reactive(first, second):
    """Check property bindings, safe text, batched undo and isolated state."""
    field = first.locator("#person")
    checkbox = first.locator("#excited")
    greeting = first.locator("#greeting")
    reset = first.locator("#reset")
    expect(field).to_have_value("Visitor")
    expect(reset).to_be_disabled()
    field.fill("<b>Ada</b>")
    checkbox.check()
    expect(greeting).to_have_text("Hello, <b>Ada</b>!")
    expect(greeting.locator("b")).to_have_count(0)
    expect(second.locator("#greeting")).to_have_text("Hello, Visitor.")
    reset.click()
    expect(field).to_have_value("Visitor")
    expect(checkbox).not_to_be_checked()
    expect(reset).to_be_disabled()
    first.get_by_role("button", name="Undo").click()
    expect(field).to_have_value("<b>Ada</b>")
    expect(checkbox).to_be_checked()
    expect(greeting).to_have_text("Hello, <b>Ada</b>!")

    replies = first.locator("section")
    expect(replies).to_have_count(0)
    first.get_by_role("button", name="Send").click()
    expect(replies.locator("li")).to_have_text(["Welcome, <b>Ada</b>!"])
    expect(replies).to_be_visible()
    expect(replies.locator("b")).to_have_count(0)
    expect(second.locator("section")).to_have_count(0)
    replies.locator("input").fill("First note")
    field.fill("Grace")
    first.get_by_role("button", name="Send").click()
    expect(replies.locator("li")).to_have_text(
        ["Welcome, Grace!", "Welcome, <b>Ada</b>!"]
    )
    expect(replies.locator("input").last).to_have_value("First note")
    first.get_by_role("button", name="Reverse").click()
    expect(replies.locator("input").first).to_have_value("First note")
    first.get_by_role("button", name="Undo").click()
    expect(replies.locator("input").last).to_have_value("First note")
    first.get_by_role("button", name="Undo").click()
    expect(replies.locator("li")).to_have_text(["Welcome, <b>Ada</b>!"])
    first.get_by_role("button", name="Undo").click()
    expect(field).to_have_value("<b>Ada</b>")
    first.get_by_role("button", name="Undo").click()
    expect(replies.locator("li")).to_have_count(0)
    expect(replies).to_have_count(0)


def check_search(page, other):
    """Observe real Fetch cancellation and failure recovery in a staged page."""
    output = page.locator("output")
    field = page.get_by_label("City prefix")
    expect(output).to_have_text("Albuquerque")
    pending = []
    page.route("**/_rpc/search", lambda route: pending.append(route))
    with page.expect_request("**/_rpc/search"):
        field.fill("P")
    expect(output).to_have_text("Searching…")
    with (
        page.expect_event(
            "requestfailed", predicate=lambda r: r.post_data_json == ["P"]
        ),
        page.expect_request("**/_rpc/search"),
    ):
        field.fill("T")
    expect(output).to_have_text("Searching…")
    with page.expect_event(
        "requestfailed", predicate=lambda r: r.post_data_json == ["T"]
    ):
        page.get_by_role("button", name="Cancel").click()
    page.unroute("**/_rpc/search")
    expect(output).to_have_text("Cancelled")
    page.route("**/_rpc/search", lambda route: route.fulfill(status=500), times=1)
    retry = page.get_by_role("button", name="Retry")
    retry.click()
    expect(output).to_have_text("Search failed")
    retry.click()
    expect(output).to_have_text("Tucson")
    page.get_by_role("button", name="Undo").click()
    expect(output).to_have_text("Phoenix")
    expect(other.locator("output")).to_have_text("Albuquerque")


def check_initial_html(root, page, origin):
    """Pure HTML is available with scripts disabled, including editable inputs."""
    static = page.context.browser.new_page(java_script_enabled=False)
    try:
        static.goto(origin)
        expect(static.locator("p")).to_have_text(["Ready"])
        expect(static.locator("span")).to_have_count(0)
        expect(static.locator("input")).to_have_value("Initial")
        static.goto(origin + "/numbers")
        expect(static.locator("button")).to_have_text(["24", "120"])
    finally:
        static.close()

    held = []
    page.route("**/*.mjs", held.append, times=1)
    page.goto(origin, wait_until="commit")
    page.locator("input").fill("Kept")
    held[0].continue_()
    page.wait_for_load_state("load")
    expect(page.locator("input")).to_have_value("Kept")
    expect(page.locator("span")).to_have_text("Inline")


def check_pending_search(root, page, origin):
    """Hydrate the server's pending state and issue exactly one initial read."""
    held, reads = [], []
    page.route("**/*.mjs", held.append, times=1)

    def count_read(route):
        reads.append(route.request)
        route.continue_()

    page.route("**/_rpc/search", count_read)
    page.goto(origin, wait_until="commit")
    expect(page.locator("output")).to_have_text("Searching…")
    page.evaluate("window.result = document.querySelector('output')")
    assert not reads
    with page.expect_request("**/_rpc/search"):
        held[0].continue_()
    page.wait_for_load_state("load")
    expect(page.locator("output")).to_have_text("Albuquerque")
    assert page.evaluate("result === document.querySelector('output')")
    assert len(reads) == 1
    page.unroute("**/_rpc/search")


def check_hydration(root, page, origin):
    """Pause module delivery, edit server HTML and retain keyed DOM identity."""
    held = []
    page.route("**/*.mjs", held.append, times=1)
    page.goto(origin, wait_until="commit")
    expect(page.locator("legend")).to_have_text(["North: 0", "South: 0", "Spare: 0"])
    page.locator("section input[type=checkbox]").first.check()
    field = page.locator("section input").first
    field.fill("Early")
    field.evaluate("""node => {
        window.early = node
        window.roots = Array.from(document.querySelectorAll("fieldset,legend,input,button"))
        node.setSelectionRange(1, 4)
        const extra = document.createElement("em")
        node.closest("div").after(extra)
    }""")
    held[0].continue_()
    page.wait_for_load_state("load")
    expect(page.locator("legend").first).to_have_text("Early: 0")
    expect(page.locator("section button").first).to_be_disabled()
    expect(page.locator("em")).to_have_count(0)
    assert page.evaluate("""roots.every(x => x.isConnected) &&
        early === document.activeElement &&
        early.selectionStart === 1 && early.selectionEnd === 4""")
    page.get_by_text("Reverse").evaluate("button => button.click()")
    assert page.evaluate('document.querySelectorAll("fieldset")[1].contains(early)')
    expect(page.locator("fieldset")).to_have_count(3)


def check_fallback(page, other):
    """Only the browser runs effects, opt-outs and unsupported setup."""
    expect(page.locator("p")).to_have_text(["Ready", "Browser only", "Browser API"])
    assert page.evaluate("window.mountCount") == 1
    assert other.evaluate("window.mountCount") == 1
    page.goto(page.url + "numbers")
    page.locator("button").first.click()
    expect(page.locator("button")).to_have_text(["120", "120"])


def check_board_read_failure(root, page, origin):
    """Recover from an unavailable SQLite file without mounting an empty board."""
    database = root / "roadrunner-tasks.sqlite3"
    # The readiness request may already have initialized the temporary database.
    if database.exists():
        database.rename(root / "initial.sqlite3")
    database.mkdir()
    page.goto(origin)
    retry = page.get_by_role("button", name="Retry loading")
    expect(retry).to_be_visible()
    expect(page.get_by_label("New task")).to_have_count(0)
    database.rmdir()
    retry.click()
    expect(page.locator("output")).to_have_text("Saved")
    assert page.request.post(origin + "/_rpc/load-board", data=[]).status == 404


def check_tasks(page, other):
    """Exercise optimistic writes, history, failure recovery and stale tabs."""
    status = page.locator("output")
    titles = page.locator("li span")
    expect(status).to_have_text("Saved")
    expect(other.locator("output")).to_have_text("Saved")

    def add(tab, title):
        tab.get_by_label("New task").fill(title)
        tab.get_by_role("button", name="Add").click()

    page.route("**/_rpc/save-board", lambda route: route.fulfill(status=500), times=1)
    add(page, "First")
    expect(titles).to_have_text(["First"])
    expect(status).to_have_text("Save failed")
    page.get_by_role("button", name="Retry save").click()
    expect(status).to_have_text("Saved")
    held = []
    page.route("**/_rpc/save-board", lambda route: held.append(route), times=1)
    with page.expect_request("**/_rpc/save-board"):
        add(page, "<b>Second</b>")
    expect(status).to_have_text("Saving…")
    add(page, "Temporary")
    expect(titles).to_have_count(3)
    held[0].continue_()
    expect(status).to_have_text("Saved")
    page.get_by_role("button", name="Undo").click()
    expect(titles).to_have_text(["<b>Second</b>", "First"])
    expect(page.locator("li b")).to_have_count(0)
    page.get_by_label("Oldest first").check()
    expect(titles).to_have_text(["First", "<b>Second</b>"])
    page.locator("li input").first.check()
    page.get_by_label("Open only").check()
    expect(titles).to_have_text(["<b>Second</b>"])
    page.get_by_role("button", name="Undo").click()
    expect(titles).to_have_text(["First", "<b>Second</b>"])
    draft = page.get_by_label("New task")
    draft.fill("Unsubmitted")
    expect(page.get_by_role("button", name="Redo")).to_be_enabled()
    page.get_by_role("button", name="Redo").click()
    expect(draft).to_have_value("Unsubmitted")
    expect(titles).to_have_text(["<b>Second</b>"])
    expect(status).to_have_text("Saved")
    add(other, "Stale")
    expect(other.locator("output")).to_contain_text("Conflict")
    other.get_by_role("button", name="Undo").click()
    expect(other.locator("output")).to_contain_text("Conflict")
    for invalid in [
        '[["bad", "title", true]]',
        '[[1,"a",true],[1,"b",false]]',
        "[] trailing",
    ]:
        response = page.request.post(page.url + "_rpc/save-board", data=["[]", invalid])
        assert response.status == 500
    initial = page.request.get(page.url).text()
    assert "&lt;b&gt;Second&lt;/b&gt;" in initial
    assert 'checked=""' in initial
    page.reload()
    expect(titles).to_have_text(["<b>Second</b>", "First"])
    expect(page.locator("li input").last).to_be_checked()
    page.get_by_role("button", name="Delete").first.click()
    expect(titles).to_have_text(["First"])
    expect(status).to_have_text("Saved")


def check_props(page, other):
    """Decode per-request data as text even with HTML and JSON delimiters."""
    name = 'Zoë "🐦" & </template><img src=x>'
    page.goto(page.url + "?" + urlencode({"name": name}))
    buttons = page.get_by_role("button")
    expect(buttons).to_have_text(
        [f"Hello, {name}.", "Hello, Friend.", f"Welcome, {name}"]
    )
    buttons.first.click()
    buttons.last.click()
    expect(buttons).to_have_text([f"Hello, {name}!", "Hello, Friend.", name])
    expect(page.locator("img")).to_have_count(0)
    expect(other.get_by_role("button").first).to_have_text("Hello, Visitor.")


def check_clicks(page, other):
    """Keep state per mount across repeated renders and independent tabs."""
    buttons = page.get_by_role("button")
    expect(buttons).to_have_text(["0", "0", "Show"])
    buttons.first.click()
    buttons.first.click()
    buttons.nth(1).click()
    buttons.last.click()
    expect(buttons).to_have_text(["2", "1", "Hide"])
    expect(other.get_by_role("button")).to_have_text(["0", "0", "Show"])


def check_components(page, other):
    """Exercise local state, nested regions, keyed moves and fresh mounts."""
    cards = page.locator("section fieldset")
    legends = page.locator("legend")
    initial = ["North: 0", "South: 0", "Spare: 0"]
    expect(legends).to_have_text(initial)
    cards.first.get_by_role("button").click()
    page.locator("aside button").click()
    cards.first.get_by_role("checkbox").check()
    expect(cards.first.get_by_role("button")).to_be_disabled()
    expect(cards.first.locator("small")).to_have_text("Locked")
    name = cards.first.get_by_role("textbox")
    name.fill("Edited")
    name.evaluate("""node => {
        window.edited = node;
        node.setSelectionRange(1, 4);
    }""")
    reverse = page.get_by_role("button", name="Reverse")
    reverse.evaluate("button => button.click()")
    expect(legends).to_have_text(["South: 0", "Edited: 1", "Spare: 1"])
    assert page.evaluate("""document.activeElement === edited &&
        edited.selectionStart === 1 && edited.selectionEnd === 4""")
    expect(cards.last.get_by_role("checkbox")).to_be_checked()
    cards.last.get_by_role("checkbox").uncheck()
    expect(cards.last.locator("small")).to_have_count(0)
    cards.last.get_by_role("button").click()
    expect(legends).to_have_text(["South: 0", "Edited: 2", "Spare: 1"])
    reverse.click()
    page.get_by_role("button", name="Remove first").click()
    expect(legends).to_have_text(["South: 0", "Spare: 1"])
    page.get_by_role("button", name="Restore").click()
    expect(legends).to_have_text(["North: 0", "South: 0", "Spare: 1"])
    assert page.evaluate("!edited.isConnected")
    expect(other.locator("legend")).to_have_text(initial)


def check_regions(first, second):
    """Retain detached nodes to detect leaked listeners and nested watchers."""
    region = first.locator("div")
    expect(region).to_have_text("beforeInside0after")
    first.locator(".inside").click()
    expect(region).to_have_text("beforeInside1after")
    expect(first.locator("small")).to_have_text("1")
    first.get_by_role("button", name="Stop").click()
    expect(first.locator("small")).to_have_count(0)
    first.evaluate("""() => {
        window.oldButton = document.querySelector(".inside");
        window.oldLabel = document.querySelector("strong");
    }""")
    log = first.locator("#logbook")
    expect(log).to_have_text("Direct Keyed")
    first.get_by_label("Direct").fill("A")
    first.get_by_label("Keyed").fill("B")
    expect(first.locator("section em")).to_have_text(["A", "B"])
    first.evaluate("window.oldFields = [...document.querySelectorAll('section input')]")
    toggle = first.get_by_role("button", name="Toggle")
    toggle.click()
    expect(region).to_have_text("beforeafter")
    expect(first.locator("section input, section em")).to_have_count(0)
    first.evaluate("""oldFields.forEach(input => {
        input.value = "leaked";
        input.dispatchEvent(new Event("input"));
    })""")
    expect(log).to_have_text("Direct Keyed A B stop stop")
    first.evaluate("oldButton.click()")
    first.get_by_role("button", name="Next").click()
    expect(first.locator("output")).to_have_text("2")
    expect(first.locator("small")).to_have_count(0)
    assert first.evaluate("oldLabel.textContent") == "1"
    toggle.click()
    expect(region).to_have_text("beforeInside2after")
    expect(log).to_have_text("Direct Keyed A B stop stop Direct Keyed")
    expect(first.locator("section em")).to_have_text(["Direct", "Keyed"])
    expect(second.locator("strong")).to_have_text("0")
    check_keyed_rows(first)
    pending = []
    first.route("**/_rpc/pending-read", lambda route: pending.append(route))
    mount = first.get_by_role("button", name="Mount")
    with first.expect_request("**/_rpc/pending-read"):
        mount.click()
    expect(first.locator("aside")).to_have_text("Waiting")
    with first.expect_event(
        "requestfailed", predicate=lambda r: r.url.endswith("/pending-read")
    ):
        mount.click()
    expect(first.locator("aside p")).to_have_count(0)


def check_keyed_rows(page):
    """Keep native input state through reordering, insertion and removal."""
    rows = page.locator("li")
    field = rows.first.locator("input")
    field.fill("Edited Ada")
    page.evaluate("""() => {
        window.saved = document.activeElement;
        saved.setSelectionRange(1, 6, "backward");
        window.blurs = 0;
        saved.addEventListener("blur", () => blurs++);
        document.getElementById("flip").click();
    }""")
    expect(rows.locator("span")).to_have_text(["Lin 2", "Grace 2", "Ada 2"])
    page.evaluate("document.getElementById('add').click()")
    page.get_by_role("button", name="Next").evaluate("button => button.click()")
    expect(rows.locator("span")).to_have_text(["Pat 3", "Lin 3", "Grace 3", "Ada 3"])
    expect(rows.last).to_have_attribute("title", "3")
    assert page.evaluate("saved === document.querySelector('li:last-of-type input')")
    assert page.evaluate("document.querySelectorAll('[key]').length") == 0
    page.evaluate("window.removed = document.querySelector('li button')")
    rows.last.locator("button").evaluate("button => button.click()")
    expect(rows).to_have_count(1)
    page.evaluate("removed.click()")
    expect(rows.locator("span")).to_have_text("Ada 3")
    expect(rows.locator("input")).to_have_value("Edited Ada")
    assert page.evaluate("""() => [
        saved === document.activeElement, saved.selectionStart, saved.selectionEnd,
        saved.selectionDirection, blurs
    ]""") == [True, 1, 6, "backward", 0]


def check_greeting(page, origin):
    """Exercise a Scheme callback and a server service over native Fetch."""
    page.goto(origin)
    name = "<script>window.injected=true</script> 🌵"
    page.locator("#name").fill(name)
    with page.expect_response(origin + "/_rpc/greet") as reply:
        page.get_by_role("button", name="Greet").click()
    assert reply.value.status == 200
    expect(page.locator("#reply")).to_have_text("Hello, " + name + "!")
    assert page.evaluate("window.injected === undefined")
    page.route("**/_rpc/greet", lambda route: route.fulfill(status=500))
    page.get_by_role("button", name="Greet").click()
    expect(page.locator("#reply")).to_have_text("Could not greet you.")


def check_counter(page, origin):
    label = """'"</script><script>window.injected=true</script>& ☀"""
    page.goto(origin + "/?" + urlencode({"label": label}))
    button = page.locator("#counter")
    button.click()
    button.click()
    expect(button).to_have_text(label + " 2")
    assert page.evaluate("window.injected === undefined")


def check_browser(app, check):
    """Run a page check against a temporary Uvicorn server."""
    with closing(socket.socket()) as sock, sync_playwright() as playwright:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            check(page, f"http://127.0.0.1:{port}")
            assert not errors, errors
            browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
