"""E2E: closing a context ends the DoH lookups it has in flight, closes the DoH connections of its road, and starts nothing for it afterwards.

A context with a proxy of its own resolves its names by DoH through that proxy. While the DoH holds the answers of a label (``FakeDoh.held_names``: a query for a name under the label is held until its connection ends,
and no time decides when), the page of the context asks for many names under that label, so the DoH has in hand a number of queries that arrived by the road of the context. Then the context is closed
(``context.close()``, the command that removes the browser context). From that moment nothing of the context may be alive:

1. the close command is answered (the call returns);
2. every DoH connection that arrived by the road of the context is closed, and every query the DoH held for it was given up by the client (``FakeDoh.cancelled``), none ended by the server (``server_closed``);
3. no query arrives by the road of the context and no CONNECT reaches its gateway with a lab event after the answer to the close (``lab_event`` taken as the call returned; ``FakeDoh.query_events`` and
   ``DohGateway.connect_events`` are numbered by the same counter), so the lookups are not retried and nothing is connected for a removed context;
4. a context made afterwards, under a name the DoH answers at once, loads its page.

The points where the test reads are events, never a time: the DoH has the queries of the context in hand (``wait_for_queries``, notified by the arrival of each query); the load of the page of the second context, which
passes through the socket thread of the engine after the closings of the first (the socket thread closes the connection entries of a removed context in the order it received them); and the end of the last DoH connection of the
road of the context (``wait_until_closed``, notified by the end of each connection). The deadline of those waits is a guard against a block: it decides nothing on an engine that keeps the contract, and when it expires the message says
what the DoH and the gateway saw (connections still open with their road, queries after the answer to the close).

Red by assertion on an engine that does not hear the removal of the context in its resolver and its sockets (the 76 engine): the DoH connection of the road of the context stays open, the held queries are never given up
(or, once the TRR time-out of the engine gives them up, they are asked again by the same road: queries after the answer to the close), and a DoH that holds its queries leaves the lookups of a removed context to go on.
Green on the engine that hears it: the lookups of the context are ended with an abort, its connections are closed, a late answer closes the channel instead of connecting, and a lookup that ended so is not retried.

Hermetic like its siblings (``test_context_proxy_only_resolves_by_doh_e2e.py``): the fixtures, the FakeDoh, the gateway and the page server are imported or in ``conftest.py``.
"""
from __future__ import annotations

from collections import Counter

import pytest

# The hermetic session (autouse, imported by name) and the helpers of the DoH e2e.
from test_doh_through_the_proxy_e2e import _hermetic_session, _launch, _page_in, _text  # noqa: F401

import _doh_servers as ds

pytestmark = pytest.mark.e2e

#: The label whose answers the FakeDoh never sends, and the names the page of the first context asks under it.
LABEL = "held.test"
NAMES = ["n%d.%s" % (i, LABEL) for i in range(10)]
#: The lookups the DoH has in hand before the context is closed (fewer than the names: a lookup is a query for each type the engine asks, at least one per name).
IN_HAND = 8
#: The guard of each wait, in seconds: the longest a healthy run is allowed, never a measure; the verdict does not read it.
GUARD_S = 60

#: What the page does: asks for each name by an image, and keeps them (a lookup in flight needs its channel alive).
ASK = """(urls) => { window.asked = urls.map(url => { const image = new Image(); image.src = url; return image; }); return window.asked.length; }"""


def _under(name):
    return name == LABEL or name.endswith("." + LABEL)


def test_closing_a_context_ends_its_doh_lookups_closes_its_connections_and_starts_nothing(firefox_binary, doh, pages, gateway):
    road_a, road_b = gateway("gw-a"), gateway("gw-b")
    doh.held_names.add(LABEL)
    with _launch(firefox_binary, None) as browser:                    # no launch proxy: each context has the road of its own proxy
        context_a, page_a = _page_in(browser, proxy=road_a.proxy)
        page_a.goto(pages.url("page-a.test"), wait_until="load", timeout=30000)
        assert "HOST=page-a.test:%d" % pages.port in _text(page_a), "preparation: the first context did not load its page"
        page_a.evaluate(ASK, ["http://%s:%d/held.png" % (name, pages.port) for name in NAMES])
        arrived = doh.wait_for_queries(road_a.name, LABEL, IN_HAND, GUARD_S)
        in_hand = [(name, qtype) for _e, name, qtype, via in list(doh.query_events) if via == road_a.name and _under(name)]
        assert arrived, ("preparation: the DoH had %d of the %d queries for names under %s that the page of the first context was to put in its hand within the guard: %s"
                         % (len(in_hand), IN_HAND, LABEL, in_hand))
        assert doh.alpn_of(road_a.name) == {"h2"}, ("preparation: the DoH connections of the road of the first context are not all h2 (%s), and only the h2 hold records what the client gave up"
                                                    % doh.alpn_of(road_a.name))

        context_a.close()                                             # (1) the close command is answered: the call returns
        answered = ds.lab_event()                                     # the event after which nothing of the context may happen

        context_b, page_b = _page_in(browser, proxy=road_b.proxy)     # (4) a new context loads its page: the point of sync, behind the closings of the first on the socket thread
        page_b.goto(pages.url("page-b.test"), wait_until="load", timeout=30000)
        text_b = _text(page_b)
        closed = doh.wait_until_closed(road_a.name, GUARD_S)         # (2) the last DoH connection of the first road is closed
        context_b.close()

    problems = []
    if "HOST=page-b.test:%d" % pages.port not in text_b:
        problems.append("the second context did not load its page: %r" % text_b)
    still_open = doh.open_connections(road_a.name)
    if not closed or still_open:
        problems.append("%d DoH connection(s) of the road of the closed context were still open at the DoH within the guard of %d s after the page of the second context loaded: %s"
                        % (len(still_open), GUARD_S, still_open))
    asked = Counter((name, qtype) for _e, name, qtype, via in list(doh.query_events) if via == road_a.name and _under(name))
    given_up = Counter((a.name, a.qtype) for a in list(doh.cancelled) if a.via == road_a.name and _under(a.name))
    never_given_up = asked - given_up
    if never_given_up:
        problems.append("%d held quer(ies) of the closed context were never given up by the client (asked, not in `cancelled`): %s" % (sum(never_given_up.values()), sorted(never_given_up.elements())))
    by_the_server = [(a.name, a.qtype) for a in list(doh.server_closed) if a.via == road_a.name]
    if by_the_server:
        problems.append("held quer(ies) of the closed context ended by the SERVER (`server_closed`), not given up by the client: %s" % by_the_server)
    late_queries = [(e, name, qtype) for e, name, qtype, via in list(doh.query_events) if via == road_a.name and e > answered]
    if late_queries:
        problems.append("%d quer(ies) arrived by the road of the closed context after the answer to the close (event %d), as (event, name, type): %s" % (len(late_queries), answered, late_queries))
    late_connects = [(e, host, port) for e, host, port in list(road_a.connect_events) if e > answered]
    if late_connects:
        problems.append("%d CONNECT(s) reached the gateway of the closed context after the answer to the close (event %d), as (event, host, port): %s" % (len(late_connects), answered, late_connects))
    assert not problems, ("closing the context did not end what it had in flight (answer to the close at event %d; the DoH had %d quer(ies) of its road in hand, %d CONNECT(s) at its gateway, %d connection(s) of its road served):\n  %s"
                          % (answered, sum(asked.values()), len(road_a.connect_events), len([1 for via, _p in doh.connections if via == road_a.name]), "\n  ".join(problems)))
