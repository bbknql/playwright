"""The double of the class ``udp-carries-every-port`` (``_proxy_class_udp_every_port``): the datagrams it relays, the address a STUN server sees, the registry entry and the cell, judged against retail through the same double.

* The decisions: ``udp_forwards`` is True for a datagram to any port of an IPv4 literal or of a name (the three ports of the catalogue and others) and False for an IPv6 literal; the double overrides that and nothing else.
* The wire: the ASSOCIATE is accepted (reply 0, a relay address); a datagram to the lab's STUN on each of three ports (the ports of the lab's STUN are the system's here, a test never binds 3478 or 443) is relayed, answered and
  delivered; a datagram to an IPv6 literal is dropped by the class and recorded; the address the STUN reports is the address the TCP side reports for the same client (the plain listener at the echoes), both read through the double.
* The registry: the entry has the module, is not pending and has no ``sometimes``. The cell goes through the SOCKS5 road with the exit policy ``v4`` and ``udp`` ``both`` and is judged against retail through the same double.
* The cell reads every port of the class: ours is launched with the lab's STUN over IPv4 at 3478, 19302 and 443 (``Cell.exit_stun_ports``), on both systems and any engine, and ``rule_fired`` says which of the three ports a log of the double carried nothing toward;
  the leg of retail sends none (``LEGS_WITHOUT_THE_REQUEST``), which the workload and the code of the executor say.

No test waits for a time, reads a clock or asserts a number of seconds: a test that has to know the proxy did something is told by an event or by a datagram that comes back, with a dead-man bound that is never a pace. Loopback only.
"""
from __future__ import annotations

import contextlib
import dataclasses
import os
import socket
import struct
import threading
from typing import Any, Dict, Iterator, Tuple

import pytest

import _dualstack_matrix as m
import _dualstack_proxies as px
import _dualstack_services as services
import _proxy_class_udp_every_port as every
import _proxy_classes as pc
from test_dualstack_services import LOOP4, LOOP6, Running, _need_ipv6_loopback, read_xor_mapped
from test_proxy_class_udp_associate import DEAD_MAN, associate, connect, records_of, running

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def lab_stun(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Tuple[Running, Tuple[int, ...]]]:
    """The services of the unit tests with the STUN at three UDP ports of the loopback (the plan of the lab has 3478, 19302 and 443) and the plain listener at the echoes. The ports are asked of the system by the bind itself (port 0) and read
    back from ``stun_fixed_<i>``: a number chosen first and bound later could be taken by another socket of the process in between (run 50772552120: ``Address already in use`` on 43457, held by the pytest process)."""
    _need_ipv6_loopback()
    plan = dataclasses.replace(services.loopback_plan(), stun_fixed=tuple((LOOP4, 0) for _port in every.PORTS), echo_plain=(LOOP4, LOOP6), echo_plain_port=0)
    group = services.Services(plan, tmp_path_factory.mktemp("udp-every-port"), namespace="unit")
    ports = group.start()
    try:
        numbers = tuple(ports["stun_fixed_%d" % index] for index in range(len(every.PORTS)))
        assert len(set(numbers)) == len(numbers), "three different ports: %s" % (numbers,)
        yield Running(group, ports, group.ca_bundle), numbers
    finally:
        leftovers = group.stop()
        assert leftovers == [], "threads of the services outlived their close: %s" % leftovers


def stun_through_the_relay(relay: Tuple[str, int], port: int) -> Tuple[str, int]:
    """One Binding request to ``LOOP4``:``port`` sent through the UDP relay of the proxy (the SOCKS5 UDP header, ATYP 1): the mapped address and port the answer reports."""
    transaction = os.urandom(12)
    request = b"\x00\x01\x00\x00" + b"\x21\x12\xa4\x42" + transaction
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    with contextlib.closing(client):
        client.bind((LOOP4, 0))
        client.settimeout(DEAD_MAN)
        client.sendto(b"\x00\x00\x00\x01" + socket.inet_aton(LOOP4) + struct.pack(">H", port) + request, relay)
        packet, _peer = client.recvfrom(65535)
    assert packet[:4] == b"\x00\x00\x00\x01" and socket.inet_ntoa(packet[4:8]) == LOOP4 and struct.unpack(">H", packet[8:10])[0] == port, "the answer comes back with the header of the server it came from"
    return read_xor_mapped(packet[10:], transaction)


def relay_of(answer: bytes) -> Tuple[str, int]:
    return socket.inet_ntoa(answer[4:8]), struct.unpack(">H", answer[8:10])[0]


def test_the_values_of_the_double_are_the_fields_of_its_catalogue_entry():
    """``request.ports`` [3478, 19302, 443]; ``double.parameters.udp_associate_reply`` ``REP=0 succeeded``."""
    assert every.PORTS == (3478, 19302, 443) == services.STUN_FIXED_PORTS and every.ACCEPTED_REPLY == 0
    assert every.KLASS == "udp-carries-every-port" and every.PROXY.__mro__[1] is px.Proxy


def test_a_datagram_to_any_port_of_an_ipv4_literal_or_a_name_is_relayed_and_one_to_an_ipv6_literal_is_not():
    with running(every.PROXY, klass=every.KLASS, udp=px.UDP_BOTH) as (proxy, _records):
        for port in every.PORTS + (1, 53, 8443, 65535):
            assert proxy.udp_forwards(LOOP4, port, 4) is True and proxy.udp_forwards("a.test", port, None) is True, port
            assert proxy.udp_forwards("::1", port, 6) is False, port
        assert proxy.decide_associate() is None, "the ASSOCIATE is the udp mode's: both accepts it and relays"


def test_the_proxy_of_the_module_overrides_the_datagrams_and_nothing_else_and_has_no_state():
    assert every.PROXY.__mro__[1] is px.Proxy
    assert [name for name in vars(every.PROXY) if not name.startswith("__")] == ["udp_forwards"]
    assert every.PROXY.reset_state is px.Proxy.reset_state


@pytest.mark.parametrize("index", [0, 1, 2])
def test_the_associate_is_accepted_and_a_datagram_to_the_stun_on_each_port_is_relayed_answered_and_delivered(lab_stun, index):
    _running, numbers = lab_stun
    number = numbers[index]
    delivered = threading.Semaphore(0)
    with running(every.PROXY, on_record=lambda r: delivered.release() if r.get("outcome") == px.DELIVERED else None, klass=every.KLASS, udp=px.UDP_BOTH) as (proxy, records):
        control, answer = associate(proxy)
        with contextlib.closing(control):
            assert answer[:2] == bytes((5, every.ACCEPTED_REPLY)) and answer[3] == 1, "REP 0 and a relay address"
            mapped = stun_through_the_relay(relay_of(answer), number)
            assert delivered.acquire(timeout=DEAD_MAN), "the proxy never delivered the answer"
    assert mapped[0] == LOOP4, "the address the STUN saw is the one the relay sent from"
    outcomes = [(r["outcome"], r["port"]) for r in records_of(records, "UDP")]
    assert (px.FORWARDED, number) in outcomes and (px.DELIVERED, number) in outcomes and all(o != px.DROPPED_CLASS for o, _p in outcomes), "the datagram went to the port and the answer came back from it"


def test_a_datagram_to_an_ipv6_literal_is_dropped_by_the_class_and_recorded_and_nothing_is_sent():
    dropped = threading.Semaphore(0)
    with running(every.PROXY, on_record=lambda r: dropped.release() if r.get("outcome") == px.DROPPED_CLASS else None, klass=every.KLASS, udp=px.UDP_BOTH) as (proxy, records):
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        control, answer = associate(proxy)
        with contextlib.closing(control), contextlib.closing(client):
            client.bind((LOOP4, 0))
            client.sendto(b"\x00\x00\x00\x04" + socket.inet_pton(socket.AF_INET6, "::1") + struct.pack(">H", every.PORTS[0]) + b"ping", relay_of(answer))
            assert dropped.acquire(timeout=DEAD_MAN), "the proxy never dropped the datagram"
    datagrams = records_of(records, "UDP")
    assert [(r["outcome"], r["port"], r["target_kind"]) for r in datagrams] == [(px.DROPPED_CLASS, every.PORTS[0], "lit6")]


def test_the_address_the_stun_sees_is_the_address_the_tcp_side_reports_for_the_same_client_both_read_through_the_double(lab_stun):
    running_services, numbers = lab_stun
    with running(every.PROXY, klass=every.KLASS, udp=px.UDP_BOTH) as (proxy, _records):
        control, answer = associate(proxy)
        with contextlib.closing(control):
            mapped, _port = stun_through_the_relay(relay_of(answer), numbers[0])
        tcp_client, reply = connect(proxy, running_services.ports[services.PLAIN_ECHO_SERVICE])
        with contextlib.closing(tcp_client):
            assert reply[:2] == b"\x05\x00"
            tcp_client.sendall(b"GET / HTTP/1.1\r\nHost: echo.test\r\nConnection: close\r\n\r\n")
            data = b""
            while True:
                chunk = tcp_client.recv(65536)
                if not chunk:
                    break
                data += chunk
    assert data.startswith(b"HTTP/1.1 200 ") and data.rsplit(b"\r\n\r\n", 1)[1].strip().decode("ascii") == mapped, "STUN and the echo, one through the relay and one through the tunnel, name the same address"


def test_the_registry_has_the_module_of_the_class_with_no_pending_and_no_sometimes_and_the_matrix_names_it():
    entry = pc.CLASSES[every.KLASS]
    assert entry.module == "_proxy_class_udp_every_port" and not entry.pending and not entry.note and not entry.sometimes, "every datagram of the census was answered (48 of 48)"
    assert pc.proxy_class(every.KLASS) is every.PROXY and pc.modules()["_proxy_class_udp_every_port"] == (every.KLASS,)
    assert "_proxy_class_udp_every_port" in m.CELL_MODULES and every.KLASS not in pc.pending_ids()


def test_the_cell_of_the_class_goes_through_a_socks5_road_with_an_exit_that_has_ipv4_only_and_a_relay_that_carries_udp_and_is_judged_against_retail_through_the_same_double():
    found = every.cells()
    assert [c.id for c in found] == [every.CELL_ID, every.NAMES_ONLY_CELL_ID] and found[0].workload == "dual-only" and found[0].checks == ("exit-asked",) and found[0].exit_stun_ports == every.PORTS
    cell = found[0]
    road = cell.road
    assert (road.kind, road.policy, road.udp, road.names_only, road.by_name, road.klass, road.where) == ("socks5", "v4", "both", False, False, every.KLASS, m.WHERE_PX)
    assert road.name == "socks5-both-v4-udp-carries-every-port" and cell.ref_outcome == m.Reference("clipx", "dual-only", road=road)
    family, udp_ref = m.road_references(road)
    assert udp_ref is None and cell.ref_family == m.Reference(family.net, "dual-only") == m.Reference("cli4", "dual-only") and cell.ref_udp is None, "a relay with udp both carries the families of the exit: no reference of the UDP of its own"
    assert cell.windows_home == "cli4" and every.CELL_ID in [c.id for c in m.cells_catalogue()]
    assert m.reference_deviations(cell) == [] and m.uncovered_reference_deviations([cell])[0] == []


def udp_record(port: int, outcome: str = px.FORWARDED, direction: str = "out", command: str = "UDP") -> Dict[str, Any]:
    """A record of the log of a double, as ``Proxy._udp_record`` writes it (the fields ``rule_fired`` reads)."""
    return {"command": command, "outcome": outcome, "direction": direction, "port": port, "target_kind": "lit4", "family": 4}


def the_cell() -> "m.Cell":
    return every.cells()[0]


@pytest.mark.parametrize("leg", ["ours", "retail"])
def test_the_rule_fired_when_the_relay_carried_a_datagram_toward_each_of_the_three_ports_and_says_nothing(leg):
    records = [udp_record(port) for port in every.PORTS] + [udp_record(3478), udp_record(443, px.DELIVERED, "in")]
    assert every.rule_fired(the_cell(), leg, records) is None


def missing_of(text: str) -> str:
    """The part of the text of ``rule_fired`` that names the ports the relay carried nothing toward."""
    return text.split(" (it carried")[0]


@pytest.mark.parametrize("port", every.PORTS)
def test_the_rule_did_not_fire_and_names_the_port_the_relay_carried_nothing_toward(port):
    text = every.rule_fired(the_cell(), "ours", [udp_record(p) for p in every.PORTS if p != port])
    assert text is not None and missing_of(text).endswith("toward port %d" % port) and "ours" in text
    assert all(str(other) not in missing_of(text) for other in every.PORTS if other != port), "only the missing port is named as missing"


def test_a_datagram_the_class_dropped_one_only_delivered_back_a_record_of_another_command_and_an_empty_log_are_not_a_datagram_carried():
    cell = the_cell()
    empty = every.rule_fired(cell, "ours", [])
    assert empty is not None and all(str(port) in missing_of(empty) for port in every.PORTS) and empty.endswith("(it carried none)")
    noise = [udp_record(3478, px.DROPPED_CLASS), udp_record(19302, px.DELIVERED, "in"), udp_record(443, px.FORWARDED, "out", command="CONNECT"), udp_record(3478, px.DELIVERED)]
    text = every.rule_fired(cell, "ours", noise)
    assert text is not None and all(str(port) in missing_of(text) for port in every.PORTS)
    two = every.rule_fired(cell, "ours", [udp_record(3478), udp_record(19302)])
    assert two is not None and missing_of(two).endswith("toward port 443") and "3478" not in missing_of(two) and "19302" not in missing_of(two)


def test_the_rule_is_the_rule_of_this_cell_and_of_the_two_legs_only():
    with pytest.raises(ValueError):
        every.rule_fired(dataclasses.replace(the_cell(), id="another-cell"), "ours", [])
    with pytest.raises(ValueError):
        every.rule_fired(the_cell(), "third", [])


def test_the_leg_that_sends_no_datagram_is_retail_and_the_workload_and_the_executor_say_so():
    """No WebRTC in the workload (``measure_webrtc`` runs only for a case that has one, ``_dualstack_cells``) and no visit looking for HTTP/3 (``h3_visits`` 0; ``quic_road`` false for a reference with a road)."""
    assert set(every.LEGS_WITHOUT_THE_REQUEST) == {every.CELL_ID, every.NAMES_ONLY_CELL_ID} and set(every.LEGS_WITHOUT_THE_REQUEST[every.CELL_ID]) == {"retail"} and every.LEGS_WITHOUT_THE_REQUEST[every.CELL_ID]["retail"].strip()
    cell = the_cell()
    assert m.WORKLOADS[cell.workload]["webrtc"] is None and m.WORKLOADS[cell.workload]["h3_visits"] == 0
    assert cell.ref_outcome is not None and m.quic_road(cell.ref_outcome) is False and m.extra_visits(cell.workload, cell.ref_outcome) == 0
    case = m.build_reference_case(cell.ref_outcome, m.Ports(1, 443, 2, 3, {cell.road.name: ("127.0.0.1", 4)}, 5, 6), "ca.pem")
    assert case.get("webrtc") is None and case["h3_visits"] == 0 and "udp_stun" not in case


@pytest.mark.parametrize("platform", ["linux", "windows"])
@pytest.mark.parametrize("engine", [73, 74])
def test_ours_is_launched_with_the_lab_stun_over_ipv4_at_every_port_of_the_class_on_both_systems_and_no_ipv6_entry(platform, engine):
    """``request.ports`` of the catalogue; no IPv6 entry because the class has none (its IPv6 STUN target never answers, its exit has no IPv6)."""
    cell = the_cell()
    case = m.build_case(cell, m.Ports(1, 443, 2, 3, {cell.road.name: ("127.0.0.1", 4)}, 5, 6), "ca.pem", "geoip.mmdb", engine=engine, platform=platform)
    assert case["udp_stun"] == ["%s:%d" % (services.STUN4, port) for port in (3478, 19302, 443)]
    assert not any(entry.startswith("[") for entry in case["udp_stun"])
