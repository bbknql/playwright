"""The seconds of the Linux runs of the dual-stack matrix (``tests/gates/dualstack_run_seconds.json``) are those of a browser that waits for the first update of Nimbus behind a proxy, and the rows of the registry fit a leg of the gate with them.

The case: in the final 13 of the engine (gate run 50691081411, wrapper ``b3dfd717``) the three legs ``wrapper.e2e.dualstack.linux.2`` to ``.4`` were cancelled at the 15 minutes of the job with no line of pytest, and the leg ``.1`` ended its two
parts at 13:09 and 13:19. No step was stuck: every one of the 220 browser runs of the eight parts finished, and the parts took 766 s to 1052 s of runs, where the division of the file of the time said 556 s for each. The file was made from
three runs older than ``c8900c32`` (retail starts with ``-first-startup`` whenever ours starts on a new profile), so it said 4 to 10 s for a retail run behind a proxy; since that commit the first window of retail waits, as the one of ours always did,
for the first update of Nimbus (``first-startup.timeout``, ``browser/app/profile/firefox.js`` 3603, 30 s) and the proxy of the lab does not carry that update: ``launch.returned_seconds`` of those runs is 33 to 47 s in the report of the gate
(134 of the 183 launches, none of the 49 launches with no proxy over 5 s). The seconds of the file are now those of that run, by the time between the ends of the runs of a part (``stderr.txt`` is no start in these legs), and the rows of the
registry are the parts the seconds need.

* a retail run behind a proxy takes, in the file, at least the wait of the first startup (25 s of the 30 s of the pref): a file that says 4 to 10 s for them is the stale one;
* the longest part of the division in the rows of the registry, with what a leg of the gate does around the parts, is within the ``timeout_minutes`` of the rows: the setup of the leg before the matrix (63 s in the job of ``linux.1`` of run
  50691081411: 23:43:11 to 23:44:14), the pytest of a part over its runs (14 s: 790 s of pytest for 776 s of runs) and the close and the upload after it (8 s: 23:57:34 to 23:57:42), the numbers of the run.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import _dualstack_matrix as m

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
SECONDS = json.loads((ROOT / "tests" / "gates" / "dualstack_run_seconds.json").read_text(encoding="utf-8"))["seconds"]

#: What a retail run behind a proxy takes at least: the wait for the first update of Nimbus, 30 s by ``first-startup.timeout``, less the margin of a run that ends sooner (the measured ones are 34 to 44 s).
FIRST_STARTUP_WAIT_S = 25
#: What a leg of the gate does besides the runs of its parts, read in the job of ``wrapper.e2e.dualstack.linux.1`` of run 50691081411 (see the module text).
LEG_SETUP_S, PYTEST_OVER_THE_RUNS_S, LEG_CLOSE_S = 63, 14, 8
#: The runs of a part vary around the seconds of the division: the parts of the same weight took 766 s to 1052 s in the gate (a fifth over and under their mean), so the division must keep a fifth in hand.
SPREAD = 1.2


def linux_rows() -> list:
    rows = json.loads((ROOT / "ci" / "required-suites.json").read_text(encoding="utf-8"))
    return [row for row in rows if row["id"].startswith("wrapper.e2e.dualstack.linux.")]


def test_a_retail_run_behind_a_proxy_takes_in_the_file_the_wait_of_the_first_startup():
    behind_a_proxy = {name: taken for name, taken in SECONDS.items() if name.startswith("retail-clipx_")}
    assert len(behind_a_proxy) >= 30, "the file holds the retail runs behind a proxy"
    short = sorted((taken, name) for name, taken in behind_a_proxy.items() if taken < FIRST_STARTUP_WAIT_S)
    assert not short, "%d of the %d retail runs behind a proxy take less than %d s in the file, the first startup of retail waits for Nimbus about 30 s there (the shortest: %r)" % (
        len(short), len(behind_a_proxy), FIRST_STARTUP_WAIT_S, short[:3])


def test_the_longest_part_of_the_linux_division_and_what_a_leg_of_the_gate_does_around_it_fit_the_limit_of_every_row():
    rows = linux_rows()
    labs = 2      # the parts a leg runs at the same time (DUALSTACK_PREFIXES "d1 d2" of the gate and of e2e.yml)
    parts = m.plan_parts(m.cells_catalogue(), len(rows) * labs, "linux")
    longest = max(part.seconds for part in parts)
    for row in rows:
        limit = 60 * row["timeout_minutes"]
        need = longest * SPREAD + PYTEST_OVER_THE_RUNS_S + LEG_SETUP_S + LEG_CLOSE_S
        assert need <= limit, "%s: the longest of the %d parts takes %.0f s of runs by the file (%.0f s with the spread of %.1f, and the leg around it), and the row has %d s" % (
            row["id"], len(parts), longest, need, SPREAD, limit)
