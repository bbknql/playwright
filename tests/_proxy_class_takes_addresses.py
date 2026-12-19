"""The double of the class ``socks5-takes-addresses``: a plain SOCKS5 proxy that ACCEPTS a CONNECT by address as well as by name, and the cell that reads, site by site, whether each CONNECT to a site of the page names the site or gives an address of it.

WHAT THE CLASS IS. The proxies that take addresses and names are the ones that serve a CONNECT whatever the form of its destination (the catalogue's ``accepts-connect-by-address-and-name``); the proxy that takes names only is the other class (``refuses-connect-to-address-accepts-name``, the cells of ``_names_only_cells``).
Behind the first the browser may send what it likes, and what it sends is the question of the cell: retail Firefox sends the NAME of a site that has one (``network.proxy.socks5_remote_dns`` true, modules/libpref/init/StaticPrefList.yaml:16020-16022; netwerk/base/nsProtocolProxyService.cpp:2135-2139, which
leaves the name to the proxy), and the ADDRESS for a destination that is a literal. Ours is on the road by addresses (the road of every cell of the matrix that is not ``names_only``, ``by_name`` or declared otherwise): it resolves the name itself and sends the proxy the address of each site that has a name, and the address of a literal. So the two
send the same CONNECT for a literal and different ones for each name; the difference is one, with one signature (``connect.form ours=... retail=...``), and the file of known differences declares it only once a run has read that signature (stock-test: tests/test_dualstack_matrix_e2e.py::test_every_cell_reads_what_retail_reads_or_its_difference_is_declared).

THE DOUBLE. It has no rule of its own: it is the plain proxy of the road (``PROXY`` overrides nothing), which serves every CONNECT, by name and by address, as the proxy of the catalogue does. The class is the road: SOCKS5, exit ``v4``, no UDP relay, neither ``names_only`` nor ``by_name``
(``Road.klass`` only, ``_dualstack_matrix.road``). Retail goes through the same double and the cell is judged on the outcome (``_proxy_classes.class_cell``): the three pages load where retail loads them.

THE CELL. ``socks5-takes-addresses-form`` loads three destinations of the lab, one visit each (the workload ``dual-v4only-lit4``: the dual name, the name that leads to IPv4 only, and the IPv4 literal of the site) and reads ``connect.form`` (``_dualstack_matrix.CONNECT_FORM_CHECK``): for each destination, in alphabetical order, ``name`` or ``address``
(``dual:address,lit4:address,v4only:address`` for ours, ``dual:name,lit4:address,v4only:name`` for retail). Expected: those two readings; the cell is red (``differs``) until the file of known differences declares the signature a run read, and green only then, or when the two legs agree. WHAT THE RECORDS CAN TELL APART is in ``_dualstack_matrix.connect_form_reading``:
a CONNECT by name says its site, a CONNECT by address does not (the three destinations lead to the same address), so a destination that is a name reads ``name`` when the double received a CONNECT by its name and ``address`` otherwise, and a literal reads ``address``. A leg that has no CONNECT to the site is not measured (red).

The road has no catalogue entry of the study repository of its own: ``socks5-takes-addresses`` is the id of a road variant that the cell of the matrix names (``Road.klass``), as ``proxy-given-by-name`` is.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

if TYPE_CHECKING:
    from _dualstack_matrix import Cell, Road

#: The id of the class this module is the double of.
KLASS = "socks5-takes-addresses"
CELL_ID = "socks5-takes-addresses-form"
WORKLOAD = "dual-v4only-lit4"


class _TakesAddresses(proxies.Proxy):
    """The plain proxy of the road. The class is that the proxy takes an address as it takes a name, and nothing in how it answers: it overrides no point."""


PROXY = _TakesAddresses

#: Both legs send the request of the rule: a page loaded through the proxy is a CONNECT to its site, by name or by address, in ours and in retail.
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {}


def _site_connect(records: Sequence[Dict[str, Any]]) -> bool:
    """Whether the double served (outcome ``ok``) a CONNECT to a site of the workload: to one of the names of the lab's zone (``lab.NAMES``) or to an address of the site (``lab.SITE4``, ``lab.SITE6``)."""
    names = {name.lower() for name in proxies.lab.NAMES.values()}
    addresses = {proxies.lab.SITE4, proxies.lab.SITE6}
    for r in records:
        if r.get("command") != "CONNECT" or r.get("outcome") != proxies.OK:
            continue
        target = str(r.get("target") or "").strip("[]").lower().rstrip(".")
        if (r.get("target_kind") == proxies.KIND_NAME and target in names) or (r.get("target_kind") != proxies.KIND_NAME and target in addresses):
            return True
    return False


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the double of the road of ``cell`` served, in the leg ``leg`` (``ours`` or ``retail``), a CONNECT to a site of the page (outcome ``ok``), else the text of what is missing. ``records`` are the records of that proxy for the road of the cell
    (``_dualstack_proxies.Proxy._record``). The port is not read: the cell reads the site's port itself (``connect.form`` takes only the CONNECTs at ``ports.site``); the rule only asks that the double carried a page."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    if cell.id != CELL_ID:
        raise ValueError("rule_fired is the rule of the cell %s, not of %s" % (CELL_ID, cell.id))
    if _site_connect(records):
        return None
    return "the double of the road that takes addresses received, in the %s leg, no CONNECT served (outcome %s) to a site of the page (%d records)" % (leg, proxies.OK, len(records))


def road() -> "Road":
    """The road of the cell: SOCKS5, exit ``v4``, no UDP relay, the class ``KLASS``; neither ``names_only`` nor ``by_name``, so ours is on the road by addresses. Call it inside ``cells()`` or a test."""
    import _dualstack_matrix as m
    return m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, klass=KLASS)


def cells() -> List["Cell"]:    # noqa: F821
    """The one cell of the class, judged on the outcome against retail through the same double and read on ``connect.form``. ``exit-asked`` stays: ours measures its exit through the proxy as in every cell of a class."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell(CELL_ID, road(), WORKLOAD, checks=("exit-asked", m.CONNECT_FORM_CHECK))]
