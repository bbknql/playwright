"""The judge of the DoH questions of a visit, as pure functions on lists (no browser, no lab, no clock): what ``test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type_e2e.py`` reads and says.

A question is ``(name, type)`` as the FakeDoh recorded it. The hosts of the visit are the names the browsers visited, each with its role: ``TOP`` for the host of a page of a new site and ``THIRD`` for the new name of a third party that
page fetched from (``hosts``: ``{host: role}``). The questions a browser asks about a host are of three forms: the HTTPS record (type 65, on the name ``_<port>._https.<host>`` of the origin, RFC 9460 section 9.1), the A record and the
AAAA record (types 1 and 28, on the host itself); a question of another type, or one that is in the form of another type (an A on the HTTPS name, an HTTPS on the plain name), is counted under a label that says so, so that it is a difference of its
own and never one of the three. A name that ends with a host of the visit in the form ``_<port>._https.<host>`` is a question about that host whatever its port: a port that is not the one of the origins of the visit is in the label
(``HTTPS of port 80``), so that a browser that asks the HTTPS record of the host for another origin is a difference of its own and is compared, never put in ``other``. Every other name (the connectivity check, the background services, the host
of the DoH provider) is in ``other``: it is printed and never judged.

``count`` gives, for every host of the visit (also one nobody asked about: it is there with no question), how many questions of each label it had. ``control_problems`` says why the reference run cannot be trusted (a host that has not exactly one HTTPS,
one A and one AAAA question), and ``ours_problems`` says, for every host and every label, where ours and the reference differ: ``<role> <host>, <label>: ours n, retail m``. The comparison is by host and by label, and nothing less: a judge of
the totals, of the set of labels, of the hosts ours asked about, or of a label summed over all the hosts would pass a browser that asks twice (or not at all) where the reference asks once.

The same module judges the outcome of the visit (``outcome_problems``, ``against_stock``): a part of the visit is ``{"loaded": bool, "error": None or the text of the failed fetch, optional "why": what stopped the page}``.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

QTYPE_A, QTYPE_AAAA, QTYPE_HTTPS = 1, 28, 65
HTTPS, A, AAAA = "HTTPS", "A", "AAAA"
TOP, THIRD = "top-level site", "third-party name"
#: What the reference asks about every host of a visit: one question of each label, and no other.
EXPECTED: Dict[str, int] = {HTTPS: 1, A: 1, AAAA: 1}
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
    labels = list(EXPECTED) + sorted(set(row) - set(EXPECTED))
    return ", ".join("%s %d" % (label, row.get(label, 0)) for label in labels)


def table(arm: Mapping[str, Any], hosts: Mapping[str, str]) -> str:
    """One line for each host of the visit (role, host, the questions of each label), and a line for the questions about other names, which are not judged."""
    lines = ["  %s %s: %s" % (role, host, _row(arm["per_host"][host])) for host, role in hosts.items()]
    others = arm["other"]
    lines.append("  other names (not judged): %s" % (", ".join("%s x%d" % (key, others[key]) for key in sorted(others)) or "none"))
    return "\n".join(lines)


def control_problems(retail: Mapping[str, Any], hosts: Mapping[str, str]) -> List[str]:
    """Why the reference run says nothing about ours (empty: it can be trusted): a host of the visit that did not have exactly one HTTPS, one A and one AAAA question and no other."""
    return ["%s %s: retail asked %s, and exactly %s are needed" % (role, host, _row(retail["per_host"][host]), _row(EXPECTED))
            for host, role in hosts.items() if retail["per_host"][host] != EXPECTED]


def ours_problems(ours: Mapping[str, Any], retail: Mapping[str, Any], hosts: Mapping[str, str]) -> List[str]:
    """Where ours asks the DoH of the user a different number of questions than the reference, for every host of the visit and every label (empty: the same). ``<role> <host>, <label>: ours n, retail m``."""
    found: List[str] = []
    for host, role in hosts.items():
        mine, theirs = ours["per_host"][host], retail["per_host"][host]
        for label in list(EXPECTED) + sorted((set(mine) | set(theirs)) - set(EXPECTED)):
            if mine.get(label, 0) != theirs.get(label, 0):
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
