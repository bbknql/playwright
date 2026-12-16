"""An oracle of the protocol wire: which messages name a guid the client does not hold.

A Playwright client keeps a registry of the objects it was told about (`__create__`) and drops one, with every object
under it, when it is told `__dispose__`. It handles the messages in the order they reach it, and it throws when a
message names a guid it does not hold: an event on a disposed guid, a `__create__` under a parent it dropped, an
initializer or a reply that names a channel it dropped (or never had). A throw there is a crash of the client, not a
warning, so a server must never send such a message.

`WireOracle` rebuilds that registry from the messages the server sent, in the order the client handles them, and
records a problem for each message that names a guid the client does not hold:

- a reply (has "id", no "method"): every channel in "result";
- `__create__`: the parent (the message guid) must be alive; the new guid (params "guid") must be neither alive nor
  gone (a duplicate); every channel inside params "initializer" must be alive; then the new guid is alive under that
  parent;
- `__adopt__`: the message guid and params "guid" must be alive; the child's parent becomes the message guid;
- `__dispose__`: the guid must be alive; it and every alive descendant (by the parent map, transitively) become gone;
- any other event: the message guid must be alive, and every channel inside params.

A channel is a dict whose only key is "guid" with a str value, found recursively in dicts and lists.

No test is in this module: it is the judge the tests of the wire share.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Iterator, List, Optional


def channels_in(value: Any) -> Iterator[str]:
    """The guid of every channel inside `value`, found recursively in dicts and lists."""
    if isinstance(value, dict):
        if set(value) == {"guid"} and isinstance(value["guid"], str):
            yield value["guid"]
            return
        for item in value.values():
            yield from channels_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from channels_in(item)


class WireOracle:
    """The client's registry, rebuilt message by message. `problems` holds one line per guid a message names that the client does not hold."""

    def __init__(self, known: Iterable[str] = ("",)) -> None:
        #: guid -> parent guid, for every object the client holds
        self._alive: Dict[str, Optional[str]] = {guid: None for guid in known}
        #: guid -> how it was dropped ("disposed at message #n" or "dropped with its ancestor G, disposed at message #n")
        self._gone: Dict[str, str] = {}
        self._index = 0
        self.problems: List[str] = []

    def _complain(self, message: Dict, named: str, role: str) -> None:
        if named in self._gone:
            state = "which the client dropped (%s)" % self._gone[named]
        else:
            state = "which the client never held (never created)"
        self.problems.append(
            "message #%d %s on guid %r names %s %r, %s"
            % (self._index, message.get("method") or "reply", message.get("guid"), role, named, state))

    def _need(self, message: Dict, named: Any, role: str) -> bool:
        if named in self._alive:
            return True
        self._complain(message, str(named), role)
        return False

    def feed(self, message: Dict) -> None:
        """Handle one message as the client does, and record what it names that the client does not hold."""
        method = message.get("method")
        params = message.get("params") or {}
        if method is None and "id" in message:
            for named in channels_in(message.get("result")):
                self._need(message, named, "the channel")
        elif method == "__create__":
            self._need(message, message.get("guid"), "the parent")
            new = params.get("guid")
            if new in self._alive or new in self._gone:
                self.problems.append(
                    "message #%d __create__ on guid %r creates %r again, which the client %s"
                    % (self._index, message.get("guid"), new,
                       "holds" if new in self._alive else "dropped (%s)" % self._gone[new]))
            for named in channels_in(params.get("initializer")):
                self._need(message, named, "the channel in the initializer")
            self._alive[new] = message.get("guid")
            self._gone.pop(new, None)
        elif method == "__adopt__":
            self._need(message, message.get("guid"), "the new parent")
            child = params.get("guid")
            if self._need(message, child, "the child"):
                self._alive[child] = message.get("guid")
        elif method == "__dispose__":
            guid = message.get("guid")
            if self._need(message, guid, "the guid disposed"):
                self._drop(guid)
        else:
            self._need(message, message.get("guid"), "the guid of the event")
            for named in channels_in(params):
                self._need(message, named, "the channel in the params")
        self._index += 1

    def _drop(self, guid: str) -> None:
        dropped = {guid}
        changed = True
        while changed:
            changed = False
            for child, parent in self._alive.items():
                if child not in dropped and parent in dropped:
                    dropped.add(child)
                    changed = True
        for item in dropped:
            self._gone[item] = (
                "disposed at message #%d" % self._index if item == guid
                else "dropped with its ancestor %r, disposed at message #%d" % (guid, self._index))
            del self._alive[item]


def wire_problems(messages: Iterable[Dict], known: Iterable[str] = ("",)) -> List[str]:
    """The problems of a whole wire: what `WireOracle` records when fed `messages` in order."""
    oracle = WireOracle(known)
    for message in messages:
        oracle.feed(message)
    return oracle.problems
