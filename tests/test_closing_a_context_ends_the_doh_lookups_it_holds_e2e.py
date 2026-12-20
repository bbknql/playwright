"""E2E: closing a context ends the DoH lookups it has in flight, closes the DoH connections of its road, and starts nothing for it afterwards.

A context with a proxy of its own resolves its names by DoH through that proxy. While the DoH holds the answers of a label (``FakeDoh.held_names``: a query for a name under the label is held until its connection ends,
and no time decides when), the page of the context asks for ten names under that label, so the DoH has in hand a query for each of them, by the road of the context. Then the context is closed (``context.close()``, the
command that removes the browser context). From that moment nothing of the context may be alive:

1. the close command is answered (the call returns);
2. every DoH connection that arrived by the road of the context is closed, and every query the DoH held for it was given up by the client (``FakeDoh.cancelled``): read at the moment the last connection ended
   (``wait_until_closed``), before the browser exits, when ``cancelled`` is complete (the connection records what it still holds before it leaves ``open_connections``);
3. nothing new is started for the context after the end of its last DoH connection. The boundary is that end, the lab event ``FakeDoh.closed_connections`` records when ``wait_until_closed`` returns true
   (``FakeDoh.last_closed_event``), not the moment a call returned or a moment the test read the lab: a query written before the close and read after it is not late. New activity is a query that arrived on a TLS
   connection OPENED after that event (``FakeDoh.query_events``, the event of the opening of its connection is its fifth field), or a CONNECT to the gateway of the road with a lab event after it
   (``DohGateway.connect_events``, numbered by the same counter), so the lookups are not retried on a new connection and nothing is connected for a removed context. The window in which this is read runs from the end of
   the last DoH connection of the road to the exit of the browser, and it holds the visit of the second context (4) and the closing of that context: the lab is read for it after the browser has exited;
4. a context made afterwards, under a name the DoH answers at once, loads its page (a check of its own: the page of the second context is a visit, not a synchronisation with anything of the first; it comes after the end of the last
   DoH connection of the first road, so what it does there is inside the window of (3)).

The test reads events, never a time (the points (1) and (2) are read at the end of the last DoH connection, (3) after the exit of the browser). It waits for a query for EACH of the ten names (``wait_for_names``, notified by the arrival of each query, a name counting through its HTTPS record) and for the end of the last DoH
connection of the road (``wait_until_closed``, notified by the end of each connection). The deadline of those waits is a guard that decides nothing on an engine that keeps the contract. On an engine that does not
cancel, the connection never ends by itself in this cell, so the guard expires and the cell is red as "blocked": the engine gives a lookup up on its own after ``network.trr.request_timeout_mode_trronly_ms`` (30 s; the
lookup of a context with a proxy is a TRR-only request: ``TRRService::GetRequestTimeout`` reads the mode of the request, TRRService.cpp:494-496 with the hook of the series ``network/doh/HOOKS.json:177-181``, and the timer is set at TRR.cpp:411-415), and after
``network.trr.request_timeout_ms`` (TRRService.cpp:513) when the mode of the request is not the TRR-only one. This cell puts both out of reach (``OUT_OF_REACH``), so a connection that is gone was ended by the engine
for the removed context, not by the time of a lookup; and it puts out of reach the idle time after which the FakeDoh itself ends an h2 connection with nothing held (``FakeDoh.idle_s``, 60 s), so a connection
the engine leaves open with its streams reset is not counted as closed by the server. The message of a red says what the DoH and the gateway saw (connections still open with their road, queries and CONNECTs from the end of the last connection to the exit of the browser).

Red by assertion on an engine that does not hear the removal of the context in its resolver and its sockets (the 76 engine): the DoH connection of the road of the context stays open (red as "blocked"), or its held
queries are never given up, or a lookup that ended is asked again on a new connection (a query on a connection opened after the end of the last one, a CONNECT after it). Green on the engine that hears it: the lookups of
the context are ended with an abort, its connections are closed, a late answer closes the channel instead of connecting, and a lookup that ended so is not retried.

There is no retail arm. A retail Firefox has no context with a proxy of its own (its proxy is the one of the browser), so no retail run can say what happens to the lookups of a context that is removed; the expected
outcome is what the engine promises when a context is removed: its lookups are aborted, its connections are closed, and nothing is started for it afterwards.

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


def test_closing_a_context_ends_its_doh_lookups_closes_its_connections_and_starts_nothing(firefox_binary, doh, pages, gateway):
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
        assert doh.alpn_of(road_a.name) == {"h2"}, ("preparation: the DoH connections of the road of the first context are not all h2 (%s), and only the h2 hold records what the client gave up"
                                                    % doh.alpn_of(road_a.name))

        context_a.close()                                             # (1) the close command is answered: the call returns
        answered = ds.lab_event()

        # (2) The last DoH connection of the first road ends. It is read NOW, before the visit of the second context and before the browser exits: `cancelled` is complete for the connections that ended (a connection records
        # the queries it still holds before it leaves `open_connections`), and a read after the exit of the browser would see only what the exit itself gave up.
        closed = doh.wait_until_closed(road_a.name, GUARD_S)
        ended = doh.last_closed_event(road_a.name) if closed else None
        still_open = doh.open_connections(road_a.name)
        queries = doh.queries_under(road_a.name, LABEL)
        asked = Counter((name, qtype) for _e, name, qtype, _via, _opened in queries)
        given_up = Counter((a.name, a.qtype) for a in list(doh.cancelled) if a.via == road_a.name and (a.name == LABEL or a.name.endswith("." + LABEL)))
        connections_served = len([1 for via, _p in doh.connections if via == road_a.name])

        # (4) Only now a new context loads its page: it is the window in which the lookups of the first context could be started again, and the closing of that context ends it.
        context_b, page_b = _page_in(browser, proxy=road_b.proxy)
        page_b.goto(pages.url("page-b.test"), wait_until="load", timeout=30000)
        text_b = _text(page_b)
        context_b.close()

    # (3) New activity, read after the exit of the browser: from the end of the last DoH connection of the first road to here. A query on a connection opened after that end, a CONNECT with an event after it.
    late_queries = [(e, name, qtype, opened) for e, name, qtype, via, opened in list(doh.query_events) if via == road_a.name and ended is not None and opened > ended]
    late_connects = [(e, host, port) for e, host, port in list(road_a.connect_events) if ended is not None and e > ended]
    problems = []
    if "HOST=page-b.test:%d" % pages.port not in text_b:
        problems.append("the second context did not load its page: %r" % text_b)
    if not closed or still_open:
        problems.append("blocked: %d DoH connection(s) of the road of the closed context were still open at the DoH after the guard of %d s (the time-outs of a lookup and the idle time of the DoH are out of reach in this cell): %s"
                        % (len(still_open), GUARD_S, still_open))
    never_given_up = asked - given_up
    if never_given_up:
        problems.append("%d held quer(ies) of the closed context were never given up by the client when the last DoH connection of its road had ended (asked, not in `cancelled`): %s"
                        % (sum(never_given_up.values()), sorted(never_given_up.elements())))
    if late_queries:
        problems.append("%d quer(ies) arrived by the road of the closed context on a connection opened after the end of its last DoH connection (event %s), as (event, name, type, event of the opening of its connection): %s"
                        % (len(late_queries), ended, late_queries))
    if late_connects:
        problems.append("%d CONNECT(s) reached the gateway of the closed context after the end of its last DoH connection (event %s), as (event, host, port): %s" % (len(late_connects), ended, late_connects))
    assert not problems, ("closing the context did not end what it had in flight (answer to the close at event %d, last DoH connection of its road ended at event %s; the DoH had %d quer(ies) of its road in hand, %d CONNECT(s) at its gateway, %d connection(s) of its road served):\n  %s"
                          % (answered, ended, sum(asked.values()), len(road_a.connect_events), connections_served, "\n  ".join(problems)))
