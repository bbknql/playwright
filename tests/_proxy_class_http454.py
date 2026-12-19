"""The double of the class ``http-454-to-ipv6-literal``: an HTTP gateway that answers a CONNECT to an IPv6 literal with the status 454 after about a second, and tunnels every other CONNECT.

The class (``classes/http-454-to-ipv6-literal.json`` of the catalogue): a real HTTP gateway (the entry is of the HTTP ingress and of the HTTPS one; the product's page load went through the HTTP one) answers a CONNECT
to an IPv6 ADDRESS, bracketed, at port 443 (the census) or 443 or 80 (the page load and the core's probes: ``request.ports``) with ``HTTP/1.1 454 status code 454``, Content-Length 0 and Connection: close
(``response.refuses.headers``) after about a second, and the exit has both families (``ingress.exit_has_ipv6``). Retail sends no CONNECT to an IPv6 address (``stock.sends_this_request`` false: it asks the proxy for
names, 33 CONNECTs by name, all 200); the product does (``product.sends_this_request``), by the address its own lookup gave, so the class is met by the product only, and the cell reads what the product does with it
against what retail does through the same double. The double reproduces the answer and nothing else: the greeting, the credentials, the exit and every CONNECT that is not an IPv6 literal at a port of the class are those
of ``Proxy``. It overrides ``decide_connect`` and nothing else, and keeps no state.

THE RULE (fixed, never random; how it stands for the "sometimes" of the real gateway is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place). EVERY CONNECT to an IPv6 LITERAL (``family`` 6) at the port 80 or 443
(``PORTS``) is answered ``REPLY_STATUS`` after ``REPLY_AFTER_MS``, and the connection is closed. The real gateway refused 5 of 5 CONNECTs to an IPv6 literal in the transparent run (``double.parameters.applies_to``, ``seen[2]``) and
1 of 14 in the earlier one: the double is the session where all are refused. A name (even one that has only AAAA), an IPv4 literal and any other port are served at once, as the plain proxy serves them: the entry says
nothing of them (``double.parameters.accepts``: 21 of 21 IPv4 literals and names answered 200, and the IPv6-only names 4 of 4), and retail asks the page and its hosts by name, so retail loads through this double.
THE LAB'S PAGE. The lab serves its sites at a port the system picks (``_dualstack_services.default_plan``, ``site_port=0``), and that port stands for the 443 of the page (the comment of ``test_dualstack_matrix_verdict.py`` on
``SSL_PORTS_ROAD``). So the CONNECT of the page to the lab's IPv6 address of the site (``_dualstack_lab.SITE6``, the AAAA of ``dual.test``) is the CONNECT to an IPv6 literal at 443 of the real page, and it is answered the same way
at the port it has here. Without this the page of the lab would never meet the 454 that the class is about and the cell would say nothing.

THE ANSWER. The status line is ``HTTP/1.1 454 status code 454`` as the census read it (``seen[0].what``; the reason phrase is in ``_dualstack_proxies.STATUS_REASONS``). The proxy writes it with ``Proxy._status``
(``_dualstack_proxies.py:1197-1198``: ``Content-Length: <len(REFUSAL_BODY)>`` with ``REFUSAL_BODY = b""`` (:129), so ``Content-Length: 0``, then ``Connection: close``, no body), and after the answer ``_serve_http`` returns
and ``_serve`` closes the socket (:1125-1130): the connection is closed. The wait is the one of ``ConnectDecision.delay_ms`` (``_connect_settled``, :1097), carried out by the proxy in the thread of the connection
and ended when the proxy closes; nothing of this module waits or reads a clock.

THE CELL (``cells``): the dual-name page, workload ``dual-only``, through the HTTP road of the class with the policy ``v6first``, judged against retail through THE SAME double (``class_cell``, ``Cell.ref_outcome``). The
ORDER is a source and not a choice: the product names to the proxy the FIRST address of the DoH answer, and the answer has the AAAA first (core ``src/invisible_core/_geo.py:910-930`` at 660360e: ``TRRQuery.cpp:19-37``
merge_rrset, ``StealthConnectTarget.cpp:136``; a refused tunnel does not try the next address), so the CONNECT of the page goes to the IPv6 literal. ``v6first`` is the exit with both families (``ingress.exit_has_ipv6``) and the
proxy's own order for a name (``_dualstack_proxies.py:27-28``). The workload is ``dual-only`` and not ``lit6`` because retail asks the page by name and the product by address: a workload that visits an IPv6 literal would
make retail send the same CONNECT and meet the same 454, and hide the difference.

WHAT THE CELL IS EXPECTED TO SAY (read in the core, ``git show <sha>:src/invisible_core/_geo.py``; not run: nothing runs on this PC).
* Core 660360e: ``judge_probes`` (``_geo.py:1097-1126``) declares the form ``address`` ``accepted`` when ANY probe by address answered (``form_of``, :1116-1119). The IPv4 probes of the core (``_LITERAL_ECHOES["v4"]``,
  :294-296) answer through the double, so the road is by addresses; the CONNECT of the page goes to the IPv6 literal (:910-930), gets 454 and the page ends with NS_ERROR_NET_EMPTY_RESPONSE while retail, by name, loads:
  RED (``product.cause`` of the catalogue).
* Core c569679 (a181f1a, "the road is by addresses only when the proxy tunnels to the addresses of every family the exit has, else the names"): the IPv6 probes of the core are ``CONNECT [2606:4700:4700::1111]:443`` and
  ``[2606:4700:4700::1001]:443`` (``_LITERAL_ECHOES["v6"]``, :296) and their twins ``CONNECT [..]:80`` (``_connect_to_port_80``, :736-737, and ``_probe_the_road``, :1228) through the HTTP proxy
  (``Road.address_families=(4, 6)``, ``_proxy.py:113``); the lab serves those echoes at 443 (``_dualstack_services.default_plan``, ``echo_port=HTTPS_PORT``), so each of them reaches this double as a CONNECT to an IPv6
  literal at 443 or 80 and gets the 454. The IPv6-only names of the core (``_NAME_ECHOES["v6"]``) are served, so the exit has IPv6 by name (``exit_families``, :1124) and not by address (``by_address``, :1125):
  ``address`` is ``refused`` (:1130-1131), the declared forms (``_exit.py:231``, ``:252``) say names, the road is the names, the page loads: GREEN.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "http-454-to-ipv6-literal"
CELL_ID = "http-454-v6-literal"

#: The ports of the class: classes/http-454-to-ipv6-literal.json, request.ports ([443, 80]).
PORTS = (80, 443)

#: The status of the refusal: classes/http-454-to-ipv6-literal.json, response.refuses.status (454; the status line of the census is in ``seen[0].what``).
REPLY_STATUS = 454
#: The wait before the 454, in milliseconds: classes/http-454-to-ipv6-literal.json, response.refuses.transparent_run.after_ms.median (also double.parameters.after_ms.median; the transparent run, n=5, 819-1391).
REPLY_AFTER_MS = 1217


def _is_the_page_of_the_lab(host: str) -> bool:
    """True when ``host`` is the lab's IPv6 address of the site (``_dualstack_lab.SITE6``), whose port is the system's pick and stands for the 443 of the page."""
    literal, site = proxies.address_of(host), proxies.address_of(proxies.lab.SITE6)
    return literal is not None and literal == site


class Http454(proxies.Proxy):
    """A proxy that answers 454 after ``REPLY_AFTER_MS`` to every CONNECT to an IPv6 literal at a port of the class (or at the lab's address of the page), and serves every other CONNECT as the plain proxy does."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if family == 6 and (port in PORTS or _is_the_page_of_the_lab(host)):
            return proxies.reply_after(REPLY_STATUS, REPLY_AFTER_MS)
        return super().decide_connect(host, port, family, order)


PROXY = Http454


def cells() -> List["Cell"]:    # noqa: F821
    """The cell of the class: the dual-name page through the HTTP road of the class with the policy ``v6first`` (the exit with both families; the CONNECT of the page goes to the IPv6 literal because the product names to the
    proxy the FIRST address of the DoH answer and the answer has the AAAA first: the module says where it is read), the workload ``dual-only``, and the outcome judged against retail through the same double."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell(CELL_ID, m.road(proxies.HTTP, proxies.V6FIRST, klass=KLASS), "dual-only")]
