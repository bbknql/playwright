"""A verification row of the outcome of the dual-stack matrix: every cell judged against retail through a proxy (``Cell.ref_outcome``) asks its exit through the double of that proxy.

WHY. In a cell behind a proxy the discovery of the exit goes through the proxy double of the lab, never through a declared exit (rule of ``.claude/rules/test.md``: in the cells behind a proxy the discovery of the exit really
passes through the double; it is not replaced by a declared exit). If a launch skipped the question (an exit declared by the caller, a cached answer, a probe sent around the proxy) the readings of the cell would stand on a value
that never crossed the road the cell tests, and every reading that follows (family, protocol, WebRTC) would be a reading of a different road. The proof is the pair of records ``_dualstack_matrix.check_exit_asked`` reads: the proxy served a
CONNECT to the echo port and the echo service of the lab recorded the request.

WHAT. ``verify_exit_asked`` has the signature of the rows of ``_dualstack_matrix.OUTCOME_VERIFICATIONS``: ``function(cell, ours, outcome_run, ports, result)``. It runs ``check_exit_asked`` on the records of ours in every cell that has an
outcome reference, and appends its ``Difference`` to ``result.differences``. A cell that lists ``exit-asked`` in ``Cell.checks`` is already judged by the row ``verify_outcome_checks``: this row leaves it alone, so the same missing
question is one difference and never two.

Pure: no clock, no network, no read of the machine.
"""
from __future__ import annotations

from typing import Any

#: The name of the check a cell may list in ``Cell.checks`` (``_dualstack_matrix.OUTCOME_CHECKS``), which the row ``verify_outcome_checks`` already runs.
CHECK_NAME = "exit-asked"


def verify_exit_asked(cell: Any, ours: Any, outcome_run: Any, ports: Any, result: Any) -> None:
    """Judge that the exit of ours in ``cell`` was asked through the proxy double (``check_exit_asked`` on the proxy log and the echo log of ours), unless the cell lists ``exit-asked`` in its checks: then another row has judged it."""
    if CHECK_NAME in cell.checks:
        return
    import _dualstack_matrix as matrix

    found = matrix.check_exit_asked(ours.proxy_log, ours.echo_log)
    if found is not None:
        result.differences.append(found)
