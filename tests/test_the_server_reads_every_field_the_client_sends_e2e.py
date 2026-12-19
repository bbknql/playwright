"""The Python server reads every parameter the client sends in an ordinary session: a field that crosses the wire and that nobody reads is red (the session opens a browser).

The inventory that counts operations cannot see this defect, and it has happened twice: an operation that exists, answers, and throws its argument away
(`newContext` kept the options of the caller and sent none of them to the browser, so a session that declared a time zone reported the host's; `updateSubscription`
was a no-op for `fileChooser`, the one event the engine does not report until it is asked to intercept). Both looked wired. The test compares what crosses
the wire with what the code reads:

  * the SENT side is measured: ``scripts/capture_protocol.py`` runs an ordinary session (launch, page, goto, click, fill, title, content, a dialog, close) against a
    local server and records every message the client puts on the transport, the way the engine under test answers it. A protocol declaration says what MAY be
    sent; the trace says what IS;
  * the READ side is the code: ``scripts/check_field_coverage.py`` walks, from each operation of ``_juggler/server.py``, the helpers it calls and the class tables it
    names, and reports each parameter of the trace that no part of that walk mentions, unless it is named in the checker's ``DELIBERATE`` with the reason.

Both are the scripts of the repository, imported and not copied: the test has no logic of its own about what a field is. The hooks the recorder puts on the
transport are put back when the session ends (the same process runs every other e2e test).

Known-bad input: the checker's own cases (``test_the_field_coverage_check_keeps_its_cases.py`` runs its ``--selftest``: an operation that reads nothing, a field
two hops away, an async operation). Here the green case is the state of the repository, and a trace with no `goto`, `click` or `fill` is red: a recorder pointed at
the wrong class produces an empty trace, and an empty trace reads as a server that is covered.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import capture_protocol  # noqa: E402  (the recorder of the session)
import check_field_coverage  # noqa: E402  (the check: the same functions the script runs)

#: Methods an ordinary session of the recorder always sends: without them the trace is not a session.
SESSION_METHODS = ("goto", "click", "fill")


def test_the_server_reads_every_field_the_client_sends(firefox_binary, tmp_path):
    out = tmp_path / "trace.json"
    assert capture_protocol.capture(firefox_binary, out) == 0
    trace = json.loads(out.read_text(encoding="utf-8"))

    sent = check_field_coverage.sent_fields(trace)
    missing = [m for m in SESSION_METHODS if m not in sent]
    assert not missing, "the trace of the session has no %s: the recorder did not see the client (sent: %s)" % (", ".join(missing), ", ".join(sorted(sent)))

    faults = check_field_coverage.audit(trace, check_field_coverage.SERVER.read_text(encoding="utf-8"))
    assert faults == [], (
        "an operation ignores what the client gives it. Each is a decision (name it in DELIBERATE of scripts/check_field_coverage.py with the reason) or a feature that "
        "silently does nothing:\n" + "\n".join("  %s: the client sends %s and nothing in the server reads it" % (method, fields) for method, fields in faults))
