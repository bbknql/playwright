"""The form of the lookup time a page reads (``_dualstack_lookup_timing``), ours against the user at home, on records made by hand: no browser, no network, no clock.

What is held:

* the form of an entry (``ds=f,de=f``, ``ds>f``, ``de>ds``, ``ds>f,de>ds``), an entry that was not read (``unmeasured``) and an order that cannot happen (a mistake of the lab);
* two forms that differ are a finding for every pair, among them the two cases of the road behind a proxy (a lookup phase home does not read, and a gap before a lookup of almost no time: the open defect of the changelog);
* an agreement is never made of two readings that were not measured: ours not measured is a finding that cannot be declared, home not measured is a broken control;
* only the first visit of a destination, in one context, is read; the resources are not judged;
* the text of the difference that stays on the road that takes names names this file as its test, and the finding has the shape of the difference of the matrix.
"""
from __future__ import annotations

import dataclasses
import itertools
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

import _dualstack_cells as cells
import _dualstack_lookup_timing as lt
import _dualstack_matrix as matrix

pytestmark = pytest.mark.unit

FETCH = 100.0

#: Navigation Timing numbers of each form: ``(fetchStart, domainLookupStart, domainLookupEnd, connectStart)``.
NUMBERS = {
    lt.SAME: (FETCH, FETCH, FETCH, FETCH),
    lt.LATE_START: (FETCH, 105.0, 105.0, 105.0),
    lt.LOOKUP_TIME: (FETCH, FETCH, 110.0, 110.0),
    lt.BOTH: (FETCH, 105.0, 115.0, 115.0),
}


def entry_of(f: Any, ds: Any, de: Any, cs: Any = None) -> Dict[str, Any]:
    return {"fetchStart": f, "domainLookupStart": ds, "domainLookupEnd": de, "connectStart": cs, "requestStart": de}


def shaped(shape: str) -> Dict[str, Any]:
    return entry_of(*NUMBERS[shape])


def visit(dest: str, n: int, navigation: Optional[Dict[str, Any]], context: str = cells.DEFAULT_CONTEXT, resources: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {"context": context, "dest": dest, "n": n, "timing": {"navigation": navigation, "resources": resources or []}}


def record(*visits: Dict[str, Any]) -> Dict[str, Any]:
    return {"visits": list(visits)}


def compare(ours: Dict[str, Any], home: Dict[str, Any], dests=("dual",), context: str = cells.DEFAULT_CONTEXT) -> lt.Comparison:
    return lt.compare_with_home(ours, home, list(dests), context)


# ---------------------------------------------------------------------------------------------------------------------------------------------- the form of an entry

@pytest.mark.parametrize("shape", lt.SHAPES)
def test_the_form_of_an_entry_is_told_from_its_numbers(shape):
    assert lt.lookup_shape(shaped(shape)) == shape


def test_an_entry_with_no_connect_start_is_read_by_its_lookup():
    assert lt.lookup_shape(entry_of(FETCH, 105.0, 115.0, None)) == lt.BOTH


@pytest.mark.parametrize("entry", [
    None,
    {},
    {"fetchStart": 100.0, "domainLookupStart": 100.0},
    entry_of(100.0, "100", 100.0),
    entry_of(True, 100.0, 100.0),
    entry_of(100.0, float("nan"), 100.0),
], ids=["no-entry", "empty", "missing-end", "text", "boolean", "not-finite"])
def test_an_entry_that_was_not_read_is_unmeasured(entry):
    assert lt.lookup_shape(entry) == lt.UNMEASURED


@pytest.mark.parametrize("entry", [
    entry_of(100.0, 99.0, 99.0),
    entry_of(100.0, 110.0, 105.0),
    entry_of(100.0, 100.0, 110.0, 105.0),
], ids=["start-before-fetch", "end-before-start", "connect-before-end"])
def test_an_order_that_cannot_happen_is_a_lab_error(entry):
    assert lt.is_lab_error(lt.lookup_shape(entry))


# ---------------------------------------------------------------------------------------------------------------------------------------------- two forms

def test_a_lookup_the_page_reads_where_home_reads_none_is_a_difference():
    found = compare(record(visit("dual", 1, shaped(lt.LOOKUP_TIME))), record(visit("dual", 1, shaped(lt.SAME))))
    assert [(f.column, f.signature, f.unmeasured) for f in found.differences] == [("timing.dual", "timing.dual ours=de>ds home=ds=f,de=f", False)]
    assert found.broken == [] and found.lab_errors == []


def test_a_gap_before_a_lookup_of_almost_no_time_is_a_difference():
    # The open defect of the changelog: the session waits for its own lookup, the page reads a gap after fetchStart and a DNS phase of almost zero right before connectStart.
    found = compare(record(visit("dual", 1, entry_of(FETCH, 130.0, 130.0, 130.0))), record(visit("dual", 1, shaped(lt.SAME))))
    assert [f.signature for f in found.differences] == ["timing.dual ours=ds>f home=ds=f,de=f"]
    assert found.differences[0].unmeasured is False


@pytest.mark.parametrize("mine,theirs", list(itertools.permutations(lt.SHAPES, 2)))
def test_two_different_forms_are_a_difference(mine, theirs):
    found = compare(record(visit("dual", 1, shaped(mine))), record(visit("dual", 1, shaped(theirs))))
    assert [f.signature for f in found.differences] == ["timing.dual ours=%s home=%s" % (mine, theirs)]
    assert found.broken == [] and found.lab_errors == []


@pytest.mark.parametrize("shape", lt.SHAPES)
def test_the_same_form_is_no_difference(shape):
    found = compare(record(visit("dual", 1, shaped(shape))), record(visit("dual", 1, entry_of(*(n + 1000.0 for n in NUMBERS[shape])))))
    assert found == lt.Comparison([], [], [])


# ---------------------------------------------------------------------------------------------------------------------------------------------- an absence is not an agreement

@pytest.mark.parametrize("entry", [entry_of(99.0, 98.0, 98.0), entry_of(100.0, 110.0, 105.0), entry_of(100.0, 100.0, 110.0, 105.0)],
                         ids=["start-before-fetch", "end-before-start", "connect-before-end"])
def test_an_order_that_cannot_happen_on_ours_is_a_lab_error_and_not_a_difference(entry):
    found = compare(record(visit("dual", 1, entry)), record(visit("dual", 1, shaped(lt.SAME))))
    assert found.differences == [] and found.broken == []
    assert [(e.column, e.text.split(":")[0]) for e in found.lab_errors] == [("timing.dual", "ours")]


def test_an_order_that_cannot_happen_on_home_is_a_lab_error_and_not_a_broken_control():
    found = compare(record(visit("dual", 1, shaped(lt.SAME))), record(visit("dual", 1, entry_of(100.0, 110.0, 105.0))))
    assert found.differences == [] and found.broken == []
    assert [(e.column, e.text.split(":")[0]) for e in found.lab_errors] == [("timing.dual", "home")]


def test_a_reading_ours_did_not_measure_is_never_an_agreement():
    found = compare(record(visit("dual", 1, None)), record(visit("dual", 1, shaped(lt.SAME))))
    assert [(f.signature, f.unmeasured) for f in found.differences] == [("timing.dual ours=unmeasured home=ds=f,de=f", True)]
    assert found.broken == []


def test_two_readings_that_were_not_measured_are_no_agreement():
    found = compare(record(visit("dual", 1, None)), record(visit("dual", 1, {})))
    assert [(f.signature, f.unmeasured) for f in found.differences] == [("timing.dual ours=unmeasured home=unmeasured", True)]


def test_a_reading_home_did_not_measure_is_a_broken_control():
    found = compare(record(visit("dual", 1, shaped(lt.SAME))), record(visit("dual", 1, None)))
    assert found.differences == [] and found.lab_errors == []
    assert found.broken == ["timing.dual"]


def test_ours_with_no_visit_where_home_has_one_is_not_measured():
    found = compare(record(), record(visit("dual", 1, shaped(lt.SAME))))
    assert [(f.signature, f.unmeasured) for f in found.differences] == [("timing.dual ours=unmeasured home=ds=f,de=f", True)]


# ---------------------------------------------------------------------------------------------------------------------------------------------- what is read

def test_only_the_first_visit_of_a_destination_counts():
    ours = record(visit("dual", 2, shaped(lt.BOTH)), visit("dual", 1, shaped(lt.SAME)), visit("dual", 3, shaped(lt.LOOKUP_TIME)))
    home = record(visit("dual", 1, shaped(lt.SAME)), visit("dual", 2, shaped(lt.LATE_START)))
    assert lt.lookup_shapes(ours, ["dual"]) == {"timing.dual": lt.SAME}
    assert compare(ours, home) == lt.Comparison([], [], [])


def test_a_visit_of_another_context_is_ignored():
    ours = record(visit("dual", 1, shaped(lt.BOTH), context="other"), visit("dual", 2, shaped(lt.SAME)))
    home = record(visit("dual", 1, shaped(lt.SAME)))
    assert lt.lookup_shapes(ours, ["dual"]) == {"timing.dual": lt.SAME}
    assert compare(ours, home) == lt.Comparison([], [], [])


def test_the_context_that_is_asked_for_is_the_one_read():
    ours = record(visit("dual", 1, shaped(lt.BOTH), context="other"), visit("dual", 1, shaped(lt.SAME)))
    assert lt.lookup_shapes(ours, ["dual"], "other") == {"timing.dual": lt.BOTH}


def test_a_destination_with_no_visit_is_not_asked_for():
    ours = record(visit("dual", 1, shaped(lt.SAME)))
    assert lt.lookup_shapes(ours, ["dual", "v6only"]) == {"timing.dual": lt.SAME}
    assert compare(ours, ours, dests=("dual", "v6only")) == lt.Comparison([], [], [])


def test_the_resources_are_not_judged():
    odd = [{"name": "https://a.test/x", "fetchStart": 10.0, "domainLookupStart": 0.0, "domainLookupEnd": 0.0, "connectStart": 0.0, "requestStart": 0.0}]
    ours = record(visit("dual", 1, shaped(lt.SAME), resources=odd))
    home = record(visit("dual", 1, shaped(lt.SAME)))
    assert compare(ours, home) == lt.Comparison([], [], [])


def test_the_columns_follow_the_order_of_the_destinations():
    ours = record(visit("a", 1, shaped(lt.BOTH)), visit("b", 1, shaped(lt.BOTH)))
    home = record(visit("a", 1, shaped(lt.SAME)), visit("b", 1, shaped(lt.SAME)))
    assert [f.column for f in compare(ours, home, dests=("b", "a")).differences] == ["timing.b", "timing.a"]


# ---------------------------------------------------------------------------------------------------------------------------------------------- the text and its type

def test_the_text_of_the_road_that_takes_names_names_this_test():
    assert Path(__file__).name in lt.NAMES_ROAD_DIFFERENCE
    assert "CONNECT" in lt.NAMES_ROAD_DIFFERENCE and "domainLookupStart" in lt.NAMES_ROAD_DIFFERENCE


def test_a_finding_has_the_shape_of_the_difference_of_the_matrix():
    assert [f.name for f in dataclasses.fields(lt.Finding)] == [f.name for f in dataclasses.fields(matrix.Difference)]
