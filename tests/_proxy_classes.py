"""The classes of real proxies, each with its double in the dual-stack lab: the registry, and the contract for the module of a class.

A CLASS is a way a real proxy answers that the catalogue of proxy classes holds as a file ``classes/<id>.json`` (the id is the name of the file). The registry ``CLASSES`` below has every id of the catalogue, and for each
exactly one of four things (``ClassEntry``; ``pending`` is the state of a class whose double is not written yet):

* ``module``: the class has a double, in the module ``tests/<module>.py`` (the modules ``_proxy_class_<slug>``); a module serves one id or several.
* ``reason``: the class has no double, and the text says why (a class the lab cannot reproduce, or one whose measure is not complete).
* ``covered_by``: a cell of the matrix already measures the class, with the double the lab already has (the ids of the cells, which must exist).
* ``pending``: no double yet (``module`` names the module still to be written, or ``note`` says why no cell judges the class against retail through the same double). It is not a class less: the cells of a pending class
  are not in the matrix, and a pending class is allowed only with its reason written in ``note`` (``tests/test_proxy_classes.py``): the pending classes are the list of what is not measured, which blocks the publication from the sheet of the release, not the verdict of a round. A registered module that is NOT pending and is missing is an error everywhere.

A road of the matrix that has a class (``Road.klass`` of ``_dualstack_matrix``, ``road(..., klass=<id>)``) becomes ``klass`` of the proxy's configuration (``ProxyConfig.klass``), and the process of the doubles builds the
proxy from the class of the module (``proxy_class``, through ``_dualstack_proxies.proxy_type``). The cells of a module are in the matrix (``_dualstack_matrix.CELL_MODULES`` names the module, ``cells_catalogue`` takes its ``cells()`` and ``check_cells`` checks them). A module that is registered and is
missing is an error in both, never a class or a cell less.

THE CONTRACT OF A MODULE ``tests/_proxy_class_<slug>.py``

A module is written by whoever writes the class, and touches no file of the infrastructure (this one, ``_dualstack_proxies``, ``_dualstack_matrix``) but the one line that names it in ``_dualstack_matrix.CELL_MODULES``, and the
class's own entry here (with its ``sometimes``, the one place that text lives: the module does not repeat it). It has two names at the top level:

* ``PROXY``: a subclass of ``_dualstack_proxies.Proxy``. It overrides the points below and nothing else: every other point does what the proxy does without a class. A module of several ids has ONE ``PROXY``, which
  reads ``self.config.klass`` to know which class of the module it is.
* ``cells()``: the list of ``Cell`` of the class, at least one for each id of the module (see THE CELLS).

The process of the doubles imports the module to get ``PROXY``, and that process loads the lab's modules as little as it can: the module imports ``_dualstack_proxies`` at the top and ``_dualstack_matrix`` (and
``_proxy_classes.class_cell``) INSIDE ``cells()`` only.

The points of ``Proxy`` that a class overrides (all in ``tests/_dualstack_proxies.py``; the docstring of each says what it does by default):

* ``socks5_negotiate(self, conn) -> bool``: the SOCKS5 greeting and the authentication, before the request. True: the request follows. Call ``super().socks5_negotiate(conn)`` for what is not the class's.
* ``decide_connect(self, host, port, family, order) -> ConnectDecision``: what to do with a CONNECT (SOCKS5 and HTTP/1.1) before answering. ``host``: the name or the address written by the client; ``family``: 4 or 6
  for an address, None for a name; ``order``: 1, 2, 3... for the CONNECTs that reach this point on this proxy. Return ``serve_after(ms)`` (the default is ``SERVE_NOW``: serve at once), ``reply_after(code, ms)``
  (a SOCKS5 REP or an HTTP status, nothing is tunnelled) or ``hold_until_closed()`` (no answer at all). The wait runs in the thread of the connection and ends when the proxy closes.
* ``open_upstream(self, family, address, port) -> socket`` and ``exit_source(self, family, address, port) -> Optional[str]``: the socket towards the site, and the local address it leaves from (None: the system
  chooses). ``exit_source`` is the usual point; ``open_upstream`` is for a class that has to change the socket itself. An ``OSError`` is a failed try.
* ``decide_associate(self) -> Optional[int]``: what to do with a SOCKS5 UDP ASSOCIATE before the ``udp`` mode of the road acts on it. None (the default) is what the mode does; an int from 1 to 8 is the REP of a refusal the class makes whatever
  the mode is (the record is ``udp_refused`` with ``code``). A class that accepts the association and relays nothing does not use it: it leaves the mode ``both`` and drops every datagram in ``udp_forwards``.
* ``udp_forwards(self, host, port, family) -> bool``: whether the UDP relay forwards the datagram addressed to ``host``:``port``. False drops it (the record says ``dropped_class``).
* ``request_headers(self, method, target, headers) -> list of (name, value)``: the header lines the proxy writes to the site for a request of the absolute form, in the order it writes them.
* ``relay_response(self, conn, upstream) -> None``: carries the site's answer to the client for a request of the absolute form: the head, its order and its lines, the form of the body (chunked or with
  ``Content-Length``).
* ``reset_state(self) -> None``: a class that keeps a state between the connections it serves (a count, a set of destinations already seen) puts it back to what a new instance has; the lab calls it at the birth of
  every browser run, so each run meets the class as the first one does (the same rule, the same order). Take the lock the module already uses for that state. A class without a state does not override it.

SOCKS4 and the HTTP/2 CONNECT have no point of decision: a class that needs one adds it to ``Proxy`` first, with a default that does what the proxy did, and a test of that default.

THE ROAD. A class has a road: ``road(kind, policy, udp, names_only=..., by_name=..., klass=<id>)`` of ``_dualstack_matrix`` with the kind and the options the real proxies of the class have (the catalogue says the ingress, ``seen[].ingress``).
``by_name`` gives the proxy to the browser, ours and retail, by the name of a gateway that has several addresses (``_dualstack_services.GATEWAY_HOST``) and not by an address.
The class is part of the name of the road, so the double is a proxy of its own.

THE CELLS. A cell of a class is made as the cells of the proxy that takes names only (``_names_only_cells``): ours loads the workload through the road; retail loads it through THE SAME road, that is, through the same
double (``Cell.ref_outcome = Reference("clipx", workload, road=road)``); the cell is judged on the outcome first (``judge_outcome``): ours must load what retail loads through the double and fail where retail fails; when
that is green the readings are compared with the home line of the road (``ref_family``, ``ref_udp``). ``class_cell(cell_id, road, workload, ...)`` below makes the cell with that schema; a module may build the
``Cell`` itself with the same fields. Every cell of a module has ``road.klass`` equal to one of the ids of the module, and a ``ref_outcome`` through the same road: ``check_cells`` refuses the module that has not.

THE WAITS. An answer that comes after a time is a DATUM OF THE CLASS, written in the module as a constant next to the point that uses it, with the field of the entry of the catalogue it comes from in the comment:
``REPLY_AFTER_MS = 3050      # classes/<id>.json, response.refuses.after_ms.median`` (the value is the MEDIAN of the field of the entry, the same rule in every module; or ``response.slow_accept_ms`` for a CONNECT accepted late, ``response.holds`` for one that is never answered). A wait is never a
wait of the test: a test or a cell never sleeps to give the double time, and never reads a clock. And no assertion is about seconds: the verdict of a cell is what retail does through the same double (the outcome
of ours against the outcome of retail), and a test of a double asserts what it answered (the code, the order, the record), never how long it took.
"""
from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

if TYPE_CHECKING:      # the matrix imports this module inside its functions, and this one imports the matrix inside its own: no cycle at the top
    from _dualstack_matrix import Cell, Road


#: The ``group`` of the cells of the classes.
GROUP = "proxy-class"


class MissingClassModule(ImportError):
    """A class of the registry has a module that does not exist: the class is not a class less, it is an error."""


@dataclass(frozen=True)
class ClassEntry:
    """What the lab does with one class of the catalogue: exactly one of ``module``, ``reason`` or ``covered_by``, or ``pending`` (no double yet: ``module`` may name the one to be written, ``note`` says what is missing)."""
    id: str
    module: Optional[str] = None
    reason: Optional[str] = None
    covered_by: Tuple[str, ...] = ()
    pending: bool = False
    #: For ``covered_by`` and ``pending``: where the correspondence was read, or what is missing.
    note: str = ""
    #: How a fixed rule of the double (by name or by order number, never random) stands for the "sometimes" seen on the real proxy of the class. Required for the classes that were seen to answer differently from one
    #: time to the next (``test_proxy_classes``).
    sometimes: str = ""

    def __post_init__(self) -> None:
        if self.pending:
            if self.reason or self.covered_by:
                raise ValueError("the class %s is pending: it has no reason and no covered_by, only a module still to be written or a note" % self.id)
            if not self.note:
                raise ValueError("the class %s is pending with no note: a pending class is allowed only with its reason written (it is in the list of what is not measured, which blocks the publication from the sheet of the release)" % self.id)
        else:
            given = [name for name, value in (("module", self.module), ("reason", self.reason), ("covered_by", self.covered_by)) if value]
            if len(given) != 1:
                raise ValueError("the class %s must have exactly one of module, reason and covered_by (or be pending), it has %s" % (self.id, ", ".join(given) or "none"))
        if self.module is not None and not self.module.startswith("_proxy_class_"):
            raise ValueError("the module of the class %s is named _proxy_class_<slug>, got %r" % (self.id, self.module))


def _plain_cells(policy: str) -> Tuple[str, ...]:
    """The cells ``proxy-<kind>-<policy>`` of the plain proxies (``_dualstack_matrix._proxy_cells``): the ones that tunnel to a name and to an address with an exit that has both families."""
    return tuple("proxy-%s-%s" % (kind, policy) for kind in ("http", "https", "socks5-both", "socks5-v4", "socks5-none", "socks4"))


NAMES_ONLY_CELLS = ("socks5-names-only", "http-names-only", "names-only-literal")

_NOT_COMPLETE = "to be remeasured: the bytes of the unexpected datagram were not stored"
_NOT_FIXED = "not reproducible in the lab: the family of a name changes from one round to the next by itself, and a double's policy is fixed"
_NOT_LOCAL = "not reproducible in the lab: the lab has one local resolver, not a resolver in another country than the exit"

#: Every class of the catalogue (``classes/*.json`` on main of the study repository: 29 files), in the order of the catalogue. ``tests/test_proxy_classes.py`` holds the list of the ids and refuses an id that is not in it or one that is missing. ``sometimes`` (the one place that says
#: how a fixed rule of the double stands for the "sometimes" of the real proxy) is filled for the classes whose double is written; the pending ones of ``test_proxy_classes.SOMETIMES_IDS`` have none yet, and are red
#: for being pending.
CLASSES: Dict[str, ClassEntry] = {entry.id: entry for entry in (
    ClassEntry("accepts-connect-after-about-five-seconds", module="_proxy_class_connect_5s",
               sometimes="The real proxy accepted late 66 of 345 CONNECTs (5 of 12 probes of the census, 2 of 13 CONNECTs of one page load), with no pattern worked out; the double delays the FIRST CONNECT to each of a fixed set of forms "
                         "(the DoH by name and by address, the name of the page, and the first other name) and serves every other CONNECT at once, so the same CONNECTs wait in every run and the late ones are never drawn at random. "
                         "What the cell judges is what the product does when some of its questions through the proxy come after the core's timeout and the others do not, against retail through the same double."),
    ClassEntry("accepts-connect-by-address-and-name", covered_by=_plain_cells("v4first") + _plain_cells("v6first"),
               note="the plain proxy tunnels to an IPv4 address and to a name (tests/_dualstack_proxies.py, Proxy._dial); the cells are those of the roads that have both families, on 443; the port 80 of the class is accepts-connect-to-port-80"),
    ClassEntry("accepts-connect-to-port-80", pending=True, note="no cell judges it against retail through the same double: the plain proxy serves a CONNECT to any port (_connect_port_refused), but the workloads of the matrix visit 443 and none does a CONNECT to port 80; outside the matrix the core has a test double with a port 80 switch (tests/_tunnel_lab.py of its branch)"),
    ClassEntry("accepts-udp-associate-returns-no-datagram", module="_proxy_class_udp_associate"),
    ClassEntry("dual-stack-name-family-varies", reason=_NOT_FIXED),
    ClassEntry("dual-stack-name-resolves-to-ipv4", covered_by=_plain_cells("v4first"), note="the policy v4first of the plain proxy: a name with A and AAAA arrives in IPv4 (tests/_dualstack_proxies.py, order)"),
    ClassEntry("dual-stack-name-resolves-to-ipv6", covered_by=_plain_cells("v6first"), note="the policy v6first of the plain proxy: a name with A and AAAA arrives in IPv6 (tests/_dualstack_proxies.py, order)"),
    ClassEntry("exit-changes-every-connection-without-session", module="_proxy_class_exit_rotates"),
    ClassEntry("exit-changes-inside-session", module="_proxy_class_exit_rotates",
               sometimes="On the real session the exit measured twice in one run differed in 4 of 8 runs (3 to 5 of 8 on the entries and cores seen) and was the same in the others; the double changes the exit after the first connection to each destination, "
                         "and the core's probes of its launch (three IPv4 probes by name, and the lab zone maps all echo names to one address) and its check of the exit at the first page both connect to the same destinations, so EVERY run "
                         "meets a changed exit, and the runs that keep their exit are the plain proxy's fixed exit, which this class does not do. Nothing is random."),
    ClassEntry("exit-without-ipv6-family", module="_proxy_class_no_v6_exit"),
    ClassEntry("fails-sometimes-inside-session", module="_proxy_class_fails_sometimes", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("fixed-exit-without-session-parameter", covered_by=("proxy-socks5-both-v4", "proxy-socks5-v4-v4", "proxy-socks5-none-v4"), note="the plain proxy has one exit and no session parameter (tests/_dualstack_proxies.py, Proxy.exit_source returns None): the double of the class is the plain SOCKS5 proxy with the exit v4 (classes/fixed-exit-without-session-parameter.json, double.today.reproduces, missing null)"),
    ClassEntry("gateway-name-has-several-addresses", module="_proxy_class_several_addresses"),
    ClassEntry("http-407-connection-close-without-credentials", pending=True,
               note="no cell can judge it against retail through the same double: the retail run of the lab cannot be given a proxy that asks for credentials (tests/_dualstack_cells.py, retail_road_prefs raises RoadUnsupported); "
                    "the way retail answers a 407 is a decision still to be taken"),
    ClassEntry("http-454-to-ipv6-literal", module="_proxy_class_http454",
               sometimes="The real gateway answered 454 to 5 of 5 CONNECTs to an IPv6 literal of the transparent run of the product (the 21 CONNECTs to an IPv4 literal or by name were tunnelled), to 1 of 14 of an earlier run and to 1 of 2 "
                         "probes of the census, with no pattern worked out; the double fixes the session where all are refused: EVERY CONNECT to an IPv6 literal at port 80 or 443 (and to the lab's address of the page, whose port stands for the "
                         "443 of the page) gets 454 after the wait, and a name, an IPv4 literal and any other port are tunnelled at once, so retail, which asks for names, loads through the double and the CONNECTs that fail are the ones the "
                         "product sends by address. What the cell judges is what the product does when every CONNECT it sends to an IPv6 address is refused with 454 on a gateway whose exit has both families, against retail through the same "
                         "double. Nothing is random and the double keeps no state."),
    ClassEntry("http-522-after-three-seconds-to-connect-by-name", module="_proxy_class_522_late",
               sometimes="The real proxy answered 522 for 11 of the 13 names the browser asked and tunnelled the other two; the double answers 522 for exactly one name, the host of the chain that signs the Remote Settings collections, on "
                         "every CONNECT to it, and tunnels every other name, so the same name fails in every run and the failing set is never drawn at random. What the cell judges is that the page the proxy does tunnel loads "
                         "as it does for retail when a name the browser asks in the background is answered late with 522."),
    ClassEntry("http-525-after-about-ten-seconds", module="_proxy_class_http525",
               sometimes="The real gateway answered 525 after about ten seconds to 10 of the 12 CONNECTs of the IPv4 family (addresses and IPv4-only names, ports 80 and 443) in 1 of 3 sessions, served the other two with 200 (after 2181 ms "
                         "and after 8223 ms, both by an IPv4 literal at port 443) and answered all of them with 200 in the other two sessions. The double fixes it by the kind of destination and by order instead of drawing it: every CONNECT to an "
                         "IPv4-only name and every IPv4 literal at port 80 gets 525 after the wait; the first two IPv4 literals at port 443 of each run (the order is counted by the proxy and put back by reset_state) are served after the "
                         "two waits of the entry; every later one gets 525; every IPv6 destination gets 400 after about three seconds, as in every session of the entry; a name with both families (the page, the hosts of the browser's own "
                         "services, which retail asks and the entry served with 200) and any other port are served at once, so retail loads through the double and the CONNECTs that wait are the ones the product's measurement of its exit sends. "
                         "The sessions in which the entry served everything with 200 are the plain proxy's, which this class does not do. Nothing is random."),
    ClassEntry("ipv6-literal-fails-name-works", module="_proxy_class_v6_literal", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("refuses-connect-to-address-accepts-name", covered_by=NAMES_ONLY_CELLS, note="the proxy that takes names only: reply 2 or 403 for an address, a tunnel for a name (tests/_dualstack_matrix.py, _names_only_cells)"),
    ClassEntry("refuses-udp-associate", module="_proxy_class_udp_associate"),
    ClassEntry("resolves-names-at-resolver-in-another-country", reason=_NOT_LOCAL),
    ClassEntry("response-chunked-to-content-length", module="_proxy_class_headers", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("response-headers-reordered", module="_proxy_class_headers", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("rewrites-request-headers-absolute-form", module="_proxy_class_headers", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("socks-reply-4-after-three-seconds-to-connect-by-name", module="_proxy_class_reply4_late",
               sometimes="The real entries answered 4 for only some of their CONNECTs by name (14 of 24 in one measure, 1 of 26 in the other) and tunnelled the rest, the page included; which names failed was not the same on the two entries. "
                         "The double fixes the choice by name instead of drawing it: always the same names get reply 4 after the wait (Firefox's own hosts of the lab and the first name the core asks at its start), and every other name, "
                         "the page's included, is tunnelled at once."),
    ClassEntry("socks-reply-unanswered-within-three-seconds", module="_proxy_class_unanswered",
               sometimes="On the real entries a share of the attempts got no answer, in every form and with no run in which every attempt was lost (143 of 634 attempts on one entry), so the same destination was answered on another attempt. "
                         "The double holds the first CONNECT to each destination and the greeting of the second connection, and serves every other attempt: no attempt is unanswered twice, and nothing is random."),
    ClassEntry("udp-carries-every-port", module="_proxy_class_udp_every_port", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("udp-only-to-port-443", module="_proxy_class_udp_443", pending=True, note="not measured in this release: the class is not on the path the release changes, and its double is written for the next one; until then it is in the list of what is not measured"),
    ClassEntry("udp-returns-unexpected-datagram", reason=_NOT_COMPLETE),
)}


def entry_of(klass: str) -> ClassEntry:
    """The entry of the class ``klass``; an id that is not in the catalogue is an error that names it."""
    try:
        return CLASSES[klass]
    except KeyError:
        raise KeyError("no class %r in the registry of the classes of proxies (tests/_proxy_classes.py)" % klass) from None


def modules() -> Dict[str, Tuple[str, ...]]:
    """The module of each double that is written and the ids it serves, in the order of the registry. A pending class is left out: its module is still to be written (``pending_ids``)."""
    found: Dict[str, List[str]] = {}
    for entry in CLASSES.values():
        if entry.module is not None and not entry.pending:
            found.setdefault(entry.module, []).append(entry.id)
    return {name: tuple(ids) for name, ids in found.items()}


def load_module(name: str):
    """Import the module of a class. A module that does not exist is a ``MissingClassModule`` that names it; an error inside the module (a missing import of its own) is its own error, never taken for a missing module."""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as failure:
        if failure.name == name:
            raise MissingClassModule("the module tests/%s.py does not exist, and tests/_proxy_classes.py (CLASSES) or tests/_dualstack_matrix.py (CELL_MODULES) names it: write it, or take it out of the list that names it" % name) from None
        raise


def proxy_class(klass: str) -> type:
    """The subclass of ``Proxy`` that is the double of the class ``klass``: the ``PROXY`` of its module. A class with no module (a reason, cells that already exist, or nothing yet) has no double: an error."""
    entry = entry_of(klass)
    if entry.module is None or entry.pending:
        why = "no double yet: " + (entry.note or entry.module) if entry.pending else entry.reason if entry.reason else "covered by the cells " + ", ".join(entry.covered_by)
        raise ValueError("the class %s has no double of its own (%s)" % (klass, why))
    module = load_module(entry.module)
    proxy = getattr(module, "PROXY", None)
    if not (isinstance(proxy, type) and issubclass(proxy, proxies.Proxy) and proxy is not proxies.Proxy):
        raise TypeError("PROXY of %s must be a subclass of _dualstack_proxies.Proxy, got %r" % (entry.module, proxy))
    return proxy


def check_cells(name: str, found: List["Cell"]) -> List["Cell"]:
    """The cells ``found`` that the module ``name`` (an entry of ``_dualstack_matrix.CELL_MODULES``) brought, checked when the registry holds the module: each cell has a road of one of the module's classes and a ``ref_outcome``
    through its own road, and every class of the module has a cell; one that is not so is an error that names it. A module the registry does not hold (another coordinator's) is not checked here and its cells are returned as they are."""
    ids = modules().get(name)
    if ids is None:
        return found
    for cell in found:
        if cell.road is None or cell.road.klass not in ids:
            raise ValueError("the cell %s of %s has the road %s, whose class is not one of %s" % (cell.id, name, cell.road.name if cell.road is not None else None, ", ".join(ids)))
        if cell.ref_outcome is None or cell.ref_outcome.road != cell.road:
            raise ValueError("the cell %s of %s has no ref_outcome through its own road: retail must pass through the same double" % (cell.id, name))
    missing = [klass for klass in ids if not any(cell.road.klass == klass for cell in found)]
    if missing:
        raise ValueError("%s has no cell for the class %s" % (name, ", ".join(missing)))
    return found


def class_cell(cell_id: str, r: "Road", workload: str = "dual-only", checks: Tuple[str, ...] = ("exit-asked",), unreachable: Tuple[str, ...] = ()) -> "Cell":
    """The cell of a class, with the schema of ``_names_only_cells``: ours through the road ``r``, the outcome judged against retail through THE SAME road (``ref_outcome``), the readings against the home line of the road
    (``ref_family``, ``ref_udp``, ``road_expects_v6``). ``r.klass`` must be set. ``checks`` and ``unreachable`` are those of ``Cell`` (``exit-asked`` reads the exit measured through the proxy). Call it inside ``cells()``."""
    import _dualstack_matrix as m
    if not r.klass:
        raise ValueError("the road of the cell %s has no class: road(..., klass=<id>)" % cell_id)
    family, udp = m.road_references(r)
    return m.Cell(cell_id, GROUP, "clipx", road=r, workload=workload, prefs=m._ours_proxy_prefs(), ref_family=m.Reference(family.net, workload),
                  ref_udp=m.Reference(udp.net, workload) if udp is not None else None, expect_v6=m.road_expects_v6(r, family), ref_outcome=m.Reference("clipx", workload, road=r),
                  checks=checks, unreachable=unreachable, windows_home=family.net if family.net == m.WINDOWS_IPV4_ONLY_HOME else None)


def pending_ids() -> List[str]:
    """The ids of the classes that have no double yet, in the order of the registry: each has its reason written, none has a cell in the matrix, and together they are the list of what is not measured."""
    return [entry.id for entry in CLASSES.values() if entry.pending]
