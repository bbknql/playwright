"""Every e2e that asks for the resolver trap and runs in a part (or in the sandbox step) as the runner user is run AGAIN as root, with the trap required (no browser here).

The resolver trap is a counting resolver that /etc/resolv.conf is pointed at, and only root can do that (tests/_leaks.py:170-179, `_trap_capability`). The rows of the parts
(``wrapper.e2e.suite.linux.N``) and the sandbox step run as the runner user, where the gate's `INVPW_REQUIRE_TRAP=1` is not set: the `trap` fixture (tests/conftest.py) yields
None, the assertions on the machine's resolver are skipped without a word, and a test whose whole point is "the machine's resolver was not asked" goes green having asked nothing.
The rows keep these tests (the judge against main refuses a test that leaves a row: ci_verdict.py `against_main`), so they are run once more where the trap can run:

* the root step of part 1 of e2e.yml (the one of ``wrapper.e2e.udp.exit``, `INVPW_REQUIRE_TRAP=1` already in its sudo environment): the DoH, realness and resolver-race tests,
  and the sandbox node (which also stays in the sandbox step, where no trap can be made);
* a root step of part 3: the tests of the context rows (``wrapper.e2e.context.egress`` and ``wrapper.e2e.context.sink``), among them the turn-name file, whose row is in part 1:
  the step of part 3 takes it, as the plan says.

Each of those steps has `TRAP_NODES` (node ids, a folded block of its env), `TRAP_TESTS` (the exact count, parameters included) and a junit of its own, and refuses anything
but exactly that many tests, all passed. This test holds them together, reading the files as text and the rows from the list:

* the list is DERIVED, not written by hand: the test functions of the files of EVERY e2e row of Linux (each row with marker e2e and os linux, read by `ci_verdict.effective_rows`)
  that take a `trap` parameter, or use ``ResolverTrap`` or ``_trap_policy``, or take a fixture or call a helper that does, found by the AST in their own file, in the file they
  import it from (a module of tests/) or in tests/conftest.py (the realness tests take the module fixture `observed`, which starts the trap);
* a file that names the trap in a form the search does not know how to classify is RED with its name, never ignored: a method of a class, an async function, the fixture asked by
  its name (`usefixtures("trap")`, `getfixturevalue("trap")`, a `getfixturevalue` with a name that is not a literal), an autouse fixture that asks (in the file or in
  tests/conftest.py), a star import of something that asks. A new form is a line of the search, with its known-bad input here;
* every derived test that a row of a part or the sandbox row holds is in exactly one step, and the steps hold nothing else; a derived test that no part and no sandbox row holds
  (only a root row of the candidate runs it: with the retail Firefox as control, or in a lab of its own) is named in ``NOT_IN_THE_PARTS`` with its reason, and a stale entry is red;
* each step runs them under `sudo -H -E env -u PYTEST_ADDOPTS -u XDG_RUNTIME_DIR INVPW_REQUIRE_TRAP=1`, with no rerun plugin, a junit of its own that the junit upload keeps, and a
  judge that reads that junit and refuses failures, errors, skips and any count but `TRAP_TESTS`, with nothing forgiven after it (`|| true` after the judge);
* the count of each step is the number of tests its nodes collect (a collection, no browser).

Windows: the trap does not exist there (tests/_leaks.py:172-173: "the resolver trap needs Linux"), so nothing runs again: its rows run these tests once.

Known-bad inputs: a derived test that no step runs, a node of a step that is not derived, a node in two steps, a stale or wrong entry of ``NOT_IN_THE_PARTS``, a step with no
INVPW_REQUIRE_TRAP, no sudo, a rerun plugin, a judge forgiven with `|| true` or that does not read the junit of its step, a junit that the upload does not keep, a count that is not
the collection; the AST on a test that takes the trap, one that reaches it through a fixture or a helper (of its file, imported, or of conftest), and one that does not ask for it; each
form of the trap that the search cannot classify (a class method, an async test, the fixture asked by name, a dynamic `getfixturevalue`, an autouse fixture, a star import). The green case is the state of the repository.
"""
from __future__ import annotations

import ast
import functools
import re
import subprocess
import sys
from pathlib import Path

import pytest

from test_the_root_e2e_run_in_the_root_step_and_nowhere_else import _matrix_parts, _rows, _steps, ci_verdict, step_part

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "e2e.yml"
REQUIRED = ROOT / "ci" / "required-suites.json"
SANDBOX_ROW = "wrapper.e2e.udp.sandbox"
SANDBOX_NODE = "tests/test_ice_names_by_the_context_proxy_e2e.py::test_a_gateway_without_udp_resolves_the_ice_name_then_ends_in_701"
#: The parts that have such a step: the root step of part 1 and the root step of part 3.
STEP_PARTS = ("1", "3")
#: What the trap asks, by name: the fixture `trap`, and the two names of the test helpers that start one.
TRAP_PARAMETER = "trap"
TRAP_NAMES = frozenset({"ResolverTrap", "_trap_policy"})
#: Tests that ask for the trap and are in no row of a part and not in the sandbox row, so only the candidate's root rows run them (with the retail Firefox as control).
NOT_IN_THE_PARTS = {
    "tests/test_a_new_name_costs_dns_time_behind_a_proxy_e2e.py":
        "wrapper.e2e.doh only: it needs the retail Firefox as its control, which the whole-suite rows do not have (tests/test_the_e2e_suite_is_accounted_for.py)",
    "tests/test_a_new_name_costs_dns_time_with_no_proxy_linux_e2e.py":
        "wrapper.e2e.doh_native only (Linux, as root: it rewrites /etc/resolv.conf), with the retail Firefox as control, which the whole-suite rows do not have",
}


# ------------------------------------------------------------------------------------------------ the derivation
def _callee(call):
    return getattr(call.func, "attr", getattr(call.func, "id", ""))


class Modules:
    """The modules of one tests folder, read as text and cached: functions, imports, and the forms of the trap that no search can classify."""

    def __init__(self, folder=None, sources=None):
        """Either the folder of the tests, or `sources` {file name: text} (the known-bad inputs: no file is read)."""
        self.folder, self.sources, self.cache = folder, sources, {}

    def read(self, path):
        return self.sources[path] if self.sources is not None else Path(path).read_text(encoding="utf-8")

    def path_of(self, module):
        name = module + ".py"
        if self.sources is not None:
            return name if name in self.sources else None
        return str(self.folder / name) if (self.folder / name).is_file() else None

    def info(self, path):
        path = str(path)
        if path in self.cache:
            return self.cache[path]
        tree = ast.parse(self.read(path))
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        imports, trap_names, stars = {}, set(), []
        for n in tree.body:
            if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                for a in n.names:
                    if a.name == "*":
                        stars.append(n.module)
                    elif n.module in TRAP_NAMES or a.name in TRAP_NAMES:
                        trap_names.add(a.asname or a.name)
                    elif self.path_of(n.module):
                        imports[a.asname or a.name] = (n.module, a.name)
            elif isinstance(n, ast.Import):
                for a in n.names:
                    if a.name in TRAP_NAMES:
                        trap_names.add(a.asname or a.name)
        info = dict(path=path, tree=tree, funcs=funcs, imports=imports, trap_names=trap_names, stars=stars, memo={})
        self.cache[path] = info
        return info

    def direct(self, info, node):
        for n in ast.walk(node):
            if isinstance(n, ast.arg) and n.arg == TRAP_PARAMETER:
                return True
            if isinstance(n, ast.Name) and (n.id in TRAP_NAMES or n.id in info["trap_names"]):
                return True
            if isinstance(n, ast.Attribute) and n.attr in TRAP_NAMES:
                return True
        return False

    def asks(self, path, name, stack=()):
        """Does the function `name` of the module at `path` ask for the trap: directly, or through a fixture or helper of its module, of tests/conftest.py, or imported."""
        info = self.info(path)
        key = (info["path"], name)
        if key in stack:
            return False
        if name in info["memo"]:
            return info["memo"][name]
        node = info["funcs"].get(name)
        found = False
        if node is not None:
            found = self.direct(info, node)
            if not found:
                params = {a.arg for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs}
                used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
                for other in sorted((params | used) - {name}):
                    if other in info["funcs"]:
                        found = self.asks(path, other, stack + (key,))
                    elif other in info["imports"]:
                        module, original = info["imports"][other]
                        found = self.asks(self.path_of(module), original, stack + (key,))
                    elif other != TRAP_PARAMETER and self.path_of("conftest") and self.path_of("conftest") != info["path"]:
                        found = other in self.info(self.path_of("conftest"))["funcs"] and self.asks(self.path_of("conftest"), other, stack + (key,))
                    if found:
                        break
        info["memo"][name] = found
        return found

    def tests_that_ask(self, path):
        info = self.info(path)
        return sorted(n for n in info["funcs"] if n.startswith("test") and self.asks(path, n))

    def unclassified(self, path):
        """The forms in which the module names the trap that no search here follows: each a reason that names the file."""
        info = self.info(path)
        out = []
        where = "tests/" + Path(info["path"]).name
        for n in ast.walk(info["tree"]):
            if isinstance(n, ast.AsyncFunctionDef) and self.direct(info, n):
                out.append("%s: the async function %s names the trap" % (where, n.name))
            if isinstance(n, ast.ClassDef) and self.direct(info, n):
                out.append("%s: the class %s names the trap (a method is not a test this search follows)" % (where, n.name))
            if isinstance(n, ast.Call) and _callee(n) in ("getfixturevalue", "usefixtures"):
                literals = [a for a in n.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                if any(a.value == TRAP_PARAMETER for a in literals):
                    out.append("%s: %s('trap') asks for the fixture by its name" % (where, _callee(n)))
                if _callee(n) == "getfixturevalue" and not (n.args and isinstance(n.args[0], ast.Constant)):
                    out.append("%s: getfixturevalue with a name that is not a literal" % where)
            if isinstance(n, ast.FunctionDef):
                for d in n.decorator_list:
                    if isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "fixture" and any(k.arg == "autouse" and isinstance(k.value, ast.Constant) and k.value.value is True for k in d.keywords):
                        if self.asks(info["path"], n.name):
                            out.append("%s: the autouse fixture %s asks for the trap, so every test of its reach does" % (where, n.name))
        for module in info["stars"]:
            other = self.path_of(module)
            if other and any(self.asks(other, f) for f in self.info(other)["funcs"]):
                out.append("%s: `from %s import *` brings in something that asks for the trap" % (where, module))
        return sorted(set(out))


def linux_e2e_files(rows: dict) -> list[str]:
    """The files named by the rows with marker e2e that run on Linux, every one of them (a node entry names its file)."""
    return sorted({entry.split("::", 1)[0] for row in rows.values() if row.get("marker") == "e2e" and "linux" in row["os"] for entry in row["tests"]})


def derived_nodes(rows: dict, modules: "Modules") -> list[str]:
    return sorted("%s::%s" % (f, name) for f in linux_e2e_files(rows) for name in modules.tests_that_ask(ROOT / f))


def unclassified_forms(rows: dict, modules: "Modules") -> list[str]:
    paths = [ROOT / f for f in linux_e2e_files(rows)] + [ROOT / "tests" / "conftest.py"]
    return sorted({reason for path in paths for reason in modules.unclassified(path)})


def _holds(row_entry: str, node: str) -> bool:
    """Does an entry of a row (a file or a `file::test`) hold the test `file::test`?"""
    return node.split("::", 1)[0] == row_entry.split("::", 1)[0] and ("::" not in row_entry or row_entry == node)


def _covers(entry: str, node: str) -> bool:
    return node.split("::", 1)[0] == entry if "::" not in entry else node == entry


# ------------------------------------------------------------------------------------------------ the steps
def trap_steps(text: str) -> list[dict]:
    """Every step of e2e.yml that has a TRAP_NODES block in its env: name, body, nodes in the order written, the declared count, the part it is held to."""
    found = []
    for name, body in _steps(text):
        block = re.search(r"^ +TRAP_NODES: >-\n((?: {12}\S.*\n)+)", body, re.M)
        if block:
            count = re.search(r'^ +TRAP_TESTS: "(\d+)"$', body, re.M)
            found.append(dict(name=name, body=body, nodes=" ".join(block.group(1).split()).split(), count=int(count.group(1)) if count else None, part=step_part(body)))
    return found


def count_problems(label: str, declared, collected: int) -> list[str]:
    if declared != collected:
        return ["%s: TRAP_TESTS says %s and its nodes collect %d tests: change TRAP_TESTS in e2e.yml together with the list" % (label, declared, collected)]
    return []


def step_problems(step: dict, text: str) -> list[str]:
    name, body, out = step["name"], step["body"], []
    if step["nodes"] != sorted(set(step["nodes"])):
        out.append("%s: TRAP_NODES is not sorted and unique" % name)
    if step["count"] is None:
        out.append("%s: no TRAP_TESTS" % name)
    runs = [ln for ln in body.split("\n") if "python -m pytest $TRAP_NODES" in ln]
    if len(runs) != 1:
        return out + ["%s: runs $TRAP_NODES %d times, expected 1" % (name, len(runs))]
    command = runs[0]
    for need in ("sudo -H -E env -u PYTEST_ADDOPTS -u XDG_RUNTIME_DIR INVPW_REQUIRE_TRAP=1", "-m e2e", "-o addopts=", "-o junit_family=xunit2", "-p no:rerunfailures", '--junitxml="$TRAP_JUNIT"'):
        if need not in command:
            out.append("%s: the run lacks `%s`" % (name, need))
    if re.search(r"--reruns|-p rerunfailures|(?<![\w-])-n\s+\S", command):
        out.append("%s: the run has a rerun plugin or workers" % name)
    junit = re.search(r'TRAP_JUNIT="\$\{RUNNER_TEMP\}/([\w.-]+\.xml)"', body)
    judge = re.search(r"python - <<'PY'(.*?)\n +PY\n", body, re.S)
    if not junit or not judge:
        return out + ["%s: it has no TRAP_JUNIT in ${RUNNER_TEMP} or no judge (`python - <<'PY'`)" % name]
    if junit.group(1) not in judge.group(1) or "TRAP_TESTS" not in judge.group(1) or not all('counts["%s"]' % k in judge.group(1) for k in ("failures", "errors", "skipped")):
        out.append("%s: the judge does not read %s, TRAP_TESTS, and refuse failures, errors and skips" % (name, junit.group(1)))
    if re.search(r"python - <<'PY'.*\|\|\s*true", body) or re.search(r"\n +PY\n.*\|\|\s*true", body):
        out.append("%s: something after the judge is forgiven with `|| true`" % name)
    upload = text.split("Upload the junit of the run", 1)[1].split("- name:", 1)[0]
    if junit.group(1) not in upload:
        out.append("%s: the junit upload of the Linux parts does not keep %s" % (name, junit.group(1)))
    return out


def problems(steps: list[dict], text: str, derived: list[str], rows: dict, parts: dict, absent: dict, unclassified: list[str]) -> list[str]:
    """-> why the steps are not the derived list, or are not run as they must (empty if they are). `rows` is {id: row}, `parts` {part: entries} of the rows of the Linux parts."""
    out: list[str] = list(unclassified)
    sandbox = rows[SANDBOX_ROW]["tests"]
    held = [n for n in derived if any(_holds(e, n) for entries in parts.values() for e in entries) or any(_holds(e, n) for e in sandbox)]
    for node in derived:
        if node not in held and not any(_covers(e, node) for e in absent):
            out.append("%s asks for the resolver trap and no part, no sandbox row and no step runs it with the trap (name it in NOT_IN_THE_PARTS with the reason, or fix the rows)" % node)
    for entry in sorted(absent):
        mine = [n for n in derived if _covers(entry, n)]
        if not mine:
            out.append("%s is in NOT_IN_THE_PARTS and no test of it asks for the trap any more: take it out of the list" % entry)
        if any(n in held for n in mine):
            out.append("%s is in NOT_IN_THE_PARTS and a part or the sandbox row holds it: its tests go in a step" % entry)
    if sorted(s["part"] for s in steps) != sorted(STEP_PARTS) or not set(s["part"] for s in steps) <= set(_matrix_parts(text)):
        out.append("the steps with a TRAP_NODES are held to parts %s, expected %s" % (sorted(s["part"] for s in steps), list(STEP_PARTS)))
    every = [n for s in steps for n in s["nodes"]]
    for node in sorted({n for n in every if every.count(n) > 1}):
        out.append("%s is in more than one step" % node)
    for node in sorted(set(held) - set(every)):
        out.append("%s asks for the resolver trap, runs in a part as the runner user and is in no root step with the trap required" % node)
    for node in sorted(set(every) - set(held)):
        out.append("%s is in a root step and is not a test that asks for the trap and is held by a part or the sandbox row" % node)
    for step in steps:
        out += step_problems(step, text)
    return out


def _rows_by_id() -> dict:
    return {r["id"]: r for r in ci_verdict.effective_rows(REQUIRED)}


@functools.lru_cache(maxsize=None)
def _scan():
    """(derived, unclassified) of every e2e file of Linux: parsed once for the whole module."""
    rows, modules = _rows_by_id(), Modules(folder=ROOT / "tests")
    return derived_nodes(rows, modules), unclassified_forms(rows, modules)


def _state(**over):
    text = WORKFLOW.read_text(encoding="utf-8")
    derived, unclassified = _scan()
    state = dict(steps=trap_steps(text), text=text, derived=list(derived), rows=_rows_by_id(), parts=_rows(), absent=NOT_IN_THE_PARTS, unclassified=list(unclassified))
    state.update(over)
    return state


def _bad(**over):
    return problems(**_state(**over))


def _mutated(step: dict, old: str, new: str) -> dict:
    """The workflow with `old` replaced by `new` in the body of `step`, read again: the `steps` and `text` of a state."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert old in step["body"], "the mutation did not apply: this test is stale (%r)" % old
    text = text.replace(step["body"], step["body"].replace(old, new, 1), 1)
    return dict(steps=trap_steps(text), text=text)


def test_every_test_that_asks_for_the_trap_runs_again_as_root_with_the_trap_required():
    state = _state()
    assert len(state["steps"]) == 2 and problems(**state) == []


def test_the_count_of_each_step_is_the_number_of_tests_its_nodes_collect():
    """A collection with no browser, as tests/test_the_e2e_suite_is_accounted_for.py does for the whole directory: the parameters of each node count."""
    for step in _state()["steps"]:
        done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-m", "e2e", *step["nodes"]],
                              cwd=ROOT, capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, "the collection failed: " + done.stdout[-1500:] + done.stderr[-500:]
        collected = [ln for ln in done.stdout.splitlines() if "::" in ln]
        assert count_problems(step["name"], step["count"], len(collected)) == []


def test_the_entries_left_out_are_a_reason_and_a_file_that_exists():
    for entry, why in NOT_IN_THE_PARTS.items():
        assert entry.startswith("tests/") and entry.endswith(".py") and "::" not in entry and why.strip() and (ROOT / entry).is_file(), entry


def test_a_sandbox_node_that_asks_for_the_trap_stays_in_the_sandbox_step_and_is_also_run_as_root():
    text = WORKFLOW.read_text(encoding="utf-8")
    sandbox_step = next(body for name, body in _steps(text) if "sandbox e2e" in name)
    assert SANDBOX_NODE in re.search(r"^ +SANDBOX_NODES: (.*)$", sandbox_step, re.M).group(1).split()
    assert SANDBOX_NODE in _rows_by_id()[SANDBOX_ROW]["tests"]
    assert any(SANDBOX_NODE in step["nodes"] for step in trap_steps(text))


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
    modules = Modules(sources={"m.py": _SOURCE})
    assert modules.tests_that_ask("m.py") == ["test_takes_the_fixture", "test_through_a_fixture", "test_through_a_helper", "test_uses_the_class", "test_uses_the_policy"]
    assert modules.unclassified("m.py") == []


def test_a_fixture_or_a_helper_imported_from_another_module_or_from_conftest_is_followed():
    sources = {
        "base.py": "import pytest\nfrom _leaks import ResolverTrap\n\n@pytest.fixture\ndef lab():\n    return ResolverTrap()\n\ndef check(x):\n    return ResolverTrap\n",
        "conftest.py": "import pytest\n\n@pytest.fixture\ndef lab2(trap):\n    return trap\n",
        "user.py": "from base import lab, check as verify\nfrom elsewhere import lab3\n\ndef test_imported_fixture(lab): pass\ndef test_imported_helper(): verify(1)\n"
                   "def test_conftest_fixture(lab2): pass\ndef test_a_fixture_nobody_here_defines(lab3): pass\ndef test_plain(): pass\n",
    }
    modules = Modules(sources=sources)
    assert modules.tests_that_ask("user.py") == ["test_conftest_fixture", "test_imported_fixture", "test_imported_helper"]
    assert modules.unclassified("user.py") == []


_FORMS = {
    "a method of a class": "class TestIt:\n    def test_it(self, trap):\n        pass\n",
    "an async test": "async def test_it(trap):\n    pass\n",
    "the fixture asked by name with usefixtures": "import pytest\n\n@pytest.mark.usefixtures('trap')\ndef test_it(): pass\n",
    "the fixture asked by name with getfixturevalue": "def test_it(request):\n    request.getfixturevalue('trap')\n",
    "a getfixturevalue with a name that is not a literal": "def test_it(request, which):\n    request.getfixturevalue(which)\n",
    "an autouse fixture that asks": "import pytest\n\n@pytest.fixture(autouse=True)\ndef everywhere(trap):\n    yield trap\n\ndef test_it(): pass\n",
    "a star import of something that asks": "from base import *\n\ndef test_it(): pass\n",
}


def test_a_form_of_the_trap_that_the_search_cannot_classify_is_red_with_the_name_of_its_file():
    base = "from _leaks import ResolverTrap\n\ndef lab():\n    return ResolverTrap()\n"
    for form, source in _FORMS.items():
        found = Modules(sources={"user.py": source, "base.py": base}).unclassified("user.py")
        assert found and all(reason.startswith("tests/user.py: ") for reason in found), (form, found)
    conftest = "import pytest\n\n@pytest.fixture(autouse=True)\ndef everywhere(trap):\n    yield trap\n"
    assert any("conftest.py" in reason for reason in Modules(sources={"conftest.py": conftest}).unclassified("conftest.py"))
    # and the workflow is red with it: the reasons are what `problems` starts from
    assert any("tests/user.py: " in p for p in _bad(unclassified=["tests/user.py: the async function test_it names the trap"]))


def test_the_derivation_on_the_files_finds_the_tests_the_steps_were_written_for():
    derived = _scan()[0]
    assert _scan()[1] == [], "a form of the trap that no search here follows: %s" % _scan()[1]
    for node in ("tests/test_doh_through_the_proxy_e2e.py::test_names_resolve_through_doh_by_the_proxy",
                 "tests/test_doh_through_the_proxy_e2e.py::test_a_session_without_a_proxy_resolves_with_the_system_resolver",      # ResolverTrap, no parameter
                 "tests/test_realness_behind_a_declared_exit_e2e.py::test_a_site_sees_the_declared_exit_and_nothing_reaches_it_past_the_gateway",      # through `observed`
                 SANDBOX_NODE,
                 "tests/test_nothing_leaves_but_the_proxy_e2e.py::test_a_kind_of_page_work_leaves_only_through_the_proxy_of_its_context",
                 "tests/test_a_turn_name_over_tcp_goes_through_the_proxy_of_the_context_e2e.py::test_a_turn_server_named_over_tcp_is_resolved_by_the_doh_through_the_proxy_of_the_context"):
        assert node in derived, node
    assert "tests/test_realness_behind_a_declared_exit_e2e.py::test_the_exits_are_distinct_places" not in derived      # no browser, no trap


# --- known-bad inputs -------------------------------------------------------------------------------------------------------------------------
def test_a_derived_test_that_no_step_runs_and_a_node_that_is_not_derived_are_refused():
    steps = _state()["steps"]
    node = steps[1]["nodes"][0]
    cut = _mutated(steps[1], "            " + node + "\n", "")
    assert any(node in p and "is in no root step" in p for p in _bad(**cut))
    extra = "tests/test_realness_behind_a_declared_exit_e2e.py::test_the_exits_are_distinct_places"
    more = _mutated(steps[0], "          TRAP_TESTS:", "            " + extra + "\n          TRAP_TESTS:")
    assert any(extra in p and "is in a root step and is not" in p for p in _bad(**more))


def test_a_node_in_two_steps_is_refused():
    steps = _state()["steps"]
    node = steps[0]["nodes"][0]
    twice = _mutated(steps[1], "          TRAP_TESTS:", "            " + node + "\n          TRAP_TESTS:")
    assert any(node in p and "more than one step" in p for p in _bad(**twice))


def test_a_stale_or_a_wrong_entry_of_the_list_left_out_is_refused():
    assert any("no test of it asks for the trap any more" in p for p in _bad(absent=dict(NOT_IN_THE_PARTS, **{"tests/test_a_proxy_that_cannot_carry_udp_leaks_nothing_direct_e2e.py": "x"})))
    assert any("a part or the sandbox row holds it" in p for p in _bad(absent=dict(NOT_IN_THE_PARTS, **{"tests/test_nothing_leaves_but_the_proxy_e2e.py": "x"})))
    assert any("asks for the resolver trap and no part" in p for p in _bad(absent={}))


def test_a_step_with_no_required_trap_no_sudo_or_a_rerun_plugin_is_refused():
    mutations = (
        ("INVPW_REQUIRE_TRAP=1 ", "", "lacks `sudo -H -E env"),
        ("sudo -H -E env -u PYTEST_ADDOPTS -u XDG_RUNTIME_DIR", "env -u PYTEST_ADDOPTS", "lacks `sudo -H -E env"),
        ('-p no:rerunfailures -rs --junitxml="$TRAP_JUNIT"', '-p no:cacheprovider --reruns 2 -rs --junitxml="$TRAP_JUNIT"', "rerun plugin or workers"),
        ("python -m pytest $TRAP_NODES -m e2e", "python -m pytest $TRAP_NODES", "lacks `-m e2e`"),
    )
    for index in (0, 1):
        step = _state()["steps"][index]
        line = next(ln for ln in step["body"].split("\n") if "python -m pytest $TRAP_NODES" in ln)
        for old, new, expected in mutations:
            assert old in line, old
            assert any(expected in p for p in _bad(**_mutated(step, line, line.replace(old, new, 1)))), (index, old)


def test_a_judge_that_is_forgiven_or_does_not_read_its_junit_and_an_upload_that_does_not_keep_it_are_refused():
    step = _state()["steps"][1]
    forgiven = _mutated(step, "          PY\n", "          PY\n          true || true\n")
    assert any("forgiven with `|| true`" in p for p in _bad(**forgiven))
    blind = _mutated(step, '"root-trap-context-e2e.xml"', '"root-e2e.xml"')
    assert any("the judge does not read root-trap-context-e2e.xml" in p for p in _bad(**blind))
    text = WORKFLOW.read_text(encoding="utf-8")
    cut = text.replace("            ${{ runner.temp }}/root-trap-context-e2e.xml\n", "", 1)
    assert cut != text
    assert any("does not keep root-trap-context-e2e.xml" in p for p in _bad(text=cut, steps=trap_steps(cut)))


def test_a_count_that_is_not_the_collection_is_refused():
    assert count_problems("a step", 49, 49) == []
    assert any("TRAP_TESTS says 48 and its nodes collect 49" in p for p in count_problems("a step", 48, 49))
    assert any("TRAP_TESTS says None" in p for p in count_problems("a step", None, 49))
