"""A test of the fake web row that fails is printed when it fails, so that a later timeout of the step cannot hide it.

Run 50515832747: the step "Run the fake web e2e (wrapper.e2e.fakeweb), exactly the tests of its row" of e2e.yml (jobs e2e-fakeweb and e2e-fakeweb-windows) hit its 25
minutes. One test had FAILED after 14 seconds, but pytest prints the text of a failure only in its summary, at the end, and the step was killed before it: the error and the
junit were lost. tests/_print_failures_at_once.py is a pytest plugin with one hook, `pytest_runtest_logreport`: a report that failed (in any phase) is written at once to
stderr, with its node id, its phase and its text; a report that passed or was skipped writes nothing. The two steps load it with `-p _print_failures_at_once`.

This test holds both halves, with no browser:

* the hook, on real reports: a failed one prints its node id, its phase and its error text, and flushes; a passed one and a skipped one print nothing;
* the two steps of e2e.yml (read as text, with the functions of tests/test_the_fake_web_row_runs_in_a_job_of_e2e_yml.py, never from a comment) pass `-p _print_failures_at_once`
  to pytest, and `PYTHONPATH=tests` so that the module is found (a `-p` module is imported before the conftest and the `pythonpath` of the configuration).

Known-bad inputs: a step with no `-p`, with the `-p` only in a comment, with no `PYTHONPATH=tests`. The green case is the state of the repository.
"""
from __future__ import annotations

import re

import pytest

import _print_failures_at_once as plugin
from test_the_fake_web_row_runs_in_a_job_of_e2e_yml import JOBS, WORKFLOW, _code, _job, _steps

pytestmark = pytest.mark.unit

NODE = "tests/test_fakeweb_p2_e2e.py::test_a_frame_of_another_site"
TEXT = "def test_a_frame_of_another_site():\n>       assert page.title() == 'x'\nE       AssertionError: the title is 'y'"


def _report(outcome: str, when: str = "call", longrepr=None):
    return pytest.TestReport(nodeid=NODE, location=("tests/test_fakeweb_p2_e2e.py", 1, "test_a_frame_of_another_site"), keywords={}, outcome=outcome, longrepr=longrepr, when=when)


@pytest.mark.parametrize("when", ["setup", "call", "teardown"])
def test_a_failed_report_prints_its_node_id_its_phase_and_its_error_at_once(capsys, when):
    plugin.pytest_runtest_logreport(_report("failed", when, TEXT))
    err = capsys.readouterr().err
    assert NODE in err and "(%s)" % when in err and TEXT in err


@pytest.mark.parametrize("when", ["setup", "call", "teardown"])
def test_a_passed_report_prints_nothing(capsys, when):
    plugin.pytest_runtest_logreport(_report("passed", when))
    out = capsys.readouterr()
    assert out.err == "" and out.out == ""


def test_a_skipped_report_prints_nothing(capsys):
    plugin.pytest_runtest_logreport(_report("skipped", "setup", (NODE, 1, "Skipped: not here")))
    out = capsys.readouterr()
    assert out.err == "" and out.out == ""


def _run_step(system: str, text: str) -> str:
    steps = [_code(s) for s in _steps(_job(text, JOBS[system][0]))]
    run = [s for s in steps if "-m pytest" in s]
    assert len(run) == 1, "%s: %d steps run pytest, expected 1" % (JOBS[system][0], len(run))
    return run[0]


def problems(text: str, system: str) -> list[str]:
    step, name = _run_step(system, text), JOBS[system][0]
    out = []
    if not re.search(r"(?<![\w-])-p _print_failures_at_once(?![\w-])", step):
        out.append("%s: the run does not load the plugin that prints a failure when it happens (`-p _print_failures_at_once`)" % name)
    if "PYTHONPATH=tests " not in step:
        out.append("%s: the run does not set `PYTHONPATH=tests`, so the plugin is not found" % name)
    return out


@pytest.mark.parametrize("system", sorted(JOBS))
def test_the_two_fake_web_steps_load_the_plugin(system):
    assert problems(WORKFLOW.read_text(encoding="utf-8"), system) == []


@pytest.mark.parametrize("system", sorted(JOBS))
@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda j: j.replace("-p _print_failures_at_once ", "", 1), "does not load the plugin"),
        (lambda j: j.replace("-p _print_failures_at_once ", "-p _print_failures_at_once_not ", 1), "does not load the plugin"),
        (lambda j: j.replace("-p _print_failures_at_once ", "", 1).replace("          mapfile -t ARGS", "          # -p _print_failures_at_once\n          mapfile -t ARGS", 1), "does not load the plugin"),
        (lambda j: j.replace("PYTHONPATH=tests ", "", 1), "does not set `PYTHONPATH=tests`"),
    ],
)
def test_known_bad_steps_are_refused(system, mutate, expected):
    text = WORKFLOW.read_text(encoding="utf-8")
    job = _job(text, JOBS[system][0])
    bad = mutate(job)
    assert bad != job, "the mutation did not apply: this test is stale"
    found = problems(text.replace(job, bad, 1), system)
    assert any(expected in p for p in found), found
