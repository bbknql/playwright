"""The cell of the road reads the zone of a page in the realm of the PAGE, as a site does, never through ``page.evaluate``.

``page.evaluate`` of the client runs in a sandbox of its own (the "caller" world, ``FrameTree._createGlobal`` of Juggler), made with the zone its context had when the page loaded. A zone that moves while the
page is open moves the realm of the page (``BrowsingContext::DidSet(TimezoneOverride)``) and not that sandbox, so ``page.evaluate("Intl.DateTimeFormat()...")`` on a page opened before the exit changed reads the old
zone for as long as the page lives (run 50691081411, job doh-linux: eight tests ``BLOCKED`` on ``same page zone: waited for the zone Europe/London ... ['America/New_York']``, while the page opened after the change and
the position read the new exit). No site can read that sandbox. The cell of the zone (``test_the_zone_follows_the_exit_against_retail_e2e.py``) reads through a function the page defines and passes on the same engine.

This test reads the file of the cell and runs nothing: no browser, no network. It is red when a string given to ``evaluate`` there reads ``Intl`` itself, and when the page the cell serves does not define the function
the zone is read through.
"""
from __future__ import annotations

import ast
import pathlib
from typing import Dict, List

CELL = pathlib.Path(__file__).with_name("test_the_road_follows_the_exit_against_retail_e2e.py")


def _constants(tree: ast.Module) -> Dict[str, str]:
    """The module-level names that are a string literal."""
    found: Dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    found[target.id] = node.value.value
    return found


def _evaluated_sources(tree: ast.Module, constants: Dict[str, str]) -> List[str]:
    """The text each ``<something>.evaluate(<first argument>)`` of the file gives the page, when the first argument is a literal or a module-level constant."""
    sources: List[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "evaluate" and node.args):
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            sources.append(first.value)
        elif isinstance(first, ast.Name) and first.id in constants:
            sources.append(constants[first.id])
    return sources


def test_no_string_the_cell_of_the_road_gives_evaluate_reads_intl_itself():
    tree = ast.parse(CELL.read_text(encoding="utf-8"))
    constants = _constants(tree)
    sources = _evaluated_sources(tree, constants)
    assert any("window.__zone" in source for source in sources), "the cell no longer reads the zone through evaluate of a function of the page; found %r" % (sources,)
    reading_intl = [source for source in sources if "Intl." in source]
    assert not reading_intl, (
        "page.evaluate runs in the sandbox of the client, whose zone is the one of its birth, not in the realm of the page: a zone read there does not follow an exit that changes while the page is open. "
        "Read it through a function the page defines (window.__zone). Strings that read Intl themselves: %r" % (reading_intl,))


def test_the_pages_the_cell_serves_define_the_function_the_zone_is_read_through():
    tree = ast.parse(CELL.read_text(encoding="utf-8"))
    constants = _constants(tree)
    page = constants.get("PAGE", "")
    assert "<script>" in page and "window.__zone" in page and "Intl.DateTimeFormat().resolvedOptions().timeZone" in page, "the page of the cell does not define window.__zone from Intl in an inline script: %r" % (page,)
    routes = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "route" and len(node.args) >= 3]
    assert len(routes) == 2, "the cell serves two pages of the site A (/ and /again); found %d routes" % len(routes)
    for route in routes:
        body = route.args[2]
        assert isinstance(body, ast.BinOp) and isinstance(body.left, ast.Name) and body.left.id == "PAGE", "a page the cell serves is not made from PAGE: %s" % ast.unparse(body)
