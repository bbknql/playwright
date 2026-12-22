"""The double of the class ``accepts-connect-to-port-80``: a gateway that tunnels a CONNECT to port 80 as it tunnels one to port 443, by an IPv4 address and by a name.

The class (``classes/accepts-connect-to-port-80.json`` of the catalogue): 9 entries of 4 providers, every one of them accepted a CONNECT to port 80 by address and by name (``seen[].what``: 4 of 4 probes on each entry of the
census of 18/12; the core's probe of the forms, ``port_80``, was accepted in 16 of 16 runs of each group of runs behind ``p1-http-a``, ``p3-http-a`` and ``p3-socks5-a``, ``seen[]`` of 19/12). The reply is the one of port 443: ``HTTP/1.1 200 OK`` on the HTTP
and HTTPS ingresses and ``REP=0 succeeded`` on SOCKS5 (``response.accepts[].reply``, ``double.parameters.reply``). Retail sends this request too, by name, to a page on port 80 and to its own services (``request.sent_by.stock``); the
product sends it for its own question, the probe of the tunnel to port 80 of its exit measurement (``invisible_core._geo._connect_to_port_80``, ``request.sent_by.product``).

THE DOUBLE. The plain proxy already tunnels to any port its ``connect_ports`` allow (``Proxy._connect_port_refused``: a road with no list allows every port), so the class is the plain proxy where nothing refuses port 80. The
module says it in code: it overrides ``decide_connect`` and serves a CONNECT to ``PORT`` at once, whatever the form of the destination, and leaves every other port to the plain proxy. THE WAIT. The catalogue has the delay of the
accept (``response.accepts[].ms``: median 375 ms on the HTTP ingresses and 358.5 ms on SOCKS5, up to 5358 ms), and says what it is worth: ``double.today.rule`` counts a delay only "where the delay is what the class is about",
and this class is about the port, not about a delay (``double.parameters.accept_ms`` is the round trip to the gateway, the datum of the network between the client and the gateway). So the double accepts at once and has no wait constant.

NO "SOMETIMES". Every probe and every run of the entries did the same (4 of 4 and 16 of 16), so the entry of ``_proxy_classes.CLASSES`` has no ``sometimes`` and the double keeps no state (``reset_state`` is the default).

WHERE THE CONNECT GOES. A tunnel to port 80 of an echo host of the core reaches the plain listener at the addresses of the echoes (``_dualstack_services.PlainEchoServer``, ``Plan.echo_plain``), which answers 200 as the echoes
do on 443: without it the tunnel is accepted and the dial finds nothing listening, and the double would read as a gateway that refuses port 80.

THE ROAD AND THE CELL (``cells``): the HTTP ingress (``seen[].ingress`` ``http``: 3 of the 9 entries, with 2 of ``https`` and 4 of ``socks5``; the core writes this CONNECT by hand on an HTTP road, ``_geo._tunnel_to_port_80``), the
exit policy ``v4first`` (an exit with both families: ``ingress.by_entry.p1-http-a`` and ``p3-http-a`` accepted the IPv4-only names and the IPv6-only names, ``ipv4_by_name`` and ``ipv6_by_name`` 6 of 6), and the dual-name page of
the lab loaded through the double. The outcome is judged against retail through THE SAME double (``_proxy_classes.class_cell``): ours must launch and load what retail loads through the double.

THE PAGE ON PORT 80 (``PAGE_CELL_ID``): the same road, and a page of ``http`` at port 80 (the workload ``plain-80``: ``http://dual.test/family``, the port left out of the URL, served by ``_dualstack_services`` at the addresses of the site). What a
proxy that tunnels to port 80 receives of it is what the class is for: ours sends the request in a tunnel (a CONNECT to port 80, to the name of the site or to the address it chose: the browser is told the proxy accepts port 80, ``CHANGELOG.md``, "Behind an HTTP or HTTPS proxy
every request goes through a tunnel"), and retail sends it to the proxy in the absolute form (``GET http://host/path``), which the plain proxy rewrites into the form of the origin (``Proxy.request_headers``: it leaves out ``Connection``, ``Keep-Alive`` and ``Proxy-*`` and
writes ``Connection: close`` after the rest). Both go through the same double, and the cell reads two things of each leg (``_dualstack_matrix.check_absolute_form`` and ``check_site_request``): the form of the request that came to the proxy for the page (``request.form``) and
what the site received (``request.site``: the request line, the order of ``Host``, ``Accept-Encoding``, ``Connection``, ``Proxy-Connection``, ``Proxy-Authorization`` and ``Via``, and their values). The two readings of ours and of retail are not the same by construction,
and the cell declares both (``tests/gates/dualstack_known_differences.json``): ``request.form ours=connect retail=absolute`` and ``request.site ours=Connection:keep-alive retail=Connection:close`` (the tunnel hands the site the line of the browser, whose ``Connection`` is
``keep-alive``; the proxy writes ``Connection: close`` itself, ``_dualstack_proxies.Proxy._serve_http``). Neither depends on the engine under test: the tunnel is the one of every engine that tunnels an ``http://`` request behind an HTTP proxy.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "accepts-connect-to-port-80"
CELL_ID = "connect-port-80-http"
#: The cell of the page of ``http`` at port 80, on the road of ``CELL_ID``: the request of the page is read in the proxy's record and at the site.
PAGE_CELL_ID = "connect-port-80-http-page"
#: The workload of that cell: ``_dualstack_matrix.WORKLOADS["plain-80"]``.
PAGE_WORKLOAD = "plain-80"

#: The port of the class: classes/accepts-connect-to-port-80.json, request.ports ([80]).
PORT = 80
#: The status of the accepted CONNECT on the HTTP ingress: classes/accepts-connect-to-port-80.json, response.accepts[ingress_form=http].reply ("HTTP/1.1 200 OK", 20 times; the reason phrase is the plain proxy's).
ACCEPTED_STATUS = 200
#: The reply of the accepted CONNECT on SOCKS5: classes/accepts-connect-to-port-80.json, response.accepts[ingress_form=socks5].reply ("REP=0 succeeded", 16 times).
ACCEPTED_REPLY = 0


class ConnectPort80Proxy(proxies.Proxy):
    """A proxy that accepts a CONNECT to port 80 by an address and by a name, as it accepts one to port 443 (the class); every other CONNECT is the plain proxy's. It overrides ``decide_connect`` and nothing else."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if port == PORT:
            return proxies.SERVE_NOW      # classes/accepts-connect-to-port-80.json, double.parameters.connect_port_80: "accepted, by address and by name", at once (no wait: see the module)
        return super().decide_connect(host, port, family, order)


PROXY = ConnectPort80Proxy

#: The cell where retail does not send the CONNECT to port 80. The road is an HTTP proxy, and a plain ``http`` request to port 80 reaches an HTTP proxy in the absolute form, not as a CONNECT (``_dualstack_proxies.py``, ``_serve_http``:
#: ``form`` ``absolute`` for a request that is not a CONNECT); the workload ``dual-only`` loads the https page of the lab, at the port the system picked (``_dualstack_matrix.py`` ``WORKLOADS["dual-only"]``, ``_dualstack_services.default_plan``:
#: ``site_port=0``). The CONNECT to port 80 of the catalogue that retail sent was behind SOCKS5 (``classes/accepts-connect-to-port-80.json``, ``request.sent_by.stock``). The request is the core's, the probe of the tunnel to port 80
#: that it writes by hand on an HTTP road (``request.sent_by.product``).
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {CELL_ID: {"retail": "retail sends a plain http request to port 80 to an HTTP proxy in the absolute form, not as a CONNECT (_dualstack_proxies.py _serve_http, form absolute), and its CONNECTs "
                                                                         "of the page go to the lab's site port (workload dual-only); the CONNECT to port 80 is the core's probe of the tunnel"},
                                                       PAGE_CELL_ID: {"retail": "retail sends the http page at port 80 to an HTTP proxy in the absolute form (GET http://host/path), which the proxy rewrites and carries; it opens no tunnel to port 80 "
                                                                                "(_dualstack_proxies.py _serve_http, form absolute)"}}


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the rule of the class fired in the leg ``leg`` (``ours`` or ``retail``) of the proxy of the road of ``cell``, else the text of what is missing. ``records`` are the records of that proxy for the road of the cell
    (``_dualstack_proxies.Proxy._record``). The rule fired when a CONNECT to ``PORT`` was served: a record with the command ``CONNECT``, the ``port`` ``PORT`` and the outcome ``ok`` (written by ``Proxy._record_dial`` after the tunnel was dialled)."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    to_port = [r for r in records if r.get("command") == "CONNECT" and r.get("port") == PORT]
    if cell.id == PAGE_CELL_ID:      # the page cell: the CONNECT the rule acts on is the one of the page (to its name or to the address of the site), not the core's own probe to an echo
        import _dualstack_matrix as m
        wanted = {str(h).lower() for h in m.page_targets()}
        to_port = [r for r in to_port if str(r.get("target") or "").strip("[]").lower() in wanted]
    if any(r.get("outcome") == proxies.OK for r in to_port):
        return None
    return "no CONNECT to port %d served in the %s leg (%d CONNECTs to it, outcomes: %s)" % (PORT, leg, len(to_port), ", ".join(sorted({str(r.get("outcome")) for r in to_port})) or "none")


def cells() -> List["Cell"]:    # noqa: F821
    """The cells of the class: the dual-name page loaded through the HTTP road of the double with the exit policy ``v4first``, the workload ``dual-only`` and the outcome judged against retail through the same double; and, on the same road, the http page at port 80
    (``PAGE_CELL_ID``) with the request read in the proxy's record and at the site."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    road = m.road(proxies.HTTP, proxies.V4FIRST, klass=KLASS)
    return [class_cell(CELL_ID, road, "dual-only"), class_cell(PAGE_CELL_ID, road, PAGE_WORKLOAD, checks=("exit-asked", m.ABSOLUTE_FORM_CHECK), executor=m.EXECUTOR_PLAIN)]
