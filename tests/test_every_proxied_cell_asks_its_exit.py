"""The row ``verify_exit_asked`` (``_every_proxied_cell_asks_its_exit``) does what its docstring says, with synthetic records of a proxy and of the echo of the lab: no browser, no lab, no network, no clock.

What is held: a cell that does not list ``exit-asked`` is judged on the records of ours (no question through the proxy, or a question the proxy refused, appends the difference of ``check_exit_asked``; a CONNECT the proxy served and a request the
echo recorded append nothing); a cell that lists ``exit-asked`` appends nothing from this row, whatever the records say (the row ``verify_outcome_checks`` judges it, so the same missing question is one difference and never two).
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

import _dualstack_matrix as matrix
import _every_proxied_cell_asks_its_exit as row

pytestmark = pytest.mark.unit

ECHO_PORT = matrix.services.HTTPS_PORT


def connect(outcome: str = matrix.proxies.OK, port: int = ECHO_PORT) -> Dict[str, Any]:
    """One record of a proxy: a CONNECT to ``port``, with the outcome the proxy gave it."""
    return {"proxy": "names-only", "command": "CONNECT", "target_kind": "name", "target": "echo.test", "port": port, "outcome": outcome}


def cell(checks=()) -> Any:
    return SimpleNamespace(id="a-cell", checks=tuple(checks))


def ours(proxy_log: List[Dict[str, Any]], echo_log: List[Dict[str, Any]]) -> Any:
    return SimpleNamespace(proxy_log=proxy_log, echo_log=echo_log)


def judged(the_cell: Any, the_ours: Any) -> Any:
    """What ``verify_exit_asked`` appends to ``result.differences`` for the cell."""
    result = SimpleNamespace(differences=[], reference_problems=[])
    assert row.verify_exit_asked(the_cell, the_ours, SimpleNamespace(proxy_log=[]), None, result) is None
    return result


def test_a_cell_whose_exit_was_asked_through_the_proxy_appends_nothing():
    result = judged(cell(), ours([connect()], [{"service": "echo"}]))
    assert result.differences == [] and result.reference_problems == []


def test_a_cell_with_no_question_through_the_proxy_and_an_empty_echo_appends_the_exit_difference():
    result = judged(cell(), ours([], []))
    assert [d.column for d in result.differences] == [matrix.EXIT_ASKED_COLUMN], "a launch that never asked its exit through the proxy must be one difference of the column %s" % matrix.EXIT_ASKED_COLUMN
    assert "not asked" in result.differences[0].signature


def test_a_question_the_proxy_served_that_the_echo_never_recorded_appends_the_difference():
    result = judged(cell(), ours([connect()], []))
    assert [d.column for d in result.differences] == [matrix.EXIT_ASKED_COLUMN]


def test_a_question_the_proxy_refused_appends_the_difference_and_names_the_outcome():
    result = judged(cell(), ours([connect(outcome="refused_name_only")], [{"service": "echo"}]))
    assert [d.column for d in result.differences] == [matrix.EXIT_ASKED_COLUMN]
    assert "refused_name_only" in result.differences[0].signature


def test_a_connect_to_another_port_is_not_the_question_of_the_exit():
    result = judged(cell(), ours([connect(port=ECHO_PORT + 1)], [{"service": "echo"}]))
    assert [d.column for d in result.differences] == [matrix.EXIT_ASKED_COLUMN]


@pytest.mark.parametrize("proxy_log,echo_log", [([], []), ([connect()], []), ([connect(outcome="refused_name_only")], [{"service": "echo"}]), ([connect()], [{"service": "echo"}])],
                         ids=["not-asked", "no-echo", "refused", "asked"])
def test_a_cell_that_lists_exit_asked_in_its_checks_appends_nothing_from_this_row(proxy_log, echo_log):
    result = judged(cell(checks=("exit-asked",)), ours(proxy_log, echo_log))
    assert result.differences == [], "the cell lists exit-asked, the row verify_outcome_checks judges it: this row must not add a second difference"


def test_the_difference_of_this_row_is_the_one_check_exit_asked_gives_and_is_not_changed():
    proxy_log, echo_log = [], []
    result = judged(cell(), ours(proxy_log, echo_log))
    assert result.differences == [matrix.check_exit_asked(proxy_log, echo_log)]


def test_the_name_of_the_check_the_row_leaves_alone_is_a_check_of_the_matrix():
    assert row.CHECK_NAME in matrix.OUTCOME_CHECKS
