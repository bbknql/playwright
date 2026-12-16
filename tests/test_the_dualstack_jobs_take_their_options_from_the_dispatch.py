"""What the jobs of the dual-stack matrix in ``.github/workflows/e2e.yml`` take from a dispatch of the workflow, read from the file with no runner.

* ``dualstack_mozlog`` (boolean, off): the Firefox log of the five diagnostic runs (``tests/_dualstack_mozlog.py``). Both jobs, Linux and Windows, hand it to the tests as ``DUALSTACK_MOZLOG``, the variable the
  module reads; a run that nobody dispatched with the option on is a normal run, with no ``MOZ_LOG``.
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
