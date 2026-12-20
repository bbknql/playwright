"""E2E: closing a context starts nothing for it afterwards, and the context made after it loads its page.

A context with a proxy of its own resolves its names by DoH through that proxy. While the DoH holds the answers of a label (``FakeDoh.held_names``: a query for a name under the label is held until its connection ends,
and no time decides when), the page of the context asks for ten names under that label, so the DoH has in hand a query for each of them, by the road of the context. Then the context is closed (``context.close()``, the
command that removes the browser context). From that moment nothing new may be started for the context:

1. the close command is answered (the call returns);
3. nothing new is started for the context after that answer. The boundary is the lab event taken when the call returned (``ds.lab_event()``, numbered by the same counter as the events of the DoH and of the gateway).
   New activity is a query that arrived on a TLS connection OPENED after that event (``FakeDoh.query_events``, the event of the opening of its connection is its fifth field), or a CONNECT to the gateway of the road
   with a lab event after it (``DohGateway.connect_events``), so the lookups are not retried on a new connection and nothing is connected for a removed context. A query written before the close and read after it is
   not new, and a connection that is still open after the close is not new activity either. The window in which this is read runs from the answer to the close to the exit of the browser, and it holds the visit of the
   second context (4) and the closing of that context: the lab is read for it after the browser has exited;
4. a context made afterwards, under a name the DoH answers at once, loads its page (a check of its own: the page of the second context is a visit, not a synchronisation with anything of the first; it comes after the
   answer to the close of the first, so what it does there is inside the window of (3)).

(The numbers keep those of the first form of this test, which also promised (2): every DoH connection of the road closed and every held query given up when the context is removed. That promise is gone: an engine that closed
the connections and abandoned the queries at the removal lost the beacon a page sends in ``pagehide``, which a page sees. The engine now marks the removed context and cuts nothing that is out, so a connection may stay open and a held query may stay held until the browser exits; what it does not do
is retry a lookup of the removed context that failed: ``netwerk/dns`` of the series, correction D9 of the final 5, ``66c912adf8bf7e00f3f13bfd175d16776eb07c59``.)

The test reads events, never a time. It waits for a query for EACH of the ten names (``wait_for_names``, notified by the arrival of each query, a name counting through its HTTPS record); the deadline of that wait is a
guard that decides nothing on an engine that keeps the contract. The engine gives a lookup up on its own after ``network.trr.request_timeout_mode_trronly_ms`` (30 s; the lookup of a context with a proxy is a TRR-only
request: ``TRRService::GetRequestTimeout`` reads the mode of the request, TRRService.cpp:494-496 with the hook of the series ``network/doh/HOOKS.json:177-181``, and the timer is set at TRR.cpp:411-415), and after
``network.trr.request_timeout_ms`` (TRRService.cpp:513) when the mode of the request is not the TRR-only one. This cell puts both out of reach (``OUT_OF_REACH``), and the idle time after which the FakeDoh itself ends an
h2 connection with nothing held (``FakeDoh.idle_s``, 60 s), so nothing that the clock does can be read as something the close started. The message of a red says what the DoH and the gateway saw after the close
(queries on connections opened after it, CONNECTs after it).

Red by assertion on an engine that retries the lookups of a removed context on a new connection, or connects for it afterwards (the 76 engine, which is read at the gate-only of the final 6): a query on a connection
opened after the answer to the close, or a CONNECT to the gateway of the road after it. Green on the engine with correction D9: the removed context is marked, its lookups that fail are not asked again.

There is no retail arm. A retail Firefox has no context with a proxy of its own (its proxy is the one of the browser), so no retail run can say what happens to the lookups of a context that is removed; the
expected outcome is what the engine promises when a context is removed: nothing is started for it afterwards, and the contexts that are made next work.

Hermetic like its siblings (``test_context_proxy_only_resolves_by_doh_e2e.py``): the fixtures, the FakeDoh, the gateway and the page server are imported or in ``conftest.py``.
"""
from __future__ import annotations

from collections import Counter

import pytest

# The hermetic session (autouse, imported by name) and the helpers of the DoH e2e.
from test_doh_through_the_proxy_e2e import PREFS, _hermetic_session, _page_in, _text  # noqa: F401
from _session_end import EndingPlaywright

import _doh_servers as ds

pytestmark = pytest.mark.e2e

#: The label whose answers the FakeDoh never sends, and the names the page of the first context asks under it.
LABEL = "held.test"
NAMES = ["n%d.%s" % (i, LABEL) for i in range(10)]
#: The guard of each wait, in seconds: the longest a healthy run is allowed, never a measure; the verdict does not read it.
GUARD_S = 60
#: A time no run reaches: the time-outs of a lookup of the engine in ms, and the idle time of the FakeDoh (``FakeDoh.idle_s``) in s. On an engine that does not cancel, nothing ends the connection and the guard expires.
OUT_OF_REACH = 600000
#: The two time-outs of a TRR request: ``TRRService::GetRequestTimeout`` returns the first for a TRR-only request (a lookup of a context with a proxy) and the second otherwise (TRRService.cpp:494-513).
TIMEOUT_PREFS = {"network.trr.request_timeout_mode_trronly_ms": OUT_OF_REACH, "network.trr.request_timeout_ms": OUT_OF_REACH}

#: What the page does: asks for each name by an image, and keeps them (a lookup in flight needs its channel alive).
ASK = """(urls) => { window.asked = urls.map(url => { const image = new Image(); image.src = url; return image; }); return window.asked.length; }"""


def test_closing_a_context_is_answered_starts_nothing_for_it_afterwards_and_a_later_context_loads(firefox_binary, doh, pages, gateway):
    road_a, road_b = gateway("gw-a"), gateway("gw-b")
    doh.held_names.add(LABEL)
    doh.idle_s = OUT_OF_REACH                                         # the server never ends a connection of its own accord in this cell
    # No launch proxy: each context has the road of its own proxy. The same prefs as every DoH e2e, with the time-outs of a lookup out of reach.
    with EndingPlaywright(seed=42, binary_path=firefox_binary, proxy=None, extra_prefs={**PREFS, **TIMEOUT_PREFS}, headless=True) as browser:
        context_a, page_a = _page_in(browser, proxy=road_a.proxy)
        page_a.goto(pages.url("page-a.test"), wait_until="load", timeout=30000)
        assert "HOST=page-a.test:%d" % pages.port in _text(page_a), "preparation: the first context did not load its page"
        page_a.evaluate(ASK, ["http://%s:%d/held.png" % (name, pages.port) for name in NAMES])
        arrived = doh.wait_for_names(road_a.name, NAMES, GUARD_S)
        without_query = [name for name in NAMES if not doh.queries_under(road_a.name, name)]
        assert arrived, ("preparation: the DoH had no query by the road of the first context for %d of the %d names the page asked for within the guard of %d s: %s"
                         % (len(without_query), len(NAMES), GUARD_S, without_query))

        context_a.close()                                             # (1) the close command is answered: the call returns
        answered = ds.lab_event()                                     # (3) the boundary: nothing new is started for the context after this event

        # (4) Only now a new context loads its page: it is the window in which the lookups of the first context could be started again, and the closing of that context ends it.
        context_b, page_b = _page_in(browser, proxy=road_b.proxy)
        page_b.goto(pages.url("page-b.test"), wait_until="load", timeout=30000)
        text_b = _text(page_b)
        context_b.close()

    # (3) New activity, read after the exit of the browser: from the answer to the close to here. A query on a connection opened after that event, a CONNECT with an event after it.
    asked = Counter((name, qtype) for _e, name, qtype, _via, _opened in doh.queries_under(road_a.name, LABEL))
    late_queries = [(e, name, qtype, opened) for e, name, qtype, via, opened in list(doh.query_events) if via == road_a.name and opened > answered]
    late_connects = [(e, host, port) for e, host, port in list(road_a.connect_events) if e > answered]
    problems = []
    if "HOST=page-b.test:%d" % pages.port not in text_b:
        problems.append("the second context did not load its page: %r" % text_b)
    if late_queries:
        problems.append("%d quer(ies) arrived by the road of the closed context on a connection opened after the answer to the close (event %d), as (event, name, type, event of the opening of its connection): %s"
                        % (len(late_queries), answered, late_queries))
    if late_connects:
        problems.append("%d CONNECT(s) reached the gateway of the closed context after the answer to the close (event %d), as (event, host, port): %s" % (len(late_connects), answered, late_connects))
    assert not problems, ("closing the context was followed by new activity for it (answer to the close at event %d; the DoH had %d quer(ies) of its road in hand, %d CONNECT(s) at its gateway):\n  %s"
                          % (answered, sum(asked.values()), len(road_a.connect_events), "\n  ".join(problems)))
