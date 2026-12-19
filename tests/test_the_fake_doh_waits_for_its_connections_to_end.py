"""The FakeDoh says when it has no connection in service, so that a test counts the questions of a browser that ended after the last of them was recorded, and never after a time.

``FakeDoh.wait_closed(guard_s)`` is true when every connection the listener accepted has ended its service, and waits for the end of the last one (an event, with a deadline that only ends a blocked run). A connection is counted from its accept,
before the thread that serves it starts, so a wait that begins right after the client's handshake cannot miss it. A deadline that passes gives False and nothing else: no count is read from a run that did not end.

The clients here are plain TLS sockets with no query: the handshake completes only when the server has taken the connection into service, so a held connection is a connection that is counted, with no pause. ``queries_after`` is the slice of the
questions from an index read before a browser starts.
"""
from __future__ import annotations

import socket
import ssl

import pytest

from _doh_servers import DOH_HOST, DOH_PATH, FakeDoh, QTYPE_A, encode_query

pytestmark = pytest.mark.unit

#: A deadline for a wait that must end at an event: it is never reached when the code is right.
GUARD_S = 60


def _connection(doh: FakeDoh) -> ssl.SSLSocket:
    """A TLS connection to the FakeDoh with its handshake done (the server has the connection in service when this returns)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.set_alpn_protocols(["http/1.1"])
    return context.wrap_socket(socket.create_connection(("127.0.0.1", doh.port), timeout=30), server_hostname=DOH_HOST)


def test_a_server_that_served_nothing_has_no_connection_in_service():
    with FakeDoh({}) as doh:
        assert doh.wait_closed(0) is True


def test_an_open_connection_keeps_the_wait_and_the_deadline_gives_false_with_no_count():
    with FakeDoh({}) as doh:
        held = _connection(doh)
        try:
            assert doh.wait_closed(0) is False
            assert doh.wait_closed(0.05) is False
        finally:
            held.close()


def test_the_end_of_the_connection_frees_the_wait():
    with FakeDoh({}) as doh:
        held = _connection(doh)
        held.close()
        assert doh.wait_closed(GUARD_S) is True


def test_the_wait_is_over_only_when_the_last_of_two_connections_ended():
    with FakeDoh({}) as doh:
        first, second = _connection(doh), _connection(doh)
        try:
            first.close()
            assert doh.wait_closed(0.05) is False       # the second is still held: the end of the first does not free the wait
        finally:
            second.close()
        assert doh.wait_closed(GUARD_S) is True


def test_a_connection_that_fails_its_handshake_is_not_left_counted():
    with FakeDoh({}) as doh:
        raw = socket.create_connection(("127.0.0.1", doh.port), timeout=30)
        raw.sendall(b"this is not a TLS hello\r\n\r\n")
        raw.close()
        assert doh.wait_closed(GUARD_S) is True


def _ask(tls: ssl.SSLSocket, name: str) -> None:
    """One A question over HTTP/1.1 POST, read up to the head of the answer (the server records a question before it answers it)."""
    message = encode_query(name, QTYPE_A)
    tls.sendall(("POST %s HTTP/1.1\r\nHost: %s\r\nContent-Type: application/dns-message\r\nContent-Length: %d\r\n\r\n" % (DOH_PATH, DOH_HOST, len(message))).encode() + message)
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = tls.recv(65536)
        assert chunk, "the server closed without answering"
        data += chunk


def test_the_questions_after_an_index_are_the_ones_asked_since():
    with FakeDoh({"before.test": "127.0.0.1", "a.test": "127.0.0.1", "b.test": "127.0.0.1"}) as doh:
        tls = _connection(doh)
        try:
            _ask(tls, "before.test")
            start = len(doh.queries)
            _ask(tls, "a.test")
            _ask(tls, "b.test")
            assert [q.name for q in doh.queries_after(start)] == ["a.test", "b.test"]
            assert doh.queries_after(len(doh.queries)) == []
        finally:
            tls.close()
        assert doh.wait_closed(GUARD_S) is True
