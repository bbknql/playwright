"""The ``sendBeacon`` a page sends from ``pagehide`` as its tab closes does arrive: over up to ten tabs, one that does is found.

A beacon of a closing tab can be lost, by retail too, so no single one is owed. Firefox opens the channel of a beacon through the process of
the page (``HttpChannelParent::DoAsyncOpen`` waits for the background channel of the child, ``ActorDestroy`` fails the open), and that process
goes with the tab; a ``fetch(..., {keepalive: true})`` is carried out by the parent process (``FetchService``). Measured on Windows, run
50978364452: retail 159.0 lost the beacon of a closing tab 4 times of 6090, this engine 21 of 3254, and neither ever lost the keepalive.

So the test closes up to ten tabs, waits for the keepalive of each (the request the browser does promise: it says the ``pagehide`` ran and
the tab is gone), and stops at the first whose beacon has arrived. It is red when none of the ten does: at the measured rate of this engine,
ten losses in a row do not happen by chance, so a browser that never sends the beacon of a closing tab is found. The 15 s are the guard of an
event that never comes, not the time of one that does.
"""
from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace

import pytest

from _servers import LocalServer
from _waits import Timeline, wait_until

pytestmark = pytest.mark.e2e

TABS = 10
DEADLINE = 15.0

PAGE = b"""<!doctype html><title>leaving</title><script>
const tab = new URLSearchParams(location.search).get('tab');
addEventListener('pagehide', () => {
  navigator.sendBeacon('/beacon?tab=' + tab, 'x');
  fetch('/keepalive?tab=' + tab, {method: 'POST', body: 'x', keepalive: true});
});
</script>"""


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _answer(self, body, ctype="text/plain"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._answer(PAGE, "text/html; charset=utf-8") if self.path.startswith("/leaving") else self._answer(b"ok")

    def do_POST(self):
        self.server.timeline.add("server", self.path)
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._answer(b"ok")


@pytest.fixture
def site():
    srv = LocalServer(("127.0.0.1", 0), _Handler)
    srv.timeline = Timeline()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield SimpleNamespace(url="http://127.0.0.1:%d" % srv.server_address[1], timeline=srv.timeline)
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_beacon_of_a_closing_tab_arrives_for_one_of_ten_tabs(firefox_binary, site):
    from invisible_playwright import InvisiblePlaywright

    def arrived(prefix):
        return [u for u in site.timeline.of("server") if u.startswith(prefix)]

    with InvisiblePlaywright(seed=4261, binary_path=firefox_binary, headless=True) as browser:
        context = browser.new_context()
        keeper = context.new_page()        # stays open: what closes is one tab, not the context
        site.timeline.begin()
        closed = 0
        for tab in range(TABS):
            page = context.new_page()
            page.goto("%s/leaving?tab=%d" % (site.url, tab), wait_until="load")
            page.close()
            closed = tab + 1
            expected = "/keepalive?tab=%d" % tab
            wait_until(lambda path=expected: path in arrived("/keepalive"), DEADLINE, lambda: keeper.wait_for_timeout(50))
            assert expected in arrived("/keepalive"), "the keepalive POST of closed tab %d never arrived\nevents:\n%s" % (tab, site.timeline.render())
            if arrived("/beacon"):
                break
        # the last beacon can still be on its way when the keepalive of its tab is in
        wait_until(lambda: arrived("/beacon"), DEADLINE, lambda: keeper.wait_for_timeout(50))
    assert arrived("/beacon"), "no beacon of %d closed tabs arrived\nevents:\n%s" % (closed, site.timeline.render())
