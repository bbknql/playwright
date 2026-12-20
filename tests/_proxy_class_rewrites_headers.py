"""The double of the class ``rewrites-request-headers-absolute-form``: an HTTP proxy that is given ``GET http://host/path`` (the absolute form) and sends the site the request in the form of the origin, with the headers in another order and ``Proxy-Authorization`` taken out.

The class (``classes/rewrites-request-headers-absolute-form.json`` of the catalogue): 7 entries of 4 providers (3 of them over an HTTPS ingress), probed with ``GET http://host/`` to an http:// echo that returns the bytes it received (``request.command``, ``request.target_form``). What the census holds:

* in EVERY probe (14 of 14, ``response.constant_in_every_probe``): the site sees the form of the origin (``request_form_seen_by_site``), the order of the headers is not the order sent (``order_changed``, 14 of 14), and ``Proxy-Authorization`` is not forwarded
  (``proxy_authorization_forwarded``, 0 of 14). The direct control, with no proxy, changes nothing (``direct_control``);
* beyond that, the entries differ (``seen[].more_than_reorder``, ``response.variants``): the entries of two providers also changed, added or removed another header in 2 of 2 probes, and the entries of the other two did nothing more (0 of 2). What they did was ``Connection`` changed (3
  probes) or removed (5), and in one probe each ``Via`` added, a header with a provider-specific name added and ``Accept-Encoding`` removed.

THE DOUBLE. It is the plain proxy that carries a request of the absolute form (``Proxy.request_headers``: it writes the request line in the form of the origin, leaves out ``Connection``, ``Keep-Alive`` and every ``Proxy-*`` line, and writes ``Connection: close`` after the lines it was given), with the lines
it keeps WRITTEN IN ORDER OF THEIR NAME (``reordered``: by the name in lower case, a name written twice keeping the order of its lines). It overrides ``request_headers`` and nothing else, and keeps no state. A CONNECT is carried as it is, to any port: the double does not override ``decide_connect``,
and the plain proxy serves a CONNECT to port 80 as one to port 443. The catalogue's class ``accepts-connect-to-port-80`` lists five of the seven entries of this class as accepting it (``p1-http-a``, ``p1-https-a``, ``p3-http-a``, ``p3-https-a``, ``p4-http-a``) and does not list
the two entries of the fourth provider (``p5-http-a``, ``p5-https-a``): their tunnel to port 80 is not measured, so the double accepts it as the others do and the catalogue does not say whether those two would.

WHAT IS NOT REPRODUCED, AND WHY. The census does not say in which order the entries wrote the headers, only that it was another than the one sent: the order of the double (by name) is the lab's choice, a rule that is fixed and that moves a header a browser sends (``Host`` is not the first of the request
the site gets). The ``Connection`` of the census is changed on one provider's entries and removed on another's and left alone on the rest; the plain proxy writes ``Connection: close`` itself after the lines the class gives it (``_dualstack_proxies.Proxy._serve_http``), so the site always reads ``Connection: close`` and the double stands
for the entries that changed it (the browser's ``keep-alive`` is not forwarded). ``Via``, the header of a provider-specific name and the removal of ``Accept-Encoding`` were each seen in ONE probe of 14, in an entry whose other probe did not do it: they are not a property of an entry, and the double does
not add them. Nothing a probe did is drawn at random here: the double does the same to every request. The census has no run of a browser behind these entries (``product`` and ``stock`` ``not measured``): what the double does to a browser's request is the cell below.

THE CELL (``cells``): the http page of the dual name at port 80 (the workload ``plain-80``: ``http://dual.test/family``, served at the addresses of the site, ``_dualstack_services.PAGE_80_SERVICE``), through the HTTP road of the class with the exit policy ``v4first`` (an exit with both families,
as the double of ``accepts-connect-to-port-80`` has), the outcome judged against retail through THE SAME double (``_proxy_classes.class_cell``). Ours sends the request in a tunnel (a CONNECT to port 80, which the double carries as it is: the site reads the request as the browser wrote it) and retail sends it in the
absolute form (which the double rewrites). The cell reads the form that came to the proxy (``request.form``) and what the site received (``request.site``: the request line, the order of ``Host``, ``Accept-Encoding``, ``Connection``, ``Proxy-Connection``, ``Proxy-Authorization`` and ``Via``, and their values), and declares both
(``tests/gates/dualstack_known_differences.json``): ``request.form ours=connect retail=absolute`` and ``request.site ours=order:Host>Accept-Encoding>Connection;Connection:keep-alive retail=order:Accept-Encoding>Host>Connection;Connection:close``. The lab's HTTP roads carry no credentials, so no browser sends
``Proxy-Authorization`` here: what the double does with that line is a case of the unit test, not a reading of the cell.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "rewrites-request-headers-absolute-form"
CELL_ID = "rewrites-headers-page"
#: The workload of the cell: ``_dualstack_matrix.WORKLOADS["plain-80"]``.
WORKLOAD = "plain-80"
#: The port of the page: the default port of an ``http://`` URL, ``request.ports`` ([80]) of the class.
PORT = 80
#: The form of the request the site receives: classes/rewrites-request-headers-absolute-form.json, response.constant_in_every_probe.request_form_seen_by_site (["origin"]).
FORM_SEEN_BY_SITE = "origin"
#: The headers a probe sent, in the order it sent them: classes/rewrites-request-headers-absolute-form.json, request.headers_sent. What the unit test gives the double.
HEADERS_SENT: Tuple[str, ...] = ("Host", "User-Agent", "Accept", "Accept-Language", "Accept-Encoding", "Connection", "Upgrade-Insecure-Requests", "Priority", "Proxy-Authorization")
#: The headers the double does not forward: ``Proxy-Authorization`` (classes/rewrites-request-headers-absolute-form.json, response.constant_in_every_probe.proxy_authorization_forwarded, 0 of 14), and ``Connection`` (``response.variants``: changed in 3 probes and removed in 5 of
#: the 14; the proxy writes its own after the lines of the request). Both are left out by ``Proxy.request_headers``, which this class calls.
NOT_FORWARDED = ("Proxy-Authorization", "Connection")


def reordered(headers: Sequence[Tuple[str, str]]) -> List[Tuple[str, str]]:
    """``headers`` in the order of their names, in lower case: the order of the double (classes/rewrites-request-headers-absolute-form.json, response.constant_in_every_probe.order_changed: the order of the request was not kept in 14 of 14 probes; which order the entries
    wrote is not in the catalogue, so this is a fixed rule of the lab). A name written twice keeps the order of its lines (the sort is stable)."""
    return sorted(headers, key=lambda line: line[0].strip().lower())


class RewritesHeadersProxy(proxies.Proxy):
    """A proxy that sends the site the request of the absolute form in the form of the origin with its header lines in another order (``reordered``) and no ``Proxy-Authorization``. It overrides ``request_headers`` and nothing else: a CONNECT is the plain proxy's."""

    def request_headers(self, method: str, target: str, headers: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
        return reordered(super().request_headers(method, target, headers))


PROXY = RewritesHeadersProxy


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the rule of the class fired in the leg ``leg`` (``ours`` or ``retail``) of the proxy of the road of ``cell``, else the text of what is missing. ``records`` are the records of that proxy for the road of the cell
    (``_dualstack_proxies.Proxy._record``). The rule is what the double does to the request of the page, whatever the form it came in: in the leg of retail a request of the absolute form (the command ``GET`` with ``form`` ``absolute``, which the double rewrote) to the
    page and served (outcome ``ok``); in the leg of ours that one or a CONNECT to port ``PORT`` that the double carried as it is (the form ours sends where the proxy accepts the tunnel). The page is the name of the dual site or one of the addresses of the site (``_dualstack_matrix.page_targets``: the
    core's own tunnel to an echo is not the page)."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    import _dualstack_matrix as m
    wanted = {str(h).lower() for h in m.page_targets()}
    to_page = [r for r in records if r.get("port") == PORT and str(r.get("target") or "").strip("[]").lower() in wanted]
    rewritten = [r for r in to_page if r.get("command") == "GET" and r.get("form") == "absolute" and r.get("outcome") == proxies.OK]
    carried = [r for r in to_page if r.get("command") == "CONNECT" and r.get("outcome") == proxies.OK]
    if rewritten or (leg == "ours" and carried):
        return None
    return "no request of the page served in the %s leg (%s: %d to the page at port %d; outcomes: %s)" % (
        leg, "a GET in the absolute form" if leg == "retail" else "a GET in the absolute form or a CONNECT", len(to_page), PORT, ", ".join(sorted({str(r.get("outcome")) for r in to_page})) or "none")


def cells() -> List["Cell"]:    # noqa: F821
    """The cell of the class: the http page at port 80 through the HTTP road of the double with the exit policy ``v4first``, the request read in the proxy's record and at the site, the outcome judged against retail through the same double."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell(CELL_ID, m.road(proxies.HTTP, proxies.V4FIRST, klass=KLASS), WORKLOAD, checks=("exit-asked", m.ABSOLUTE_FORM_CHECK), executor=m.EXECUTOR_PLAIN)]
