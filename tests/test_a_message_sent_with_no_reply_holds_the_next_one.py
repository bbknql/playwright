"""A message the client sends with no reply is applied, up to its handler's return, before the next message of the same connection starts.

`updateSubscription` (which arms the engine for `fileChooser`) is sent with `send_no_reply`: the client does not wait for it and the next message
(the `click`) follows at once. Both transports ran the messages of a connection on a pool of workers, so a worker could take the click before
the subscription had been applied, and the click reached the engine first, before the interception was armed.

NO BROWSER HERE: a scripted server behind each real transport.

  in process   `InProcessTransport` (the user's own client: `send` is called on the loop and enqueues);
  served       a real `RemoteEndpoint` on a WebSocket with a dispatcher of its own (the stock client, `connect`).

The handler of `updateSubscription` is held until the click has ENTERED a handler (old code: both run at once, the click first) or until the turn of
the subscription HOLDS the click (new code: `Turns.wait`, put in the way of the test when the class exists). Nothing is slept on: each wait is
bound by `GUARD_S`, which only keeps a hang from lasting, and a bound that runs out is a red that says BLOCKED, never the verdict on the order.

Known-bad input: the transports before `Turns`, where the click enters its handler while the subscription's has not returned; and the
dispatcher that answers later a message sent with no reply, whose turn the worker closes while the handler still runs on another thread.
"""
from __future__ import annotations

import asyncio
import json
import threading

import pytest

import websockets  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

from websockets.asyncio.client import connect  # noqa: E402

from invisible_playwright._juggler import remote, transport  # noqa: E402
from invisible_playwright._juggler.dispatcher import NO_REPLY_METHODS, Dispatcher, Server  # noqa: E402
from invisible_playwright._juggler.server import LocalUtilsDispatcher  # noqa: E402
from invisible_playwright._juggler.transport import InProcessTransport  # noqa: E402

pytestmark = pytest.mark.unit

#: Only a guard against a hang (a healthy run needs milliseconds).
GUARD_S = 30
SUBSCRIPTION = {"event": "fileChooser", "enabled": True}


class _Log:
    """The entries to and exits from the handlers, in the order they happened (written from several threads)."""

    def __init__(self):
        self._lock = threading.Lock()
        self.entries = []

    def add(self, what):
        with self._lock:
            self.entries.append(what)

    def snapshot(self):
        with self._lock:
            return list(self.entries)


def _handle(log, held, method):
    """What every scripted handler does: say it entered, do its part, say it left."""
    log.add("enter " + method)
    try:
        if method == "updateSubscription":
            if not held.wait(GUARD_S):
                log.add("BLOCKED")
        elif method == "click":
            held.set()
    finally:
        log.add("exit " + method)


def _hold_when_the_turn_holds_the_click(monkeypatch, held):
    """The new code has a turn that holds the click: that hold is what lets the subscription go on. The old code has no `Turns`."""
    turns = getattr(transport, "Turns", None)
    if turns is None:
        return
    original = turns.wait

    def wait(self, ticket, message):
        if message.get("method") == "click":
            held.set()
        return original(self, ticket, message)
    monkeypatch.setattr(turns, "wait", wait)


def _the_click_entered_after_the_subscription_left(entries):
    assert "BLOCKED" not in entries, "BLOCKED: the subscription waited %d s for the click to enter or to be held: %r" % (GUARD_S, entries)
    for want in ("enter updateSubscription", "exit updateSubscription", "enter click", "exit click"):
        assert want in entries, "%r never happened: %r" % (want, entries)
    assert entries.index("exit updateSubscription") < entries.index("enter click"), (
        "the click entered its handler before the subscription's had returned: %r" % (entries,))


# ── in process ──────────────────────────────────────────────────────────────────────────────────────────────────────
class _Scripted(Server):
    def __init__(self, log, held):
        super().__init__()
        self.log, self.held = log, held

    def handle(self, message):
        _handle(self.log, self.held, message["method"])
        return {"echo": message["id"]}


def test_in_process_the_click_after_a_subscription_enters_its_handler_only_when_the_subscription_has_returned(monkeypatch):
    log, held = _Log(), threading.Event()
    _hold_when_the_turn_holds_the_click(monkeypatch, held)

    async def scenario():
        transport_ = InProcessTransport(asyncio.get_running_loop(), _Scripted(log, held))
        replies: "asyncio.Queue" = asyncio.Queue()
        transport_.on_message = replies.put_nowait
        await transport_.connect()
        try:
            transport_.send({"id": 1, "guid": "g", "method": "updateSubscription", "params": dict(SUBSCRIPTION)})
            transport_.send({"id": 2, "guid": "g", "method": "click", "params": {"selector": "input"}})
            return [await asyncio.wait_for(replies.get(), GUARD_S + 10) for _ in range(2)]
        finally:
            held.set()
            transport_.request_stop()
            await asyncio.wait_for(transport_.wait_until_stopped(), GUARD_S)

    replies = asyncio.run(scenario())
    assert sorted(r["id"] for r in replies) == [1, 2], replies
    _the_click_entered_after_the_subscription_left(log.snapshot())


def test_in_process_a_message_that_waits_for_its_reply_holds_nothing_back():
    """The turn is only for a message with no reply: a `goto` that is still waiting does not hold the `title` after it (it would make a long
    wait of one page stop the others)."""
    log, released = _Log(), threading.Event()

    class _Slow(Server):
        def handle(self, message):
            method = message["method"]
            log.add("enter " + method)
            try:
                if method == "goto":
                    if not released.wait(GUARD_S):
                        log.add("BLOCKED")
                else:
                    released.set()
                return {"echo": message["id"]}
            finally:
                log.add("exit " + method)

    async def scenario():
        transport_ = InProcessTransport(asyncio.get_running_loop(), _Slow())
        replies: "asyncio.Queue" = asyncio.Queue()
        transport_.on_message = replies.put_nowait
        await transport_.connect()
        try:
            transport_.send({"id": 1, "guid": "g", "method": "goto", "params": {"url": "about:blank"}})
            transport_.send({"id": 2, "guid": "g", "method": "title", "params": {}})
            return [await asyncio.wait_for(replies.get(), GUARD_S + 10) for _ in range(2)]
        finally:
            released.set()
            transport_.request_stop()
            await asyncio.wait_for(transport_.wait_until_stopped(), GUARD_S)

    replies = asyncio.run(scenario())
    entries = log.snapshot()
    assert sorted(r["id"] for r in replies) == [1, 2], replies
    assert "BLOCKED" not in entries, "BLOCKED: the goto waited %d s for the title to run: %r" % (GUARD_S, entries)
    assert entries.index("enter title") < entries.index("exit goto"), (
        "the title waited for the goto, a message with a reply: %r" % (entries,))


# ── served ──────────────────────────────────────────────────────────────────────────────────────────────────────────
class FakeBrowser(Dispatcher):
    TYPE = "Browser"
    METHODS: dict = {}

    def __init__(self, server, parent):
        super().__init__(server, parent, {"version": "firefox/1", "name": "firefox", "browserName": "firefox"})


class FakePage(Dispatcher):
    TYPE = "Page"
    METHODS = {"updateSubscription": "op_update_subscription", "click": "op_click"}
    log = None
    held = None

    def op_update_subscription(self, params):
        _handle(self.log, self.held, "updateSubscription")

    def op_click(self, params):
        _handle(self.log, self.held, "click")


def test_a_message_with_no_reply_is_answered_on_its_worker_whatever_its_type_declares():
    """The worker closes the turn of a message with no reply when it is done with it (`Turns.done`), so the handler has to run on that worker: on a
    thread of the server's pool (`Dispatcher.answers_later`) it would return after the turn is closed, and the next message could enter its
    handler first. The base class refuses it for every type, also one whose `AT_ONCE` does not name the message, as `FakePage` here.

    Known-bad input: `answers_later` looking at `AT_ONCE` alone. `FakePage` then ran the subscription and the click on two threads, and the
    served test below passed or failed by which of the two was scheduled first."""
    class NamesNothing(Dispatcher):
        TYPE = "NamesNothing"
        METHODS = {method: "op" for method in [*NO_REPLY_METHODS, "click"]}

    for kind in (NamesNothing, FakePage):
        assert kind.AT_ONCE == {}, "%s names something in AT_ONCE: it no longer shows what the base class does" % kind.__name__
        obj = kind.__new__(kind)
        sent_with_no_reply = sorted(NO_REPLY_METHODS & set(kind.METHODS))
        assert sent_with_no_reply, "%s has no message sent with no reply" % kind.__name__
        late = [method for method in sent_with_no_reply if obj.answers_later(method, {})]
        assert late == [], "%s would run these on another thread, after their turn is closed: %s" % (kind.__name__, late)
        assert obj.answers_later("click", {}), "%s.click waits for its reply: it answers later, as before" % kind.__name__


@pytest.fixture
def served():
    server = remote._SharedServer()
    browser_type = remote.SharedBrowserType(server)
    LocalUtilsDispatcher(server)
    browser = FakeBrowser(server, browser_type)
    endpoint = remote.RemoteEndpoint(server, browser_type, browser, context_defaults={})
    endpoint.start()
    try:
        yield endpoint
    finally:
        endpoint.close()


def test_served_the_click_after_a_subscription_enters_its_handler_only_when_the_subscription_has_returned(served, monkeypatch):
    log, held = _Log(), threading.Event()
    _hold_when_the_turn_holds_the_click(monkeypatch, held)
    FakePage.log, FakePage.held = log, held
    page = FakePage(served.server, served.browser)

    async def go():
        async with connect(served.ws_endpoint) as ws:
            for msg_id, method, params in ((1, "updateSubscription", dict(SUBSCRIPTION)), (2, "click", {"selector": "input"})):
                await ws.send(json.dumps({"id": msg_id, "guid": page.guid, "method": method, "params": params, "metadata": {}}))
            answered = {}
            while len(answered) < 2:
                message = json.loads(await ws.recv())
                if "id" in message:
                    answered[message["id"]] = message
            return answered

    try:
        answered = asyncio.run(asyncio.wait_for(go(), GUARD_S + 10))
    finally:
        held.set()
        FakePage.log = FakePage.held = None
    assert all("error" not in reply for reply in answered.values()), answered
    _the_click_entered_after_the_subscription_left(log.snapshot())
