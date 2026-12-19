"""The double of the class ``socks-reply-unanswered-within-three-seconds``: a SOCKS5 proxy that, on SOME attempts, takes what the client sent and never answers it, and keeps the connection open until the client closes.

The catalogue entry is ``classes/socks-reply-unanswered-within-three-seconds.json``. It says (``response.kind``: "holds") that the entry gives no answer to the CONNECT and that the client ends the wait (``response.holds.closed_by``);
that it happens for names and for addresses, v4 and v6 (``double.parameters.forms``, ``seen[].by_form``: ``name-v6``, ``address-v6``, and on one entry ``name-v4`` and ``address-v4``); and that it happens on some attempts
(``double.parameters.which_attempts``, ``seen[].times`` of ``seen[].of``). The entry also says what the double of the core covers today and what it lacks (``double.today.missing``): the address forms and the negotiation before the
CONNECT. This double has the three forms: the greeting (the phase before the CONNECT), the CONNECT by name and the CONNECT by address.

THE WAIT. The double answers nothing and waits until the client closes. The 3062-3172 ms of ``response.holds.after_ms`` are the timeout of the client of the core (``source.parameters_product.socks_timeout_s_of_the_core``), not a
datum of the double: no constant of this module is a time, and nothing here sleeps or reads a clock.

THE RULE. Fixed and declared, never random (how it stands for the "sometimes" of the real proxy is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place). Two points of ``Proxy`` carry it, each with a count of its own on the proxy:

* ``decide_connect``: the FIRST CONNECT to each destination (the name or the address as the client wrote it, and the port) is held; every later CONNECT to that destination is served. It is the same for a name (``family`` None)
  and for an address (``family`` 4 or 6).
* ``socks5_negotiate``: the greeting of the connection number ``GREETING_HELD_ORDER`` of the proxy is read and never answered; every other greeting is the plain proxy's.

A client that tries again after the timeout sees, for a destination: the CONNECT unanswered, then (if the second connection is the one the greeting rule holds) the greeting unanswered, then everything served.
"""
from __future__ import annotations

import threading
from typing import Any, List, Optional, Set, Tuple

import _dualstack_proxies as proxies

ID = "socks-reply-unanswered-within-three-seconds"

#: The greeting of this connection number of the proxy (1 for the first one it accepts) is never answered. classes/<id>.json, ``double.parameters.which_attempts`` ("some") and ``response.kind`` ("holds"): the entries held the
#: negotiation before the CONNECT too (``double.today.missing``). It is the second connection, so that the first one reaches the CONNECT and the held CONNECT and the held greeting are two different attempts.
GREETING_HELD_ORDER = 2


class UnansweredProxy(proxies.Proxy):
    """A SOCKS5 proxy that answers nothing to the greeting of one connection and to the first CONNECT to each destination, and serves the rest as the plain proxy does."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        #: How many greetings reached ``socks5_negotiate`` on this proxy, and the destinations whose first CONNECT was held (both under ``self._lock``, which the plain proxy does not hold while it calls the two points).
        self._greetings = 0
        self._held_destinations: Set[Tuple[str, int]] = set()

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
        destination = (host.lower(), port)
        with self._lock:
            first = destination not in self._held_destinations
            self._held_destinations.add(destination)
        return proxies.hold_until_closed() if first else proxies.SERVE_NOW

    def reset_state(self) -> None:
        """The count of the greetings and the destinations already held go back to what a new instance has: in the run that follows, the second greeting and the first CONNECT to each destination are held again (the lab calls
        this at the birth of every browser run)."""
        with self._lock:
            self._greetings = 0
            self._held_destinations = set()


PROXY = UnansweredProxy


def rule_fired(cell: Any, leg: str, records: List[Any]) -> Optional[str]:
    """``None`` when the rule of the class fired in this leg of the cell (``leg`` ``ours`` or ``retail``; ``records`` are the records of the double of the road of the cell in that leg, as ``Proxy._record`` wrote them):
    at least one CONNECT was held (``outcome`` ``held``: the first CONNECT to each destination, which both legs send, by name or by address). The held greeting (command ``AUTH``) is not counted: it is the rule of the
    second connection and depends on how many connections the leg opened. Otherwise the text of what is missing."""
    connects = [r for r in records if r.get("command") == "CONNECT"]
    if any(r.get("outcome") == proxies.HELD for r in connects):
        return None
    return "the %s leg of the cell %s sent %d CONNECTs to the double of %s and none was held: no record with the outcome %s" % (leg, cell.id, len(connects), ID, proxies.HELD)


def cells() -> List[Any]:
    """One cell: ours and retail load the dual name behind the double, on a SOCKS5 road whose exit has both families (the entries held the v6 forms most); the outcome is judged against retail through the same double. The
    record of the double tells the forms apart (the greeting is ``AUTH`` held; the CONNECT is held with the kind ``name``, ``lit4`` or ``lit6``)."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell("unanswered-socks5", m.road(proxies.SOCKS5, proxies.V6FIRST, proxies.UDP_BOTH, klass=ID))]
