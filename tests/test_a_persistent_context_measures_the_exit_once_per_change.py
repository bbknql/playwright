"""A persistent context launched with a proxy has the zone, the position and the road of its exit followed by ONE party, the server, and the exit is measured once per change (no browser).

THE KNOWN-BAD INPUT. ``launch_persistent_context(proxy=...)`` reaches the server as ``launchPersistentContext`` whose params carry ``proxy``; ``op_launch_persistent`` hands
the SAME params to ``op_default_context``, which calls ``_apply_context_options(None, params)``: a ``proxy`` in them makes the default context "a context given a proxy of its own"
(``own_proxy_context`` + ``ExitFollow.born(None, ...)``), followed by the server on every new page (``ExitFollow.check_context``). The client follows the exit of the session as well
(``_follow_exit_in_persistent_context``, ``setSessionGeo``, ``setSessionRoad``). Two followers of the same exit: two measurements of the exit through the proxy, two UDP exchanges
(two UDP ASSOCIATE at the proxy) and two pairs of ``Browser.setTimezoneOverride`` / ``Browser.setGeolocationOverride`` to the default context, for ONE change.

The rule: for one change of the exit, a persistent context with a proxy has the exit measured once (one check through the proxy, one UDP exchange), the default context is sent
the zone and the position of the new exit once, its last ``Browser.setContextProxy`` carries the road of the new exit (its addresses and its UDP), and the client does not
send ``Browser.setBrowserProxy`` for it (the one party that follows it is the server).

The client, the engine's pipe and the UDP exchange of the core are stand-ins that record (the exchange answers at once, with no wait for a limit); the measurement of the exit
and the core's decision are replaced by answers the test chooses (exits of the documentation ranges). The client's channel to the context hands what it is sent to the real
server dispatcher, as the transport does.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from _browser_census import closes_with_the_test
from _lab_egress import an_exit
from invisible_core import SessionLocale, _geo, _udp_exit
from invisible_core._exit import UdpProbe
from invisible_core.juggler.connection import EventListeners
from invisible_playwright import _session
from invisible_playwright._juggler import server as server_module
from invisible_playwright._juggler.exit_follow import INTERVAL_S
from invisible_playwright._juggler.server import BrowserContextDispatcher, BrowserDispatcher, BrowserTypeDispatcher, JugglerServer
from invisible_playwright.launcher import InvisiblePlaywright

pytestmark = pytest.mark.unit

PROXY = {"server": "socks5://192.0.2.1:1080", "username": "alice", "password": "not-a-secret"}
STUN = "198.51.100.5:19302"
ROME, TOKYO = "Europe/Rome", "Asia/Tokyo"
POINT_ROME = {"latitude": 41.9, "longitude": 12.5, "accuracy": 50.0}
POINT_TOKYO = {"latitude": 35.7, "longitude": 139.7, "accuracy": 60.0}
LAUNCH_ADDRESSES = ("203.0.113.5", "2001:db8:a::5")
TOKYO_ADDRESSES = ("198.51.100.9", "2001:db8:b::9")


def _exit(addresses):
    return an_exit(verdict="coherent", v4=addresses[0], v6=addresses[1])


class _Engine(EventListeners):
    """The engine as the server sees it: records every command, numbers the contexts and the pages."""

    def __init__(self):
        super().__init__()
        closes_with_the_test(self)
        self.sent = []
        self._contexts = 0
        self._pages = 0

    def startup_send(self, method, params=None):
        return self.send(method, params, timeout=None)

    def send(self, method, params=None, session=None, timeout=30.0):
        self.sent.append((method, params))
        if method == "Browser.createBrowserContext":
            self._contexts += 1
            return {"browserContextId": "C%d" % self._contexts}
        if method == "Browser.newPage":
            self._pages += 1
            return {"targetId": "TARGET%d" % self._pages}
        return {}

    def close(self, timeout=5.0):
        pass


class _Channel:
    """The client's channel of the persistent context: what it is sent goes to the server's dispatcher of that context."""

    def __init__(self, dispatcher):
        self._dispatcher = dispatcher

    async def send(self, method, timeout, params=None):
        return getattr(self._dispatcher, BrowserContextDispatcher.METHODS[method])(params or {})


class _ClientContext:
    """The persistent context of the client: its channel reaches the server; ``new_page`` is the server's ``newPage`` (what the client guard wraps)."""

    def __init__(self, dispatcher):
        self.kwargs = {}
        self._dispatcher = dispatcher
        self._impl_obj = SimpleNamespace(_channel=_Channel(dispatcher), _browser=SimpleNamespace(_reserve_page_number=lambda: 0))

    def _sync(self, coroutine):
        return asyncio.run(coroutine)

    def on(self, event, handler):
        pass

    def new_page(self, **kwargs):
        return self._dispatcher.op_new_page({"pageNumber": 0})


class _Relay:
    """The UDP exchange of the core, replaced: every exchange begun is one UDP ASSOCIATE at the proxy, and it ends at once with the exit it is told."""

    def __init__(self, monkeypatch):
        self.started = []
        monkeypatch.setattr(_udp_exit, "start_measurement", self._start)

    def _start(self, proxy, udp_stun_servers=None):
        self.started.append(dict(proxy))
        return _Exchange()


class _Exchange:
    def exit_is(self, v4, v6):
        self._exit = (v4, v6)

    def probe(self):
        return UdpProbe("mapped", *self._exit)


def test_one_change_of_the_exit_is_followed_once_in_a_persistent_context_with_a_proxy(monkeypatch, tmp_path):
    now = [1000.0]
    monkeypatch.setattr(BrowserDispatcher, "exit_clock", staticmethod(lambda: now[0]), raising=False)
    engine, relay, checks = _Engine(), _Relay(monkeypatch), []
    answer = [(_session.USCITA_REGGE, None)]

    def egress(proxy, atteso, **kw):
        checks.append(proxy["server"])
        return answer[0]

    monkeypatch.setattr(_session, "egress_ancora_valido", egress)
    monkeypatch.setattr(_geo, "measure_exit", lambda proxy=None, stun_servers=(), **kw: _exit(LAUNCH_ADDRESSES))
    decided = {LAUNCH_ADDRESSES[0]: (ROME, POINT_ROME), TOKYO_ADDRESSES[0]: (TOKYO, POINT_TOKYO)}

    def session_geo_of(exit, timezone, proxy, locale="auto", *, seed=None):
        zone, point = decided[exit.v4]
        return SimpleNamespace(timezone=timezone if timezone not in (None, "", "auto") else zone, locale=SessionLocale.of("it-IT"),
                               geolocation_override=lambda: dict(point))

    monkeypatch.setattr(_geo, "session_geo_of", session_geo_of)
    monkeypatch.setattr(server_module.juggler, "launch", lambda executable, profile_dir, **kwargs: engine)

    server = JugglerServer()
    try:
        server.attach(type("R", (), {"emit_message": lambda self, m: None})())
        # the exit the launch measured travels to the server in the prefs, as the launcher sends it (`EXIT_PREF`)
        prefs = {server_module.COMPOSED_PREF: True, server_module.EXIT_PREF: json.dumps(_exit(LAUNCH_ADDRESSES).to_wire())}
        launched = BrowserTypeDispatcher(server).op_launch_persistent(
            {"executablePath": "x", "firefoxUserPrefs": prefs, "proxy": PROXY, "userDataDir": str(tmp_path)})
        browser = server.object(launched["browser"]["guid"])
        browser._wait_for_page = lambda target, timeout=None: SimpleNamespace(channel=target)
        dispatcher = server.object(launched["context"]["guid"])

        # the client side: a session behind the same proxy that left from Rome, following the exit through the persistent context
        session = InvisiblePlaywright(seed=7, proxy=PROXY, udp_stun_servers=[STUN])
        geo = SimpleNamespace(timezone=ROME, locale=SessionLocale.of("en-US"), exit=_exit(LAUNCH_ADDRESSES), geolocation_override=lambda: dict(POINT_ROME))
        _session.apply_session_geo(session, geo)
        context = _ClientContext(dispatcher)
        session._follow_exit_in_persistent_context(context)

        # the exit changes, with the families of the launch, and the interval has gone by
        answer[0] = (_session.USCITA_DERIVATA, _exit(TOKYO_ADDRESSES))
        now[0] += INTERVAL_S + 1
        session._ultimo_controllo_uscita = float("-inf")
        engine.sent.clear()
        checks.clear()
        relay.started.clear()
        context.new_page()

        zones = [p for m, p in engine.sent if m == "Browser.setTimezoneOverride"]
        points = [p for m, p in engine.sent if m == "Browser.setGeolocationOverride"]
        roads = [p for m, p in engine.sent if m == "Browser.setContextProxy" and not p.get("browserContextId")]
        sent = [m for m, _p in engine.sent]
        assert (len(checks), len(relay.started)) == (1, 1), (
            "ONE change of the exit of a persistent context with a proxy was measured %d times through the proxy (%r) and its UDP exchanged %d times (UDP ASSOCIATE at the proxy), "
            "and the engine was sent %r: the persistent context is followed by the client (`setSessionGeo`, `setSessionRoad`) AND by the server (`ExitFollow` for the default context, "
            "born with the `proxy` of the launch in `op_default_context`)" % (len(checks), checks, len(relay.started), sent))
        assert len(zones) == 1 and len(points) == 1, (
            "the default context of the persistent launch was sent %d zone commands (%r) and %d position commands (%r) for ONE change of the exit; the engine was sent %r"
            % (len(zones), zones, len(points), points, sent))
        assert zones[0].get("timezoneId") == TOKYO and not zones[0].get("browserContextId") and points[0].get("geolocation") == POINT_TOKYO and not points[0].get("browserContextId"), (
            "the last word of the default context is not Tokyo for the zone and the position: zone %r, position %r" % (zones, points))
        assert roads and roads[-1]["road"]["exit"] == {"v4": True, "v6": TOKYO_ADDRESSES[1], "udp": "whole"}, (
            "the last road the default context was sent is not the one of the new exit (its addresses and its UDP): %r" % (roads,))
        assert "Browser.setBrowserProxy" not in sent, "the client followed the road of the persistent context as well as the server: the engine was sent %r" % (sent,)
    finally:
        server.shutdown()
