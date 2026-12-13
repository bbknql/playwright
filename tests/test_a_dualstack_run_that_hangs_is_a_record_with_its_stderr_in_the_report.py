"""A dual-stack run that hangs is cut by its own deadline before the job of its leg is cancelled, and what it wrote is kept in the report folder the workflows upload.

THE KNOWN-BAD INPUT. ``CASE_DEADLINE_S`` was 1500 s for a run, and every dual-stack row of ``ci/required-suites.json`` has ``timeout_minutes`` 15 (900 s): a run that hung was never cut by its own
deadline, GitHub cancelled the job first, and nothing named the run. The stderr of each run was kept in the work folder of the lab, which no workflow uploads.

What is held, with no browser and no lab:

* ``CASE_DEADLINE_S`` is below the timeout of every ``wrapper.e2e.dualstack.*`` row of ``ci/required-suites.json``;
* ``execute`` cuts a run that hangs at ``CASE_DEADLINE_S`` and its record names the run;
* the stderr and the record (``out.json``) of a run are in ``DUALSTACK_REPORT_DIR/runs`` when that variable is set (the folder the workflows upload with ``if: always()``), and in the work folder of the
  lab when it is not.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest

import _dualstack_matrix as matrix
import test_dualstack_matrix_e2e as e2e

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
SUITES: List[Dict[str, Any]] = json.loads((ROOT / "ci" / "required-suites.json").read_text(encoding="utf-8"))
LEG_ROWS = [r for r in SUITES if str(r["id"]).startswith("wrapper.e2e.dualstack.")]


def test_the_deadline_of_a_run_is_below_the_timeout_of_every_dualstack_job():
    assert LEG_ROWS, "the file has the rows of the dual-stack legs"
    for row in LEG_ROWS:
        assert e2e.CASE_DEADLINE_S < row["timeout_minutes"] * 60, "%s: a run may last %.0f s and its job %d s: a hung run is cut by GitHub before it is cut here" % (
            row["id"], e2e.CASE_DEADLINE_S, row["timeout_minutes"] * 60)


def _world(tmp_path: Path) -> e2e.World:
    log = tmp_path / "services.jsonl"
    log.write_text("", encoding="utf-8")
    ports = matrix.Ports(site=1, hint=2, stun=3, echo=4, proxies={})
    return e2e.World(platform="linux", work=tmp_path / "work", ports=ports, ca_bundle=tmp_path / "ca.pem", geoip=tmp_path / "geoip.mmdb", prefix=lambda net: [], services_log=log, proxy_logs=[],
                     trap_log=None, description={})


def _child(monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    monkeypatch.setattr(e2e, "_command", lambda executor, side, case, out, world: [sys.executable, "-c", code, str(out)])


def test_a_run_that_hangs_is_a_record_that_names_it_and_its_stderr_is_in_the_report_folder(tmp_path, monkeypatch):
    _child(monkeypatch, "import sys, time; sys.stderr.write('the run is here\\n'); sys.stderr.flush(); time.sleep(120)")
    monkeypatch.setattr(e2e, "CASE_DEADLINE_S", 2.0)
    report = tmp_path / "report"
    monkeypatch.setenv(matrix.REPORT_VARIABLE, str(report))
    world = _world(tmp_path)
    began = time.monotonic()
    data = e2e.execute(world, "ours-hung", matrix.EXECUTOR_CELLS, "ours", {"name": "hung"}, "cli46", [], watch=False)
    assert time.monotonic() - began < 60, "the run was cut at its deadline of 2 s, not left to run its 120 s"
    message = data.record["launch"]["error"]["message"]
    assert "the run ours-hung did not end in 2 s" in message, message
    assert "the run is here" in (report / "runs" / "ours-hung.stderr.txt").read_text(encoding="utf-8"), "the stderr of the run is in the folder the workflows upload"
    assert not (world.work / "runs" / "ours-hung.stderr.txt").exists()


def test_the_record_of_a_run_is_in_the_report_folder_with_its_stderr(tmp_path, monkeypatch):
    _child(monkeypatch, "import json, sys; sys.stderr.write('done\\n'); open(sys.argv[1], 'w').write(json.dumps({'side': 'ours', 'name': 'ok', 'launch': {'ok': True}, 'errors': []}))")
    report = tmp_path / "report"
    monkeypatch.setenv(matrix.REPORT_VARIABLE, str(report))
    data = e2e.execute(_world(tmp_path), "ours-ok", matrix.EXECUTOR_CELLS, "ours", {"name": "ok"}, "cli46", [], watch=False)
    assert data.record["name"] == "ok"
    assert json.loads((report / "runs" / "ours-ok.out.json").read_text(encoding="utf-8"))["name"] == "ok"
    assert (report / "runs" / "ours-ok.stderr.txt").read_text(encoding="utf-8") == "done\n"


def test_without_a_report_folder_the_stderr_and_the_record_of_a_run_stay_in_the_work_folder_of_the_lab(tmp_path, monkeypatch):
    monkeypatch.delenv(matrix.REPORT_VARIABLE, raising=False)
    _child(monkeypatch, "import sys; sys.stderr.write('quick\\n')")
    world = _world(tmp_path)
    data = e2e.execute(world, "ours-quick", matrix.EXECUTOR_CELLS, "ours", {"name": "quick"}, "cli46", [], watch=False)
    assert "exited 0 and wrote no record: quick" in data.record["launch"]["error"]["message"]
    assert (world.work / "runs" / "ours-quick.stderr.txt").read_text(encoding="utf-8") == "quick\n"
