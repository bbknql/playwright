"""The double of the class ``exit-without-ipv6-family``: a proxy whose exit has no IPv6.

An IPv6 address (a literal the client writes) fails, and so does a name that has only IPv6 addresses (an AAAA and no A): the proxy answers the failure of a missing family, and it answers AFTER a time, not at once. A
name that has an IPv4 address is served and arrives in IPv4. The failure is the same every time (the real entries failed 6 of 6 for the name and 2 of 2 for the address): the double has no "sometimes".

The class is a road whose exit policy is ``v4``: the plain proxy of that policy already fails both at once (SOCKS5 reply 4 or 3, HTTP 502); this double changes what the entries show, the code and the time of the
answer, and nothing else (``decide_connect``). Ingresses seen in the catalogue: ``socks5`` and ``http``. The ``https`` ingress of the catalogue answers with another status (522), which is the class
``http-522-after-three-seconds-to-connect-by-name``.

A cell is judged on the outcome against retail run through the same double (``_proxy_classes``). Retail sends an IPv6-only name to the proxy and the product measures the exit with both an IPv6 address and an
IPv6-only name, so the two cells of the dual name load the page where the exit has IPv4, after the failures; the two others visit the IPv6 literal and the IPv6-only name of the lab, which retail through
this double does not load (``Cell.unreachable``).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlsplit

import _dualstack_proxies as proxies

CLASS_ID = "exit-without-ipv6-family"

# The answer of the proxy for an IPv6-only name, by ingress: (the code, the wait in milliseconds before it). Each wait is the MEDIAN of the field of the entry seen on that ingress, the rule of every module of the
# classes, and the code is the reply the entry gave.
#   socks5: classes/exit-without-ipv6-family.json, response.refuses_ipv6_only_name[ingress_form=socks5]: reply "REP=4 host unreachable", ms.median 1156
#   http:   classes/exit-without-ipv6-family.json, response.refuses_ipv6_only_name[ingress_form=http, reply "HTTP/1.1 400 Bad Request"]: ms.median 335
# The other status the entries gave on the http ingress (522, ms.median 1133) is the class ``http-522-after-three-seconds-to-connect-by-name``. The longest attempt that the core's probe saw
# (``response.today.failures.socks5_reply_4.ms.max`` 3078) is the probe's own time, with its connection and its handshake, and it is not the wait of the proxy.
NAME_REPLY = {proxies.SOCKS5: (4, 1156), proxies.HTTP: (400, 335)}

# The answer of the proxy for an IPv6 address, by ingress, with the same meaning (a median that is not a whole number of milliseconds is rounded up to one: ``ConnectDecision.delay_ms`` is an integer):
#   socks5: classes/exit-without-ipv6-family.json, response.refuses_ipv6_address_where_informative[ingress_form=socks5]: reply "REP=4 host unreachable", ms.median 437.5 (n=2), so 438
#   http:   classes/exit-without-ipv6-family.json, response.refuses_ipv6_address_where_informative[ingress_form=http]: reply "HTTP/1.1 400 Bad Request", ms.median 358.5 (n=2), so 359
ADDRESS_REPLY = {proxies.SOCKS5: (4, 438), proxies.HTTP: (400, 359)}


class NoV6ExitProxy(proxies.Proxy):
    """A proxy whose exit has no IPv6 family: it refuses a CONNECT to an IPv6 address and to a name that has no IPv4 address, with the code and after the wait of the entries of the class; the rest is the plain proxy."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        kind = self.config.kind
        if kind not in NAME_REPLY:
            raise ValueError("the class %s has no measure for the ingress %s: the catalogue has socks5 and http" % (CLASS_ID, kind))
        if family == 6:
            code, after_ms = ADDRESS_REPLY[kind]
            return proxies.reply_after(code, after_ms)
        if family is None:
            try:
                found = self._resolve_name(host)
            except (OSError, ValueError):
                return super().decide_connect(host, port, family, order)      # a name that does not resolve fails as it does without a class
            if not any(f == 4 and self._inside(address) for f, address in found):
                code, after_ms = NAME_REPLY[kind]
                return proxies.reply_after(code, after_ms)
        return super().decide_connect(host, port, family, order)


PROXY = NoV6ExitProxy

#: The cells where retail does not send the request on which the rule fires. The rule fires on a CONNECT to an IPv6 address or to an IPv6-only name (``ipv6_only_names``); what the double answers to the names Firefox asks for itself is not the rule (``rule_fired``). The two cells of the dual name (workload ``dual-only``) make retail visit the
#: name of the page only (``_dualstack_matrix.py`` ``WORKLOADS["dual-only"]``: ``destinations`` ``["dual"]``, a name with both families), which the double serves; the product's own questions (an IPv6 address and an IPv6-only name for the
#: exit) are the core's (the module docstring). The two cells of the IPv6 destinations (workload ``h2-authority``: ``H2_DESTINATIONS`` ``("lit6", "v6only")``, ``_dualstack_matrix.py:114``) visit both, so retail sends them too.
_RETAIL_VISITS_ONLY_THE_DUAL_NAME = ("retail visits only the name of the page, which has both families, and the double serves it: workload dual-only, destinations [dual] (_dualstack_matrix.py WORKLOADS); "
                                     "the IPv6 address and the IPv6-only name are the product's own questions for its exit")
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {"no-v6-exit-socks5": {"retail": _RETAIL_VISITS_ONLY_THE_DUAL_NAME}, "no-v6-exit-http": {"retail": _RETAIL_VISITS_ONLY_THE_DUAL_NAME}}


def ipv6_only_names() -> frozenset:
    """The names whose addresses in the lab are all IPv6, the ones the rule is for: the IPv6-only destination of the matrix (``_dualstack_lab.NAMES["v6only"]``) and the IPv6 echo names of the core (hosts of
    ``invisible_core._geo._NAME_ECHOES["v6"]``, read from the installed core). A name outside the lab, such as the ones Firefox asks for itself (``location.services.mozilla.com``, ``incoming.telemetry.mozilla.org``),
    is not among them: the double answers it with the reply of the class too (it has no IPv4 address inside the lab, ``decide_connect``), but no IPv6-only name of a user is that."""
    import invisible_core._geo as geo      # the table of the installed core, read here and not copied: a heavy import never at the top (the contract of ``_proxy_classes``)
    echoes = getattr(geo, "_NAME_ECHOES", None)
    urls = echoes.get("v6") if isinstance(echoes, dict) else None
    if not urls:
        raise ValueError("the installed core has no _NAME_ECHOES[\"v6\"] (invisible_core._geo): the double of %s cannot tell which names are IPv6-only echoes" % CLASS_ID)
    hosts = [(urlsplit(url).hostname or "").lower() for url in urls]
    if not hosts or "" in hosts:
        raise ValueError("_NAME_ECHOES[\"v6\"] of the installed core has no readable name: the double of %s has no IPv6-only echo to hold" % CLASS_ID)
    return frozenset([proxies.lab.NAMES["v6only"]] + hosts)


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the rule of the class fired in the leg ``leg`` (``ours`` or ``retail``) of the proxy of the road of ``cell``, else the text of what is missing. ``records`` are the records of that proxy for the road of the cell
    (``_dualstack_proxies.Proxy._record``). The rule fired when a record has the outcome ``scripted_reply`` (written by ``Proxy._connect_settled`` for a ``reply_after``) with the ``code`` and the ``delay_ms`` of the table of its
    ingress (the record's ``type``) for the request the class exists for: ``ADDRESS_REPLY`` when its ``target_kind`` is ``lit6``, ``NAME_REPLY`` when its target is a name of ``ipv6_only_names``. The answer to any other name
    (Firefox's own, Mozilla's, which the lab does not have) is not the rule: run 50514651613 (jobs 155866680534 and 155866680576, ``proxies-px-log``) has retail answered 4 after 1156 ms (socks5) and 400 after 335 ms (http) for
    ``location.services.mozilla.com``, ``ads.mozilla.org`` and ``push.services.mozilla.com`` on the cells of the dual name, which send no IPv6 destination."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    scripted = [r for r in records if r.get("outcome") == proxies.SCRIPTED_REPLY]
    only_v6 = ipv6_only_names()
    for r in scripted:
        if r.get("target_kind") == proxies.KIND_LIT6:
            table = ADDRESS_REPLY
        elif r.get("target_kind") == proxies.KIND_NAME and str(r.get("target") or "").lower().rstrip(".") in only_v6:
            table = NAME_REPLY
        else:
            continue
        if r.get("type") in table and (r.get("code"), r.get("delay_ms")) == table[r["type"]]:
            return None
    others = sorted({"%s/%s" % (r.get("target_kind"), r.get("outcome")) for r in records if r.get("command") != "MARK"})
    return "no CONNECT to an IPv6 address or to an IPv6-only name answered with the reply of the class (code and wait of ADDRESS_REPLY or NAME_REPLY) in the %s leg (%d scripted replies; the kinds and outcomes: %s)" % (leg, len(scripted), ", ".join(others) or "none")


def cells() -> List["Cell"]:      # noqa: F821
    """Four cells: the dual name behind the double (the product measures the exit through the failures and the page loads in IPv4) and the IPv6 literal with the IPv6-only name (ours must fail where retail fails), each
    behind a SOCKS5 and an HTTP ingress, whose answers are read by two paths of the product."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    failing = ("lit6", "v6only")
    out = []
    for ingress, kind in (("socks5", proxies.SOCKS5), ("http", proxies.HTTP)):
        r = m.road(kind, proxies.V4, klass=CLASS_ID)
        out.append(class_cell("no-v6-exit-%s" % ingress, r, "dual-only"))
        out.append(class_cell("no-v6-exit-%s-v6-destinations" % ingress, r, "h2-authority", unreachable=failing))
    return out
