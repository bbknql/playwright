"""A test that holds a connection to a service of the dual-stack lab and closes it waits until the service has ended it, so the record of that end is never read by the test that runs next.

The echo ends a connection that its client closed before the request with an error, and writes ``{"service": "echo", "error": ...}`` (no host, no path) when it does, in its own thread, after the client has closed.
``test_every_host_the_core_asks_is_answered_with_the_address_of_the_asker`` reads the records of the echo after the ones that were there when it began: a test that returned with its connection still ended by the service
put that record in its window (``KeyError: 'host'`` on a runner). Each case here sets the record free at a moment of its own, by an event, never by a time.
"""
from __future__ import annotations

import builtins
import ssl
import threading
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import pytest

import _dualstack_services as services
import test_dualstack_services as served
from test_dualstack_services import DEAD_MAN, LOOP6, Running, _need_ipv6_loopback

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def running(tmp_path_factory: pytest.TempPathFactory):
    """The services of the unit tests, loopback only, of this module alone."""
    _need_ipv6_loopback()
    group = services.Services(services.loopback_plan(), tmp_path_factory.mktemp("services"), namespace="unit")
    ports = group.start()
    try:
        yield Running(group, ports, group.ca_bundle)
    finally:
        leftovers = group.stop()
        assert leftovers == [], "threads of the services outlived their close: %s" % leftovers

def _is_a_connection_error(name: Any) -> bool:
    """Whether the record names the end of a connection its peer closed: the exceptions of that end are the subclasses of ``ConnectionError`` (``ConnectionResetError`` when the read meets the reset of data it had not read,
    ``ConnectionAbortedError`` on Windows, ``BrokenPipeError`` when the service writes to the connection, the tickets of TLS 1.3, after the client has closed it); which of them it is depends on where in the handshake the
    service was when the client closed, which is not what the test holds."""
    kind = getattr(builtins, name, None) if isinstance(name, str) else None
    return isinstance(kind, type) and issubclass(kind, ConnectionError)


class _LateReset(NamedTuple):
    gate: threading.Event


@pytest.fixture
def late_reset_of_the_held_echo(running, monkeypatch):
    """What a client that closes a connection to the echo before its request leaves is the end of that connection with an error (a reset when it closes with data it had not read, which the tickets of TLS 1.3 are; an abort
    while the server is in the handshake), recorded by the thread of the service as ``{"service": "echo", "error": ...}`` with no host, after the client has closed. Here the record of an error of the echo is written when
    ``gate`` is set (the wait that ends a test sets it through ``_pump``), and a connection closed with no request ends with a reset on every system."""
    served._wait_until_ended(lambda: served._live_ends(running.services), "a connection of an earlier test")
    gate = threading.Event()
    real_read_head = services._read_head
    real_record = running.services._record

    def read_head(tls: ssl.SSLSocket) -> Optional[bytes]:
        head = real_read_head(tls)
        if head is None:
            raise ConnectionResetError("the client closed with data it had not read")
        return head

    def record(entry: Dict[str, Any]) -> None:
        if entry.get("service") == "echo" and "error" in entry and not gate.wait(DEAD_MAN):      # a bound for a test that never sets the gate, not a pace
            entry = dict(entry, error="the gate of the test never opened")
        real_record(entry)

    real_pump = served._pump

    def release() -> None:
        gate.set()
        real_pump()

    monkeypatch.setattr(services, "_read_head", read_head)
    monkeypatch.setattr(running.services, "_record", record)
    monkeypatch.setattr(served, "_pump", release)
    try:
        yield _LateReset(gate)
    finally:
        gate.set()
        served._wait_until_ended(lambda: served._live_ends(running.services), "the connection the test held")


def test_a_connection_a_test_holds_to_the_echo_has_ended_with_its_record_when_the_test_returns(running, late_reset_of_the_held_echo):
    """The echo writes a record when a connection ends with an error, and it writes it when the connection ends, which is after the client closed: a test that holds a connection and closes it must wait for that end, or
    the record falls in the window of the test that runs next."""
    start = len(running.records())
    served.test_a_connection_the_echo_accepts_has_tcp_nodelay_on_the_socket_that_serves_it(running, LOOP6)
    ended = [(r["service"], r.get("error"), "host" in r) for r in served.new_records(running, start) if r["service"] == "echo"]
    assert [(service, _is_a_connection_error(error), has_host) for service, error, has_host in ended] == [("echo", True, False)], \
        "the test that held a connection to the echo returned before the echo ended it: its record of the end (an error and no host) is not written yet and will be in the window of the next test: %s" % ended


def test_the_test_that_reads_the_echo_records_is_not_met_by_the_end_of_the_connection_the_one_before_held(running, late_reset_of_the_held_echo, monkeypatch):
    """The flow of the red seen on the runners, in order: a test holds a connection to the echo and closes it, the test of the echoes begins and asks, and the end of the held connection is recorded after its ``before``."""
    ask = served._echo_ask
    begun: List[bool] = []

    def asked_when_the_next_test_begins(*args: Any) -> Tuple[str, str]:
        if not begun:
            begun.append(True)
            late_reset_of_the_held_echo.gate.set()      # the service finishes with the held connection now, as it does at a time no test chooses
            served._wait_until_ended(lambda: served._live_ends(running.services), "the connection the test held")
        return ask(*args)

    monkeypatch.setattr(served, "_echo_ask", asked_when_the_next_test_begins)
    served.test_a_connection_the_echo_accepts_has_tcp_nodelay_on_the_socket_that_serves_it(running, LOOP6)
    try:
        served.test_every_host_the_core_asks_is_answered_with_the_address_of_the_asker(running)
    except KeyError as missing:
        pytest.fail("the test of the echoes found a record of the echo with no %s in its window: the end of a connection an earlier test held" % missing)


def test_an_error_record_of_the_echo_in_the_window_of_the_test_of_the_echoes_is_named_not_read_as_a_request(running, monkeypatch):
    ask = served._echo_ask
    injected: List[bool] = []

    def asked_after_an_error_was_written(*args: Any) -> Tuple[str, str]:
        if not injected:
            injected.append(True)
            running.services._record({"service": "echo", "error": "ConnectionResetError"})
        return ask(*args)

    monkeypatch.setattr(served, "_echo_ask", asked_after_an_error_was_written)
    raised: Optional[Exception] = None
    try:
        served.test_every_host_the_core_asks_is_answered_with_the_address_of_the_asker(running)
    except Exception as failure:  # noqa: BLE001 - the kind of the failure is what is asserted
        raised = failure
    assert isinstance(raised, AssertionError) and "ConnectionResetError" in str(raised), \
        "an error record of the echo in the window of the test must fail it with a message that names the error, not with a %r" % raised


def test_the_end_of_a_connection_is_any_error_of_a_connection_its_peer_closed_and_nothing_else():
    """The record of the end of a held connection names a ``ConnectionError`` (reset, abort or broken pipe, by where the service was when the client closed), not any error: a ``KeyError`` or the name the gate gives to a test
    that never opened it is not the end of a connection."""
    assert [_is_a_connection_error(name) for name in ("ConnectionResetError", "ConnectionAbortedError", "BrokenPipeError")] == [True, True, True]
    assert [_is_a_connection_error(name) for name in ("KeyError", "the gate of the test never opened", "ssl.SSLError", "", None)] == [False] * 5
