"""A message the client sends with no reply is applied before the next message of the same connection: the file chooser's subscription arms the engine before the click.

`page.expect_file_chooser()` subscribes with `updateSubscription` (the client's `send_no_reply`: it waits for no answer) and the click comes
right after on the same connection. The server ran the messages of a connection on a pool of workers in no order, so the click could reach
the engine BEFORE the subscription had armed `Page.setInterceptFileChooserDialog`, and a click that opens the dialog before the late subscription arrives
finds nothing that intercepts it (the native dialog would open). The fix is in the transport (`Turns`): a message without a reply holds back every message that comes
after it on the connection until it has been applied.

On the old code this test makes the bad order certain instead of waiting for a machine on which it happens: the handler of the subscription is held
until the click has been APPLIED by the engine, so the click always goes first. Nothing is slept on. Two events can open the same gate (`READY`) and the
first to open it is recorded:

    old code    the click is applied while the subscription waits -> the click returns from the engine before the subscription is applied -> red on
                the order. The event itself is not what this test proves: the engine notifies `file-input-picker-opening` before it decides whether
                to intercept, and Juggler sends `Page.fileChooserOpened` without reading the interception, so a late subscription changes only whether
                the native dialog opens, and on the old code (run 50538958902, Linux and Windows) the event still came.
    new code    the click is about to wait for a turn that is still open (the subscription's) and says so -> the gate opens -> the subscription arms
                the engine and returns -> the click enters -> the event

What it proves on the new code: the click was held back by an open turn (`Turns.wait` was called for it with a previous turn not yet closed), it entered
its handler only after the subscription's handler had returned, and the event came. A code that calls `Turns.wait` for the click and holds nothing is red:
nothing marks the hold, the gate is opened by the click's own return, and the click enters its handler before the subscription has returned (the
order is then broken).

Every wait of the test has a bound with a name (`GUARD_S`, `DEADLINE_MS`) that only keeps a stuck run from hanging: a bound that runs out is reported as BLOCKED (the
test machinery did not move) or as LOST (the event did not come), never as a verdict on the order.
"""
from __future__ import annotations

import threading

import pytest

pytestmark = pytest.mark.e2e

#: Only a guard against a hang: the gate below opens within a click's time on any healthy run.
GUARD_S = 60
DEADLINE_MS = 30_000
PAGE = "<!doctype html><title>t</title><input type=file>"
SUBSCRIBED = "updateSubscription(fileChooser) applied"
CLICK_ENTERED = "click entered its handler"
CLICKED = "click returned from the engine"
HELD = "the turn held the click"
APPLIED = "the click was applied by the engine"


class _Record:
    """What happened, in the order it happened, and who opened the gate first. Written from several threads."""

    def __init__(self):
        self._lock = threading.Lock()
        self.seen = []
        self.opened_by = []
        self.ready = threading.Event()

    def note(self, what):
        with self._lock:
            self.seen.append(what)

    def open_gate(self, who):
        with self._lock:
            if not self.ready.is_set():
                self.opened_by.append(who)
                self.ready.set()


@pytest.fixture
def in_process_browser(firefox_binary):
    from invisible_playwright import InvisiblePlaywright
    with InvisiblePlaywright(seed=4271, binary_path=firefox_binary, headless=True) as browser:
        yield browser


def test_the_subscription_of_the_file_chooser_arms_the_engine_before_the_click_that_follows_it(in_process_browser, monkeypatch):
    from invisible_playwright._juggler import server, transport

    record = _Record()
    original_subscribe = server.PageDispatcher.op_update_subscription
    original_click = server.FrameDispatcher.op_click

    def subscribe(self, params):
        if params.get("event") == "fileChooser" and params.get("enabled"):
            record.note("updateSubscription(fileChooser) entered")
            if not record.ready.wait(GUARD_S):
                record.note("BLOCKED")
        try:
            return original_subscribe(self, params)
        finally:
            if params.get("event") == "fileChooser" and params.get("enabled"):
                record.note(SUBSCRIBED)

    def click(self, params):
        record.note(CLICK_ENTERED)
        try:
            return original_click(self, params)
        finally:
            record.note(CLICKED)
            record.open_gate(APPLIED)

    monkeypatch.setattr(server.PageDispatcher, "op_update_subscription", subscribe)
    monkeypatch.setattr(server.FrameDispatcher, "op_click", click)

    turns = getattr(transport, "Turns", None)   # the old code has no such class: only the two hooks above are put on it
    if turns is not None:
        original_wait = turns.wait

        def wait(self, ticket, message):
            if message.get("method") == "click":
                # Only a click that is really about to wait: a turn before it that is not closed. A code that calls `wait` and holds nothing
                # marks nothing here, the gate is opened by the click's own return, and the click returns before the subscription has.
                before = getattr(ticket, "before", None)
                if before is not None and not before.is_set():
                    record.note(HELD)
                    record.open_gate(HELD)
            return original_wait(self, ticket, message)
        monkeypatch.setattr(turns, "wait", wait)

    page = in_process_browser.new_context().new_page()
    page.set_content(PAGE)
    clicked = []
    try:
        with page.expect_file_chooser(timeout=DEADLINE_MS):
            page.click("input")
            clicked.append(True)
    except Exception as failure:
        seen = list(record.seen)
        if "BLOCKED" in seen:
            pytest.fail("BLOCKED: the subscription waited %d s for a click that never came to the engine (and never to the turn); what was seen: %r; the wait said %s: %s"
                        % (GUARD_S, seen, type(failure).__name__, failure), pytrace=False)
        if not clicked:
            pytest.fail("the click itself failed before any event could come: %s: %s; what was seen: %r" % (type(failure).__name__, failure, seen), pytrace=False)
        pytest.fail("LOST: the `filechooser` event did not come within %d s; what was seen, in order: %r; "
                    "the gate was opened by %r; the wait said %s: %s" % (DEADLINE_MS // 1000, seen, record.opened_by, type(failure).__name__, failure), pytrace=False)

    seen = list(record.seen)
    assert "BLOCKED" not in seen, "BLOCKED: the subscription waited %d s for the gate (what was seen: %r)" % (GUARD_S, seen)
    assert SUBSCRIBED in seen and CLICKED in seen and CLICK_ENTERED in seen, "the subscription or the click never reached its handler: %r" % (seen,)
    assert seen.index(SUBSCRIBED) < seen.index(CLICK_ENTERED), (
        "the click entered its handler before the subscription had returned from its own: %r" % (seen,))
    assert seen.index(SUBSCRIBED) < seen.index(CLICKED), (
        "the click returned from the engine before the subscription was applied: %r" % (seen,))
    if turns is not None:
        assert record.opened_by == [HELD], (
            "the click was not held by the turn of the subscription (the gate was opened by %r; what was seen: %r)" % (record.opened_by, seen))
