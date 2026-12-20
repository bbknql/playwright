"""The double of the class ``proxy-given-by-name``: the proxy of the browser is given by the NAME of its gateway, a name that has several addresses, and not by an address; the four roads the other cells of that name do not walk.

WHAT THE CLASS IS. Real proxies are given to the browser as a host name, and the name of a gateway has several A records (``_dualstack_services.GATEWAY_HOST``: ``lab.GATEWAY_ADDRESSES``, ten of them, no AAAA; the proxy listens at every one of them at the one port,
``ProxyConfig.also_listen``). The product resolves that name itself and, behind SOCKS, tries the next address of the name only when the TCP connection to the previous one failed (the core, ``_proxy_addresses``). The one cell of the class
``gateway-name-has-several-addresses`` walks that path on a road that takes names only, with no UDP. This class walks it on the four roads where the name decides something else:

* ``by-name-socks5-udp``: SOCKS5 whose relay carries UDP coherently with the exit (``udp`` ``both``, exit ``v4``). The core's check of the relay compares addresses (the one the relay answers with, the ones of the name of the proxy), and with a name that has
  more than one address that comparison is the most fragile point of the launch. In the double the relay answers BND.ADDR with the local address of the control connection (``Proxy._socks5_associate``), that is, with the one address of the name the client connected to,
  and binds its relay socket there, so the reply of a datagram comes from the address the client sent it to.
* ``by-name-socks5-context``: the page loaded in a second context of the same browser (``SECOND_CONTEXT``) whose proxy is given to ``new_context(proxy=...)`` by name, and is NOT the proxy of the launch: the browser is launched through the HTTP road
  given by name and the second context goes through the SOCKS5 road given by name (``udp`` none, exit ``v4``). The proxy of a context is resolved by the core as the one of the launch is, and its exit is measured through it, but only when the endpoint of
  that proxy is not already in the cache of the browser: the core measures the exit of a context only for the first context with an endpoint, and the proxy of the launch is already there. A second context on the road of the launch is therefore never asked
  anything and proves nothing of how the proxy of a context is given; on another road the core must ask it, and the cell reads it (``_dualstack_matrix.verify_context_road``): the page of the context loads where retail loads it through that road
  (``Cell.ref_context_outcome``), the proxy of the context served a CONNECT to port 443 (the question of the exit) and one to the name of the page.
* ``by-name-http``: HTTP (an HTTP proxy, exit ``v4``), the road of the CONNECT through a proxy given by name.
* ``by-name-socks5-first-dead``: SOCKS5 (``udp`` none, exit ``v4``) whose proxy does NOT listen at the first address of the name: the namespace holds that address and nothing listens at it, so the TCP connection to it is refused at once (a reset: an event, neither a
  wait nor a black hole) and the browser must go on to the second address. It is the rule of the core (``_try_each_address``) that the next address is tried only when the TCP connection to the previous one failed, walked where it has to be walked: the first
  address fails and the second is the proxy.

THE DOUBLE. It has no rule of its own: it is the plain proxy of the road (``PROXY`` overrides nothing). The class is the road: ``Road.by_name`` makes both browsers, ours and retail Firefox, be given ``GATEWAY_HOST`` and never an address (``_dualstack_matrix._road_json``),
asks it of the resolver of the browser's machine (the trap of ``_dualstack_trap`` answers it) and has the proxy listen at all its addresses. Retail goes through the same double, and the cell is judged on the outcome (``_proxy_classes.class_cell``): the page loads where retail loads it. In the cell of the second context retail goes through the double of the road of the context too
(``Cell.ref_context_outcome``), and the page of the context is judged against that run.

WHEN THE RULE FIRED. ``rule_fired`` reads the log of the double of a leg. The browser is never told an address of the proxy, so a request that reached the double was resolved from the name; the rule fired when the double received what the road is for:
a CONNECT served (outcome ``ok``) to the name of the page, in every cell (``by-name-socks5-context`` too, on the road of the launch; the road of its second context has its own rule, ``context_rule_fired``: the same CONNECT in the double of that road, in the retail run through it);
in ``by-name-socks5-udp`` also an association accepted (``UDP_ASSOCIATE`` ``ok``) and a datagram carried to the site (``UDP`` ``out`` ``forwarded``): the relay the core checked is the one that carried its measurement of the UDP of the exit.

WHAT EACH CELL READS BESIDE THE OUTCOME. Every cell has the check ``name-address`` (``_dualstack_matrix.NAME_ADDRESS_CHECK``): at which of the ten addresses of the name each browser connected, ours and retail through the same double, and how many distinct
addresses that is, in the columns ``name.address`` (the indices in ``lab.GATEWAY_ADDRESSES``) and ``name.addresses``, and for the proxy of the second context of ``by-name-socks5-context`` in the same columns with the suffix ``.ctx:second-context``. The double writes the local
address of each connection it accepted in the records of the requests it served (``dialled``, ``_dualstack_proxies.Proxy``), so the addresses of ours include those the core asked its exit at as well as those of the engine, and a connection that sent no request leaves nothing. The same
addresses in both legs is no difference; different ones is a difference of the product, with both values; a leg with no connection is not measured, which is red.
THE FORM OF THE PAGE. Retail sends the page to the proxy by its NAME; a build of ours may send the address of the site instead. For the leg of ours the rule above therefore counts a CONNECT served to the name of the page or to an address of its site (the road given by name was used), and the
form is its own column, ``connect.form`` (``_dualstack_matrix.CONNECT_FORM_CHECK``, ``dual:name`` or ``dual:address``), ours against retail: a difference of the product with its signature (``connect.form ours=dual:address retail=dual:name``), never a broken control. The retail leg keeps the strict rule: its page by
name. The second context reads the same in ``connect.form.ctx:second-context``.

THE QUESTIONS FOR THE NAME. The same check reads, in the column ``name.questions``, how many questions of which type (``A:1,AAAA:1``) each browser put for the name of the gateway to the resolver of its own machine, ours against retail (``_dualstack_matrix.check_name_questions``): on Linux from the trap (one client, the records marked as the gateway's), on Windows from the lab's DNS cut by the client of the machine (``records_of_the_client``). The browser of ours and its core ask from the one address of the machine, so the questions of the core are counted with ours (the retail browser has no core). No question of ours is not measured (red); different counts or types are a difference with both readings. The cell with a second context on another road reads one column for the whole run: ours asks for the two roads in one browser, so it is read against the two retail runs summed.

The road has no catalogue entry of the study repository of its own: ``proxy-given-by-name`` is the id of a road variant that the cells of the matrix name (``Road.klass``), not a way a real proxy answers.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

if TYPE_CHECKING:
    from _dualstack_matrix import Cell, Road

#: The id of the class this module is the double of.
KLASS = "proxy-given-by-name"
#: The cells of the class, in the order of the risk (the comparison of the addresses of the relay, the proxy of a context, the plain HTTP proxy, the name whose first address is dead).
CELL_UDP, CELL_CONTEXT, CELL_HTTP, CELL_FIRST_DEAD = "by-name-socks5-udp", "by-name-socks5-context", "by-name-http", "by-name-socks5-first-dead"
#: The checks every cell of the class reads beside the outcome (``_dualstack_matrix.NAME_ADDRESS_CHECK`` and ``CONNECT_FORM_CHECK``, written here as they are in ``OUTCOME_CHECKS``: this module imports the matrix only inside its functions): the addresses of the name the browser connected at and the
#: questions it put for it, and the form the page was sent to the proxy in (its name or an address of its site).
CHECKS = ("exit-asked", "name-address", "connect-form")
WORKLOAD = "dual-only"
#: The fixed port of the lab's STUN at which the launch of ours measures the UDP of its exit in the cell with a relay, on Linux and on Windows (``Cell.exit_stun_ports``): the first of ``_dualstack_services.STUN_FIXED_PORTS``.
STUN_PORT = 3478


class _ProxyGivenByName(proxies.Proxy):
    """The plain proxy of the road. The class is the way the browser reaches it (by the name of the gateway, which has several addresses), and nothing in how the proxy answers: it overrides no point."""


PROXY = _ProxyGivenByName

_RETAIL_SENDS_NO_DATAGRAM = ("retail sends no datagram through the relay: the workload dual-only has no WebRTC (_dualstack_matrix.WORKLOADS['dual-only']['webrtc'] is None) and no visit looking for HTTP/3 (h3_visits 0, quic_road false for a reference "
                             "with a road), and the measurement of the UDP of the exit is the core's, which retail has not")
#: Retail sends the request of the rule in every cell but the one of the relay: its page is loaded through the proxy, which the double sees as a CONNECT to the name of the page.
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {CELL_UDP: {"retail": _RETAIL_SENDS_NO_DATAGRAM}}


def _page_connect(records: Sequence[Dict[str, Any]], by_address: bool = False) -> bool:
    """Whether the double served a CONNECT to the name of the page of the workload (``dual``): a record ``CONNECT`` with the outcome ``ok`` and ``target_kind`` ``name``. With ``by_address`` one served to an address of the site of the page (``lab.SITE4``, ``lab.SITE6``) counts too: the road
    given by name was used for the page, whatever form the browser sent the page in (the form is read by ``connect.form``, ours against retail)."""
    page = proxies.lab.NAMES["dual"].lower()
    site = (proxies.lab.SITE4, proxies.lab.SITE6)
    return any(r.get("command") == "CONNECT" and r.get("outcome") == proxies.OK and (
        (r.get("target_kind") == proxies.KIND_NAME and str(r.get("target") or "").lower().rstrip(".") == page)
        or (by_address and r.get("target_kind") != proxies.KIND_NAME and str(r.get("target") or "").strip("[]") in site)) for r in records)


def _addresses_of_the_name(records: Sequence[Dict[str, Any]]) -> List[int]:
    """The indices in ``lab.GATEWAY_ADDRESSES`` of the addresses of the name the records say a connection arrived at (``dialled``), sorted, distinct."""
    gateway = proxies.lab.GATEWAY_ADDRESSES
    return sorted({gateway.index(r["dialled"]) for r in records if r.get("dialled") in gateway})


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the double of the road of ``cell`` received, in the leg ``leg`` (``ours`` or ``retail``), what the road is for, else the text of what is missing. ``records`` are the records of that proxy for the road of the cell
    (``_dualstack_proxies.Proxy._record``). It says the truth of the records of a leg of ``LEGS_WITHOUT_THE_REQUEST`` too (there the text is the expected answer: the verification of the matrix reads None as a false declaration).

    The browser is given the name of the gateway and no address, so a request that reached the double came by an address of that name. ``by-name-socks5-udp``: an association accepted and a datagram carried to the site, and the CONNECT of the page; ``by-name-socks5-first-dead``: the CONNECT of the page, every request recorded at an address of
    the name that is not the first one (the one nothing listens at); the other cells: the CONNECT of the page."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    if cell.id not in (CELL_UDP, CELL_CONTEXT, CELL_HTTP, CELL_FIRST_DEAD):
        raise ValueError("rule_fired is the rule of the cells %s, not of %s" % (", ".join((CELL_UDP, CELL_CONTEXT, CELL_HTTP, CELL_FIRST_DEAD)), cell.id))
    missing: List[str] = []
    if cell.id == CELL_UDP:
        if not any(r.get("command") == "UDP_ASSOCIATE" and r.get("outcome") == proxies.OK for r in records):
            missing.append("no UDP ASSOCIATE accepted (outcome %s)" % proxies.OK)
        if not any(r.get("command") == "UDP" and r.get("direction") == "out" and r.get("outcome") == proxies.FORWARDED for r in records):
            missing.append("no datagram carried to the site (command UDP, direction out, outcome %s)" % proxies.FORWARDED)
    if cell.id == CELL_FIRST_DEAD:
        reached = _addresses_of_the_name(records)
        if not reached:
            missing.append("no request recorded with the address of the name it arrived at (dialled)")
        elif 0 in reached:
            missing.append("a connection accepted at the FIRST address of the name, which nothing listens at in this cell")
    if not _page_connect(records, by_address=leg == "ours"):
        missing.append("no CONNECT served (outcome %s) to the name of the page %s%s" % (proxies.OK, proxies.lab.NAMES["dual"], " or to an address of its site" if leg == "ours" else ""))
    if not missing:
        return None
    return "the double of the road given by name received, in the %s leg, " % leg + " and ".join(missing) + " (%d records)" % len(records)


def context_rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the double of the road of the second context of ``cell`` (``by-name-socks5-context``) received, in the leg ``leg``, what that road is for: a CONNECT served (outcome ``ok``) to the name of the page. ``records`` are the records of
    that proxy only (``proxy`` equal to the road of the context). The matrix reads it for the retail run through the road of the context (``_dualstack_matrix.verify_context_rule_fired``); ours is read by the columns of the context, as a difference."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    if cell.id != CELL_CONTEXT:
        raise ValueError("context_rule_fired is the rule of the second context of the cell %s, not of %s" % (CELL_CONTEXT, cell.id))
    if _page_connect(records):
        return None
    return "the double of the road of the second context received, in the %s leg, no CONNECT served (outcome %s) to the name of the page %s (%d records)" % (leg, proxies.OK, proxies.lab.NAMES["dual"], len(records))


def roads() -> Dict[str, "Road"]:
    """The road of each cell, given by name: ``by-name-socks5-udp`` SOCKS5 with a relay (``udp`` ``both``) and the exit ``v4``; ``by-name-socks5-context`` HTTP with the exit ``v4`` (the proxy of the launch: the road of
    ``by-name-http``, which is the same double; the road of its second context is ``context_road``); ``by-name-http`` HTTP with the exit ``v4``; ``by-name-socks5-first-dead`` SOCKS5 with ``udp`` none and the exit ``v4``, whose proxy does not listen at the first
    address of the name (``Road.first_dead``). None takes names only: the browser may send an address. Call it inside ``cells()`` or a test."""
    import _dualstack_matrix as m
    return {CELL_UDP: m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_BOTH, by_name=True, klass=KLASS),
            CELL_CONTEXT: m.road(proxies.HTTP, proxies.V4, by_name=True, klass=KLASS),
            CELL_HTTP: m.road(proxies.HTTP, proxies.V4, by_name=True, klass=KLASS),
            CELL_FIRST_DEAD: m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, by_name=True, first_dead=True, klass=KLASS)}


def context_road() -> "Road":
    """The road of the proxy of the second context of ``by-name-socks5-context``: SOCKS5 with ``udp`` ``none`` and the exit ``v4``, given by name, another proxy than the one of the launch (that road is the HTTP one). Call it inside ``cells()`` or a test."""
    import _dualstack_matrix as m
    return m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, by_name=True, klass=KLASS)


def cells() -> List["Cell"]:    # noqa: F821
    """The four cells of the class, each judged on the outcome against retail through the same double (``_proxy_classes.class_cell``). The first measures the UDP of the exit of ours at the lab's STUN (``exit_stun_ports``, so that Windows
    asks it too); the second is launched through the HTTP road and loads the page again in a second context of the same browser (``SECOND_CONTEXT``) through ANOTHER proxy, the SOCKS5 road (``context_road``), both given by name: the core
    measures the exit of a context only when its endpoint is not already in the cache of the browser, so the same road would ask the proxy of the context nothing. Retail through the road of the context is ``Cell.ref_context_outcome``; the page of
    the context is judged by columns of its own (``load.ctx:second-context/dual``, ``exit.asked.ctx:second-context``, ``connect.page.ctx:second-context``). Every cell reads, beside the outcome, the addresses of the name each browser connected at
    (``CHECKS``; the context cell reads those of its second context too); the last cell has no listener at the first address, so both browsers must fail there and go on to the second."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    by_cell = roads()
    udp = dataclasses.replace(class_cell(CELL_UDP, by_cell[CELL_UDP], WORKLOAD, CHECKS), exit_stun_ports=(STUN_PORT,))
    second = context_road()
    context = dataclasses.replace(class_cell(CELL_CONTEXT, by_cell[CELL_CONTEXT], WORKLOAD, CHECKS), contexts=(m.Context(m.SECOND_CONTEXT, second, tuple(m.reads_of(WORKLOAD))),),
                                  ref_context_outcome=m.retail_through(WORKLOAD, second))
    return [udp, context, class_cell(CELL_HTTP, by_cell[CELL_HTTP], WORKLOAD, CHECKS), class_cell(CELL_FIRST_DEAD, by_cell[CELL_FIRST_DEAD], WORKLOAD, CHECKS)]
