"""The double of the class ``socks-reply-4-to-connect-by-name-and-by-address``: a SOCKS5 proxy that takes a CONNECT by name and by address, has an exit with IPv4 only, and answers 0x04 (host unreachable) to the CONNECT of a destination it does not reach, whether the CONNECT names it or gives its address.

THE CASE (tf-crawl, 20/12, the proxy "ISP-A"): the proxy has no IPv6 at its exit, accepts names and IPv4 literals, and answers 0x04 to the CONNECT by name of a host its resolver does not reach and also to the CONNECT by address (the address that name resolves to, at 443 -> 0x04). The class is not in the catalogue of the classes of real proxies yet: its measure is that run, which the registry (``_proxy_classes``) names as its source.

WHAT RETAIL DOES (Firefox 159, ``socks5_remote_dns`` true: it sends the NAME, modules/libpref/init/StaticPrefList.yaml:16020-16022): 0x04 becomes ``PR_BAD_ADDRESS_ERROR`` (netwerk/socket/nsSOCKSIOLayer.cpp:937-939), which the socket transport maps to ``NS_ERROR_UNKNOWN_HOST``
(netwerk/base/nsSocketTransport2.cpp:237-238), which the docshell shows as the error page ``dnsNotFound`` (docshell/base/nsDocShell.cpp:3377-3385). So for retail a destination the proxy answers 0x04 to is a name that does not exist, whatever the name.

WHAT THE CELLS READ. Two destinations of the lab, one visit each (the workload ``v4only-nxdomain``): ``v4only``, a name of the zone that the DoH of the lab resolves to an IPv4 address of the site (``lab.SITE4``, an address of documentation that the double does not reach), and ``nxdomain``, a name the zone
does not have (NXDOMAIN). The double answers 0x04 to the CONNECT by name of each, and to the CONNECT to ``lab.SITE4``. The reading is the error of the navigation (``error:<type>``) in ours and in retail through the SAME double, for each destination (``_dualstack_matrix.NAVIGATION_ERROR_CHECK``, the column
``navigation.error.<dest>``). The expected reading is ``error:dnsNotFound`` in both legs. THE CELLS DECLARE NO DIFFERENCE: a cell whose ours reads another error (for the road by addresses it was ``connectionFailure`` in the run of tf-crawl) is red, and that is the defect the cell is there to show.

* ``socks5-unreachable-by-address``: the road by addresses (the double takes addresses, so the core measures "address accepted" and chooses addresses at the birth of the road: the CONNECT of ``v4only`` carries the address the DoH gave, netwerk/protocol/http/StealthConnectTarget.cpp:353-366). Retail sends the name.
* ``socks5-unreachable-by-name``: the same double on the road that refuses addresses with 0x02 (``Road.names_only``), so the core chooses names and the CONNECT carries the name, as retail's does.

THE RULE. Fixed and declared, never random. ``decide_connect`` answers ``proxies.reply_after(REPLY_CODE)`` at once (no wait, no clock) to the CONNECT by name to ``unreachable_names()`` and to the CONNECT to ``unreachable_addresses()``, at any port, in SOCKS5 only; every other CONNECT is served as the plain proxy does (the questions of the exit, the tunnel to the
DoH, the page of any other site). The names and the address are read from the lab (``lab.NAMES``, ``lab.NXDOMAIN_NAME``, ``lab.SITE4``), never typed here.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

if TYPE_CHECKING:
    from _dualstack_matrix import Cell, Road

#: The id of the class this module is the double of (a class of the lab: tf-crawl 20/12, no file of the catalogue yet).
KLASS = "socks-reply-4-to-connect-by-name-and-by-address"
BY_ADDRESS_CELL = "socks5-unreachable-by-address"
BY_NAME_CELL = "socks5-unreachable-by-name"
WORKLOAD = "v4only-nxdomain"
#: The destinations of the workload that the double does not reach (``Cell.unreachable``), in the order of the workload.
UNREACHABLE = ("v4only", "nxdomain")

#: The SOCKS5 reply of the class: 4, host unreachable (nsSOCKSIOLayer.cpp:937-939 reads it as ``PR_BAD_ADDRESS_ERROR``).
REPLY_CODE = 4


def _normal(name: str) -> str:
    return name.strip().rstrip(".").lower()


def unreachable_names() -> Tuple[str, ...]:
    """The names the double answers 0x04 to, lower case: the name of the zone that leads to the address of the site (``v4only``) and the name the zone does not have (``lab.NXDOMAIN_NAME``)."""
    return (_normal(proxies.lab.NAMES["v4only"]), _normal(proxies.lab.NXDOMAIN_NAME))


def unreachable_addresses() -> Tuple[str, ...]:
    """The addresses the double answers 0x04 to: the one the zone gives ``v4only`` (``lab.SITE4``)."""
    return (proxies.lab.SITE4,)


class Unreachable(proxies.Proxy):
    """A SOCKS5 proxy that answers ``REPLY_CODE`` at once to the CONNECT by name to ``unreachable_names()`` and the CONNECT to ``unreachable_addresses()`` (at any port), and serves every other CONNECT as the plain proxy does. A proxy of this class that is not SOCKS5 refuses nothing."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if self.config.kind == proxies.SOCKS5:
            if family is None and _normal(host) in unreachable_names():
                return proxies.reply_after(REPLY_CODE)
            if family == 4 and host in unreachable_addresses():
                return proxies.reply_after(REPLY_CODE)
        return super().decide_connect(host, port, family, order)


PROXY = Unreachable

#: Both legs send the request of the rule in both cells: retail sends the name, ours the name (``socks5-unreachable-by-name``) or the address (``socks5-unreachable-by-address``, which ``rule_fired`` asks for).
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {}


def _answered(r: Dict[str, Any]) -> bool:
    return r.get("command") == "CONNECT" and r.get("outcome") == proxies.SCRIPTED_REPLY and r.get("code") == REPLY_CODE


def _by_name(r: Dict[str, Any]) -> bool:
    return _answered(r) and r.get("target_kind") == proxies.KIND_NAME and _normal(str(r.get("target") or "")) in unreachable_names()


def _by_address(r: Dict[str, Any]) -> bool:
    return _answered(r) and r.get("target_kind") != proxies.KIND_NAME and str(r.get("target") or "").strip("[]") in unreachable_addresses()


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the rule of the class fired in the leg ``leg`` (``ours`` or ``retail``) of ``cell``, else the text of what is missing. ``records`` are the records of the double of the road of the cell in that leg (``_dualstack_proxies.Proxy._record``).
    The rule fired when a CONNECT was answered 0x04 (``scripted_reply``, code 4) in the form the leg sends: the NAME of ``v4only`` or of ``nxdomain`` for retail and for ours on the road by names, and for ours on the road by addresses (``socks5-unreachable-by-address``) the ADDRESS of the site, which
    is the form the cell is made to read: ours on that road that sent a name would be green for nothing."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    if cell.id not in (BY_ADDRESS_CELL, BY_NAME_CELL):
        raise ValueError("rule_fired is the rule of the cells %s and %s, not of %s" % (BY_ADDRESS_CELL, BY_NAME_CELL, cell.id))
    by_address = cell.id == BY_ADDRESS_CELL and leg == "ours"
    if any((_by_address if by_address else _by_name)(r) for r in records):
        return None
    return ("the double of the class %s answered, in the %s leg of the cell %s, no CONNECT %s with reply %d (scripted_reply) among %d records" %
            (KLASS, leg, cell.id, "to the address of the site" if by_address else "by name to a name it does not reach", REPLY_CODE, len(records)))


def road(names_only: bool = False) -> "Road":
    """The road of the cells: SOCKS5, exit ``v4``, no UDP relay, the class ``KLASS``. With ``names_only`` the double refuses the CONNECT to an address (the core chooses names); without, it takes addresses and names (the core chooses addresses). Call it inside ``cells()`` or a test."""
    import _dualstack_matrix as m
    return m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, names_only=names_only, klass=KLASS)


def cells() -> List["Cell"]:    # noqa: F821
    """The two cells of the class, the same workload and the same reading (``navigation-error`` on the two unreachable destinations), on the two roads the core chooses at the birth of the road: addresses (the double takes them) and names (the double refuses addresses)."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    checks = ("exit-asked", m.NAVIGATION_ERROR_CHECK)
    return [class_cell(BY_ADDRESS_CELL, road(), WORKLOAD, checks=checks, unreachable=UNREACHABLE),
            class_cell(BY_NAME_CELL, road(names_only=True), WORKLOAD, checks=checks, unreachable=UNREACHABLE)]
