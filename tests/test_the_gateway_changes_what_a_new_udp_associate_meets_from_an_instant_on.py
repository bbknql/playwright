"""The SOCKS5 gateway of the tests can change what a NEW UDP ASSOCIATE meets, in the middle of a session (``Gateway.udp_from_now``).

A proxy of the real world does not keep one policy for the whole life of a session: the same service refuses the ASSOCIATE on one entry point and grants it on
another, grants it and carries nothing, or keeps the request waiting instead of refusing it. A gateway whose policy is fixed when it is made cannot stand for
a session whose SECOND association meets another policy than its first, and a road that follows its exit (a second association after the exit moved) had no double of that class.
What this holds, on the gateway itself (real sockets on loopback, no browser, no time: every wait is on an event of the gateway or on the closing of a connection):

* before any change nothing differs from before: the ASSOCIATE is granted, the counter of the associations after a change is 0 and its list is empty;
* ``"refuse"``: the NEW ASSOCIATE is answered with reply 7 and is counted; the association opened before the change stays as it was (its relay lives, a datagram goes
  and the answer comes back);
* ``"hold"``: the NEW ASSOCIATE reaches the gateway (its ``arrived`` event) and gets NO byte; the control connection stays open while the client keeps it, and the
  gateway frees it when the client closes it (the client sees the end of the stream with no byte before it, and the ``released`` event of the record is set);
* ``"drop"``: the NEW ASSOCIATE is granted with a valid BND address (reply 0, a port), and the datagram the client sends is read by the gateway and thrown away
  (the ``discarded`` event of the record), nothing comes back and nothing leaves the gateway for it (the fake STUN server of the lab was not asked);
* ``"relay"`` puts the first policy back: the next association carries a datagram both ways;
* every ASSOCIATE after the change is counted, and recorded with its mode, in the order it came;
* a mode that is not one of the four is a ``ValueError`` that names the four, and changes nothing.

Known-bad input: the gateway with the policy it was made with and no method (the file is red on it: ``Gateway`` has no ``udp_from_now``), and, for each mode,
the behaviour of the other three (a ``hold`` that answers 7, a ``drop`` that relays, a ``refuse`` that grants).
"""
from __future__ import annotations

import select
import socket
import struct
import time

import pytest

import _socks_servers as servers
from _waits import wait_until
from _socks_servers import coherent

pytestmark = pytest.mark.unit

#: A guard against a hang, never a verdict: an event that does not come in this many seconds is a test that is BLOCKED (named in the failure).
BLOCKED_AFTER_S = 30

#: A STUN Binding request (RFC 5389 header, 12 bytes of transaction id): what the fake STUN server of the lab answers.
BINDING_REQUEST = b"\x00\x01\x00\x00\x21\x12\xa4\x42" + b"txid-of-12by"
BINDING_SUCCESS = b"\x01\x01"

MODES = ("relay", "refuse", "hold", "drop")


def _open_associate(gateway):
    """The greeting and the ASSOCIATE request on a new control connection; returns the control socket (the reply is NOT read)."""
    control = socket.create_connection(("127.0.0.1", gateway.port), timeout=BLOCKED_AFTER_S)
    control.sendall(b"\x05\x01\x00")
    assert _read(control, 2, "the greeting") == b"\x05\x00"
    control.sendall(b"\x05\x03\x00\x01\x00\x00\x00\x00\x00\x00")
    return control


def _read(sock: socket.socket, n: int, what: str) -> bytes:
    """Exactly ``n`` bytes (or fewer when the peer closed); the guard of the socket turns a hang into a red that names what was awaited."""
    data = b""
    try:
        while len(data) < n:
            chunk = sock.recv(n - len(data))
            if not chunk:
                break
            data += chunk
    except socket.timeout:
        pytest.fail("BLOCKED: nothing came in %d s while the test waited for %s" % (BLOCKED_AFTER_S, what))
    return data


def _associate(gateway):
    """An ASSOCIATE answered by the gateway: (control socket, reply code, the relay address of the reply, when it carries one)."""
    control = _open_associate(gateway)
    reply = _read(control, 10, "the reply of the ASSOCIATE")
    relay = (socket.inet_ntoa(reply[4:8]), struct.unpack("!H", reply[8:10])[0]) if len(reply) == 10 else None
    return control, reply[1] if len(reply) > 1 else None, relay


def _datagram(payload: bytes) -> bytes:
    """A datagram of the SOCKS5 UDP relay to the fake STUN server of the lab, by its documentation number."""
    return b"\x00\x00\x00\x01" + socket.inet_aton(servers.STUN_NUMBER) + struct.pack("!H", servers.STUN_PORT) + payload


def _client() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(BLOCKED_AFTER_S)
    return sock


def _round_trip(client: socket.socket, relay) -> bytes:
    """A Binding request through the relay, and the answer that comes back to the client (the wait ends with the answer, not with a time)."""
    client.sendto(_datagram(BINDING_REQUEST), relay)
    try:
        answer, _peer = client.recvfrom(4096)
    except socket.timeout:
        pytest.fail("BLOCKED: no answer of the relay came in %d s to a Binding request" % BLOCKED_AFTER_S)
    return answer[10:12]


def _wait(event, what: str) -> None:
    assert event.wait(BLOCKED_AFTER_S), "BLOCKED: the gateway did not say in %d s that %s" % (BLOCKED_AFTER_S, what)


def _readable_now(sock: socket.socket) -> bool:
    """Whether the socket has a byte (or an end of stream) to read at this instant: a poll, it waits for nothing."""
    return bool(select.select([sock], [], [], 0)[0])


def test_the_gateway_has_the_policy_it_was_made_with_until_it_is_changed():
    with coherent() as gateway:
        assert gateway.udp_associates_after_switch == 0 and gateway.associates_after_switch == []
        control, code, relay = _associate(gateway)
        client = _client()
        try:
            assert code == 0 and relay is not None and relay[1] != 0
            assert _round_trip(client, relay) == BINDING_SUCCESS
            assert gateway.udp_associates_after_switch == 0 and gateway.associates_after_switch == []
        finally:
            control.close()
            client.close()


def test_a_new_associate_after_refuse_gets_reply_7_and_the_first_association_still_carries_a_datagram_both_ways():
    with coherent() as gateway:
        first, code, relay = _associate(gateway)
        client = _client()
        try:
            assert code == 0 and _round_trip(client, relay) == BINDING_SUCCESS
            assert gateway.udp_associates_after_switch == 0
            gateway.udp_from_now("refuse")
            second, second_code, second_relay = _associate(gateway)
            try:
                assert second_code == 7, "the associate after udp_from_now('refuse') was not answered with reply 7: %r" % second_code
                assert gateway.udp_associates_after_switch == 1
                record = gateway.associates_after_switch[0]
                _wait(record.arrived, "the refused ASSOCIATE arrived")
                assert record.mode == "refuse"
                # The association opened before the change is as it was: the relay lives and the answer comes back.
                assert _round_trip(client, relay) == BINDING_SUCCESS
            finally:
                second.close()
        finally:
            first.close()
            client.close()


def test_a_new_associate_after_hold_gets_no_byte_until_the_client_closes_it_and_then_the_gateway_frees_the_connection():
    with coherent() as gateway:
        gateway.udp_from_now("hold")
        control = _open_associate(gateway)
        try:
            record = _wait_for_record(gateway, 0)
            _wait(record.arrived, "the held ASSOCIATE arrived")
            assert record.mode == "hold" and gateway.udp_associates_after_switch == 1
            # The request is read and recorded, so the gateway had its moment to answer: it has not, and it holds the connection open.
            assert not _readable_now(control), "the held ASSOCIATE got a byte (or an end of stream) before the client closed it"
            assert not record.released.is_set()
            assert gateway.associations == [], "a held ASSOCIATE is not a granted association"
            control.shutdown(socket.SHUT_WR)              # the client closes its side: the gateway ends the connection, and says nothing
            assert _read(control, 1, "the end of the held connection") == b"", "the gateway sent a byte on a held ASSOCIATE"
            _wait(record.released, "it freed the held connection")
        finally:
            control.close()


def test_a_new_associate_after_drop_is_granted_with_a_valid_bnd_and_no_datagram_comes_back():
    with coherent() as gateway:
        gateway.udp_from_now("drop")
        control, code, relay = _associate(gateway)
        client = _client()
        try:
            assert code == 0 and relay is not None and relay[1] != 0, "drop is an ASSOCIATE granted with a valid BND (reply %r, relay %r)" % (code, relay)
            record = _wait_for_record(gateway, 0)
            _wait(record.arrived, "the ASSOCIATE arrived")
            assert record.mode == "drop"
            client.sendto(_datagram(BINDING_REQUEST), relay)
            _wait(record.discarded, "it read the datagram and threw it away")
            assert record.datagrams_discarded == 1
            assert not _readable_now(client), "a datagram came back to the client on a dropped association"
            assert gateway.stun_bindings() == [], "the fake STUN server of the lab was asked for a datagram the gateway had to throw away"
        finally:
            control.close()
            client.close()


def test_relay_after_a_change_puts_the_first_policy_back_and_every_associate_after_the_change_is_counted_in_order():
    with coherent() as gateway:
        for number, mode in enumerate(("refuse", "hold", "drop")):
            gateway.udp_from_now(mode)
            control = _open_associate(gateway)
            try:
                _wait(_wait_for_record(gateway, number).arrived, "the ASSOCIATE of mode %r arrived" % mode)
            finally:
                control.close()
        gateway.udp_from_now("relay")
        control, code, relay = _associate(gateway)
        client = _client()
        try:
            assert code == 0 and _round_trip(client, relay) == BINDING_SUCCESS
            assert gateway.udp_associates_after_switch == 4
            assert [r.mode for r in gateway.associates_after_switch] == ["refuse", "hold", "drop", "relay"]
        finally:
            control.close()
            client.close()


@pytest.mark.parametrize("mode", ["", "REFUSE", "relay ", "timeout", None, 7])
def test_a_mode_that_is_not_one_of_the_four_is_a_value_error_that_names_them_and_changes_nothing(mode):
    with coherent() as gateway:
        with pytest.raises(ValueError) as error:
            gateway.udp_from_now(mode)
        for name in MODES:
            assert repr(name) in str(error.value), "the error does not name %r: %s" % (name, error.value)
        assert gateway.udp == "relay" and gateway.udp_associates_after_switch == 0
        control, code, _relay = _associate(gateway)
        try:
            assert code == 0 and gateway.udp_associates_after_switch == 0
        finally:
            control.close()


def _wait_for_record(gateway, index: int):
    """The record of the ASSOCIATE number ``index`` after the change. The gateway makes it when it reads the request, which a client that has only sent it
    has not seen yet: the wait is on the list of the gateway, with the guard against a hang (the only clock there is)."""
    if not wait_until(lambda: len(gateway.associates_after_switch) > index, BLOCKED_AFTER_S, lambda: time.sleep(0.001)):
        pytest.fail("BLOCKED: the gateway recorded no ASSOCIATE number %d in %d s" % (index, BLOCKED_AFTER_S))
    return gateway.associates_after_switch[index]
