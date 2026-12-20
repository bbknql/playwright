"""The checker of the fields the client sends and the server never reads still catches what it was written for (no browser here).

``scripts/check_field_coverage.py`` is the judge of ``test_the_server_reads_every_field_the_client_sends_e2e.py``: a checker that stopped reporting is a green
e2e that proves nothing. Its ``--selftest`` holds its known-bad inputs (an operation that reads nothing, a field the operation does NOT read, an async operation,
a field read two hops away through a helper or a class table, a field read through a module function, also one imported from a sibling module, recursion between helpers that must not hang the walk, a received message that is not an input), and
this test runs it, as the script is run by hand, and is red when one case is broken.

Known-bad input: the checker with the blind spot of 2026-08-29 restored (an `async def` operation is absent from its map, so every field it reads is reported as
ignored): ``--selftest`` prints BROKEN for "a field an ASYNC operation reads is not reported" and exits 1. The green case is the state of the repository.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[1]


def test_the_selftest_of_the_field_coverage_check_has_no_broken_case():
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_field_coverage.py"), "--selftest"],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-500:]
    assert "BROKEN" not in done.stdout and " 0 broken" in done.stdout, done.stdout[-2000:]
