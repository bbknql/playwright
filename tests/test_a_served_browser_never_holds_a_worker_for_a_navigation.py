"""A served browser answers the commands that wait from threads of their own: intercepted navigations of several clients cannot starve the `Route.continue` that releases them.

`RemoteEndpoint.WORKERS` (8) is shared by every client of the served browser. A `Frame.goto` that waited on a worker held it until its
page's route was answered; the answers (`Route.continue`) queued behind the navigations (issue #592). Here: a real WebSocket server, two
clients, twice as many pages as workers, each page a real frame with a real route (`tests/_held_navigations.py`).

No browser, no network, no sleep: every wait is an Event or a socket read whose expiry raises.
"""
from __future__ import annotations

import asyncio
import json

import pytest

import websockets  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

from websockets.asyncio.client import connect  # noqa: E402

from _held_navigations import HeldNavigation  # noqa: E402
from invisible_playwright._juggler import remote  # noqa: E402
from invisible_playwright._juggler.dispatcher import Dispatcher  # noqa: E402
from invisible_playwright._juggler.server import LocalUtilsDispatcher  # noqa: E402

pytestmark = pytest.mark.unit

#: A navigation's wait for its route: longer than the test's own, never a condition of it.
ROUTE_WAIT_S = 30.0
#: How long the test waits for the replies it expects: past it, the failure says what it saw.
REPLIES_WAIT_S = 5.0


class FakeBrowser(Dispatcher):
    TYPE = "Browser"
    METHODS = {"newContext": "op_new_context"}

    def __init__(self, server, parent):
        super().__init__(server, parent, {"version": "firefox/1", "name": "firefox", "browserName": "firefox"})

    def op_new_context(self, params):
        return None


class _Served:
    def __init__(self):
        self.server = remote._SharedServer()
        browser_type = remote.SharedBrowserType(self.server)
        LocalUtilsDispatcher(self.server)
        browser = FakeBrowser(self.server, browser_type)
        self.endpoint = remote.RemoteEndpoint(self.server, browser_type, browser)
        self.entered = []
        self.pages = []

    def pages_for(self, count):
        start = len(self.pages)
        self.pages += [HeldNavigation(self.server, start + n, self.entered, ROUTE_WAIT_S) for n in range(count)]
        return self.pages[start:]


@pytest.fixture
def served():
    s = _Served()
    s.endpoint.start()
    yield s
    for page in s.pages:
        page.released.set()
    s.endpoint.close()


def _send(ws, msg_id, guid, method):
    return ws.send(json.dumps({"id": msg_id, "guid": guid, "method": method,
                              "params": {"url": "http://localhost/"} if method == "goto" else {}, "metadata": {}}))


async def _replies(ws, wanted, replies):
    """Read this client's socket until it has a reply for every id in `wanted`."""
    while not wanted <= set(replies):
        message = json.loads(await ws.recv())
        if "id" in message:
            replies[message["id"]] = message


@pytest.mark.timeout(120)
def test_twice_as_many_intercepted_navigations_as_workers_from_two_clients_are_all_answered(served):
    count = 2 * remote.RemoteEndpoint.WORKERS
    pages = served.pages_for(count)
    halves = [pages[: count // 2], pages[count // 2:]]

    async def scenario():
        summary = None
        replies = [{}, {}]
        async with connect(served.endpoint.ws_endpoint) as one, connect(served.endpoint.ws_endpoint) as two:
            clients = [one, two]
            for ws, own in zip(clients, halves):
                for p in own:
                    await _send(ws, 1000 + p.number, p.frame.guid, "goto")
            for ws, own in zip(clients, halves):
                for p in own:
                    await _send(ws, 2000 + p.number, p.route.guid, "continue")
            wanted = [{1000 + p.number for p in own} for own in halves]
            try:
                await asyncio.wait_for(asyncio.gather(*[_replies(ws, w, r) for ws, w, r in zip(clients, wanted, replies)]), REPLIES_WAIT_S)
            except asyncio.TimeoutError:
                summary = "%d/%d gotos entered, %d messages still queued (endpoint._jobs.qsize())" % (
                    len(set(served.entered)), count, served.endpoint._jobs.qsize())
        return summary, replies

    summary, replies = asyncio.run(scenario())
    assert summary is None, summary
    failed = {i: m["error"]["error"]["message"] for r in replies for i, m in r.items() if "error" in m}
    assert not failed, "commands that failed: %r" % failed
