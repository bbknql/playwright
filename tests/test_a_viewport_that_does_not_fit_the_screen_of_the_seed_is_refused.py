"""A viewport asked for after the launch that does not fit the usable area of the screen the seed declares is refused, and the places
that took a constant size take the viewport the session declares.

A client's `new_context(viewport=...)` and `page.set_viewport_size(...)` reached the engine with no check: 1280x720 on a seed whose screen is
1366x768 (usable area 1366x635, the work area minus the browser's own interface) gave a page an `innerHeight` of 720 beside an `outerHeight`
of 736, which no retail Firefox gives on that screen. The viewport chooses the screen (the launch's `viewport=` draws a screen that holds it),
so one asked for later is held to the screen the launch declared, and refused with a sentence that names the screen, the area and the three
ways out (`perimeter.REFUSED_PARAMETERS`). The screen travels to the server in the launch prefs (`DECLARED_SCREEN_PREF`, written by
`build_prefs` from the core's own derivation: `context_geometry` and the profile's screen).

The fallbacks that were `1280x720` (the viewport of a page of a context with none, the box of a picture of a page that cannot be measured,
the hand's bounds and start point) read the viewport the session declares: the one its launch was given, or the usable area of its screen.

No browser: the dispatchers are built the way `test_a_popup_under_the_declared_viewport_is_not_pinned.py` builds them.
"""
from __future__ import annotations

import json
import types
from unittest.mock import Mock

import pytest

from invisible_core._fpforge import generate_profile
from invisible_core.juggler.connection import EventListeners
from invisible_playwright import InvisiblePlaywright, _session
from invisible_playwright._juggler import perimeter, remote
from invisible_playwright._juggler.dispatcher import ProtocolException
from invisible_playwright._juggler.pointer import Pointer, ViewportUnknown, _Hand
from invisible_playwright._juggler.server import (DECLARED_SCREEN_PREF, DECLARED_VIEWPORT_KEY, BrowserDispatcher, PageDispatcher, Server,
                                                  declared_viewport, session_declared_screen, take_session_motion)
from _browser_census import closes_with_the_test

pytestmark = pytest.mark.unit

#: A laptop of the table: 1366x768 at 100%. Its usable area is 1366x635 (the core's `context_geometry`), which 1280x720 does not fit.
SMALL = {"screen.width": 1366, "screen.height": 768, "screen.dpr": 1.0}
#: The same pin on a 125% scale: 1920x1080 panel, 1536x864 CSS pixels.
SCALED = {"screen.width": 1920, "screen.height": 1080, "screen.dpr": 1.25}


class _Connection(EventListeners):
    def __init__(self):
        super().__init__()
        closes_with_the_test(self)
        self.sent = []

    def startup_send(self, method, params=None):
        return self.send(method, params, timeout=None)

    def send(self, method, params=None, session=None, timeout=30):
        self.sent.append((method, params))
        return {"browserContextId": "CTX"}


def _wire(pin, viewport=None):
    return json.loads(_session.declared_screen_wire(generate_profile(42, pin=pin), viewport))


def _browser(pin=SMALL, viewport=None):
    """A served browser that declares the screen of `pin`, the way `op_launch` hands it from the prefs of the launch."""
    conn = _Connection()
    prefs = {DECLARED_SCREEN_PREF: json.dumps(_wire(pin, viewport))}
    browser = BrowserDispatcher(Server(), None, conn, "151.0", declared_screen=session_declared_screen(prefs))
    conn.sent.clear()
    return browser, conn


def _refusal(call, *args):
    with pytest.raises(ProtocolException) as refused:
        call(*args)
    return str(refused.value)


# ── what the session declares, and how it reaches the server ─────────────────────────────────────────


def test_the_screen_a_launch_declares_is_the_cores_derivation_and_names_the_usable_area():
    wire = _wire(SMALL)
    assert wire["screen"] == {"width": 1366, "height": 768}
    assert wire["device"] == {"width": 1366, "height": 768}
    assert wire["scale"] == 1.0
    assert wire["area"] == {"width": 1366, "height": 635}, "the area is the work area minus the interface, not the screen"
    scaled = _wire(SCALED)
    assert scaled["device"] == {"width": 1920, "height": 1080} and scaled["scale"] == 1.25
    assert scaled["screen"] == {"width": 1536, "height": 864}, "the screen is in CSS pixels, the device size in device pixels"


def test_the_prefs_of_a_session_carry_the_screen_and_the_server_takes_it_out_before_the_profile():
    session = InvisiblePlaywright(seed=42, pin=SMALL, timezone="America/New_York", locale="en-US")
    prefs = session._build_prefs()
    assert DECLARED_SCREEN_PREF in prefs, "the server was not told the screen: nothing would hold a viewport to it"
    assert session_declared_screen(prefs)["area"] == {"width": 1366, "height": 635}
    rest, _seed, _budget = take_session_motion(prefs)
    assert DECLARED_SCREEN_PREF not in rest, "a pref of the Python launch reached the profile of the browser"


def test_a_form_that_is_not_whole_declares_no_screen():
    good = _wire(SMALL)
    for broken in (None, 5, "not json", json.dumps({}), json.dumps(dict(good, area={"width": 0, "height": 635})),
                   json.dumps({k: v for k, v in good.items() if k != "scale"})):
        assert session_declared_screen({DECLARED_SCREEN_PREF: broken} if broken is not None else {}) is None, broken


# ── the context: a viewport the screen cannot hold is refused before anything of the context is made ──────────────


def test_a_viewport_taller_than_the_area_is_refused_and_nothing_reaches_the_engine():
    browser, conn = _browser()
    sentence = _refusal(browser._apply_context_options, "CTX", {"viewport": {"width": 1280, "height": 720}})
    assert "1280x720" in sentence
    assert "1366x768 device pixels at 100% scale" in sentence, "the sentence does not name the screen of the seed"
    assert "1366x635" in sentence, "the sentence does not name the usable area"
    assert "InvisiblePlaywright(viewport=" in sentence and "another seed" in sentence and "pin the screen" in sentence
    assert conn.sent == [], "a command about the refused context reached the engine: %r" % (conn.sent,)


def test_the_sentence_is_the_declared_one_with_the_values_of_the_case():
    browser, _conn = _browser(SCALED)
    sentence = _refusal(browser._apply_context_options, "CTX", {"viewport": {"width": 1600, "height": 900}})
    assert sentence == perimeter.parameter_refusal(
        "new_context", "viewport", viewport_width=1600, viewport_height=900, area_width=1536, area_height=_wire(SCALED)["area"]["height"],
        device_width=1920, device_height=1080, scale_percent=125, screen_width=1536, screen_height=864)
    assert "{" not in sentence, "a field of the sentence was left unfilled"


def test_a_viewport_wider_than_the_area_is_refused_too():
    browser, conn = _browser()
    assert "1400x600" in _refusal(browser._apply_context_options, "CTX", {"viewport": {"width": 1400, "height": 600}})
    assert conn.sent == []


def test_a_viewport_that_fits_the_area_is_served_up_to_the_last_pixel():
    for size in ({"width": 1366, "height": 635}, {"width": 800, "height": 600}, {"width": 1, "height": 1}):
        browser, conn = _browser()
        browser._apply_context_options("CTX", {"viewport": size})
        commands = [p for m, p in conn.sent if m == "Browser.setDefaultViewport"]
        assert len(commands) == 1 and commands[0]["viewport"]["viewportSize"] == size, size


def test_the_viewport_the_core_declares_and_a_context_with_no_viewport_are_not_asked():
    browser, conn = _browser()
    browser._apply_context_options("CTX", {"viewport": declared_viewport({"width": 1366, "height": 635})})
    browser._apply_context_options("CTX", {"noDefaultViewport": True, "viewport": {"width": 9999, "height": 9999}})
    browser._apply_context_options("CTX", {})
    assert [m for m, _p in conn.sent].count("Browser.setDefaultViewport") == 1


def test_a_browser_that_declared_no_screen_holds_no_viewport_to_an_area():
    conn = _Connection()
    browser = BrowserDispatcher(Server(), None, conn, "151.0")
    conn.sent.clear()
    browser._apply_context_options("CTX", {"viewport": {"width": 5000, "height": 5000}})
    assert [m for m, _p in conn.sent].count("Browser.setDefaultViewport") == 1


# ── the page: set_viewport_size is held to the same area ─────────────────────────────────────────────


def _page_of(browser):
    page = PageDispatcher.__new__(PageDispatcher)
    page.context = types.SimpleNamespace(options={}, browser=browser)
    page.send = Mock(return_value=None)
    page.viewport_size = {"width": 1366, "height": 635}
    page.viewport_unpinned = False
    return page


def test_set_viewport_size_beyond_the_area_is_refused_before_the_engine_is_asked():
    browser, _conn = _browser()
    page = _page_of(browser)
    sentence = _refusal(page.op_set_viewport_size, {"viewportSize": {"width": 1280, "height": 720}})
    assert "page.set_viewport_size(1280x720)" in sentence and "1366x635" in sentence and "1366x768 device pixels at 100% scale" in sentence
    page.send.assert_not_called()
    assert page.viewport_size == {"width": 1366, "height": 635}, "a refused size became the viewport of the page"


def test_set_viewport_size_inside_the_area_pins_the_page():
    browser, _conn = _browser()
    page = _page_of(browser)
    page.op_set_viewport_size({"viewportSize": {"width": 1000, "height": 500}})
    page.send.assert_called_once()
    assert page.viewport_size == {"width": 1000, "height": 500}


# ── the refusal is declared, and its sentence is the one a person can act on ──────────────────────────


def test_both_refusals_are_declared_in_the_perimeter_with_their_fields():
    for operation in ("new_context", "set_viewport_size"):
        sentence = perimeter.parameter_refusal(operation, "viewport")
        for field in ("viewport_width", "area_width", "device_width", "scale_percent", "screen_width"):
            assert "{%s}" % field in sentence, (operation, field)
    assert "{" not in perimeter.parameter_refusal("screenshot", "mask"), "a sentence with no fields is the same text for every caller"


# ── the viewport of a launch: it chooses the screen, and it is the viewport of the session ─────────────────


def test_a_launch_viewport_is_passed_to_the_core_at_the_one_call_that_draws_the_profile(monkeypatch):
    drawn = []

    def spy(seed, pin=None, **kw):
        drawn.append((seed, pin, kw))
        return generate_profile(seed, pin=pin)

    monkeypatch.setattr(_session, "generate_profile", spy)
    InvisiblePlaywright(seed=7)
    assert drawn[-1][2] == {}, "a launch with no viewport asked the core for one"
    InvisiblePlaywright(seed=7, viewport={"width": 1280, "height": 720})
    assert drawn[-1] == (7, None, {"viewport": {"width": 1280, "height": 720}})


@pytest.mark.parametrize("bad", [{"width": 0, "height": 720}, {"width": 1280}, (1280, 720), {"width": 1280.5, "height": 720},
                                 {"width": True, "height": 720}, {"width": -1, "height": 5}, "1280x720"])
def test_a_launch_viewport_that_is_not_a_size_is_refused_at_construction(bad):
    with pytest.raises(ValueError):
        _session.launch_viewport(bad)


def test_the_context_defaults_of_a_launch_with_a_viewport_carry_it_unmarked_and_the_server_falls_back_on_it(monkeypatch):
    monkeypatch.setattr(_session, "generate_profile", lambda seed, pin=None, viewport=None: generate_profile(seed, pin=SMALL))
    session = InvisiblePlaywright(seed=7, viewport={"width": 1300, "height": 600}, timezone="America/New_York", locale="en-US")
    defaults = session._default_context_kwargs()
    assert defaults["viewport"] == {"width": 1300, "height": 600} and DECLARED_VIEWPORT_KEY not in defaults["viewport"]
    declared = session_declared_screen(session._build_prefs())
    assert declared["viewport"] == {"width": 1300, "height": 600} and declared["area"] == {"width": 1366, "height": 635}
    browser = BrowserDispatcher(Server(), None, _Connection(), "151.0", declared_screen=declared)
    assert browser.declared_viewport() == {"width": 1300, "height": 600}
    assert browser.usable_area() == {"width": 1366, "height": 635}, "the area a viewport is held to is the screen's, not the launch's"


def test_a_stock_client_that_names_no_viewport_is_given_the_declared_one_and_is_not_refused(monkeypatch):
    """What a stock Playwright client sends to a served browser for `new_context()` with no argument is NO `viewport`: its 1280x720 is the
    default of Playwright's own server (`validateBrowserContextOptions`), which this server replaces. The server fills the key from the
    session (the usable area of the screen, marked as the core's), so the default case of a stock client is never refused, on any seed.
    A client that WRITES 1280x720 is held to the area, as in-process (`test_a_viewport_taller_than_the_area_is_refused...`)."""
    monkeypatch.setattr(_session, "generate_profile", lambda seed, pin=None, viewport=None: generate_profile(seed, pin=SMALL))
    session = InvisiblePlaywright(seed=7, timezone="America/New_York", locale="en-US")

    class _Browser:
        guid = "browser"
        live = None     # the real dispatcher always has it (`BrowserDispatcher.live`): None is a launch with no persona file

    endpoint = remote.RemoteEndpoint.__new__(remote.RemoteEndpoint)
    endpoint.context_defaults = remote._context_defaults(session, None)
    endpoint.context_options_override = False
    endpoint.owner_options = {}
    endpoint.browser = _Browser()
    endpoint._pages = iter(range(10))
    endpoint._follow_exit = lambda: None
    prepared = endpoint._prepared({"guid": "browser", "method": "newContext", "params": {}})
    viewport = prepared["params"]["viewport"]
    assert viewport.get(DECLARED_VIEWPORT_KEY) is True
    assert (viewport["width"], viewport["height"]) == (1366, 635)
    browser, _conn = _browser()
    assert browser.viewport_outside_the_screen(viewport) is None
    stock_written = endpoint._prepared({"guid": "browser", "method": "newContext", "params": {"viewport": {"width": 1280, "height": 720}}})
    assert DECLARED_VIEWPORT_KEY not in stock_written["params"]["viewport"], "a viewport the client wrote is its choice, and is held to the area"
    assert "1280x720" in _refusal(browser._apply_context_options, "CTX", stock_written["params"])


def test_with_no_launch_viewport_the_declared_viewport_is_the_usable_area():
    browser, _conn = _browser()
    assert browser.declared_viewport() == {"width": 1366, "height": 635} == browser.usable_area()


# ── the fallbacks: the viewport the session declares, never 1280x720 ──────────────────────────────────


def test_the_hand_plans_inside_the_declared_viewport_when_the_page_gives_none():
    hand = Pointer(Mock(), Mock(), 0, None, None, lambda: None, declared_viewport={"width": 1366, "height": 635})
    assert hand._viewport() == (1366, 635)
    assert hand._bounds() == (1365.0, 634.0), "the bounds of the hand are not the declared viewport's"
    page_gave = Pointer(Mock(), Mock(), 0, None, None, lambda: {"width": 800, "height": 500}, declared_viewport={"width": 1366, "height": 635})
    assert page_gave._viewport() == (800, 500), "the page's own size comes first"


def test_a_hand_with_no_size_at_all_plans_nowhere_and_says_so():
    hand = Pointer(Mock(), Mock(), 0, None, None, lambda: None)
    assert hand._viewport() == (None, None)
    with pytest.raises(ViewportUnknown):
        hand._bounds()
    with pytest.raises(ViewportUnknown):
        _Hand.start_point(types.SimpleNamespace(), None, None)
    assert issubclass(ViewportUnknown, ProtocolException), "the action would fail instead of running as the caller wrote it"


def test_a_page_of_a_context_with_no_viewport_is_planned_inside_the_declared_viewport():
    # `_build` takes the viewport the client was told, else the browser's declared one
    browser, _conn = _browser()
    assert browser.declared_viewport() == {"width": 1366, "height": 635}
    bare = BrowserDispatcher(Server(), None, _Connection(), "151.0")
    assert bare.declared_viewport() is None, "a browser with no declaration invented a size"


def _screenshot_page(browser, box):
    page = _page_of(browser)
    page.injected = Mock()
    page.injected.evaluate.return_value = box
    page.frame = types.SimpleNamespace(frame_id="main", _timeout=lambda params: 30)
    page.send = Mock(return_value={"data": "AAAA"})
    return page


def test_a_picture_of_a_page_that_cannot_be_measured_is_the_size_the_session_declares():
    browser, _conn = _browser()
    page = _screenshot_page(browser, None)
    page.viewport_size = browser.declared_viewport()
    assert page.op_screenshot({}) == {"binary": "AAAA"}
    (method, sent), _kw = page.send.call_args
    assert method == "Page.screenshot"
    assert sent["clip"] == {"x": 0, "y": 0, "width": 1366, "height": 635}, "the picture of an unmeasured page was not of the declared viewport"


def test_a_picture_of_a_page_that_cannot_be_measured_and_has_no_declared_size_is_refused_not_invented():
    page = _screenshot_page(BrowserDispatcher(Server(), None, _Connection(), "151.0"), None)
    page.viewport_size = None
    assert "no viewport" in _refusal(page.op_screenshot, {})
    page.send.assert_not_called()


# ── the persistent context goes the same road: the launch's viewport is a constraint of the launch, as `pin=` ──────────


def test_a_persistent_launch_takes_the_viewport_of_the_launch_through_the_same_function(monkeypatch, tmp_path):
    from invisible_playwright.async_api import InvisiblePlaywright as AsyncInvisiblePlaywright

    drawn = []

    def spy(seed, pin=None, **kw):
        drawn.append(kw)
        return generate_profile(seed, pin=SMALL)

    monkeypatch.setattr(_session, "generate_profile", spy)
    for cls in (InvisiblePlaywright, AsyncInvisiblePlaywright):
        drawn.clear()
        session = cls(seed=7, profile_dir=tmp_path / "profile", viewport={"width": 1300, "height": 600},
                      timezone="America/New_York", locale="en-US")
        assert drawn == [{"viewport": {"width": 1300, "height": 600}}], cls
        # both launchers hand `_persistent_context_kwargs` to `launch_persistent_context`: the persistent context takes the defaults of every other context
        # (the zone and the language the user wrote are in it, as they are in the defaults)
        persistent = session._persistent_context_kwargs()
        assert persistent["viewport"] == {"width": 1300, "height": 600} and DECLARED_VIEWPORT_KEY not in persistent["viewport"], cls
        assert persistent == session._default_context_kwargs(), "the persistent context and the others do not take the same defaults"
        assert session_declared_screen(session._build_prefs())["viewport"] == {"width": 1300, "height": 600}, cls
    with pytest.raises(ValueError):
        InvisiblePlaywright(seed=7, profile_dir=tmp_path / "profile", viewport={"width": 0, "height": 600})
    with pytest.raises(ValueError):
        AsyncInvisiblePlaywright(seed=7, profile_dir=tmp_path / "profile", viewport=(1300, 600))


def test_the_default_context_of_a_persistent_launch_is_held_to_the_screen_too():
    browser, conn = _browser()
    sentence = _refusal(browser._apply_context_options, None, {"viewport": {"width": 1280, "height": 720}})
    assert "new_context(viewport=1280x720)" in sentence and conn.sent == []
    browser._apply_context_options(None, {"viewport": {"width": 1366, "height": 635}})
    assert [m for m, _p in conn.sent].count("Browser.setDefaultViewport") == 1


def test_the_persona_declaration_of_a_launch_carries_the_viewport_it_asked_for_and_none_when_it_asked_for_none(monkeypatch):
    """The persona file is validated against the machine of the launch, made with its viewport (`persona_pref`, core `machine_profile`): the declaration a launch
    composes carries the viewport the user gave, and no key for a launch that gave none (it declares what it declared before)."""
    from invisible_core.persona_file import PERSONA_PREF
    monkeypatch.setattr(_session, "generate_profile", lambda seed, pin=None, viewport=None: generate_profile(seed, pin=SMALL))
    asked = InvisiblePlaywright(seed=7, viewport={"width": 1300, "height": 600}, timezone="America/New_York", locale="en-US")
    assert json.loads(asked._build_prefs()[PERSONA_PREF])["viewport"] == {"width": 1300, "height": 600}
    none = InvisiblePlaywright(seed=7, timezone="America/New_York", locale="en-US")
    assert "viewport" not in json.loads(none._build_prefs()[PERSONA_PREF])
