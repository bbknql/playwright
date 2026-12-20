"""A launch behind a proxy whose exit shows no address measures that exit ONCE, not twice in a row (no browser).

THE KNOWN-BAD INPUT. An HTTP proxy that answers every CONNECT with a 525 after 10 s gives an exit that saw no address.
The launch measured it in its geo step (``prepare_session_geo``) and the persistent launch measured it AGAIN for its default context:
``op_launch_persistent`` hands its params to ``op_default_context``, which calls ``_apply_context_options(None, params)``, and a ``proxy`` in them
makes the default context "a context given a proxy of its own" (``own_proxy_context``), whose exit comes from the browser's ``ExitCache``, and
the cache kept only the exits that saw an address. Two measurements one after the other, each up to the budget of 15 s.

The rule: the default context is the launch's own (the same proxy in the same instant), so it takes the exit the launch measured, whether it
saw an address or not, and the ``road`` it declares with ``Browser.setContextProxy`` is the one of the first command (``Browser.setBrowserProxy``).

The measurement of the exit is replaced by a counter that answers an exit that saw nothing, and the engine's pipe by one that records. The
launch is composed the way the launcher composes it: ``prepare_session_geo``, then the prefs of the session with the pref of the exit
(``_build_prefs``), then ``op_launch_persistent``.
"""
from __future__ import annotations

import pytest

from _browser_census import closes_with_the_test
from invisible_core import _geo, prepare_session_geo
from invisible_core._exit import UNMEASURED, Exit, Forms
from invisible_core.juggler.connection import EventListeners
from invisible_playwright import _session
from invisible_playwright._juggler import server as server_module
from invisible_playwright._juggler.server import BrowserTypeDispatcher, JugglerServer
from invisible_playwright.launcher import InvisiblePlaywright

pytestmark = pytest.mark.unit

PROXY = {"server": "http://192.0.2.1:3128", "username": "alice", "password": "not-a-secret"}
STUN = "198.51.100.5:19302"
ROME = "Europe/Rome"


class _Engine(EventListeners):
    """The engine as the server sees it: records every command, numbers the contexts and the pages."""

    def __init__(self):
        super().__init__()
        closes_with_the_test(self)
        self.sent = []
        self.first = None

    def startup_send(self, method, params=None):
        return self.send(method, params, timeout=None)

    def send(self, method, params=None, session=None, timeout=30.0):
        self.sent.append((method, params))
        return {}

    def close(self, timeout=5.0):
        pass


def test_a_launch_behind_a_proxy_that_shows_no_address_measures_the_exit_once(monkeypatch, tmp_path):
    calls = []

    def measure_exit(proxy=None, stun_servers=(), **kw):
        calls.append(proxy)
        return Exit(None, None, None, None, ConnectionError("525"), forms=Forms(UNMEASURED, UNMEASURED, UNMEASURED), stable=None)

    monkeypatch.setattr(_geo, "measure_exit", measure_exit)
    engine, started = _Engine(), {}

    def launch(executable, profile_dir, **kwargs):
        started.update(kwargs)
        return engine

    monkeypatch.setattr(server_module.juggler, "launch", launch)

    # the geo step of the launch, as the launcher makes it (`launcher.py`, `remote.py`): the zone and the language are written, so an exit that saw
    # nothing decides nothing
    session = InvisiblePlaywright(seed=7, proxy=PROXY, udp_stun_servers=[STUN], timezone=ROME, locale="it-IT")
    geo = prepare_session_geo(session._timezone, session._proxy, session._locale_requested, seed=session.seed, udp_stun_servers=session._udp_stun_servers)
    _session.apply_session_geo(session, geo)
    assert len(calls) == 1, "the geo step of the launch did not measure the exit once (%d)" % len(calls)
    # the prefs of the session carry the exit of the launch in `EXIT_PREF`, written by the one function that writes it
    prefs = session._build_prefs()
    assert server_module.EXIT_PREF in prefs

    server = JugglerServer()
    try:
        server.attach(type("R", (), {"emit_message": lambda self, m: None})())
        BrowserTypeDispatcher(server).op_launch_persistent(
            {"executablePath": "x", "firefoxUserPrefs": prefs, "proxy": PROXY, "userDataDir": str(tmp_path),
             "timezoneId": ROME, "locale": "it-IT"})
        roads = [p["road"] for m, p in engine.sent if m == "Browser.setContextProxy" and not p.get("browserContextId")]
        assert len(calls) == 1, (
            "a launch behind a proxy that shows no address measured its exit %d times in a row (the geo step and then the default context); "
            "the default context is the launch's own and takes the exit the launch measured" % len(calls))
        assert len(roads) == 1, "the default context was sent %d Browser.setContextProxy commands" % len(roads)
        assert roads[0] == started["proxy_command"][1]["road"], (
            "the road of the default context is not the one of the first command: %r against %r" % (roads[0], started["proxy_command"][1]["road"]))
    finally:
        server.shutdown()
