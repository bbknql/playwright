"""No file of tests/ keys a dict or a set of requests by `id(request)`: the key is the request object.

`id()` is an address, and an address is the identity of an object only while the object is alive. From Python 3.13 the allocator hands the address of a freed
object to the next one that is made at once, so a table keyed by `id(request)` that holds the request only by its address can find two different requests under one
key: `Heard.open` of tests/fakeweb/profile_p2.py lost the entry of a request when a temporary `Req` of the next scenario step took its address
(`test_another_request_open_besides_the_lost_one_is_hung`, red on 3.13 and 3.14). A table keyed by the object itself (`self.open[request]`, as profile_p4 does) keeps the
request alive for as long as the key is there and cannot meet that address again.

What is scanned, with `ast`, in every `.py` of tests/ (helpers and fakeweb included): `id(x)` where `x` is named like a request (`request`, `req`, `r`, or an attribute
`.request`), used as

* the key of a subscript (`flights[id(request)] = ...`, `del flights[id(request)]`, `flights[id(request)]`);
* the first argument of `pop`, `get`, `setdefault`, `add`, `discard`, `remove` or `__contains__`;
* the left side of `in` / `not in` (`id(request) in flights`);
* a key of a dict display or comprehension, an element of a set display or comprehension.

What is not a key and is left alone: an `id(request)` written as a value in a log entry (`entry.update(req=id(request))`), which names the request in a log and looks nothing up.
Every finding is named with its file, its line and the correction. The scan is proved on small synthetic sources of its own: the forbidden forms are found at their line,
the correct forms are not.

Known-bad input: `self.open[id(request)] = request.url`, `flights.pop(id(request), None)`, `id(request) in flights`, `seen.add(id(request))`. The green case is `self.open[request] = request.url`.
"""
from __future__ import annotations

import ast
import pathlib
from typing import Dict, List, NamedTuple

import pytest

pytestmark = pytest.mark.unit

TESTS = pathlib.Path(__file__).resolve().parent
THE_RULE = ("a table of requests is keyed by the request object, not by id(request): the allocator reuses the address of a freed object (Python 3.13 and later at once), "
            "so two requests can share one key")
FIX = "key it by the request itself (`table[request]`, `table.pop(request, None)`, `request in table`)"

#: The names a request has in the code of tests/.
REQUEST_NAMES = frozenset({"request", "req", "r"})
#: The methods whose first argument is a key.
KEY_METHODS = frozenset({"pop", "get", "setdefault", "add", "discard", "remove", "__contains__"})


class Finding(NamedTuple):
    line: int
    what: str
    text: str


def _is_a_request(node: ast.AST) -> bool:
    return (isinstance(node, ast.Name) and node.id in REQUEST_NAMES) or (isinstance(node, ast.Attribute) and node.attr in REQUEST_NAMES)


def _is_id_of_a_request(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "id"
            and len(node.args) == 1 and not node.keywords and _is_a_request(node.args[0]))


def _use(node: ast.AST, parent: ast.AST) -> str:
    """How `parent` uses the `id(request)` that is `node`, as a key; "" when it is not a key."""
    if isinstance(parent, ast.Subscript) and parent.slice is node:
        return "the key of a subscript"
    if isinstance(parent, ast.Call) and isinstance(parent.func, ast.Attribute) and parent.func.attr in KEY_METHODS and parent.args and parent.args[0] is node:
        return "the key given to `%s`" % parent.func.attr
    if isinstance(parent, ast.Compare) and parent.left is node and any(isinstance(op, (ast.In, ast.NotIn)) for op in parent.ops):
        return "the left side of an `in` test"
    if isinstance(parent, ast.Dict) and any(key is node for key in parent.keys):
        return "a key of a dict display"
    if isinstance(parent, ast.Set):
        return "an element of a set display"
    if isinstance(parent, ast.DictComp) and parent.key is node:
        return "the key of a dict comprehension"
    if isinstance(parent, ast.SetComp) and parent.elt is node:
        return "the element of a set comprehension"
    return ""


def scan(source: str) -> List[Finding]:
    """Every `id(request)` of ``source`` used as a key, in the order of the lines."""
    tree = ast.parse(source)
    parents: Dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    findings: List[Finding] = []
    for node in ast.walk(tree):
        if _is_id_of_a_request(node):
            use = _use(node, parents[node])
            if use:
                findings.append(Finding(node.lineno, "id(request) used as " + use, ast.get_source_segment(source, parents[node]) or ""))
    return sorted(findings, key=lambda f: (f.line, f.what))


def _files() -> List[pathlib.Path]:
    return sorted(p for p in TESTS.rglob("*.py") if "__pycache__" not in p.parts)


def problems_of(path: pathlib.Path, source: str) -> List[str]:
    """One line for each finding of ``source``: file, line, what it is, the correction."""
    return ["%s:%d: %s (%s): %s" % (path.relative_to(TESTS.parent).as_posix() if path.is_absolute() and TESTS.parent in path.parents else path.as_posix(),
                                    f.line, f.what, f.text, FIX) for f in scan(source)]


def test_no_file_of_the_tests_keys_a_table_of_requests_by_id():
    files = _files()
    names = {p.relative_to(TESTS).as_posix() for p in files}
    assert len(files) > 100 and {"fakeweb/profile_p2.py", "fakeweb/profile_p4.py", "_goto_progress.py"} <= names, "the scan does not read the files it should read: %d files" % len(files)
    problems: List[str] = []
    for path in files:
        problems += problems_of(path, path.read_text(encoding="utf-8"))
    assert not problems, "\n".join(problems) + "\n" + THE_RULE


# -------------------------------------------------------------------------------------------------------------- the scan, on small sources of its own
#: Known-bad sources and the line the scan must name; known-good sources it must leave alone.
BAD = [
    ("def f(request):\n    self.open[id(request)] = request.url\n", 2),
    ("flights.pop(id(request), None)\n", 1),
    ("flights.get(id(request))\n", 1),
    ("flights.setdefault(id(request), Flight(request)).state = 1\n", 1),
    ("if id(request) in flights:\n    pass\n", 1),
    ("if id(req) not in flights:\n    pass\n", 1),
    ("seen.add(id(request))\n", 1),
    ("seen.discard(id(response.request))\n", 1),
    ("del flights[id(r)]\n", 1),
    ("table = {id(request): request.url}\n", 1),
    ("table = {id(r): r.url for r in requests}\n", 1),
    ("table = {id(r) for r in requests}\n", 1),
    ("table = {id(request), 1}\n", 1),
]
GOOD = [
    "self.open[request] = request.url\n",
    "flights.pop(request, None)\n",
    "flights.setdefault(request, Flight(request)).state = 1\n",
    "if request in flights:\n    pass\n",
    "seen.add(request)\n",
    "entry.update(req=id(request), type=request.resource_type)\n",     # a name in a log: nothing is looked up by it
    "entry = {'req': id(request)}\n",
    "log.append(id(request))\n",
    "seen.add(id(page))\n",                                           # not a request: out of this rule
    "flights.pop(id(request, 1), None)\n",                            # not the builtin with one argument
]


def test_the_scan_names_every_form_of_a_request_keyed_by_its_id():
    for source, line in BAD:
        found = scan(source)
        assert [f.line for f in found] == [line], "the scan should name line %d, and only it, in:\n%s\nit named: %s" % (line, source, found)


def test_the_scan_leaves_the_requests_keyed_by_the_object_alone():
    for source in GOOD:
        assert scan(source) == [], "the scan named a form that keys by the object or names a request in a log, in:\n%s" % source


def test_a_finding_says_the_file_the_line_the_rule_and_the_correction():
    source = "class Heard:\n    def start(self, request):\n        self.open[id(request)] = request.url\n"
    lines = problems_of(pathlib.Path("fakeweb/profile_p2.py"), source)
    assert len(lines) == 1, lines
    assert lines[0].startswith("fakeweb/profile_p2.py:3: id(request) used as the key of a subscript (self.open[id(request)]): "), lines
    assert "table[request]" in lines[0] and "request" in THE_RULE and "address" in THE_RULE, lines
