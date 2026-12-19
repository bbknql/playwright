"""A test that asserts the host ports of a connection are consecutive (N, N+1) runs alone, in the serial pass of the e2e run, and says so only with the probe.

``tests/test_declared_host_network_e2e.py`` reads the ports the browser chose for one connection: the engine draws a pair N, N+1 at random in
49152-65535. A pair is consecutive unless a port in between is taken by another socket: two sockets cannot hold one port, and the engine, like the
system's allocator, goes on to the next free port. With four workers in parallel, another worker's browser or test server can take N+1 between the draw and
the bind (the same port space, the same machine). The e2e run already has a place for a test that needs the machine alone: the ``wall_clock`` group
(``invisible_core.testing.e2e.passes``: everything else first at the width asked, then these on the serial path, after the last parallel test has ended).
The tests that assert consecutive ports carry that marker. Found by reading the file's AST: any test function with an assertion that something equals
another plus one.

Such an assertion is also never bare. The criterion, by name: in a test function, every ``assert`` whose test contains ``x == y + 1`` must be an ``or`` with
another operand of the form ``<name> is None`` where the name holds both words ``free`` and ``between`` (the probe's result, ``free_between``, or a call of
``_free_port_between``): the pair is consecutive, or no port in between is free. An assertion of consecutive ports without the probe is red again.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

FILE = Path(__file__).resolve().parent / "test_declared_host_network_e2e.py"


def _marks(fn: ast.FunctionDef) -> set:
    return {d.attr for d in fn.decorator_list if isinstance(d, ast.Attribute) and isinstance(d.value, ast.Attribute) and d.value.attr == "mark"}


def _asserts_a_consecutive_pair(fn: ast.FunctionDef) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Assert):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Add) and isinstance(sub.right, ast.Constant) and sub.right.value == 1:
                    return True
    return False


def _is_plus_one(node) -> bool:
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and isinstance(node.right, ast.Constant) and node.right.value == 1


def _is_consecutive_comparison(node) -> bool:
    return (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)
            and any(_is_plus_one(side) for side in [node.left, *node.comparators]))


def _is_probe_is_none(node) -> bool:
    """``<name holding "free" and "between"> is None`` (the name may be the result variable or the helper that was called)."""
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Is)
            and isinstance(node.comparators[0], ast.Constant) and node.comparators[0].value is None):
        return False
    return any(isinstance(n, ast.Name) and "free" in n.id and "between" in n.id for n in ast.walk(node.left))


def _without_the_probe(fn: ast.FunctionDef) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Assert) and any(_is_consecutive_comparison(sub) for sub in ast.walk(node.test)):
            test = node.test
            probed = (isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or)
                      and any(_is_probe_is_none(value) for value in test.values))
            if not probed:
                return True
    return False


def unprobed(source: str) -> list:
    tree = ast.parse(source)
    return [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_") and _without_the_probe(n)]


def unserial(source: str) -> list:
    tree = ast.parse(source)
    return [n.name for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_") and _asserts_a_consecutive_pair(n) and "wall_clock" not in _marks(n)]


def test_every_test_that_asserts_consecutive_ports_runs_in_the_serial_group():
    assert unserial(FILE.read_text(encoding="utf-8")) == []


def test_the_two_known_tests_are_found():
    tree = ast.parse(FILE.read_text(encoding="utf-8"))
    found = sorted(n.name for n in tree.body if isinstance(n, ast.FunctionDef) and _asserts_a_consecutive_pair(n))
    assert found == ["test_the_host_ports_are_those_of_a_windows_machine", "test_two_connections_on_one_page_get_their_own_port_pair"], found


def test_a_consecutive_port_test_without_the_marker_is_refused():
    body = ["def test_x():", "    assert b == a + 1"]
    assert unserial("\n".join(body)) == ["test_x"]
    assert unserial("\n".join(["@pytest.mark.wall_clock"] + body)) == []


def test_every_test_that_asserts_consecutive_ports_says_so_with_the_probe():
    assert unprobed(FILE.read_text(encoding="utf-8")) == []


def test_a_consecutive_port_assertion_without_the_probe_is_refused():
    bare = ["def test_x():", "    assert b == a + 1"]
    assert unprobed("\n".join(bare)) == ["test_x"]
    assert unprobed("\n".join(["def test_x():", "    assert b == a + 1, 'ports'"])) == ["test_x"]
    # An ``or`` whose other operand is not the probe's ``is None`` is not the probe.
    assert unprobed("\n".join(["def test_x():", "    assert b == a + 1 or c"])) == ["test_x"]
    assert unprobed("\n".join(["def test_x():", "    assert b == a + 1 or other is None"])) == ["test_x"]
    # An ``and`` is not an ``or``.
    assert unprobed("\n".join(["def test_x():", "    assert b == a + 1 and free_between is None"])) == ["test_x"]
    # One probed assertion does not cover another that is bare.
    both = ["def test_x():", "    assert b == a + 1 or free_between is None", "    assert d == c + 1"]
    assert unprobed("\n".join(both)) == ["test_x"]


def test_a_consecutive_port_assertion_with_the_probe_is_accepted():
    for probe in ("free_between is None", "_free_port_between(a, b) is None"):
        probed = ["def test_x():", "    assert b == a + 1 or %s, 'message'" % probe]
        assert unprobed("\n".join(probed)) == []
    assert unprobed("\n".join(["def test_x():", "    assert b >= a"])) == []
