"""The two verifications of what a site reads of the lookup of its name behind a proxy (``_dualstack_page_lookup``), on records made by hand.

``verify_resolvers``: who asked for the name of the page (the DoH of the lab, the proxy that resolves it to connect), ours against retail through the same double. ``verify_dns_phase``: the form of the phase of the lookup the page reads
in each context of ours, against the first visit of retail in its default context. The cases: the difference with its exact signature, the equal readings, a log that was not read, each form, blocked, a reference that makes a lookup, a lab
error, a reading that is missing, three contexts against one metre, the cells that are not in the list, the cell of the contexts and the permission of the third context. No clock is read and nothing waits.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Optional

import pytest

import _dualstack_cells as cells
import _dualstack_lookup_timing as lookup
import _dualstack_matrix as m
import _dualstack_page_lookup as pl
import _dualstack_proxies as proxies
import _proxy_class_connect_5s as connect_5s

pytestmark = pytest.mark.unit

SECOND, THIRD = m.SECOND_CONTEXT, m.THIRD_CONTEXT
NAMES_ONLY = "socks5-names-only"
CONTEXTS = connect_5s.CELL_CONTEXTS

#: One navigation entry per form of the phase of the lookup (``fetchStart`` 10).
ENTRIES: Dict[str, Dict[str, float]] = {
    lookup.SAME: {"fetchStart": 10, "domainLookupStart": 10, "domainLookupEnd": 10, "connectStart": 10},
    lookup.LATE_START: {"fetchStart": 10, "domainLookupStart": 14, "domainLookupEnd": 14, "connectStart": 14},
    lookup.LOOKUP_TIME: {"fetchStart": 10, "domainLookupStart": 10, "domainLookupEnd": 16, "connectStart": 16},
    lookup.BOTH: {"fetchStart": 10, "domainLookupStart": 14, "domainLookupEnd": 20, "connectStart": 20},
}


def visit(dest: str, shape: Optional[str], context: str = cells.DEFAULT_CONTEXT, outcome: str = cells.OUTCOME_OK, entry: Any = None) -> Dict[str, Any]:
    navigation = entry if entry is not None else (ENTRIES[shape] if shape is not None else None)
    return {"context": context, "dest": dest, "n": 1, "outcome": outcome, "timing": {"navigation": navigation, "resources": []}}


def record(*visits: Dict[str, Any], launched: bool = True) -> Dict[str, Any]:
    return {"launch": {"ok": launched}, "visits": list(visits)}


def run(rec: Dict[str, Any], doh: tuple = (), proxy: tuple = (), unread: tuple = ()) -> m.RunData:
    return m.RunData(record=rec, doh_log=[{"service": "doh", "name": name, "type": "A"} for name in doh], proxy_log=list(proxy), unread=unread)


def connect(cell: m.Cell, name: str, outcome: str = proxies.OK, road: Optional[str] = None) -> Dict[str, Any]:
    return {"proxy": road or cell.road.name, "command": "CONNECT", "target": name, "target_kind": proxies.KIND_NAME, "outcome": outcome, "port": 4443}


def judge(function: Any, cell: m.Cell, ours: m.RunData, retail: m.RunData) -> m.CellResult:
    result = m.CellResult(cell.id, [])
    function(cell, ours, retail, None, result)
    return result


def signatures(result: m.CellResult) -> List[str]:
    return [d.signature for d in result.differences]


# ---------------------------------------------------------------------------------------------------------------------------------------------- the resolvers

def test_the_cells_of_the_lists_are_read_from_the_matrix_and_the_module_of_the_class():
    assert pl.NAMES_ONLY_CELLS == tuple(c.id for c in m._names_only_cells()) == ("socks5-names-only", "http-names-only", "names-only-literal")
    assert pl.DNS_CELLS == pl.NAMES_ONLY_CELLS + (connect_5s.CELL_CONTEXTS,) and connect_5s.CELL_CONTEXTS == "connect-5s-contexts"


def test_the_two_rows_are_the_last_of_the_verifications_of_an_outcome_and_resolve():
    assert m.OUTCOME_VERIFICATIONS[-2:] == (("_dualstack_page_lookup", "verify_resolvers"), ("_dualstack_page_lookup", "verify_dns_phase"))
    assert [function for _row, function in m.outcome_verifications()[-2:]] == [pl.verify_resolvers, pl.verify_dns_phase]


def test_ours_that_asks_the_doh_and_the_proxy_against_retail_that_only_the_proxy_asks_is_a_difference_with_its_exact_signature():
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_resolvers, cell, run(record(), doh=("dual.test",), proxy=(connect(cell, "dual.test"),)), run(record(), proxy=(connect(cell, "dual.test"),)))
    assert signatures(result) == ["resolvers.dual ours=browser-doh+proxy retail=proxy"] and not result.differences[0].unmeasured and result.reference_problems == []
    assert result.readings_ours["resolvers.dual"] == "browser-doh+proxy" and result.readings_retail["resolvers.dual"] == "proxy"


def test_the_same_readings_are_no_difference():
    cell = m.cell_by_id(NAMES_ONLY)
    proxy_only = run(record(), proxy=(connect(cell, "dual.test"),))
    assert judge(pl.verify_resolvers, cell, proxy_only, run(record(), proxy=(connect(cell, "dual.test"),))).differences == []
    both = run(record(), doh=("dual.test",), proxy=(connect(cell, "dual.test"),))
    assert judge(pl.verify_resolvers, cell, both, run(record(), doh=("dual.test",), proxy=(connect(cell, "dual.test"),))).differences == []
    nobody = judge(pl.verify_resolvers, cell, run(record()), run(record()))
    assert nobody.differences == [] and nobody.readings_ours["resolvers.dual"] == "none"


def test_retail_that_asks_the_doh_and_ours_only_the_proxy_is_a_difference_too():
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_resolvers, cell, run(record(), proxy=(connect(cell, "dual.test"),)), run(record(), doh=("dual.test",), proxy=(connect(cell, "dual.test"),)))
    assert signatures(result) == ["resolvers.dual ours=proxy retail=browser-doh+proxy"]


@pytest.mark.parametrize("unread", [("doh",), ("proxy",)])
def test_a_log_that_ours_did_not_read_is_not_measured_and_red(unread):
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_resolvers, cell, run(record(), proxy=(connect(cell, "dual.test"),), unread=unread), run(record(), proxy=(connect(cell, "dual.test"),)))
    assert [(d.column, d.unmeasured) for d in result.differences] == [("resolvers.dual", True)] and "ours=unmeasured" in result.differences[0].signature and result.reference_problems == []


def test_a_log_that_retail_did_not_read_is_a_problem_of_the_reference_and_no_finding_about_ours():
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_resolvers, cell, run(record(), proxy=(connect(cell, "dual.test"),)), run(record(), proxy=(connect(cell, "dual.test"),), unread=("doh",)))
    assert result.differences == [] and len(result.reference_problems) == 1 and "did not read who asked for the name dual.test" in result.reference_problems[0]


def test_a_connect_that_the_double_did_not_serve_or_of_another_road_or_to_another_name_is_nobody():
    cell = m.cell_by_id(NAMES_ONLY)
    refused = (connect(cell, "dual.test", outcome=proxies.CONNECT_FAILED), connect(cell, "dual.test", road="another-road"), connect(cell, "v4only.test"))
    result = judge(pl.verify_resolvers, cell, run(record(), proxy=refused), run(record()))
    assert result.differences == [] and result.readings_ours["resolvers.dual"] == "none"


def test_a_literal_has_no_name_to_ask_for_and_only_the_names_of_the_workload_are_read():
    cell = m.cell_by_id("names-only-literal")
    result = judge(pl.verify_resolvers, cell, run(record(), proxy=(connect(cell, "dual.test"),)), run(record(), proxy=(connect(cell, "dual.test"),)))
    assert sorted(result.readings_ours) == ["resolvers.dual"] and result.differences == []


def test_nothing_is_read_when_the_launch_of_either_leg_failed():
    cell = m.cell_by_id(NAMES_ONLY)
    mine, theirs = run(record(), doh=("dual.test",)), run(record())
    assert judge(pl.verify_resolvers, cell, run(record(launched=False), doh=("dual.test",)), theirs).readings_ours == {}
    assert judge(pl.verify_resolvers, cell, mine, run(record(launched=False))).readings_ours == {}
    assert judge(pl.verify_resolvers, cell, mine, theirs).differences != []


def test_the_resolvers_are_read_only_on_the_cells_of_the_list():
    other = m.cell_by_id("connect-5s-doh")
    result = judge(pl.verify_resolvers, other, run(record(), doh=("dual.test",)), run(record()))
    assert result.differences == [] and result.readings_ours == {} and result.reference_problems == []


# ---------------------------------------------------------------------------------------------------------------------------------------------- the phase of the lookup

@pytest.mark.parametrize("shape", [lookup.LATE_START, lookup.LOOKUP_TIME, lookup.BOTH])
def test_each_form_against_a_retail_that_reads_no_lookup_is_a_difference_with_its_exact_signature(shape):
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", shape))), run(record(visit("dual", lookup.SAME))))
    assert signatures(result) == ["dns.dual ours=%s retail=ds=f,de=f" % shape] and not result.differences[0].unmeasured and result.reference_problems == []
    assert not any(character.isdigit() for character in result.differences[0].signature), "the milliseconds are not in the signature"


def test_two_forms_that_are_equal_to_ds_f_de_f_with_no_question_to_the_doh_are_green():
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME))), run(record(visit("dual", lookup.SAME))))
    assert result.differences == [] and result.reference_problems == [] and result.readings_ours["dns.dual"] == result.readings_retail["dns.dual"] == lookup.SAME


def test_equal_forms_with_a_question_to_the_doh_for_the_name_are_blocked_and_never_green():
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME)), doh=("dual.test",)), run(record(visit("dual", lookup.SAME))))
    assert [(d.column, d.unmeasured) for d in result.differences] == [("dns.dual", True)] and result.differences[0].signature.startswith("dns.dual ours=" + cells.BLOCKED), result.differences
    assert result.reference_problems == []
    other_name = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME)), doh=("stun.test",)), run(record(visit("dual", lookup.SAME))))
    assert other_name.differences == [], "a question for another name says nothing about this lookup"


def test_a_retail_that_reads_a_lookup_is_a_problem_of_the_reference_with_the_lines_of_the_source_and_no_finding_about_ours():
    cell = m.cell_by_id(NAMES_ONLY)
    for ours in (lookup.SAME, lookup.LOOKUP_TIME):
        result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", ours))), run(record(visit("dual", lookup.LOOKUP_TIME))))
        assert result.differences == [] and len(result.reference_problems) == 1
        assert "de>ds" in result.reference_problems[0] and "PerformanceTiming.cpp:636" in result.reference_problems[0] and "no lookup" in result.reference_problems[0], result.reference_problems


def test_an_order_that_cannot_happen_is_a_lab_error_on_either_side():
    cell = m.cell_by_id(NAMES_ONLY)
    broken = {"fetchStart": 10, "domainLookupStart": 5, "domainLookupEnd": 5}
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", None, entry=broken))), run(record(visit("dual", lookup.SAME))))
    assert result.differences == [] and len(result.reference_problems) == 1 and result.reference_problems[0].startswith("lab error: ") and "ours" in result.reference_problems[0]
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME))), run(record(visit("dual", None, entry=broken))))
    assert result.differences == [] and len(result.reference_problems) == 1 and "retail" in result.reference_problems[0]


@pytest.mark.parametrize("entry", [None, {"fetchStart": 10, "domainLookupStart": 10}, {"fetchStart": "x", "domainLookupStart": 10, "domainLookupEnd": 10}])
def test_a_reading_of_ours_that_is_missing_is_not_measured_and_red(entry):
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_dns_phase, cell, run(record({**visit("dual", None), "timing": {"navigation": entry}})), run(record(visit("dual", lookup.SAME))))
    assert [(d.column, d.unmeasured) for d in result.differences] == [("dns.dual", True)] and "ours=unmeasured" in result.differences[0].signature and result.reference_problems == []


def test_a_reading_of_retail_that_is_missing_is_a_problem_of_the_reference():
    cell = m.cell_by_id(NAMES_ONLY)
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.LOOKUP_TIME))), run(record({**visit("dual", None), "timing": {}})))
    assert result.differences == [] and len(result.reference_problems) == 1 and "did not read the phase of the lookup" in result.reference_problems[0]


def test_a_page_that_did_not_load_has_no_reading_and_says_nothing_here():
    cell = m.cell_by_id(NAMES_ONLY)
    failed = visit("dual", lookup.LOOKUP_TIME, outcome="error:timeout")
    result = judge(pl.verify_dns_phase, cell, run(record(failed)), run(record(visit("dual", lookup.SAME))))
    assert result.differences == [] and result.reference_problems == [] and result.readings_ours == {}
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.LOOKUP_TIME))), run(record(failed)))
    assert result.differences == [] and result.reference_problems == []
    assert judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.LOOKUP_TIME), launched=False)), run(record(visit("dual", lookup.SAME)))).differences == []


def test_three_contexts_are_read_against_the_same_metre_the_first_visit_of_retail_in_its_default_context():
    cell = m.cell_by_id(CONTEXTS)
    assert [c.name for c in cell.contexts] == [SECOND, THIRD]
    retail = run(record(visit("dual", lookup.SAME), visit("dual", lookup.BOTH, context=SECOND)))      # only the default context of retail is the metre
    green = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME), visit("dual", lookup.SAME, context=SECOND), visit("dual", lookup.SAME, context=THIRD))), retail)
    assert green.differences == [] and green.reference_problems == []
    assert sorted(green.readings_ours) == ["dns.ctx:second-context/dual", "dns.ctx:third-context/dual", "dns.dual"]
    red = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME), visit("dual", lookup.SAME, context=SECOND), visit("dual", lookup.LATE_START, context=THIRD))), retail)
    assert signatures(red) == ["dns.ctx:third-context/dual ours=ds>f retail=ds=f,de=f"] and red.reference_problems == []
    every = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.LOOKUP_TIME), visit("dual", lookup.BOTH, context=SECOND), visit("dual", lookup.LATE_START, context=THIRD))), retail)
    assert signatures(every) == ["dns.dual ours=de>ds retail=ds=f,de=f", "dns.ctx:second-context/dual ours=ds>f,de>ds retail=ds=f,de=f", "dns.ctx:third-context/dual ours=ds>f retail=ds=f,de=f"]


def test_blocked_is_read_in_each_context_with_the_question_to_the_doh_of_the_run():
    cell = m.cell_by_id(CONTEXTS)
    same = [visit("dual", lookup.SAME), visit("dual", lookup.SAME, context=SECOND), visit("dual", lookup.SAME, context=THIRD)]
    result = judge(pl.verify_dns_phase, cell, run(record(*same), doh=("dual.test",)), run(record(visit("dual", lookup.SAME))))
    assert [(d.column, d.unmeasured) for d in result.differences] == [("dns.dual", True), ("dns.ctx:second-context/dual", True), ("dns.ctx:third-context/dual", True)]
    assert all(d.signature.split(" ours=")[1].startswith(cells.BLOCKED) for d in result.differences)


def test_a_context_of_ours_with_no_visit_has_no_reading():
    cell = m.cell_by_id(CONTEXTS)
    result = judge(pl.verify_dns_phase, cell, run(record(visit("dual", lookup.SAME))), run(record(visit("dual", lookup.SAME))))
    assert result.differences == [] and sorted(result.readings_ours) == ["dns.dual"]


def test_the_phase_of_the_lookup_is_read_only_on_the_cells_of_the_list():
    other = m.cell_by_id("connect-5s-doh")
    result = judge(pl.verify_dns_phase, other, run(record(visit("dual", lookup.LOOKUP_TIME)), doh=("dual.test",)), run(record(visit("dual", lookup.SAME))))
    assert result.differences == [] and result.reference_problems == [] and result.readings_ours == {}
    assert "connect-5s-page-name" not in pl.DNS_CELLS and "connect-5s-doh" not in pl.DNS_CELLS


# ---------------------------------------------------------------------------------------------------------------------------------------------- the cell with two more contexts

def test_the_cell_connect_5s_contexts_has_two_contexts_on_the_road_and_the_class_of_the_cell_without_contexts():
    cell, plain = m.cell_by_id(CONTEXTS), m.cell_by_id("connect-5s-doh")
    assert cell.id in [c.id for c in connect_5s.cells()]
    assert cell.road == plain.road and cell.road.klass == plain.road.klass == connect_5s.KLASS and cell.workload == plain.workload == "dual-only" and not cell.road.names_only
    assert cell.contexts == tuple(m.Context(name, cell.road, tuple(m.reads_of(cell.workload))) for name in (SECOND, THIRD))
    assert cell.ref_outcome == plain.ref_outcome and cell.ref_context_outcome is None and plain.contexts == ()
    assert dataclasses.replace(cell) == cell


def test_the_cell_connect_5s_contexts_is_read_in_three_contexts_by_the_time_of_a_page_and_the_phase_of_the_lookup():
    cell = m.cell_by_id(CONTEXTS)
    assert [prefix for _context, prefix, _dest in m.connect_start_pages(cell, m.reads_of(cell.workload))] == ["", "ctx:second-context/", "ctx:third-context/"]


# ---------------------------------------------------------------------------------------------------------------------------------------------- the permission of the third context

def test_a_cell_judged_on_the_outcome_takes_the_second_and_the_third_context_on_its_road_and_nothing_else():
    cell = m.cell_by_id(CONTEXTS)
    reads = tuple(m.reads_of(cell.workload))
    second, third = m.Context(SECOND, cell.road, reads), m.Context(THIRD, cell.road, reads)
    assert dataclasses.replace(cell, contexts=(second,)).contexts == (second,) and dataclasses.replace(cell, contexts=(second, third)).contexts == (second, third)
    elsewhere = m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, where=m.WHERE_CTX)
    assert elsewhere != cell.road
    refused = {
        "the third alone": (third,),
        "the third before the second": (third, second),
        "a third with another name": (second, m.Context("fourth-context", cell.road, reads)),
        "three contexts": (second, third, m.Context(THIRD, cell.road, reads)),
        "a third with another destination": (second, m.Context(THIRD, cell.road, ("v4only",))),
        "a third on another road": (second, m.Context(THIRD, elsewhere, reads)),
        "a second on another road with the third": (m.Context(SECOND, elsewhere, reads), third),
    }
    for why, contexts in refused.items():
        with pytest.raises(ValueError, match="has a ref_outcome and contexts") as caught:
            dataclasses.replace(cell, contexts=contexts)
        assert "the cell %s" % cell.id in str(caught.value), why


def test_the_third_context_is_refused_on_a_cell_whose_second_context_is_on_another_road():
    cell = m.cell_by_id("by-name-socks5-context")
    other = cell.contexts[0]
    assert other.road != cell.road and dataclasses.replace(cell) == cell
    with pytest.raises(ValueError, match="has a ref_outcome and contexts"):
        dataclasses.replace(cell, contexts=(other, m.Context(THIRD, other.road, other.destinations)))
    with pytest.raises(ValueError, match="has a ref_outcome and contexts: its second-context is on the road of the cell"):
        dataclasses.replace(cell, contexts=(m.Context(SECOND, cell.road, other.destinations), m.Context(THIRD, cell.road, other.destinations)))


def test_the_permission_changes_nothing_for_the_cell_of_the_https_record_and_the_cells_that_are_not_judged_on_the_outcome():
    h3 = m.cell_by_id(m.NAMES_ONLY_H3_CELL)
    assert [c.name for c in h3.contexts] == [SECOND] and dataclasses.replace(h3) == h3
    with pytest.raises(ValueError, match="has a ref_outcome and contexts: its second-context is on the road of the cell"):
        dataclasses.replace(h3, ref_context_outcome=m.retail_through(h3.workload, h3.road))
    with_context = [c for c in m.cells_catalogue() if c.contexts and c.ref_outcome is None]
    assert with_context and all(dataclasses.replace(c) == c for c in with_context), "the cells with contexts that are not judged on the outcome keep their own contexts"
