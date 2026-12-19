"""The double of the class ``http-454-to-ipv6-literal``: an HTTP gateway that answers a CONNECT to an IPv6 literal with the status 454 after a second, and tunnels the others.

The class (``classes/http-454-to-ipv6-literal.json`` of the catalogue): a real HTTP gateway (the entry is of the HTTP ingress and of the HTTPS one; the product's page load went through the HTTP one) answers a CONNECT
to an IPv6 ADDRESS, bracketed, at port 443 (the census) or 443 or 80 (the page load: ``request.ports``) with ``HTTP/1.1 454 status code 454`` after about a second, for some of them only: 1 of 14 CONNECTs of one load of the
product and 1 of 2 probes of the census, the 13 others of the load tunnelled with 200 (``response.tunnelled_in_the_same_load``). The exit has both families (``ingress.exit_has_ipv6``). Retail sends no CONNECT to an IPv6
address (``stock.sends_this_request`` false: it asks the proxy for names, 33 CONNECTs by name, all 200); the product does (``product.sends_this_request``), by the address its own lookup gave, so the class is met by the
product only, and the cell reads what the product does with it against what retail does through the same double. The double reproduces the answer and nothing else: the greeting, the credentials, the exit, the headers
and every CONNECT that is not an IPv6 literal at a port of the class are those of ``Proxy``. It overrides ``decide_connect`` and ``reset_state`` and nothing else.

WHICH CONNECTs GET THE 454 (the rule is FIXED and declared, never random; how it stands for the "sometimes" of the real gateway is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place). A CONNECT to an IPv6 LITERAL
(``family`` 6) at the port 80 or 443 gets ``REPLY_STATUS`` after ``REPLY_AFTER_MS`` the FIRST time the run asks for that literal at that port, and is served as the plain proxy serves it every later time. A name (even one that
has only AAAA), an IPv4 literal and any other port are served at once: the entry says nothing of them, and retail asks the page and its hosts by name, so retail loads through this double.

THE ANSWER. The status line is ``HTTP/1.1 454 status code 454`` as the census read it (``seen[0].what``; the reason phrase is in ``_dualstack_proxies.STATUS_REASONS``), written by the proxy in its minimal form
(``Proxy._status``: ``Content-Length: 0`` and ``Connection: close``, no body, then the close). The entry records the status, the status line and the delay and no header; the headers are the proxy's. Nothing of this module
waits or reads a clock: the wait is the one of ``ConnectDecision.delay_ms``, carried out by the proxy in the thread of the connection and ended when the proxy closes.

STATE. The set of the (literal, port) pairs already asked is what decides which CONNECT is the first; ``reset_state`` puts it back (the lab calls it at the birth of every browser run), so each run meets the 454 as the first does.

THE CELL (``cells``): the dual-name page, workload ``dual-only``, through the HTTP road of the class with an exit that has both families (the policy ``v6first``: ``ingress.exit_has_ipv6``). The workload is ``dual-only`` and not ``lit6``
because the class matters where the product and retail differ: retail asks the page by name and the product asks the proxy for the address of the site, which for a name with both families can be an IPv6 literal; a workload
that visits an IPv6 literal would make retail send the same CONNECT and meet the same 454, and hide the difference. The outcome is judged against retail through THE SAME double.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "http-454-to-ipv6-literal"
CELL_ID = "http-454-v6-literal"

#: The ports of the class: classes/http-454-to-ipv6-literal.json, request.ports ([443, 80]).
PORTS = (80, 443)

#: The status of the refusal: classes/http-454-to-ipv6-literal.json, response.refuses.status (454, in 2 of 2 answers: ``seen[].what``).
REPLY_STATUS = 454
#: The wait before the 454, in milliseconds: classes/http-454-to-ipv6-literal.json, response.refuses.after_ms.median (also double.parameters.after_ms.median; one answer of the load, 980 ms; the census one was 1016 ms, ``response.refuses.census_ms``).
REPLY_AFTER_MS = 980

_LOCK = threading.Lock()


class Http454(proxies.Proxy):
    """A proxy that answers 454 after ``REPLY_AFTER_MS`` to the first CONNECT to each IPv6 literal at a port of the class, and serves every other CONNECT as the plain proxy does."""

    def _first_of_its_literal(self, host: str, port: int) -> bool:
        """True the first time this (IPv6 literal, port) is asked on this proxy since the last ``reset_state``. The connections are served on their own threads: the pair is taken once, under the lock."""
        literal = proxies.address_of(host)
        key: Tuple[str, int] = (literal[1] if literal else host, port)
        with _LOCK:
            asked: Set[Tuple[str, int]] = self.__dict__.setdefault("_asked", set())
            if key in asked:
                return False
            asked.add(key)
            return True

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if family == 6 and port in PORTS and self._first_of_its_literal(host, port):
            return proxies.reply_after(REPLY_STATUS, REPLY_AFTER_MS)
        return super().decide_connect(host, port, family, order)

    def reset_state(self) -> None:
        """The literals asked are forgotten: the proxy is the one a new instance is, whose first CONNECT to each IPv6 literal is answered 454 (the lab calls this at the birth of every browser run)."""
        with _LOCK:
            self.__dict__.pop("_asked", None)


PROXY = Http454


def cells() -> List["Cell"]:    # noqa: F821
    """The cell of the class: the dual-name page through the HTTP road of the class with an exit that has both families, the workload ``dual-only`` (see the module: retail asks by name, the product by address) and the outcome judged against retail through the same double."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell(CELL_ID, m.road(proxies.HTTP, proxies.V6FIRST, klass=KLASS), "dual-only")]
