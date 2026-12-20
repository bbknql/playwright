"""A click whose release the client holds must not lose the transient activation of its press: the `filechooser` of `<input type=file>` still comes.

What a page can read: a click on `<input type=file>` opens the file picker only while the document has TRANSIENT user activation (`navigator.userActivation.isActive`,
which the press makes true and which Gecko lets run out after 5 s: `HTMLInputElement::InitFilePicker` consumes it in `IsPickerBlocked`). When the activation has
run out, the click still lands (the page hears `pointerdown`, `pointerup` and `click` on the input) but no picker opens, so no `filechooser` event reaches the client.

THE DEFECT THIS TEST IS RED ON. The core plans a click as one stroke on the CLIENT's clock: the press at 0 and the release at `dwell` (`_click_at_point`,
`invisible_core/juggler/actions.py`). `Stroke.send` (`invisible_core/juggler/_stroke.py`) calls `hold_until(at)`, a `time.sleep`, BEFORE it writes the command, so the
release is not written until a thread of this process, that sleeps, wakes. If that thread wakes late the release reaches the page late, while the engine gave the
activation to the press, on the engine's own clock, and it runs out. The time a thread takes to wake is a property of the machine, not of the product, so the
test does not ask for a late thread: it makes the hold last until the page says the activation has run out, on the condition and not on a duration.

HOW THE STIMULUS WORKS (a monkeypatch of `Stroke.send` and `Stroke.hold_until`, for the duration of the test only):
  * `send` records, per stroke, the type of each `Page.dispatchMouseEvent` it has written;
  * `hold_until`, when the stroke has written a `mousedown` and no `mouseup` after it (the hold BETWEEN the press and the release), does not return until the page reads
    `navigator.userActivation.isActive === false` after its own `pointerdown` was heard. The read goes from the thread that holds, through the server of this process
    (`InProcessTransport._server`, `PageDispatcher.injected`), the way `tests/test_a_page_function_called_by_the_client_sees_only_page_frames_e2e.py` reads a page from
    the thread of a handler: the sync client of the test cannot be used from there. The only limit is the 30 s of the whole suite; when it runs out the test says
    `BLOCKED` with the name of what it was waiting for.
  * a core that writes the release together with the press (the engine holds it for the plan) never calls `hold_until` between the two: the wrapper finds no hold, the
    activation is intact when the click lands and the `filechooser` comes. A hold that is found and a `filechooser` that comes anyway is a test that proved nothing, and fails.

THE EXITS:
  green      the `filechooser` arrived (and no hold between the press and the release was needed to get it);
  LOST       the click landed, the client held the release, the page read the activation false before the release, and no `filechooser` came within 30 s;
  BLOCKED    the page never said what the hold waits for (no `pointerdown`, activation that never ran out, a read that failed) within 30 s;
  NOT PROVED a hold was found and the event arrived all the same: the stimulus did not do what it is for.
"""
from __future__ import annotations

import time

import pytest

from _waits import wait_until

pytestmark = pytest.mark.e2e

DEADLINE_MS = 30_000
#: The page records, in the DOM (the utility world the client reads from sees attributes, not the expandos of the page's own world), that it heard the press and
#: that the click landed. The listeners are the page's own and change nothing of the activation.
PAGE = (
    "<!doctype html><title>t</title><input type=file>"
    "<script>"
    "addEventListener('pointerdown', () => { document.documentElement.dataset.pressed = '1'; }, true);"
    "addEventListener('click', () => { document.documentElement.dataset.clicked = '1'; }, true);"
    "</script>"
)
#: `[the page heard the pointerdown, the document has transient activation]`, read in a world that shares the document with the page.
READ = "() => [document.documentElement.dataset.pressed === '1', navigator.userActivation.isActive]"
CLICKED = "() => document.documentElement.dataset.clicked === '1'"


@pytest.fixture
def in_process_browser(firefox_binary):
    """Our own client in this process. Its server is the one at the other end of its transport (`InProcessTransport._server`, `transport.py`)."""
    from invisible_playwright import InvisiblePlaywright
    with InvisiblePlaywright(seed=4271, binary_path=firefox_binary, headless=True) as browser:
        yield browser


class _Holds:
    """What the stimulus saw, for the message of the verdict."""

    def __init__(self):
        self.holds = 0               # holds found between a press and its release
        self.reads = 0               # reads of the page made while holding
        self.seen_active = False     # a read said: pointerdown heard AND the document has transient activation
        self.expired = False         # a read said: pointerdown heard AND the document has no transient activation any more
        self.blocked = None          # why the hold gave up (the name of what it waited for), or None

    def said(self):
        return "holds between press and release: %d; reads of the page: %d; activation seen true after the press: %s; read false before the release: %s" % (
            self.holds, self.reads, self.seen_active, self.expired)


def _pump_the_hold():
    """The step of the poll of `wait_until`: lets the page and the engine move between two reads of the activation."""
    time.sleep(0.05)


def _hold_until_the_activation_has_run_out(holds, injected, frame_id):
    """Does not return until a read of the page says that it heard the press and that its activation has run out, or the deadline of the suite passes."""
    def look():
        try:
            pressed, active = injected.call(frame_id, READ, timeout=DEADLINE_MS / 1000.0)
        except Exception as failure:     # the read itself failed: say so, and stop holding
            holds.blocked = "a read of navigator.userActivation.isActive from the page, which failed (%s: %s)" % (type(failure).__name__, failure)
            return True
        holds.reads += 1
        if pressed and active:
            holds.seen_active = True
        if pressed and not active:
            holds.expired = True
            return True
        return False
    if not wait_until(look, DEADLINE_MS / 1000.0, _pump_the_hold) and holds.blocked is None:
        holds.blocked = "navigator.userActivation.isActive read false after the pointerdown of the page (%s)" % holds.said()


def _hold_between_press_and_release(monkeypatch, page, holds):
    """Wrap `Stroke.send` and `Stroke.hold_until` for this test only (monkeypatch undoes both)."""
    from invisible_core.juggler import _stroke

    impl = page._impl_obj
    server = impl._connection._transport._server
    dispatcher = server.object(impl._guid)
    injected, frame_id = dispatcher.injected, dispatcher.main_frame_id
    original_send, original_hold = _stroke.Stroke.send, _stroke.Stroke.hold_until

    def send(stroke, method, params, at_ms, **options):
        kind = params.get("type") if method == "Page.dispatchMouseEvent" else None
        original_send(stroke, method, params, at_ms, **options)
        if kind is not None:     # recorded AFTER the call: the hold of this very command comes from inside `original_send`, before it is written
            stroke.__dict__.setdefault("_probe_mouse_events", []).append(kind)

    def hold_until(stroke, at_ms):
        buttons = [kind for kind in stroke.__dict__.get("_probe_mouse_events", []) if kind in ("mousedown", "mouseup")]
        if buttons and buttons[-1] == "mousedown":     # a press is down and its release is not written yet: this is the hold between the two
            holds.holds += 1
            _hold_until_the_activation_has_run_out(holds, injected, frame_id)
        original_hold(stroke, at_ms)

    monkeypatch.setattr(_stroke.Stroke, "send", send)
    monkeypatch.setattr(_stroke.Stroke, "hold_until", hold_until)


def test_a_click_whose_release_the_client_holds_keeps_its_activation_and_the_chooser_comes(in_process_browser, monkeypatch):
    page = in_process_browser.new_page()
    page.set_content(PAGE)
    holds = _Holds()
    _hold_between_press_and_release(monkeypatch, page, holds)

    clicked, arrived, failure = [], None, None
    try:
        with page.expect_file_chooser(timeout=DEADLINE_MS) as info:
            page.click("input")
            clicked.append(True)
        arrived = info.value
    except Exception as error:
        failure = error

    if holds.blocked is not None:
        pytest.fail("BLOCKED: the hold between the press and the release did not end: it was waiting for %s" % holds.blocked, pytrace=False)
    if not clicked:
        pytest.fail("the click itself failed before any event could come (%s: %s); %s" % (type(failure).__name__, failure, holds.said()), pytrace=False)
    landed = page.evaluate(CLICKED)
    if arrived is not None:
        if holds.holds:
            pytest.fail("NOT PROVED: the hold did not expire the activation (%s), yet the `filechooser` arrived: the stimulus proved nothing" % holds.said(), pytrace=False)
        return
    if not holds.holds:
        pytest.fail("LOST: the `filechooser` never reached the client within %d s and no hold between the press and the release was found, so the cause is not the one this "
                    "test is for (%s; the click landed: %s; the wait said %s: %s)" % (DEADLINE_MS // 1000, holds.said(), landed, type(failure).__name__, failure), pytrace=False)
    pytest.fail("LOST: the release reached the page after its activation had expired (the client held it on its own clock); the click itself landed: %s. Seen: %s; the wait for "
                "the `filechooser` said %s: %s" % (landed, holds.said(), type(failure).__name__, failure), pytrace=False)
