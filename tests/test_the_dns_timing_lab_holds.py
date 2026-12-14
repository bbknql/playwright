"""The two holds of the DNS-time lab do what the e2e relies on (no browser, loopback only).

The e2e of ``test_a_new_name_costs_dns_time_behind_a_proxy_e2e.py`` reads where a browser puts the time of resolving a new name, and its lab makes two connections wait on purpose:

* the SOCKS5 lab proxy holds the connection it accepted FIRST of the two that ask for the site, until the second one has asked (``LabProxy.hold_first_accepted``);
* the h2 site holds every connection accepted after the first of a pair, before its TLS handshake, until the first has answered its first request (``H2SiteServer.arm_pair``).

The e2e of ``test_connections_are_split_by_top_level_site_behind_a_proxy_e2e.py`` adds three more: the names of the top-level sites (``Lab.new_top_level_url``) and the page the h2 site serves there, the hold of the TLS
handshake of every new connection (``H2SiteServer.hold_handshakes``, off by default), and the round (``top_level_round``) that says on which connection of the site each fetch came.

A hold that held the wrong connection, or none, or for ever, would turn that e2e red or green for no reason, and nobody would know which. Every case below waits for an EVENT with a deadline
(what a client received, what the server recorded) and judges the ORDER of events, never a time: the one sleep of the proxy's hold is replaced by a gate the case opens.
"""
from __future__ import annotations

import json
import socket
import ssl
import struct
import threading
import time
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List, Tuple

import h2.config
import h2.connection
import h2.events
import pytest

import _doh_servers as doh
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


# ------------------------------------------------------------------------------------------------------------------------------------ the top-level names, the page and the hold of the handshake
@pytest.fixture
def the_lab(tmp_path: Path):
    made = lab.Lab(tmp_path)
    yield made
    made.close()


def answer_of(made: lab.Lab, name: str, qtype: int) -> Tuple[int, List[bytes]]:
    """What the FakeDoh of the lab answers to a question: the rcode and the number of answers (read by a parser of the test's own)."""
    reply = doh.answer_for(made.doh.names, doh.parse_query(doh.encode_query(name, qtype)))
    _ident, flags, _qd, answers, _ns, _ar = struct.unpack("!6H", reply[:12])
    return flags & 0xF, [b""] * answers


def test_a_top_level_name_is_outside_the_zone_and_resolves_at_the_doh_and_at_the_lab_proxies(the_lab):
    urls = [the_lab.new_top_level_url() for _ in range(2)]
    assert urls[0] != urls[1], "two top-level URLs are the same site"
    for url in urls:
        name = lab.host_of(url)
        assert url == "https://%s:%d/" % (name, the_lab.h2_site.port), url
        assert name.endswith("." + lab.TOP_LEVEL_SUFFIX) and name.count(".") == 1, "a top-level name is one label under the suffix, a site of its own: %s" % name
        assert not name.endswith("." + lab.ZONE), "a top-level name is outside the zone: %s" % name
        assert answer_of(the_lab, name, doh.QTYPE_A) == (0, [b""]), "the FakeDoh does not answer the A question of %s" % name
        assert answer_of(the_lab, "_%d._https.%s" % (the_lab.h2_site.port, name), doh.QTYPE_HTTPS)[0] == 0, "the FakeDoh gives the HTTPS question of %s no NOERROR" % name
        assert the_lab.resolve(name) == [(4, "127.0.0.1")], "the lab proxies do not resolve %s" % name
    assert the_lab.resolve("never-made." + lab.TOP_LEVEL_SUFFIX) == [], "the lab proxies resolve a top-level name nobody made"
    assert answer_of(the_lab, "never-made." + lab.TOP_LEVEL_SUFFIX, doh.QTYPE_A)[0] != 0


def test_the_h2_site_serves_the_page_at_the_root_of_a_top_level_name_with_its_certificate_and_x_elsewhere(the_lab):
    name = lab.host_of(the_lab.new_top_level_url())
    client = H2Client(the_lab.ca, the_lab.h2_site, name)
    try:
        client.connect()                 # the handshake is checked against the lab CA and the name: the site must hold the certificate of this name
        names = [value for kind, value in client.tls.getpeercert()["subjectAltName"] if kind == "DNS"]
        assert names == [name], names
        status, body, headers = client.get("/")
        assert (status, body) == ("200", lab.PAGE.encode()), "the root of a top-level name is not the page of the lab"
        assert headers["content-type"] == "text/html; charset=utf-8" and headers["content-length"] == str(len(body)), headers
        for path in ("/x", "/x?1", "/?1", "/index.html"):
            status, body, headers = client.get(path)
            assert (status, body, headers["content-type"], headers["content-length"]) == ("200", b"x", "text/plain", "1"), (path, body, headers)
        assert [s["path"] for s in the_lab.h2_site.streams_of(name)] == ["/", "/x", "/x?1", "/?1", "/index.html"]
    finally:
        client.close()


def test_a_new_connection_waits_for_the_gate_before_its_handshake_while_the_hold_is_on(ca, site):
    entered, opened = threading.Event(), threading.Event()

    def held(_seconds: float) -> None:
        entered.set()
        assert opened.wait(DEADLINE), "the gate of the hold was never opened"

    site._hold_handshake = held          # the hold itself is one time.sleep and nothing else; the case holds on an event instead
    site.hold_handshakes(0.04)
    client = H2Client(ca, site, new_name(site, "slow"))
    try:
        client.connect_in_a_thread()
        assert entered.wait(DEADLINE), "the new connection was not held"
        wait_for_connection(site, 1)
        assert not client.connected.is_set() and ("handshake", 1) not in site.events, "the handshake ran while the connection was held: %s" % site.events
        assert connection_records(site)[1]["hold_ms"] == 40, site.connections
        opened.set()
        assert client.connected.wait(DEADLINE), "the connection never completed its handshake after the gate was opened: %s" % site.events
        assert wait_until(lambda: ("handshake", 1) in site.events, DEADLINE, pause), site.events
    finally:
        opened.set()
        client.close()


def test_the_handshake_is_held_only_while_the_hold_is_on_and_not_by_default(ca, site):
    seconds: List[float] = []
    site._hold_handshake = seconds.append
    name = new_name(site, "off")
    clients = [H2Client(ca, site, name) for _ in range(3)]
    try:
        clients[0].connect()
        assert seconds == [], "a connection was held with no hold armed"
        site.hold_handshakes(0.04)
        clients[1].connect()
        assert seconds == [0.04], "a connection was not held while the hold was on"
        site.hold_handshakes(0)
        clients[2].connect()
        assert seconds == [0.04], "a connection was held after the hold ended"
        records = connection_records(site)
        assert ["hold_ms" in records[n] for n in (1, 2, 3)] == [False, True, False], site.connections
    finally:
        for client in clients:
            client.close()


def test_handshakes_held_holds_while_its_block_runs_and_no_longer_after_it(site):
    seconds: List[float] = []
    site._hold_handshake = seconds.append
    with lab.handshakes_held(SimpleNamespace(h2_site=site), 0.04):
        assert site._handshake_hold_s == 0.04
    assert site._handshake_hold_s == 0
    with pytest.raises(RuntimeError):
        with lab.handshakes_held(SimpleNamespace(h2_site=site), 0.04):
            raise RuntimeError("the block failed")
    assert site._handshake_hold_s == 0, "the hold was left on by a block that failed"


class FakeBrowser:
    """The page of a browser that fetches through the h2 site over HTTP/2 itself: ``goto`` takes it to a top-level page, ``evaluate`` answers the two calls of the page of the lab (``__visit``, ``__read``).
    With ``split`` it keeps a connection per top-level page (a browser that partitions its connections by site), without it one connection for all (a browser that does not); ``fail`` makes every fetch fail."""

    def __init__(self, made: lab.Lab, split: bool, fail: bool = False) -> None:
        self.made, self.split, self.fail = made, split, fail
        self.visited: List[str] = []
        self.clients: dict = {}
        self.reads: dict = {}

    def goto(self, url: str) -> None:
        self.visited.append(url)
        self.reads = {}

    def evaluate(self, expression: str) -> Any:
        call, argument = expression.split("(", 1)
        url = json.loads(argument[:-1])
        if call == "window.__read":
            return self.reads.get(url)
        assert call == "window.__visit", expression
        if self.fail:
            self.reads[url] = {"error": "TypeError: NetworkError when attempting to fetch resource.", "timing": None}
            return True
        parts = urllib.parse.urlsplit(url)
        key = self.visited[-1] if self.split else "all"
        if key not in self.clients:
            self.clients[key] = H2Client(self.made.ca, self.made.h2_site, parts.hostname)
            self.clients[key].connect()
        self.clients[key].get(parts.path + "?" + parts.query)
        self.reads[url] = {"timing": {"gap": 0.0, "dns": 0.0, "connect": 0.0}}
        return True

    def close(self) -> None:
        for client in self.clients.values():
            client.close()


@pytest.mark.parametrize("split, same_connection", ((False, True), (True, False)))
def test_a_round_says_on_which_connection_of_the_site_each_fetch_came(the_lab, split, same_connection):
    browser = FakeBrowser(the_lab, split)
    tops = (the_lab.new_top_level_url(), the_lab.new_top_level_url())
    try:
        round_ = lab.top_level_round(the_lab, browser.evaluate, pause, browser.goto, tops)
    finally:
        browser.close()
    assert browser.visited == list(tops), "the round did not load the two top-level pages, in order: %s" % browser.visited
    assert round_["problems"] == [], round_
    first, second = round_["fetches"]
    assert (first["path"], second["path"]) == ("/x?1", "/x?2") and first["streams"] == second["streams"] == 1, round_
    assert (first["conn"] == second["conn"]) is same_connection and None not in (first["conn"], second["conn"]), "the connections the site recorded: %s" % round_
    assert (first["gap"], first["dns"], first["connect"]) == (0.0, 0.0, 0.0), "the numbers the page read are in the fetch: %s" % round_
    assert round_["name"].endswith("." + lab.ZONE) and round_["name"] not in [lab.host_of(top) for top in tops], "the fetched name is a third-party name of the zone, not a top-level site: %s" % round_


def test_a_round_in_which_a_fetch_fails_names_the_lab_problem_and_does_not_raise(the_lab):
    browser = FakeBrowser(the_lab, split=True, fail=True)
    tops = (the_lab.new_top_level_url(), the_lab.new_top_level_url())
    round_ = lab.top_level_round(the_lab, browser.evaluate, pause, browser.goto, tops)
    assert len(round_["problems"]) == 4 and sum("failed" in p for p in round_["problems"]) == 2, "a failed fetch and the stream the site never recorded for it are each said: %s" % round_["problems"]
    assert all("error" in fetch and fetch["conn"] is None and fetch["streams"] == 0 for fetch in round_["fetches"]), round_
