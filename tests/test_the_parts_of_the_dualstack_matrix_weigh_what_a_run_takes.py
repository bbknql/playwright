"""The parts of the dual-stack matrix, on Linux and on Windows, are weighed by the seconds a run takes on that system, not by the visits it makes (``_dualstack_matrix.plan_parts``).

A run of a browser that goes through a proxy whose exit has only IPv6 takes minutes while one with the same number of visits elsewhere takes seconds, so a division that counts visits gave one part more than twice the
time of another. The seconds of every run of the Linux legs of one run of the matrix are in ``tests/gates/dualstack_run_seconds.json``, those of the Windows legs of several runs (the longest of each name) in ``tests/gates/dualstack_run_seconds_windows.json``
(the source and the way they were read are written in each). On Windows the same run is not the same time: in run 50541882455, one of the runs the Windows file comes from, the longest runs are two of ours (``ours-http-525-late`` 98 s and ``ours-udp-every-port-socks5-names-only`` 96 s), while the seven retail references behind a SOCKS5 proxy (``retail-clipx_socks5-*_standard`` and ``retail-clipx_socks5-both-v4-names-only-udp-carries-every-port_standard``) took 4 to 6 s; in the earlier run 50532641522 those seven took 94 to 98 s there (the six that run on Linux too took 6 to 8 s on Linux).

* no part takes more, by the seconds of its system, than the mean of the parts plus the longest single run (a division by whole runs cannot be sure of less), and the division by visits does take more;
* the division keeps every cell once and the diagnoses in one part, the same set of cells as the division by visits;
* a measured run takes its measure on its system, and a run with no measure takes the seconds of the longest run measured on that system.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

import pytest

import _dualstack_matrix as m

pytestmark = pytest.mark.unit

SECONDS = json.loads((Path(__file__).resolve().parent / "gates" / "dualstack_run_seconds.json").read_text(encoding="utf-8"))["seconds"]
SECONDS_WINDOWS = json.loads((Path(__file__).resolve().parent / "gates" / "dualstack_run_seconds_windows.json").read_text(encoding="utf-8"))["seconds"]
SECONDS_OF = {"linux": SECONDS, "windows": SECONDS_WINDOWS}
PARTS = 8          # the parts of the Linux rows of ci/required-suites.json


def parts_of_the_rows(system: str) -> int:
    """The parts the jobs of ``system`` run: its rows ``wrapper.e2e.dualstack.<system>.*`` of ci/required-suites.json, one part each (the step of e2e.yml that sets DUALSTACK_PARTS counts them the same way)."""
    rows = json.loads((Path(__file__).resolve().parent.parent / "ci" / "required-suites.json").read_text(encoding="utf-8"))
    return len([row for row in rows if row["id"].startswith("wrapper.e2e.dualstack.%s." % system)])


PARTS_WINDOWS = parts_of_the_rows("windows")


def name(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-." else "_" for c in text)


def run_names(part: m.PartPlan) -> List[str]:
    """The names, in the files of the report, of the browser runs of a part."""
    names = [name("ours-" + c.id) for c in part.cells] + [name("retail-" + r.id) for r in part.references]
    if part.diagnostics:
        names += [name("retail-" + r.id) for r in m.DIAGNOSTICS] + [name(side + d.id) for d in m.PROXY_DIAGNOSES for side in ("ours-", "retail-")]
    return names


LONGEST = max(SECONDS.values())
LONGEST_OF = {system: max(seconds.values()) for system, seconds in SECONDS_OF.items()}


def measured_seconds(part: m.PartPlan, system: str = "linux") -> float:
    """What the file of ``system`` says the runs of the part took; a run it does not list (a cell or a reference added after the run the file comes from) takes the seconds of the longest measured run, as ``PartPlan.seconds`` counts it
    (the third bullet of this module): counted as 0 it would hide from the quota the runs the division did weigh, and a part that holds none of them would look heavier than it is."""
    return sum(SECONDS_OF[system].get(n, LONGEST_OF[system]) for n in run_names(part))


def quota(everything, system: str = "linux", total: int = PARTS) -> float:
    """The most a part may take: the mean of the parts (everything once, over the number of parts) plus the longest single run."""
    (single,) = m.plan_parts(everything, 1, system)
    return measured_seconds(single, system) / total + max(SECONDS_OF[system].get(n, LONGEST_OF[system]) for n in run_names(single))


def test_no_part_of_the_linux_division_takes_more_than_the_mean_plus_the_longest_run():
    everything = m.cells_catalogue()
    parts = m.plan_parts(everything, PARTS, "linux")
    longest = max(parts, key=measured_seconds)
    assert measured_seconds(longest) <= quota(everything), "part %d of %d takes %.0f s by the seconds of the file, more than %.0f s (the mean of the parts plus the longest run)" % (
        longest.index, PARTS, measured_seconds(longest), quota(everything))


def test_the_division_by_visits_is_over_that_quota_so_the_quota_can_be_red():
    everything = m.cells_catalogue()
    parts = m.plan_parts(everything, PARTS, "linux", weigh=m.weigh_visits)
    assert max(measured_seconds(p) for p in parts) > quota(everything), "the quota does not tell the division by visits from the division by seconds"


def test_no_part_of_the_windows_division_takes_more_than_the_mean_plus_the_longest_run():
    """The seconds are those of the Windows legs of the runs named in ``tests/gates/dualstack_run_seconds_windows.json`` (the longest of each name): there the longest runs are two of ours, 96 s and 98 s, and a division
    that counts visits puts more browser in one part than the quota allows, where the division by seconds keeps every part within it. In the earlier run 50532641522, made before the WebRTC probe of the control was corrected,
    seven retail references behind a SOCKS5 proxy took 94 to 98 s each, and the division by visits put four of them in one part, 950 s of browser, over the 15 minutes of the job."""
    everything = m.cells_catalogue()
    parts = m.plan_parts(everything, PARTS_WINDOWS, "windows")
    longest = max(parts, key=lambda p: measured_seconds(p, "windows"))
    limit = quota(everything, "windows", PARTS_WINDOWS)
    assert measured_seconds(longest, "windows") <= limit, "part %d of %d takes %.0f s by the seconds of the Windows file, more than %.0f s (the mean of the parts plus the longest run)" % (
        longest.index, PARTS_WINDOWS, measured_seconds(longest, "windows"), limit)


def test_the_division_by_visits_is_over_that_quota_on_windows_so_the_quota_can_be_red():
    everything = m.cells_catalogue()
    parts = m.plan_parts(everything, PARTS_WINDOWS, "windows", weigh=m.weigh_visits)
    assert max(measured_seconds(p, "windows") for p in parts) > quota(everything, "windows", PARTS_WINDOWS), "the quota does not tell the division by visits from the division by seconds on Windows"


#: What the Windows job spends besides the browser runs of its part, in seconds: the steps before the matrix (65 s in the job of part 5 of run 50583121783: 04:55:10 to 04:56:15), the lab that the matrix builds (22 s before its first
#: test reads its first line) and the steps after (20 to 30 s).
JOB_AROUND_THE_RUNS_S = 120


def windows_job_limit_seconds() -> int:
    """The ``timeout-minutes`` of the job ``e2e-dualstack-windows`` in .github/workflows/e2e.yml, in seconds: the time its part has to be done in, whatever the part."""
    text = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "e2e.yml").read_text(encoding="utf-8")
    job = text[text.index("\n  e2e-dualstack-windows:"):]
    return 60 * int(re.search(r"\n    timeout-minutes: (\d+)", job).group(1))


def test_the_windows_job_runs_as_many_parts_as_its_rows_and_each_part_of_that_division_fits_the_limit_of_the_job():
    """The parts the job runs are the rows ``wrapper.e2e.dualstack.windows.*`` of ci/required-suites.json (``PARTS_WINDOWS``) and the matrix of the job names each of them once; the seconds of the longest part of the division
    in that many parts (a run with no measure at the seconds of the longest measured run, as the division counts it) and what the job does around them are within the ``timeout-minutes`` of the job."""
    text = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "e2e.yml").read_text(encoding="utf-8")
    job = text[text.index("\n  e2e-dualstack-windows:"):]
    assert json.loads("[" + re.search(r"\n        part: \[([0-9, ]+)\]", job).group(1) + "]") == list(range(1, PARTS_WINDOWS + 1)), "the matrix of the job is the parts of the rows"
    everything = m.cells_catalogue()
    parts = m.plan_parts(everything, PARTS_WINDOWS, "windows")
    assert all(part.cells for part in parts)
    longest = max(part.seconds for part in parts)
    assert longest + JOB_AROUND_THE_RUNS_S <= windows_job_limit_seconds(), "the longest part takes %.0f s of browser by the seconds of the file, and the job has %d s in all" % (longest, windows_job_limit_seconds())


def test_the_division_the_windows_job_ran_before_is_over_the_limit_of_the_job_so_the_limit_can_be_red(monkeypatch):
    """On a table of seconds written here (every run of the Windows division takes 30 s, whatever it is), four parts of Windows take 990 to 1020 s of browser each: more than the job has with what it does around them, and six parts
    take about 690 s at most: within it. The table is the input of the test and not the file of the seconds, so the limit can be red whatever that file says."""
    everything = m.cells_catalogue()
    invented = {run: 30.0 for run, _visits in m.plan_parts(everything, 1, "windows")[0].named_runs}
    monkeypatch.setattr(m, "run_seconds", lambda platform="linux": invented)
    monkeypatch.setattr(m, "longest_measured_run", lambda platform="linux": 30.0)
    four = max(part.seconds for part in m.plan_parts(everything, 4, "windows"))
    assert four + JOB_AROUND_THE_RUNS_S > windows_job_limit_seconds(), "the limit of the job does not tell four parts from the parts of the job"
    six = max(part.seconds for part in m.plan_parts(everything, 6, "windows"))
    assert six < four and six + JOB_AROUND_THE_RUNS_S <= windows_job_limit_seconds()


@pytest.mark.parametrize("total", range(1, 13))
def test_the_division_by_seconds_keeps_the_cells_and_the_diagnoses_of_the_division_by_visits(total):
    everything = m.cells_catalogue()
    by_seconds = m.plan_parts(everything, total, "linux")
    by_visits = m.plan_parts(everything, total, "linux", weigh=m.weigh_visits)
    found = [c.id for p in by_seconds for c in p.cells]
    assert len(found) == len(set(found)) and sorted(found) == sorted(c.id for p in by_visits for c in p.cells) == sorted(c.id for c in everything)
    assert [p.diagnostics for p in by_seconds].count(True) == 1 and [p.diagnostics for p in by_visits].count(True) == 1
    for p in by_seconds:
        assert list(p.references) == list(dict.fromkeys(r for c in p.cells for r in m.needed_references(c, m.perimeter(c, "linux")))), "a part runs the references of its own cells and no other"


@pytest.mark.parametrize("total", range(1, 13))
def test_both_systems_are_divided_by_the_seconds_measured_on_that_system(total):
    """Windows was divided by visits: in run 50532641522 seven of its retail references behind a SOCKS5 proxy took 94 to 98 s each (the six that run on Linux too took 6 to 8 s on Linux) and the division by visits put four of them in the part 4, 950 s of browser; in run 50541882455, one of the runs of the file now, the part 4 of the division by visits has 494 s of browser and no part of the division by seconds more than 334 s."""
    everything = m.cells_catalogue()
    assert m.plan_parts(everything, total, "windows") == m.plan_parts(everything, total, "windows", weigh=m.weigh_seconds)
    assert m.plan_parts(everything, total, "linux") == m.plan_parts(everything, total, "linux", weigh=m.weigh_seconds)


def test_the_division_the_windows_job_runs_is_not_the_division_by_visits():
    everything = m.cells_catalogue()
    assert m.plan_parts(everything, PARTS_WINDOWS, "windows") != m.plan_parts(everything, PARTS_WINDOWS, "windows", weigh=m.weigh_visits)


def synthetic(cell_id: str) -> m.Cell:
    return m.Cell(cell_id, "synthetic", "cli46", workload="dual-only", ref_family=m.Reference("cli46", "dual-only"))


def test_a_measured_run_takes_its_measure_and_one_that_is_not_takes_the_longest_measured_run():
    everything = m.cells_catalogue()
    cell = next(c for c in everything if name("ours-" + c.id) in SECONDS)
    assert m.PartPlan(1, (cell,), ()).seconds == SECONDS[name("ours-" + cell.id)]
    longest = max(SECONDS.values())
    assert m.longest_measured_run() == longest > 0
    unknown = synthetic("a-cell-nobody-measured")
    part = m.PartPlan(1, (unknown,), ())
    assert part.seconds == longest, "a cell with no measure costs the most any measured run took: never zero, never its count of visits"
    assert part.seconds != part.cost and part.seconds > 0
    assert m.PartPlan(1, (unknown, cell), ()).seconds == longest + SECONDS[name("ours-" + cell.id)]


def test_a_run_measured_differently_on_the_two_systems_takes_the_seconds_of_the_system_it_is_weighed_for():
    both = [n for n in SECONDS if n in SECONDS_WINDOWS and SECONDS[n] != SECONDS_WINDOWS[n]]
    cell = next(c for c in m.cells_catalogue() if name("ours-" + c.id) in both)
    key = name("ours-" + cell.id)
    assert m.PartPlan(1, (cell,), (), platform="windows").seconds == SECONDS_WINDOWS[key]
    assert m.PartPlan(1, (cell,), (), platform="linux").seconds == SECONDS[key]
    assert m.PartPlan(1, (cell,), ()).seconds == SECONDS[key], "a part with no system is a Linux part"
    reference = next(r for r in m.references_of(m.cells_catalogue()) if name("retail-" + r.id) in both)
    assert m.PartPlan(1, (), (reference,), platform="windows").seconds == SECONDS_WINDOWS[name("retail-" + reference.id)]
    assert m.PartPlan(1, (), (reference,), platform="linux").seconds == SECONDS[name("retail-" + reference.id)]


def test_a_run_with_no_measure_takes_the_longest_run_measured_on_its_own_system():
    unknown = synthetic("a-cell-nobody-measured")
    assert m.longest_measured_run("windows") == LONGEST_OF["windows"] and m.longest_measured_run("linux") == LONGEST_OF["linux"] == m.longest_measured_run()
    assert m.PartPlan(1, (unknown,), (), platform="windows").seconds == LONGEST_OF["windows"]
    assert m.PartPlan(1, (unknown,), (), platform="linux").seconds == LONGEST_OF["linux"]
    assert m.run_seconds("windows") == {n: float(v) for n, v in SECONDS_WINDOWS.items()} and m.run_seconds() == {n: float(v) for n, v in SECONDS.items()}


def test_the_file_of_seconds_of_windows_says_where_the_seconds_come_from():
    data = json.loads((Path(__file__).resolve().parent / "gates" / "dualstack_run_seconds_windows.json").read_text(encoding="utf-8"))
    assert {"source", "run", "runs", "after", "platform", "step_seconds", "seconds"} <= set(data) and data["platform"] == "windows" and data["step_seconds"] == 2
    assert data["after"] == "3afc2ca8c0f4696d2d14a42f83233112884ef948", "the file names, in 40 digits, the commit that corrected the WebRTC probe of the control: every run it comes from contains it (the script that makes the file refuses a run that does not)"
    runs = data["runs"]
    assert {r["run"] for r in runs} == {"50541882455", "50559852258", "50582914656"} and len(runs) == 3, "the longest seconds of each name are taken from these three runs, each once, and from no other"
    assert data["run"] == ", ".join(r["run"] for r in runs) and all(r["run"].isdigit() and r["run"] in data["source"] for r in runs), "every run of the file is in its provenance and in its source"
    assert all(len(r["head"]) == 40 and set(r["head"]) <= set("0123456789abcdef") for r in runs), "every run says the commit it was made on"
    assert all(isinstance(v, (int, float)) and v >= 0 and v % data["step_seconds"] == 0 for v in data["seconds"].values()), "a time read from a zip is a multiple of the step of the zip"


def test_the_file_of_seconds_says_where_the_seconds_come_from():
    data = json.loads((Path(__file__).resolve().parent / "gates" / "dualstack_run_seconds.json").read_text(encoding="utf-8"))
    assert {"source", "run", "runs", "after", "platform", "step_seconds", "seconds"} <= set(data) and data["platform"] == "linux" and data["step_seconds"] == 2
    assert data["after"] == "3afc2ca8c0f4696d2d14a42f83233112884ef948", "the file names, in 40 digits, the commit that corrected the WebRTC probe of the control: every run it comes from contains it (the script that makes the file refuses a run that does not)"
    runs = data["runs"]
    assert {r["run"] for r in runs} == {"50596823482", "50598983373", "50592152099"} and len(runs) == 3, "the longest seconds of each name are taken from these three runs, each once, and from no other"
    assert data["run"] == ", ".join(r["run"] for r in runs) and all(r["run"].isdigit() and r["run"] in data["source"] for r in runs), "every run of the file is in its provenance and in its source"
    assert all(len(r["head"]) == 40 and set(r["head"]) <= set("0123456789abcdef") for r in runs), "every run says the commit it was made on"
    assert all(isinstance(v, (int, float)) and v >= 0 and v % data["step_seconds"] == 0 for v in data["seconds"].values()), "a time read from a zip is a multiple of the step of the zip"


@pytest.mark.parametrize("platform", ["linux", "windows"])
@pytest.mark.parametrize("total", range(1, 13))
def test_the_parts_together_are_the_whole_list_of_the_cells_that_run_there_each_cell_once(platform, total):
    everything = m.cells_catalogue()
    found = [c.id for p in m.plan_parts(everything, total, platform) for c in p.cells]
    assert len(found) == len(set(found)), "a cell is in two parts"
    assert sorted(found) == sorted(c.id for c in everything if m.perimeter(c, platform).runs), "a cell is lost, or one that does not run there is in a part"


def test_the_limits_of_time_are_the_ones_there_were():
    """The weight of a part changes the division only: the deadline of a run of a browser is still the one it was."""
    import ast

    source = (Path(__file__).resolve().parent / "test_dualstack_matrix_e2e.py").read_text(encoding="utf-8")
    deadlines = [node.value.value for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "CASE_DEADLINE_S" for t in node.targets)]
    assert deadlines == [600.0]
