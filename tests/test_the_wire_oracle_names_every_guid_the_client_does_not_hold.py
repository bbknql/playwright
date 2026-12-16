"""The wire oracle names every guid the client does not hold, and only those.

The oracle (`_wire_oracle.py`) is the judge of the tests of the wire, so it is tested alone first: a clean sequence gives
no problem, and each way a message can name a guid the client dropped (or never had) gives a problem that names it.
"""
from __future__ import annotations

import pytest

from _wire_oracle import WireOracle, wire_problems

pytestmark = pytest.mark.unit


def create(parent, guid, type_name="Thing", initializer=None):
    return {"guid": parent, "method": "__create__",
            "params": {"type": type_name, "guid": guid, "initializer": initializer or {}}}


def dispose(guid):
    return {"guid": guid, "method": "__dispose__", "params": {}}


def event(guid, method="ping", params=None):
    return {"guid": guid, "method": method, "params": params or {}}


def reply(**result):
    return {"id": 1, "result": result}


def test_a_clean_sequence_gives_no_problem():
    messages = [
        create("", "context@1"),
        create("context@1", "frame@1"),
        create("context@1", "page@1", initializer={"mainFrame": {"guid": "frame@1"}}),
        {"guid": "page@1", "method": "__adopt__", "params": {"guid": "frame@1"}},
        event("page@1", "load", {"frame": {"guid": "frame@1"}}),
        reply(page={"guid": "page@1"}),
        event("page@1", "close"),
        dispose("page@1"),
        dispose("context@1"),
    ]
    assert wire_problems(messages) == []


def test_a_create_under_a_disposed_parent_is_named():
    problems = wire_problems([create("", "context@1"), dispose("context@1"), create("context@1", "frame@1")])
    assert len(problems) == 1, problems
    assert "context@1" in problems[0] and "message #2" in problems[0] and "disposed at message #1" in problems[0], problems


def test_an_initializer_naming_a_disposed_guid_is_named():
    problems = wire_problems([
        create("", "context@1"), create("context@1", "page@1"), create("context@1", "page@2"),
        dispose("page@1"),
        create("context@1", "page@3", initializer={"opener": {"guid": "page@1"}}),
    ])
    assert len(problems) == 1, problems
    assert "page@1" in problems[0] and "disposed at message #3" in problems[0], problems


def test_an_event_on_a_disposed_guid_is_named():
    problems = wire_problems([create("", "page@1"), dispose("page@1"), event("page@1", "close")])
    assert len(problems) == 1, problems
    assert "page@1" in problems[0] and "close" in problems[0], problems


def test_an_event_on_a_child_of_a_disposed_parent_is_named():
    problems = wire_problems([
        create("", "context@1"), create("context@1", "page@1"), create("page@1", "frame@1"),
        dispose("context@1"),
        event("frame@1", "navigated"),
    ])
    assert len(problems) == 1, problems
    assert "frame@1" in problems[0] and "context@1" in problems[0], problems


def test_an_adopt_moves_the_child_so_that_disposing_the_new_parent_drops_it():
    messages = [
        create("", "context@1"), create("context@1", "frame@1"), create("context@1", "page@1"),
        {"guid": "page@1", "method": "__adopt__", "params": {"guid": "frame@1"}},
    ]
    assert wire_problems(messages) == []
    problems = wire_problems(messages + [dispose("page@1"), event("frame@1", "navigated")])
    assert len(problems) == 1, problems
    assert "frame@1" in problems[0] and "page@1" in problems[0], problems
    # before the adopt the frame hung under the context, so disposing the page alone leaves it alone
    before = messages[:3] + [dispose("page@1"), event("frame@1", "navigated")]
    assert wire_problems(before) == []


def test_a_reply_naming_a_disposed_guid_is_named():
    problems = wire_problems([create("", "page@1"), dispose("page@1"), reply(page={"guid": "page@1"})])
    assert len(problems) == 1, problems
    assert "page@1" in problems[0] and "reply" in problems[0], problems


def test_a_guid_never_created_is_told_apart_from_a_disposed_one():
    never = wire_problems([event("ghost@1", "ping")])
    assert len(never) == 1 and "ghost@1" in never[0] and "never" in never[0], never
    disposed = wire_problems([create("", "page@1"), dispose("page@1"), event("page@1", "ping")])
    assert len(disposed) == 1 and "page@1" in disposed[0] and "never" not in disposed[0] and "disposed" in disposed[0], disposed


def test_a_duplicate_create_is_named():
    problems = wire_problems([create("", "page@1"), create("", "page@1")])
    assert len(problems) == 1, problems
    assert "page@1" in problems[0] and "again" in problems[0], problems


def test_a_guid_created_again_after_its_dispose_is_a_duplicate_too():
    problems = wire_problems([create("", "page@1"), dispose("page@1"), create("", "page@1")])
    assert len(problems) == 1 and "page@1" in problems[0], problems


def test_the_oracle_can_be_fed_message_by_message_and_holds_its_problems():
    oracle = WireOracle()
    oracle.feed(create("", "page@1"))
    assert oracle.problems == []
    oracle.feed(event("page@2", "ping"))
    assert len(oracle.problems) == 1 and "page@2" in oracle.problems[0]


def test_a_dict_with_other_keys_is_not_a_channel():
    # {"guid": ..., "extra": ...} is a value that carries a guid, not a reference to an object
    assert wire_problems([create("", "page@1"), event("page@1", "ping", {"info": {"guid": "x", "extra": 1}})]) == []
