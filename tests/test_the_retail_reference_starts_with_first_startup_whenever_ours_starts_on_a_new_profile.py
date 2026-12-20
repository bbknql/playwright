"""The retail reference of a run starts with ``-first-startup`` whenever the browser of ours it is read against starts on a new profile, the rule of the core and not a list of cells (``_dualstack_matrix``).

THE KNOWN-BAD INPUT. The core gives a profile with no ``compatibility.ini`` the flag ``-first-startup`` (``invisible_core/juggler/connection.py``, the test of ``compatibility.ini`` before ``argv.append("-first-startup")``), and Firefox then
runs ``FirstStartup`` before the first window, waiting for Normandy and the first Nimbus update up to ``first-startup.timeout`` (``toolkit/modules/FirstStartup.sys.mjs`` 63, 126-128; ``browser/app/profile/firefox.js`` 3603). Ours has a
``compatibility.ini`` only in the runs that come back from a model; every other run of ours is a new profile. The retail reference of the cells through a road started with no flag: in the cells whose double holds or refuses the names of
Mozilla (``gateway-several-addresses``, ``socks5-reply4-every-name-but-the-document-names-only``) the launch of ours waited about 30.5 s on Linux and on Windows, against 4-6 s of retail: two launches that were not the same work.

Without a browser and without the lab (the catalogue and the cases it builds):

* every reference of the catalogue has the flag exactly when the run it stands for is not one that comes back from a model (``observed_by_the_control``), but for the one reference that is a new profile although it could come back (remote-cli46);
* the reference of the outcome of every cell through a road, the run ``launch.deadline`` takes as its meter, has the flag and its case carries it; the two cells of the measure are in the list by that rule;
* the rule is tied to what ours really does (``returns_cell``: ours comes back from a model only when the side is ours in process and the control observes the run): the pair of the run of ours of every cell has the flag exactly
  when ours is on a new profile, remote-cli46 included, and the one cell whose reference is no pair of its run is named;
* the id of a run is what it was (the flag is in it only where it is not what the rule gives) and a run that only starts with the flag makes no read of the rollouts;
* a value written in the constructor says otherwise, and the case of every reference is one the lab accepts.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_cells as cells  # noqa: E402
import _dualstack_matrix as matrix  # noqa: E402
import test_dualstack_matrix_e2e as e2e  # noqa: E402
import test_dualstack_matrix_verdict as verdict  # noqa: E402

pytestmark = pytest.mark.unit

THE_TWO_CELLS = ("gateway-several-addresses", "socks5-reply4-every-name-but-the-document-names-only")


def all_references() -> List[matrix.Reference]:
    found = {}
    for cell in matrix.cells_catalogue():
        for ref in cell.references:
            found[ref.id] = ref
    return list(found.values())


def test_a_reference_has_the_flag_exactly_when_the_run_it_stands_for_does_not_come_back_from_a_model() -> None:
    refs = all_references()
    assert len(refs) > 50 and any(r.road is not None for r in refs) and any(r.road is None for r in refs)
    for ref in refs:
        by_the_rule = not matrix.observed_by_the_control(ref.executor, ref.road, ref.workload)
        if ref.reads_the_rollouts:      # the reference of remote-cli46: new although it could come back
            assert ref.id == "cli46/standard/first-startup" and ref.first_startup is True and by_the_rule is False
        else:
            assert ref.first_startup is by_the_rule, "%s: the flag is the rule of the core" % ref.id
            assert ref.first_startup is matrix.ours_starts_on_a_new_profile(ref.executor, ref.road, ref.workload)
        assert e2e.returns_reference(ref) is (not ref.first_startup and matrix.observed_by_the_control(ref.executor, ref.road, ref.workload))


def test_the_outcome_reference_of_every_cell_through_a_road_starts_as_ours_does_on_a_new_profile() -> None:
    through_a_road = [c for c in matrix.cells_catalogue() if c.ref_outcome is not None]
    assert len(through_a_road) > 20
    for cell in through_a_road:
        assert e2e.returns_cell(cell) is False, "%s: a run through a road is no browser that comes back, so its profile has no compatibility.ini" % cell.id
        assert cell.ref_outcome.first_startup is True, "%s: the retail it is read against starts as ours does" % cell.id
        case = matrix.build_reference_case(cell.ref_outcome, verdict.fake_ports(), "ca.pem")
        assert case["first_startup"] is True and "model_reads" not in case, cell.id


#: The one cell whose ``ref_family`` is not read against the run of ours of the cell: its workload (``contexts``) is no workload the control observes, so ours is on a new profile, while its home-line reference is the run of another
#: workload (``dual-only``) that every cell of the family shares and that comes back from a model. The pairing of this cell is no pair of its run, named here and nowhere else: a second such cell is red.
FAMILY_NOT_A_PAIR = {"context-a"}


def pairs_of_ours(cell: matrix.Cell) -> List[matrix.Reference]:
    """The references that stand for the run of ours of ``cell``: the one of the outcome of a cell through a road, the one of each of its contexts, and the home-line reference of a cell with no road whose run is of the same kind
    (executor and workload). The home line of a cell with a road (``ref_family``, ``ref_udp``) is a baseline of another run and no pair."""
    found = [r for r in (cell.ref_outcome, cell.ref_context_outcome) if r is not None]
    family = cell.ref_family
    if family is not None and cell.road is None and (family.executor, family.workload) == (cell.executor, cell.workload):
        found.append(family)
    return found


def test_the_flag_of_the_reference_of_every_cell_is_the_state_of_ours_not_the_rule_read_again() -> None:
    covered, not_pairs = 0, set()
    for cell in matrix.cells_catalogue():
        ours_is_new = not e2e.returns_cell(cell)      # the run of ours has a compatibility.ini only where it comes back from a model: the side ours in process, observed by the control
        for ref in pairs_of_ours(cell):
            covered += 1
            assert ref.first_startup is ours_is_new, "%s: retail %s %s -first-startup and ours is %s" % (cell.id, ref.id, "starts with" if ref.first_startup else "starts without", "on a new profile" if ours_is_new else "a browser that came back")
        family = cell.ref_family
        if family is not None and cell.road is None and cell.side == e2e.RETURNING_CELL_SIDE and family not in pairs_of_ours(cell):
            not_pairs.add(cell.id)
    assert covered > 70, "the pairs of the catalogue are read: %d" % covered
    assert not_pairs == FAMILY_NOT_A_PAIR, "the cells whose home-line reference is read against another kind of run: %s" % sorted(not_pairs)
    remote = matrix.cell_by_id("remote-cli46")
    assert remote.side == "ours-remote" and e2e.returns_cell(remote) is False and remote.ref_family.first_startup is True, "remote-cli46: ours-remote serves no persistent profile, so ours is new and its reference starts with the flag (the one explicit value)"
    direct = matrix.cell_by_id("direct-cli46")
    assert e2e.returns_cell(direct) is True and direct.ref_family.first_startup is False, "the cell that comes back is read against the reference that comes back"


@pytest.mark.parametrize("cell_id", THE_TWO_CELLS)
def test_the_two_cells_of_the_measure_have_a_retail_reference_that_starts_with_first_startup_by_the_rule(cell_id: str) -> None:
    cell = matrix.cell_by_id(cell_id)
    assert cell.ref_outcome is not None and cell.ref_outcome.road is not None and cell.ref_outcome.first_startup is True
    assert matrix.build_reference_case(cell.ref_outcome, verdict.fake_ports(), "ca.pem")["first_startup"] is True
    assert cell.ref_outcome.id.endswith("/dual-only") and not cell.ref_outcome.id.endswith(matrix.FIRST_STARTUP_ID), "the id of the run is as it was"


def test_the_rule_is_one_function_of_the_run_and_a_value_in_the_constructor_says_otherwise() -> None:
    road = matrix.cell_by_id("gateway-several-addresses").road
    assert matrix.ours_starts_on_a_new_profile(matrix.EXECUTOR_CELLS, None, "standard") is False, "the run the control observes comes back from a model, whose profile has a compatibility.ini"
    assert matrix.ours_starts_on_a_new_profile(matrix.EXECUTOR_CELLS, road, "dual-only") is True
    assert matrix.ours_starts_on_a_new_profile(matrix.EXECUTOR_PLAIN, None, "plain") is True
    assert matrix.Reference("cli46", "standard").first_startup is False and matrix.Reference("cli46", "standard").id == "cli46/standard"
    assert matrix.Reference("clipx", "dual-only", road=road).first_startup is True
    explicit_false = matrix.Reference("clipx", "dual-only", road=road, first_startup=False)
    assert explicit_false.first_startup is False and explicit_false.id != matrix.Reference("clipx", "dual-only", road=road).id, "a run that is not what the rule gives is a run of its own"
    assert matrix.Reference("clipx", "dual-only", road=road, first_startup=True) == matrix.Reference("clipx", "dual-only", road=road)


def test_the_ids_of_the_runs_are_as_they_were_but_the_one_of_remote_cli46_and_no_run_but_that_one_makes_the_reads() -> None:
    carrying = [r.id for r in all_references() if r.id.endswith(matrix.FIRST_STARTUP_ID)]
    assert carrying == ["cli46/standard/first-startup"], "the flag is in the id only where it is not what the rule gives"
    assert not any("no-" + matrix.FIRST_STARTUP_ID in r.id for r in all_references())
    assert [r.id for r in all_references() if r.reads_the_rollouts] == carrying
    for ref in all_references():
        case = matrix.build_reference_case(ref, verdict.fake_ports(), "ca.pem")
        assert ("model_reads" in case) is ref.reads_the_rollouts, ref.id


def test_the_case_of_every_reference_is_one_the_lab_accepts() -> None:
    for ref in all_references():
        case = matrix.build_reference_case(ref, verdict.fake_ports(), "ca.pem")
        parsed = cells.parse_case(case, "retail")
        assert parsed["first_startup"] is ref.first_startup, ref.id
        assert (parsed["profile_model"] is None) or not parsed["first_startup"], ref.id
