"""An e2e test lets the measurement of the exit cross the proxy of the test, or its file is declared with the cell that measures the same road (no browser).

A launch measures where it leaves from (``invisible_core._geo.measure_exit``: the echoes of the exit asked through the proxy, the STUN servers of the UDP line). An e2e test that
replaces that measurement (``_geo._http_get`` with a function that answers the lab's address, or ``measure_exit`` itself) does not run the road a user's launch runs: the question never
crosses the proxy of the test, so a defect on that road (a proxy that refuses the echoes, one that cannot carry them by name) is not in what the test reads. Such a file stays only when
``tests/gates/declared_exit_e2e.json`` names it with ``cell``, the id of a cell of the dual-stack matrix that measures the same road through the double of the class (``_dualstack_matrix.cells_catalogue``),
and ``why``, a sentence of fact: what the test replaces and which cell measures the same road.

What is read, with ``ast`` (a word in a comment or a docstring counts for nothing), in each file of ``tests/`` that has an ``e2e`` marker (``pytestmark`` or a decorator), except in a
function marked ``unit`` and not ``e2e`` (a unit test of the check, which has no browser and no road):

* a call of ``setattr`` / ``monkeypatch.setattr`` / ``patch`` / ``patch.object`` that names ``_http_get`` (the string ``"invisible_core._geo._http_get"`` or the pair ``(module, "_http_get")``);
* a call of the same that names ``measure_exit``;
* ``_lab_egress.echoes_of`` and ``_lab_egress.answer`` (the answers of the lab to the echoes), and ``_udp_line.egress_by_proxy`` (the answers of the lab, by gateway), as an attribute or as a name imported from them;
* a call of a function of a module of ``tests/`` (a helper ``_*.py`` or another test file) that itself replaces one of those two (``_trr_columns.make_hermetic``), or that calls one that does, as far as the chain goes: the file that calls
  it replaces the measurement through it;
* the import by name of such a function (``from test_doh_through_the_proxy_e2e import _hermetic_session``: a fixture is not called, pytest runs it for the file that has it in its namespace), unless the file calls it too, which is
  flagged as a call; ``import module as m`` and a use of ``m.name`` are read the same way.

The guard is red when (a) a flagged file has no row, (b) a row names a file that is no longer flagged (or does not exist), (c) a row has no ``cell`` or no ``why``, (d) the cell is not in the catalogue
of the matrix, (e) two rows name the same file. A row is by file, never by line: moving code does not break it. It is red too when the scan read fewer than :data:`MIN_E2E_FILES_READ` e2e files (a guard
that reads nothing proves nothing); what it reads is counted by the scan itself (:func:`e2e_files`) and printed, so that no file may be flagged and the guard still says what it looked at.

WHAT THE GUARD DOES NOT PROVE. It checks that the cell a row names EXISTS in the catalogue of the matrix. It does not check that the cell measures the same road as the e2e file: that is what ``why``
says, and a person reads it. A cell that exists but measures another road passes this guard.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pytest

pytestmark = pytest.mark.unit

TESTS = Path(__file__).resolve().parent
GATE = TESTS / "gates" / "declared_exit_e2e.json"
SELF = Path(__file__).name

#: The fewest e2e files a scan must have read: a scan that read fewer was pointed at a directory that is not ``tests/``, or lost the marker it looks for, and its silence means nothing. It is a floor, not a count:
#: the count printed is the one the scan made.
MIN_E2E_FILES_READ = 200
#: The two things a test must not replace.
REPLACED = ("_http_get", "measure_exit")
#: The calls that put a function in the place of another.
REPLACERS = {"setattr", "patch", "object"}
#: ``module -> the names`` whose use is the lab's answer in the place of the exit measured through the proxy.
LAB_ANSWERS = {"_lab_egress": ("echoes_of", "answer"), "_udp_line": ("egress_by_proxy",)}
#: The helpers that put a function in the place of ``_http_get`` and are not a replacement: ``_lab_egress.install`` wraps the real ``_http_get`` in a counter that passes every question on (it is the declaration of the lab
#: of the whole session, ``conftest``'s autouse fixture).
PASSES_THROUGH = {("_lab_egress", "install")}


def _marks(node: ast.AST) -> Set[str]:
    return {sub.attr for sub in ast.walk(node)
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Attribute) and sub.value.attr == "mark"}


def _module_marks(tree: ast.Module) -> Set[str]:
    """The marks of a module-level ``pytestmark``."""
    found: Set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets):
            found |= _marks(stmt.value)
    return found


def _is_e2e_file(tree: ast.Module) -> bool:
    return "e2e" in _marks(tree)


def _callee(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _replaced_name(node: ast.Call) -> Optional[str]:
    """``_http_get`` or ``measure_exit`` when the call puts something in the place of it, else None."""
    if _callee(node) not in REPLACERS:
        return None
    for arg in node.args[:2]:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            for name in REPLACED:
                if arg.value == name or arg.value.endswith("." + name):
                    return name
    return None


def _imported_lab_names(tree: ast.Module) -> Dict[str, str]:
    """``from _lab_egress import answer as a`` -> ``{"a": "_lab_egress.answer"}``."""
    found: Dict[str, str] = {}
    for sub in ast.walk(tree):
        if isinstance(sub, ast.ImportFrom) and sub.module in LAB_ANSWERS:
            for alias in sub.names:
                if alias.name in LAB_ANSWERS[sub.module]:
                    found[alias.asname or alias.name] = "%s.%s" % (sub.module, alias.name)
    return found


def _imported_helpers(tree: ast.Module) -> Dict[str, str]:
    """``import _trr_columns as shared`` -> ``{"shared": "_trr_columns"}``; ``from _trr_columns import make_hermetic as h`` -> ``{"h": "_trr_columns.make_hermetic"}``. A module of ``tests/`` is any, a helper or a test file."""
    found: Dict[str, str] = {}
    for sub in ast.walk(tree):
        if isinstance(sub, ast.Import):
            for alias in sub.names:
                found[alias.asname or alias.name] = alias.name
        elif isinstance(sub, ast.ImportFrom) and sub.module and not sub.level:
            for alias in sub.names:
                found[alias.asname or alias.name] = "%s.%s" % (sub.module, alias.name)
    return found


def _tainted_call(node: ast.Call, tainted: Set[Tuple[str, str]], helpers: Dict[str, str]) -> Optional[str]:
    """``module.function`` when ``node`` calls a function of ``tainted``, by the module's name or by its alias, or by the name imported from it."""
    func = node.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        full = (helpers.get(func.value.id, ""), func.attr)
    elif isinstance(func, ast.Name) and "." in helpers.get(func.id, ""):
        full = tuple(helpers[func.id].rsplit(".", 1))
    else:
        return None
    return "%s.%s" % full if full in tainted else None


def _tainted_use(node: ast.AST, tainted: Set[Tuple[str, str]], helpers: Dict[str, str]) -> Optional[str]:
    """``module.name`` when ``node`` is a use of a name of ``tainted`` that is not the call of it (``m.name`` of ``import module as m``): what a fixture or a callback handed to pytest is."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and isinstance(node.ctx, ast.Load):
        full = (helpers.get(node.value.id, ""), node.attr)
        return "%s.%s" % full if full in tainted else None
    return None


def _imported_tainted(tree: ast.AST, tainted: Set[Tuple[str, str]]) -> List[Tuple[int, str, str]]:
    """``(line, alias, "module.name")`` of each ``from module import name`` that brings in a name of ``tainted``."""
    found: List[Tuple[int, str, str]] = []
    for sub in ast.walk(tree):
        if isinstance(sub, ast.ImportFrom) and sub.module and not sub.level:
            for alias in sub.names:
                if (sub.module, alias.name) in tainted:
                    found.append((sub.lineno, alias.asname or alias.name, "%s.%s" % (sub.module, alias.name)))
    return found


def _occurrences(tree: ast.AST, tainted: Set[Tuple[str, str]], imported: Dict[str, str], helpers: Dict[str, str], skip: Set[int]) -> List[Tuple[int, str]]:
    """``(line, what)`` of each replacement or lab answer in ``tree``, outside the lines of ``skip``."""
    found: List[Tuple[int, str]] = []
    called = {id(sub.func) for sub in ast.walk(tree) if isinstance(sub, ast.Call)}
    called_names: Set[str] = set()
    for sub in ast.walk(tree):
        line = getattr(sub, "lineno", 0)
        if line in skip:
            continue
        if isinstance(sub, ast.Call):
            name = _replaced_name(sub)
            if name:
                found.append((line, "replaces %s" % name))
            else:
                helper = _tainted_call(sub, tainted, helpers)
                if helper:
                    found.append((line, "calls %s, which replaces the measurement of the exit" % helper))
                    if isinstance(sub.func, ast.Name):
                        called_names.add(sub.func.id)
        elif isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.attr in LAB_ANSWERS.get(sub.value.id, ()):
            found.append((line, "uses %s.%s" % (sub.value.id, sub.attr)))
        elif isinstance(sub, ast.Attribute) and id(sub) not in called and _tainted_use(sub, tainted, helpers):
            found.append((line, "uses %s, which replaces the measurement of the exit" % _tainted_use(sub, tainted, helpers)))
        elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id in imported:
            found.append((line, "uses %s" % imported[sub.id]))
    for line, alias, full in _imported_tainted(tree, tainted):
        if line not in skip and alias not in called_names:
            found.append((line, "imports %s, which replaces the measurement of the exit (a fixture runs for the file that has it)" % full))
    return sorted(set(found))


def _unit_only_lines(tree: ast.Module) -> Set[int]:
    """The lines of the functions that are marked ``unit`` and not ``e2e``."""
    lines: Set[int] = set()
    for sub in ast.walk(tree):
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
            marks = set()
            for decorator in sub.decorator_list:
                marks |= _marks(decorator)
            if "unit" in marks and "e2e" not in marks:
                lines.update(range(sub.lineno, (sub.end_lineno or sub.lineno) + 1))
    return lines


def _references(node: ast.AST, stem: str, local: Set[str], helpers: Dict[str, str]) -> Set[Tuple[str, str]]:
    """``(module, name)`` of every function of a module of ``tests/`` that ``node`` names: a function of its own module, or one brought in by an import (``from m import f``, ``m.f`` of ``import m``)."""
    found: Set[Tuple[str, str]] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            if "." in helpers.get(sub.id, ""):
                found.add(tuple(helpers[sub.id].rsplit(".", 1)))        # type: ignore[arg-type]
            elif sub.id in local:
                found.add((stem, sub.id))
        elif isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id in helpers:
            found.add((helpers[sub.value.id], sub.attr))
    return found


def tainted_helpers(directory: Path = TESTS) -> Set[Tuple[str, str]]:
    """``(module, function)`` of every module of ``directory`` (a helper ``_*.py`` or a test file, ``conftest.py`` too) whose function puts something in the place of ``_http_get`` or ``measure_exit``, or names a function that does,
    however many steps away (``PASSES_THROUGH`` stops the chain: it is the declaration of the lab of the whole session, which replaces nothing). A function marked ``unit`` and not ``e2e`` of a file that is not marked ``e2e`` as a whole is not a
    source: it is a test of the check, which has no browser and no road."""
    functions: Dict[Tuple[str, str], Tuple[bool, Set[Tuple[str, str]]]] = {}
    for path in sorted(directory.glob("*.py")):
        if path.name == SELF:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        skip = set() if "e2e" in _module_marks(tree) else _unit_only_lines(tree)
        helpers = _imported_helpers(tree)
        nodes = [s for s in ast.walk(tree) if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]
        local = {s.name for s in nodes}
        for node in nodes:
            if node.lineno in skip:
                continue
            direct = any(isinstance(c, ast.Call) and _replaced_name(c) for c in ast.walk(node))
            known = functions.get((path.stem, node.name), (False, set()))
            functions[(path.stem, node.name)] = (known[0] or direct, known[1] | _references(node, path.stem, local, helpers))
    tainted = {key for key, (direct, _refs) in functions.items() if direct} - PASSES_THROUGH
    while True:
        more = {key for key, (_direct, refs) in functions.items() if key not in tainted and key not in PASSES_THROUGH and refs & tainted}
        if not more:
            return tainted
        tainted |= more


def e2e_files(directory: Path = TESTS) -> List[str]:
    """The e2e files of ``directory`` the scan reads (every test file with an ``e2e`` marker, ``conftest.py``, this file and the helpers ``_*.py`` aside)."""
    found: List[str] = []
    for path in sorted(directory.glob("*.py")):
        if path.name in (SELF, "conftest.py") or path.name.startswith("_"):
            continue
        if _is_e2e_file(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            found.append(path.name)
    return found


def flagged(directory: Path = TESTS) -> Dict[str, List[Tuple[int, str]]]:
    """``file -> [(line, what)]`` for each e2e file of ``directory`` that replaces the measurement of the exit."""
    tainted = tainted_helpers(directory)
    out: Dict[str, List[Tuple[int, str]]] = {}
    for path in sorted(directory.glob("*.py")):
        if path.name in (SELF, "conftest.py") or path.name.startswith("_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if not _is_e2e_file(tree):
            continue
        skip = set() if "e2e" in _module_marks(tree) else _unit_only_lines(tree)
        found = _occurrences(tree, tainted, _imported_lab_names(tree), _imported_helpers(tree), skip)
        if found:
            out[path.name] = found
    return out


def catalogue_ids() -> Set[str]:
    import _dualstack_matrix as matrix
    return {cell.id for cell in matrix.cells_catalogue()}


def problems(found: Dict[str, List[Tuple[int, str]]], document: Dict[str, object], ids: Set[str], directory: Path = TESTS) -> List[str]:
    """What is wrong between the files found, the rows of the gate and the catalogue of cells."""
    rows = document.get("entries", [])
    out: List[str] = []
    by_file: Dict[str, dict] = {}
    for row in rows:
        file = row.get("file", "")
        if file in by_file:
            out.append("the file %s has more than one row in %s: a row is by file, so the second one is never read; keep one" % (file or "<no file>", GATE.name))
            continue
        by_file[file] = row
    for file, where in sorted(found.items()):
        if file not in by_file:
            out.append("%s replaces the measurement of the exit (%s) and has no row in %s: name the cell of the matrix that measures the same road through the double, or let the measurement cross the proxy"
                       % (file, "; ".join("line %d %s" % item for item in where), GATE.name))
    for file, row in sorted(by_file.items()):
        if file not in found:
            out.append("the row of %s in %s names a file that does not replace the measurement of the exit any more (or does not exist): remove the row" % (file or "<no file>", GATE.name))
            continue
        cell = row.get("cell")
        if not cell or not isinstance(cell, str):
            out.append("the row of %s in %s has no cell" % (file, GATE.name))
        elif cell not in ids:
            out.append("the row of %s in %s names the cell %r, which is not in the catalogue of the matrix (_dualstack_matrix.cells_catalogue)" % (file, GATE.name, cell))
        why = row.get("why")
        if not why or not isinstance(why, str) or not why.strip():
            out.append("the row of %s in %s has no why" % (file, GATE.name))
    return out


def load(path: Path = GATE) -> Dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def scan_problem(read: int, minimum: int = MIN_E2E_FILES_READ) -> Optional[str]:
    """Why a scan that read ``read`` e2e files proves nothing, or None."""
    if read < minimum:
        return "the scan read %d e2e files, fewer than the %d it must read: it looks at nothing, and a guard that reads nothing is red" % (read, minimum)
    return None


def test_every_e2e_that_replaces_the_measurement_of_the_exit_is_declared_with_the_cell_that_measures_the_same_road():
    read = e2e_files()
    assert scan_problem(len(read)) is None, scan_problem(len(read))
    bad = problems(flagged(), load(), catalogue_ids())
    assert not bad, "the scan read %d e2e files.\n%s" % (len(read), "\n".join(bad))


def test_the_gate_file_has_only_the_known_fields():
    for row in load().get("entries", []):
        assert set(row) == {"file", "cell", "why"}, "the row of %s has the fields %s, not file, cell, why" % (row.get("file"), sorted(row))


# -- known-bad inputs: the scan and the verdict on fake files ------------------------------------------------------------------------------------------------------------------------------

def _scan(tmp_path: Path, source: str, helpers: str = "") -> Dict[str, List[Tuple[int, str]]]:
    (tmp_path / "test_fake_e2e.py").write_text(source, encoding="utf-8")
    (tmp_path / "_helper.py").write_text(helpers, encoding="utf-8")
    return flagged(tmp_path)


def test_a_string_target_a_pair_and_a_measure_exit_are_found(tmp_path):
    source = (
        "import pytest\n"
        "pytestmark = pytest.mark.e2e\n"
        "def test_a(monkeypatch):\n"
        "    monkeypatch.setattr('invisible_core._geo._http_get', None)\n"
        "def test_b(monkeypatch, _geo):\n"
        "    monkeypatch.setattr(_geo, '_http_get', None)\n"
        "def test_c(patch, _geo):\n"
        "    patch.setattr(_geo, 'measure_exit', None)\n"
    )
    assert [line for line, _ in _scan(tmp_path, source)["test_fake_e2e.py"]] == [4, 6, 8]


def test_the_answers_of_the_lab_are_found_as_attributes_and_as_imported_names(tmp_path):
    source = (
        "import pytest\n"
        "from _lab_egress import answer as a\n"
        "from _udp_line import egress_by_proxy\n"
        "import _lab_egress\n"
        "@pytest.mark.e2e\n"
        "def test_a():\n"
        "    _lab_egress.echoes_of('x')\n"
        "    a('u', None)\n"
        "    egress_by_proxy()\n"
    )
    assert [line for line, _ in _scan(tmp_path, source)["test_fake_e2e.py"]] == [7, 8, 9]


def test_a_call_of_a_helper_that_replaces_the_measurement_is_found(tmp_path):
    helpers = "def make_hermetic(monkeypatch):\n    monkeypatch.setattr('invisible_core._geo._http_get', None)\n"
    source = "import pytest\nimport _helper as shared\nfrom _helper import make_hermetic\npytestmark = pytest.mark.e2e\ndef test_a(monkeypatch):\n    shared.make_hermetic(monkeypatch)\n    make_hermetic(monkeypatch)\n"
    assert [line for line, _ in _scan(tmp_path, source, helpers)["test_fake_e2e.py"]] == [6, 7]
    other = "import pytest\nimport _helper as shared\npytestmark = pytest.mark.e2e\ndef test_a(side):\n    side.make_hermetic()\n"
    assert _scan(tmp_path, other, helpers) == {}


def test_a_unit_test_and_a_file_without_the_e2e_marker_are_not_found(tmp_path):
    unit_in_e2e = (
        "import pytest\n"
        "@pytest.mark.unit\n"
        "def test_u(monkeypatch):\n"
        "    monkeypatch.setattr('invisible_core.measure_exit', None)\n"
        "@pytest.mark.e2e\n"
        "def test_e(monkeypatch):\n"
        "    pass\n"
    )
    assert _scan(tmp_path, unit_in_e2e) == {}
    no_marker = "import pytest\npytestmark = pytest.mark.unit\ndef test_a(monkeypatch):\n    monkeypatch.setattr('invisible_core._geo._http_get', None)\n"
    assert _scan(tmp_path, no_marker) == {}


def test_a_word_in_a_comment_or_a_docstring_counts_for_nothing(tmp_path):
    source = "import pytest\npytestmark = pytest.mark.e2e\n# monkeypatch.setattr('_geo._http_get', None)\ndef test_a():\n    '''_lab_egress.echoes_of and measure_exit'''\n"
    assert _scan(tmp_path, source) == {}


def test_the_verdict_names_the_file_and_the_cell_of_each_wrong_row():
    found = {"test_a_e2e.py": [(10, "replaces _http_get")], "test_b_e2e.py": [(3, "uses _udp_line.egress_by_proxy")]}
    ids = {"proxy-socks5-both-v4"}
    row = {"file": "test_a_e2e.py", "cell": "proxy-socks5-both-v4", "why": "a sentence"}
    assert problems(found, {"entries": [row]}, ids) and "test_b_e2e.py" in "\n".join(problems(found, {"entries": [row]}, ids))
    both = [row, {"file": "test_b_e2e.py", "cell": "proxy-socks5-both-v4", "why": "a sentence"}]
    assert problems(found, {"entries": both}, ids) == []
    assert any("test_c_e2e.py" in p for p in problems(found, {"entries": both + [{"file": "test_c_e2e.py", "cell": "proxy-socks5-both-v4", "why": "w"}]}, ids))
    assert any("no cell" in p and "test_b_e2e.py" in p for p in problems(found, {"entries": [row, {"file": "test_b_e2e.py", "why": "w"}]}, ids))
    wrong = problems(found, {"entries": [row, {"file": "test_b_e2e.py", "cell": "no-such-cell", "why": "w"}]}, ids)
    assert any("test_b_e2e.py" in p and "no-such-cell" in p for p in wrong)


def test_a_row_with_no_why_is_red():
    """Known bad: the row names the file and a cell of the catalogue and says nothing of why the test replaces the measurement (absent, empty, or only spaces)."""
    found = {"test_a_e2e.py": [(10, "replaces _http_get")]}
    ids = {"proxy-socks5-both-v4"}
    for row in ({"file": "test_a_e2e.py", "cell": "proxy-socks5-both-v4"},
                {"file": "test_a_e2e.py", "cell": "proxy-socks5-both-v4", "why": ""},
                {"file": "test_a_e2e.py", "cell": "proxy-socks5-both-v4", "why": "   "}):
        assert any("test_a_e2e.py" in p and "no why" in p for p in problems(found, {"entries": [row]}, ids)), row
    assert problems(found, {"entries": [dict(row, why="a sentence")]}, ids) == []


def test_two_rows_for_one_file_are_red_even_when_each_is_whole():
    """Known bad: a row is by file, so the second row of a file is never read; it used to pass in silence (the first one won)."""
    found = {"test_a_e2e.py": [(10, "replaces _http_get")]}
    ids = {"proxy-socks5-both-v4", "proxy-http-v4"}
    one = {"file": "test_a_e2e.py", "cell": "proxy-socks5-both-v4", "why": "a sentence"}
    two = {"file": "test_a_e2e.py", "cell": "proxy-http-v4", "why": "another sentence"}
    assert problems(found, {"entries": [one]}, ids) == []
    assert any("test_a_e2e.py" in p and "more than one row" in p for p in problems(found, {"entries": [one, two]}, ids))
    # also when the second is the one with no why: the first row being whole is no excuse
    assert any("more than one row" in p for p in problems(found, {"entries": [one, {"file": "test_a_e2e.py", "cell": "proxy-http-v4"}]}, ids))


def test_a_scan_that_read_no_e2e_file_is_red_whatever_it_found(tmp_path):
    """Known bad: a directory with no e2e file (or none with the marker) flags nothing, and flagging nothing is not the verdict of a scan that looked: the guard says how many files it read."""
    (tmp_path / "test_unit_only.py").write_text("import pytest\npytestmark = pytest.mark.unit\ndef test_a():\n    pass\n", encoding="utf-8")
    assert flagged(tmp_path) == {} and e2e_files(tmp_path) == []
    assert scan_problem(len(e2e_files(tmp_path))) is not None and "read 0 e2e files" in scan_problem(len(e2e_files(tmp_path)))
    assert scan_problem(MIN_E2E_FILES_READ - 1) is not None and scan_problem(MIN_E2E_FILES_READ) is None


def test_the_count_of_e2e_files_is_the_one_the_scan_makes(tmp_path):
    """The scan counts the e2e files itself (the marker as ``pytestmark`` or as a decorator); a unit file, a conftest and a helper are not counted."""
    marked = "import pytest\npytestmark = pytest.mark.e2e\ndef test_a():\n    pass\n"
    decorated = "\n".join(["import pytest", "@pytest.mark.e2e", "def test_a():", "    pass", ""])
    (tmp_path / "test_one_e2e.py").write_text(marked, encoding="utf-8")
    (tmp_path / "test_two_e2e.py").write_text(decorated, encoding="utf-8")
    (tmp_path / "test_unit.py").write_text("import pytest\npytestmark = pytest.mark.unit\n", encoding="utf-8")
    (tmp_path / "conftest.py").write_text(marked, encoding="utf-8")
    (tmp_path / "_helper.py").write_text(marked, encoding="utf-8")
    assert e2e_files(tmp_path) == ["test_one_e2e.py", "test_two_e2e.py"]


# -- the replacement that arrives from another module of the tests: a fixture imported by name, a function that calls one that replaces ---------------------------------------------------------------

def _scan_files(tmp_path: Path, files: Dict[str, str]) -> Dict[str, List[Tuple[int, str]]]:
    for name, source in files.items():
        (tmp_path / name).write_text(source, encoding="utf-8")
    return flagged(tmp_path)


REPLACING_FIXTURE = (
    "import pytest\n"
    "pytestmark = pytest.mark.e2e\n"
    "@pytest.fixture(autouse=True)\n"
    "def _hermetic_session(monkeypatch):\n"
    "    monkeypatch.setattr('invisible_core._geo._http_get', None)\n"
    "def test_other():\n"
    "    pass\n"
)


def test_a_fixture_imported_by_name_from_another_test_file_that_replaces_the_measurement_is_found(tmp_path):
    """Known bad: a fixture is not called, pytest runs it for the file that has it in its namespace, so ``from test_other_e2e import _hermetic_session`` replaces the measurement for the importing file, and the
    importing file is not flagged for a call it never makes. Both files are flagged: the one that replaces, and the one that imports it, at the line of the import."""
    importer = "import pytest\nfrom test_other_e2e import _hermetic_session  # noqa: F401\npytestmark = pytest.mark.e2e\ndef test_a():\n    pass\n"
    found = _scan_files(tmp_path, {"test_other_e2e.py": REPLACING_FIXTURE, "test_importer_e2e.py": importer})
    assert sorted(found) == ["test_importer_e2e.py", "test_other_e2e.py"], found
    assert [line for line, _ in found["test_importer_e2e.py"]] == [2] and "test_other_e2e._hermetic_session" in found["test_importer_e2e.py"][0][1], found


def test_a_name_of_a_module_imported_whole_that_replaces_the_measurement_is_found_when_it_is_used_and_not_called(tmp_path):
    importer = "import pytest\nimport test_other_e2e as other\npytestmark = [pytest.mark.e2e, pytest.mark.usefixtures('x')]\nFIXTURE = other._hermetic_session\ndef test_a():\n    pass\n"
    found = _scan_files(tmp_path, {"test_other_e2e.py": REPLACING_FIXTURE, "test_importer_e2e.py": importer})
    assert [line for line, _ in found["test_importer_e2e.py"]] == [4], found


def test_a_function_that_calls_a_function_that_replaces_the_measurement_replaces_it_too_however_far(tmp_path):
    """The chain: the file calls ``_outer.prepare``, which calls ``_inner.hermetic``, which replaces ``_http_get``. The file is flagged at the call; a file that calls a function of the chain that replaces nothing is not."""
    files = {
        "_inner.py": "def hermetic(monkeypatch):\n    monkeypatch.setattr('invisible_core._geo._http_get', None)\n",
        "_outer.py": "import _inner\ndef prepare(monkeypatch):\n    _inner.hermetic(monkeypatch)\ndef innocent():\n    return 1\n",
        "test_calls_e2e.py": "import pytest\nimport _outer\npytestmark = pytest.mark.e2e\ndef test_a(monkeypatch):\n    _outer.prepare(monkeypatch)\n",
        "test_innocent_e2e.py": "import pytest\nimport _outer\nfrom _outer import innocent\npytestmark = pytest.mark.e2e\ndef test_a():\n    _outer.innocent()\n    innocent()\n",
    }
    found = _scan_files(tmp_path, files)
    assert sorted(found) == ["test_calls_e2e.py"] and [line for line, _ in found["test_calls_e2e.py"]] == [5], found


def test_an_import_of_a_name_that_replaces_nothing_and_the_declaration_of_the_lab_of_the_session_are_not_found(tmp_path):
    """The positives beside the negatives: a fixture of another test file that replaces nothing, a function marked ``unit`` of a file that is not e2e, and ``_lab_egress.install`` (the declaration of the
    lab, which wraps the real function in a counter and passes every question on) are no source of a replacement."""
    files = {
        "test_other_e2e.py": ("import pytest\n" "pytestmark = pytest.mark.e2e\n" "@pytest.fixture\n" "def quiet():\n" "    return 1\n"),
        "test_a_unit.py": ("import pytest\n" "pytestmark = pytest.mark.unit\n" "@pytest.mark.unit\n" "def loud(monkeypatch):\n" "    monkeypatch.setattr('invisible_core._geo._http_get', None)\n"),
        "_lab_egress.py": "def install(patch):\n    patch.setattr('invisible_core._geo._http_get', None)\n",
        "test_importer_e2e.py": ("import pytest\nfrom test_other_e2e import quiet\nfrom test_a_unit import loud\nfrom _lab_egress import install\n"
                                 "pytestmark = pytest.mark.e2e\ndef test_a(monkeypatch):\n    install(monkeypatch)\n    quiet()\n"),
    }
    assert _scan_files(tmp_path, files) == {}
