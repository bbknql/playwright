"""A persistent context launched with a proxy has the zone, the position and the road of its exit followed by ONE party, the server, and the exit is measured once per change (no browser).

THE KNOWN-BAD INPUT. ``launch_persistent_context(proxy=...)`` reaches the server as ``launchPersistentContext`` whose params carry ``proxy``; ``op_launch_persistent`` hands
the SAME params to ``op_default_context``, which calls ``_apply_context_options(None, params)``: a ``proxy`` in them makes the default context "a context given a proxy of its own"
(``own_proxy_context`` + ``ExitFollow.born(None, ...)``), followed by the server on every new page (``ExitFollow.check_context``). The client follows the exit of the session as well
(``_follow_exit_in_persistent_context``, ``setSessionGeo``, ``setSessionRoad``). Two followers of the same exit: two measurements of the exit through the proxy, two UDP exchanges
(two UDP ASSOCIATE at the proxy) and two pairs of ``Browser.setTimezoneOverride`` / ``Browser.setGeolocationOverride`` to the default context, for ONE change.

The rule: for one change of the exit, a persistent context with a proxy has the exit measured once (one check through the proxy, one UDP exchange), the default context is sent
the zone and the position of the new exit once, its last ``Browser.setContextProxy`` carries the road of the new exit (its addresses and its UDP), and the client does not
send ``Browser.setBrowserProxy`` for it (the one party that follows it is the server).

THE LAUNCH IS THE PRODUCT'S. ``InvisiblePlaywright.__enter__`` runs for real, up to the call of Playwright, and the server is handed the arguments that call received (the zone, the language and
the position of the session left out of them unless the user wrote them: ``_persistent_context_kwargs``). An earlier version of this file handed the server the proxy alone, a launch the product never makes, and was green on a
default context whose zone and position nobody had written; a field the product writes is the caller's (``ExitFollow``: ``zone_written``, ``position_written``) and the
exit that moved sent the context nothing for it. The default context of a persistent launch behind the proxy of the launch is a context of the session: each of its three fields the user did not write follows the exit and the persona file.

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


class _Persistent:
    """A persistent launch behind a proxy as the PRODUCT makes it: ``InvisiblePlaywright.__enter__`` runs for real up to the call of Playwright (a stand-in that records what it
    is given), and the server is handed those very arguments as the client carries them (``launchPersistentContext``: the zone, the language and the position of the session
    among them only when the user wrote them, which ``_persistent_context_kwargs`` decides), then answers with the engine's pipe replaced. The exit the launch measured, the exit the next
    check finds and the core's decision for each are the answers the test chooses. ``options`` are the user's own options of the launch (``timezone=``)."""

    def __init__(self, monkeypatch, tmp_path, declared_engine, **options):
        from unittest.mock import MagicMock

        from invisible_core import SessionGeo
        self.now = [1000.0]
        monkeypatch.setattr(BrowserDispatcher, "exit_clock", staticmethod(lambda: self.now[0]), raising=False)
        self.engine, self.relay, self.checks = _Engine(), _Relay(monkeypatch), []
        self.answer = [(_session.USCITA_REGGE, None)]
        monkeypatch.setattr(_session, "egress_ancora_valido", self._egress)
        monkeypatch.setattr(_geo, "measure_exit", lambda proxy=None, stun_servers=(), **kw: _exit(LAUNCH_ADDRESSES))
        decided = {LAUNCH_ADDRESSES[0]: (ROME, POINT_ROME), TOKYO_ADDRESSES[0]: (TOKYO, POINT_TOKYO)}

        def session_geo_of(exit, timezone, proxy, locale="auto", *, seed=None):
            zone, point = decided[exit.v4]
            return SimpleNamespace(timezone=timezone if timezone not in (None, "", "auto") else zone, locale=SessionLocale.of("it-IT"),
                                   geolocation_override=lambda: dict(point))

        monkeypatch.setattr(_geo, "session_geo_of", session_geo_of)
        monkeypatch.setattr(server_module.juggler, "launch", lambda executable, profile_dir, **kwargs: self.engine)
        # the launch of the product: the exit it measures is the one of Rome, and the launch decides the zone, the language and the position from it
        def launched(timezone, proxy, locale, **kw):
            # the zone the user wrote is the zone of the launch (the core uses it as it is); with none it is the zone of the exit
            return SessionGeo(timezone if timezone not in ("", "auto") else ROME, _exit(LAUNCH_ADDRESSES), latitude=POINT_ROME["latitude"],
                              longitude=POINT_ROME["longitude"], locale=SessionLocale.of("en-US"), accuracy=POINT_ROME["accuracy"])

        monkeypatch.setattr("invisible_playwright.launcher.prepare_session_geo", launched)
        # the exits of this file are of the documentation ranges, which the core does not call the network of a home: the network the launch declares to the engine is
        # not what is read here (it is the environment of a launch that does not start)
        monkeypatch.setattr(_session, "declared_network", lambda session: "")
        monkeypatch.setattr("invisible_playwright.launcher.resolve_executable", lambda binary_path=None: tmp_path / "firefox")
        playwright = MagicMock()
        monkeypatch.setattr("invisible_playwright.launcher.sync_playwright", lambda: SimpleNamespace(start=lambda: playwright))
        self.session = InvisiblePlaywright(seed=7, proxy=PROXY, profile_dir=tmp_path / "profile", udp_stun_servers=[STUN], **options)
        self.session.__enter__()
        self.sent_by_the_client = playwright.firefox.launch_persistent_context.call_args.kwargs
        self.server = JugglerServer()
        self.server.attach(type("R", (), {"emit_message": lambda self, m: None})())
        launched = BrowserTypeDispatcher(self.server).op_launch_persistent(dict(self._carried(self.sent_by_the_client), executablePath="x"))
        self.browser = self.server.object(launched["browser"]["guid"])
        self.browser._wait_for_page = lambda target, timeout=None: SimpleNamespace(channel=target)
        self.dispatcher = self.server.object(launched["context"]["guid"])
        # the client side of the persistent context, as the launch hands it on
        self.context = _ClientContext(self.dispatcher)
        self.session._follow_exit_in_persistent_context(self.context)

    @staticmethod
    def _carried(kwargs):
        """What the Playwright client puts in ``launchPersistentContext`` for these keywords: the names of the protocol, the environment as a list."""
        camel = {"user_data_dir": "userDataDir", "executable_path": "executablePath", "firefox_user_prefs": "firefoxUserPrefs", "timezone_id": "timezoneId"}
        carried = {camel.get(key, key): value for key, value in kwargs.items()}
        carried["env"] = [{"name": name, "value": value} for name, value in kwargs["env"].items() if value is not None]
        return carried

    def _egress(self, proxy, atteso, **kw):
        self.checks.append(proxy["server"])
        return self.answer[0]

    def the_exit_moves_to_tokyo(self):
        """The exit changes, with the families of the launch, and the interval has gone by; what the engine was sent so far is forgotten."""
        self.answer[0] = (_session.USCITA_DERIVATA, _exit(TOKYO_ADDRESSES))
        self.now[0] += INTERVAL_S + 1
        self.session._ultimo_controllo_uscita = float("-inf")
        self.engine.sent.clear()
        self.checks.clear()
        self.relay.started.clear()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def persistent(monkeypatch, tmp_path, declared_engine):
    launch = _Persistent(monkeypatch, tmp_path, declared_engine)
    yield launch
    launch.close()


@pytest.fixture(params=["America/New_York", ROME], ids=["a-zone-other-than-the-exits", "the-zone-the-exit-has"])
def persistent_with_the_zone_of_the_user(request, monkeypatch, tmp_path, declared_engine):
    launch = _Persistent(monkeypatch, tmp_path, declared_engine, timezone=request.param)
    launch.zone_of_the_user = request.param
    yield launch
    launch.close()


def test_the_product_launches_a_persistent_context_that_carries_none_of_its_zone_its_language_and_its_position(persistent):
    """The control of the tests below: what the product writes for the default context of a persistent launch. A test that handed the server the proxy alone (as this file did)
    made no claim about the launch that exists: this one says what the launch carries. With a persona file (every launch has one) the client writes none of the three of its own
    initiative (rule 2 and I3 of the design of the union: a field present in the params of a context is its caller's, whatever its value), so the server gives them
    to the default context as the session declares them, and each one follows the exit and the file."""
    carried = persistent.sent_by_the_client
    assert carried["proxy"] == PROXY and not {"timezone_id", "locale", "geolocation"} & set(carried), sorted(carried)
    assert persistent.dispatcher.follows == {"timezone", "languages", "location"}, persistent.dispatcher.follows
    assert [p.get("timezoneId") for m, p in persistent.engine.sent if m == "Browser.setTimezoneOverride" and not p.get("browserContextId")] == [ROME], (
        "the default context was not born with the zone the session declares: the engine was sent %r" % (persistent.engine.sent,))


def test_the_zone_the_user_wrote_for_a_persistent_launch_stays_and_the_position_follows_the_exit(persistent_with_the_zone_of_the_user):
    """Rule 2 for the launch (the user wrote `timezone=`): the zone is the user's, whatever the exit does and even when it is the very zone the exit has at the launch, and the
    position, which the user did not write, follows. Red on the line (``29132e76``), where the client wrote the three and none followed, and on a rule that compares the zone with
    the one the exit decides (the zone of the user equal to the exit's would follow it to Tokyo)."""
    launch = persistent_with_the_zone_of_the_user
    carried = launch.sent_by_the_client
    assert carried["timezone_id"] == launch.zone_of_the_user and not {"locale", "geolocation"} & set(carried), sorted(carried)
    assert launch.dispatcher.follows == {"languages", "location"}, launch.dispatcher.follows
    launch.the_exit_moves_to_tokyo()
    launch.context.new_page()
    zones = [p for m, p in launch.engine.sent if m == "Browser.setTimezoneOverride"]
    points = [p for m, p in launch.engine.sent if m == "Browser.setGeolocationOverride"]
    assert zones == [], "the zone the user wrote was moved with the exit: %r" % (zones,)
    assert [p.get("geolocation") for p in points] == [POINT_TOKYO] and not points[0].get("browserContextId"), (
        "the position the default context of the persistent launch was sent for an exit that moved to Tokyo: %r" % (points,))


def test_the_zone_and_the_position_of_the_default_context_of_a_persistent_launch_behind_a_proxy_follow_the_exit(persistent):
    """T0 (persona-live, design of the union of the wrapper, rule 4): the default context of a persistent launch behind the proxy of the launch is a context of the
    session. When the exit moves, the page opened in it declares the zone and the position of the new exit, and the engine is sent no other zone and no other position
    for it than those of the new exit.

    Red on the line (``29132e76``): the client writes the zone and the position for that context (``_persistent_context_kwargs``), so for the server they are written by the caller
    (``ExitFollow`` ``zone_written``/``position_written``, ``exit_follow.py``) and ``_send`` sends nothing: the page stays at Rome with the exit at Tokyo. The test that stood here
    handed the server the proxy alone, a launch the product never makes, and was green on that."""
    persistent.the_exit_moves_to_tokyo()
    persistent.context.new_page()
    zones = [p for m, p in persistent.engine.sent if m == "Browser.setTimezoneOverride"]
    points = [p for m, p in persistent.engine.sent if m == "Browser.setGeolocationOverride"]
    assert [z.get("timezoneId") for z in zones] == [TOKYO] and not zones[0].get("browserContextId"), (
        "the zone the default context of the persistent launch was sent for an exit that moved to Tokyo: %r (the engine was sent %r)" % (zones, [m for m, _ in persistent.engine.sent]))
    assert [p.get("geolocation") for p in points] == [POINT_TOKYO] and not points[0].get("browserContextId"), (
        "the position the default context of the persistent launch was sent for an exit that moved to Tokyo: %r" % (points,))


def test_a_change_of_the_zone_in_the_persona_file_reaches_the_default_context_of_a_persistent_launch_behind_a_proxy(persistent):
    """T0, the file side (rule 4: the three fields of that context follow the exit AND the file): a person who writes another zone in `persona.json` of a profile that
    stays behind the proxy of its launch changes the zone of its default context, as for a launch with no proxy.

    Red on the line (``29132e76`` + the persona, ``79be4577``): the context is made with the proxy of the launch, so the core's `follows` is empty for it (a context with a
    proxy of its own follows nothing: the exit of THAT proxy decides) and the change of the file never reaches it. The default context of a launch is not given a proxy of
    its own: it is the session's, behind the session's proxy."""
    import dataclasses
    import pathlib

    from invisible_core.persona_file import PERSONA_FILE, parse_persona

    browser = persistent.browser
    assert browser._persona_watcher is not None, "the launch composed a persona and the server watches the file of the profile"
    browser._persona_watcher.stop()                    # the test looks by hand: no look of the thread between two lines
    path = pathlib.Path(persistent.sent_by_the_client["user_data_dir"]) / PERSONA_FILE
    persistent.engine.sent.clear()
    path.write_bytes((json.dumps(dataclasses.replace(parse_persona(path.read_bytes()), timezone="Europe/Berlin").to_json()) + "\n").encode("utf-8"))
    assert browser._persona_watcher.poll() is not None, "the change of the zone of the file was refused or applied to nothing"
    applied = [params for name, params in persistent.engine.sent if name == "Browser.applyPersonaLive"]
    assert len(applied) == 1 and [c for c in applied[0]["contexts"] if "browserContextId" not in c and c.get("timezoneId") == "Europe/Berlin"], (
        "the zone of the file did not reach the default context of the persistent launch: the engine was sent %r" % (persistent.engine.sent,))


def test_one_change_of_the_exit_is_followed_once_in_a_persistent_context_with_a_proxy(persistent):
    persistent.the_exit_moves_to_tokyo()
    persistent.context.new_page()
    engine, relay, checks = persistent.engine, persistent.relay, persistent.checks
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
