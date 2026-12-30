"""Exercise the example over TCP in Chromium and measure staging and delivery."""

import socket
import tempfile
import threading
import time
from contextlib import closing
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
