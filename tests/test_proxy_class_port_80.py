"""The double of the class ``accepts-connect-to-port-80`` (``_proxy_class_port_80``): what it decides for a CONNECT to port 80 and to any other port, the replies it writes on the wire for an address and for a name on each ingress,
the registry entry and the cell, judged against retail through the same double.

* The decisions: a CONNECT to port 80 is served at once, by an IPv4 literal, an IPv6 literal and a name; so is every other port (the class changes nothing else of the plain proxy).
* The wire: on the HTTP ingress the status is 200 and on SOCKS5 the reply is 0, for the literal and for the name, the tunnel reaches the site and the record is ``ok`` with the port and the kind of the target. The port of the class is
  put on a port the test listens on (a test never binds port 80: it is not free on every machine).
* The registry: the entry has the module, is not pending and has no ``sometimes``; the proxy is the one of the module.
* The cell goes through the HTTP road of the class with the exit policy ``v4first`` and is judged against retail through the same double.

No test waits for a time, reads a clock or asserts a number of seconds. Loopback only (the IPv4 one).
"""
from __future__ import annotations

import contextlib
import socket
import struct
from typing import Any, Tuple

import pytest

import _dualstack_matrix as m
import _dualstack_proxies as px
import _proxy_class_port_80 as port80
import _proxy_classes as pc
from test_proxy_classes import DEAD_MAN, LOOP4, decisions, http_connect, listening, read_n, running

pytestmark = pytest.mark.unit

NAME = "echo.test"


def socks5_connect_by_name(proxy: Any, port: int) -> Tuple[socket.socket, bytes]:
    """The greeting and a CONNECT to ``NAME``:``port`` (ATYP 3) through ``proxy``: the client socket and the 10 bytes of the reply."""
    client = socket.create_connection((LOOP4, proxy.port), timeout=DEAD_MAN)
    client.sendall(b"\x05\x01\x00")
    assert read_n(client, 2) == b"\x05\x00"
    client.sendall(b"\x05\x01\x00\x03" + bytes((len(NAME),)) + NAME.encode("ascii") + struct.pack(">H", port))
    return client, read_n(client, 10)


def http_connect_by_name(proxy: Any, port: int) -> Tuple[socket.socket, bytes]:
    """A CONNECT to ``NAME``:``port`` through ``proxy`` (HTTP/1.1): the client socket and the head of the answer."""
    client = socket.create_connection((LOOP4, proxy.port), timeout=DEAD_MAN)
    client.sendall(("CONNECT %s:%d HTTP/1.1\r\nHost: %s:%d\r\n\r\n" % (NAME, port, NAME, port)).encode("ascii"))
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = client.recv(4096)
        if not chunk:
            break
        head += chunk
    return client, head


def socks5_connect_by_address(proxy: Any, port: int) -> Tuple[socket.socket, bytes]:
    client = socket.create_connection((LOOP4, proxy.port), timeout=DEAD_MAN)
    client.sendall(b"\x05\x01\x00")
    assert read_n(client, 2) == b"\x05\x00"
    client.sendall(b"\x05\x01\x00\x01" + socket.inet_aton(LOOP4) + struct.pack(">H", port))
    return client, read_n(client, 10)


def test_the_values_of_the_double_are_the_fields_of_its_catalogue_entry():
    """``request.ports`` [80]; ``response.accepts[].reply`` ``HTTP/1.1 200 OK`` (http) and ``REP=0 succeeded`` (socks5)."""
    assert port80.PORT == 80 and port80.ACCEPTED_STATUS == 200 and port80.ACCEPTED_REPLY == 0
    assert port80.KLASS == "accepts-connect-to-port-80" and port80.PROXY.__mro__[1] is px.Proxy


def test_a_connect_to_port_80_is_served_at_once_by_an_ipv4_literal_an_ipv6_literal_and_a_name_and_so_is_every_other_port():
    served = px.SERVE_NOW
    with running(port80.PROXY, px.HTTP) as (proxy, _records):
        assert decisions(proxy, [(LOOP4, 80, 4), ("::1", 80, 6), (NAME, 80, None)]) == [served] * 3, "port 80 is accepted by address and by name"
        assert decisions(proxy, [(LOOP4, 443, 4), (NAME, 443, None), (LOOP4, 8080, 4), (NAME, 25, None)]) == [served] * 4, "every other port is the plain proxy's"


@pytest.mark.parametrize("kind", [px.HTTP, px.SOCKS5])
@pytest.mark.parametrize("by", ["address", "name"])
def test_the_tunnel_to_port_80_is_accepted_with_the_status_of_the_ingress_and_reaches_the_site(monkeypatch, kind, by):
    """The port of the class is the port of a listening site of the test: the double accepts the CONNECT to it, the answer is 200 (HTTP) or REP 0 (SOCKS5) and the site is reached."""
    with listening() as site, running(port80.PROXY, kind) as (proxy, records):
        number = site.getsockname()[1]
        monkeypatch.setattr(port80, "PORT", number)
        connect = {(px.HTTP, "address"): http_connect, (px.HTTP, "name"): http_connect_by_name, (px.SOCKS5, "address"): socks5_connect_by_address, (px.SOCKS5, "name"): socks5_connect_by_name}[(kind, by)]
        client, answer = connect(proxy, number)
        with contextlib.closing(client):
            if kind == px.HTTP:
                assert answer.startswith(b"HTTP/1.1 %d " % port80.ACCEPTED_STATUS)
            else:
                assert answer[:2] == bytes((5, port80.ACCEPTED_REPLY))
            peer, _ = site.accept()
            peer.close()
        asked = [r for r in records if r["command"] == "CONNECT"]
        assert [(r["outcome"], r["port"], r["target_kind"]) for r in asked] == [(px.OK, number, "lit4" if by == "address" else "name")], "one CONNECT, accepted, with the port and the kind of its target"


def test_the_registry_has_the_module_of_the_class_with_no_pending_and_no_sometimes_and_the_matrix_names_it():
    entry = pc.CLASSES[port80.KLASS]
    assert entry.module == "_proxy_class_port_80" and not entry.pending and not entry.note and not entry.sometimes, "the class was seen to do the same every time (4 of 4, 16 of 16)"
    assert pc.proxy_class(port80.KLASS) is port80.PROXY and pc.modules()["_proxy_class_port_80"] == (port80.KLASS,)
    assert "_proxy_class_port_80" in m.CELL_MODULES and port80.KLASS not in pc.pending_ids()
    assert {name for name in vars(port80.PROXY) if not name.startswith("__")} == {"decide_connect"}, "it overrides decide_connect and nothing else, and keeps no state"
    assert port80.PROXY.reset_state is px.Proxy.reset_state


def test_the_cell_of_the_class_goes_through_the_http_road_with_an_exit_that_has_both_families_and_is_judged_against_retail_through_the_same_double():
    found = port80.cells()
    assert [c.id for c in found] == [port80.CELL_ID] and found[0].workload == "dual-only" and found[0].checks == ("exit-asked",)
    cell = found[0]
    road = cell.road
    assert (road.kind, road.policy, road.udp, road.names_only, road.by_name, road.klass, road.where) == ("http", "v4first", "none", False, False, port80.KLASS, m.WHERE_PX)
    assert cell.ref_outcome == m.Reference("clipx", "dual-only", road=road)
    family, udp_ref = m.road_references(road)
    assert cell.ref_family == m.Reference(family.net, "dual-only") and cell.ref_udp == m.Reference(udp_ref.net, "dual-only"), "the readings against the home line of the road, as the cells of any proxy"
    assert port80.CELL_ID in [c.id for c in m.cells_catalogue()] and m.reference_deviations(cell) == [] and m.uncovered_reference_deviations([cell])[0] == []
