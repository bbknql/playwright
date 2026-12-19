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

Known-bad input: the set without `updateSubscription` (the transport lets it be overtaken), the set with a method no client sends with no reply, a
`send("updateSubscription", ...)` in a client.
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


def test_this_server_serves_no_json_pipe_so_the_calls_of_its_channel_are_left_out_of_the_set():
    served = sorted(sub.__name__ for sub in _subclasses(Dispatcher) if getattr(sub, "TYPE", None) == "JsonPipe")
    assert not served, (
        "a dispatcher serves the type JsonPipe (%s): the `send` and `close` of %s are then messages a client sends with no reply to this server, "
        "and they belong in NO_REPLY_METHODS" % (served, JSON_PIPE))


@pytest.mark.parametrize("client", ["the fork", "the stock client"])
def test_a_method_a_client_sends_with_no_reply_is_in_the_ordered_set_and_no_other_is(client):
    folder = _folder(client)
    calls = _calls(folder, ("send_no_reply",))
    assert calls, "%s: no send_no_reply call found under %s: the reading of the client's code found nothing" % (client, folder)
    unreadable = [(name, line) for name, line, _, literal in calls if literal is None]
    assert not unreadable, (
        "%s: a send_no_reply whose first argument is not a string literal cannot be checked against NO_REPLY_METHODS: %s" % (client, unreadable))
    served_pipe = _json_pipe_is_served()
    sent = {literal for name, _, _, literal in calls if served_pipe or name != JSON_PIPE}
    missing, extra = sorted(sent - NO_REPLY_METHODS), sorted(NO_REPLY_METHODS - sent)
    assert not missing, "%s sends with no reply %s, which is not in NO_REPLY_METHODS: the transport would let it be overtaken" % (client, missing)
    assert not extra, "NO_REPLY_METHODS has %s, which %s does not send with no reply: no client sends it with no reply" % (extra, client)


@pytest.mark.parametrize("client", ["the fork", "the stock client"])
def test_a_method_of_the_ordered_set_is_never_sent_with_a_reply(client):
    folder = _folder(client)
    with_reply = [(name, line, call, literal) for name, line, call, literal in _calls(folder, WITH_REPLY) if literal in NO_REPLY_METHODS]
    assert not with_reply, (
        "%s sends a method of NO_REPLY_METHODS with a reply, and the transport would open a turn for a message the client waits for: %s" % (client, with_reply))
