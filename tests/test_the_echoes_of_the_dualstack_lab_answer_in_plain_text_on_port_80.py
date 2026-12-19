"""The plain-HTTP listener at the addresses of the echoes of the dual-stack lab (``_dualstack_services.PlainEchoServer``): the place a tunnel to port 80 of an echo host ends.

The core's probe of the tunnel to port 80 (``invisible_core._geo._connect_to_port_80``) opens a CONNECT to port 80 of the echo host it asks on 443, by the same name or address, and reads the status line of ``GET <path>``; a proxy of
the class ``accepts-connect-to-port-80`` accepts it, and without a listener the dial finds nothing and the double would read as a gateway that refuses port 80. What is held:

* the plan of the lab has the listener at the addresses of the echoes on port 80 and the plan of the unit tests has none (port 80 is not free on every machine), so the ports file of that plan has no ``echo-plain``;
* the listener answers 200 with the answer of the echoes (the address the client is taken for, ``ip=`` lines for ``/cdn-cgi/trace``), at each address, on IPv4 and IPv6, and the declared exit of the family when the lab declares one;
* its records have ``service`` ``echo-plain`` with the family, the host and the path, and the records of ``echo`` (what the cells read of the question of the exit on 443) hold nothing of it;
* the addresses it listens at are held by the lab as the echoes' are; every thread is gone after ``stop``.

Needs the IPv6 loopback: without it the tests FAIL and say so. Loopback only; no test binds port 80.
"""
from __future__ import annotations

import dataclasses
import http.client
from typing import Any, Dict, List, Tuple

import pytest

import _dualstack_lab as lab
import _dualstack_services as services
from test_dualstack_services import DEAD_MAN, LOOP4, LOOP6, Running, _need_ipv6_loopback, new_records

pytestmark = pytest.mark.unit

EXIT4 = lab.v4(203, 0, 113, 60)
EXIT6 = lab.v6(0x2001, 0xDB8, 0x651, 0x99, 0, 0, 0, 0x60)
HOST = sorted(services.ECHO_DNS_FAMILIES)[0]


def plan_with_plain_echo() -> services.Plan:
    """The plan of the unit tests with the listener at the loopbacks, on a port the system picks (the plan of the lab has port 80)."""
    return dataclasses.replace(services.loopback_plan(), echo_plain=(LOOP4, LOOP6), echo_plain_port=0)


@pytest.fixture(scope="module")
def running(tmp_path_factory: pytest.TempPathFactory):
    _need_ipv6_loopback()
    group = services.Services(plan_with_plain_echo(), tmp_path_factory.mktemp("echo-plain"), namespace="unit")
    ports = group.start()
    try:
        yield Running(group, ports, group.ca_bundle)
    finally:
        leftovers = group.stop()
        assert leftovers == [], "threads of the services outlived their close: %s" % leftovers


def get(address: str, port: int, target: str, host: str = HOST) -> Tuple[int, Dict[str, str], bytes]:
    """One plain GET of ``target`` to ``address``:``port`` with the Host of an echo: (status, headers, body)."""
    connection = http.client.HTTPConnection(address, port, timeout=DEAD_MAN)
    try:
        connection.request("GET", target, headers={"Host": host})
        response = connection.getresponse()
        return response.status, {k.lower(): v for k, v in response.getheaders()}, response.read()
    finally:
        connection.close()


def test_the_plan_of_the_lab_listens_at_the_addresses_of_the_echoes_on_port_80_and_the_plan_of_the_unit_tests_does_not():
    plan = services.default_plan()
    assert plan.echo_plain == plan.echo and plan.echo_plain and plan.echo_plain_port == services.HTTP_PORT == 80
    assert {services.ECHO4, services.ECHO6} <= set(plan.echo_plain), "the lab's own echo addresses are among them"
    held = {address for _family, address in services.addresses_to_hold()}
    assert set(plan.echo_plain) <= held, "the lab holds the addresses of the echoes, so it holds the ones of the listener"
    quiet = services.loopback_plan()
    assert quiet.echo_plain == () and quiet.echo_plain_port == 0
    assert services.default_plan(families=(4,)).echo_plain == tuple(a for a in plan.echo_plain if ":" not in a), "the home with IPv4 only binds no IPv6 address"


def test_the_ports_file_names_the_listener_only_when_the_plan_has_it(running):
    assert running.ports[services.PLAIN_ECHO_SERVICE] > 0 and services.PLAIN_ECHO_SERVICE == "echo-plain"
    assert running.ports[services.PLAIN_ECHO_SERVICE] != running.ports["echo"], "it is a listener of its own, not the TLS echo"


@pytest.mark.parametrize("address", [LOOP4, LOOP6])
def test_the_listener_answers_200_with_the_address_the_client_is_taken_for_at_each_address(running, address):
    status, headers, body = get(address, running.ports[services.PLAIN_ECHO_SERVICE], "/")
    assert (status, body) == (200, (address + "\n").encode("ascii")), "the echoes answer the source address as plain text: %s %r" % (status, body)
    assert headers["content-type"].startswith("text/plain") and headers["cache-control"] == "no-store"


@pytest.mark.parametrize("address", [LOOP4, LOOP6])
def test_the_listener_answers_the_trace_path_as_ip_lines_as_the_echoes_do(running, address):
    status, _headers, body = get(address, running.ports[services.PLAIN_ECHO_SERVICE], services.TRACE_PATH)
    assert (status, body) == (200, ("ip=%s\n" % address).encode("ascii"))


def test_the_answer_of_the_listener_is_the_answer_of_the_echoes_over_tls():
    assert services.echo_answer("/anything", "192.0.2.1") == (b"HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: 10\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n192.0.2.1\n")
    assert services.echo_answer(services.TRACE_PATH, "192.0.2.1").endswith(b"\r\n\r\nip=192.0.2.1\n")


def test_the_records_of_the_listener_are_its_own_and_the_records_of_the_echo_hold_nothing_of_it(running):
    before = len(running.records())
    get(LOOP6, running.ports[services.PLAIN_ECHO_SERVICE], services.TRACE_PATH + "?x=1", host=HOST)
    seen: List[Dict[str, Any]] = new_records(running, before)
    plain = [{k: v for k, v in r.items() if k not in ("seq", "ns")} for r in seen if r["service"] == services.PLAIN_ECHO_SERVICE]
    assert plain == [{"service": "echo-plain", "family": 6, "host": HOST, "path": services.TRACE_PATH, "client": lab.client_of_source(LOOP6)}]
    assert [r for r in seen if r["service"] == "echo"] == [], "the records of echo are the question of the exit on 443, and the probe of port 80 is not one of them"


def test_with_a_declared_exit_the_listener_answers_the_exit_of_the_family_of_the_client(tmp_path):
    _need_ipv6_loopback()
    group = services.Services(plan_with_plain_echo(), tmp_path / "declared", namespace="declared", declared_exits=services.parse_declared_exits(EXIT4, EXIT6))
    ports = group.start()
    try:
        assert get(LOOP4, ports[services.PLAIN_ECHO_SERVICE], "/")[2] == (EXIT4 + "\n").encode("ascii")
        assert get(LOOP6, ports[services.PLAIN_ECHO_SERVICE], "/")[2] == (EXIT6 + "\n").encode("ascii")
    finally:
        assert group.stop() == []
