"""The FakeDoh holds an answer for the whole delay it was given, on a clock that has a resolution finer than the delay.

An answer with a delay ``D`` (``delay_s``, ``delay_names``) is a stimulus a test names: a lookup of that name takes ``D`` and the test reads where the browser puts that time. The hold ran on
``time.monotonic``, which on Windows is ``GetTickCount64`` (steps of 15.625 ms): the answer was released when the clock read ``arrival + D``, with ``arrival`` read up to one step before the real
instant, so a delay of 60 ms was anywhere from 44 to 60 ms (measured on Windows with Python 3.12: retail Firefox read 53 and 54 ms of DNS for 60). The test below asks N questions of one h2 connection
one after the other (each starts at another place of the step) and measures each from before it is sent to after its answer arrived, on ``time.perf_counter``: a client elapsed time is never shorter
than the time the server held the answer, so one shorter than ``D`` is an answer released early. It is red on Windows when the hold reads the coarse clock, and it holds everywhere else.
"""
from __future__ import annotations

import socket
import ssl
import time

import pytest

from _doh_servers import DOH_HOST, DOH_PATH, FakeDoh, QTYPE_A, encode_query

pytestmark = pytest.mark.unit

DELAY = 0.060
QUESTIONS = 20
NAMES = {"held.test": "127.0.0.1"}


def _connection(doh):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.set_alpn_protocols(["h2"])
    tls = context.wrap_socket(socket.create_connection(("127.0.0.1", doh.port), timeout=30), server_hostname=DOH_HOST)
    assert tls.selected_alpn_protocol() == "h2"
    return tls


def test_an_answer_held_over_h2_is_never_released_before_its_delay():
    import h2.config
    import h2.connection
    import h2.events

    elapsed = []
    with FakeDoh(NAMES, delay_names={"held.test": DELAY}) as doh:
        tls = _connection(doh)
        try:
            conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True, header_encoding="utf-8"))
            conn.initiate_connection()
            tls.sendall(conn.data_to_send())
            for i in range(QUESTIONS):
                message = encode_query("held.test", QTYPE_A, ident=i)
                stream_id = conn.get_next_available_stream_id()
                started = time.perf_counter()
                conn.send_headers(stream_id, [(":method", "POST"), (":scheme", "https"), (":authority", DOH_HOST), (":path", DOH_PATH),
                                              ("accept", "application/dns-message"), ("content-type", "application/dns-message"),
                                              ("content-length", str(len(message)))])
                conn.send_data(stream_id, message, end_stream=True)
                tls.sendall(conn.data_to_send())
                ended = False
                while not ended:
                    data = tls.recv(65536)
                    assert data, "the server closed the connection"
                    for event in conn.receive_data(data):
                        if isinstance(event, h2.events.DataReceived):
                            conn.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                        elif isinstance(event, h2.events.StreamEnded) and event.stream_id == stream_id:
                            elapsed.append(time.perf_counter() - started)
                            ended = True
                    tls.sendall(conn.data_to_send())
        finally:
            tls.close()
    early = [round(seconds * 1000, 1) for seconds in elapsed if seconds < DELAY]
    assert len(elapsed) == QUESTIONS
    assert early == [], ("%d of %d answers held for %d ms came back earlier than that (ms, from the send to the answer): %s; all: %s" % (
        len(early), QUESTIONS, DELAY * 1000, early, [round(seconds * 1000, 1) for seconds in elapsed]))
