"""The readers of the record of the dual-stack lab's sites take the events of a connection and leave out the record of a connection that failed.

The lab writes, for every connection of a site that ended in an exception (a client that went away during the handshake, a reset), the record
``{"service": "site", "error": "<name of the exception>"}`` (``_dualstack_services._failed``): it has no event, no port and no transport. A reader
that took the port or the transport of every record of the site before its event raised ``KeyError`` on that record, and the test that read the
connections failed for a connection it does not measure (seen on Windows with Python 3.14: ``KeyError: 'port'`` in ``_connection_records``). The
readers look at the event first.

Known-bad input: ``_connection_records`` of 9691219c, which reads ``r["port"]`` before the event (red here, by the KeyError of that record).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.unit

PORT = 8443


def _accept(seq: int, port: int = PORT) -> dict:
    return {"service": "site", "event": "accept", "transport": "tcp", "family": 6, "conn": seq, "port": port, "client": "c", "source": "::1", "ns": "t", "seq": seq}


def _handshake(seq: int, conn: int, port: int = PORT) -> dict:
    return {"service": "site", "event": "handshake", "transport": "tcp", "family": 6, "alpn": "h2", "host": "pre.test", "conn": conn, "port": port, "client": "c", "ns": "t",
            "seq": seq}


def test_a_connection_that_failed_is_left_out_of_the_records_of_the_connections():
    from test_dualstack_services import _connection_records

    failed = {"service": "site", "error": "ConnectionResetError", "ns": "t", "seq": 3}
    other_port = _accept(4, port=PORT + 1)
    records = [_accept(1), _handshake(2, 1), failed, other_port, _handshake(5, 4, port=PORT + 1)]
    running = SimpleNamespace(records=lambda: list(records))
    mine = _connection_records(running, 0, PORT)
    assert mine == [records[0], records[1]], "the accept and the handshake on the port, in their order, and nothing of the failed connection or of another port: %s" % mine
    assert _connection_records(running, 3, PORT) == [], "after the failed record there is nothing of this port"
