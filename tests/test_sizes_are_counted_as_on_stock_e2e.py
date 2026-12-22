"""`Request.sizes()` counts what stock Firefox with Playwright counts.

The same steps on Playwright's own Firefox and then on ours, against one local server: a document, a POST, a compressed body, a body cut short of its
Content-Length, and a request that a route sends on with another method, headers and body. The two browsers send headers of their own (their versions
and languages differ), so the request headers are compared as the gap between `requestHeadersSize` and Playwright's arithmetic over the request's own
`all_headers()`; the other three fields are compared as they are.

`responseHeadersSize` is compared the same way, as the gap to the arithmetic over each browser's own `response.headers_array()`: stock Firefox with
Playwright splits every response header but `Set-Cookie` on "," and counts the name of `Date` twice, six bytes that are not on the wire, so its number
is not the expected one. Ours is held to the bytes the server wrote, status line to the empty line, on every path.
"""
from __future__ import annotations

import gzip
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

import pytest

from _persona_live import stock_playwright
from _popup_geometry import in_a_thread_of_its_own
from _servers import LocalServer
from _waits import wait_until

pytestmark = pytest.mark.e2e

PATHS = ("/", "/post", "/gzip", "/cut", "/routed", "/cookies")
ARRIVED: dict = {}
WRITTEN: dict = {}


class _Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def flush_headers(self):
        WRITTEN[self.path] = len(b"".join(self._headers_buffer))
        super().flush_headers()

    def _answer(self, body, *extra, length=None):
        self.send_response(200)
        for name, value in extra:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body) if length is None else length))
        self.end_headers()
        self.wfile.write(body)

    def _serve(self):
        sent = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        ARRIVED[self.path] = (self.command, len(sent), self.headers.get("x-added"))
        if self.path == "/gzip":
            self._answer(gzip.compress(b"abcdefgh" * 500, mtime=0), ("Content-Encoding", "gzip"))
        elif self.path == "/cut":
            self.close_connection = True
            self._answer(b"x" * 10, ("Content-Type", "text/plain"), length=5000)
        elif self.path == "/cookies":
            self._answer(b"ok", ("Set-Cookie", "a=1; Path=/"), ("Set-Cookie", "b=2; Path=/"))
        else:
            self._answer(b"<!doctype html><title>sizes</title>" + b" " * 952, ("Content-Type", "text/html"))

    do_GET = do_POST = do_PUT = _serve


@pytest.fixture
def site():
    server = LocalServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield "http://127.0.0.1:%d" % server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def _steps(browser, site):
    """What the client counts for each request of `PATHS` and what reached the server; and, per path, the bytes of the response's head as the client
    counted them and as the server wrote them."""
    ARRIVED.clear()
    WRITTEN.clear()
    context = browser.new_context()
    context.route("**/routed", lambda route: route.continue_(
        method="PUT", headers=dict(route.request.headers, **{"x-added": "1"}), post_data=b"abcd" * 10))
    page = context.new_page()
    ended = {}
    for event in ("requestfinished", "requestfailed"):
        page.on(event, lambda request, event=event: ended.setdefault(urlsplit(request.url).path, (event, request)))

    def heard(path):
        assert wait_until(lambda: path in ended, 30, lambda: page.wait_for_timeout(100)), "no end heard for %s: %r" % (path, list(ended))

    page.goto(site + "/")
    heard("/")
    for path, options in (("/post", {"method": "POST", "body": "y" * 40}), ("/gzip", {}), ("/cut", {}), ("/routed", {}), ("/cookies", {})):
        page.evaluate("([url, options]) => fetch(url, options).then(r => r.arrayBuffer()).then(() => 1, () => 0)", [path, options])
        heard(path)
    counted, heads = {}, {}
    for path in PATHS:
        event, request = ended[path]
        sizes = request.sizes()
        arithmetic = 4 + len(request.method if path != "/routed" else "PUT") + len(path) + 8 + sum(
            len(h["name"]) + len(h["value"]) + 4 for h in request.headers_array())
        sizes["requestHeadersSize"] -= arithmetic
        response = request.response()
        heads[path] = (sizes["responseHeadersSize"], WRITTEN.get(path))
        sizes["responseHeadersSize"] -= 4 + 8 + 3 + len(response.status_text) + 2 + sum(
            len(h["name"]) + len(h["value"]) + 4 for h in response.headers_array())
        counted[path] = (event, sizes, ARRIVED.get(path), response.header_values("set-cookie"))
    context.close()
    return counted, heads


def _on_stock(site):
    with stock_playwright()() as p:
        browser = p.firefox.launch()
        try:
            return _steps(browser, site)
        finally:
            browser.close()


def test_sizes_are_those_of_stock_firefox(firefox_binary, site):
    from invisible_playwright import InvisiblePlaywright
    stock, _ = in_a_thread_of_its_own(lambda: _on_stock(site))
    with InvisiblePlaywright(seed=4261, binary_path=firefox_binary, headless=True) as browser:
        ours, heads = _steps(browser, site)
    assert ours == stock, "ours %r, stock %r" % (ours, stock)
    assert {path: counted for path, (counted, _) in heads.items()} == {path: written for path, (_, written) in heads.items()}, heads
