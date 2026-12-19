"""The lookup time a page reads (Navigation Timing of the document), ours against the user at home: the form of it, with no clock.

A page reads ``fetchStart`` (f), ``domainLookupStart`` (ds), ``domainLookupEnd`` (de) and ``connectStart`` (cs) of the entry of its document. Where the numbers come from is not read here: only their FORM, which is the
same for every machine and every run, and which the page can tell apart:

* ``ds=f,de=f``    the lookup starts with the fetch and takes no time the page can see (a lookup that was made before, or a connection that did not need one);
* ``ds>f``         the lookup starts after the fetch (a gap before it);
* ``de>ds``        the lookup takes time the page can see;
* ``ds>f,de>ds``   both.

The reference is the user at home: the retail Firefox connected directly on the home line of the road of the cell (``Cell.ref_family``), NOT the retail Firefox behind the same proxy. What a page reads there is what
a person at home reads, and the road of a cell behind a proxy has to read the same.

Where the numbers come from, in the Firefox source: ``PerformanceTimingData::DomainLookupStartHighRes`` returns ``fetchStart`` when the timestamp of the lookup start is null
(``dom/performance/PerformanceTiming.h:95-96``, ``PerformanceTiming.cpp:636``), ``DomainLookupEndHighRes`` returns the start of the lookup when its end is null (``PerformanceTiming.cpp:657-658``) and
``ConnectStartHighRes`` the end of the lookup when the connect start is null (``PerformanceTiming.cpp:679-680``). The values that are not null are clamped to the later of the async open and the worker start
(``PerformanceTiming.cpp:205-223``) and reduced with a floor (``toolkit/components/resistfingerprinting/nsRFPService.cpp:786-787``), which never reorders two timestamps: ``ds >= f``, ``de >= ds`` and ``cs >= de``
hold in every entry a page can read, so an entry that breaks them is a mistake of the lab (its reading, its record), not a reading of the browser.

What this reading proves, and what it does not: **no false red; a green can come by chance when the lookup is faster than the tick of the clamp.** Two timestamps that are
not null and are equal can be two different moments in the same tick of the clamp, and then the page reads the form of a lookup that takes no time whatever the browser did. So a red (the forms differ) is always a
difference a page can read; a green says that the page read the same form once, not that the lookup is the same. By construction only the equalities that come from a null are certain: a null lookup start reads as
``fetchStart`` (``ds=f``) and a null lookup end reads as the start (``de=ds``).

What is compared, and how a reading that cannot be compared is told: the entry ``navigation`` of the FIRST visit of each destination, in one context (like ``_dualstack_proxydns.timing_readings``). The resources are
not judged: a connection that was reused and a resource of another origin that does not send ``Timing-Allow-Origin`` read zeros that say nothing of the lookup. A reading ours did not measure is never an agreement
(a finding that cannot be declared); a reading home did not measure is a broken control (no finding about ours); an order that cannot happen is a mistake of the lab, told apart from both.

The module is pure: no network, no clock, nothing imported but the readers of a record.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, NamedTuple, Optional, Sequence

import _dualstack_cells as cells
from _dualstack_proxydns import Finding

UNMEASURED = cells.UNMEASURED

#: The column of the reading of a destination, as ``_dualstack_proxydns.TIMING_COLUMN`` writes it: ``timing.<dest>``.
COLUMN = "timing."

#: The forms of a lookup, and the prefix of the text of an order that cannot happen.
SAME = "ds=f,de=f"
LATE_START = "ds>f"
LOOKUP_TIME = "de>ds"
BOTH = "ds>f,de>ds"
SHAPES = (SAME, LATE_START, LOOKUP_TIME, BOTH)
LAB_ERROR = "lab-error"

#: The text to put in the record of the differences of a cell that goes through a proxy that takes names only (a CONNECT to the name of the site): the registration in the file of the differences of the
#: matrix is made when this reading is a column of a round, with this text and this test as its reference.
NAMES_ROAD_DIFFERENCE = (
    "On the road that takes names, the browser connects to a site by sending the proxy a CONNECT to the name of the site, so the proxy's own resolution of that name happens inside the connection phase. "
    "The DNS phase a page reads (domainLookupStart and domainLookupEnd of Navigation Timing) is therefore not the lookup phase of the user at home, whose browser resolves the name before it connects. "
    "Reference: tests/test_dualstack_lookup_timing.py (the form of the lookup of the first visit of each destination, ours against the retail Firefox connected directly on the home line of the road)."
)


class LabError(NamedTuple):
    """A reading that cannot happen: the column and what is wrong (whose reading, which order)."""
    column: str
    text: str


class Comparison(NamedTuple):
    """``differences``: the findings (``_dualstack_proxydns.Finding``, the shape of ``_dualstack_matrix.Difference``), ours not measured among them with ``unmeasured`` set; ``broken``: the columns where the
    reading of home was not measured (a broken control); ``lab_errors``: the readings with an impossible order, whichever side."""
    differences: List[Finding]
    broken: List[str]
    lab_errors: List[LabError]


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def is_lab_error(shape: str) -> bool:
    return shape.startswith(LAB_ERROR + ":")


def lookup_shape(entry: Any) -> str:
    """The form of the lookup of one Navigation Timing entry (``fetchStart``, ``domainLookupStart``, ``domainLookupEnd``, ``connectStart``): one of ``SHAPES``; ``unmeasured`` when the entry is not a dict or one of the
    first three is missing or is not a finite number; ``lab-error: <what>`` when the order cannot happen (``ds < f``, ``de < ds``, or, when ``connectStart`` is a number, ``cs < de``)."""
    if not isinstance(entry, dict):
        return UNMEASURED
    fetch, start, end = (_number(entry.get(key)) for key in ("fetchStart", "domainLookupStart", "domainLookupEnd"))
    if fetch is None or start is None or end is None:
        return UNMEASURED
    connect = _number(entry.get("connectStart"))
    if start < fetch:
        return "%s: domainLookupStart is before fetchStart" % LAB_ERROR
    if end < start:
        return "%s: domainLookupEnd is before domainLookupStart" % LAB_ERROR
    if connect is not None and connect < end:
        return "%s: connectStart is before domainLookupEnd" % LAB_ERROR
    late, long = start > fetch, end > start
    return BOTH if late and long else LATE_START if late else LOOKUP_TIME if long else SAME


def lookup_shapes(record: Dict[str, Any], dests: Sequence[str], context: str = cells.DEFAULT_CONTEXT) -> Dict[str, str]:
    """``timing.<dest>`` for each destination of ``dests`` that has a visit in ``context``: the form of the entry ``navigation`` of its FIRST visit (the lowest ``n``). A destination with no visit has no reading;
    the resources of the visit are not read."""
    out: Dict[str, str] = {}
    for dest in dests:
        rows = sorted((r for r in record.get("visits") or [] if r.get("context") == context and r.get("dest") == dest), key=lambda r: r.get("n", 0))
        if rows:
            timing = rows[0].get("timing")
            out[COLUMN + dest] = lookup_shape(timing.get("navigation") if isinstance(timing, dict) else None)
    return out


def compare_with_home(ours_record: Dict[str, Any], home_record: Dict[str, Any], dests: Sequence[str], context: str = cells.DEFAULT_CONTEXT) -> Comparison:
    """The form of the lookup of each destination, ours against the home reference (retail connected directly on the home line of the road, never retail behind the same proxy). Per column ``timing.<dest>``:
    a reading with an impossible order, on either side, is a lab error and is judged no further; ours not measured is a finding that cannot be declared (never an agreement, whatever home read); home not measured
    is a broken control; two forms that differ are a finding ``timing.<dest> ours=<form> home=<form>``. A destination neither side visited is not asked for; one that only one side visited is not measured on the other."""
    ours, home = lookup_shapes(ours_record, dests, context), lookup_shapes(home_record, dests, context)
    differences: List[Finding] = []
    broken: List[str] = []
    lab_errors: List[LabError] = []
    for dest in dests:
        column = COLUMN + dest
        if column not in ours and column not in home:
            continue
        mine, theirs = ours.get(column, UNMEASURED), home.get(column, UNMEASURED)
        errors = [(side, shape) for side, shape in (("ours", mine), ("home", theirs)) if is_lab_error(shape)]
        if errors:
            lab_errors.extend(LabError(column, "%s: %s" % (side, shape)) for side, shape in errors)
        elif mine == UNMEASURED:
            differences.append(Finding(column, "%s ours=%s home=%s" % (column, UNMEASURED, theirs), unmeasured=True))
        elif theirs == UNMEASURED:
            broken.append(column)
        elif mine != theirs:
            differences.append(Finding(column, "%s ours=%s home=%s" % (column, mine, theirs)))
    return Comparison(differences, broken, lab_errors)
