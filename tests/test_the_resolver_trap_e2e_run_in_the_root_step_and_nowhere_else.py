"""The e2e that ask for the resolver trap run in the root step of e2e.yml, and in none of the parts that run as the runner user (no browser here).

The resolver trap is a counting resolver that /etc/resolv.conf is pointed at, and only root can do that (tests/_leaks.py:170-179, `_trap_capability`). The rows of the parts
(``wrapper.e2e.suite.linux.N``) run as the runner user, where the gate's `INVPW_REQUIRE_TRAP=1` is not set: the `trap` fixture (tests/conftest.py) yields None, the
assertions on the machine's resolver are skipped without a word, and a test whose whole point is "the machine's resolver was not asked" goes green having
asked nothing. The candidate already runs those tests as root, in the rows ``wrapper.e2e.doh`` and ``wrapper.e2e.realness``; the rounds of this repository ran them in the parts
only. The root step of part 1 of e2e.yml (the one that runs ``wrapper.e2e.udp.exit``, with `INVPW_REQUIRE_TRAP=1` already in its environment) runs them too, by node id
(`TRAP_NODES`), with a junit of its own and an exact count (`TRAP_TESTS`, parameters included), so a trap that cannot run is a failure with its reason. This test holds that together,
reading the files as text and the rows from the list:

* the list is DERIVED, not written by hand: the test functions of the files of the rows ``wrapper.e2e.doh``, ``wrapper.e2e.realness`` and the two context rows that take a
  `trap` parameter, or use ``ResolverTrap`` or ``_trap_policy``, or take a fixture of their own file or call a helper of their own file that does (the realness tests take the module
  fixture `observed`, which starts the trap), found by the AST. What a test reaches through a helper IMPORTED from another module is not seen; every such caller is also under
  `_trap_policy.missing`, which is red where the gate requires the trap and the leg has none;
* what the root step holds (`TRAP_NODES`) is exactly that list, less the tests named in ``PENDING`` or ``NOT_IN_THE_PARTS`` below, each with its reason; a listed test that no
  longer asks for the trap, or a listed entry that the parts no longer hold (``PENDING``) or hold (``NOT_IN_THE_PARTS``), is red, so a list cannot go stale;
* no row ``wrapper.e2e.suite.linux.N`` names any node of the step (a file entry that holds one counts);
* the step runs them under `sudo -H -E env -u PYTEST_ADDOPTS -u XDG_RUNTIME_DIR INVPW_REQUIRE_TRAP=1`, with no rerun plugin, a junit of its own that the junit upload keeps, and refuses
  anything but exactly `TRAP_TESTS` tests, no failure, error or skip; the number is the number of tests the nodes collect (a collection, no browser).

Windows: the trap does not exist there (tests/_leaks.py:172-173: "the resolver trap needs Linux"), so there is nothing to move: the rows of Windows keep every one of these
tests, and tests/test_the_e2e_suite_is_accounted_for.py excludes them on Linux only.

To bring a file of ``PENDING`` into the step: delete its line here, run the derivation (the test prints what is missing), add the nodes to `TRAP_NODES` and their number to
`TRAP_TESTS`, take the file out of the rows of the parts and add its tests to the Linux exclusions of the accounting test, in the same change.

Known-bad inputs: a derived test missing from the step, a node in the step that is not derived, a node still named by a part (as a node or through its file), a stale entry of
either list, a step with no sudo, no INVPW_REQUIRE_TRAP, a rerun plugin, a count written for another list or a junit that is not uploaded; the AST on a test that takes the
trap, one that reaches it through a fixture or a helper, and one that does not ask for it. The green case is the state of the repository.
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

from test_the_root_e2e_run_in_the_root_step_and_nowhere_else import _rows, _steps, ci_verdict, row_problems

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "e2e.yml"
REQUIRED = ROOT / "ci" / "required-suites.json"
#: The rows whose files are read for tests that ask for the trap. The last two are the rows of the files named in PENDING: they are read now, so that bringing
#: those files into the step is one line (delete the entry of PENDING).
SCANNED_ROWS = ("wrapper.e2e.doh", "wrapper.e2e.realness", "wrapper.e2e.context.egress", "wrapper.e2e.context.sink")
STEP_NAME = "root e2e"
#: What the trap asks, by name: the fixture `trap`, and the two names of the test helpers that start one.
TRAP_PARAMETER = "trap"
TRAP_NAMES = frozenset({"ResolverTrap", "_trap_policy"})

#: Tests that ask for the trap and are NOT in the step yet, still in a part (or in the sandbox step) as the runner user: DECISION OF THE PM PENDING, lab-77 B 4. A file entry stands
#: for every test of it that asks for the trap; a `file::test` entry for that one. Proposal on the table: a second root step, in part 3, for the two files and the
#: turn-name file of the egress rows; the sandbox node needs user namespaces AND root, which no step has.
PENDING = {
    "tests/test_nothing_leaves_but_the_proxy_e2e.py":
        "wrapper.e2e.context.egress: asks for the trap, runs in part 3 as the runner user; decision of the pm pending, lab-77 B 4",
    "tests/test_nothing_of_a_context_leaves_but_through_its_proxy_e2e.py":
        "wrapper.e2e.context.sink: asks for the trap, runs in part 3 as the runner user; decision of the pm pending, lab-77 B 4",
    "tests/test_a_turn_name_over_tcp_goes_through_the_proxy_of_the_context_e2e.py":
        "wrapper.e2e.context.egress (the same family as the two files above): asks for the trap, runs in part 1 as the runner user; decision of the pm pending, lab-77 B 4",
    "tests/test_ice_names_by_the_context_proxy_e2e.py::test_a_gateway_without_udp_resolves_the_ice_name_then_ends_in_701":
        "runs in the sandbox step (user namespaces on, as the runner user), where the trap cannot be made: it asks for it; decision of the pm pending, lab-77 B 4",
}
#: Tests that ask for the trap and are in no row of a part, so no part can run them without it: they run only in the candidate's root rows.
NOT_IN_THE_PARTS = {
    "tests/test_a_new_name_costs_dns_time_behind_a_proxy_e2e.py":
        "wrapper.e2e.doh only: it needs the retail Firefox as its control, which the whole-suite rows do not have (tests/test_the_e2e_suite_is_accounted_for.py)",
}


# ------------------------------------------------------------------------------------------------ the derivation
def asks_for_the_trap(source: str) -> list[str]:
    """The names of the test functions of a module that ask for the resolver trap: they take the `trap` parameter or use a TRAP_NAMES name, or take a fixture or call a helper
    of the same module that does. Sorted."""
    funcs = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
    memo: dict[str, bool] = {}

    def asks(name: str, stack: tuple = ()) -> bool:
        if name in memo:
            return memo[name]
        if name in stack:
            return False
        node = funcs[name]
        params = {a.arg for a in node.args.args + node.args.kwonlyargs}
        used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        found = TRAP_PARAMETER in params or bool(used & TRAP_NAMES)
        if not found:
            found = any(asks(other, stack + (name,)) for other in (params | used) & set(funcs) if other != name)
        memo[name] = found
        return found

    return sorted(n for n in funcs if n.startswith("test") and asks(n))


def _files(rows: dict, row_ids=SCANNED_ROWS) -> list[str]:
    return sorted({entry.split("::", 1)[0] for rid in row_ids for entry in rows[rid]["tests"]})


def derived_nodes(rows: dict, read=lambda path: (ROOT / path).read_text(encoding="utf-8")) -> list[str]:
    return sorted("%s::%s" % (f, name) for f in _files(rows) for name in asks_for_the_trap(read(f)))


def _covers(entry: str, node: str) -> bool:
    return node.split("::", 1)[0] == entry if "::" not in entry else node == entry


# ------------------------------------------------------------------------------------------------ the step
def _root_step(text: str) -> str:
    found = [body for name, body in _steps(text) if STEP_NAME in name]
    assert len(found) == 1, "e2e.yml has %d steps for the root e2e, expected 1" % len(found)
    return found[0]


def step_nodes(step: str) -> list[str]:
    """The node ids of TRAP_NODES (a folded block of the env of the step), in the order written."""
    found = re.search(r"^ +TRAP_NODES: >-\n((?: {12}\S.*\n)+)", step, re.M)
    return " ".join(found.group(1).split()).split() if found else []


def step_count(step: str) -> int | None:
    found = re.search(r'^ +TRAP_TESTS: "(\d+)"$', step, re.M)
    return int(found.group(1)) if found else None


def problems(step: str, text: str, derived: list[str], rows: dict, parts: dict, pending: dict, absent: dict) -> list[str]:
    """-> why the step is not the derived list, out of the parts, and run as it must (empty if it is). `rows` is {id: row} of the list, `parts` {part: entries} of the rows of the Linux parts."""
    out: list[str] = []
    nodes = step_nodes(step)
    if not nodes:
        return ["the root step has no TRAP_NODES block (a folded `>-` list of node ids under its env)"]
    if len(nodes) != len(set(nodes)) or nodes != sorted(nodes):
        out.append("TRAP_NODES is not sorted and unique")
    left = {n for n in derived if any(_covers(e, n) for e in list(pending) + list(absent))}
    expected = set(derived) - left
    for node in sorted(expected - set(nodes)):
        out.append("%s asks for the resolver trap and is not in TRAP_NODES: it would run as the runner user, with no trap (add it, or name it in PENDING with the reason)" % node)
    for node in sorted(set(nodes) - expected):
        out.append("%s is in TRAP_NODES and is not a test that asks for the trap (or it is named in PENDING / NOT_IN_THE_PARTS)" % node)
    for table, held in ((pending, True), (absent, False)):
        for entry in sorted(table):
            if not any(_covers(entry, n) for n in derived):
                out.append("%s is left out by name and no test of it asks for the trap any more: take it out of the list" % entry)
            named = [p for p, entries in sorted(parts.items()) if any(_covers_entry(e, entry) for e in entries)]
            in_the_sandbox_row = any(_covers_entry(t, entry) for t in rows["wrapper.e2e.udp.sandbox"]["tests"])
            if held and not named and not in_the_sandbox_row:
                out.append("%s is in PENDING and no part holds it (and it is not in the sandbox row): it moved, so take it out of PENDING and put its nodes in the step" % entry)
            if not held and named:
                out.append("%s is in NOT_IN_THE_PARTS and the rows of the parts %s hold it" % (entry, ", ".join(named)))
    out += row_problems(sorted(nodes), parts, "the resolver-trap e2e")
    runs = [ln for ln in step.split("\n") if "python -m pytest $TRAP_NODES" in ln]
    if len(runs) != 1:
        return out + ["the root step runs $TRAP_NODES %d times, expected 1" % len(runs)]
    command = runs[0]
    for need in ("sudo -H -E env -u PYTEST_ADDOPTS -u XDG_RUNTIME_DIR INVPW_REQUIRE_TRAP=1", "-m e2e", "-o addopts=", "-o junit_family=xunit2", "-p no:rerunfailures", '--junitxml="$TRAP_JUNIT"'):
        if need not in command:
            out.append("the run of the trap tests lacks `%s`" % need)
    if re.search(r"--reruns|-p rerunfailures|(?<![\w-])-n\s+\S", command):
        out.append("the run of the trap tests has a rerun plugin or workers")
    if 'TRAP_JUNIT="${RUNNER_TEMP}/root-trap-e2e.xml"' not in step:
        out.append("the junit of the trap tests is not ${RUNNER_TEMP}/root-trap-e2e.xml")
    if "root-trap-e2e.xml" not in text.split("Upload the junit of the run", 1)[1].split("- name:", 1)[0]:
        out.append("the junit upload of the Linux parts does not keep root-trap-e2e.xml")
    if "TRAP_TESTS" not in step.split("python - <<'PY'", 1)[-1] or not all('counts["%s"]' % k in step for k in ("failures", "errors", "skipped")):
        out.append("the root step does not read TRAP_TESTS and refuse failures, errors and skips")
    return out


def _covers_entry(row_entry: str, entry: str) -> bool:
    """Does a row's entry hold the same test(s) as `entry`?"""
    if row_entry.split("::", 1)[0] != entry.split("::", 1)[0]:
        return False
    return "::" not in row_entry or "::" not in entry or row_entry == entry


def _rows_by_id() -> dict:
    return {r["id"]: r for r in ci_verdict.effective_rows(REQUIRED)}


def _state(**over):
    text = WORKFLOW.read_text(encoding="utf-8")
    rows = _rows_by_id()
    state = dict(step=_root_step(text), text=text, derived=derived_nodes(rows), rows=rows, parts=_rows(), pending=PENDING, absent=NOT_IN_THE_PARTS)
    state.update(over)
    return state


def test_the_root_step_holds_exactly_the_tests_that_ask_for_the_trap_and_no_part_holds_them():
    assert problems(**_state()) == []


def test_the_count_of_the_step_is_the_number_of_tests_its_nodes_collect():
    """A collection with no browser, as tests/test_the_e2e_suite_is_accounted_for.py does for the whole directory: the parameters of each node count."""
    state = _state()
    nodes = step_nodes(state["step"])
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-m", "e2e", *nodes],
                          cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, "the collection failed: " + done.stdout[-1500:] + done.stderr[-500:]
    collected = [ln for ln in done.stdout.splitlines() if "::" in ln]
    assert len(collected) == step_count(state["step"]), (
        "TRAP_TESTS says %s and the nodes collect %d tests: change TRAP_TESTS in e2e.yml with the list" % (step_count(state["step"]), len(collected)))


def test_the_left_out_entries_are_each_a_reason_and_name_a_file_of_tests():
    for table in (PENDING, NOT_IN_THE_PARTS):
        for entry, why in table.items():
            assert entry.startswith("tests/") and entry.split("::", 1)[0].endswith(".py") and entry.count("::") <= 1 and why.strip(), entry
            assert (ROOT / entry.split("::", 1)[0]).is_file(), entry
    assert not set(PENDING) & set(NOT_IN_THE_PARTS)


def test_the_two_files_that_wait_for_the_pm_are_left_out_by_name_and_still_in_their_part():
    """The decision on them is not made here: they stay where they are, named, so that the day it is made is one line."""
    for file in ("tests/test_nothing_leaves_but_the_proxy_e2e.py", "tests/test_nothing_of_a_context_leaves_but_through_its_proxy_e2e.py"):
        assert file in PENDING and "decision of the pm pending" in PENDING[file]
        assert any(file in entries for entries in _rows().values()), file


# --- the derivation, on sources ---------------------------------------------------------------------------------------------------------------
_SOURCE = '''
import pytest
from _leaks import ResolverTrap
import _trap_policy

@pytest.fixture(scope="module")
def observed(request):
    trap = _start()
    return trap

def _start():
    return ResolverTrap()

def _helper(x):
    return _start()

def _quiet(x):
    return 1

def test_takes_the_fixture(trap): pass
def test_uses_the_class(): ResolverTrap()
def test_uses_the_policy(): _trap_policy.failure(None, True)
def test_through_a_fixture(observed): pass
def test_through_a_helper(): _helper(1)
def test_does_not_ask(pages): _quiet(1)
def helper_that_is_not_a_test(trap): pass
'''


def test_the_derivation_finds_a_trap_taken_used_or_reached_and_leaves_the_rest():
    assert asks_for_the_trap(_SOURCE) == ["test_takes_the_fixture", "test_through_a_fixture", "test_through_a_helper", "test_uses_the_class", "test_uses_the_policy"]


def test_the_derivation_on_the_files_finds_the_tests_the_step_was_written_for():
    rows = _rows_by_id()
    derived = derived_nodes(rows)
    assert "tests/test_doh_through_the_proxy_e2e.py::test_names_resolve_through_doh_by_the_proxy" in derived
    assert "tests/test_doh_through_the_proxy_e2e.py::test_a_session_without_a_proxy_resolves_with_the_system_resolver" in derived      # ResolverTrap, no parameter
    assert "tests/test_realness_behind_a_declared_exit_e2e.py::test_a_site_sees_the_declared_exit_and_nothing_reaches_it_past_the_gateway" in derived   # through `observed`
    assert "tests/test_realness_behind_a_declared_exit_e2e.py::test_the_exits_are_distinct_places" not in derived      # no browser, no trap
    assert "tests/test_ice_names_by_the_context_proxy_e2e.py::test_a_gateway_without_udp_resolves_the_ice_name_then_ends_in_701" in derived


# --- known-bad inputs -------------------------------------------------------------------------------------------------------------------------
def _bad(**over):
    return problems(**_state(**over))


def test_a_derived_test_that_the_step_lacks_is_refused():
    state = _state()
    node = step_nodes(state["step"])[0]
    step = state["step"].replace("            " + node + "\n", "", 1)
    assert step != state["step"]
    assert any(node in p and "not in TRAP_NODES" in p for p in _bad(step=step))


def test_a_node_of_the_step_that_does_not_ask_for_the_trap_is_refused():
    state = _state()
    extra = "tests/test_realness_behind_a_declared_exit_e2e.py::test_the_exits_are_distinct_places"
    step = state["step"].replace("          TRAP_TESTS:", "            " + extra + "\n          TRAP_TESTS:", 1)
    assert any(extra in p and "is in TRAP_NODES and is not" in p for p in _bad(step=step))


def test_a_node_that_a_part_still_names_is_refused_as_a_node_and_through_its_file():
    parts = {k: list(v) for k, v in _rows().items()}
    node = step_nodes(_state()["step"])[0]
    parts["2"] = sorted(parts["2"] + [node])
    assert any("linux.2 holds %s" % node in p for p in _bad(parts=parts))
    parts = {k: list(v) for k, v in _rows().items()}
    parts["3"] = sorted(parts["3"] + [node.split("::", 1)[0]])
    assert any("linux.3 holds %s" % node in p for p in _bad(parts=parts))


def test_a_stale_entry_of_either_list_is_refused():
    assert any("no test of it asks for the trap any more" in p for p in _bad(pending=dict(PENDING, **{"tests/test_a_proxy_that_cannot_carry_udp_leaks_nothing_direct_e2e.py": "x"})))
    assert any("no part holds it" in p for p in _bad(pending=dict(PENDING, **{"tests/test_doh_through_the_proxy_e2e.py": "x"}))), "a PENDING file that moved out of the parts is stale"
    assert any("hold it" in p for p in _bad(absent=dict(NOT_IN_THE_PARTS, **{"tests/test_nothing_leaves_but_the_proxy_e2e.py": "x"})))


def test_a_run_with_no_sudo_no_required_trap_or_a_rerun_plugin_is_refused():
    state = _state()
    step = state["step"]
    for old, new, expected in (
        ("sudo -H -E env -u PYTEST_ADDOPTS -u XDG_RUNTIME_DIR INVPW_REQUIRE_TRAP=1 \"PATH=$PATH\" INVPW_BINARY_PATH=\"$ROOT_FF\" STEALTHFOX_E2E_BINARY=\"$ROOT_FF\"             python -m pytest $TRAP_NODES",
         "env -u PYTEST_ADDOPTS \"PATH=$PATH\" INVPW_BINARY_PATH=\"$ROOT_FF\" python -m pytest $TRAP_NODES", "lacks `sudo -H -E"),
        ("-p no:rerunfailures -rs --junitxml=\"$TRAP_JUNIT\"", "-p no:cacheprovider --reruns 2 -rs --junitxml=\"$TRAP_JUNIT\"", "rerun plugin or workers"),
        ("python -m pytest $TRAP_NODES -m e2e", "python -m pytest $TRAP_NODES", "lacks `-m e2e`"),
        ('TRAP_JUNIT="${RUNNER_TEMP}/root-trap-e2e.xml"', 'TRAP_JUNIT="${RUNNER_TEMP}/root-e2e.xml"', "is not ${RUNNER_TEMP}/root-trap-e2e.xml"),
        ('("resolver-trap e2e", "root-trap-e2e.xml", "TRAP_TESTS")', '("resolver-trap e2e", "root-trap-e2e.xml", "ROOT_TESTS")', "does not read TRAP_TESTS"),
    ):
        assert old in step, old
        assert any(expected in p for p in _bad(step=step.replace(old, new, 1))), expected


def test_a_junit_that_the_upload_does_not_keep_is_refused():
    text = WORKFLOW.read_text(encoding="utf-8")
    cut = text.replace("            ${{ runner.temp }}/root-trap-e2e.xml\n", "", 1)
    assert cut != text
    assert any("does not keep root-trap-e2e.xml" in p for p in _bad(text=cut))
