"""E2E: a page still loads when the proxy refuses the FIRST connection the browser opens to the DoH server, as it does on retail connected directly.

The browser resolves a name it has never seen with DNS over HTTPS. Behind a proxy that lookup is a connection to the DoH server through the proxy, and a proxy may refuse a connection
(a 502 from an HTTP or HTTPS proxy, a general failure from a SOCKS5 one) and accept the next one a moment later. A lookup that does not try again after that refusal fails the page, where a
lookup of retail does not fail at all: retail connected directly has no proxy to refuse it and loads the page.

The lab (``_proxy_lab``): loopback only, the FakeDoh, the CA of the lab, a TLS site whose names are the zone of the FakeDoh. After the launch, just before the visit, the proxy is armed to refuse the
first CONNECT to the DoH server's port (502, or SOCKS5 reply 1), and the DoH connections the browser holds are closed so that the lookup of the visit opens a new one. The proxy answers nothing but
success at the launch, because the core refuses a proxy that gives a 4xx to a CONNECT to an address.

Two controls come first: retail must load the page (else BROKEN CONTROL, no finding about ours), and the lab must have refused (the record of the proxy shows a refused CONNECT to the DoH port
during the visit, else the lab is the failure: a page that loads then proves nothing).
"""
from __future__ import annotations

from typing import Any, Dict

import pytest

from invisible_core import SessionGeo, decide_session_locale
from _stock_twin import BrokenControl
from invisible_playwright import InvisiblePlaywright

import _dualstack_cells as cells
import _lab_egress
import _proxy_lab as lab_of
import _retail_reference as retail
from _proxy_lab import KINDS, Lab, ours_page, retail_page, visit

pytestmark = pytest.mark.e2e

GEO = SessionGeo("America/New_York", _lab_egress.an_exit(), latitude=40.7128, longitude=-74.0060, locale=decide_session_locale("en-US"))


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    import h2  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

    made = Lab(tmp_path_factory.mktemp("doh-retry"))
    yield made
    made.close()


@pytest.fixture(scope="module")
def trust_model(lab, tmp_path_factory):
    """The files of a profile that trusts the CA of the lab, written by the retail browser (``trust_roots``) and copied into the profile of every launch of ours."""
    return cells.prepare_trust_model(retail.retail_executable(), str(lab.ca.ca_pem), tmp_path_factory.mktemp("doh-retry-trust"))


@pytest.fixture(autouse=True)
def _hermetic_session(monkeypatch):
    """No egress lookup on the internet and no egress drift check through the proxy: this test is about the browser's lookup, so the exit is declared."""
    monkeypatch.setattr("invisible_playwright.launcher.prepare_session_geo", lambda tz, proxy, locale, **_kw: GEO)
    monkeypatch.setattr(InvisiblePlaywright, "_assert_uscita_invariata", lambda self: None)
    monkeypatch.setattr("invisible_core._geo._http_get", _lab_egress.echoes_of(GEO.exit.v4))


def _phases(reading: Dict[str, Any]) -> str:
    timing = reading.get("timing")
    return "no Resource Timing entry for the fetch" if timing is None else "gap %.1f ms, dns %.1f ms, connect %.1f ms" % (timing["gap"], timing["dns"], timing["connect"])


def _doh_attempts(lab: Lab, since: int) -> str:
    """What reached the proxy for the DoH server's port after record ``since``: (command, target, answer) of each attempt."""
    return str([(r.get("command"), r.get("target"), r.get("outcome")) for r in lab.proxy_log[since:] if r.get("port") == lab.doh.port])


@pytest.fixture(scope="module")
def retail_loaded(lab):
    """Retail Firefox 159, directly connected, fetches a new name after its DoH connections were closed: what it read."""
    with retail_page(lab) as (evaluate, pause):
        return visit(lab, evaluate, pause, before=lab.doh.drop)


@pytest.mark.parametrize("kind", KINDS)
def test_a_refused_first_doh_connect_is_retried(kind, lab, retail_loaded, trust_model, engine_at_least, tmp_path):
    """The proxy of ``kind`` refuses the first connection to the DoH server of a visit and accepts the next; the page loads, as on retail."""
    engine_at_least("firefox-74")
    if "error" in retail_loaded:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159, connected directly with DNS over HTTPS to the FakeDoh, did not load the page: %s (%s)"
                            % (retail_loaded["error"], _phases(retail_loaded)))
    with ours_page(lab, kind, trust_model, tmp_path) as (evaluate, pause, proxy):
        since = len(lab.proxy_log)

        def arm_and_close() -> None:
            proxy.arm(lab.doh.port)
            lab.doh.drop()

        reading = visit(lab, evaluate, pause, before=arm_and_close, proxy=proxy)
    print("doh retry [%s]: page %s; DoH attempts at the proxy (command, target, answer): %s; phases: %s"
          % (kind, "FAILED: " + reading["error"] if "error" in reading else "loaded", _doh_attempts(lab, since), _phases(reading)))
    refused = [r for r in lab.proxy_log[since:] if r.get("port") == lab.doh.port and r.get("outcome") == lab_of.REFUSED]
    assert refused, ("the lab did not refuse: the proxy recorded no refused CONNECT to the DoH server (port %d) during the visit, so a page that loads or fails says nothing about a retry. DoH attempts: %s"
                     % (lab.doh.port, _doh_attempts(lab, since)))
    assert "error" not in reading, ("the page did not load behind the %s proxy that refused the first DoH connection (retail connected directly loads it): the page said %r; the DoH attempts that reached the proxy, "
                                    "with its answer to each: %s; phases of the fetch: %s"
                                    % (kind, reading["error"], _doh_attempts(lab, since), _phases(reading)))
