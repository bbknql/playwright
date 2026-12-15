"""Nothing is announced under a parent that is gone.

A Playwright client drops an object, and the whole subtree under it, when it is told `__dispose__`. A `__create__` that
names a dropped parent makes it throw ("Cannot find object"), so the server must refuse to announce an object whose
parent, or any ancestor, was disposed: the constructor raises `TargetClosedError`, nothing is registered and nothing is
sent.

NO BROWSER HERE: a real `Server` with a transport that records every message it is handed, and two tiny `Dispatcher`
subclasses. The cases: a child under a disposed parent; a grandchild under a parent whose own parent was disposed (the
subtree was dropped silently, so the client has no guid for the parent either); and, as the positive, a child under a
live parent, which is created, registered and announced once.
"""
from __future__ import annotations

import copy

import pytest

from invisible_core.juggler.connection import TargetClosedError
from invisible_playwright._juggler.dispatcher import Dispatcher, Server

from _wire_oracle import wire_problems

pytestmark = pytest.mark.unit


class Recorder:
    """What a transport holds of the server's messages: a copy of each, in the order they were sent."""

    def __init__(self):
        self.messages = []

    def emit_message(self, message):
        self.messages.append(copy.deepcopy(message))


class Holder(Dispatcher):
    TYPE = "Holder"


class Leaf(Dispatcher):
    TYPE = "Leaf"


@pytest.fixture
def wire():
    server = Server()
    recorder = Recorder()
    server.attach(recorder)
    yield server, recorder
    server.shutdown()


def _try_to_build(server, parent, guid):
    """Build a leaf under `parent`; return (what was raised or None, the leaf or None)."""
    try:
        return None, Leaf(server, parent, {"name": guid}, guid=guid)
    except BaseException as failure:  # noqa: BLE001 - what is caught is asserted on
        return failure, None


def _what_was_seen(server, recorder, caught, guid, dispose_at):
    """The list of what is wrong, in words (empty when nothing is)."""
    seen = []
    if not isinstance(caught, TargetClosedError):
        seen.append("the constructor raised %r, not TargetClosedError" % (caught,))
    after = recorder.messages[dispose_at + 1:]
    if after:
        seen.append("%d message(s) were sent after the __dispose__: %s"
                    % (len(after), [(m.get("guid"), m.get("method")) for m in after]))
    if guid in server._objects:
        seen.append("the guid %r is in the server's registry" % guid)
    seen.extend(wire_problems(recorder.messages))
    return seen


def test_a_child_under_a_disposed_parent_is_refused_and_leaves_nothing(wire):
    server, recorder = wire
    parent = Holder(server, None, {})
    parent.dispose()
    dispose_at = len(recorder.messages) - 1
    assert recorder.messages[dispose_at]["method"] == "__dispose__"

    caught, leaf = _try_to_build(server, parent, "leaf@child")

    seen = _what_was_seen(server, recorder, caught, "leaf@child", dispose_at)
    assert not seen, "a child under a disposed parent: " + "; ".join(seen)


def test_a_grandchild_under_a_parent_whose_own_parent_is_disposed_is_refused_and_leaves_nothing(wire):
    server, recorder = wire
    grandparent = Holder(server, None, {})
    parent = Holder(server, grandparent, {})
    grandparent.dispose()          # the subtree is dropped silently: no message of its own for `parent`
    dispose_at = len(recorder.messages) - 1
    assert recorder.messages[dispose_at]["method"] == "__dispose__"
    assert recorder.messages[dispose_at]["guid"] == grandparent.guid

    caught, leaf = _try_to_build(server, parent, "leaf@grandchild")

    seen = _what_was_seen(server, recorder, caught, "leaf@grandchild", dispose_at)
    assert not seen, "a grandchild under a dropped subtree: " + "; ".join(seen)


def test_a_child_under_a_live_parent_is_created_registered_and_announced_once(wire):
    server, recorder = wire
    parent = Holder(server, None, {})
    caught, leaf = _try_to_build(server, parent, "leaf@live")

    assert caught is None, "a child under a live parent raised %r" % (caught,)
    assert server._objects.get("leaf@live") is leaf
    creates = [m for m in recorder.messages if m.get("method") == "__create__" and m["params"]["guid"] == "leaf@live"]
    assert len(creates) == 1, creates
    assert creates[0]["guid"] == parent.guid
    assert creates[0]["params"]["type"] == "Leaf"
    assert wire_problems(recorder.messages) == []
