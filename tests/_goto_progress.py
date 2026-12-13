"""`goto(wait_until="networkidle")` with a total limit, counted here and not by the client.

The goto of the client is the thing under test, with `waitUntil="networkidle"` and its own limit off (``timeout=0``). This module counts the limit: the verdict is red when the goto has not ended ``limit`` seconds
after it began (``TOTAL_S``, 30 by default). The limit is a total: it counts the whole navigation, whatever the page does in that time.

The failure is an `AssertionError` that names the URL and the seconds. Any other error of the goto (a navigation that fails, a closed page) propagates unchanged.

* :func:`goto_until_idle` is the coroutine over the *impl* object of the stock client (``page._impl_obj``: the same class under the sync and under the async API);
* :func:`goto_networkidle` runs it for a sync client, :func:`agoto_networkidle` for an async one.

The limit, the clock and the sleep are parameters, so a unit test runs a navigation of minutes on a clock of its own, with no sleep.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Callable

#: The seconds after which a goto that has not ended is red.
TOTAL_S = 30.0


async def goto_until_idle(page: Any, url: str, *, limit: float = TOTAL_S, clock: Callable[[], float] = time.monotonic,
                          sleep: Callable[[float], Any] = asyncio.sleep, wait_until: str = "networkidle", **goto_args: Any) -> None:
    """``page.goto(url, wait_until=...)`` with its own limit off, red when it has not ended ``limit`` seconds after it began.

    ``page`` is the impl object of a stock client page (``page._impl_obj``). ``clock`` and ``sleep`` are the parameters of the tests of this function; ``goto_args`` go to the goto (``referer``). The response is not returned."""
    began = clock()
    goto = asyncio.ensure_future(page.goto(url, waitUntil=wait_until, timeout=0, **goto_args))
    timer = asyncio.ensure_future(sleep(limit))
    try:
        await asyncio.wait({goto, timer}, return_when=asyncio.FIRST_COMPLETED)
        if goto.done():
            goto.result()               # a goto's own error propagates unchanged
            return
        message = "networkidle did not come on %s in %.1f s (the limit is %.1f s)." % (url, clock() - began, limit)
        goto.cancel()
        await asyncio.wait({goto}, timeout=limit)
        if goto.done() and not goto.cancelled():
            goto.exception()            # read, so that it is never reported as lost
        raise AssertionError(message)
    finally:
        timer.cancel()
        if not goto.done():
            goto.cancel()


def goto_networkidle(page: Any, url: str, **kwargs: Any) -> None:
    """The `goto(url, wait_until="networkidle")` of a sync client page, red when it takes more than the limit."""
    page._sync(goto_until_idle(page._impl_obj, url, **kwargs))


async def agoto_networkidle(page: Any, url: str, **kwargs: Any) -> None:
    """The same for an async client page."""
    await goto_until_idle(page._impl_obj, url, **kwargs)
