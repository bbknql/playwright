"""The double of the class ``fails-sometimes-inside-session``: a SOCKS5 proxy that, inside one session, answers the CONNECT of ONE request in each run of six with reply 4 (host unreachable) at once, and serves every other CONNECT.

What the class is (``classes/fails-sometimes-inside-session.json`` of the catalogue): inside one sticky session (one exit) the real entry answers a request with a host-unreachable reply now and then; on the SOCKS5 ingress of P5
(``seen[]`` ``p5-socks5-a`` and ``p5-socks5-b``) one request of six failed with ``REP=4 host unreachable`` (``response.failures[].reply``), at the fifth position on one entry and at the sixth on the other
(``double.parameters.position_in_run`` [5, 5, 6]). The catalogue measured nothing else: the request is ``a new connection and one HTTPS request to an address-echo service, 6 times`` (``request.command``), the failure came with no
wait that was measured (``response.failures[]`` has no ``after_ms``), and what a browser does behind such an entry is ``not measured`` (``stock``, ``product``, ``outcome``). The double reproduces what was measured and nothing more.

THE REQUEST THE RULE COUNTS. The request of the catalogue is a request to an address-echo service, so the rule counts the CONNECTs to the echo hosts of the core: the names the core asks to learn the exit (``invisible_core._geo._NAME_ECHOES``,
every question and every name, read from the installed core the first time a CONNECT is decided, as ``_proxy_class_reply4_late`` does), by name, at any port (the core asks each echo at 443 and its twin at 80). The road takes names only, so
a CONNECT to an address never reaches the decision (the plain proxy refuses it before: ``Proxy._literal_refused``) and the core's probes by address are not counted. What the core sends in one run (``_geo._probe_the_road``): at its birth
every probe of the road once, side by side, each on its own connection, 5 echo names at 443 and their 5 twins at 80, so 10 CONNECTs to echo names; the wrapper's check of the exit at the first page asks the 5 names of the form the road accepts, with no twin
(``known_forms``, ``_geo._form_to_ask``), when 120 s have passed since the last check. The page and the browser's own services are not echoes and are never counted: retail loads through the double and the page is never the CONNECT that fails.

THE RULE. Fixed and declared, never random (how it stands for the "sometimes" of the real proxy is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place): the proxy counts the CONNECTs to echo names it decides, from 1; the
``FAILS_AT_POSITION``-th (5th) and every ``REQUESTS_PER_RUN``-th after it (11th, 17th, ...) is answered with reply ``REPLY_CODE`` (4) at once and not dialled; every other one is served. The count is put back to zero by ``reset_state``
(called at the birth of every browser run), so each run meets the same rule.

WHY THE OUTCOME DOES NOT DEPEND ON WHICH ECHO IS THE FIFTH. The probes of a measurement run side by side, so which echo reaches the proxy fifth is not fixed. The measurement does not depend on it (``_geo.judge_probes``: "the same answers
give the same record whatever the order they came in"): a family is absent only when EVERY probe of it failed and there are three IPv4 names and three twins (the IPv6 names cannot be dialled on an exit with IPv4 only whatever the rule says), the
value of a family is the first answer in the order of the list among those that answered (the lab's echoes all report the one exit), and ``Exit.v4_failed``, the only field that tells which echo failed, is ``compare=False`` and
is read only for the message of a measurement that saw nothing. So the exit the core declares is the same for any echo that gets the reply 4, and the cell judges the outcome against retail through the same double.

THE WAIT. None: as we read the catalogue entry (``classes/fails-sometimes-inside-session.json``, ``response.failures[]`` has no ``after_ms``), the catalogue reports no delay for the failure, so the double answers at 0 ms: ``REPLY_AFTER_MS`` is 0 (the reply is written at once); nothing here sleeps or reads a clock.

NOT COVERED. As we read the catalogue entry, two variants it records are not reproduced by this double: the failure at position 6 (``double.parameters.position_in_run`` is [5, 5, 6] and the double fixes the position at 5, the median), and the HTTP 522 form of the failure, which we read in the same catalogue entry and which this double does not answer (it answers only the SOCKS5 reply 4 of ``response.failures[].reply``).

THE ROAD (``road``), from the catalogue: ``socks5`` (``seen[].ingress``), names only (``p5-socks5-a`` and ``p5-socks5-b`` are seen entries of ``refuses-connect-to-address-accepts-name``: "CONNECT to an address refused, same hosts by name accepted"),
exit with IPv4 only (both are seen entries of ``exit-without-ipv6-family``: "IPv6-only name fails (6 of 6)"), no UDP (``p5-socks5-a`` is a seen entry of ``refuses-udp-associate``: "UDP ASSOCIATE refused"; the road has ``udp`` ``none`` as ``_dualstack_matrix.NAMES_ONLY_SOCKS5_ROAD`` does).

THE LEGS. The product asks the echoes; retail never does (``LEGS_WITHOUT_THE_REQUEST``), so the rule fires on the leg of ours only, and ``rule_fired`` says whether it did.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

#: The id of the class this module is the double of, and the id of its cell.
KLASS = "fails-sometimes-inside-session"
CELL_ID = "fails-sometimes-socks5-names-only"
WORKLOAD = "dual-only"

#: The SOCKS5 reply of the failure: 4, host unreachable.      # classes/fails-sometimes-inside-session.json, double.parameters.reply (response.failures[].reply: "REP=4 host unreachable")
REPLY_CODE = 4
#: The wait before the reply: none, the catalogue measured no wait for the failure.      # classes/fails-sometimes-inside-session.json, response.failures[] (no after_ms)
REPLY_AFTER_MS = 0
#: The position in the run of the request that fails.      # classes/fails-sometimes-inside-session.json, double.parameters.position_in_run ([5, 5, 6]: the median)
FAILS_AT_POSITION = 5
#: The requests of a run, after which the failure comes again at the same position.      # classes/fails-sometimes-inside-session.json, double.parameters.requests_per_sticky_run ([6])
REQUESTS_PER_RUN = 6

#: The legs of a cell on which the request the rule counts is never made, and why (why the rule does not fire there).
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {
    CELL_ID: {"retail": "Firefox retail never asks an address-echo service: the exit is measured by the core of the product (invisible_core._geo._probe_the_road, the names of _NAME_ECHOES), which retail does not run, "
                        "so the CONNECTs retail sends through the double are the page's and Firefox's own services', none of them an echo, and the rule counts echoes only"},
}


@functools.lru_cache(maxsize=1)
def echo_names() -> Tuple[str, ...]:
    """The names of every echo the core asks by name to learn the exit, read from the table of the installed core (``invisible_core._geo._NAME_ECHOES``, every question and every name) the first time a CONNECT is decided. It
    reads the core as the lab does and takes no more of the lab (``_dualstack_services`` is a heavy import for the process of the doubles). A core with no such table, or with no name in it, is an error that says so: the double never
    falls back to a name typed here."""
    import invisible_core._geo as geo
    echoes = getattr(geo, "_NAME_ECHOES", None)
    if not isinstance(echoes, dict):
        raise ValueError("the installed core has no _NAME_ECHOES (invisible_core._geo): the double of %s cannot tell which names are echoes" % KLASS)
    names = tuple(dict.fromkeys((urlsplit(url).hostname or "").lower() for urls in echoes.values() for url in urls))
    if not names or "" in names:
        raise ValueError("_NAME_ECHOES of the installed core has no readable name: the double of %s has no echo to count" % KLASS)
    return names


def is_echo(host: str) -> bool:
    """Whether ``host`` (as the client wrote it in the CONNECT or as the record shows it) is the name of an echo of the core."""
    return host.strip().lower().rstrip(".") in echo_names()


def fails_at(count: int) -> bool:
    """Whether the ``count``-th CONNECT to an echo name of a run (1 for the first) is the one that fails: the ``FAILS_AT_POSITION``-th and every ``REQUESTS_PER_RUN``-th after it."""
    return count >= FAILS_AT_POSITION and (count - FAILS_AT_POSITION) % REQUESTS_PER_RUN == 0


class FailsSometimesProxy(proxies.Proxy):
    """A SOCKS5 proxy that answers reply ``REPLY_CODE`` to the ``FAILS_AT_POSITION``-th CONNECT to an echo name of a run and to every ``REQUESTS_PER_RUN``-th after it, and serves every other CONNECT as the plain proxy does."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if self.config.kind != proxies.SOCKS5:
            raise ValueError("the double of %s is a SOCKS5 proxy (the reply 4 of the catalogue is a SOCKS5 reply), got a proxy of type %s" % (KLASS, self.config.kind))
        #: The CONNECTs to an echo name decided on this proxy in this run, under ``self._lock`` (which the plain proxy does not hold while it calls ``decide_connect``).
        self._echo_connects = 0

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if family is None and is_echo(host):
            with self._lock:
                self._echo_connects += 1
                count = self._echo_connects
            if fails_at(count):
                return proxies.reply_after(REPLY_CODE, REPLY_AFTER_MS)
        return super().decide_connect(host, port, family, order)

    def reset_state(self) -> None:
        """The count of the CONNECTs to echo names goes back to what a new instance has: in the run that follows, the fifth is the one that fails again (the lab calls this at the birth of every browser run)."""
        with self._lock:
            self._echo_connects = 0


PROXY = FailsSometimesProxy


def rule_fired(cell: Any, leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:
    """Whether the rule of the double fired on the leg ``leg`` (``ours`` or ``retail``) of ``cell``, read from ``records``, the records of the double of that leg on the road of the cell: ``None`` when it did (a
    ``scripted_reply`` with code ``REPLY_CODE`` to an echo name), else the text that says what the records had. It says the same on both legs: the leg of retail is declared without the request (``LEGS_WITHOUT_THE_REQUEST``) because its records have no echo to count, and the text is then the expected answer."""
    if cell.id != CELL_ID:
        raise ValueError("the cell %s is not the cell of the double of %s (%s)" % (cell.id, KLASS, CELL_ID))
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    echoes = [r for r in records if r.get("command") == "CONNECT" and isinstance(r.get("target"), str) and is_echo(r["target"])]
    if any(r.get("outcome") == proxies.SCRIPTED_REPLY and r.get("code") == REPLY_CODE for r in echoes):
        return None
    return ("the double of %s answered no CONNECT to an echo name of the core with reply %d in the %s leg: it has %d records of CONNECTs to an echo name (outcomes %s), and the rule fails the %dth and every %dth after it"
            % (KLASS, REPLY_CODE, leg, len(echoes), sorted({str(r.get("outcome")) for r in echoes}) or "none", FAILS_AT_POSITION, REQUESTS_PER_RUN))


def road():
    """The road of the class: SOCKS5 with an exit that has IPv4 only, no UDP, taking names only. Call it inside ``cells()`` or a test."""
    import _dualstack_matrix as m
    return m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, names_only=True, klass=KLASS)


def cells() -> List[Any]:
    """One cell: ours and retail load the dual name behind the double, on the road above; the outcome is judged against retail through the same double, and the exit of ours is read through the proxy (``exit-asked``)."""
    import _proxy_classes
    return [_proxy_classes.class_cell(CELL_ID, road(), WORKLOAD)]
