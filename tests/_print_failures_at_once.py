"""Prints the error of a failed test at the moment it fails, to the stderr of the run.

Why it exists: in run 50515832747 the step "Run the fake web e2e (wrapper.e2e.fakeweb), exactly the tests of its row" of e2e.yml (jobs e2e-fakeweb and
e2e-fakeweb-windows) hit its 25 minutes. One test had FAILED after 14 seconds, but pytest was killed by the step before its summary: the text of the error and the
junit were lost. pytest prints the text of a failure only in its summary at the end, so a step that is killed first shows nothing.

What it does: for a report that failed, in any phase (setup, call, teardown), it writes at once a header line (the node id and the phase) and the text of the error
(`report.longreprtext`), and flushes. A report that passed or was skipped writes nothing. It is loaded with `-p _print_failures_at_once`.

It changes no outcome: it only reads the report, it never changes it, and it adds no marker, no fixture and no option.
"""
from __future__ import annotations

import sys


def pytest_runtest_logreport(report):
    if not report.failed:
        return
    sys.stderr.write("\n===== FAILED %s (%s) =====\n%s\n" % (report.nodeid, report.when, report.longreprtext))
    sys.stderr.flush()
