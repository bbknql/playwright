"""The judgement of the e2e of ``test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type_e2e.py`` is the one written in ``_doh_questions_per_host.py`` (no browser, no lab).

The e2e counts the DoH questions of a visit of new names, for each host (the pages and the third parties of the visit) and each type (HTTPS on ``_<port>._https.<host>``, A, AAAA), in retail Firefox connected directly and in ours behind a
proxy, for names that have an A record and for names that have an A and an AAAA record. The expected number is the one of the reference run of the same test, host by host and type by type: ours must ask no more than retail, and a type or a name
that retail does not ask and ours does is red. Retail with Happy Eyeballs on from the start asks the A record twice (HTTPS 1, A 2, AAAA 1: run 50545071210), so the one-of-each is no expected number (``MEASURED``). The defect the cell exists for
is ours asking one more AAAA than retail (1, 2, 2 against 1, 2, 1): it is red for every host (``test_ours_with_one_aaaa_more_than_the_measured_retail_is_red_with_the_message_of_each_host_and_type``). A judge that looks at less than the host
and the type passes it, and each of those is written here and shown to pass the defect while the judge of the e2e is red: the totals, the set of types, and a type summed over all the hosts.

A question on ``_<port>._https.<host>`` of a host of the visit is about that host whatever its port (``test_an_https_question_on_the_name_of_another_port_is_about_the_host_and_compared``), the run of stock behind the same
double must have loaded every part or the control is broken (``stock_problems``), and the read of the questions of an arm that the FakeDoh never finished serving is the red ``BLOCKED`` and counts nothing
(``test_a_fakedoh_that_still_serves_a_connection_at_the_guard_is_blocked_and_no_count_is_read``). The FakeDoh answers the A and the AAAA of a name that has both addresses (``test_a_name_with_two_addresses_answers_the_a_and_the_aaaa``).
"""
from __future__ import annotations

import struct
import types
from typing import Any, Dict, List, Mapping, Sequence

import pytest

import _doh_questions_per_host as judge
import _doh_servers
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


#: What retail asked for every host in the run of the cell (Happy Eyeballs on from the start, names with only an A record): HTTPS 1, A 2, AAAA 1.
MEASURED = arm(everywhere(1, 2, 1))
#: One of each, which is not what retail asks and is no expected number: the reference of a run that asked so is judged by what it asked.
RETAIL = arm(everywhere())


# ------------------------------------------------------------------------------------------------------- the judges that look at less
def totals_per_host(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: the number of questions of each host, whatever their types."""
    return [host for host in HOSTS if sum(ours["per_host"][host].values()) > sum(retail["per_host"][host].values())]


def set_of_types(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: the types each host was asked, however many times."""
    return [host for host in HOSTS if set(ours["per_host"][host]) != set(retail["per_host"][host])]


def type_over_all_the_hosts(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """The judge the e2e must not be: each type summed over every host of the visit."""
    def total(arm_: Mapping[str, Any]) -> Dict[str, int]:
        sums: Dict[str, int] = {}
        for row in arm_["per_host"].values():
            for label, n in row.items():
                sums[label] = sums.get(label, 0) + n
        return sums

    return [label for label in set(total(ours)) | set(total(retail)) if total(ours).get(label, 0) > total(retail).get(label, 0)]


# ------------------------------------------------------------------------------------------------------- the control
def test_a_reference_that_asks_one_of_each_for_every_host_can_be_trusted():
    assert judge.control_problems(RETAIL, HOSTS) == []


def test_the_reference_that_retail_gives_with_happy_eyeballs_on_is_a_control_and_no_count_is_written_in_the_judge():
    assert judge.control_problems(MEASURED, HOSTS) == []
    assert judge.control_problems(arm(everywhere(1, 2, 2)), HOSTS, dual_stack=True) == []
    assert judge.control_problems(arm(everywhere(0, 3, 5)), HOSTS) == [], "the count is the reference's own"


def test_a_reference_that_never_asked_a_host_is_a_broken_control_and_names_the_host_and_what_it_asked():
    broken = judge.control_problems(arm(everywhere(1, 2, 1, hosts=ALL[:-1])), HOSTS)
    assert len(broken) == 1 and ALL[-1] in broken[0] and judge.THIRD in broken[0] and "HTTPS 0, A 0, AAAA 0" in broken[0], broken


def test_a_reference_with_no_a_question_for_a_host_is_a_broken_control_whatever_else_it_asked():
    broken = judge.control_problems(arm(everywhere(hosts=ALL[1:]) + asked(ALL[0], a=0)), HOSTS)
    assert len(broken) == 1 and ALL[0] in broken[0] and "A question" in broken[0] and "HTTPS 1, A 0, AAAA 1" in broken[0], broken


def test_a_reference_with_no_aaaa_question_is_a_broken_control_for_names_that_have_an_aaaa_record_and_not_for_the_others():
    no_aaaa = arm(everywhere(1, 2, 0))
    broken = judge.control_problems(no_aaaa, HOSTS, dual_stack=True)
    assert len(broken) == len(HOSTS) and all("AAAA" in line for line in broken), broken
    assert judge.control_problems(no_aaaa, HOSTS, dual_stack=False) == [], "names that have only an A record: no AAAA is needed"


def test_a_reference_with_no_https_question_is_a_broken_control_only_for_a_name_the_lab_serves_an_https_record_of():
    none = arm(everywhere(0, 2, 1))
    assert judge.control_problems(none, HOSTS) == [] and judge.control_problems(none, HOSTS, https_served=[]) == []
    broken = judge.control_problems(none, HOSTS, https_served=[TOPS[1]])
    assert len(broken) == 1 and TOPS[1] in broken[0] and "HTTPS" in broken[0], broken


def test_a_visit_with_no_host_of_a_role_is_a_broken_control():
    only_pages = {h: judge.TOP for h in TOPS}
    broken = judge.control_problems(judge.count(everywhere(hosts=TOPS), only_pages, PORT), only_pages)
    assert broken == ["the visit has no %s: the reference says nothing of it" % judge.THIRD], broken
    assert any(judge.TOP in line for line in judge.control_problems(judge.count([], {h: judge.THIRD for h in THIRDS}, PORT), {h: judge.THIRD for h in THIRDS}))


def test_a_reference_that_asked_a_type_that_is_not_one_of_the_three_is_a_control_and_ours_asking_it_is_red():
    reference = arm(everywhere(1, 2, 1) + [(ALL[2], 64)])
    assert judge.control_problems(reference, HOSTS) == []
    assert judge.ours_problems(arm(everywhere(1, 2, 1) + [(ALL[2], 64)]), reference, HOSTS) == []
    red = judge.ours_problems(arm(everywhere(1, 2, 1) + [(ALL[2], 64)] * 2), reference, HOSTS)
    assert red == ["%s %s, TYPE64: ours 2, retail 1" % (judge.TOP, ALL[2])], red
    assert judge.ours_problems(arm(everywhere(1, 2, 1) + [(ALL[3], 64)]), MEASURED, HOSTS) == ["%s %s, TYPE64: ours 1, retail 0" % (judge.TOP, ALL[3])], "a type retail does not ask"


# ------------------------------------------------------------------------------------------------------- ours
def test_ours_that_asks_what_the_measured_retail_asks_is_green():
    assert judge.ours_problems(arm(everywhere(1, 2, 1)), MEASURED, HOSTS) == []


def test_ours_that_asks_less_than_retail_is_green_and_so_is_ours_that_never_asked_a_host():
    assert judge.ours_problems(arm(everywhere(1, 1, 1)), MEASURED, HOSTS) == [], "A once where retail asks it twice"
    assert judge.ours_problems(arm(everywhere(0, 0, 0)), MEASURED, HOSTS) == []
    assert judge.ours_problems(arm(everywhere(hosts=ALL[:-1])), MEASURED, HOSTS) == [], "a host ours never asked about"


def test_the_order_of_the_questions_is_no_part_of_the_count():
    assert judge.ours_problems(arm(list(reversed(everywhere(1, 2, 1)))), MEASURED, HOSTS) == []


def test_ours_with_one_aaaa_more_than_the_measured_retail_is_red_with_the_message_of_each_host_and_type():
    red = judge.ours_problems(arm(everywhere(1, 2, 2)), MEASURED, HOSTS)
    for host, role in HOSTS.items():
        assert [line for line in red if host in line] == ["%s %s, AAAA: ours 2, retail 1" % (role, host)], host
    assert len(red) == len(HOSTS)


def test_the_defect_of_one_https_and_two_a_and_two_aaaa_against_one_of_each_is_red_for_every_host():
    red = judge.ours_problems(arm(everywhere(1, 2, 2)), RETAIL, HOSTS)
    for host, role in HOSTS.items():
        lines = [line for line in red if host in line]
        assert sorted(lines) == sorted(["%s %s, %s: ours 2, retail 1" % (role, host, label) for label in ("A", "AAAA")]), (host, lines)
    assert len(red) == 2 * len(HOSTS)


def test_the_message_says_for_a_host_and_a_type_how_many_ours_asked_and_how_many_retail_did():
    ours = arm(everywhere(hosts=[h for h in ALL if h != THIRDS[1]]) + asked(THIRDS[1], https=0, a=1, aaaa=3))
    assert judge.ours_problems(ours, RETAIL, HOSTS) == ["%s %s, AAAA: ours 3, retail 1" % (judge.THIRD, THIRDS[1])]


def test_one_host_that_is_asked_twice_is_red_and_only_that_host():
    red = judge.ours_problems(arm(everywhere(hosts=[h for h in ALL if h != TOPS[2]]) + asked(TOPS[2], aaaa=2)), RETAIL, HOSTS)
    assert red == ["%s %s, AAAA: ours 2, retail 1" % (judge.TOP, TOPS[2])]


def test_an_a_question_on_the_https_name_is_not_an_a_question_of_the_host():
    red = judge.ours_problems(arm(everywhere() + [("_%d._https.%s" % (PORT, TOPS[0]), judge.QTYPE_A)]), RETAIL, HOSTS)
    assert red == ["%s %s, A on the HTTPS name: ours 1, retail 0" % (judge.TOP, TOPS[0])]


def test_an_https_question_on_the_plain_name_is_not_the_https_question_of_the_origin():
    red = judge.ours_problems(arm(everywhere(https=0) + [(TOPS[1], judge.QTYPE_HTTPS)] + [("_%d._https.%s" % (PORT, h), judge.QTYPE_HTTPS) for h in ALL if h != TOPS[1]]), RETAIL, HOSTS)
    assert red == ["%s %s, HTTPS on the plain name: ours 1, retail 0" % (judge.TOP, TOPS[1])], "the HTTPS question of the origin ours did not ask is fewer than retail's: green"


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


def test_the_question_on_the_name_of_another_port_that_retail_asks_too_is_green_and_a_missing_one_is_green_too():
    both = [("_80._https.%s" % TOPS[0], judge.QTYPE_HTTPS)]
    reference = arm(everywhere() + both)
    assert judge.control_problems(reference, HOSTS) == [], "the reference is judged by what it asked, and it asked the A of every host"
    assert judge.ours_problems(arm(everywhere() + both), reference, HOSTS) == []
    assert judge.ours_problems(RETAIL, reference, HOSTS) == [], "fewer than retail"
    red = judge.ours_problems(arm(everywhere() + both * 2), reference, HOSTS)
    assert red == ["%s %s, HTTPS of port 80: ours 2, retail 1" % (judge.TOP, TOPS[0])], red


def test_the_https_question_on_the_name_of_another_port_instead_of_the_one_of_the_origin_is_red_for_the_new_name():
    ours = arm(everywhere(hosts=[h for h in ALL if h != TOPS[3]]) + [("_443._https.%s" % TOPS[3], judge.QTYPE_HTTPS), (TOPS[3], judge.QTYPE_A), (TOPS[3], judge.QTYPE_AAAA)])
    red = judge.ours_problems(ours, RETAIL, HOSTS)
    assert red == ["%s %s, HTTPS of port 443: ours 1, retail 0" % (judge.TOP, TOPS[3])], red


def test_the_questions_are_counted_by_role():
    assert judge.by_role(arm(everywhere(1, 2, 2)), HOSTS) == {judge.TOP: {"HTTPS": 4, "A": 8, "AAAA": 8}, judge.THIRD: {"HTTPS": 4, "A": 8, "AAAA": 8}}


# ------------------------------------------------------------------------------------------------------- what a judge of less passes, and the judge of the e2e does not
def test_a_judge_of_the_totals_passes_a_browser_that_asks_a_where_retail_asks_https():
    ours = arm(everywhere(0, 3, 1))        # no HTTPS question, three A: four questions for every host, as retail
    assert totals_per_host(ours, MEASURED) == []
    red = judge.ours_problems(ours, MEASURED, HOSTS)
    assert len(red) == len(HOSTS) and all("A: ours 3, retail 2" in line for line in red)


def test_a_judge_of_the_set_of_types_passes_the_defect():
    ours = arm(everywhere(1, 2, 2))
    assert set_of_types(ours, MEASURED) == []
    assert len(judge.ours_problems(ours, MEASURED, HOSTS)) == len(HOSTS)


def test_a_judge_of_a_type_over_all_the_hosts_passes_a_browser_that_asks_one_host_twice_and_another_not_at_all():
    ours = arm(everywhere(hosts=ALL[2:]) + asked(ALL[0], a=2, aaaa=2) + asked(ALL[1], a=0, aaaa=0))
    assert type_over_all_the_hosts(ours, RETAIL) == []
    red = judge.ours_problems(ours, RETAIL, HOSTS)
    assert sorted(red) == sorted(["%s %s, A: ours 2, retail 1" % (judge.TOP, ALL[0]), "%s %s, AAAA: ours 2, retail 1" % (judge.TOP, ALL[0])])


def test_a_judge_of_the_totals_over_all_the_hosts_passes_one_host_asked_twice_and_another_not_at_all():
    ours = arm(everywhere(hosts=ALL[2:]) + asked(ALL[0], a=2, aaaa=2, https=2) + asked(ALL[1], a=0, aaaa=0, https=0))
    assert sum(sum(row.values()) for row in ours["per_host"].values()) == sum(sum(row.values()) for row in RETAIL["per_host"].values())
    assert len(judge.ours_problems(ours, RETAIL, HOSTS)) == 3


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


# ------------------------------------------------------------------------------------------------------- the FakeDoh answers a name that has two addresses
def answers_of(names: Dict[str, Any], name: str, qtype: int):
    """``(rcode, [rdata of each answer])`` of the response the zone ``names`` gives to a question."""
    response = _doh_servers.answer_for(names, _doh_servers.parse_query(_doh_servers.encode_query(name, qtype)))
    _ident, flags, _qd, count, _ns, _ar = struct.unpack("!6H", response[:12])
    out, at = [], 12 + len(_doh_servers.parse_query(_doh_servers.encode_query(name, qtype)).question)
    for _ in range(count):
        _pointer, rtype, _cls, _ttl, length = struct.unpack("!HHHIH", response[at:at + 12])
        out.append((rtype, response[at + 12:at + 12 + length]))
        at += 12 + length
    return flags & 0xF, out


def test_a_name_with_one_address_is_answered_as_it_always_was():
    names = {"v4.test": "127.0.0.1", "v6.test": "::1"}
    assert answers_of(names, "v4.test", judge.QTYPE_A) == (0, [(1, bytes([127, 0, 0, 1]))])
    assert answers_of(names, "v4.test", judge.QTYPE_AAAA) == (0, [])
    assert answers_of(names, "v6.test", judge.QTYPE_AAAA) == (0, [(28, bytes(15) + bytes([1]))])
    assert answers_of(names, "v6.test", judge.QTYPE_A) == (0, [])
    assert answers_of(names, "nobody.test", judge.QTYPE_A)[0] == 3


def test_a_name_with_two_addresses_answers_the_a_and_the_aaaa():
    names = {"both.test": ("127.0.0.1", "::1")}
    assert answers_of(names, "both.test", judge.QTYPE_A) == (0, [(1, bytes([127, 0, 0, 1]))])
    assert answers_of(names, "both.test", judge.QTYPE_AAAA) == (0, [(28, bytes(15) + bytes([1]))])
    assert answers_of(names, "both.test", judge.QTYPE_HTTPS) == (0, []), "the lab serves no HTTPS record of a name"


def test_the_address_of_a_name_with_two_addresses_in_the_zone_is_the_first_and_a_name_with_one_is_as_before():
    doh = _doh_servers.FakeDoh({"both.test": ("127.0.0.1", "::1"), "one.test": "127.0.0.2"})
    try:
        assert doh.address_of("both.test") == "127.0.0.1" and doh.address_of("one.test") == "127.0.0.2" and doh.address_of("none.test") is None
    finally:
        doh.close()


# ------------------------------------------------------------------------------------------------------- the two shapes of names of the cell
def a_lab(https_records: Dict[str, bytes] = None, records: Dict[Any, bytes] = None):
    return types.SimpleNamespace(h2_site=types.SimpleNamespace(port=PORT), doh=types.SimpleNamespace(names={}, https_records=https_records or {}, records=records or {}))


def test_the_dual_stack_names_have_both_addresses_and_the_https_name_is_left_as_the_lab_made_it():
    lab = a_lab()
    lab.doh.names["_%d._https.n1.zone.test" % PORT] = "127.0.0.1"
    e2e.make_dual_stack(lab, ["https://n1.zone.test:%d/x" % PORT, "https://t1.test:%d/" % PORT])
    assert lab.doh.names["n1.zone.test"] == ("127.0.0.1", "::1") and lab.doh.names["t1.test"] == ("127.0.0.1", "::1")
    assert lab.doh.names["_%d._https.n1.zone.test" % PORT] == "127.0.0.1"


def test_the_hosts_the_lab_serves_an_https_record_of_are_none_for_the_cell_and_the_ones_that_have_a_record_otherwise():
    assert e2e.https_served_hosts(a_lab(), HOSTS) == []
    assert e2e.https_served_hosts(a_lab(https_records={"_%d._https.%s" % (PORT, TOPS[0]): b"x"}), HOSTS) == [TOPS[0]]
    assert e2e.https_served_hosts(a_lab(records={("_%d._https.%s" % (PORT, THIRDS[2]), judge.QTYPE_HTTPS): b"x", ("_%d._https.%s" % (PORT, TOPS[1]), judge.QTYPE_A): b"x"}), HOSTS) == [THIRDS[2]]


def test_the_reference_of_each_shape_is_made_once_when_it_is_first_asked_for_and_a_broken_control_is_kept_as_the_text_of_it(monkeypatch):
    made: List[str] = []

    def retail_reference(lab, tops, thirds):
        made.append(tops[0])
        if tops[0] == "broken-page":
            raise e2e.BrokenControl("BROKEN CONTROL, no finding about ours: x")
        return {"per_host": {}, "other": {}, "parts": []}

    monkeypatch.setattr(e2e, "_retail_reference", retail_reference)
    references = e2e.References(None, {e2e.A_ONLY: (["a-page"], ["a-third"]), e2e.DUAL_STACK: (["broken-page"], ["d-third"])})
    assert made == [], "nothing is run before a shape is asked for"
    first = references.of(e2e.A_ONLY)
    assert references.of(e2e.A_ONLY) is first and first["broken"] is None and made == ["a-page"]
    assert references.of(e2e.DUAL_STACK) == {"broken": "BROKEN CONTROL, no finding about ours: x"} and references.of(e2e.DUAL_STACK)["broken"] and made == ["a-page", "broken-page"]


def test_the_cell_has_the_two_shapes_and_both_kinds_of_proxy_make_four_cases():
    assert e2e.SHAPES == (e2e.A_ONLY, e2e.DUAL_STACK) and e2e.DUAL_ADDRESSES == ("127.0.0.1", "::1")
    marks = [m for m in e2e.test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type.pytestmark if m.name == "parametrize"]
    assert sorted(m.args[0] for m in marks) == ["kind", "shape"]
    sizes = {m.args[0]: len(m.args[1]) for m in marks}
    assert sizes["shape"] * sizes["kind"] == 4
