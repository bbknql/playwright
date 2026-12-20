"""The unit job of tests.yml installs the third-party packages from the hashed lock of the wrapper, before the core and before the package.

The rule (no network, no browser: the workflow file is read):

* The unit suite ran on whatever the package index held the minute the job started. A new release of a dependency (hyperframe 6.2.0 on 20/12, 38 minutes after a
  green round on 6.1.0) turned a test of the h2 reader red in every branch round with no change of ours. The wrapper has a lock with the hash of every file of
  every version (`ci/py-lock/gate.txt`, ci-03) that the install job and the user-install job already read; the unit job reads it too, with `--require-hashes`.
* It goes BEFORE the wheel of the core built from the branch and before the install of the package: what those two ask for (`h2>=4,<5`, `cryptography>=41`, ...)
  is then already there at the version of the lock, and the install of the package adds only the package. After them, the index would have chosen the versions.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
TESTS_YML = ROOT / ".github" / "workflows" / "tests.yml"
LOCK = "ci/py-lock/gate.txt"
CORE_FROM_BRANCH = "./.github/actions/core-from-branch"


def _job(text, name):
    """The block of the job `name`: from its line (two spaces of indent) to the next job, a line of the same indent that names one."""
    m = re.search(r"^  %s:[ ]*\n" % re.escape(name), text, re.M)
    assert m, "no job %r in .github/workflows/tests.yml" % name
    nxt = re.search(r"^  [A-Za-z0-9_-]+:[ ]*\n", text[m.end():], re.M)
    return text[m.start():m.end() + nxt.start()] if nxt else text[m.start():]


def _steps(job):
    """The steps of a job block, each as its text without the leading dash (a step starts with six spaces and a dash)."""
    return re.split(r"(?m)^      - ", job)[1:]


def _code(step):
    """The step without its comment lines: a comment that names the lock is not a step that installs it."""
    return "\n".join(line for line in step.splitlines() if not line.lstrip().startswith("#"))


def _unit_steps():
    return _steps(_job(TESTS_YML.read_text(encoding="utf-8"), "unit"))


def _index_of_the_lock_step(steps):
    found = [i for i, s in enumerate(steps) if re.search(r"pip install\b[^\n]*-r %s\b" % re.escape(LOCK), _code(s))]
    assert found, ("the unit job of tests.yml has no step that installs %s: its packages are the ones the index holds the minute the job runs, "
                   "and a new release of a dependency turns the suite red with no change of ours. Add a step `python -m pip install --require-hashes -r %s` "
                   "before the core and the package (rule: the unit job reads the lock of the wrapper, ci-03)" % (LOCK, LOCK))
    assert len(found) == 1, "the unit job installs %s in %d steps (%s), one is the rule" % (LOCK, len(found), found)
    return found[0]


def test_the_unit_job_installs_the_hashed_lock_of_the_wrapper_with_require_hashes():
    steps = _unit_steps()
    step = _code(steps[_index_of_the_lock_step(steps)])
    assert "--require-hashes" in step, "the step that installs %s must refuse a file whose hash is not in the lock (--require-hashes): %r" % (LOCK, step)
    assert (ROOT / LOCK).is_file(), "the lock the unit job installs is not in the repository: %s" % LOCK


def test_the_lock_is_installed_before_the_core_of_the_branch_and_before_the_package():
    steps = _unit_steps()
    at = _index_of_the_lock_step(steps)
    core = [i for i, s in enumerate(steps) if CORE_FROM_BRANCH in _code(s)]
    package = [i for i, s in enumerate(steps) if re.search(r"pip install\b[^\n]*(-e\s+\"?\.|\"?\.\[)", _code(s))]
    assert core, "the unit job installs no core built from the branch (%s): the order cannot be read" % CORE_FROM_BRANCH
    assert package, "the unit job has no step that installs the package (`pip install -e \".[dev]\"`): the order cannot be read"
    assert at < min(core), ("the lock is installed at step %d, after the core built from the branch at step %d: the core would pull its own packages from the index "
                            "first" % (at, min(core)))
    assert at < min(package), ("the lock is installed at step %d, after the install of the package at step %d: the package would pull its packages from the "
                               "index first" % (at, min(package)))
