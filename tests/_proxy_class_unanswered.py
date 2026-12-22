"""The double of the class ``socks-reply-unanswered-within-three-seconds``: a SOCKS5 proxy that, on SOME attempts, takes what the client sent and never answers it, and keeps the connection open until the client closes.

The catalogue entry is ``classes/socks-reply-unanswered-within-three-seconds.json``. It says (``response.kind``: "holds") that the entry gives no answer to the CONNECT and that the client ends the wait (``response.holds.closed_by``);
that it happens for names and for addresses, v4 and v6 (``double.parameters.forms``, ``seen[].by_form``: ``name-v6``, ``address-v6``, and on one entry ``name-v4`` and ``address-v4``); and that it happens on some attempts
(``double.parameters.which_attempts``, ``seen[].times`` of ``seen[].of``). The entry also says what the double of the core covers today and what it lacks (``double.today.missing``): the address forms and the negotiation before the
CONNECT. This double has the three forms: the greeting (the phase before the CONNECT), the CONNECT by name and the CONNECT by address.

THE WAIT. The double answers nothing and waits until the client closes. The 3062-3172 ms of ``response.holds.after_ms`` are the timeout of the client of the core (``source.parameters_product.socks_timeout_s_of_the_core``), not a
datum of the double: no constant of this module is a time, and nothing here sleeps or reads a clock.

THE RULE. Fixed and declared, never random (how it stands for the "sometimes" of the real proxy is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place). Two points of ``Proxy`` carry it, each with a count of its own on the proxy:

* ``decide_connect``: the FIRST CONNECT to each PORT of the session is held (``proxies.hold_until_closed()``), in whatever form it comes (a name, an IPv4 literal, an IPv6 literal); every other CONNECT to that port is served
  (``proxies.SERVE_NOW``).
* ``socks5_negotiate``: the greeting of the connection number ``GREETING_HELD_ORDER`` of the proxy is read and never answered; every other greeting is the plain proxy's.

A client that tries again after the timeout sees, for a port: the CONNECT unanswered, then (if the second connection is the one the greeting rule holds) the greeting unanswered, then everything served.

THE SOURCE, in the words of the catalogue (``classes/socks-reply-unanswered-within-three-seconds.json``). ``description``: "Takes a SOCKS5 CONNECT and gives no answer within the client's timeout (about three seconds), on some attempts,
for names and for addresses; in some runs on every attempt of the run". ``double.parameters.which_attempts``: "some; every attempt of a run in: b5cb55d p1-socks5-b: 1". ``double.parameters.forms``: "names and addresses, v4 and v6".
``request.command``: "SOCKS5 CONNECT (any form: IPv4 address, IPv6 address, name) on 443 and 80, after the greeting". The catalogue says "some attempts" and ties no held attempt to its destination.

WHY NOT PER DESTINATION. On the road by addresses our browser sends Mozilla's backup (after 250 ms, with IPv6 off: ``netwerk/protocol/http/DnsAndConnectSocket.cpp:230-231``, the pref ``network.http.fast-fallback-to-IPv4``) to the IPv4
literal of the same port; for a memory per destination that literal is a new destination and is held as well. The road by addresses was held twice where the road by names (retail repeats the same name) is held once; the catalogue does not
say so. Measured: dispatch 50525539956 (core df4818cf), artifact ``dualstack-linux-1``, part-1, ``proxies-px-log``: ours CONNECT ``[2001:db8:651::65]:43315`` held (seq 63), the backup ``198.51.100.65:43315`` held (seq 77), no third
attempt in 60 s; retail ``dual.test`` held (seq 24), the backup ``dual.test`` served (seq 30).

WHY NOT "THE FIRST N OF THE SESSION". In the same run the first CONNECTs are the probes of the launch of the core (ours: the page is the CONNECT of order 56, seq 63) and the services of Firefox (retail: the page is the CONNECT of order 24, seq 24): the page would never be
held, and a browser that does not try again would stay green.

WHY PER PORT. In the lab the page has a port of its own (``ports.site``), while the probes of the core, the DoH and the services of the browser are at 443 and 80 (``REQUEST_PORTS``, the ports of the request of the catalogue). So the first
attempt of the page is held in both legs and its backup (the same port, any form) is served; at 443 and 80 one probe and one service are held, and the measurement of the core has other probes of every family and form at each port and its
own backup to the same address (core df4818cf, ``src/invisible_core/_geo.py``: ``_SOCKS_BACKUP_AFTER`` line 672, ``_connect_with_backup`` line 740). The rule is the same for the two legs and never random (as it stands for the "some" of the real proxy:
``ClassEntry.sometimes`` of ``_proxy_classes``).

WHAT IS A CHOICE OF THE LAB. The catalogue says which attempts in one word ("some") and names the ports 443 and 80 only. Two parts of the rule go beyond its words and are choices of the lab, made so that the cell bites: that the
memory of the double is the PORT (the catalogue ties a held attempt to nothing), and that a held CONNECT counts as the rule firing only at the port of the page (``rule_fired``), a port the catalogue never names, because the page of the
lab has a port of its own where a real page is at 443.

WHAT THE CELL SHOWED (measured: dispatch run 50529785561, core df4818cf, cell unanswered-socks5 on Linux and on Windows). Both legs launched and loaded; the rule fired in both (the CONNECT to the port of the page held). Ours, on the road by
addresses, loads in IPv4: the backup to the IPv4 literal is served. Retail loads by name and the proxy chooses the family. The outcome is the same. Against the home line (``ref_family``) the reading is ``tcp.dual ours=ok/4/h2
retail=ok/6/h2``: the difference of the road by addresses, declared in ``tests/gates/dualstack_known_differences.json`` (cell ``unanswered-socks5``) with its why, and red if it goes or shows elsewhere.

NOT COVERED. The runs in which every attempt stays unanswered (the catalogue: ``runs_with_every_attempt_timed_out``, [1] on b5cb55d p1-socks5-b, 1 of 16).
"""
from __future__ import annotations

import threading
from typing import Any, List, Optional, Set

import _dualstack_proxies as proxies

ID = "socks-reply-unanswered-within-three-seconds"

#: The greeting of this connection number of the proxy (1 for the first one it accepts) is never answered. classes/<id>.json, ``double.parameters.which_attempts`` ("some") and ``response.kind`` ("holds"): the entries held the
#: negotiation before the CONNECT too (``double.today.missing``). It is the second connection, so that the first one reaches the CONNECT and the held CONNECT and the held greeting are two different attempts.
GREETING_HELD_ORDER = 2

#: The ports of the request of the catalogue: ``request.command`` ("SOCKS5 CONNECT (any form: IPv4 address, IPv6 address, name) on 443 and 80, after the greeting"). A CONNECT held at any other port is the page of the lab, which has a port
#: of its own: it is what makes the cell bite, for ours and for retail.
REQUEST_PORTS = (443, 80)


class UnansweredProxy(proxies.Proxy):
    """A SOCKS5 proxy that answers nothing to the greeting of one connection and to the first CONNECT to each port, and serves the rest as the plain proxy does."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        #: How many greetings reached ``socks5_negotiate`` on this proxy, and the ports whose first CONNECT was held (both under ``self._lock``, which the plain proxy does not hold while it calls the two points).
        self._greetings = 0
        self._held_ports: Set[int] = set()

    def socks5_negotiate(self, conn: Any) -> bool:
        with self._lock:
            self._greetings += 1
            order = self._greetings
        if order != GREETING_HELD_ORDER:
            return super().socks5_negotiate(conn)
        _version, count = proxies.recv_opening(conn, 2, 5, "SOCKS5")
        proxies.recv_exact(conn, count)
        self._record("AUTH", proxies.HELD, order=order)
        self._hold_until_closed(conn)
        return False

    def decide_connect(self, host: str, port: int, family: Any, order: int) -> proxies.ConnectDecision:
        with self._lock:
            first = port not in self._held_ports
            self._held_ports.add(port)
        return proxies.hold_until_closed() if first else proxies.SERVE_NOW

    def reset_state(self) -> None:
        """The count of the greetings and the ports already held go back to what a new instance has: in the run that follows, the second greeting and the first CONNECT to each port are held again (the lab calls
        this at the birth of every browser run)."""
        with self._lock:
            self._greetings = 0
            self._held_ports = set()


PROXY = UnansweredProxy


def rule_fired(cell: Any, leg: str, records: List[Any]) -> Optional[str]:
    """``None`` when the rule of the class fired in this leg of the cell (``leg`` ``ours`` or ``retail``; ``records`` are the records of the double of the road of the cell in that leg, as ``Proxy._record`` wrote them):
    a CONNECT to a port outside ``REQUEST_PORTS`` was held (``outcome`` ``held``: in the lab the port of the page, the first CONNECT to it, which both legs send, by name or by address). A CONNECT held only at 443 or 80, a held
    greeting (command ``AUTH``: the rule of the second connection, which depends on how many connections the leg opened), CONNECTs all served, or no record, do not count: the text says what there was. It does not ask that the backup
    be served: a browser that does not try again is a red of the product, not an error of the lab."""
    connects = [r for r in records if r.get("command") == "CONNECT"]
    held = [r for r in connects if r.get("outcome") == proxies.HELD]
    if any(r.get("port") not in REQUEST_PORTS for r in held):
        return None
    greetings = [r for r in records if r.get("command") == "AUTH" and r.get("outcome") == proxies.HELD]
    return ("the %s leg of the cell %s sent %d CONNECTs to the double of %s: %d held, all at the ports %s of the request of the class, and %d greetings held; no CONNECT with the outcome %s to a port outside them (the port of the page)"
            % (leg, cell.id, len(connects), ID, len(held), "/".join(str(p) for p in REQUEST_PORTS), len(greetings), proxies.HELD))


def cells() -> List[Any]:
    """One cell: ours and retail load the dual name behind the double, on a SOCKS5 road whose exit has both families (the entries held the v6 forms most); the outcome is judged against retail through the same double. The
    record of the double tells the forms apart (the greeting is ``AUTH`` held; the CONNECT is held with the kind ``name``, ``lit4`` or ``lit6``)."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell("unanswered-socks5", m.road(proxies.SOCKS5, proxies.V6FIRST, proxies.UDP_BOTH, klass=ID))]
