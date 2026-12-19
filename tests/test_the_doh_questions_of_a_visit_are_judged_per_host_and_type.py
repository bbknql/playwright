"""The judgement of the e2e of ``test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type_e2e.py`` is the one written in ``_doh_questions_per_host.py`` (no browser, no lab).

The e2e counts the DoH questions of a visit of new names, for each host (the pages and the third parties of the visit) and each type (HTTPS on ``_<port>._https.<host>``, A, AAAA), in retail Firefox connected directly and in ours behind a
proxy. Ours must ask as many as retail, which asks one of each for every host. The defect the cell exists for is ours asking the HTTPS record once and the A and the AAAA twice for every host (1, 2, 2): it is red for every host
(``test_the_defect_of_one_https_and_two_a_and_two_aaaa_is_red_for_every_host``). A judge that looks at less than the host and the type passes it, and each of those is written here and shown to pass the defect while the judge of the e2e is red:
the totals (``test_a_judge_of_the_totals_passes_a_browser_that_asks_a_where_retail_asks_https``), the set of types, the hosts ours asked about, and a type summed over all the hosts.

A question on ``_<port>._https.<host>`` of a host of the visit is about that host whatever its port (``test_an_https_question_on_the_name_of_another_port_is_about_the_host_and_compared``), the run of stock behind the same
double must have loaded every part or the control is broken (``stock_problems``), and the read of the questions of an arm that the FakeDoh never finished serving is the red ``BLOCKED`` and counts nothing
(``test_a_fakedoh_that_still_serves_a_connection_at_the_guard_is_blocked_and_no_count_is_read``).
"""
from __future__ import annotations

import types
from typing import Any, Dict, List, Mapping, Sequence

import pytest

import _doh_questions_per_host as judge
import test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type_e2e as e2e

pytestmark = pytest.mark.unit

PORT = 4433
TOPS = ["t1.test", "t2.test", "t3.test", "t4.test"]
THIRDS = ["n1.zone.test", "n2.zone.test", "n3.zone.test", "n4.zone.test"]
HOSTS: Dict[str, str] = dict([(h, judge.TOP) for h in TOPS] + [(h, judge.THIRD) for h in THIRDS])
ALL = list(HOSTS)


def asked(host: str, https: int = 1, a: int = 1, aaaa: int = 1) -> List[judge.Question]:
    """The questions a browser asked about ``host``: ``https`` of the HTTPS record (on ``_<port>._https.<host>``), ``a`` of the A and ``aaaa`` of the AAAA."""
    return ([("_%d._https.%s" % (PORT, host), judge.QTYPE_HTTPS)] * https + [(host, judge.QTYPE_A)] * a + [(host, judge.QTYPE_AAAA)] * aaaa)


def arm(questions: Sequence[judge.Question]) -> Dict[str, Any]:
    return judge.count(questions, HOSTS, PORT)


def everywhere(https: int = 1, a: int = 1, aaaa: int = 1, hosts: Sequence[str] = ALL) -> List[judge.Question]:
    return [q for host in hosts for q in asked(host, https, a, aaaa)]


RETAIL = arm(everywhere())


# ------------------------------------------------------------------------------------------------------- the judges that look at less
def totals_per_host(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: the number of questions of each host, whatever their types."""
    return [host for host in HOSTS if sum(ours["per_host"][host].values()) != sum(retail["per_host"][host].values())]


def set_of_types(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: the types each host was asked, however many times."""
    return [host for host in HOSTS if set(ours["per_host"][host]) != set(retail["per_host"][host])]


def only_the_hosts_ours_asked(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: the hosts that ours has questions about, for each type."""
    return [host for host in HOSTS if ours["per_host"][host] and ours["per_host"][host] != retail["per_host"][host]]


def type_over_all_the_hosts(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: each type summed over every host of the visit."""
    def total(arm_: Mapping[str, Any]) -> Dict[str, int]:
        sums: Dict[str, int] = {}
        for row in arm_["per_host"].values():
            for label, n in row.items():
                sums[label] = sums.get(label, 0) + n
        return sums

    return [label for label in set(total(ours)) | set(total(retail)) if total(ours).get(label, 0) != total(retail).get(label, 0)]


# ------------------------------------------------------------------------------------------------------- the control
def test_a_reference_that_asks_one_of_each_for_every_host_can_be_trusted():
    assert judge.control_problems(RETAIL, HOSTS) == []


def test_a_reference_that_asked_a_host_twice_is_a_broken_control_and_names_the_host():
    broken = judge.control_problems(arm(everywhere(hosts=ALL[1:]) + asked(ALL[0], a=2)), HOSTS)
    assert len(broken) == 1 and ALL[0] in broken[0] and judge.TOP in broken[0] and "A 2" in broken[0], broken


def test_a_reference_that_never_asked_a_host_is_a_broken_control():
    broken = judge.control_problems(arm(everywhere(hosts=ALL[:-1])), HOSTS)
    assert len(broken) == 1 and ALL[-1] in broken[0] and judge.THIRD in broken[0] and "HTTPS 0, A 0, AAAA 0" in broken[0], broken


def test_a_reference_that_asked_a_type_that_is_not_one_of_the_three_is_a_broken_control():
    broken = judge.control_problems(arm(everywhere() + [(ALL[2], 64)]), HOSTS)
    assert len(broken) == 1 and ALL[2] in broken[0] and "TYPE64 1" in broken[0], broken


# ------------------------------------------------------------------------------------------------------- ours
def test_ours_that_asks_what_retail_asks_is_green():
    assert judge.ours_problems(arm(everywhere()), RETAIL, HOSTS) == []


def test_the_order_of_the_questions_is_no_part_of_the_count():
    assert judge.ours_problems(arm(list(reversed(everywhere()))), RETAIL, HOSTS) == []


def test_the_defect_of_one_https_and_two_a_and_two_aaaa_is_red_for_every_host():
    red = judge.ours_problems(arm(everywhere(1, 2, 2)), RETAIL, HOSTS)
    for host, role in HOSTS.items():
        lines = [line for line in red if host in line]
        assert sorted(lines) == sorted(["%s %s, %s: ours 2, retail 1" % (role, host, label) for label in ("A", "AAAA")]), (host, lines)
    assert len(red) == 2 * len(HOSTS)


def test_the_message_says_for_a_host_and_a_type_how_many_ours_asked_and_how_many_retail_did():
    ours = arm(everywhere(hosts=[h for h in ALL if h != THIRDS[1]]) + asked(THIRDS[1], https=0, a=1, aaaa=3))
    assert judge.ours_problems(ours, RETAIL, HOSTS) == ["%s %s, HTTPS: ours 0, retail 1" % (judge.THIRD, THIRDS[1]), "%s %s, AAAA: ours 3, retail 1" % (judge.THIRD, THIRDS[1])]


def test_one_host_that_is_asked_twice_is_red_and_only_that_host():
    red = judge.ours_problems(arm(everywhere(hosts=[h for h in ALL if h != TOPS[2]]) + asked(TOPS[2], aaaa=2)), RETAIL, HOSTS)
    assert red == ["%s %s, AAAA: ours 2, retail 1" % (judge.TOP, TOPS[2])]


def test_a_host_that_ours_never_asked_about_is_red_with_every_type():
    red = judge.ours_problems(arm(everywhere(hosts=ALL[:-1])), RETAIL, HOSTS)
    assert sorted(red) == sorted("%s %s, %s: ours 0, retail 1" % (judge.THIRD, ALL[-1], label) for label in ("HTTPS", "A", "AAAA"))


def test_an_a_question_on_the_https_name_is_not_an_a_question_of_the_host():
    red = judge.ours_problems(arm(everywhere() + [("_%d._https.%s" % (PORT, TOPS[0]), judge.QTYPE_A)]), RETAIL, HOSTS)
    assert red == ["%s %s, A on the HTTPS name: ours 1, retail 0" % (judge.TOP, TOPS[0])]


def test_an_https_question_on_the_plain_name_is_not_the_https_question_of_the_origin():
    red = judge.ours_problems(arm(everywhere(https=0) + [(TOPS[1], judge.QTYPE_HTTPS)] + [("_%d._https.%s" % (PORT, h), judge.QTYPE_HTTPS) for h in ALL if h != TOPS[1]]), RETAIL, HOSTS)
    assert sorted(red) == sorted(["%s %s, HTTPS: ours 0, retail 1" % (judge.TOP, TOPS[1]), "%s %s, HTTPS on the plain name: ours 1, retail 0" % (judge.TOP, TOPS[1])])


def test_the_questions_about_other_names_are_printed_and_never_judged():
    extra = [("connectivity.example", judge.QTYPE_HTTPS), ("connectivity.example", judge.QTYPE_A), ("_80._https.not-a-host-of-the-visit.test", judge.QTYPE_HTTPS), ("doh.gateway.test", judge.QTYPE_A)] * 2
    ours = arm(everywhere() + extra)
    assert judge.ours_problems(ours, RETAIL, HOSTS) == []
    assert judge.control_problems(ours, HOSTS) == []
    assert ours["other"] == {"connectivity.example HTTPS": 2, "connectivity.example A": 2, "_80._https.not-a-host-of-the-visit.test HTTPS": 2, "doh.gateway.test A": 2}
    assert "connectivity.example A x2" in judge.table(ours, HOSTS) and "other names (not judged)" in judge.table(RETAIL, HOSTS)


@pytest.mark.parametrize("qtype,label", [(judge.QTYPE_HTTPS, "HTTPS of port 80"), (judge.QTYPE_A, "A on the HTTPS name of port 80"), (judge.QTYPE_AAAA, "AAAA on the HTTPS name of port 80")])
def test_an_https_question_on_the_name_of_another_port_is_about_the_host_and_compared(qtype, label):
    """``_80._https.<host>`` ends with a host of the visit: it is that host's question, never ``other``. Ours asks it and retail does not: red, with the label that names the port."""
    extra = [("_80._https.%s" % TOPS[0], qtype)]
    ours = arm(everywhere() + extra)
    assert ours["other"] == {} and ours["per_host"][TOPS[0]][label] == 1, ours
    assert judge.ours_problems(ours, RETAIL, HOSTS) == ["%s %s, %s: ours 1, retail 0" % (judge.TOP, TOPS[0], label)]


def test_the_question_on_the_name_of_another_port_that_retail_asks_too_is_green_and_a_missing_one_is_red():
    both = [("_80._https.%s" % TOPS[0], judge.QTYPE_HTTPS)]
    reference = arm(everywhere() + both)
    assert judge.control_problems(reference, HOSTS) != [], "a reference that asks it is not the one question of each type: a broken control"
    assert judge.ours_problems(arm(everywhere() + both), reference, HOSTS) == []
    red = judge.ours_problems(RETAIL, reference, HOSTS)
    assert red == ["%s %s, HTTPS of port 80: ours 0, retail 1" % (judge.TOP, TOPS[0])], red


def test_the_https_question_on_the_name_of_another_port_instead_of_the_one_of_the_origin_is_red_twice():
    ours = arm(everywhere(hosts=[h for h in ALL if h != TOPS[3]]) + [("_443._https.%s" % TOPS[3], judge.QTYPE_HTTPS), (TOPS[3], judge.QTYPE_A), (TOPS[3], judge.QTYPE_AAAA)])
    red = judge.ours_problems(ours, RETAIL, HOSTS)
    assert sorted(red) == sorted(["%s %s, HTTPS: ours 0, retail 1" % (judge.TOP, TOPS[3]), "%s %s, HTTPS of port 443: ours 1, retail 0" % (judge.TOP, TOPS[3])]), red


def test_the_questions_are_counted_by_role():
    assert judge.by_role(arm(everywhere(1, 2, 2)), HOSTS) == {judge.TOP: {"HTTPS": 4, "A": 8, "AAAA": 8}, judge.THIRD: {"HTTPS": 4, "A": 8, "AAAA": 8}}


# ------------------------------------------------------------------------------------------------------- what a judge of less passes, and the judge of the e2e does not
def test_a_judge_of_the_totals_passes_a_browser_that_asks_a_where_retail_asks_https():
    ours = arm(everywhere(0, 2, 1))        # no HTTPS question, two A: three questions for every host, as retail
    assert totals_per_host(ours, RETAIL) == []
    red = judge.ours_problems(ours, RETAIL, HOSTS)
    assert len(red) == 2 * len(HOSTS) and all("HTTPS: ours 0, retail 1" in line or "A: ours 2, retail 1" in line for line in red)


def test_a_judge_of_the_set_of_types_passes_the_defect():
    ours = arm(everywhere(1, 2, 2))
    assert set_of_types(ours, RETAIL) == []
    assert len(judge.ours_problems(ours, RETAIL, HOSTS)) == 2 * len(HOSTS)


def test_a_judge_of_the_hosts_ours_asked_about_passes_a_host_it_never_asked():
    ours = arm(everywhere(hosts=ALL[:-1]))
    assert only_the_hosts_ours_asked(ours, RETAIL) == []
    red = judge.ours_problems(ours, RETAIL, HOSTS)
    assert len(red) == 3 and all(ALL[-1] in line for line in red)


def test_a_judge_of_a_type_over_all_the_hosts_passes_a_browser_that_asks_one_host_twice_and_another_not_at_all():
    ours = arm(everywhere(hosts=ALL[2:]) + asked(ALL[0], a=2, aaaa=2) + asked(ALL[1], a=0, aaaa=0))
    assert type_over_all_the_hosts(ours, RETAIL) == []
    red = judge.ours_problems(ours, RETAIL, HOSTS)
    assert sorted(red) == sorted(["%s %s, A: ours 2, retail 1" % (judge.TOP, ALL[0]), "%s %s, AAAA: ours 2, retail 1" % (judge.TOP, ALL[0]),
                                  "%s %s, A: ours 0, retail 1" % (judge.TOP, ALL[1]), "%s %s, AAAA: ours 0, retail 1" % (judge.TOP, ALL[1])])


def test_a_judge_of_the_totals_over_all_the_hosts_passes_one_host_asked_twice_and_another_not_at_all():
    ours = arm(everywhere(hosts=ALL[2:]) + asked(ALL[0], a=2, aaaa=2, https=2) + asked(ALL[1], a=0, aaaa=0, https=0))
    assert sum(sum(row.values()) for row in ours["per_host"].values()) == sum(sum(row.values()) for row in RETAIL["per_host"].values())
    assert len(judge.ours_problems(ours, RETAIL, HOSTS)) == 6


# ------------------------------------------------------------------------------------------------------- the outcome of the visit
def part(loaded: bool = True, error: Any = None, why: Any = None) -> Dict[str, Any]:
    return {"loaded": loaded, "error": error, "why": why}


GOOD = [part()] * 4


def test_a_visit_that_loaded_every_page_and_ended_every_fetch_has_no_problem():
    assert judge.outcome_problems(GOOD) == []


def test_a_page_that_did_not_load_and_a_fetch_that_failed_are_named_by_part():
    parts = [part(), part(loaded=False, why="TimeoutError: 45000"), part(error="TypeError: NetworkError"), part()]
    assert judge.outcome_problems(parts) == ["part 2: the page did not load: TimeoutError: 45000", "part 3: the fetch failed: TypeError: NetworkError"]


def test_where_stock_loads_ours_must_load():
    ours = [part(), part(loaded=False), part(error="e"), part()]
    assert judge.against_stock(ours, GOOD) == ["part 2: the page did not load", "part 3: the fetch failed: e"]


def test_where_stock_does_not_load_ours_is_not_judged():
    stock = [part(), part(loaded=False), part(error="e"), part()]
    assert judge.against_stock([part(), part(loaded=False), part(error="e"), part(loaded=False)], stock) == ["part 4: the page did not load"]


def test_ours_that_loads_as_stock_does_is_green():
    assert judge.against_stock(GOOD, GOOD) == []


def test_a_visit_of_another_length_is_a_problem():
    assert judge.against_stock(GOOD[:3], GOOD) == ["ours visited 3 part(s) and stock 4"]


# ------------------------------------------------------------------------------------------------------- the control of the outcome: stock behind the same double
def test_a_stock_that_loaded_every_part_is_a_control():
    assert judge.stock_problems(GOOD, 4) == []


def test_a_stock_that_did_not_load_a_part_or_ended_a_fetch_with_an_error_is_a_broken_control_that_names_the_part():
    stock = [part(), part(loaded=False, why="TimeoutError: 45000"), part(error="TypeError: NetworkError"), part()]
    assert judge.stock_problems(stock, 4) == ["part 2: the page did not load: TimeoutError: 45000", "part 3: the fetch failed: TypeError: NetworkError"]


def test_a_stock_that_visited_another_number_of_parts_is_a_broken_control():
    assert judge.stock_problems(GOOD[:3], 4) == ["stock visited 3 part(s) and 4 are needed"]
    assert judge.stock_problems([], 4) == ["stock visited 0 part(s) and 4 are needed"]


# ------------------------------------------------------------------------------------------------------- the read of the questions of an arm
class FakeDoh:
    """The part of the FakeDoh of the lab that ``_questions_after`` reads: ``wait_closed`` (an event with a guard) and ``queries_after``."""

    def __init__(self, closed: bool, queries: Sequence[Any] = ()) -> None:
        self.closed, self.queries, self.waited, self.read = closed, list(queries), [], []

    def wait_closed(self, guard: float) -> bool:
        self.waited.append(guard)
        return self.closed

    def queries_after(self, start: int) -> List[Any]:
        self.read.append(start)
        return self.queries[start:]


def test_a_fakedoh_that_still_serves_a_connection_at_the_guard_is_blocked_and_no_count_is_read():
    doh = FakeDoh(closed=False, queries=[types.SimpleNamespace(name="a.test", qtype=1)])
    with pytest.raises(pytest.fail.Exception) as red:
        e2e._questions_after(types.SimpleNamespace(doh=doh), 0, "ours (behind the http proxy)")
    text = str(red.value)
    assert text.startswith("BLOCKED, no count read") and "ours (behind the http proxy)" in text and str(e2e.CLOSE_GUARD_S) in text and "Where:" in text and "How to fix:" in text, text
    assert doh.waited == [e2e.CLOSE_GUARD_S] and doh.read == [], "the guard was waited for and no question was read"


def test_a_fakedoh_that_ended_its_connections_gives_the_questions_from_the_start_index():
    doh = FakeDoh(closed=True, queries=[types.SimpleNamespace(name="old.test", qtype=1), types.SimpleNamespace(name="a.test", qtype=28)])
    assert e2e._questions_after(types.SimpleNamespace(doh=doh), 1, "retail") == [("a.test", 28)]
    assert doh.read == [1]
