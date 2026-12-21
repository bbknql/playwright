"""When the exit of a session behind a proxy changes and keeps its families, the road the engine was told follows it (decision wrapper-08, rewritten on 19/12).

The road is what the proxy commands carry (``Browser.setBrowserProxy``, ``Browser.setContextProxy``: ``road``, from ``Exit.to_road``): the forms the proxy accepts, the
families of the exit with the IPv6 address a page sees through WebRTC, and where the UDP goes. Until now only the zone and the position followed an exit that changed; the
road stayed the one of the launch (or of the birth of the context), so a page kept reading the /64 and the UDP verdict of an exit it had left.

The rule, the same for the three roads (the session of the launch, the served browser, the contexts given a proxy of their own):

* the exit changed and has the families of the launch: the road of the exit now goes to the engine, with the UDP of THAT exit measured again, once (one UDP ASSOCIATE more
  at the proxy per change, for a proxy with a relay; none for a proxy without one);
* the exit changed to another family set: nothing is sent (the engine reads the families of the launch once, from its environment): a known limit; the zone and the position follow as before;
* the exit comes back: the road of the launch, with no measurement;
* the same new exit seen again: no second measurement and no second command;
* a measurement or a command that fails leaves the road as it was, and the page opens.

One command per check, never one per context: ``setSessionRoad`` on the browser, which the server turns into the very command of the launch
(``launch_proxy_command`` of the core, with the proxy the launch was given) with the new exit. The persistent context of a launch behind a proxy is the one exception: the client sends it nothing
and measures nothing, the server follows it (``ExitFollow``, born in ``op_default_context``). A context given a proxy of its own is sent ``Browser.setContextProxy`` (``context_proxy_command``), and a
context born after the change is born with the road of the exit the endpoint is at, in the last command about the context.

Nothing here has a browser: the client, the engine's pipe and the UDP exchange are stand-ins that record what they are sent; the measurement of the exit and the core's decision are replaced by
answers the test chooses (the exits are of the documentation ranges: 203.0.113.0/24, 198.51.100.0/24, 2001:db8::/32). The core under test is the one whose road carries the IPv6 address of the exit
(``to_road``: ``exit.v6`` is the address, not a bit). Every name this module needs from the code of the change is reached through behaviour, so that the file is collected on the code before it.
"""
from __future__ import annotations

import asyncio
import dataclasses
import json
import time
from types import SimpleNamespace

import pytest

from _browser_census import closes_with_the_test
from _lab_egress import an_exit
from invisible_core import SessionLocale, _geo
from invisible_core import _udp_exit
from invisible_core._exit import UdpProbe
from invisible_core._udp_exit import context_proxy_command, launch_proxy_command
from invisible_core.juggler.connection import EventListeners
from invisible_playwright import _session
from invisible_playwright._juggler import remote
from invisible_playwright._juggler import server as server_module
from invisible_playwright._juggler.exit_follow import INTERVAL_S
from invisible_playwright._juggler.server import (BrowserContextDispatcher, BrowserDispatcher, BrowserTypeDispatcher, JugglerServer, Server)
from invisible_playwright._pw._impl._errors import Error as PlaywrightError, TargetClosedError
from invisible_playwright.async_api import InvisiblePlaywright as AsyncInvisiblePlaywright
from invisible_playwright.launcher import InvisiblePlaywright

pytestmark = pytest.mark.unit

SOCKS = {"server": "socks5://192.0.2.1:1080"}
SOCKS_OTHER = {"server": "socks5://192.0.2.2:1080"}
HTTP = {"server": "http://192.0.2.3:8080"}
STUN = "198.51.100.5:19302"
SEED = 20261219
REGGE, DERIVATA, NON_MISURABILE = _session.USCITA_REGGE, _session.USCITA_DERIVATA, _session.USCITA_NON_MISURABILE
CLASSES = [pytest.param(InvisiblePlaywright, id="sync"), pytest.param(AsyncInvisiblePlaywright, id="async")]

ROME, TOKYO, BERLIN = "Europe/Rome", "Asia/Tokyo", "Europe/Berlin"
POINT_ROME = {"latitude": 41.9, "longitude": 12.5, "accuracy": 50.0}
POINT_TOKYO = {"latitude": 35.7, "longitude": 139.7, "accuracy": 60.0}
POINT_BERLIN = {"latitude": 52.5, "longitude": 13.4, "accuracy": 70.0}
#: the exits of this file, as (IPv4, IPv6): the exit of the launch, two it changes to, and one that has no IPv6 (another family set).
LAUNCH_ADDRESSES = ("203.0.113.5", "2001:db8:a::5")
TOKYO_ADDRESSES = ("198.51.100.9", "2001:db8:b::9")
BERLIN_ADDRESSES = ("198.51.100.40", "2001:db8:c::40")
V4_ONLY_ADDRESSES = ("198.51.100.77", None)
#: what the core decides for each exit of this file, by its IPv4 address: (zone, position).
DECIDED = {LAUNCH_ADDRESSES[0]: (ROME, POINT_ROME), TOKYO_ADDRESSES[0]: (TOKYO, POINT_TOKYO), BERLIN_ADDRESSES[0]: (BERLIN, POINT_BERLIN),
           V4_ONLY_ADDRESSES[0]: (BERLIN, POINT_BERLIN)}


@pytest.fixture(autouse=True)
def _the_core_under_test_carries_the_ipv6_address_in_the_road():
    """These tests are about a road that changes with the address of the exit (core PR 443: ``to_road`` carries ``exit.v6`` as the address, not as a bit). Against a core whose road
    has only the family, two exits that differ in their addresses have the same road and nothing is to be sent: say so once, instead of a dozen unexplained misses."""
    one, other = launch_proxy_command(SOCKS, exit=at(LAUNCH_ADDRESSES))[1]["road"], launch_proxy_command(SOCKS, exit=at(TOKYO_ADDRESSES))[1]["road"]
    if one == other:
        pytest.fail("the core under test makes the same road for two exits with other addresses (%r): it lacks the IPv6 address in the road (core PR 443), which the road of a changed exit is made of" % (one,))


def at(addresses, verdict=None):
    """The exit with these addresses as the check of the session measures it (``verdict=None``: no UDP exchange asked), or with the UDP verdict a relay that carries what the exit has gives (``"coherent"``)."""
    v4, v6 = addresses
    return an_exit(verdict=verdict, v4=v4, v6=v6)


def with_the_relay(addresses):
    """The exit the road of a changed exit is made of: what the check measured, and the UDP exchange of the relay that carries what the exit has."""
    return at(addresses, "coherent")


class _Relay:
    """The UDP exchange of the core (``_udp_exit.start_measurement``), replaced: a SOCKS5 proxy has a relay that carries what the exit it is told has; any other proxy has none (the core answers None)."""

    def __init__(self, monkeypatch):
        #: every exchange begun, as (the proxy it went through, the STUN servers it was given)
        self.started = []
        #: what each exchange was told the exit has, as (IPv4, IPv6)
        self.told = []
        #: an exception the exchange raises when its probe is asked for (a proxy that failed the exchange), or None
        self.fail = None
        monkeypatch.setattr(_udp_exit, "start_measurement", self._start)

    def _start(self, proxy, udp_stun_servers=None):
        if not proxy["server"].startswith("socks5"):
            return None
        self.started.append((dict(proxy), list(udp_stun_servers) if udp_stun_servers is not None else None))
        return _Exchange(self)


class _Exchange:
    def __init__(self, relay):
        self._relay = relay
        self._exit = None

    def exit_is(self, v4, v6):
        self._exit = (v4, v6)
        self._relay.told.append((v4, v6))

    def probe(self):
        if self._relay.fail is not None:
            raise self._relay.fail
        return UdpProbe("mapped", *self._exit)


# -- the client: the session of the launch ---------------------------------------------------------------------------------------------------------

class _Channel:
    """The channel of a Playwright object, as the client sees it: every command it is sent, and a failure the test asks for."""

    def __init__(self):
        self.sent = []
        self.fail = None

    async def send(self, method, timeout, params=None):
        if self.fail is not None and method == "setSessionRoad":
            raise self.fail
        self.sent.append((method, params))


class _Owner:
    """A browser or a context of the client: its channel, and what makes a sync call of an async one."""

    def __init__(self):
        self.channel = _Channel()
        self._impl_obj = SimpleNamespace(_channel=self.channel, _browser=SimpleNamespace(_reserve_page_number=lambda: 0))
        self.handlers = {}

    def _sync(self, coroutine):
        return asyncio.run(coroutine)

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    def roads(self):
        return [params for method, params in self.channel.sent if method == "setSessionRoad"]


class _Context(_Owner):
    def __init__(self, kwargs):
        super().__init__()
        self.kwargs = kwargs

    def new_page(self, **kwargs):
        return SimpleNamespace(context=self)


class _AsyncContext(_Context):
    async def new_page(self, **kwargs):
        return SimpleNamespace(context=self)


class _Browser(_Owner):
    def __init__(self, context_class):
        super().__init__()
        self._context_class = context_class
        self.contexts = []
        self.new_page = None

    def new_context(self, **kwargs):
        self.contexts.append(self._context_class(kwargs))
        return self.contexts[-1]


class _AsyncBrowser(_Browser):
    async def new_context(self, **kwargs):
        self.contexts.append(self._context_class(kwargs))
        return self.contexts[-1]


class _Harness:
    """A session of the class under test, launched (by the answers of the test) in Rome behind ``proxy``, and the means to ask it for contexts."""

    def __init__(self, monkeypatch, cls, proxy=SOCKS, patch=True):
        self.cls = cls
        self.proxy = proxy
        self.session = cls(seed=7, proxy=proxy, udp_stun_servers=[STUN])
        geo = SimpleNamespace(timezone=ROME, locale=SessionLocale.of("en-US"), exit=with_the_relay(LAUNCH_ADDRESSES) if proxy is not HTTP else at(LAUNCH_ADDRESSES),
                              geolocation_override=lambda: dict(POINT_ROME))
        _session.apply_session_geo(self.session, geo)
        self.launched = geo.exit
        self.relay = _Relay(monkeypatch)
        self.answer = (REGGE, None)
        self.checks = 0
        monkeypatch.setattr(_session, "egress_ancora_valido", self._check)
        monkeypatch.setattr(_geo, "session_geo_of", self._session_geo_of, raising=False)
        self.browser = _AsyncBrowser(_AsyncContext) if cls is AsyncInvisiblePlaywright else _Browser(_Context)
        if patch:
            self.session._patch_new_context_defaults(self.browser)

    def _check(self, proxy, atteso, **kw):
        self.checks += 1
        return self.answer

    @staticmethod
    def _session_geo_of(exit, timezone, proxy, locale, *, seed=None):
        zone, point = DECIDED[exit.v4]
        return SimpleNamespace(timezone=timezone if timezone not in ("", "auto") else zone, geolocation_override=lambda: dict(point))

    def exit_is(self, outcome, addresses=None):
        """The next check measures ``outcome`` (and the exit with these addresses, None when nothing was measured)."""
        self.answer = (outcome, None if addresses is None else at(addresses))

    def open(self, **kwargs):
        """The call that makes a context, with the interval between two checks gone by; the failure says what the call raised, if it did."""
        self.session._ultimo_controllo_uscita = time.monotonic() - self.session._INTERVALLO_CONTROLLO_USCITA_S - 1
        try:
            if self.cls is AsyncInvisiblePlaywright:
                return asyncio.run(self.browser.new_context(**kwargs))
            return self.browser.new_context(**kwargs)
        except Exception as raised:      # noqa: BLE001 - the verdict is the message
            pytest.fail("opening a context while the exit was %r raised %s: %s; the session must go on" % (self.answer[0], type(raised).__name__, raised))

    def roads(self):
        return self.browser.roads()


def _road(exit):
    """What the client says to the browser for a road: the exit, on the wire."""
    return {"exit": json.dumps(exit.to_wire())}


@pytest.mark.parametrize("cls", CLASSES)
def test_an_exit_that_changed_with_the_same_families_sends_the_browser_one_road_with_the_udp_of_the_new_exit_measured_once(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    first, second = h.open(), h.open()
    assert h.roads() == [], "the control: nothing is sent while the exit holds, the road is the launch's: %r" % (h.roads(),)
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], (
        "the browser was sent %r for an exit that changed to %r with the same families; the road of that exit, with its relay measured, was expected" % (h.roads(), TOKYO_ADDRESSES))
    assert h.relay.started == [(SOCKS, [STUN])] and h.relay.told == [TOKYO_ADDRESSES], (
        "the UDP of the new exit was measured %r (told the exit %r): once, through the proxy of the launch, from the STUN servers of the session" % (h.relay.started, h.relay.told))
    assert first.roads() == [] and second.roads() == [], "a live context was sent the road: %r %r (it goes to the browser, once)" % (first.roads(), second.roads())


@pytest.mark.parametrize("cls", CLASSES)
def test_the_road_goes_once_per_check_whatever_the_contexts_alive(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    for _ in range(3):
        h.open()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    h.exit_is(DERIVATA, BERLIN_ADDRESSES)
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES)), _road(with_the_relay(BERLIN_ADDRESSES))], (
        "with three contexts alive and two changes of the exit the browser was sent %r" % (h.roads(),))
    assert h.relay.told == [TOKYO_ADDRESSES, BERLIN_ADDRESSES], "the UDP exchanges were told %r" % (h.relay.told,)


@pytest.mark.parametrize("cls", CLASSES)
def test_an_exit_that_changes_family_sends_no_road_and_measures_no_udp_and_the_zone_and_the_position_follow(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    context = h.open()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the control: an exit that changed with the same families was sent as %r" % (h.roads(),)
    h.exit_is(DERIVATA, V4_ONLY_ADDRESSES)
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], (
        "the exit lost its IPv6 and the road was sent %r: the families of the launch are the engine's, read once" % (h.roads()[1:],))
    assert len(h.relay.started) == 1, "the UDP of an exit whose road is not sent was measured: %r" % (h.relay.started,)
    assert h.session._timezone == BERLIN and h.session._geolocation == POINT_BERLIN, (
        "the zone and the position did not follow the exit that changed family: %r %r" % (h.session._timezone, h.session._geolocation))
    assert context.roads() == [], "a context was sent the road: %r" % (context.roads(),)
    h.exit_is(REGGE)
    h.open()
    assert h.roads()[1:] == [_road(h.launched)], "the exit came back to the launch's and the browser was sent %r" % (h.roads()[1:],)


@pytest.mark.parametrize("cls", CLASSES)
def test_the_exit_that_comes_back_sends_the_road_of_the_launch_with_no_new_measurement(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    h.exit_is(REGGE)
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES)), _road(h.launched)], (
        "the exit came back to the launch's and the browser was sent %r; the road of the launch (its own verdict, as measured then) was expected last" % (h.roads(),))
    assert len(h.relay.started) == 1, "the exit that came back was measured again: %r" % (h.relay.started,)
    h.exit_is(REGGE)
    h.open()
    assert len(h.roads()) == 2, "an exit that holds, on the road of the launch, sent %r more" % (h.roads()[2:],)


@pytest.mark.parametrize("cls", CLASSES)
def test_the_same_new_exit_seen_twice_is_measured_once_and_sent_once(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    h.open()
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the same exit seen three times sent %r" % (h.roads(),)
    assert len(h.relay.started) == 1, "the same exit seen three times was measured %d times" % len(h.relay.started)
    assert h.checks == 4, "the control: the exit was checked at each of the four calls, %d times" % h.checks


@pytest.mark.parametrize("cls", CLASSES)
def test_a_proxy_without_a_relay_is_asked_no_udp_and_the_road_goes_because_the_ipv6_address_changed(monkeypatch, cls):
    h = _Harness(monkeypatch, cls, proxy=HTTP)
    h.open()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    assert h.relay.started == [], "an HTTP proxy was asked for a UDP exchange: %r" % (h.relay.started,)
    assert h.roads() == [_road(at(TOKYO_ADDRESSES))], "the browser was sent %r for an HTTP proxy whose exit changed address" % (h.roads(),)


@pytest.mark.parametrize("cls", CLASSES)
def test_a_measurement_that_fails_leaves_the_road_and_the_page_opens_and_the_next_check_measures_again(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.relay.fail = RuntimeError("the relay closed the association")
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()                                      # fails the test by itself if it raises
    assert h.roads() == [], "a road was sent although the UDP of the new exit could not be measured: %r" % (h.roads(),)
    assert h.session._timezone == TOKYO, "the zone did not follow because the UDP exchange failed: %r" % (h.session._timezone,)
    h.relay.fail = None
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the next check did not send the road: %r" % (h.roads(),)
    assert len(h.relay.started) == 2, "the exit was not measured again after the failure: %r" % (h.relay.started,)


@pytest.mark.parametrize("cls", CLASSES)
def test_a_command_that_fails_leaves_the_road_and_the_page_opens_and_the_next_check_sends_it_again(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.browser.channel.fail = RuntimeError("the pipe to the engine is down")
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()                                      # fails the test by itself if it raises
    assert h.roads() == [], "the control: the command did not go: %r" % (h.roads(),)
    h.browser.channel.fail = None
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the road was not sent again at the next check: %r" % (h.roads(),)


def _open_that_must_raise(h):
    """The call that makes a context, with the interval between two checks gone by, expected to raise: what it raised."""
    h.session._ultimo_controllo_uscita = time.monotonic() - h.session._INTERVALLO_CONTROLLO_USCITA_S - 1
    with pytest.raises(PlaywrightError) as raised:
        asyncio.run(h.browser.new_context()) if h.cls is AsyncInvisiblePlaywright else h.browser.new_context()
    return raised.value


@pytest.mark.parametrize("cls", CLASSES)
def test_a_command_the_server_refuses_reaches_the_caller_with_its_message_and_the_road_stays_the_one_it_was(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.browser.channel.fail = PlaywrightError("setSessionRoad cannot be applied: the exit is not one the core knows")
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    raised = _open_that_must_raise(h)
    assert "setSessionRoad cannot be applied" in str(raised), "the refusal of the server did not reach the caller with its message: %r" % (str(raised),)
    assert h.session._road_exit is None, "the road was kept as sent though the command was refused: %r" % (h.session._road_exit,)
    h.browser.channel.fail = None
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the road was not sent again at the next check: %r" % (h.roads(),)
    assert h.session._road_exit is not None, "the road was not kept once the command went"


@pytest.mark.parametrize("cls", CLASSES)
def test_a_channel_that_is_closed_leaves_the_road_and_the_page_opens_and_the_next_check_sends_it_again(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.browser.channel.fail = TargetClosedError()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()                                      # fails the test by itself if it raises
    assert h.roads() == [] and h.session._road_exit is None, "the control: the command did not go and the road is the old one: %r %r" % (h.roads(), h.session._road_exit)
    h.browser.channel.fail = None
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the road was not sent again at the next check: %r" % (h.roads(),)


@pytest.mark.parametrize("cls", CLASSES)
def test_an_exit_that_cannot_be_measured_sends_no_road_and_measures_no_udp(monkeypatch, cls):
    h = _Harness(monkeypatch, cls)
    h.open()
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.open()
    assert h.roads() == [_road(with_the_relay(TOKYO_ADDRESSES))], "the control: an exit that changed was sent as %r" % (h.roads(),)
    for _ in range(3):
        h.exit_is(NON_MISURABILE)
        h.open()
    assert len(h.roads()) == 1 and len(h.relay.started) == 1, "an exit that could not be measured sent %r more and measured %r more" % (h.roads()[1:], h.relay.started[1:])


@pytest.mark.parametrize("cls", CLASSES)
def test_the_client_sends_no_road_to_the_persistent_context_of_a_launch_behind_a_proxy(monkeypatch, cls):
    h = _Harness(monkeypatch, cls, patch=False)
    context = (_AsyncContext if cls is AsyncInvisiblePlaywright else _Context)(h.session._default_context_kwargs())
    h.session._follow_exit_in_persistent_context(context)
    h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    h.session._ultimo_controllo_uscita = time.monotonic() - h.session._INTERVALLO_CONTROLLO_USCITA_S - 1
    if cls is AsyncInvisiblePlaywright:
        asyncio.run(context.new_page())
    else:
        context.new_page()
    assert context.roads() == [] and h.browser.roads() == [] and h.checks == 0, (
        "the persistent context of a launch behind a proxy is followed by the server (`ExitFollow`, born in `op_default_context`), not by the client "
        "(test_a_persistent_context_measures_the_exit_once_per_change.py): the client sent the context %r and the browser %r and measured the exit %d times"
        % (context.channel.sent, h.browser.channel.sent, h.checks))


# -- the server: the one command of the client becomes the command of the launch ---------------------------------------------------------------------

class _Engine(EventListeners):
    """The engine as the server sees it: records every command it is sent, and numbers the contexts it creates."""

    def __init__(self):
        super().__init__()
        closes_with_the_test(self)
        self.sent = []
        self._contexts = 0

    def startup_send(self, method, params=None):
        return self.send(method, params, timeout=None)

    def send(self, method, params=None, session=None, timeout=30.0):
        self.sent.append((method, params))
        if method == "Browser.createBrowserContext":
            self._contexts += 1
            return {"browserContextId": "C%d" % self._contexts}
        return {}

    def close(self, timeout=5.0):
        pass


LAUNCH_PROXY = {"server": "socks5://192.0.2.1:1080", "username": "alice", "password": "not-a-secret"}


def _launch(monkeypatch, server, browser_type=None, proxy=LAUNCH_PROXY, persistent_in=None):
    """``op_launch`` (or ``op_launch_persistent``) with a proxy and the engine's process replaced; (the browser dispatcher, the engine, the guid it answered)."""
    engine = _Engine()
    server.attach(type("R", (), {"emit_message": lambda self, m: None})())
    monkeypatch.setattr(server_module.juggler, "launch", lambda executable, profile_dir, **kwargs: engine)
    params = {"executablePath": "x", "firefoxUserPrefs": {}, "proxy": proxy}
    kind = browser_type or BrowserTypeDispatcher(server)
    if persistent_in is not None:
        # the default context of a persistent launch is made with the launch's proxy: the core measures that exit and decides its zone, here by the answers of the test
        monkeypatch.setattr(_geo, "measure_exit", lambda proxy=None, stun_servers=(), **kw: with_the_relay(LAUNCH_ADDRESSES))
        monkeypatch.setattr(_geo, "session_geo_of", lambda exit, timezone, proxy, locale="auto", *, seed=None: SimpleNamespace(
            timezone=ROME, locale=SessionLocale.of("it-IT"), geolocation_override=lambda: dict(POINT_ROME)))
        answer = kind.op_launch_persistent(dict(params, userDataDir=str(persistent_in)))
        browser = server.object(answer["browser"]["guid"])
        return browser, engine, server.object(answer["context"]["guid"])
    browser = server.object(kind.op_launch(params)["browser"]["guid"])
    return browser, engine, None


def _proxy_commands(engine):
    return [(method, params) for method, params in engine.sent if method in ("Browser.setBrowserProxy", "Browser.setNoBrowserProxy")]


def test_the_server_turns_set_session_road_into_the_command_of_the_launch_with_the_proxy_of_the_launch_and_the_new_exit(monkeypatch):
    assert "setSessionRoad" in BrowserDispatcher.METHODS, "the browser channel has no setSessionRoad: %r" % (sorted(BrowserDispatcher.METHODS),)
    server = JugglerServer()
    try:
        browser, engine, _ = _launch(monkeypatch, server)
        engine.sent.clear()                      # what the launch sent while it was built is not what the test is about
        exit = with_the_relay(TOKYO_ADDRESSES)
        getattr(browser, BrowserDispatcher.METHODS["setSessionRoad"])({"exit": json.dumps(exit.to_wire())})
        method, body = launch_proxy_command(LAUNCH_PROXY, exit=exit)
        assert _proxy_commands(engine) == [(method, body)] == [("Browser.setBrowserProxy", body)], (
            "the engine was sent %r, expected the command of the launch with the road of the new exit %r" % (_proxy_commands(engine), body["road"]))
        assert body["username"] == "alice" and body["road"]["exit"]["v6"] == TOKYO_ADDRESSES[1], "the control: the command carries the proxy of the launch and the new address: %r" % (body,)
    finally:
        server.shutdown()


def test_the_context_channel_of_a_persistent_launch_hands_the_road_to_its_browser(monkeypatch, tmp_path):
    assert "setSessionRoad" in BrowserContextDispatcher.METHODS, "the context channel has no setSessionRoad: %r" % (sorted(BrowserContextDispatcher.METHODS),)
    server = JugglerServer()
    try:
        _, engine, context = _launch(monkeypatch, server, persistent_in=tmp_path)
        engine.sent.clear()
        exit = with_the_relay(BERLIN_ADDRESSES)
        getattr(context, BrowserContextDispatcher.METHODS["setSessionRoad"])({"exit": json.dumps(exit.to_wire())})
        assert _proxy_commands(engine) == [launch_proxy_command(LAUNCH_PROXY, exit=exit)], "the engine was sent %r" % (_proxy_commands(engine),)
    finally:
        server.shutdown()


# -- the served browser -------------------------------------------------------------------------------------------------------------------------------

class _Served:
    """A served browser as far as the exit goes: the real launch (the engine's process replaced), the real endpoint and a session behind SOCKS5 that left from Rome."""

    def __init__(self, monkeypatch):
        self.h = _Harness(monkeypatch, InvisiblePlaywright, proxy=LAUNCH_PROXY, patch=False)
        self.server = remote._SharedServer()
        self.browser, self.engine, _ = _launch(monkeypatch, self.server, browser_type=remote.SharedBrowserType(self.server))
        self.engine.sent.clear()
        session = self.h.session
        self.defaults = lambda: {**remote._context_defaults(session, None)}
        self.endpoint = remote.RemoteEndpoint(self.server, None, self.browser, context_defaults=self.defaults())
        self.endpoint.session, self.endpoint.rebuild_defaults, self.endpoint.owner_options = session, self.defaults, frozenset()
        self.server.endpoint = self.endpoint

    def open(self):
        """A client's newContext, with the interval gone by."""
        self.h.session._ultimo_controllo_uscita = time.monotonic() - self.h.session._INTERVALLO_CONTROLLO_USCITA_S - 1
        self.endpoint._prepared({"guid": self.browser.guid, "method": "newContext", "params": {}})

    def close(self):
        remote.TAKEN_FROM_SESSION.set(None)
        self.server.shutdown()


@pytest.fixture()
def served(monkeypatch):
    made = _Served(monkeypatch)
    yield made
    made.close()


def test_a_served_browser_sends_its_engine_the_road_of_the_exit_that_changed_once_with_the_udp_measured_once(served):
    served.open()
    assert _proxy_commands(served.engine) == [], "the control: nothing is sent while the exit holds: %r" % (_proxy_commands(served.engine),)
    served.h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    served.open()
    served.open()
    assert _proxy_commands(served.engine) == [launch_proxy_command(LAUNCH_PROXY, exit=with_the_relay(TOKYO_ADDRESSES))], (
        "the engine of the served browser was sent %r for an exit that changed" % (_proxy_commands(served.engine),))
    assert served.h.relay.started == [(LAUNCH_PROXY, [STUN])], "the UDP of the new exit was measured %r" % (served.h.relay.started,)


def test_a_served_browser_whose_exit_comes_back_is_sent_the_road_of_the_launch(served):
    served.open()
    served.h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    served.open()
    served.h.exit_is(REGGE)
    served.open()
    commands = _proxy_commands(served.engine)
    assert commands[-1:] == [launch_proxy_command(LAUNCH_PROXY, exit=served.h.launched)] and len(commands) == 2, "the engine was sent %r" % (commands,)
    assert len(served.h.relay.started) == 1, "the exit that came back was measured again"


def test_a_served_browser_whose_exit_changes_family_is_sent_no_road(served):
    served.open()
    served.h.exit_is(DERIVATA, TOKYO_ADDRESSES)
    served.open()
    assert len(_proxy_commands(served.engine)) == 1, "the control: an exit that changed with the same families was sent as %r" % (_proxy_commands(served.engine),)
    served.h.exit_is(DERIVATA, V4_ONLY_ADDRESSES)
    served.open()
    assert len(_proxy_commands(served.engine)) == 1 and len(served.h.relay.started) == 1, (
        "an exit that changed family sent %r and measured %r" % (_proxy_commands(served.engine)[1:], served.h.relay.started[1:]))
    # The launch has a persona file: the server holds the zone of the session (`LiveState`) and gives it to the contexts that follow (wrapper-18), so the zone a new context gets is read there.
    assert served.browser.live.defaults()["timezoneId"] == BERLIN, "the zone did not follow: %r" % (served.browser.live.defaults(),)


# -- the contexts given a proxy of their own ---------------------------------------------------------------------------------------------------

class _Connection(_Engine):
    """The pipe of a served browser: records every command, and answers an id for each context and each page."""

    def __init__(self):
        super().__init__()
        self._pages = 0

    def send(self, method, params=None, session=None, timeout=30):
        if method == "Browser.newPage":
            self.sent.append((method, params))
            self._pages += 1
            return {"targetId": "TARGET%d" % self._pages}
        return super().send(method, params, session, timeout)


class _World:
    """A served browser with a clock the test moves, the exit each proxy is at, and the outcome of the next check of each endpoint."""

    def __init__(self, monkeypatch):
        self.now = 1000.0
        monkeypatch.setattr(BrowserDispatcher, "exit_clock", staticmethod(lambda: self.now), raising=False)
        self.conn = _Connection()
        self.browser = BrowserDispatcher(Server(), None, self.conn, "151.0", udp_stun_servers=[STUN])
        self.browser.geo_seed = SEED
        self.browser._wait_for_page = lambda target, timeout=None: SimpleNamespace(channel=target)
        #: the exit each proxy is at when a context is born (the measurement of the birth), by its server
        self.measured = {SOCKS["server"]: with_the_relay(LAUNCH_ADDRESSES), SOCKS_OTHER["server"]: with_the_relay(BERLIN_ADDRESSES)}
        #: what the check of an endpoint answers, by its server: (outcome, the exit measured now)
        self.check_answers = {}
        self.relay = _Relay(monkeypatch)
        monkeypatch.setattr(_geo, "measure_exit", lambda proxy=None, stun_servers=(), **kw: self.measured[proxy["server"]])
        monkeypatch.setattr(_geo, "session_geo_of", self._session_geo_of)
        monkeypatch.setattr(_session, "egress_ancora_valido", self._egress_ancora_valido)

    @staticmethod
    def _session_geo_of(exit, timezone, proxy, locale="auto", *, seed=None):
        zone, point = DECIDED[exit.v4]
        written = timezone not in (None, "", "auto")
        return SimpleNamespace(timezone=timezone if written else zone, locale=SessionLocale.of("it-IT" if locale in (None, "", "auto") else locale),
                               geolocation_override=lambda: dict(point))

    def _egress_ancora_valido(self, proxy, atteso, **kw):
        return self.check_answers.get(proxy["server"], (REGGE, None))

    def advance(self, seconds):
        self.now += seconds

    def exit_is(self, proxy, outcome, addresses=None):
        """The next check of the endpoint of ``proxy`` measures ``outcome`` (and the exit with these addresses)."""
        self.check_answers[proxy["server"]] = (outcome, None if addresses is None else at(addresses))

    def context(self, proxy=SOCKS, **written):
        """``new_context(proxy=...)`` as the served browser receives it; the dispatcher of the context."""
        before = len(self.browser.contexts)
        self.browser.op_new_context(dict(written, proxy=proxy))
        assert len(self.browser.contexts) == before + 1
        return self.browser.contexts[-1]

    def page(self, context):
        return context.op_new_page({"pageNumber": 0})

    def mark(self):
        return len(self.conn.sent)

    def proxy_commands(self, mark, context):
        """The params of every ``Browser.setContextProxy`` sent about ``context`` after ``mark``."""
        return [p for m, p in self.conn.sent[mark:] if m == "Browser.setContextProxy" and p.get("browserContextId") == context.context_id]

    def commands_about(self, context):
        """The commands sent about ``context``, in order."""
        return [m for m, p in self.conn.sent if isinstance(p, dict) and p.get("browserContextId") == context.context_id]

    def road_of(self, context, proxy, addresses):
        """The ``Browser.setContextProxy`` the core makes for ``proxy`` whose exit has these addresses, for ``context``."""
        return dict(context_proxy_command(proxy, with_the_relay(addresses)), browserContextId=context.context_id)


@pytest.fixture
def world(monkeypatch):
    return _World(monkeypatch)


def _born_in_rome_then_the_exit_changes(world, contexts=2, to=TOKYO_ADDRESSES):
    """``contexts`` contexts behind SOCKS born in Rome, the interval gone by, and the exit now at ``to``."""
    born = [world.context() for _ in range(contexts)]
    world.advance(INTERVAL_S + 1)
    world.exit_is(SOCKS, DERIVATA, to)
    return born


def test_every_live_context_of_the_endpoint_is_sent_the_road_of_the_exit_it_is_at_with_the_udp_measured_once(world):
    first, second = _born_in_rome_then_the_exit_changes(world)
    for context in (first, second):
        assert world.proxy_commands(0, context) == [world.road_of(context, SOCKS, LAUNCH_ADDRESSES)], "the control: the context was born with the road of the exit it was born at"
    mark = world.mark()
    world.page(first)
    for context in (first, second):
        assert world.proxy_commands(mark, context) == [world.road_of(context, SOCKS, TOKYO_ADDRESSES)], (
            "the context %s of the endpoint whose exit changed was sent %r" % (context.context_id, world.proxy_commands(mark, context)))
    assert world.relay.started == [(SOCKS, [STUN])] and world.relay.told == [TOKYO_ADDRESSES], (
        "the UDP of the new exit was measured %r (told %r): once for the endpoint, from the STUN servers of the browser" % (world.relay.started, world.relay.told))


def test_a_context_behind_another_endpoint_is_sent_no_road(world):
    mine, = _born_in_rome_then_the_exit_changes(world, contexts=1)
    other = world.context(SOCKS_OTHER)
    mark = world.mark()
    world.page(mine)
    assert world.proxy_commands(mark, mine) == [world.road_of(mine, SOCKS, TOKYO_ADDRESSES)], "the control: the context of the endpoint that changed was sent %r" % (world.proxy_commands(mark, mine),)
    assert world.proxy_commands(mark, other) == [], "a context behind another endpoint was sent %r" % (world.proxy_commands(mark, other),)


def test_a_context_born_after_the_exit_changed_is_born_with_the_road_of_the_exit_the_endpoint_is_at_and_the_proxy_stays_its_last_command(world):
    first, = _born_in_rome_then_the_exit_changes(world, contexts=1)
    world.page(first)
    mark = world.mark()
    born = world.context()
    assert world.proxy_commands(mark, born) == [world.road_of(born, SOCKS, TOKYO_ADDRESSES)], (
        "a context given the endpoint after its exit changed was born with %r, not with the road of the exit it is at" % (world.proxy_commands(mark, born),))
    assert world.commands_about(born)[-1] == "Browser.setContextProxy", "the proxy is the last command about the context: %r" % (world.commands_about(born),)
    assert len(world.relay.started) == 1, "a context born into a road already measured measured it again: %r" % (world.relay.started,)


def test_a_context_born_when_its_check_finds_the_change_is_born_with_the_new_road(world):
    _born_in_rome_then_the_exit_changes(world, contexts=1)
    mark = world.mark()
    born = world.context()
    assert world.proxy_commands(mark, born) == [world.road_of(born, SOCKS, TOKYO_ADDRESSES)], (
        "the context whose birth measured the exit was born with %r" % (world.proxy_commands(mark, born),))
    assert world.commands_about(born)[-1] == "Browser.setContextProxy", "the proxy is the last command about the context: %r" % (world.commands_about(born),)


def test_an_exit_that_changes_family_sends_the_contexts_no_road_and_the_zone_follows(world):
    first, = _born_in_rome_then_the_exit_changes(world, contexts=1)
    world.page(first)
    world.advance(INTERVAL_S + 1)
    world.exit_is(SOCKS, DERIVATA, V4_ONLY_ADDRESSES)
    mark = world.mark()
    world.page(first)
    assert world.proxy_commands(0, first) == [world.road_of(first, SOCKS, LAUNCH_ADDRESSES), world.road_of(first, SOCKS, TOKYO_ADDRESSES)], (
        "the control: the exit that changed with the same families sent the context %r; an exit that changed family sent more" % (world.proxy_commands(0, first),))
    assert world.proxy_commands(mark, first) == [], "an exit that changed family sent the context %r" % (world.proxy_commands(mark, first),)
    assert len(world.relay.started) == 1, "the UDP of an exit whose road is not sent was measured: %r" % (world.relay.started,)
    zones = [p["timezoneId"] for m, p in world.conn.sent[mark:] if m == "Browser.setTimezoneOverride" and p.get("browserContextId") == first.context_id]
    assert zones == [BERLIN], "the zone did not follow the exit that changed family: %r" % (zones,)
    late = world.context()
    assert world.proxy_commands(mark, late) == [world.road_of(late, SOCKS, TOKYO_ADDRESSES)], (
        "a context born after the change of family got %r, expected the road the endpoint is at" % (world.proxy_commands(mark, late),))


def test_the_exit_that_comes_back_sends_the_road_of_the_birth_with_no_new_measurement(world):
    first, second = _born_in_rome_then_the_exit_changes(world)
    world.page(first)
    late = world.context()
    world.advance(INTERVAL_S + 1)
    world.exit_is(SOCKS, REGGE, LAUNCH_ADDRESSES)
    mark = world.mark()
    world.page(first)
    for context in (first, second, late):
        assert world.proxy_commands(mark, context) == [world.road_of(context, SOCKS, LAUNCH_ADDRESSES)], (
            "the context %s was sent %r when the exit came back" % (context.context_id, world.proxy_commands(mark, context)))
    assert len(world.relay.started) == 1, "the exit that came back was measured again: %r" % (world.relay.started,)


def test_the_same_new_exit_of_the_proxy_of_a_context_seen_twice_is_measured_once_and_sent_once(world):
    first, = _born_in_rome_then_the_exit_changes(world, contexts=1)
    mark = world.mark()
    world.page(first)
    world.advance(INTERVAL_S + 1)
    world.page(first)
    assert len(world.relay.started) == 1, "the same exit seen twice was measured %d times" % len(world.relay.started)
    assert world.proxy_commands(mark, first) == [world.road_of(first, SOCKS, TOKYO_ADDRESSES)], "the same exit seen twice sent %r" % (world.proxy_commands(mark, first),)


def test_a_measurement_that_fails_sends_the_contexts_no_road_and_the_page_opens_and_the_zone_follows(world):
    first, = _born_in_rome_then_the_exit_changes(world, contexts=1)
    world.relay.fail = RuntimeError("the relay closed the association")
    mark = world.mark()
    page = world.page(first)
    assert page == {"page": "TARGET1"}, "the page did not open: %r" % (page,)
    assert world.proxy_commands(mark, first) == [], "a road was sent although the UDP of the new exit could not be measured: %r" % (world.proxy_commands(mark, first),)
    assert [p["timezoneId"] for m, p in world.conn.sent[mark:] if m == "Browser.setTimezoneOverride"] == [TOKYO], "the zone did not follow"
    world.relay.fail = None
    world.advance(INTERVAL_S + 1)
    mark = world.mark()
    world.page(first)
    assert world.proxy_commands(mark, first) == [world.road_of(first, SOCKS, TOKYO_ADDRESSES)], "the next check did not send the road: %r" % (world.proxy_commands(mark, first),)


def test_a_closed_context_is_sent_no_road(world):
    first, second = _born_in_rome_then_the_exit_changes(world)
    second.op_close({})
    mark = world.mark()
    world.page(first)
    assert world.proxy_commands(mark, first) == [world.road_of(first, SOCKS, TOKYO_ADDRESSES)], "the control: the live context was sent %r" % (world.proxy_commands(mark, first),)
    assert world.proxy_commands(mark, second) == [], "a closed context was sent %r" % (world.proxy_commands(mark, second),)


def test_an_exit_that_changes_while_a_context_is_born_is_the_road_the_context_ends_on_and_it_keeps_following(world):
    """The check of ANOTHER thread changes the exit between the decision of the birth and the commands of the birth (the birth decided the road of the exit it saw): the
    context is in birth, so it is sent no road meanwhile, and the end of the birth sends the road of the exit the endpoint is at. The last ``Browser.setContextProxy`` the
    context receives is the road of the new exit, and the context is still followed. The two threads are bound by events, never by time."""
    import threading
    live = world.context()
    follow = world.browser.exit_follow
    real_born = follow.born
    decided, checked, errors = threading.Event(), threading.Event(), []

    def other_check():
        try:
            assert decided.wait(10), "the birth did not decide"
            follow.check_context(live.context_id)
        except BaseException as exc:                # noqa: BLE001 - reported by the test, not lost in a thread
            errors.append(exc)
        finally:
            checked.set()

    def born(context_id, params, options, command):
        result = real_born(context_id, params, options, command)
        decided.set()
        world.advance(INTERVAL_S + 1)
        world.exit_is(SOCKS, DERIVATA, TOKYO_ADDRESSES)
        thread = threading.Thread(target=other_check, name="the-other-check")
        thread.start()
        assert checked.wait(10), "the check of the other thread did not end"
        thread.join(10)
        return result

    follow.born = born
    mark = world.mark()
    born_context = world.context()
    assert errors == [], "the check of the other thread raised %r" % (errors,)
    assert world.proxy_commands(mark, live) == [world.road_of(live, SOCKS, TOKYO_ADDRESSES)], "the control: the live context was sent the road of the new exit: %r" % (world.proxy_commands(mark, live),)
    roads = world.proxy_commands(mark, born_context)
    assert roads and roads[-1] == world.road_of(born_context, SOCKS, TOKYO_ADDRESSES), (
        "the last road the context born while the exit changed was sent is the last of %r: the exit it is at is Tokyo's" % (roads,))
    assert born_context.context_id in follow._of_context, "the context born while the exit changed is not followed any more"
