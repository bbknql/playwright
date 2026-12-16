"""What the jobs of the dual-stack matrix in ``.github/workflows/e2e.yml`` take from a dispatch of the workflow, read from the file with no runner.

* ``dualstack_mozlog`` (boolean, off): the Firefox log of the five diagnostic runs (``tests/_dualstack_mozlog.py``). Both jobs, Linux and Windows, hand it to the tests as ``DUALSTACK_MOZLOG``, the variable the
  module reads; a run that nobody dispatched with the option on is a normal run, with no ``MOZ_LOG``.
* the core of the "ours" leg: both jobs install, in every run and not only in a dispatch, the commit ``DUALSTACK_CORE_REF`` of ``oss-invisible/core`` (74.88.0); the input ``core_ref`` of a dispatch replaces it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_mozlog as mozlog  # noqa: E402

pytestmark = pytest.mark.unit

#: The core of the lab: the commit of oss-invisible/core that is 74.88.0 (the version ``pyproject.toml`` pins), the "ours" leg of the matrix.
CORE_COMMIT = "018713f235a52c398b44030529147af44c794645"
WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "e2e.yml"
JOBS = ("e2e-dualstack-linux", "e2e-dualstack-windows")


def jobs() -> Dict[str, str]:
    """The text of each job of the workflow, by its name (a job starts at a line of two spaces and its name, and ends at the next one)."""
    text = WORKFLOW.read_text(encoding="utf-8")
    start = text.index("\njobs:\n")
    parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\s*$", text[start:])
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def inputs() -> str:
    text = WORKFLOW.read_text(encoding="utf-8")
    return text[text.index("  workflow_dispatch:"):text.index("\npermissions:")]


def test_the_dispatch_has_a_boolean_option_for_the_firefox_log_and_it_is_off_by_default() -> None:
    declared = inputs()
    block = declared[declared.index("      dualstack_mozlog:"):]
    block = block.split("\n      core_ref:")[0] if "\n      core_ref:" in block else block
    assert "default: false" in block and "type: boolean" in block and "required: false" in block, block


def test_both_dualstack_jobs_hand_the_option_to_the_tests_under_the_name_the_module_reads() -> None:
    found = jobs()
    for name in JOBS:
        assert name in found, "%s is not a job of the workflow: %s" % (name, sorted(found))
        assert "      %s: ${{ inputs.dualstack_mozlog && '1' || '' }}" % mozlog.OPTION in found[name], "%s does not set %s from the input" % (name, mozlog.OPTION)
        assert mozlog.diagnostic({mozlog.OPTION: "1"}) is True and mozlog.diagnostic({mozlog.OPTION: ""}) is False


def test_no_other_job_sets_the_option_so_no_normal_run_logs() -> None:
    found = jobs()
    assert [name for name, body in found.items() if mozlog.OPTION in body and name not in JOBS] == [], "only the dual-stack jobs read the option"


def test_the_core_of_the_lab_is_one_commit_of_the_workflow_and_both_jobs_install_it_in_every_run() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    top = text[:text.index("\njobs:\n")]
    assert re.findall(r"(?m)^  DUALSTACK_CORE_REF: ([0-9a-f]+)$", top) == [CORE_COMMIT], "the one place that names the core of the lab is the env of the workflow"
    assert len(CORE_COMMIT) == 40
    found = jobs()
    for name in JOBS:
        body = found[name]
        step = body[body.index("      - name: The core of the lab"):]
        step = step[:step.index("      - name: The number of parts")]
        assert "if:" not in step, "%s installs the core of the lab only in a dispatch" % name
        assert "CORE_REF: ${{ inputs.core_ref || env.DUALSTACK_CORE_REF }}" in step, name
        assert "pip install --no-deps --force-reinstall \"invisible-core @ git+https://github.com/oss-invisible/core@${CORE_REF}\"" in step, name


def test_the_commit_of_the_lab_is_the_core_the_wrapper_pins_and_no_other_place_of_the_workflow_names_a_core_commit() -> None:
    pin = re.search(r'"invisible_core==([0-9.]+)"', (WORKFLOW.parent.parent.parent / "pyproject.toml").read_text(encoding="utf-8"))
    assert pin is not None and pin.group(1) == "74.88.0", "the commit of the lab is the 74.88.0 of the pin: change both together"
    text = WORKFLOW.read_text(encoding="utf-8")
    assert re.findall(r"\b[0-9a-f]{40}\b(?=\s*$)", text, flags=re.M).count(CORE_COMMIT) == 1
