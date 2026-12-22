"""The set of methods the transport applies in order (`NO_REPLY_METHODS`) is exactly what the clients send with no reply.

The transport keeps a connection's messages in the order of the client only for a message the client sends with `send_no_reply` (`transport.Turns`):
the client does not wait for it, so the next message follows at once and, on a pool of workers, could be applied first (the click reaching the engine
before the subscription of `fileChooser`). The transport knows such a message by its method name, `dispatcher.NO_REPLY_METHODS`, and a client method
that sends one with no reply and is missing from the set is overtaken again, with no test red, the way `updateSubscription` was. So the set is read from
the clients here, never kept by hand in two places:

  * every `<x>.send_no_reply("<method>", ...)` of the fork (`src/invisible_playwright/_pw/_impl`) and of the stock client installed with the dev extra
    (found with `importlib.util.find_spec`, never imported: the fork's guard forbids a static import of it, and nothing here needs it loaded). A first
    argument that is not a string literal cannot be read, and is red;
  * the calls of `_json_pipe.py` (`send`, `close`) are left out because they are the channel a client's local driver uses to talk to a REMOTE server,
    and this server never creates a `JsonPipe` object: a test says so on the code (no subclass of `Dispatcher` has that type), so the day one does, the
    two calls come into the set and this file is red;
  * a method of the set that a client also sends with a reply (`send("<method>", ...)`, `send_return_as_dict("<method>", ...)`) would open a turn for a
    message the client waits for, and hold the ones after it for nothing: red.

Known-bad inputs, each run by a case of this file on client code written to a temporary folder and read by the same `_calls` (so the reading of the code is
proved too): the set without `updateSubscription` ("overtaken"), the set with a method no client sends with no reply ("no client sends it"), a
`send("updateSubscription", ...)` in a client ("would open a turn"); and the right input, which gives no problem.
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib

import pytest

from invisible_playwright._juggler import remote, server  # noqa: F401  (the dispatchers are defined when these are imported)
from invisible_playwright._juggler.dispatcher import NO_REPLY_METHODS, Dispatcher

pytestmark = pytest.mark.unit

ROOT = pathlib.Path(__file__).resolve().parent.parent
FORK_IMPL = ROOT / "src" / "invisible_playwright" / "_pw" / "_impl"
JSON_PIPE = "_json_pipe.py"
WITH_REPLY = ("send", "send_return_as_dict")
#: The kinds of problem `_problems` reports.
NOTHING_READ, UNREADABLE, OVERTAKEN, NOT_SENT, TURN_FOR_A_REPLY = "nothing-read", "unreadable", "overtaken", "not-sent", "turn-for-a-reply"


def _stock_impl():
    spec = importlib.util.find_spec("playwright")
    if spec is None or not spec.submodule_search_locations:
        pytest.fail("the stock Playwright client is not installed: install the wrapper with its dev extra (pip install \".[dev]\"), which pins it", pytrace=False)
    impl = pathlib.Path(list(spec.submodule_search_locations)[0]) / "_impl"
    if not impl.is_dir():
        pytest.fail("the stock Playwright client has no _impl folder at %s" % impl, pytrace=False)
    return impl


def _folder(client):
    return FORK_IMPL if client == "the fork" else _stock_impl()


def _calls(folder, names):
    """Every call `<x>.<name>(...)` with a name in `names` under `folder`: (file name, line, name, the first argument if it is a string literal else None)."""
    found = []
    for path in sorted(folder.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in names:
                first = node.args[0] if node.args else None
                literal = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
                found.append((path.name, node.lineno, node.func.attr, literal))
    return found


def _subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _subclasses(sub)


def _json_pipe_is_served():
    return any(getattr(sub, "TYPE", None) == "JsonPipe" for sub in _subclasses(Dispatcher))


def _problems(client, no_reply_calls, with_reply_calls, ordered, served_pipe):
    """What is wrong between what a client sends and the ordered set: a list of (kind, text). Pure: the calls are what `_calls` read, the set and the answer to
    "does this server serve a JsonPipe" are given, so the same comparison runs on the real clients and on the inputs written for the known-bad cases."""
    found = []
    if not no_reply_calls:
        found.append((NOTHING_READ, "%s: no send_no_reply call was read: the reading of the client's code found nothing" % client))
    unreadable = [(name, line) for name, line, _, literal in no_reply_calls if literal is None]
    if unreadable:
        found.append((UNREADABLE, "%s: a send_no_reply whose first argument is not a string literal cannot be checked against the ordered set: %s" % (client, unreadable)))
    sent = {literal for name, _, _, literal in no_reply_calls if literal is not None and (served_pipe or name != JSON_PIPE)}
    missing, extra = sorted(sent - ordered), sorted(ordered - sent)
    if missing:
        found.append((OVERTAKEN, "%s sends with no reply %s, which is not in the ordered set: the transport would let it be overtaken" % (client, missing)))
    if extra:
        found.append((NOT_SENT, "the ordered set has %s, which %s does not send with no reply: no client sends it with no reply" % (extra, client)))
    with_reply = [(name, line, call, literal) for name, line, call, literal in with_reply_calls if literal in ordered]
    if with_reply:
        found.append((TURN_FOR_A_REPLY, "%s sends a method of the ordered set with a reply, and the transport would open a turn for a message the client waits for: %s" % (client, with_reply)))
    return found


def _kinds(found):
    return sorted(kind for kind, _ in found)


def _of_the_real_client(client):
    folder = _folder(client)
    return _problems(client, _calls(folder, ("send_no_reply",)), _calls(folder, WITH_REPLY), NO_REPLY_METHODS, _json_pipe_is_served())


def test_this_server_serves_no_json_pipe_so_the_calls_of_its_channel_are_left_out_of_the_set():
    served = sorted(sub.__name__ for sub in _subclasses(Dispatcher) if getattr(sub, "TYPE", None) == "JsonPipe")
    assert not served, (
        "a dispatcher serves the type JsonPipe (%s): the `send` and `close` of %s are then messages a client sends with no reply to this server, "
        "and they belong in NO_REPLY_METHODS" % (served, JSON_PIPE))


@pytest.mark.parametrize("client", ["the fork", "the stock client"])
def test_a_method_a_client_sends_with_no_reply_is_in_the_ordered_set_and_no_other_is(client):
    found = [problem for problem in _of_the_real_client(client) if problem[0] != TURN_FOR_A_REPLY]
    assert not found, "; ".join(text for _, text in found)


@pytest.mark.parametrize("client", ["the fork", "the stock client"])
def test_a_method_of_the_ordered_set_is_never_sent_with_a_reply(client):
    found = [problem for problem in _of_the_real_client(client) if problem[0] == TURN_FOR_A_REPLY]
    assert not found, "; ".join(text for _, text in found)


# ── the comparison itself, on inputs written for it: each known-bad one gives its problem, the right one gives none ──────────────────────────
FIVE = frozenset({"updateSubscription", "__waitInfo__", "unregisterLocatorHandler", "setTestIdAttributeName", "addStackToTracingNoReply"})


def _a_client(folder, no_reply=FIVE, with_reply=()):
    """A client's code written as files, read by the same `_calls` as the real ones: the sources of the five calls, one of the pipe's two, and the calls with a reply."""
    lines = ["def sends(channel):"]
    lines += ["    channel.send_no_reply(%r, None, {})" % method for method in sorted(no_reply)]
    lines += ["    channel.send(%r, None, {})" % method for method in with_reply]
    lines += ["    return None"]
    (folder / "_client.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / JSON_PIPE).write_text('def pipe(channel):\n    channel.send_no_reply("close", None, {})\n    channel.send_no_reply("send", None, {})\n', encoding="utf-8")
    return folder


def _compared(folder, ordered):
    return _problems("a client", _calls(folder, ("send_no_reply",)), _calls(folder, WITH_REPLY), ordered, served_pipe=False)


@pytest.mark.parametrize("ordered, no_reply, with_reply, kind, said", [
    (FIVE - {"updateSubscription"}, FIVE, (), OVERTAKEN, "overtaken"),
    (FIVE | {"nobodySendsThis"}, FIVE, (), NOT_SENT, "no client sends it"),
    (FIVE, FIVE, ("updateSubscription",), TURN_FOR_A_REPLY, "would open a turn"),
], ids=["a-method-missing-from-the-set", "a-method-no-client-sends", "a-method-of-the-set-sent-with-a-reply"])
def test_the_comparison_names_each_known_bad_input(tmp_path, ordered, no_reply, with_reply, kind, said):
    found = _compared(_a_client(tmp_path, no_reply, with_reply), ordered)
    assert _kinds(found) == [kind], "the problems found were %r, wanted only %r" % (found, kind)
    assert said in found[0][1], found


def test_the_comparison_finds_nothing_in_a_client_that_sends_exactly_the_set(tmp_path):
    """The right input: the five methods with no reply, the pipe's two calls (left out because this server serves no JsonPipe) and no ordered method with a reply."""
    found = _compared(_a_client(tmp_path, FIVE, ("goto", "click")), FIVE)
    assert found == [], found
