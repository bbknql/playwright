"""What a site reads of the lookup of its own name behind a proxy, ours against retail through the same double, in the same job: who asked for the name, and the phase of the lookup the page reads. No clock and no threshold: only forms and outcomes.
The rows ``("_dualstack_page_lookup", "verify_resolvers")`` and ``("_dualstack_page_lookup", "verify_dns_phase")`` of ``_dualstack_matrix.OUTCOME_VERIFICATIONS``.

WHAT A SITE READS.

* The DNS server of the site sees the lookups of its name, and from which resolver. A browser behind a proxy that takes names sends the NAME to the proxy, and the proxy resolves it to connect (the double does: ``_dualstack_proxies.Proxy._candidates``
  calls ``_resolve_name``, ``_dualstack_proxies.py:1161-1165`` and ``:1179``, with the lab's DNS and never the system's). If the browser ALSO asks its own resolver (the DoH of the core), the server of the site sees two lookups from two resolvers
  where retail, through the same double, makes one.
* The page reads the phase of the DNS of its document in Navigation Timing (``fetchStart`` f, ``domainLookupStart`` ds, ``domainLookupEnd`` de): the form of it (``_dualstack_lookup_timing.lookup_shape``), never the numbers.

THE REFERENCE of both readings is retail through THE SAME double, in the same job (``outcome_run``): the user at home does not go through a proxy, so it is not the meter of a road behind one.

``verify_resolvers`` (cells ``NAMES_ONLY_CELLS``). For each destination of the workload that has a name of the page (a literal has none), the column ``resolvers.<dest>`` is the ordered set of who asked for that name during the run, in each leg:

* ``browser-doh``: the DoH of the lab (``RunData.doh_log``) has a question for the name;
* ``proxy``: the proxy log (``RunData.proxy_log``, the records of the roads of the cell) has a CONNECT served (outcome ok) to the NAME, which the double resolved to connect.

Written ``browser-doh+proxy``, ``proxy`` or ``none``. Ours against retail: when they differ, the difference ``resolvers.<dest> ours=<reading> retail=<reading>``. A log the run did not read (``RunData.unread`` names ``doh`` or ``proxy``) makes the
leg unmeasured: for ours a red that cannot be declared (``unmeasured``), for retail a problem of the reference. Nothing is read when the launch of either leg failed (the outcome says it already).

``verify_dns_phase`` (cells ``DNS_CELLS``: ``NAMES_ONLY_CELLS`` and the cell with more contexts of ``_proxy_class_connect_5s``). For each page of ours that loaded at its first visit (``n`` 1) in the default context and in each context of the cell,
the column ``dns.<dest>`` (``dns.ctx:<name>/<dest>`` in another context, as ``_dualstack_matrix.connect_start_column`` names it) is the form of the entry ``navigation`` of that visit. The reference is the first visit of retail in ITS default context,
the same for every context of ours. In this order:

* the form of a reading is a lab error (an order that cannot happen) on either side: a problem of the reference that says so, judged no further;
* ours not measured: a difference ``dns.<...> ours=unmeasured`` (red, cannot be declared); retail not measured: a problem of the reference;
* retail has a form other than ``ds=f,de=f``: a problem of the reference. Retail behind a proxy that is sent the name makes no lookup, so the lookup start is null and reads as ``fetchStart`` and the lookup end as the start
  (``PerformanceTiming.cpp:636`` and ``:657-658``, ``PerformanceTiming.h:95-96``, the lines ``_dualstack_lookup_timing`` cites); a retail run that reads a lookup is not the road the cell stands for, so the cell proves nothing of this phase;
* the forms differ: a difference ``dns.<...> ours=<form> retail=<form>``;
* the forms are equal (both ``ds=f,de=f``) and the DoH of the lab has a question for the name: ``blocked`` (``cells.BLOCKED``, ``unmeasured``, red and never green), because the lookup of ours may have been made in the same tick of the clamp that
  reduces the timestamps (``PerformanceTiming.cpp:205-223``): the page read no time for it, which is not the same as no lookup;
* otherwise nothing.
The milliseconds are never in the signature: they stay in the record.

WHAT THIS DOES NOT PROVE. The time of the connection: the CONNECT by name carries the lookup of the proxy in ours as in retail through the same double, by construction of the double (``_dualstack_proxies.py:1179``), so a lookup that takes
long in the proxy is the same in both legs and is not read here. A green is the form the page read once, not the absence of a lookup. The module is pure: no network, no clock, nothing imported but the readers of a record.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_cells as cells  # noqa: E402
import _dualstack_deadlines as deadlines  # noqa: E402
import _dualstack_lookup_timing as lookup  # noqa: E402
import _dualstack_matrix as m  # noqa: E402
import _dualstack_proxies as proxies  # noqa: E402
import _proxy_class_connect_5s as connect_5s  # noqa: E402

#: The cells of the proxy that takes names only, read from the matrix (``_names_only_cells``) and never written again here.
NAMES_ONLY_CELLS: Tuple[str, ...] = tuple(cell.id for cell in m._names_only_cells())
#: The cells whose phase of the lookup is read: those and the cell of the plain road with more contexts.
DNS_CELLS: Tuple[str, ...] = NAMES_ONLY_CELLS + (connect_5s.CELL_CONTEXTS,)

RESOLVERS_PREFIX, DNS_PREFIX = "resolvers.", "dns."
BROWSER_DOH, PROXY, NO_ONE = "browser-doh", "proxy", "none"
#: The name in ``RunData.unread`` of the log each resolver is read from.
LOG_OF = {BROWSER_DOH: "doh", PROXY: "proxy"}


def name_of(dest: str) -> Optional[str]:
    """The name of the page a destination is loaded from, lower case and with no final dot; None for a literal (an address has no name to look up)."""
    host = m.destination_host(dest)
    return host.lower().rstrip(".") if host in m.PAGE_NAMES else None


def _same_name(value: Any) -> str:
    return str(value or "").lower().rstrip(".")


def resolvers_of(run: Any, roads: Set[str], name: str) -> str:
    """Who asked for ``name`` in the run: ``browser-doh+proxy``, ``browser-doh``, ``proxy`` or ``none``; ``unmeasured`` when a log of the two was not read (``RunData.unread``)."""
    if any(log in run.unread for log in LOG_OF.values()):
        return cells.UNMEASURED
    who: List[str] = []
    if any(_same_name(r.get("name")) == name for r in run.doh_log):
        who.append(BROWSER_DOH)
    if any(r.get("proxy") in roads and r.get("command") == "CONNECT" and r.get("target_kind") == proxies.KIND_NAME and r.get("outcome") == proxies.OK and _same_name(r.get("target")) == name for r in run.proxy_log):
        who.append(PROXY)
    return "+".join(who) or NO_ONE


def verify_resolvers(cell: Any, ours: Any, outcome_run: Any, ports: Any, result: Any) -> None:
    """The row of ``OUTCOME_VERIFICATIONS``: see the module. ``ours`` and ``outcome_run`` are the ``RunData`` of ours and of retail through the same double; the differences and the problems are appended to ``result``."""
    if cell.id not in NAMES_ONLY_CELLS or not deadlines.launched(ours.record) or not deadlines.launched(outcome_run.record):
        return
    roads = {cell.road.name} | {context.road.name for context in cell.contexts}
    for dest in sorted(m.reads_of(cell.workload)):
        name = name_of(dest)
        if name is None or dest in cell.unreachable:
            continue
        column = RESOLVERS_PREFIX + dest
        mine, theirs = resolvers_of(ours, roads, name), resolvers_of(outcome_run, roads, name)
        result.readings_ours[column], result.readings_retail[column] = mine, theirs
        if mine == cells.UNMEASURED:
            result.differences.append(m._unmeasured(column, "who asked for the name %s (a log of %s was not read in the run of ours)" % (name, "+".join(sorted(LOG_OF.values())))))
        if theirs == cells.UNMEASURED:
            result.reference_problems.append("the retail run through the same double did not read who asked for the name %s (a log of %s was not read): the cell proves nothing of the resolvers" % (name, "+".join(sorted(LOG_OF.values()))))
        if cells.UNMEASURED not in (mine, theirs) and mine != theirs:
            result.differences.append(m.Difference(column, "%s ours=%s retail=%s" % (column, mine, theirs)))


def _first_navigation(record: Dict[str, Any], context: str, dest: str) -> Tuple[bool, Any]:
    """``(loaded, the entry navigation)`` of the FIRST visit (``n`` 1) of ``dest`` in ``context``: ``loaded`` is whether that visit loaded, the entry is None where the visit has no timing."""
    rows = [r for r in record.get("visits") or [] if r.get("context") == context and r.get("dest") == dest and r.get("n") == 1 and r.get("outcome") == cells.OUTCOME_OK]
    if not rows:
        return False, None
    timing = rows[0].get("timing")
    return True, timing.get("navigation") if isinstance(timing, dict) else None


def verify_dns_phase(cell: Any, ours: Any, outcome_run: Any, ports: Any, result: Any) -> None:
    """The row of ``OUTCOME_VERIFICATIONS``: see the module."""
    if cell.id not in DNS_CELLS or not deadlines.launched(ours.record):
        return
    for context, prefix, dest in m.connect_start_pages(cell, m.reads_of(cell.workload)):
        loaded, entry = _first_navigation(ours.record, context, dest)
        loaded_retail, entry_retail = _first_navigation(outcome_run.record, cells.DEFAULT_CONTEXT, dest)
        if not loaded or not loaded_retail:      # a page that did not load has no phase of the lookup; its own column (``load.<dest>``) says so
            continue
        column = DNS_PREFIX + prefix + dest
        mine, theirs = lookup.lookup_shape(entry), lookup.lookup_shape(entry_retail)
        result.readings_ours[column], result.readings_retail[column] = mine, theirs
        errors = [(side, shape) for side, shape in (("ours", mine), ("retail", theirs)) if lookup.is_lab_error(shape)]
        if errors:
            result.reference_problems += ["lab error: %s: the reading of the phase of the lookup of %s (%s) of %s is %s" % (column, dest, context, side, shape) for side, shape in errors]
        elif mine == cells.UNMEASURED:
            result.differences.append(m._unmeasured(column, "the fetchStart, domainLookupStart and domainLookupEnd of the navigation of the page"))
        elif theirs == cells.UNMEASURED:
            result.reference_problems.append("the retail run through the same double did not read the phase of the lookup of %s (%s is %s): the cell proves nothing of it" % (dest, column, cells.UNMEASURED))
        elif theirs != lookup.SAME:
            result.reference_problems.append("the retail run through the same double read the phase of the lookup of %s as %s (%s), and a browser that is sent the name makes no lookup, so its lookup start is null and reads as fetchStart and its lookup end as the start "
                                             "(PerformanceTiming.cpp:636 and :657-658, PerformanceTiming.h:95-96): the road of the double is not the one the cell stands for, so the cell proves nothing of this phase" % (dest, theirs, column))
        elif mine != theirs:
            result.differences.append(m.Difference(column, "%s ours=%s retail=%s" % (column, mine, theirs)))
        elif _asked(ours.doh_log, name_of(dest)):
            result.differences.append(m.Difference(column, "%s ours=%s expected=%s" % (column, "%s the DoH of the lab has a question for %s and the forms are equal: the lookup of ours may have taken less than the tick of the clamp of the timestamps, so the page read no time for it"
                                                                                           % (cells.BLOCKED, name_of(dest)), "a form read with no question to the DoH for the name"), unmeasured=True))


def _asked(log: Sequence[Dict[str, Any]], name: Optional[str]) -> bool:
    return name is not None and any(_same_name(r.get("name")) == name for r in log)
