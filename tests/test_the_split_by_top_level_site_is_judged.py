"""The judgement of the e2e of ``test_connections_are_split_by_top_level_site_behind_a_proxy_e2e.py`` is the one written there (no browser, no lab).

``_why(kind, round_)`` says why a round is red, from what the page read: on which connection of the site each fetch came and the ``connect`` of the second. It is the same for every kind (retail connected directly,
HTTP, HTTPS and SOCKS5 proxy): the second fetch must come on a connection of its own and read ``connect >= CONNECT_HOLD_MS - 1``, the TLS handshake of the site that the h2 site holds. A judge that accepted a connect
without the handshake for one kind, or that took the first site's connection for a connection of its own, would turn that e2e red or green for no reason.

The expectation of every kind is what retail reads. Source: the gate-only run 50523986181 on the 77 build, where ours read ``connect`` 203 to 210 ms behind an HTTP and an HTTPS proxy and retail connected directly
202 to 204 ms, with CONNECT_HOLD_MS = 200.
"""
from __future__ import annotations

from typing import Any, Dict

import pytest

import test_connections_are_split_by_top_level_site_behind_a_proxy_e2e as e2e

pytestmark = pytest.mark.unit

HOLD = e2e.CONNECT_HOLD_MS


def a_round(connect: float, own_connection: bool = True) -> Dict[str, Any]:
    """A round as the page read it: the first fetch on connection 1, the second on connection 2 (its own) or on connection 1 (the first site's), with the given ``connect``."""
    first = {"path": "/x?1", "conn": 1, "connect": HOLD + 5.0, "dns": 1.0, "gap": 0.0}
    second = {"path": "/x?2", "conn": 2 if own_connection else 1, "connect": connect, "dns": 0.0, "gap": 0.0}
    return {"fetches": [first, second], "problems": []}


@pytest.mark.parametrize("kind", ["http", "https", "socks5"])
@pytest.mark.parametrize("connect", [HOLD, HOLD + 10])
def test_a_connect_with_the_handshake_on_its_own_connection_is_ok(kind, connect):
    assert e2e._why(kind, a_round(connect)) == []


@pytest.mark.parametrize("kind", ["http", "https"])
@pytest.mark.parametrize("connect", [0, 1, 5, 23])
def test_behind_an_http_or_an_https_proxy_a_connect_without_the_handshake_is_red(kind, connect):
    why = e2e._why(kind, a_round(connect))
    assert len(why) == 1 and "connect %.1f ms < %d ms" % (connect, HOLD - 1) in why[0], why


@pytest.mark.parametrize("kind", ["http", "https", "socks5"])
def test_the_bound_is_the_hold_minus_one(kind):
    assert e2e._why(kind, a_round(HOLD - 1)) == []
    assert e2e._why(kind, a_round(HOLD - 2)) != []


@pytest.mark.parametrize("kind", ["http", "https", "socks5"])
@pytest.mark.parametrize("connect", [0, HOLD])
def test_on_the_first_sites_connection_a_round_is_red_whatever_the_connect(kind, connect):
    why = e2e._why(kind, a_round(connect, own_connection=False))
    assert any("no connection of its own" in line for line in why), why


@pytest.mark.parametrize("kind", ["http", "https", "socks5"])
def test_on_the_first_sites_connection_with_the_right_connect_a_round_is_red_for_that_reason_alone(kind):
    why = e2e._why(kind, a_round(HOLD, own_connection=False))
    assert len(why) == 1 and "no connection of its own" in why[0], why


def test_behind_a_socks5_proxy_a_connect_of_5_is_red():
    why = e2e._why("socks5", a_round(5))
    assert len(why) == 1 and "connect 5.0 ms < %d ms" % (HOLD - 1) in why[0], why


def test_behind_a_socks5_proxy_a_connect_of_the_hold_is_ok():
    assert e2e._why("socks5", a_round(HOLD)) == []
    assert e2e._why("socks5", a_round(HOLD - 1)) == []


def test_on_retail_a_connect_of_5_breaks_the_control():
    why = e2e._why("retail", a_round(5))
    assert len(why) == 1 and "connect 5.0 ms < %d ms" % (HOLD - 1) in why[0], why


def test_on_retail_a_connect_of_the_hold_is_ok():
    assert e2e._why("retail", a_round(HOLD)) == []


def test_the_report_says_whether_the_connection_was_open_before_the_fetch_and_the_verdict_is_the_same():
    """Each fetch of the report carries what the lab saw of its connection (accepted against the request, the streams before it, the CONNECTs of the proxies to the site), and a round without those fields is reported as before."""
    round_ = a_round(0.0)
    plain = e2e._round_line("http", 1, round_)
    assert "accepted" not in plain and plain.endswith("RED: the second fetch reads connect 0.0 ms < %d ms" % (HOLD - 1)), plain
    first, second = round_["fetches"]
    first.update(accepted_ms=-3.0, earlier_streams=[], proxy=[{"ms": -4.5, "command": "CONNECT", "target": "n1.test", "outcome": "ok"}])
    second.update(accepted_ms=-213.4, earlier_streams=["n1.test /x?1"], proxy=[{"ms": -214.0, "command": "CONNECT", "target": "n1.test", "outcome": "ok"}, {"ms": 2.0, "command": "CONNECT", "target": "n1.test", "outcome": "ok"}])
    line = e2e._round_line("http", 1, round_)
    assert "[accepted -3.0 ms vs the request; earlier streams on it: none; proxy CONNECTs to the site: -4.5 ms n1.test ok]" in line, line
    assert "[accepted -213.4 ms vs the request; earlier streams on it: n1.test /x?1; proxy CONNECTs to the site: -214.0 ms n1.test ok, +2.0 ms n1.test ok]" in line, line
    assert line.endswith("RED: the second fetch reads connect 0.0 ms < %d ms" % (HOLD - 1)), "the verdict is the one of the line without the fields: " + line
    second.update(accepted_ms=None, earlier_streams=[], proxy=[])
    assert "[accepted - ms vs the request; earlier streams on it: none; proxy CONNECTs to the site: none]" in e2e._round_line("http", 1, round_)
