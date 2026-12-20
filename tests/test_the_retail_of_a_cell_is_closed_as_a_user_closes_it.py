"""The retail browser of a cell is closed the way a user closes it, and a cell says so when it was not.

Retail used to be ended with its whole tree (``RetailSession.__exit__``): its normal close and its pings never ran, while ours closes and sends its pings, so the two legs of ``name.questions`` and ``machine.questions`` were not
the same perimeter. ``RetailSession.quit`` (``Marionette:Quit`` with ``eAttemptQuit``, then the wait for the exit of the process, an event) existed for the model of the Nimbus profile and the cells never called it.

What is held, with no browser and no lab:

* the executor of a retail run closes it with ``Marionette:Quit`` BEFORE the stack ends the tree (``close_retail`` is registered after the session entered the stack, so it runs first), with the guard of ``RETAIL_CLOSE_SECONDS`` and no pace of its own;
* a browser that does not end in the time of the guard is recorded as ``killed`` with the words of the failure, never in silence, and its tree is still ended by the session;
* ours is closed as it always was: no ``retail_close`` in its record;
* a cell whose retail run was ended by the kill, or ended with a code other than 0, has a problem of the reference that says so (``retail_close_problems``), and a run that left no ``retail_close`` says nothing.
"""
from __future__ import annotations

import types
from typing import Any, Dict, List, Optional

import pytest

import _dualstack_cells as cells
import _dualstack_matrix as m
import _dualstack_phases as phases
import _dualstack_services as services

pytestmark = pytest.mark.unit

SITE_PORT, HINT_PORT, STUN_PORT, ECHO_PORT, PLAIN_PORT, PLAIN_PAGE_PORT = 40001, 443, 40002, 40003, 40004, 40005


class FakeSession:
    """A retail session that says, in ``events``, what was done to it and in which order: ``quit <seconds>``, then ``tree ended`` when the stack that holds it unwinds."""

    def __init__(self, events: List[str], failure: Optional[BaseException] = None, code: int = 0) -> None:
        self.events, self.failure, self.code = events, failure, code

    def __enter__(self) -> "FakeSession":
        self.events.append("entered")
        return self

    def __exit__(self, *exc: Any) -> None:
        self.events.append("tree ended")

    def quit(self, seconds: float = 0.0) -> int:
        self.events.append("quit %s" % seconds)
        if self.failure is not None:
            raise self.failure
        return self.code


def fake_retail_opener(monkeypatch: pytest.MonkeyPatch, session: FakeSession) -> None:
    def opener(stack, case):
        stack.enter_context(session)
        return cells.Opened(types.SimpleNamespace(session=session))

    def measure(opened, case, record):
        session.events.append("measured")

    monkeypatch.setitem(cells.OPENERS, "retail", opener)
    monkeypatch.setattr(cells, "measure_tabs", measure)


def case_of(side: str) -> Dict[str, Any]:
    return cells.parse_case({"name": "unit", "destinations": ["dual"], "site_port": SITE_PORT}, side)


def test_the_retail_browser_of_a_run_is_closed_by_marionette_quit_before_its_tree_is_ended_and_the_record_says_so(monkeypatch):
    events: List[str] = []
    fake_retail_opener(monkeypatch, FakeSession(events))
    record = cells.new_record("retail", "unit")
    cells.run_side("retail", case_of("retail"), record)
    assert events == ["entered", "measured", "quit %s" % cells.RETAIL_CLOSE_SECONDS, "tree ended"], "the browser is closed as a user closes it, and only then the stack ends what is left of its tree"
    assert record["retail_close"] == {"how": cells.CLOSED_BY_QUIT, "exit_code": 0, "error": None}


def test_a_retail_browser_that_does_not_end_after_the_quit_is_recorded_as_killed_with_the_reason_and_its_tree_is_still_ended(monkeypatch):
    events: List[str] = []
    fake_retail_opener(monkeypatch, FakeSession(events, RuntimeError("the retail browser did not end in 90 s after Marionette:Quit")))
    record = cells.new_record("retail", "unit")
    cells.run_side("retail", case_of("retail"), record)
    assert events[-2:] == ["quit %s" % cells.RETAIL_CLOSE_SECONDS, "tree ended"], events
    assert record["retail_close"] == {"how": cells.CLOSED_BY_KILL, "exit_code": None, "error": {"class": "RuntimeError", "message": "the retail browser did not end in 90 s after Marionette:Quit"}}


def test_the_close_of_a_retail_browser_never_raises_whatever_the_session_does():
    for failure in (OSError("the socket is gone"), RuntimeError("the retail session is not open"), KeyError("x")):
        record: Dict[str, Any] = {}
        cells.close_retail(FakeSession([], failure), record)
        assert record["retail_close"]["how"] == cells.CLOSED_BY_KILL and record["retail_close"]["error"]["class"] == type(failure).__name__


def test_the_browser_of_ours_is_closed_as_it_always_was_and_its_record_has_no_retail_close(monkeypatch):
    events: List[str] = []

    def opener(stack, case):
        stack.callback(events.append, "ours closed")
        return cells.Opened(object())

    monkeypatch.setitem(cells.OPENERS, "ours", opener)
    monkeypatch.setattr(cells, "measure_tabs", lambda opened, case, record: events.append("measured"))
    phases.stop()
    record = cells.new_record("ours", "unit")
    cells.run_side("ours", case_of("ours"), record)
    assert events == ["measured", "ours closed"] and "retail_close" not in record


# ---------------------------------------------------------------------------------------------------------------------------------------------- what a cell says when retail was not closed as a user closes it

def fake_ports() -> m.Ports:
    return m.Ports(SITE_PORT, HINT_PORT, STUN_PORT, ECHO_PORT, {r.name: ("192.0.2.1", 41000 + n) for n, r in enumerate(m.all_roads())}, PLAIN_PORT, PLAIN_PAGE_PORT)


def run(close: Optional[Dict[str, Any]] = None, proxy_log: Optional[List[Dict[str, Any]]] = None, name: str = "retail-run") -> m.RunData:
    record: Dict[str, Any] = {"side": "retail", "case": name, "launch": {"ok": True, "error": None}, "webrtc": None, "session": None, "errors": [], "prefs_that_differ": {},
                              "visits": [{"context": "default", "dest": "dual", "n": 1, "outcome": "ok", "family": 4, "protocol": "h2", "next_hop": "h2"}]}
    if close is not None:
        record["retail_close"] = close
    return m.RunData(record, proxy_log=proxy_log or [], echo_log=[{"service": "echo", "family": 4}])


def names_only_rows(proxy: str) -> List[Dict[str, Any]]:
    return [{"proxy": proxy, "type": "http", "command": "CONNECT", "target_kind": "name", "target": "echo.test", "port": services.HTTPS_PORT, "outcome": "ok"},
            {"proxy": proxy, "type": "http", "command": "CONNECT", "target_kind": "name", "target": "dual.test", "port": SITE_PORT, "outcome": "ok"}]


QUIT = {"how": cells.CLOSED_BY_QUIT, "exit_code": 0, "error": None}
KILLED = {"how": cells.CLOSED_BY_KILL, "exit_code": None, "error": {"class": "RuntimeError", "message": "the retail browser did not end in 90 s after Marionette:Quit"}}


def test_a_retail_run_that_was_ended_by_the_kill_or_ended_with_a_code_is_a_problem_of_the_reference_and_one_closed_by_the_quit_or_with_no_record_of_it_is_not():
    assert m.retail_close_problems([run(QUIT), None, run(None)]) == [], "closed by the quit with code 0, a run that was not made and a record that has no close say nothing"
    killed = m.retail_close_problems([run(KILLED, name="retail-x")])
    assert len(killed) == 1 and killed[0].startswith("lab error, no finding about ours") and "retail-x" in killed[0] and "did not end after Marionette:Quit" in killed[0] and "its pings never ran" in killed[0]
    assert "the retail browser did not end in 90 s after Marionette:Quit" in killed[0], "the words of the failure are in the problem"
    coded = m.retail_close_problems([run(dict(QUIT, exit_code=3), name="retail-y")])
    assert len(coded) == 1 and "retail-y" in coded[0] and "code 3" in coded[0]
    both = m.retail_close_problems([run(KILLED, name="launch"), run(KILLED, name="context")])
    assert len(both) == 2, "each run of retail that was ended is a problem of its own"


def judged(close: Optional[Dict[str, Any]]) -> m.CellResult:
    cell = m.cell_by_id("socks5-names-only")
    assert cell.road is not None and cell.ref_outcome is not None
    ours = run(None, names_only_rows(cell.road.name), name="ours")
    ours.record["side"] = "ours"
    retail = run(close, names_only_rows(cell.road.name))
    return m.judge_cell(cell, ours, {cell.ref_outcome.id: retail}, fake_ports(), lambda address: None)


def test_a_cell_whose_retail_was_ended_by_the_kill_says_so_and_a_cell_whose_retail_was_closed_does_not():
    killed = judged(KILLED)
    assert [p for p in killed.reference_problems if "did not end after Marionette:Quit" in p], killed.reference_problems
    closed = judged(QUIT)
    assert not [p for p in closed.reference_problems if "Marionette:Quit" in p], closed.reference_problems
    older = judged(None)
    assert not [p for p in older.reference_problems if "Marionette:Quit" in p], "a record of a run that has no close says nothing"
