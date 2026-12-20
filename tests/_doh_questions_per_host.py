"""The judge of the DoH questions of a visit, as pure functions on lists (no browser, no lab, no clock): what ``test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type_e2e.py`` reads and says.

A question is ``(name, type)`` as the FakeDoh recorded it. The hosts of the visit are the names the browsers visited, each with its role: ``TOP`` for the host of a page of a new site and ``THIRD`` for the new name of a third party that
page fetched from (``hosts``: ``{host: role}``). The questions a browser asks about a host are of three forms: the HTTPS record (type 65, on the name ``_<port>._https.<host>`` of the origin, RFC 9460 section 9.1), the A record and the
AAAA record (types 1 and 28, on the host itself); a question of another type, or one that is in the form of another type (an A on the HTTPS name, an HTTPS on the plain name), is counted under a label that says so, so that it is a difference of its
own and never one of the three. A name that ends with a host of the visit in the form ``_<port>._https.<host>`` is a question about that host whatever its port: a port that is not the one of the origins of the visit is in the label
(``HTTPS of port 80``), so that a browser that asks the HTTPS record of the host for another origin is a difference of its own and is compared, never put in ``other``. Every other name (the connectivity check, the background services, the host
of the DoH provider) is in ``other``: it is printed and never judged.

``count`` gives, for every host of the visit (also one nobody asked about: it is there with no question), how many questions of each label it had. The expected number is the one of the reference run of the SAME test, read host by host and label by
label, never a number written here: retail Firefox with Happy Eyeballs on from the start asks the HTTPS record once, the A record twice and the AAAA record once for each host of names that have only an A record (run 50545071210, jobs 155961678165 on
Linux and 155961583645 on Windows), and the one of each of an earlier catalogue was the state with Happy Eyeballs off: in that measure the questions of the page came before the rollout turned Happy Eyeballs on. ``control_problems`` says why the
reference run cannot be trusted: a role of the visit with no host, and a type with no question where the lab has the record (A always; AAAA when the names have an AAAA record, ``dual_stack``; HTTPS only for a name for which the lab serves an HTTPS
record, ``https_served``: the FakeDoh of the cell serves none, so the reference is not held to one). ``ours_problems`` says, for every host and every label, where ours asks MORE than the reference: ``<role> <host>, <label>: ours n, retail m``, and a
label that the reference never asks (a type, or the HTTPS name of another port) and ours does is one more than 0. Fewer questions than the reference is not a difference a provider sees as a client that retail is not. The comparison is by host and by label, and
nothing less: a judge of the totals, of the set of labels, or of a label summed over all the hosts would pass a browser that asks twice where the reference asks once and one host not at all.

The same module judges the outcome of the visit (``outcome_problems``, ``against_stock``): a part of the visit is ``{"loaded": bool, "error": None or the text of the failed fetch, optional "why": what stopped the page}``.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

QTYPE_A, QTYPE_AAAA, QTYPE_HTTPS = 1, 28, 65
HTTPS, A, AAAA = "HTTPS", "A", "AAAA"
TOP, THIRD = "top-level site", "third-party name"
#: The labels the reference is printed with, in this order, before any other label it has.
LABELS = (HTTPS, A, AAAA)
_TYPE_NAMES = {QTYPE_A: A, QTYPE_AAAA: AAAA, QTYPE_HTTPS: HTTPS}
_HTTPS_NAME = re.compile(r"^_(\d+)\._https\.(.+)$")

Question = Tuple[str, int]


def label_of(qtype: int, on_https_name: bool, other_port: Optional[int] = None) -> str:
    """``HTTPS``, ``A``, ``AAAA`` for the three questions a browser asks about an origin; any other pair says what it is (``TYPE5``, ``A on the HTTPS name``, ``HTTPS on the plain name``). ``other_port`` (the port of an
    ``_<port>._https.<host>`` name that is not the one of the origins of the visit) is said at the end (``HTTPS of port 80``)."""
    kind = _TYPE_NAMES.get(qtype, "TYPE%d" % qtype)
    if qtype == QTYPE_HTTPS:
        text = kind if on_https_name else kind + " on the plain name"
    else:
        text = kind + " on the HTTPS name" if on_https_name else kind
    return text if other_port is None else "%s of port %d" % (text, other_port)


def classify(name: str, qtype: int, hosts: Mapping[str, str], port: int) -> Optional[Tuple[str, str]]:
    """``(host, label)`` of a question about a host of the visit (``port`` is the one the origins of the visit have), None for any other name."""
    name = name.lower().rstrip(".")
    found = _HTTPS_NAME.match(name)
    if found and found.group(2) in hosts:
        asked_port = int(found.group(1))
        return found.group(2), label_of(qtype, True, None if asked_port == port else asked_port)
    if name not in hosts:
        return None
    return name, label_of(qtype, False)


def count(questions: Iterable[Question], hosts: Mapping[str, str], port: int) -> Dict[str, Any]:
    """``{"per_host": {host: {label: n}}, "other": {"<name> <TYPE>": n}}``: every host of ``hosts`` is in ``per_host`` (with ``{}`` when nobody asked about it)."""
    per_host: Dict[str, Dict[str, int]] = {host: {} for host in hosts}
    other: Dict[str, int] = {}
    for name, qtype in questions:
        found = classify(name, qtype, hosts, port)
        if found is None:
            key = "%s %s" % (name.lower().rstrip("."), _TYPE_NAMES.get(qtype, "TYPE%d" % qtype))
            other[key] = other.get(key, 0) + 1
        else:
            host, label = found
            per_host[host][label] = per_host[host].get(label, 0) + 1
    return {"per_host": per_host, "other": other}


def by_role(arm: Mapping[str, Any], hosts: Mapping[str, str]) -> Dict[str, Dict[str, int]]:
    """``{role: {label: questions}}``: the questions of every host of a role summed (for the table the message prints; the judgement is by host)."""
    totals: Dict[str, Dict[str, int]] = {}
    for host, role in hosts.items():
        row = totals.setdefault(role, {})
        for label, n in arm["per_host"][host].items():
            row[label] = row.get(label, 0) + n
    return totals


def _row(row: Mapping[str, int]) -> str:
    labels = list(LABELS) + sorted(set(row) - set(LABELS))
    return ", ".join("%s %d" % (label, row.get(label, 0)) for label in labels)


def table(arm: Mapping[str, Any], hosts: Mapping[str, str]) -> str:
    """One line for each host of the visit (role, host, the questions of each label), and a line for the questions about other names, which are not judged."""
    lines = ["  %s %s: %s" % (role, host, _row(arm["per_host"][host])) for host, role in hosts.items()]
    others = arm["other"]
    lines.append("  other names (not judged): %s" % (", ".join("%s x%d" % (key, others[key]) for key in sorted(others)) or "none"))
    return "\n".join(lines)


def control_problems(retail: Mapping[str, Any], hosts: Mapping[str, str], dual_stack: bool = False, https_served: Iterable[str] = ()) -> List[str]:
    """Why the reference run says nothing about ours (empty: it can be trusted): a role of the visit with no host, and a host for which a type has no question where the lab has the record: A always, AAAA when the names have one (``dual_stack``),
    HTTPS for the hosts in ``https_served`` (the names for which the lab serves an HTTPS record). The number of questions of a type is not judged here: it is whatever the reference run asked."""
    found = ["the visit has no %s: the reference says nothing of it" % role for role in (TOP, THIRD) if role not in set(hosts.values())]
    served = set(https_served)
    for host, role in hosts.items():
        row = retail["per_host"][host]
        missing = [label for label, needed in ((A, True), (AAAA, dual_stack), (HTTPS, host in served)) if needed and row.get(label, 0) == 0]
        if missing:
            found.append("%s %s: retail asked %s, and the lab has the %s record of the name, so at least one %s question is needed" % (role, host, _row(row), "/".join(missing), "/".join(missing)))
    return found


def ours_problems(ours: Mapping[str, Any], retail: Mapping[str, Any], hosts: Mapping[str, str]) -> List[str]:
    """Where ours asks the DoH of the user MORE questions than the reference, for every host of the visit and every label (empty: no more). ``<role> <host>, <label>: ours n, retail m``. A label that the reference does not have counts as 0."""
    found: List[str] = []
    for host, role in hosts.items():
        mine, theirs = ours["per_host"][host], retail["per_host"][host]
        for label in list(LABELS) + sorted((set(mine) | set(theirs)) - set(LABELS)):
            if mine.get(label, 0) > theirs.get(label, 0):
                found.append("%s %s, %s: ours %d, retail %d" % (role, host, label, mine.get(label, 0), theirs.get(label, 0)))
    return found


# ------------------------------------------------------------------------------------------------------- the outcome of the visit
def outcome_problems(parts: Sequence[Mapping[str, Any]]) -> List[str]:
    """What went wrong in a visit: a page that did not load and a fetch that failed, each with its part number (from 1)."""
    found: List[str] = []
    for number, part in enumerate(parts, 1):
        if not part["loaded"]:
            found.append("part %d: the page did not load%s" % (number, ": " + part["why"] if part.get("why") else ""))
        elif part["error"] is not None:
            found.append("part %d: the fetch failed: %s" % (number, part["error"]))
    return found


def stock_problems(stock: Sequence[Mapping[str, Any]], parts: int) -> List[str]:
    """Why the run of stock Firefox behind the same double says nothing about ours (empty: it loaded EVERY part): a visit of another length, a page that did not load and a fetch that failed, each with its part number. It is a broken control,
    never a part that ours is excused from."""
    if len(stock) != parts:
        return ["stock visited %d part(s) and %d are needed" % (len(stock), parts)]
    return outcome_problems(stock)


def against_stock(ours: Sequence[Mapping[str, Any]], stock: Sequence[Mapping[str, Any]]) -> List[str]:
    """Where stock Firefox, behind the same double and with its default prefs, loaded the page and ended the fetch with no error and ours did not: ``part n: ...``. The e2e calls it after ``stock_problems`` is empty, so stock loaded every
    part there and ours is judged on every part; a part where stock did not load is not judged here."""
    if len(ours) != len(stock):
        return ["ours visited %d part(s) and stock %d" % (len(ours), len(stock))]
    stock_failed = {line.split(":", 1)[0] for line in outcome_problems(stock)}
    return [line for line in outcome_problems(ours) if line.split(":", 1)[0] not in stock_failed]
