"""A test that counts the threads it started compares the Thread objects, never their numbers.

The system gives the number of a thread that ended to a new one. A list of numbers taken before the start therefore loses a new thread
that was given the number of one that ended in between, and hides a thread that stayed alive under a number that was free. A dict from
number to name, which only names the threads of one reading, is not such a comparison.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

TESTS = Path(__file__).resolve().parent
NUMBERS = {"ident", "native_id"}


def _reads_every_thread(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "enumerate" \
        and isinstance(node.func.value, ast.Name) and node.func.value.id == "threading"


def numbers_of_threads(source):
    """The lines where a set, a list or a generator is built of the numbers of the threads of ``threading.enumerate()``."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.SetComp, ast.ListComp, ast.GeneratorExp)):
            continue
        threads = {g.target.id for g in node.generators if _reads_every_thread(g.iter) and isinstance(g.target, ast.Name)}
        kept = node.elt.elts if isinstance(node.elt, ast.Tuple) else [node.elt]
        if any(isinstance(e, ast.Attribute) and e.attr in NUMBERS and isinstance(e.value, ast.Name) and e.value.id in threads for e in kept):
            lines.append(node.lineno)
    return sorted(lines)


def test_no_test_counts_threads_by_their_number():
    found = ["%s:%d" % (path.relative_to(TESTS).as_posix(), line)
             for path in sorted(TESTS.rglob("*.py")) for line in numbers_of_threads(path.read_text(encoding="utf-8-sig"))]
    assert found == [], "compare the Thread objects (set(threading.enumerate())), a number is given again to a new thread: %s" % found


def test_the_finder_finds_the_number_form_and_lets_the_object_form_pass():
    wrong = ("before = {t.ident for t in threading.enumerate()}\n"
             "seen = [t.native_id for t in threading.enumerate()]\n"
             "also = set(t.ident for t in threading.enumerate())\n"
             "pairs = [(t.ident, t.name) for t in threading.enumerate()]\n")
    right = ("before = set(threading.enumerate())\n"
             "born = [t for t in threading.enumerate() if t not in before]\n"
             "names = {t.ident: t.name for t in threading.enumerate()}\n"
             "started = {t.name for t in threading.enumerate() if t not in before}\n")
    assert numbers_of_threads(wrong) == [1, 2, 3, 4]
    assert numbers_of_threads(right) == []
