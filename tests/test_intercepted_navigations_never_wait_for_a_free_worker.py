"""A navigation that waits for its page's route holds no transport worker, so the command that answers the route is never queued behind it.

Issue #592: `page.goto` with a route on its context deadlocked once as many pages as the transport has workers
(`InProcessTransport.WORKERS`, 4) were navigating. The engine holds every request of an intercepted page; the client answers
each with a `Route.continue` COMMAND; the commands queue behind the navigations, and the navigations wait for the commands.
The same shape holds for the served browser (`RemoteEndpoint.WORKERS`, 8, shared by every client).

Here: a real server, a real transport with its default pool, twice as many pages as workers, each with a bare route. The fake
`lifecycle.goto` of a page signals that it was entered and waits for that page's route to be continued, which is what the engine
does. Red when a command that waits holds the worker that took it; green when every navigation is answered from the thread of its own
and the workers stay free for the route commands.

No browser, no network, no sleep: every wait is an Event whose expiry raises.
"""
from __future__ import annotations

import asyncio

import pytest

from _held_navigations import HeldNavigation
from invisible_playwright._juggler.server import JugglerServer
from invisible_playwright._juggler.transport import InProcessTransport

pytestmark = pytest.mark.unit

#: How long a navigation waits for its route before it fails: the bound of the wait, longer than the test's own, never a condition of it.
ROUTE_WAIT_S = 20.0
#: How long the test waits for all the replies of the navigations: past it, the failure message says what it saw.
REPLIES_WAIT_S = 5.0


async def _scenario(page_count):
    loop = asyncio.get_running_loop()
    server = JugglerServer()
    transport = InProcessTransport(loop, server)
    replies, got = {}, {}
    entered = []
    pages = [HeldNavigation(server, n, entered, ROUTE_WAIT_S) for n in range(page_count)]

    def on_message(message):
        msg_id = message.get("id")
        if msg_id is not None:
            replies[msg_id] = message
            if msg_id in got:
                got[msg_id].set()
    transport.on_message = on_message
    await transport.connect()
    goto_ids = [1000 + p.number for p in pages]
    for msg_id in goto_ids:
        got[msg_id] = asyncio.Event()
    summary = None
    try:
        for p in pages:
            transport.send({"id": 1000 + p.number, "guid": p.frame.guid, "method": "goto",
                            "params": {"url": "http://localhost/%d" % p.number}})
        for p in pages:
            transport.send({"id": 2000 + p.number, "guid": p.route.guid, "method": "continue", "params": {}})
        try:
            await asyncio.wait_for(asyncio.gather(*[got[i].wait() for i in goto_ids]), REPLIES_WAIT_S)
        except asyncio.TimeoutError:
            summary = "%d/%d gotos entered, %d messages still queued (transport._queue.qsize())" % (
                len(set(entered)), len(pages), transport._queue.qsize())
    finally:
        for p in pages:
            p.released.set()
        transport.request_stop()
        await asyncio.wait_for(transport.wait_until_stopped(), 30)
    return summary, replies, goto_ids


@pytest.mark.timeout(120)
def test_twice_as_many_intercepted_navigations_as_workers_are_all_answered():
    pages = 2 * InProcessTransport.WORKERS
    summary, replies, goto_ids = asyncio.run(_scenario(pages))
    assert summary is None, summary
    failed = {i: replies[i]["error"]["error"]["message"] for i in goto_ids if "error" in replies[i]}
    assert not failed, "navigations that failed: %r" % failed
    assert all(replies[i]["result"] == {"response": None} for i in goto_ids), \
        "the replies of the navigations: %r" % [replies[i] for i in goto_ids]
