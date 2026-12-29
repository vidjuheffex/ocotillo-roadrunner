"""Exercise the example over TCP in Chromium and measure staging and delivery."""

import socket
import threading
import time
from contextlib import closing
from urllib.parse import urlencode

import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.testclient import TestClient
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
            label = """'"</script><script>window.injected=true</script>& ☀"""
            page.goto(f"http://127.0.0.1:{port}/?" + urlencode({"label": label}))
            button = page.locator("#counter")
            button.click()
            button.click()
            expect(button).to_have_text(label + " 2")
            assert page.evaluate("window.injected === undefined")
            assert not errors, errors
            browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
