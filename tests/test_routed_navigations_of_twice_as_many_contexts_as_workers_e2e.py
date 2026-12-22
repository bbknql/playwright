"""Issue #592: as many routed contexts as the transport has workers, all navigating at once, never deadlock.

The shape of the report: twice `InProcessTransport.WORKERS` contexts, each with `ctx.route("**/*", continue)`, and `asyncio.gather` of their
`page.goto` to a local page. The engine holds every request of an intercepted page and waits for the client's `Route.continue`; the navigations
used to occupy the transport's workers while they waited, so the `Route.continue` commands queued behind them and every `goto` ran into its
timeout. Red on the code that answers a command that waits on the worker that took it; green when the commands that wait are answered from
threads of their own and the commands that answer the held requests are never queued behind them.

The unit twin, with no browser: tests/test_intercepted_navigations_never_wait_for_a_free_worker.py.
"""
from __future__ import annotations

import asyncio
import threading
from http.server import BaseHTTPRequestHandler

import pytest

from _servers import LocalServer

pytestmark = pytest.mark.e2e

PAGE = b"<!doctype html><html><head><meta charset=utf-8><title>routed</title></head><body><p id=t>routed page</p></body></html>"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


def test_gotos_of_twice_as_many_routed_contexts_as_workers_all_end(firefox_binary):
    from invisible_playwright._juggler.transport import InProcessTransport
    from invisible_playwright.async_api import InvisiblePlaywright

    contexts_count = 2 * InProcessTransport.WORKERS
    server = LocalServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    seen = []

    async def run():
        async with InvisiblePlaywright(seed=5921, binary_path=firefox_binary, headless=True) as browser:
            pages = []
            for n in range(contexts_count):
                context = await browser.new_context()

                async def keep_going(route):
                    seen.append(route.request.url)
                    await route.continue_()
                await context.route("**/*", keep_going)
                pages.append(await context.new_page())
            responses = await asyncio.wait_for(asyncio.gather(*[page.goto(url) for page in pages]), 120)
            return [r.status for r in responses], [await page.text_content("#t") for page in pages]

    try:
        statuses, texts = asyncio.run(asyncio.wait_for(run(), 240))
    finally:
        server.shutdown()
        server.server_close()
    assert statuses == [200] * contexts_count, "statuses of the %d routed navigations: %r" % (contexts_count, statuses)
    assert texts == ["routed page"] * contexts_count, "the pages after the navigations read %r" % (texts,)
    assert len(seen) >= contexts_count, "the routes saw %d requests for %d navigations" % (len(seen), contexts_count)
