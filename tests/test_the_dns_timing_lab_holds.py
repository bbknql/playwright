"""The two holds of the DNS-time lab do what the e2e relies on (no browser, loopback only).

The e2e of ``test_a_new_name_costs_dns_time_behind_a_proxy_e2e.py`` reads where a browser puts the time of resolving a new name, and its lab makes two connections wait on purpose:

* the SOCKS5 lab proxy holds the connection it accepted FIRST of the two that ask for the site, until the second one has asked (``LabProxy.hold_first_accepted``);
* the h2 site holds every connection accepted after the first of a pair, before its TLS handshake, until the first has answered its first request (``H2SiteServer.arm_pair``).

A hold that held the wrong connection, or none, or for ever, would turn that e2e red or green for no reason, and nobody would know which. Every case below waits for an EVENT with a deadline
(what a client received, what the server recorded) and judges the ORDER of events, never a time: the one sleep of the proxy's hold is replaced by a gate the case opens.
"""
from __future__ import annotations

import socket
import ssl
import struct
import threading
import time
from pathlib import Path
from typing import Any, List, Tuple

import h2.config
import h2.connection
import h2.events
import pytest

import _dualstack_proxies as px
import _lab_pki
import _proxy_lab as lab
from _waits import wait_until

pytestmark = pytest.mark.unit

LOOP = "127.0.0.1"
#: How long an event may be awaited before a case is red: a bound for a failure message, never a pace (a healthy case ends in a fraction of it).
DEADLINE = 10.0


def pause() -> None:
    time.sleep(0.01)


# ------------------------------------------------------------------------------------------------------------------------------------ the SOCKS5 proxy
class Target:
    """A TCP server the proxy dials: it accepts and keeps what it accepted open."""

    def __init__(self) -> None:
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind((LOOP, 0))
        self.listener.listen(16)
        self.port = self.listener.getsockname()[1]
        self.accepted: List[socket.socket] = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                connection, _peer = self.listener.accept()
            except OSError:
                return
            self.accepted.append(connection)

    def close(self) -> None:
        self.listener.close()
        for connection in self.accepted:
            connection.close()


class Socks5Client:
    """A raw SOCKS5 client: the greeting at once, the CONNECT when told, and the reply read in a thread that says (``replied``) when it arrived."""

    def __init__(self, proxy: lab.LabProxy, order: List[str], name: str) -> None:
        self.sock = socket.create_connection((LOOP, proxy.port), timeout=DEADLINE)
        self.sock.sendall(b"\x05\x01\x00")
        assert px.recv_exact(self.sock, 2) == b"\x05\x00", "the proxy did not take the no-auth method"
        self.replied = threading.Event()
        self.reply = b""
        self._order, self._name = order, name

    def connect(self, port: int) -> None:
        self.sock.sendall(b"\x05\x01\x00\x01" + socket.inet_aton(LOOP) + struct.pack(">H", port))
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            self.reply = px.recv_exact(self.sock, 10)
        except OSError:
            return
        self._order.append(self._name)
        self.replied.set()

    def close(self) -> None:
        self.sock.close()


@pytest.fixture
def proxy():
    config = px.ProxyConfig(name="holds", kind=px.SOCKS5, host=LOOP, udp=px.UDP_NONE)
    started = lab.LabProxy(config, lambda _name: [], None)
    started.start()
    yield started
    started.stop()


@pytest.fixture
def target():
    server = Target()
    yield server
    server.close()


@pytest.fixture
def gate(proxy):
    """The hold of the proxy is a gate the case opens: ``entered`` says a CONNECT is held, ``open`` lets it go (the real hold is one ``time.sleep`` and nothing else)."""
    entered, opened = threading.Event(), threading.Event()

    def held(_seconds: float) -> None:
        entered.set()
        assert opened.wait(DEADLINE), "the gate of the hold was never opened"

    proxy._hold_for = held
    return type("Gate", (), {"entered": entered, "open": opened})


def connects(proxy: lab.LabProxy, port: int) -> List[dict]:
    return [r for r in proxy.records if r.get("command") == "CONNECT" and r.get("port") == port]


def registered(proxy: lab.LabProxy) -> List[Any]:
    with proxy._hold_cv:
        return list(proxy._hold.registered) if proxy._hold is not None else []


def test_the_connection_accepted_first_is_held_until_the_second_connect_arrives(proxy, target, gate):
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    first = Socks5Client(proxy, order, "accepted first")
    second = Socks5Client(proxy, order, "accepted second")
    try:
        second.connect(target.port)                       # the one accepted second asks first, and finds no partner yet
        assert wait_until(lambda: len(registered(proxy)) == 1, DEADLINE, pause), "the first CONNECT did not register"
        assert not second.replied.is_set(), "a CONNECT with no partner must wait for it"
        first.connect(target.port)
        assert gate.entered.wait(DEADLINE), "the connection accepted first was not held"
        assert second.replied.wait(DEADLINE), "the connection accepted second was held as well"
        assert not first.replied.is_set(), "the connection accepted first answered while it was held"
        gate.open.set()
        assert first.replied.wait(DEADLINE), "the connection accepted first never answered"
        assert order == ["accepted second", "accepted first"]
        by_number = {r["accept_no"]: r for r in connects(proxy, target.port)}
        assert sorted(by_number) == [1, 2], "the two connections are numbered in the order they were accepted"
        assert "held_ms" in by_number[1] and "held_ms" not in by_number[2], "the record of the connection accepted first, and only it, carries held_ms: %s" % by_number
    finally:
        first.close()
        second.close()


def test_the_hold_does_not_depend_on_which_connect_comes_first(proxy, target, gate):
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    first = Socks5Client(proxy, order, "accepted first")
    second = Socks5Client(proxy, order, "accepted second")
    try:
        first.connect(target.port)
        assert wait_until(lambda: len(registered(proxy)) == 1, DEADLINE, pause), "the first CONNECT did not register"
        second.connect(target.port)
        assert second.replied.wait(DEADLINE), "the connection accepted second was held"
        assert gate.entered.is_set() and not first.replied.is_set(), "the connection accepted first answered while it was held"
        gate.open.set()
        assert first.replied.wait(DEADLINE)
        assert order == ["accepted second", "accepted first"]
    finally:
        first.close()
        second.close()


def test_a_proxy_that_is_not_armed_holds_nothing(proxy, target, gate):
    order: List[str] = []
    first = Socks5Client(proxy, order, "accepted first")
    second = Socks5Client(proxy, order, "accepted second")
    try:
        first.connect(target.port)
        second.connect(target.port)
        assert first.replied.wait(DEADLINE) and second.replied.wait(DEADLINE)
        assert not gate.entered.is_set(), "a connection was held with no arming"
        records = connects(proxy, target.port)
        assert len(records) == 2 and not [r for r in records if "held_ms" in r or "accept_no" in r], records
    finally:
        first.close()
        second.close()


def test_a_connect_to_another_port_is_not_held_or_counted(proxy, target, gate):
    other = Target()
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    client = Socks5Client(proxy, order, "other port")
    try:
        client.connect(other.port)
        assert client.replied.wait(DEADLINE), "a CONNECT to a port that is not the armed one waited"
        assert registered(proxy) == [] and not gate.entered.is_set()
    finally:
        client.close()
        other.close()


def test_a_third_connect_of_the_arming_passes_untouched(proxy, target, gate):
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    clients = [Socks5Client(proxy, order, name) for name in ("one", "two", "three")]
    try:
        clients[0].connect(target.port)
        clients[1].connect(target.port)
        assert gate.entered.wait(DEADLINE) and clients[1].replied.wait(DEADLINE)
        gate.open.set()
        assert clients[0].replied.wait(DEADLINE)
        clients[2].connect(target.port)
        assert clients[2].replied.wait(DEADLINE), "a CONNECT after the pair was held"
        third = [r for r in connects(proxy, target.port) if r.get("accept_no") not in (1, 2)]
        assert len(third) == 1 and "held_ms" not in third[0] and "accept_no" not in third[0], third
    finally:
        for client in clients:
            client.close()


def test_a_connect_with_no_partner_in_the_guard_goes_on_unheld_and_says_alone(proxy, target, gate, monkeypatch):
    monkeypatch.setattr(lab, "HOLD_GUARD_S", 0.05)       # the guard is the deadline of the failure path: a short one makes the path run
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    client = Socks5Client(proxy, order, "alone")
    try:
        client.connect(target.port)
        assert client.replied.wait(DEADLINE), "a CONNECT with no partner never went on"
        (record,) = connects(proxy, target.port)
        assert record["hold"] == "alone" and "held_ms" not in record and not gate.entered.is_set(), record
    finally:
        client.close()


def test_disarming_lets_a_waiting_connect_go_on(proxy, target, gate):
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    client = Socks5Client(proxy, order, "waiting")
    try:
        client.connect(target.port)
        assert wait_until(lambda: len(registered(proxy)) == 1, DEADLINE, pause), "the CONNECT did not register"
        proxy.disarm_hold()
        assert client.replied.wait(DEADLINE), "a CONNECT that waited for a partner was not released by the disarming"
        (record,) = connects(proxy, target.port)
        assert record["hold"] == "disarmed" and "held_ms" not in record, record
    finally:
        client.close()


def test_the_record_of_the_held_connect_is_written_before_its_hold_and_carries_its_mark(proxy, target, gate):
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    first = Socks5Client(proxy, order, "accepted first")
    second = Socks5Client(proxy, order, "accepted second")
    try:
        first.connect(target.port)
        assert wait_until(lambda: len(registered(proxy)) == 1, DEADLINE, pause), "the first CONNECT did not register"
        second.connect(target.port)
        assert gate.entered.wait(DEADLINE), "the connection accepted first was not held"
        assert not first.replied.is_set(), "the connection accepted first answered while it was held"
        held = [r for r in connects(proxy, target.port) if r.get("accept_no") == 1]
        assert len(held) == 1, "the record of the held CONNECT is not in the proxy's records while the hold runs: %s" % proxy.records
        assert held[0].get("hold_ms") == 40 and "held_ms" not in held[0], "the record of the held CONNECT, while it is held, carries the planned hold and not the measured one: %s" % held[0]
        assert "hold_ms" not in [r for r in connects(proxy, target.port) if r.get("accept_no") == 2][0], "only the held CONNECT carries the mark"
        gate.open.set()
        assert first.replied.wait(DEADLINE), "the connection accepted first never answered"
        assert wait_until(lambda: "held_ms" in held[0], DEADLINE, pause), "the measured hold was not added to the record of the held CONNECT: %s" % held[0]
        assert held[0] is [r for r in proxy.records if r.get("accept_no") == 1][0], "the measured hold is in another record than the one the proxy kept"
    finally:
        first.close()
        second.close()


def test_the_records_of_both_connects_of_the_hold_are_waited_for_and_found_after_the_disarming(proxy, target, gate):
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    first = Socks5Client(proxy, order, "accepted first")
    second = Socks5Client(proxy, order, "accepted second")
    try:
        first.connect(target.port)
        assert wait_until(lambda: len(registered(proxy)) == 1, DEADLINE, pause), "the first CONNECT did not register"
        second.connect(target.port)
        assert wait_until(lambda: len(registered(proxy)) == 2, DEADLINE, pause), "the second CONNECT did not register"
        proxy.disarm_hold()                                            # the arming ends, and the event of the arming must outlive it: the count of a visit may come after
        assert proxy.wait_for_both_connects_recorded(), "the two records were never reported as written"
        assert sorted(r["accept_no"] for r in connects(proxy, target.port)) == [1, 2], "the wait ended before both records were written: %s" % proxy.records
        gate.open.set()
    finally:
        first.close()
        second.close()


def test_the_wait_for_the_records_says_false_when_only_one_connect_came(proxy, target, gate, monkeypatch):
    monkeypatch.setattr(lab, "HOLD_GUARD_S", 0.05)       # the guard is the deadline of the failure path: a short one makes the path run
    order: List[str] = []
    proxy.hold_first_accepted(target.port, 0.04)
    client = Socks5Client(proxy, order, "alone")
    try:
        client.connect(target.port)
        assert client.replied.wait(DEADLINE), "a CONNECT with no partner never went on"
        assert proxy.wait_for_both_connects_recorded() is False, "one CONNECT made the pair complete"
    finally:
        client.close()


def test_the_wait_for_the_records_says_false_when_nothing_was_armed(proxy, monkeypatch):
    monkeypatch.setattr(lab, "HOLD_GUARD_S", 0.05)
    assert proxy.wait_for_both_connects_recorded() is False


# ------------------------------------------------------------------------------------------------------------------------------------ the h2 site
@pytest.fixture
def ca(tmp_path: Path):
    return _lab_pki.LabCa(tmp_path, "holds CA")


@pytest.fixture
def site(ca):
    server = lab.H2SiteServer(ca)
    yield server
    server.close()


def tls_client_context(ca: _lab_pki.LabCa) -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=str(ca.ca_pem))
    context.set_alpn_protocols(["h2"])
    return context


class H2Client:
    """A TLS client of the site that speaks HTTP/2: ``connect`` makes the handshake (it returns when the server completed it), ``get`` sends a request and returns what the server answered."""

    def __init__(self, ca: _lab_pki.LabCa, site: lab.H2SiteServer, name: str) -> None:
        self.context, self.site, self.name = tls_client_context(ca), site, name
        self.tls: Any = None
        self.connected = threading.Event()
        self.connection = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True, header_encoding="utf-8"))

    def connect(self) -> None:
        raw = socket.create_connection((LOOP, self.site.port), timeout=DEADLINE)
        self.tls = self.context.wrap_socket(raw, server_hostname=self.name)
        assert self.tls.selected_alpn_protocol() == "h2"
        self.connection.initiate_connection()
        self.tls.sendall(self.connection.data_to_send())
        self.connected.set()

    def connect_in_a_thread(self) -> None:
        threading.Thread(target=self.connect, daemon=True).start()

    def get(self, path: str) -> Tuple[str, bytes, dict]:
        stream = self.connection.get_next_available_stream_id()
        self.connection.send_headers(stream, [(":method", "GET"), (":path", path), (":authority", "%s:%d" % (self.name, self.site.port)), (":scheme", "https")], end_stream=True)
        self.tls.sendall(self.connection.data_to_send())
        headers: dict = {}
        body = b""
        while True:
            data = self.tls.recv(65536)
            assert data, "the site closed before it answered"
            for event in self.connection.receive_data(data):
                if isinstance(event, h2.events.ResponseReceived):
                    headers = dict(event.headers)
                elif isinstance(event, h2.events.DataReceived):
                    body += event.data
                    self.connection.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                elif isinstance(event, h2.events.StreamEnded):
                    self.tls.sendall(self.connection.data_to_send())
                    return headers[":status"], body, headers
            self.tls.sendall(self.connection.data_to_send())

    def close(self) -> None:
        if self.tls is not None:
            self.tls.close()


def new_name(site: lab.H2SiteServer, label: str) -> str:
    name = "%s.%s" % (label, lab.ZONE)
    site.add_name(name)
    return name


def connection_records(site: lab.H2SiteServer) -> dict:
    return {r["conn"]: r for r in site.connections}


def wait_for_connection(site: lab.H2SiteServer, number: int) -> None:
    assert wait_until(lambda: number in connection_records(site), DEADLINE, pause), "the site never took connection %d: %s" % (number, site.connections)


def test_a_connection_after_the_first_waits_for_its_answer_before_the_handshake(ca, site):
    name = new_name(site, "pair")
    site.arm_pair()
    first, second = H2Client(ca, site, name), H2Client(ca, site, name)
    try:
        first.connect()
        second.connect_in_a_thread()
        wait_for_connection(site, 2)
        assert wait_until(lambda: connection_records(site)[2]["waited"], DEADLINE, pause), "the second connection did not wait: %s" % site.connections
        assert not second.connected.is_set() and ("handshake", 2) not in site.events, "the handshake of the second connection ran before the first had answered: %s" % site.events
        status, body, _headers = first.get("/x?1")
        assert (status, body) == ("200", b"x")
        assert second.connected.wait(DEADLINE), "the second connection never completed its handshake: %s" % site.events
        assert wait_until(lambda: ("handshake", 2) in site.events, DEADLINE, pause), "the site never recorded the handshake of the second connection: %s" % site.events
        assert site.events.index(("answered", 1)) < site.events.index(("handshake", 2)), site.events
        assert connection_records(site)[1]["waited"] is False and connection_records(site)[2]["waited"] is True
    finally:
        first.close()
        second.close()


def test_a_connection_accepted_after_the_first_has_answered_is_not_held(ca, site):
    name = new_name(site, "late")
    site.arm_pair()
    first, second = H2Client(ca, site, name), H2Client(ca, site, name)
    try:
        first.connect()
        assert first.get("/x?1")[0] == "200"
        assert wait_until(lambda: ("answered", 1) in site.events, DEADLINE, pause), site.events
        second.connect()
        assert second.connected.is_set(), "a connection accepted after the first had answered was held"
        wait_for_connection(site, 2)
        assert connection_records(site)[2]["waited"] is False, site.connections
    finally:
        first.close()
        second.close()


def test_a_site_that_is_not_armed_holds_nothing(ca, site):
    name = new_name(site, "free")
    clients = [H2Client(ca, site, name) for _ in range(2)]
    try:
        for client in clients:
            client.connect()
        assert all(not r["waited"] for r in site.connections), site.connections
    finally:
        for client in clients:
            client.close()


def test_the_streams_are_recorded_with_their_connection_and_their_order(ca, site):
    name = new_name(site, "streams")
    client = H2Client(ca, site, name)
    try:
        client.connect()
        client.get("/x?1")
        client.get("/x?2")
        assert [(s["conn"], s["host"], s["path"], s["order"]) for s in site.streams_of(name)] == [(1, name, "/x?1", 0), (1, name, "/x?2", 1)]
        assert site.streams_of("another." + lab.ZONE) == []
    finally:
        client.close()


def test_the_answer_has_the_body_and_the_headers_of_the_h1_site(ca, site):
    name = new_name(site, "answer")
    client = H2Client(ca, site, name)
    try:
        client.connect()
        status, body, headers = client.get("/x")
        assert (status, body) == ("200", b"x")
        for key, value in (("access-control-allow-origin", "*"), ("timing-allow-origin", "*"), ("cache-control", "no-store"), ("content-type", "text/plain"), ("content-length", "1")):
            assert headers.get(key) == value, headers
    finally:
        client.close()


def test_a_name_gets_the_certificate_of_that_name_only(ca, site):
    one, other = new_name(site, "one"), new_name(site, "other")
    for name, not_name in ((one, other), (other, one)):
        client = H2Client(ca, site, name)
        try:
            client.connect()
            names = [value for kind, value in client.tls.getpeercert()["subjectAltName"] if kind == "DNS"]
            assert names == [name] and not_name not in names, names
        finally:
            client.close()
