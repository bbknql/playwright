"""A frame of another site answers a script of the client after its top page kept its main thread busy right after inserting it, as on every Firefox.

A top page of site A inserts an ``<iframe>`` of site B (another site, so another content process) and then keeps its main thread busy for a while, with an inline script. The process of A is the
one that announces the ``about:blank`` document the frame starts with, and it does so while its Juggler channel is between two actors: its announcements go out late, after the ones of the process
of B, which holds the frame's real document. A page cannot see any of that; a client sees it as a frame that does not answer: ``frame.evaluate`` in the frame of B never returns, or fails with
"Execution context was destroyed", because the client stayed on the worlds of the document the frame had left.

The test serves A at ``/page`` (the iframe, then a script that spins for ``BUSY_MS`` on ``performance.now()``) and B at ``/b`` (a script that writes ``window.__mark``), opens A, waits until the
frame of B is in ``page.frames`` (a condition with a deadline), and then reads the mark from the frame with the client's own bounded wait (``wait_for_function``, with a timeout of its own), so a
frame that does not answer is a red with a message that says so, never a call that blocks without an end. The value read must be the one that B wrote, with B's host.

Red on an engine whose Juggler mux lets a late announcement of the process the frame left end the worlds of the process that holds it.
"""
from __future__ import annotations

from urllib.parse import urlsplit

import pytest

from _evidence_on_failure import FailureEvidence
from _fission_frames import Sites, launch, new_page, wait_for

pytestmark = pytest.mark.e2e

#: How long the top page keeps its main thread busy after it inserted the frame. More than the 72 ms that separated the buffer of the top page's process from the announcements of the
#: process of the frame in a green run, so that the announcements of the top page's process are the later ones.
BUSY_MS = 600
#: How long the frame of B may take to be in ``page.frames`` (the condition of the wait).
FRAME_DEADLINE_S = 30
#: How long the client's own wait for the mark of B may take, in milliseconds: the deadline of the read, so a frame that never answers ends the test here and not at the test runner's timeout.
READ_TIMEOUT_MS = 30000

#: The top page: the frame of the other site, then the spin that keeps the thread busy.
TOP_PAGE = ("<!doctype html><body><iframe id=f src=\"%s\"></iframe>"
            "<script>const t0 = performance.now(); while (performance.now() - t0 < " + str(BUSY_MS) + ") {}</script>")
#: The page of site B: the value the test reads from its frame.
FRAME_PAGE = '<!doctype html><body><script>window.__mark = "B:" + location.host;</script>'


def test_a_frame_of_another_site_answers_after_its_top_page_held_its_thread(firefox_binary):
    with FailureEvidence("a-frame-of-another-site-answers-after-a-busy-top") as evidence:
        evidence.arm()
        with Sites() as sites:
            frame_url = sites.url("B", "/b")
            sites.route("A", "/page", TOP_PAGE % frame_url)
            sites.route("B", "/b", FRAME_PAGE)
            with launch(firefox_binary) as browser:
                _, page = new_page(browser)
                page.goto(sites.url("A", "/page"))
                arrived = wait_for(page, lambda: any(f.url == frame_url for f in page.frames), FRAME_DEADLINE_S)
                frames = [f.url for f in page.frames]
                assert arrived, "the frame of site B (%s) did not show up in page.frames within %s s; page.frames = %r" % (frame_url, FRAME_DEADLINE_S, frames)
                frame = next(f for f in page.frames if f.url == frame_url)
                try:
                    frame.wait_for_function("() => window.__mark", timeout=READ_TIMEOUT_MS)
                    mark = frame.evaluate("() => window.__mark")
                except Exception as exc:  # the client's own timeout, or "Execution context was destroyed"
                    raise AssertionError(
                        "the frame of site B (%s) did not answer a script of the client within %d ms after its top page held its thread for %d ms: %s: %s; page.frames = %r"
                        % (frame_url, READ_TIMEOUT_MS, BUSY_MS, type(exc).__name__, str(exc)[:300], frames)) from exc
                written = "B:" + urlsplit(frame_url).netloc      # what B's page wrote: its host with the port of the lab's server
                assert mark == written, "the frame of site B answered %r, not what its page wrote (%r)" % (mark, written)
