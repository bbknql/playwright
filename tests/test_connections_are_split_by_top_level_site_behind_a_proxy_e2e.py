"""E2E: a browser behind an HTTP, an HTTPS and a SOCKS5 proxy keeps a connection of its own for each top-level site, as retail connected directly does.

What a page reads. Retail Firefox 159 partitions its network state by top-level site (``privacy.partition.network_state``, true by default): a fetch to the same third-party name from the page of a second
top-level site does not find the connection the first site's fetch opened, it opens a new one, and its Resource Timing says so (``connectEnd - connectStart`` is the time of that connection). Behind a proxy
Firefox keeps the partition key out of the connection unless ``privacy.partition.network_state.connection_with_proxy`` is true (``StaticPrefList.yaml``, default false): ``nsHttpChannel::BeginConnect``
and ``nsHttpChannel::ProcessAltService`` (``netwerk/protocol/http/nsHttpChannel.cpp``) take the origin attributes of the regular principal, without the partition key, for a channel that goes through a
proxy when that pref is false. A core that does not declare the pref true gives a page the difference: the second fetch reuses the connection of the first (one connection at the site, ``connect`` 0 on the
second fetch), where a user of retail has two connections and reads a connect time on the second. This is a difference a site can read, and it is the one this test measures: RED on a core that does not declare
``connection_with_proxy``, green on one that does.

The stimulus. The h2 site of the lab holds the TLS handshake of every new connection by ``CONNECT_HOLD_MS`` = 200 ms (``H2SiteServer.hold_handshakes``, a slow server on purpose, the one sleep of the lab for it, off
except while an arm runs): a fetch whose page reads the TLS handshake of the site in its ``connect`` reads ``connect >= CONNECT_HOLD_MS - 1`` (the browser clamps these timings to one millisecond) on a machine of any speed,
and a fetch that goes on a connection already open reads 0. The test waits for nothing else than the end of a fetch, with a deadline.

One round, in one browser and one tab: a new third-party name on the h2 site (one certificate per name, so nothing of an earlier name can be coalesced onto it); the page of the first top-level site
(``Lab.new_top_level_url``: ``t<hex>.test``, outside the zone, a site of its own by the public suffix list), a fetch of ``<name>?1`` from it; the page of the second top-level site, a fetch of ``<name>?2``
from it. The page reads the Resource Timing of each fetch, and the h2 site says on which connection of its own (``conn``) each path came. Two top-level names per browser, made once per arm, and a new
third-party name per round. Every round is judged alone; ``ROUNDS`` of them.

The arms, one lab, loopback only (the lab proxies refuse every address outside it, the names resolve at the FakeDoh and nowhere else, the machine's network and hosts file are not touched):

* retail Firefox 159 connected directly, DNS over HTTPS (TRR mode 3) to the FakeDoh: the control;
* ours behind the lab HTTP proxy, the lab HTTPS proxy and the lab SOCKS5 proxy, each launched as the product launches it: the proxy goes to the core, the DoH provider and its bootstrap address are the
  FakeDoh's. There is no engine gate: the difference comes from the pref the core declares, not from the engine.

What the page reads in ``connect`` (measured with the site holding the handshake 40 ms, second fetch of a round): behind an HTTP proxy 0 to 1 ms, behind an HTTPS proxy 4 to 23 ms, behind a SOCKS5 proxy at least 39 ms,
retail connected directly 42 to 47 ms. Behind an HTTP or an HTTPS proxy the ``connect`` a page reads does not contain the TLS handshake of the site. The lines of the Firefox source that make it so, in
``netwerk/protocol/http/nsHttpTransaction.cpp`` ``OnTransportStatus``: the times are written only while ``requestStart`` is null (:691); ``connectStart`` at ``NS_NET_STATUS_CONNECTING_TO`` (:696-701); ``connectEnd`` at
``NS_NET_STATUS_CONNECTED_TO`` (:707) and then at ``NS_NET_STATUS_TLS_HANDSHAKE_ENDED`` (:718); ``requestStart`` at the first ``NS_NET_STATUS_SENDING_TO`` (:728). In a tunnel the first write of the connection is the
CONNECT request (``nsHttpConnection.cpp`` :1799 ``SendConnectRequest``, :2737, :1736 ``mSocketOut->Write``), a write that moved bytes sends ``NS_NET_STATUS_SENDING_TO`` (``netwerk/base/nsSocketTransport2.cpp`` :629-632), and the
connection passes it to its transaction (``nsHttpConnection.cpp`` :2354-2357): so ``requestStart`` is set before the TLS handshake with the site, and the page reads the time of the connection to the proxy (TCP for the HTTP
proxy, TCP and TLS with the proxy for the HTTPS one). Behind the SOCKS5 proxy the ``connect`` measured contains the handshake, as retail's does.

Known difference, closes in 75: the connect phase behind an HTTP or an HTTPS proxy does not contain the TLS handshake of the site.
stock-test: tests/test_connections_are_split_by_top_level_site_behind_a_proxy_e2e.py::test_connections_are_split_by_top_level_site_behind_a_proxy
This test is that comparison: behind an HTTP or an HTTPS proxy the second fetch must read ``connect < CONNECT_HOLD_MS - 1``, and the round is RED when it reads more (the handshake is in the connect phase, the
difference is closed and its declaration is taken out of this test).

The control. In every retail round the two fetches must have come on two DIFFERENT connections at the site, and the second must read ``connect >= CONNECT_HOLD_MS - 1``; a retail round in which the lab saw
something else (a fetch failed, or the site did not record exactly one stream per path) is also a broken control: ``BrokenControl``, with every retail round in the message, and nothing is said about ours.

The verdict. Round by round, on ours, for every kind of proxy: the second fetch came on a connection of its own at the site (a number different from the first fetch's). Then the ``connect`` of the second fetch:
behind a SOCKS5 proxy it reads ``>= CONNECT_HOLD_MS - 1``, as retail's; behind an HTTP or an HTTPS proxy it reads ``< CONNECT_HOLD_MS - 1`` (the sentence above). A round of ours in which the lab saw something
else is a failure of the lab (``LAB FAILURE``), never a finding. Each finding prints ours next to retail's round of the same number: the connect time of the second fetch and the connection each fetch came on.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pytest

from invisible_core import SessionGeo, decide_session_locale
from _stock_twin import BrokenControl
from invisible_playwright import InvisiblePlaywright

import _dualstack_cells as cells
import _lab_egress
import _retail_reference as retail
from _proxy_lab import KINDS, Lab, handshakes_held, ours_tab, retail_tab, top_level_round

pytestmark = [pytest.mark.e2e, pytest.mark.wall_clock]

#: How long the h2 site holds the TLS handshake of every new connection, a stimulus the lab makes (``hold_handshakes``): a fetch whose connect phase contains that handshake reads at least this connect time, on a connection open none.
CONNECT_HOLD_MS = 200
#: Rounds in one browser (a new third-party name each): every one is judged alone.
ROUNDS = 3
#: The kinds of proxy behind which a page reads a ``connect`` without the TLS handshake of the site (the module docstring says why).
HANDSHAKE_NOT_IN_CONNECT = ("http", "https")
GEO = SessionGeo("America/New_York", _lab_egress.an_exit(), latitude=40.7128, longitude=-74.0060, locale=decide_session_locale("en-US"))


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    import h2  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

    made = Lab(tmp_path_factory.mktemp("top-level-sites"))
    yield made
    made.close()


@pytest.fixture(scope="module")
def trust_model(lab, tmp_path_factory):
    """The files of a profile that trusts the CA of the lab, written by the retail browser (``trust_roots``) and copied into the profile of every launch of ours."""
    return cells.prepare_trust_model(retail.retail_executable(), str(lab.ca.ca_pem), tmp_path_factory.mktemp("top-level-sites-trust"))


@pytest.fixture(autouse=True)
def _hermetic_session(monkeypatch):
    """No egress lookup on the internet and no egress drift check through the proxy: this test is about the browser's connections, so the exit is declared."""
    monkeypatch.setattr("invisible_playwright.launcher.prepare_session_geo", lambda tz, proxy, locale, **_kw: GEO)
    monkeypatch.setattr(InvisiblePlaywright, "_assert_uscita_invariata", lambda self: None)
    monkeypatch.setattr("invisible_core._geo._http_get", _lab_egress.echoes_of(GEO.exit.v4))


# ------------------------------------------------------------------------------------------------------- what an arm reads
def _rounds(lab: Lab, evaluate: Any, pause: Any, goto: Any) -> List[Dict[str, Any]]:
    """``ROUNDS`` rounds in the one browser, with the two top-level names of the arm made once and the handshakes of the h2 site held while they run."""
    tops: Tuple[str, str] = (lab.new_top_level_url(), lab.new_top_level_url())
    with handshakes_held(lab, CONNECT_HOLD_MS / 1000):
        return [dict(top_level_round(lab, evaluate, pause, goto, tops), tops=tops) for _ in range(ROUNDS)]


def _second_is_on_its_own_connection(round_: Dict[str, Any]) -> bool:
    first, second = round_["fetches"]
    return second["conn"] != first["conn"]


def _why(kind: str, round_: Dict[str, Any]) -> List[str]:
    """Why a round is red, for ``kind`` ``retail``, ``http``, ``https`` or ``socks5`` (a round with lab problems is judged before this is called): the second fetch reuses the connection of the first, or its ``connect`` is not the
    one the kind reads: at least ``CONNECT_HOLD_MS - 1`` for retail and for SOCKS5, less than that behind an HTTP or an HTTPS proxy, where the connect phase does not contain the TLS handshake of the site."""
    second = round_["fetches"][1]
    why = []
    if not _second_is_on_its_own_connection(round_):
        why.append("the second fetch came on connection %s, the one the first fetch opened: no connection of its own for the second top-level site" % second["conn"])
    connect, bound = second["connect"], CONNECT_HOLD_MS - 1
    if kind in HANDSHAKE_NOT_IN_CONNECT:
        if connect >= bound:
            why.append("the second fetch reads connect %.1f ms >= %d ms: the connect phase behind the %s proxy contains the TLS handshake of the site now, so the difference of this test is closed and its declaration must be taken out "
                       "of this test" % (connect, bound, kind))
    elif connect < bound:
        why.append("the second fetch reads connect %.1f ms < %d ms" % (connect, bound))
    return why


def _fetch_text(fetch: Dict[str, Any]) -> str:
    if "error" in fetch:
        return "%s failed: %s" % (fetch["path"], fetch["error"])
    return "%s on connection %s: connect %.1f ms (dns %.1f, gap %.1f)" % (fetch["path"], fetch["conn"], fetch["connect"], fetch["dns"], fetch["gap"])


def _round_line(name: str, number: int, round_: Dict[str, Any], against: Optional[Dict[str, Any]] = None) -> str:
    line = "%-7s round %d: %s; %s" % (name, number + 1, _fetch_text(round_["fetches"][0]), _fetch_text(round_["fetches"][1]))
    if round_["problems"]:
        return line + "  -> LAB: " + "; ".join(round_["problems"])
    why = _why(name, round_)
    line += "  -> %s" % ("ok" if not why else "RED: " + " and ".join(why))
    if against is not None and not against["problems"]:
        theirs = against["fetches"]
        line += "  | retail round %d: second fetch connect %.1f ms, connections %s and %s" % (number + 1, theirs[1]["connect"], theirs[0]["conn"], theirs[1]["conn"])
    return line


def _report(name: str, rounds: List[Dict[str, Any]], retail_rounds: Optional[List[Dict[str, Any]]] = None) -> str:
    return "\n  " + "\n  ".join(_round_line(name, n, r, retail_rounds[n] if retail_rounds is not None else None) for n, r in enumerate(rounds))


@pytest.fixture(scope="module")
def retail_rounds(lab):
    """Retail Firefox 159, directly connected, resolving by DoH to the FakeDoh: ``ROUNDS`` rounds, read once per module."""
    with retail_tab(lab) as (evaluate, pause, goto):
        return _rounds(lab, evaluate, pause, goto)


# ============================================================================================================ tests
@pytest.mark.parametrize("kind", KINDS)
def test_connections_are_split_by_top_level_site_behind_a_proxy(kind, lab, retail_rounds, trust_model, tmp_path):
    """Behind a ``kind`` proxy, the fetch of a third-party name from the page of a second top-level site comes on a connection of its own, and its connect time is the one the kind reads (``_why``).

    The control first (``BrokenControl`` otherwise): in every retail round the two fetches came on two different connections at the site and the second reads ``connect >= CONNECT_HOLD_MS - 1``, and the
    lab saw what it needs (every fetch ended, one stream per path). Then ours, round by round: on a connection of its own for every kind, and ``connect >= CONNECT_HOLD_MS - 1`` behind a SOCKS5 proxy, ``connect <
    CONNECT_HOLD_MS - 1`` behind an HTTP or an HTTPS proxy (the module docstring says why); a round in which the lab did not see what it needs is a failure of the lab, not a finding. On a core that does not declare
    ``privacy.partition.network_state.connection_with_proxy`` the second fetch reuses the first one's connection (``connect`` 0)."""
    broken = []
    for number, round_ in enumerate(retail_rounds):
        if round_["problems"]:
            broken.append("round %d: the lab did not see what it needs: %s" % (number + 1, "; ".join(round_["problems"])))
        elif _why("retail", round_):
            broken.append("round %d: %s" % (number + 1, " and ".join(_why("retail", round_))))
    if broken:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159, connected directly, does not open a connection of its own for the second top-level site and read its connect time (the h2 site holds "
                            "the TLS handshake of every new connection %d ms), or the lab did not see what it needs: %s%s" % (CONNECT_HOLD_MS, " | ".join(broken), _report("retail", retail_rounds)))
    with ours_tab(lab, kind, trust_model, tmp_path) as (evaluate, pause, goto, _proxy):
        ours = _rounds(lab, evaluate, pause, goto)
    report = _report("retail", retail_rounds) + _report(kind, ours, retail_rounds)
    print("connections per top-level site, every round of both arms (each judged alone):%s" % report)
    lab_failures = ["round %d: %s" % (number + 1, "; ".join(r["problems"])) for number, r in enumerate(ours) if r["problems"]]
    if lab_failures:
        pytest.fail("LAB FAILURE, no finding about ours: a round behind the %s proxy lacks what the lab needs (%s):%s" % (kind, " | ".join(lab_failures), report), pytrace=False)
    red = [n + 1 for n, r in enumerate(ours) if _why(kind, r)]
    expected = ("connect < %d ms (the connect phase behind this proxy does not contain the TLS handshake of the site; at %d ms or more the difference is closed and its declaration must be taken out of this test)"
                % (CONNECT_HOLD_MS - 1, CONNECT_HOLD_MS - 1) if kind in HANDSHAKE_NOT_IN_CONNECT else "connect >= %d ms" % (CONNECT_HOLD_MS - 1))
    assert not red, ("behind the %s proxy %d of %d rounds are red (rounds %s; retail opens a connection per top-level site, and the h2 site holds the handshake of every new connection %d ms, so the second fetch "
                     "must come on a connection of its own and read %s):%s" % (kind, len(red), len(ours), red, CONNECT_HOLD_MS, expected, report))
