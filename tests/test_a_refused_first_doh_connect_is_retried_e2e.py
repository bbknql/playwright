"""E2E: a page still loads when the proxy refuses the connections the browser opens to the DoH server, as it does on retail connected directly.

The browser resolves a name it has never seen with DNS over HTTPS. Behind a proxy that lookup is a connection to the DoH server through the proxy, and a proxy may refuse a connection
(a 502 from an HTTP or HTTPS proxy, a general failure from a SOCKS5 one) and accept the next one a moment later. A lookup that does not try again after that refusal fails the page, where a
lookup of retail does not fail at all: retail connected directly has no proxy to refuse it and loads the page.

The lab (``_proxy_lab``): loopback only, the FakeDoh, the CA of the lab, a TLS site whose names are the zone of the FakeDoh. Ours is launched as the product launches it, behind a lab proxy of
the kind under test (P1, the launch proxy). The page runs in a NEW context made through the product, with a lab proxy of the same kind of its own (P2). The browser itself and its background
services keep P1; only P2 is armed. After the launch, just before the visit, P2 is armed to refuse the next CONNECT(s) to the DoH server's port (502, or SOCKS5 reply 1), and the DoH connections
the browser holds are closed so that the lookup of the visit opens a new one. Both proxies answer nothing but success at the launch, because the core refuses a proxy that gives a 4xx to a
CONNECT to an address.

Why the red on an engine without the fix is deterministic, by construction. A lookup of a context resolves by DoH through the proxy of its own context, and the DoH tunnel is not shared between
proxies, so P2 carries the DoH of the page's context and of nothing else: the page's context is the only user of P2, and every CONNECT to the DoH server that P2 refuses is a lookup of the
page's context. No lookup of the browser's own (its background services ask in the default context, through P1) can take a refusal armed on P2. The exit the lab declares for that context has no
IPv6: the core measures the exit of the context's proxy with the echoes of the lab, which answer the IPv4 question only, and sends ``v6: false`` with the context's proxy, and the engine asks IPv4
only for a lookup of a context whose exit has no IPv6. So the lookup of the page's name is an A request. That A request fails at the refused CONNECT. The resolver then sends the AAAA request,
to see whether the name exists, on a new tunnel that succeeds, and that AAAA request closes last, with its channel in order. An engine that decides the retry from the channel of the last request
sees a channel in order and does not retry, and an engine with no retry does not retry either: the lookup of the A request ends in error and the page fails, on both. The fixed engine decides from
the reason the A request failed and retries it once; the page loads. That holds for [http] and [https], where the refusal is a 502 to the CONNECT. For [socks5] the refusal is a connection
refused at the socket, which Mozilla's connection setup retries once with the other address family (the mechanism the second case below describes): the page loads on an engine with or without
the fix, so [socks5] is a guard that stays green, never the red of the fix.

Three controls come first: retail must load the page (else BROKEN CONTROL, no finding about ours), the lab must have refused (the record of P2 shows a refused CONNECT to the DoH port during the
visit, else the lab is the failure: a page that loads then proves nothing), and the page's context must have been alone (from the arming to the end of the visit P2 saw only CONNECTs to the DoH
server's port or to the site's port, and P1 saw no CONNECT to the site's port, else the lab is the failure: a refusal armed for the page was met by something else, or the page's traffic did not
leave by its own proxy).

The second case is the production shape: the session's first DoH exchange succeeds through P2 (a new name is fetched with nothing armed), the lab then closes the DoH connection, and the next two
CONNECTs to the DoH server, which a browser may open at the same moment for one new name, are refused on P2 (502, or SOCKS5 reply 1); every later one is accepted. Retail connected directly loads
the page after the same steps. The visit after the arming is the only lookup of the page's context after it, and P2 serves nobody else, so both refusals are met by the DoH requests of that
visit. The test waits until every DoH tunnel that was open at P2 at the instant of the drop has ended there (the browser saw the close; a tunnel opened after the drop is not waited for) before
the second fetch, and it checks that the lab made the shape: a first exchange through P2 and two refused CONNECTs. What the second case proves depends on the kind of proxy, and it claims no more:
- HTTP and HTTPS: the refusal is a 502 to the CONNECT. The A request fails at the first refusal, the AAAA check that follows meets the second, and the lookup ends in error unless the engine
  retries it. The page fails on an engine with no retry of the lookup and loads on an engine that retries it, also on one that decides by the channel of the last request (here the AAAA check
  failed too). It guards that a retry exists; how the fixed engine decides is the first case.
- SOCKS5: the refusal is a connection refused at the socket. Mozilla's connection setup retries a refused connection once with the other address family (DnsAndConnectSocket, MOZ_LOG nsHttp:5:
  "ToggleIpFamilyFlagsIfRetryEnabled", "retry DNS"), so both refusals are met by the connection of one DoH request (in the logged run on an engine without the retry, the HTTPS record of the
  name, which ends in NS_ERROR_CONNECTION_REFUSED), and the A request, queued behind it, gets a new connection ("Creating DnsAndConnectSocket" for the queued transaction) that is accepted. The
  lookup of the name never meets a refusal: [socks5] exercises that stock retry of the connection, never the retry of the lookup, loads with or without the fix, and has no row red on the old
  engine in the registry of regressions.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

import pytest

from invisible_core import SessionGeo, decide_session_locale
from _stock_twin import BrokenControl
from invisible_playwright import InvisiblePlaywright

import _dualstack_cells as cells
import _dualstack_proxies as dsp
import _lab_egress
import _proxy_lab as lab_of
import _retail_reference as retail
from _proxy_lab import KINDS, Lab, LabProxy, ours_page_in_a_context_of_its_own, retail_page, visit
from _waits import wait_until

pytestmark = pytest.mark.e2e

#: The deadline for the browser to close the DoH tunnels the lab closed, in seconds: the time a healthy run is allowed, never a measure.
CLOSE_DEADLINE_S = 30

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


def _mark(page_proxy: LabProxy, launch_proxy: LabProxy) -> Tuple[int, int]:
    """How many records P2 and P1 hold now: the edge of a window of the run."""
    return len(page_proxy.records), len(launch_proxy.records)


def _seen(records: List[Dict[str, Any]]) -> str:
    """What a list of records of a proxy says: (command, port, answer) of each."""
    return str([(r.get("command"), r.get("port"), r.get("outcome")) for r in records])


def _assert_the_page_context_was_alone(lab: Lab, page_proxy: LabProxy, launch_proxy: LabProxy, begin: Tuple[int, int], end: Tuple[int, int]) -> None:
    """From the arming (``begin``) to the end of the visit (``end``) P2, the proxy of the page's context, saw only CONNECTs to the DoH server's port or to the site's port (by construction every
    DoH CONNECT on P2 belongs to the page's context), and P1, the launch proxy, saw no CONNECT to the site's port (the page's traffic did not leave by the launch proxy). Else the lab is the
    failure, not the product."""
    ports = (lab.doh.port, lab.site_port)
    on_page = page_proxy.records[begin[0]:end[0]]
    stray = [r for r in on_page if not (r.get("command") == "CONNECT" and r.get("port") in ports)]
    assert not stray, ("the page's context was not alone behind its proxy: from the arming to the end of the visit its proxy (P2) recorded %d request(s) that are not a CONNECT to the DoH server (port %d) "
                       "or to the site (port %d): %s; everything it recorded in that window, as (command, port, answer): %s"
                       % (len(stray), lab.doh.port, lab.site_port, _seen(stray), _seen(on_page)))
    left = [r for r in launch_proxy.records[begin[1]:end[1]] if r.get("command") == "CONNECT" and r.get("port") == lab.site_port]
    assert not left, ("the page's traffic left by the launch proxy: from the arming to the end of the visit the launch proxy (P1) recorded %d CONNECT(s) to the site (port %d): %s; "
                      "what P2, the proxy of the page's context, recorded in that window: %s" % (len(left), lab.site_port, _seen(left), _seen(on_page)))


def _doh_attempts(lab: Lab, records: List[Dict[str, Any]]) -> str:
    """What reached the proxy for the DoH server's port among ``records``: (command, target, answer) of each attempt."""
    return str([(r.get("command"), r.get("target"), r.get("outcome")) for r in records if r.get("port") == lab.doh.port])


@pytest.fixture(scope="module")
def retail_loaded(lab):
    """Retail Firefox 159, directly connected, fetches a new name after its DoH connections were closed: what it read."""
    with retail_page(lab) as (evaluate, pause):
        return visit(lab, evaluate, pause, before=lab.doh.drop)


@pytest.mark.parametrize("kind", KINDS)
def test_a_refused_first_doh_connect_is_retried(kind, lab, retail_loaded, trust_model, engine_at_least, tmp_path):
    """The proxy of the page's context (P2, of ``kind``) refuses the first connection to the DoH server of a visit and accepts the next; the page loads, as on retail. The red on an engine that
    does not retry as the fixed one does is deterministic: only the page's context uses P2, so the refused CONNECT is a lookup of the page's context; the exit declared for that context has no
    IPv6, so the lookup is an A request; it fails at the refusal, the AAAA request that follows on a new tunnel succeeds and closes last, and an engine that decides the retry by the channel of
    the last request, or has no retry, does not retry: the page fails. That is [http] and [https]; [socks5] loads with or without the fix (the module's docstring)."""
    engine_at_least("firefox-74")
    if "error" in retail_loaded:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159, connected directly with DNS over HTTPS to the FakeDoh, did not load the page: %s (%s)"
                            % (retail_loaded["error"], _phases(retail_loaded)))
    with ours_page_in_a_context_of_its_own(lab, kind, trust_model, tmp_path) as (evaluate, pause, page_proxy, launch_proxy):
        since = len(page_proxy.records)
        begins: List[Tuple[int, int]] = []

        def arm_and_close() -> None:
            begins.append(_mark(page_proxy, launch_proxy))
            page_proxy.arm(lab.doh.port)
            lab.doh.drop()

        reading = visit(lab, evaluate, pause, before=arm_and_close, proxy=page_proxy)
        end = _mark(page_proxy, launch_proxy)
    attempts = _doh_attempts(lab, page_proxy.records[since:])
    print("doh retry [%s]: page %s; DoH attempts at the proxy of the page's context (command, target, answer): %s; phases: %s"
          % (kind, "FAILED: " + reading["error"] if "error" in reading else "loaded", attempts, _phases(reading)))
    refused = [r for r in page_proxy.records[since:] if r.get("port") == lab.doh.port and r.get("outcome") == lab_of.REFUSED]
    assert refused, ("the lab did not refuse: the proxy of the page's context recorded no refused CONNECT to the DoH server (port %d) during the visit, so a page that loads or fails says nothing "
                     "about a retry. DoH attempts: %s" % (lab.doh.port, attempts))
    _assert_the_page_context_was_alone(lab, page_proxy, launch_proxy, begins[0], end)
    assert "error" not in reading, ("the page did not load behind the %s proxy that refused the first DoH connection (retail connected directly loads it): the page said %r; the DoH attempts that reached "
                                    "the proxy of the page's context, with its answer to each: %s; phases of the fetch: %s"
                                    % (kind, reading["error"], attempts, _phases(reading)))


def _doh_record_timed(lab: Lab, records: List[Dict[str, Any]], origin: float) -> str:
    """What reached the proxy for the DoH server's port among ``records``: (command, answer, time in ms relative to ``origin``, a ``time.perf_counter()`` stamp) of each record."""
    return str([(r.get("command"), r.get("outcome"), "%+.0f ms" % ((r["at"] - origin) * 1000)) for r in records if r.get("port") == lab.doh.port and "at" in r])


@pytest.fixture(scope="module")
def retail_loaded_after_one_exchange(lab):
    """Retail Firefox 159, connected directly, fetches a new name (its first DoH exchange), its DoH connections are closed, then it fetches another new name: what it read of each."""
    with retail_page(lab) as (evaluate, pause):
        first = visit(lab, evaluate, pause)
        second = visit(lab, evaluate, pause, before=lab.doh.drop)
    return first, second


@pytest.mark.parametrize("kind", KINDS)
def test_two_refused_doh_connects_after_the_first_exchange_are_retried(kind, lab, retail_loaded_after_one_exchange, trust_model, engine_at_least, tmp_path):
    """The first DoH exchange of the session succeeds through the proxy of the page's context (P2, of ``kind``), the lab closes that connection (and the test waits for the tunnels open at P2 at that
    instant to end), and P2 refuses the next two connections to the DoH server; the page loads, as on retail. Only the page's context uses P2 and the visit is its only lookup after the arming,
    so both refused CONNECTs are DoH requests of the visit. [http] and [https] are red on an engine with no retry of the lookup and green on one that retries it (also by the channel of the last
    request: the AAAA check meets the second refusal). [socks5] exercises Mozilla's retry of a refused connection with the other address family, never the retry of the lookup: it loads with or
    without the fix (the module's docstring)."""
    engine_at_least("firefox-74")
    for which, reading in zip(("first", "second"), retail_loaded_after_one_exchange):
        if "error" in reading:
            raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159, connected directly with DNS over HTTPS to the FakeDoh, did not load the %s new name of the visit "
                                "(the second after its DoH connections were closed): %s (%s)" % (which, reading["error"], _phases(reading)))
    with ours_page_in_a_context_of_its_own(lab, kind, trust_model, tmp_path) as (evaluate, pause, page_proxy, launch_proxy):
        launch = len(page_proxy.records)
        first = visit(lab, evaluate, pause, proxy=page_proxy)
        since = len(page_proxy.records)
        started: List[float] = []
        begins: List[Tuple[int, int]] = []

        def arm_close_and_wait() -> None:
            begins.append(_mark(page_proxy, launch_proxy))
            page_proxy.arm(lab.doh.port, times=2)
            closed_by_the_drop = page_proxy.open_ids(lab.doh.port)
            lab.doh.drop()
            if not wait_until(lambda: not (closed_by_the_drop & page_proxy.open_ids(lab.doh.port)), CLOSE_DEADLINE_S, pause):
                pytest.fail("the browser did not close the DoH tunnels the lab closed within %s s: %d of the %d tunnels open at the drop are still open at the proxy of the page's context"
                            % (CLOSE_DEADLINE_S, len(closed_by_the_drop & page_proxy.open_ids(lab.doh.port)), len(closed_by_the_drop)), pytrace=False)
            started.append(time.perf_counter())

        second = visit(lab, evaluate, pause, before=arm_close_and_wait, proxy=page_proxy)
        end = _mark(page_proxy, launch_proxy)
    timed = _doh_record_timed(lab, page_proxy.records[since:], started[0])
    first_attempts = _doh_attempts(lab, page_proxy.records[launch:since])
    print("doh retry, two refused after the first exchange [%s]: first page %s; second page %s; DoH attempts at the proxy of the page's context during the first fetch: %s; "
          "after the arming, time relative to the second fetch (command, answer, time): %s; phases of the second: %s"
          % (kind, "FAILED: " + first["error"] if "error" in first else "loaded", "FAILED: " + second["error"] if "error" in second else "loaded", first_attempts, timed, _phases(second)))
    assert "error" not in first, ("the first new name of the session did not load behind the %s proxy with nothing refused (retail connected directly loads it): the page said %r; "
                                  "DoH attempts at the proxy of the page's context during that fetch: %s" % (kind, first["error"], first_attempts))
    served = [r for r in page_proxy.records[:since] if r.get("port") == lab.doh.port and r.get("command") == "CONNECT" and r.get("outcome") == dsp.OK]
    assert served, ("the lab did not make the shape: no DoH connection through the proxy of the page's context succeeded before the lab closed them, so no first exchange happened. DoH attempts: %s"
                    % _doh_attempts(lab, page_proxy.records[:since]))
    refused = [r for r in page_proxy.records[since:] if r.get("port") == lab.doh.port and r.get("outcome") == lab_of.REFUSED]
    assert refused, ("the lab did not refuse: the proxy of the page's context recorded no refused CONNECT to the DoH server (port %d) after the arming, so a page that loads or fails says nothing "
                     "about a retry. DoH attempts: %s" % (lab.doh.port, timed))
    _assert_the_page_context_was_alone(lab, page_proxy, launch_proxy, begins[0], end)
    assert "error" not in second, ("the page did not load behind the %s proxy that refused the two connections to the DoH server after the first exchange (retail connected directly loads it): the page said %r; "
                                   "the DoH attempts after the arming, with the proxy's answer and the time relative to the fetch: %s; phases of the fetch: %s"
                                   % (kind, second["error"], timed, _phases(second)))
    assert len(refused) == 2, ("the lab refused %d of the two connections it was armed to refuse, so the page that loaded did not meet two refusals. DoH attempts: %s"
                               % (len(refused), timed))
