"""When the exit of a session behind a proxy changes while the session is open, the session goes on, and the zone and the position follow the new exit; the language does not (decision wrapper-08, rewritten on 19/12).

At launch the core measures the exit and decides the zone, the position and the language from it. At most every 120 s the call that opens a context or a page
measures the exit again (``_session.egress_ancora_valido``). The three outcomes of that check:

* the exit holds: the zone and the position are those of the launch (``_launch_timezone``, ``_launch_geolocation``);
* the exit changed: they are what the core decides for the exit now, with the very function that decided the launch's (``invisible_core._geo.session_geo_of``),
  given the ``timezone=`` the caller wrote at launch, so a zone written at launch stays;
* the exit could not be measured: they stay what they were, however many checks in a row. Nothing is raised.

What moves: the session (``_timezone``, ``_geolocation``, which the contexts born from now on take from the defaults) and every live context that took the zone or the position
of the session, that is a context made with no ``timezone_id`` and no ``proxy`` of the caller (and no ``geolocation``, for the position). They get ONE command of the
client, ``setSessionGeo``, which the server turns into ``Browser.setTimezoneOverride`` and ``Browser.setGeolocationOverride``. A context with a zone written, or behind a proxy of its own, is not touched; neither is the persistent context of a launch behind a proxy, which the server follows
(``ExitFollow``, born in ``op_default_context``) and the client sends nothing.
The language of a context never changes.

Nothing here has a browser: the context and the browser are stand-ins that record what the client sends them; the measurement of the exit and the core's decision are replaced by
answers the test chooses (the exits are of the documentation ranges). The source of the rule is decision wrapper-08, rewritten on 19/12.
"""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from _lab_egress import an_exit
from invisible_core import SessionLocale
from invisible_core.juggler.connection import EventListeners
from invisible_playwright import _session
from invisible_playwright._juggler import remote
from invisible_playwright._juggler.server import BrowserContextDispatcher, BrowserDispatcher, Server
from invisible_playwright.async_api import InvisiblePlaywright as AsyncInvisiblePlaywright
from invisible_playwright.launcher import InvisiblePlaywright
from _browser_census import closes_with_the_test

pytestmark = pytest.mark.unit

PROXY = {"server": "socks5://127.0.0.1:1"}
LAUNCH_EXIT, TOKYO_EXIT, BERLIN_EXIT, EMPTY_EXIT = "203.0.113.5", "198.51.100.9", "198.51.100.40", "198.51.100.77"
ROME, TOKYO, BERLIN = "Europe/Rome", "Asia/Tokyo", "Europe/Berlin"
POINT_ROME = {"latitude": 41.9, "longitude": 12.5, "accuracy": 50.0}
POINT_TOKYO = {"latitude": 35.7, "longitude": 139.7, "accuracy": 60.0}
POINT_BERLIN = {"latitude": 52.5, "longitude": 13.4, "accuracy": 70.0}
#: what the core decides for each exit of this file: (zone, position); an exit with no point has no position.
DECIDED = {LAUNCH_EXIT: (ROME, POINT_ROME), TOKYO_EXIT: (TOKYO, POINT_TOKYO), BERLIN_EXIT: (BERLIN, POINT_BERLIN), EMPTY_EXIT: (TOKYO, None)}
REGGE, DERIVATA, NON_MISURABILE = _session.USCITA_REGGE, _session.USCITA_DERIVATA, _session.USCITA_NON_MISURABILE
CLASSES = [pytest.param(InvisiblePlaywright, id="sync"), pytest.param(AsyncInvisiblePlaywright, id="async")]


class _Context:
    """A context as the client sees it: what it was made with, the events it listens to, and every command the client sent its channel."""

    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.sent = []
        self.handlers = {}
        self._impl_obj = SimpleNamespace(_channel=SimpleNamespace(send=self._send), _browser=None)

    async def _send(self, method, timeout, params=None):
        self.sent.append((method, params))

    def _sync(self, coroutine):
        return asyncio.run(coroutine)

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    def close(self):
        for handler in self.handlers.get("close", []):
            handler(self)

    def new_page(self, **kwargs):
        return SimpleNamespace(context=self)


class _AsyncContext(_Context):
    async def new_page(self, **kwargs):
        return SimpleNamespace(context=self)


class _Browser:
    def __init__(self, context_class):
        self._context_class = context_class
        self.new_page = None

    def new_context(self, **kwargs):
        return self._context_class(kwargs)


class _AsyncBrowser(_Browser):
    async def new_context(self, **kwargs):
        return self._context_class(kwargs)


class _Harness:
    """A session of the class under test, launched (by the answers of the test) in Rome behind a proxy, and the means to ask it for contexts."""

    def __init__(self, monkeypatch, cls, timezone=""):
        self.cls = cls
        self.session = cls(seed=7, proxy=PROXY, timezone=timezone, udp_stun_servers=["198.51.100.5:19302"])
        launched = an_exit(v4=LAUNCH_EXIT)
        zone, point = DECIDED[LAUNCH_EXIT]
        geo = SimpleNamespace(timezone=timezone or zone, locale=SessionLocale.of("en-US"), exit=launched, geolocation_override=lambda: dict(point))
        _session.apply_session_geo(self.session, geo)
        self.answer = (REGGE, None)
        self.decided_for = []
        self.measured = 0
        monkeypatch.setattr(_session, "egress_ancora_valido", self._measure)
        # The road follows the exit too (tests/test_the_road_follows_the_exit.py): a changed exit measures the UDP of the new exit through the proxy, on the network. This file is
        # about the zone and the position, and nothing here has a relay: the exchange is the one of a proxy with none (the core answers None), as a hermetic test has it.
        monkeypatch.setattr("invisible_core._udp_exit.start_measurement", lambda proxy, udp_stun_servers=None: None)
        monkeypatch.setattr("invisible_core._geo.session_geo_of", self._session_geo_of, raising=False)
        self.browser = _AsyncBrowser(_AsyncContext) if cls is AsyncInvisiblePlaywright else _Browser(_Context)
        self.session._patch_new_context_defaults(self.browser)

    def _measure(self, proxy, atteso, **kw):
        self.measured += 1
        return self.answer

    def _session_geo_of(self, exit, timezone, proxy, locale, *, seed=None):
        """The core's decision, replaced: the zone is the one the caller wrote at launch, else the one the table gives for the exit; the position is the exit's."""
        self.decided_for.append((exit.seen, timezone, proxy, locale, seed))
        zone, point = DECIDED[exit.seen]
        return SimpleNamespace(timezone=timezone if timezone not in ("", "auto") else zone, geolocation_override=lambda: None if point is None else dict(point))

    def exit_is(self, outcome, seen=None):
        """The next check measures ``outcome`` (and the exit ``seen``, None when nothing was measured)."""
        self.answer = (outcome, None if seen is None else an_exit(v4=seen))

    def open(self, **kwargs):
        """The call that makes a context, with the interval between two checks gone by; the failure says what the call raised, if it did."""
        self.session._ultimo_controllo_uscita = time.monotonic() - self.session._INTERVALLO_CONTROLLO_USCITA_S - 1
        try:
            if self.cls is AsyncInvisiblePlaywright:
                return asyncio.run(self.browser.new_context(**kwargs))
            return self.browser.new_context(**kwargs)
        except Exception as raised:      # noqa: BLE001 - the verdict is the message
            pytest.fail("opening a context while the exit was %r raised %s: %s; the session must go on" % (self.answer[0], type(raised).__name__, raised))


def _persistent(h):
    """The context a persistent launch returns, as the launch keeps it (the persistent path of ``__enter__`` has no ``browser.new_context``: the launch makes the context with the
    defaults and hands it to the session)."""
    keep = getattr(h.session, "_follow_exit_in_persistent_context", None)
    if keep is None:
        pytest.fail("the session has no way to keep the persistent context with the contexts that follow the exit, and to check the exit when a page opens in it")
    context = (_AsyncContext if h.cls is AsyncInvisiblePlaywright else _Context)(h.session._default_context_kwargs())
    context._impl_obj._browser = SimpleNamespace(_reserve_page_number=lambda: 0)
    keep(context)
    return context


def _zone_commands(context):
    return [params for method, params in context.sent if method == "setSessionGeo"]


@pytest.mark.parametrize("cls", CLASSES)
def test_an_exit_that_changed_moves_the_zone_and_the_position_of_the_session_and_of_the_contexts_that_took_them(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    first = h.open()
    assert first.kwargs["timezone_id"] == ROME and first.kwargs["geolocation"] == POINT_ROME, (
        "the control: a context made at launch takes the zone and the position of the launch; it took %r" % ({k: first.kwargs.get(k) for k in ("timezone_id", "geolocation")},))
    h.exit_is(DERIVATA, TOKYO_EXIT)
    born_after = h.open()
    assert h.session._timezone == TOKYO and h.session._geolocation == POINT_TOKYO, (
        "the session declares %r and %r after its exit changed, expected %s and %r" % (h.session._timezone, h.session._geolocation, TOKYO, POINT_TOKYO))
    assert _zone_commands(first) == [{"timezoneId": TOKYO, "geolocation": POINT_TOKYO}], (
        "the live context that took the zone and the position of the session was sent %r" % (first.sent,))
    assert born_after.kwargs["timezone_id"] == TOKYO and born_after.kwargs["geolocation"] == POINT_TOKYO, (
        "a context made after the change took %r, not the new zone and position" % ({k: born_after.kwargs.get(k) for k in ("timezone_id", "geolocation")},))
    assert _zone_commands(born_after) == [], "a context born with the new zone needs no command; it was sent %r" % (born_after.sent,)


@pytest.mark.parametrize("cls", CLASSES)
def test_the_zone_is_decided_by_the_function_of_the_core_that_decides_the_launchs(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    assert len(h.decided_for) == 1, "the core was asked %d times about the exit that changed: %r" % (len(h.decided_for), h.decided_for)
    seen, requested, proxy, locale, seed = h.decided_for[0]
    assert (seen, requested, proxy, locale, seed) == (TOKYO_EXIT, "auto", PROXY, "en-US", 7), (
        "the core was asked about %r with timezone=%r, proxy=%r, locale=%r, seed=%r" % h.decided_for[0])


@pytest.mark.parametrize("cls", CLASSES)
def test_a_zone_written_at_launch_does_not_change_with_the_exit(monkeypatch, cls):
    h = _Harness(monkeypatch, cls, timezone=ROME)
    context = h.open()
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    assert h.decided_for and h.decided_for[0][1] == ROME, "the core was not given the zone the caller wrote: %r" % (h.decided_for,)
    assert h.session._timezone == ROME, "the zone the caller wrote at launch became %r" % (h.session._timezone,)
    assert all("timezoneId" not in params for params in _zone_commands(context)), "a zone written at launch was sent to a live context: %r" % (context.sent,)
    assert h.open().kwargs["timezone_id"] == ROME


@pytest.mark.parametrize("cls", CLASSES)
def test_a_context_with_its_zone_written_or_a_proxy_of_its_own_receives_nothing(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    written = h.open(timezone_id="Asia/Seoul", geolocation=dict(POINT_BERLIN))
    behind_its_own = h.open(proxy={"server": "socks5://127.0.0.1:2"})
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    assert written.sent == [] and behind_its_own.sent == [], (
        "a context with its zone and position written was sent %r, a context behind a proxy of its own %r" % (written.sent, behind_its_own.sent))


@pytest.mark.parametrize("cls", CLASSES)
def test_a_context_that_took_only_the_zone_or_only_the_position_gets_only_that(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    zone_written = h.open(timezone_id="Asia/Seoul")
    position_written = h.open(geolocation=dict(POINT_BERLIN))
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    assert _zone_commands(zone_written) == [{"geolocation": POINT_TOKYO}], "a context with a zone of its own was sent %r" % (zone_written.sent,)
    assert _zone_commands(position_written) == [{"timezoneId": TOKYO}], "a context with a position of its own was sent %r" % (position_written.sent,)


@pytest.mark.parametrize("cls", CLASSES)
def test_a_closed_context_is_not_sent_anything(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    closed, live = h.open(), h.open()
    closed.close()
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    assert closed.sent == [] and len(_zone_commands(live)) == 1, "after a close the closed context was sent %r and the live one %r" % (closed.sent, live.sent)


@pytest.mark.parametrize("cls", CLASSES)
def test_the_client_sends_nothing_to_the_persistent_context_of_a_launch_behind_a_proxy(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    persistent = _persistent(h)
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.session._ultimo_controllo_uscita = time.monotonic() - h.session._INTERVALLO_CONTROLLO_USCITA_S - 1
    if cls is AsyncInvisiblePlaywright:
        asyncio.run(persistent.new_page())
    else:
        persistent.new_page()
    assert _zone_commands(persistent) == [] and h.measured == 0, (
        "the persistent context of a launch behind a proxy is followed by the server (`ExitFollow`, born in `op_default_context`), not by the client "
        "(test_a_persistent_context_measures_the_exit_once_per_change.py): the client sent it %r and measured the exit %d times" % (persistent.sent, h.measured))


@pytest.mark.parametrize("cls", CLASSES)
def test_the_exit_back_to_the_exit_of_the_launch_gives_back_the_zone_and_the_position_of_the_launch(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    context = h.open()
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    asked = len(h.decided_for)
    h.exit_is(REGGE)
    h.open()
    assert len(h.decided_for) == asked, "the core was asked again about an exit that holds: %r" % (h.decided_for,)
    assert (h.session._timezone, h.session._geolocation) == (ROME, POINT_ROME), "back on the exit of the launch the session declares %r and %r" % (h.session._timezone, h.session._geolocation)
    assert _zone_commands(context) == [{"timezoneId": TOKYO, "geolocation": POINT_TOKYO}, {"timezoneId": ROME, "geolocation": POINT_ROME}], (
        "the live context was sent %r" % (context.sent,))


@pytest.mark.parametrize("cls", CLASSES)
def test_the_language_of_a_context_does_not_change_with_the_exit(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    before = h.open()
    locale = h.session._locale
    h.exit_is(DERIVATA, TOKYO_EXIT)
    after = h.open()
    assert after.kwargs["locale"] == before.kwargs["locale"] == "en-US", "the language of a new context went from %r to %r" % (before.kwargs["locale"], after.kwargs["locale"])
    assert h.session._locale is locale, "the language decision of the session was replaced"
    assert all("locale" not in (params or {}) for _, params in before.sent), "a live context was sent a language: %r" % (before.sent,)


@pytest.mark.parametrize("cls", CLASSES)
def test_exits_that_could_not_be_measured_three_times_in_a_row_change_nothing_and_raise_nothing(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    context = h.open()
    for _ in range(4):
        h.exit_is(NON_MISURABILE)
        h.open()
    assert (h.session._timezone, h.session._geolocation) == (ROME, POINT_ROME), "after unmeasured checks the session declares %r and %r" % (h.session._timezone, h.session._geolocation)
    assert context.sent == [] and h.decided_for == [], "unmeasured checks sent %r to a live context and asked the core %r" % (context.sent, h.decided_for)
    h.exit_is(DERIVATA, TOKYO_EXIT)
    h.open()
    h.exit_is(NON_MISURABILE)
    h.open()
    assert (h.session._timezone, h.session._geolocation) == (TOKYO, POINT_TOKYO), "an unmeasured check after a change left the session declaring %r and %r" % (h.session._timezone, h.session._geolocation)


@pytest.mark.parametrize("cls", CLASSES)
def test_a_new_position_that_is_none_sends_no_position_and_keeps_the_current_one(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    context = h.open()
    h.exit_is(DERIVATA, EMPTY_EXIT)
    h.open()
    assert h.session._timezone == TOKYO and h.session._geolocation == POINT_ROME, (
        "an exit with no point left the session declaring %r and %r, expected %s and the position of before" % (h.session._timezone, h.session._geolocation, TOKYO))
    assert _zone_commands(context) == [{"timezoneId": TOKYO}], "the live context was sent %r" % (context.sent,)
    h.exit_is(DERIVATA, EMPTY_EXIT)
    before = list(context.sent)
    h.open()
    assert context.sent == before, "an exit with the same zone and no point sent %r" % (context.sent[len(before):],)


# -- the server: the one command of the client becomes the commands of the engine ----------------------------------------------------------------

class _Engine(EventListeners):
    """Records every command the server sends the engine."""

    def __init__(self):
        super().__init__()
        closes_with_the_test(self)
        self.sent = []

    def startup_send(self, method, params=None):
        return self.send(method, params, timeout=None)

    def send(self, method, params=None, session=None, timeout=30.0):
        self.sent.append((method, params))
        return {}


def _context(context_id):
    engine = _Engine()
    browser = BrowserDispatcher(Server(), None, engine, "151.0", session_seed=1)
    context = BrowserContextDispatcher(browser.server, browser, {}, context_id)
    browser.contexts.append(context)
    engine.sent.clear()                  # what the browser sent while it was built is not what the test is about
    return engine, context


def test_the_server_turns_set_session_geo_into_the_commands_of_the_zone_and_of_the_position():
    assert BrowserContextDispatcher.METHODS.get("setSessionGeo") == "op_set_session_geo", "the context channel has no setSessionGeo: %r" % (sorted(BrowserContextDispatcher.METHODS),)
    engine, context = _context("C1")
    context.op_set_session_geo({"timezoneId": TOKYO, "geolocation": POINT_TOKYO})
    assert engine.sent == [("Browser.setTimezoneOverride", {"browserContextId": "C1", "timezoneId": TOKYO}),
                           ("Browser.setGeolocationOverride", {"browserContextId": "C1", "geolocation": POINT_TOKYO})], "the server sent the engine %r" % (engine.sent,)


def test_the_server_sends_only_the_fields_it_was_given_and_addresses_the_default_context_by_absence():
    engine, context = _context(None)
    context.op_set_session_geo({"timezoneId": TOKYO})
    context.op_set_session_geo({"geolocation": POINT_TOKYO})
    assert engine.sent == [("Browser.setTimezoneOverride", {"timezoneId": TOKYO}),
                           ("Browser.setGeolocationOverride", {"geolocation": POINT_TOKYO})], "the server sent the engine %r" % (engine.sent,)


# -- the served browser: the endpoint that prepares the context options follows the exit as the in-process client does ---------------------------------

class _ServedEngine(_Engine):
    """The engine of a served browser: it numbers the contexts it creates."""

    def __init__(self):
        super().__init__()
        self._contexts = 0

    def send(self, method, params=None, session=None, timeout=30.0):
        self.sent.append((method, params))
        if method == "Browser.createBrowserContext":
            self._contexts += 1
            return {"browserContextId": "C%d" % self._contexts}
        return {}


class _Served:
    """A served browser as far as the context options go: the real endpoint and registry of `remote.py`, a session behind a proxy that left from Rome, and an engine that records."""

    def __init__(self, monkeypatch, override=False, owner_options=None):
        self.h = _Harness(monkeypatch, InvisiblePlaywright)
        session = self.h.session
        self.engine = _ServedEngine()
        self.server = remote._SharedServer()
        self.browser = remote.SharedBrowserDispatcher(self.server, None, self.engine, "151.0", session_seed=1)
        self.engine.sent.clear()
        self.defaults = lambda: {**remote._context_defaults(session, None), **(owner_options or {})}
        # the endpoint as it was built before the session followed its exit (the arguments it already had), and then what the session hands it
        self.endpoint = remote.RemoteEndpoint(self.server, None, self.browser, context_defaults=self.defaults(), context_options_override=override)
        self.endpoint.session, self.endpoint.rebuild_defaults, self.endpoint.owner_options = session, self.defaults, frozenset(owner_options or ())
        self.server.endpoint = self.endpoint
        self.checks = 0

        def counted(proxy, atteso, **kw):
            self.checks += 1
            return self.h.answer

        monkeypatch.setattr(_session, "egress_ancora_valido", counted)

    def open(self, **options):
        """A client's newContext: the options the endpoint prepares, and the context the server makes of them; returns its id at the engine."""
        self.h.session._ultimo_controllo_uscita = time.monotonic() - self.h.session._INTERVALLO_CONTROLLO_USCITA_S - 1
        prepared = self.endpoint._prepared({"guid": self.browser.guid, "method": "newContext", "params": dict(options)})["params"]
        before = len(self.engine.sent)
        context = self.browser.op_new_context(prepared)["context"]["guid"]
        return context, [(m, p) for m, p in self.engine.sent[before:] if m in ("Browser.setTimezoneOverride", "Browser.setGeolocationOverride")]

    def told(self, context_id):
        """The zone and position commands sent to a context at the engine, as {command: value}."""
        return {m.replace("Browser.set", "").replace("Override", ""): p.get("timezoneId", p.get("geolocation")) for m, p in self.engine.sent
                if m in ("Browser.setTimezoneOverride", "Browser.setGeolocationOverride") and p.get("browserContextId") == context_id}

    def close(self):
        remote.TAKEN_FROM_SESSION.set(None)


@pytest.fixture()
def served(monkeypatch):
    made = _Served(monkeypatch)
    yield made
    made.close()


def _a_check_is_due(served):
    served.h.session._ultimo_controllo_uscita = time.monotonic() - served.h.session._INTERVALLO_CONTROLLO_USCITA_S - 1


def test_a_served_browser_with_a_persona_file_hears_a_changed_exit_once_with_the_target_and_sends_the_contexts_nothing_itself(served, monkeypatch):
    """G5 (design of the union of the wrapper): with a `LiveState` the endpoint does not follow the contexts one by one, it tells the browser the zone and the position of the exit
    now, ONCE (`op_set_session_geo`, the one place that holds the values and the contexts that follow them)."""
    heard = []
    served.open()
    served.browser.live = object()
    monkeypatch.setattr(served.browser, "op_set_session_geo", heard.append)
    served.h.exit_is(DERIVATA, TOKYO_EXIT)
    _a_check_is_due(served)
    served.engine.sent.clear()
    served.endpoint._follow_exit()
    assert heard == [{"timezoneId": TOKYO, "geolocation": POINT_TOKYO}], "the browser was told %r" % (heard,)
    assert served.told("C1") == {}, "the endpoint sent a context a command itself: %r" % (served.told("C1"),)


def test_a_command_of_the_exit_that_fails_in_a_served_browser_with_a_persona_file_rises(served, monkeypatch):
    def refused(target):
        raise RuntimeError("the browser refused the target")

    served.browser.live = object()
    monkeypatch.setattr(served.browser, "op_set_session_geo", refused)
    served.h.exit_is(DERIVATA, TOKYO_EXIT)
    _a_check_is_due(served)
    with pytest.raises(RuntimeError, match="the browser refused the target"):
        served.endpoint._follow_exit()


def test_a_served_browser_makes_the_contexts_of_a_changed_exit_with_the_new_zone_and_position(served):
    _, before = served.open()
    assert served.endpoint.context_defaults["timezoneId"] == ROME, "the control: the defaults of the launch carry %r" % (served.endpoint.context_defaults,)
    served.h.exit_is(DERIVATA, TOKYO_EXIT)
    _, born = served.open()
    assert served.endpoint.context_defaults["timezoneId"] == TOKYO and served.endpoint.context_defaults["geolocation"] == POINT_TOKYO, (
        "the defaults of the served browser after the exit changed: %r" % (served.endpoint.context_defaults,))
    assert ("Browser.setTimezoneOverride", {"browserContextId": "C2", "timezoneId": TOKYO}) in born, "a context made after the change was told %r" % (born,)


def test_a_served_context_that_took_the_zone_is_told_the_new_one_and_one_with_its_zone_written_is_not(served):
    took, _ = served.open()
    written, _ = served.open(timezoneId="Asia/Seoul")
    served.engine.sent.clear()
    served.h.exit_is(DERIVATA, TOKYO_EXIT)
    served.open()
    assert served.told("C1") == {"Timezone": TOKYO, "Geolocation": POINT_TOKYO}, "the context that took the zone and the position was told %r" % (served.told("C1"),)
    assert served.told("C2") == {"Geolocation": POINT_TOKYO}, "the context with its zone written was told %r" % (served.told("C2"),)


def test_a_served_context_made_with_the_server_options_winning_took_every_field(monkeypatch):
    made = _Served(monkeypatch, override=True)
    try:
        context, _ = made.open(timezoneId="Asia/Seoul", geolocation=dict(POINT_BERLIN))
        made.engine.sent.clear()
        made.h.exit_is(DERIVATA, TOKYO_EXIT)
        made.open()
        assert made.told("C1") == {"Timezone": TOKYO, "Geolocation": POINT_TOKYO}, "a context whose written zone the server's defaults replaced was told %r" % (made.told("C1"),)
    finally:
        made.close()


def test_a_served_browser_gives_back_the_zone_and_position_of_the_launch_when_the_exit_comes_back(served):
    served.open()
    served.h.exit_is(DERIVATA, TOKYO_EXIT)
    served.open()
    served.engine.sent.clear()
    served.h.exit_is(REGGE)
    served.open()
    assert served.endpoint.context_defaults["timezoneId"] == ROME and served.endpoint.context_defaults["geolocation"] == POINT_ROME, (
        "the defaults after the exit came back: %r" % (served.endpoint.context_defaults,))
    assert served.told("C1") == {"Timezone": ROME, "Geolocation": POINT_ROME}, "the first context was told %r" % (served.told("C1"),)


def test_a_served_browser_measures_the_exit_at_most_once_per_interval_and_forgets_the_contexts_that_close(served):
    context, _ = served.open()
    assert served.checks == 1, "the first context asked the proxy %d times" % served.checks
    served.endpoint._prepared({"guid": context, "method": "newPage", "params": {}})
    assert served.checks == 1, "a page in the interval asked the proxy again: %d" % served.checks
    served.server._objects[context].op_close({})
    assert context not in served.endpoint.session_geo_contexts, "a closed context is still in the registry: %r" % (served.endpoint.session_geo_contexts,)


@pytest.mark.parametrize("cls", CLASSES)
def test_until_the_interval_has_gone_by_a_new_context_keeps_the_zone_of_the_old_exit_and_then_takes_the_new_one(monkeypatch, cls):
    """There is no timer: after the exit changed, the zone and the position stay those of the old exit until the call that opens a context or a page finds
    `_INTERVALLO_CONTROLLO_USCITA_S` (120 s) gone by since the last check, the first one being due that long after the measure of the launch. The clock is a fake one, set
    before the launch, so the measure of the launch falls at 1000.0 and no real second passes."""
    interval = 120.0
    now = [1000.0]
    monkeypatch.setattr(_session, "time", SimpleNamespace(monotonic=lambda: now[0]))
    h = _Harness(monkeypatch, cls)
    measured = []

    def measure(proxy, atteso, **kw):
        measured.append(now[0])
        return h.answer

    monkeypatch.setattr(_session, "egress_ancora_valido", measure)

    def new_context():
        if cls is AsyncInvisiblePlaywright:
            context = asyncio.run(h.browser.new_context())
        else:
            context = h.browser.new_context()
        context._impl_obj._browser = SimpleNamespace(_reserve_page_number=lambda: 0)
        return context

    def new_page(context):
        if cls is AsyncInvisiblePlaywright:
            asyncio.run(context.new_page())
        else:
            context.new_page()

    def declared(context):
        return context.kwargs["timezone_id"], context.kwargs["geolocation"]

    h.exit_is(REGGE)
    first = new_context()
    assert measured == [], "the first context, made at once after the launch's measure, measured the exit at %r instead of not at all" % (measured,)
    assert declared(first) == (ROME, POINT_ROME), "the control: the first context declares %r instead of the zone and the position of the launch" % (declared(first),)

    h.exit_is(DERIVATA, TOKYO_EXIT)
    now[0] = 1000.0 + interval - 1
    held = new_context()
    new_page(first)
    new_page(held)
    assert measured == [], (
        "1 s before the interval of the launch's measure was over the exit was measured: the measures were taken at %r; there is one check per %d s, whatever is opened" % (measured, interval))
    assert declared(held) == (ROME, POINT_ROME), (
        "a context made 1 s before the interval was over after the exit changed declares %r, expected the zone and the position of the old exit: %s and %r"
        % (declared(held), ROME, POINT_ROME))
    assert (h.session._timezone, h.session._geolocation) == (ROME, POINT_ROME), (
        "the session declares %r and %r before the next check, expected %s and %r" % (h.session._timezone, h.session._geolocation, ROME, POINT_ROME))
    assert _zone_commands(first) == [] and _zone_commands(held) == [], (
        "a live context was told the new zone before the next check: %r and %r" % (first.sent, held.sent))

    now[0] = 1000.0 + interval + 1
    taken = new_context()
    assert measured == [1000.0 + interval + 1], "1 s after the interval of the launch's measure the exit was measured at %r instead of once" % (measured,)
    assert declared(taken) == (TOKYO, POINT_TOKYO), "a context made 1 s after the interval declares %r instead of %s and %r" % (declared(taken), TOKYO, POINT_TOKYO)
    assert _zone_commands(first) == [{"timezoneId": TOKYO, "geolocation": POINT_TOKYO}] and _zone_commands(held) == _zone_commands(first), (
        "the live contexts were told %r and %r when the check found the new exit" % (first.sent, held.sent))


@pytest.mark.parametrize("cls", CLASSES)
def test_the_first_check_of_the_exit_is_due_an_interval_after_the_launch_measured_it_not_at_the_first_context_or_page(monkeypatch, cls):
    """A launch behind a proxy measured the exit a moment ago, so the first context and the first page measure nothing: the interval of the checks starts when the
    measure of the launch ends (the server does the same for a context with a proxy of its own: `ExitFollow` is born checked). The clock is a fake one, set before the
    launch, so the instant of the measure is 1000.0 and no real second passes."""
    now = [1000.0]
    monkeypatch.setattr(_session, "time", SimpleNamespace(monotonic=lambda: now[0]))
    h = _Harness(monkeypatch, cls)
    interval = h.session._INTERVALLO_CONTROLLO_USCITA_S

    if cls is AsyncInvisiblePlaywright:
        context = asyncio.run(h.browser.new_context())
    else:
        context = h.browser.new_context()
    context._impl_obj._browser = SimpleNamespace(_reserve_page_number=lambda: 0)

    def new_page():
        if cls is AsyncInvisiblePlaywright:
            asyncio.run(context.new_page())
        else:
            context.new_page()

    assert h.measured == 0, (
        "the first context, made at once after a launch that had just measured the exit, measured it again: %d times, expected 0 (the first check is due %d s after the launch's)" % (h.measured, interval))
    new_page()
    assert h.measured == 0, (
        "the first page, opened at once after the launch, measured the exit again: %d times in all, expected 0 (the first check is due %d s after the launch's)" % (h.measured, interval))
    now[0] = 1000.0 + interval - 1
    new_page()
    assert h.measured == 0, "1 s before the interval of the launch's measure was over a page measured the exit: %d times in all, expected 0" % (h.measured,)
    now[0] = 1000.0 + interval + 1
    new_page()
    assert h.measured == 1, "the first page after the interval of the launch's measure measured the exit %d times in all, expected exactly 1" % (h.measured,)
