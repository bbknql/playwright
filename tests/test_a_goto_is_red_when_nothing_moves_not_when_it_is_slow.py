"""The networkidle goto of the routed-page tests is red when the page stops moving, never because the navigation is slow (no browser, no real wait).

``_goto_progress.goto_until_idle`` keeps the client's goto (``waitUntil="networkidle"``, its own total limit off) and fails when, for ``limit`` seconds, no request of the page starts, is answered, ends or fails and the
networkidle has not come. Each test runs it on a fake page (the events a stock client's page emits, and a goto the test scripts) on a clock of its own, so a navigation of minutes takes no time:

* a request that starts and never ends, a response whose body never ends, and a route the client never answers are red, at the limit and no later, and the message names the URL, the method, the type and the state;
* a navigation that takes many times the limit, with every gap between two events below it, is green, and a gap above the limit is red (the limit is the same number as the total the tests had);
* a goto that fails with its own error fails with that error, unchanged;
* the listeners are removed in both outcomes, and a goto that is red is cancelled;
* a loop that was blocked for longer than the limit (a sync route handler that sleeps) is not a page that stopped moving.
"""
from __future__ import annotations

import asyncio
import heapq
from typing import Any, Callable, Dict, List

import pytest

import _goto_progress as progress
from _goto_progress import agoto_networkidle, goto_networkidle, goto_until_idle

pytestmark = pytest.mark.unit

LIMIT = 30.0
SETTLE = 50       # turns of the loop that let every task that can run, run, before the clock moves to the next timer


class Virtual:
    """A clock that moves only when every task waits for a timer: then it jumps to the earliest one. A navigation of minutes runs in an instant."""

    def __init__(self) -> None:
        self.now = 1000.0
        self._timers: List[Any] = []
        self._count = 0

    def clock(self) -> float:
        return self.now

    async def sleep(self, delay: float) -> None:
        future = asyncio.get_running_loop().create_future()
        self._count += 1
        heapq.heappush(self._timers, (self.now + delay, self._count, future))
        await future

    def block(self, seconds: float) -> None:
        """A synchronous handler that sleeps on the loop's own thread: time passes and nothing else runs."""
        self.now += seconds

    def run(self, coroutine: Any) -> Any:
        async def drive() -> Any:
            task = asyncio.ensure_future(coroutine)
            while True:
                for _ in range(SETTLE):
                    await asyncio.sleep(0)
                if task.done():
                    return task.result()
                while self._timers and self._timers[0][2].done():
                    heapq.heappop(self._timers)
                assert self._timers, "nothing waits on a timer and the task is not done: the fake page is stuck, not the page"
                due, _, future = heapq.heappop(self._timers)
                self.now = max(self.now, due)
                future.set_result(None)

        return asyncio.run(drive())


class FakeRequest:
    def __init__(self, url: str, method: str = "GET", kind: str = "document") -> None:
        self.url = url
        self.method = method
        self.resource_type = kind


class FakeResponse:
    def __init__(self, request: FakeRequest) -> None:
        self.request = request


class FakePage:
    """The impl page of a stock client as the helper uses it: ``on``, ``remove_listener`` and a goto the test scripts."""

    def __init__(self, script: Callable[["FakePage", Virtual], Any], virtual: Virtual) -> None:
        self.listeners: Dict[str, List[Callable[[Any], None]]] = {}
        self.script = script
        self.virtual = virtual
        self.goto_calls: List[Dict[str, Any]] = []
        self.cancelled = False

    def on(self, event: str, handler: Callable[[Any], None]) -> None:
        self.listeners.setdefault(event, []).append(handler)

    def remove_listener(self, event: str, handler: Callable[[Any], None]) -> None:
        self.listeners[event].remove(handler)

    def emit(self, event: str, value: Any) -> None:
        for handler in list(self.listeners.get(event, [])):
            handler(value)

    def left(self) -> int:
        return sum(len(handlers) for handlers in self.listeners.values())

    async def goto(self, url: str, timeout: Any = None, waitUntil: Any = None, referer: Any = None) -> str:
        self.goto_calls.append({"url": url, "timeout": timeout, "waitUntil": waitUntil, "referer": referer})
        try:
            return await self.script(self, self.virtual)
        except asyncio.CancelledError:
            self.cancelled = True
            raise


def go(script: Callable[[FakePage, Virtual], Any], **kwargs: Any):
    virtual = Virtual()
    page = FakePage(script, virtual)
    try:
        virtual.run(goto_until_idle(page, "http://site.test/?kind=many", limit=LIMIT, clock=virtual.clock, sleep=virtual.sleep, **kwargs))
        outcome = None
    except BaseException as error:        # the test judges what came out, red or not
        outcome = error
    return page, virtual, outcome


async def forever() -> None:
    await asyncio.get_running_loop().create_future()


# ---------------------------------------------------------------------------------------------------------------------
#  Red: nothing moves
# ---------------------------------------------------------------------------------------------------------------------
def test_a_request_that_starts_and_never_ends_is_red_at_the_limit_and_names_its_url():
    async def script(page, virtual):
        page.emit("request", FakeRequest("http://site.test/?kind=many"))
        await forever()

    page, virtual, outcome = go(script)
    assert isinstance(outcome, AssertionError), outcome
    text = str(outcome)
    assert "http://site.test/?kind=many" in text and "GET" in text and "document" in text and progress.REQUESTED in text, text
    assert "nothing moved for 30.0 s" in text and "(1)" in text, text
    assert virtual.now == pytest.approx(1000.0 + LIMIT), "red at the limit after the last event, and not later"


def test_a_response_whose_body_never_ends_is_red_and_says_it_was_answered():
    async def script(page, virtual):
        stuck = FakeRequest("http://site.test/big.js", "GET", "script")
        page.emit("request", stuck)
        await virtual.sleep(2.0)
        page.emit("response", FakeResponse(stuck))
        await forever()

    page, virtual, outcome = go(script)
    assert isinstance(outcome, AssertionError), outcome
    assert "GET script http://site.test/big.js: %s" % progress.ANSWERED in str(outcome), outcome
    assert virtual.now == pytest.approx(1000.0 + 2.0 + LIMIT), "the response is a move: the window began at the response"


def test_a_route_the_client_never_answers_is_red_and_names_that_request_only():
    async def script(page, virtual):
        for n in range(3):
            done = FakeRequest("http://site.test/ok%d.js" % n, "GET", "script")
            page.emit("request", done)
            await virtual.sleep(1.0)
            page.emit("response", FakeResponse(done))
            page.emit("requestfinished", done)
        failed = FakeRequest("http://site.test/photo.jpg", "GET", "image")
        page.emit("request", failed)
        page.emit("requestfailed", failed)
        held = FakeRequest("http://site.test/held-by-the-route", "POST", "fetch")
        page.emit("request", held)
        await forever()

    page, virtual, outcome = go(script)
    assert isinstance(outcome, AssertionError), outcome
    text = str(outcome)
    assert "POST fetch http://site.test/held-by-the-route: %s" % progress.REQUESTED in text, text
    assert "ok0.js" not in text and "photo.jpg" not in text, "a request that ended or failed is not in flight: %s" % text
    assert "(1)" in text, text
    assert virtual.now == pytest.approx(1000.0 + 3.0 + LIMIT), "the window is counted from the last event, the held request"


def test_a_page_with_nothing_in_flight_that_never_reaches_idle_is_red_and_says_so():
    async def script(page, virtual):
        await forever()

    page, virtual, outcome = go(script)
    assert isinstance(outcome, AssertionError), outcome
    assert "No request is in flight" in str(outcome), outcome


def test_a_gap_just_under_the_limit_is_green_and_one_just_over_is_red():
    def scripted(gap):
        async def script(page, virtual):
            for n in range(3):
                request = FakeRequest("http://site.test/r%d" % n, "GET", "fetch")
                page.emit("request", request)
                page.emit("requestfinished", request)
                await virtual.sleep(gap)
            return "idle"
        return script

    assert go(scripted(LIMIT - 0.5))[2] is None
    over = go(scripted(LIMIT + 0.5))[2]
    assert isinstance(over, AssertionError) and "nothing moved for 30.0 s" in str(over), over


def test_the_limit_of_no_progress_is_the_number_the_tests_had_as_a_total():
    assert progress.NO_PROGRESS_S == 30.0, "the failure is bound to 30 s without a move, the same number as before, never larger"


# ---------------------------------------------------------------------------------------------------------------------
#  Green: slow but moving
# ---------------------------------------------------------------------------------------------------------------------
def test_a_navigation_that_takes_many_times_the_limit_but_keeps_moving_is_green():
    async def script(page, virtual):
        for n in range(12):                        # 12 requests, each 20 s after the last: 240 s in all, 8 times the limit
            request = FakeRequest("http://site.test/slow%d" % n, "GET", "fetch")
            page.emit("request", request)
            await virtual.sleep(10.0)
            page.emit("response", FakeResponse(request))      # a response is a move, so the body may take 10 s more
            await virtual.sleep(10.0)
            page.emit("requestfinished", request)
        return "idle"

    page, virtual, outcome = go(script)
    assert outcome is None, outcome
    assert virtual.now - 1000.0 > 5 * LIMIT, "the navigation really took many times the limit"
    assert page.left() == 0


def test_a_loop_blocked_for_longer_than_the_limit_is_not_a_page_that_stopped_moving():
    """A sync route handler sleeps on the loop's thread: no event can be heard while it does. The window starts again at the wake."""
    async def script(page, virtual):
        request = FakeRequest("http://site.test/slow-route", "GET", "fetch")
        page.emit("request", request)
        await virtual.sleep(1.0)
        virtual.block(4 * LIMIT)                  # the handler: 120 s with the loop's thread in it
        await virtual.sleep(0.0)                  # the events that waited for the loop are heard after the helper's timer fired
        page.emit("response", FakeResponse(request))
        page.emit("requestfinished", request)
        await virtual.sleep(1.0)
        return "idle"

    page, virtual, outcome = go(script)
    assert outcome is None, outcome


def test_a_block_does_not_hide_a_page_that_is_stuck_after_it():
    async def script(page, virtual):
        page.emit("request", FakeRequest("http://site.test/a", "GET", "fetch"))
        virtual.block(4 * LIMIT)
        await forever()

    page, virtual, outcome = go(script)
    assert isinstance(outcome, AssertionError) and "http://site.test/a" in str(outcome), outcome
    assert 1000.0 + 4 * LIMIT + LIMIT <= virtual.now <= 1000.0 + 4 * LIMIT + 2 * LIMIT, "red at most one window after the first wake that follows the block"


# ---------------------------------------------------------------------------------------------------------------------
#  What the helper does with the goto and with its listeners
# ---------------------------------------------------------------------------------------------------------------------
def test_the_goto_is_the_networkidle_goto_with_its_own_total_limit_off():
    async def script(page, virtual):
        return "idle"

    page, virtual, outcome = go(script, referer="http://ref.test/")
    assert outcome is None, outcome
    assert page.goto_calls == [{"url": "http://site.test/?kind=many", "timeout": 0, "waitUntil": "networkidle", "referer": "http://ref.test/"}], page.goto_calls


def test_a_goto_that_fails_with_its_own_error_fails_with_that_error():
    own = RuntimeError("net::ERR_CONNECTION_REFUSED at http://site.test/")

    async def script(page, virtual):
        page.emit("request", FakeRequest("http://site.test/"))
        await virtual.sleep(3.0)
        raise own

    page, virtual, outcome = go(script)
    assert outcome is own, "the error of the goto is not turned into a verdict of no progress: %r" % (outcome,)
    assert page.left() == 0


@pytest.mark.parametrize("red", [False, True])
def test_the_listeners_are_removed_when_the_goto_ends_and_when_it_is_red(red):
    async def script(page, virtual):
        page.emit("request", FakeRequest("http://site.test/"))
        if red:
            await forever()
        return "idle"

    page, virtual, outcome = go(script)
    assert isinstance(outcome, AssertionError) == red, outcome
    assert page.left() == 0, "listeners left on the page: %r" % {k: len(v) for k, v in page.listeners.items() if v}
    assert set(page.listeners) == {"request", "response", "requestfinished", "requestfailed"}, "the helper listens to the four events of a request and no other"


def test_a_goto_that_is_red_is_cancelled_so_that_it_does_not_run_on_with_no_limit():
    async def script(page, virtual):
        await forever()

    virtual = Virtual()
    page = FakePage(script, virtual)

    async def caller() -> bool:
        with pytest.raises(AssertionError):
            await goto_until_idle(page, "http://site.test/", limit=LIMIT, clock=virtual.clock, sleep=virtual.sleep)
        return page.cancelled          # read before the loop is closed, which would cancel what is left

    assert virtual.run(caller()), "the goto has its own limit off (timeout=0): it must be cancelled when the verdict is red"


def test_listeners_are_removed_and_the_goto_cancelled_when_the_caller_is_cancelled_too():
    async def script(page, virtual):
        await forever()

    virtual = Virtual()
    page = FakePage(script, virtual)

    async def caller() -> None:
        task = asyncio.ensure_future(goto_until_idle(page, "http://site.test/", limit=LIMIT, clock=virtual.clock, sleep=virtual.sleep))
        for _ in range(SETTLE):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        for _ in range(SETTLE):
            await asyncio.sleep(0)
        assert page.left() == 0 and page.cancelled

    asyncio.run(caller())


# ---------------------------------------------------------------------------------------------------------------------
#  The two entry points the e2e tests call
# ---------------------------------------------------------------------------------------------------------------------
class ClientPage:
    """What the sync and the async stock client pages have in common for the helper: the impl object, and the loop-runner of the sync one."""

    def __init__(self, impl: FakePage) -> None:
        self._impl_obj = impl

    def _sync(self, coroutine: Any) -> Any:
        return asyncio.run(coroutine)


def test_the_sync_entry_point_runs_the_helper_over_the_impl_object_of_the_page():
    async def script(page, virtual):
        return "idle"

    impl = FakePage(script, Virtual())
    assert goto_networkidle(ClientPage(impl), "http://site.test/a") is None
    assert impl.goto_calls[0]["url"] == "http://site.test/a" and impl.goto_calls[0]["timeout"] == 0 and impl.goto_calls[0]["waitUntil"] == "networkidle"
    assert impl.left() == 0


def test_the_async_entry_point_runs_the_helper_over_the_impl_object_of_the_page():
    async def script(page, virtual):
        page.emit("request", FakeRequest("http://site.test/b"))
        return "idle"

    impl = FakePage(script, Virtual())
    asyncio.run(agoto_networkidle(ClientPage(impl), "http://site.test/b"))
    assert impl.goto_calls[0]["url"] == "http://site.test/b" and impl.left() == 0
