"""The plain servers of the dual-stack lab tell each connection they accept to the lab's DNS, and a lab error names what released (or did not release) the held HTTPS answer.

The run 50727996117 (job 156549856577, ``e2e-plain-http-connect-refused``) read ``lab error: retail was outside the conditions of the lab`` for a plain cell: retail read IPv4 where the lab declared IPv6. The network of the lab
(``_dualstack_latency``) holds the negative answer to the HTTPS question of a name until the site accepts a connection of its client; the plain servers (the echo of ``run_plain`` and ``PlainSiteServer``) did not write the accept,
so the held answer was released by the guard (10 s), not by the event, and the order the lab declared was not the one the browser met. What is held:

* ``EchoServer`` with ``Accepts`` writes one accept in the channel of the network for each connection (the client the source is taken for and the family), and with none writes nothing and serves as before;
* ``PlainSiteServer`` (``plain``, ``plain-page`` and ``page-80`` of :class:`Services`) writes it into the channel of the network of its ``Services`` (``latency``), and a ``Services`` without a network has none;
* ``dns_answers_text`` (the text of the lab error) has the HTTPS record of the name too, with how long the lab held it and what released it (``released_on``), so the next error of this kind says it at once.

Needs the IPv6 loopback: without it the tests FAIL and say so. Loopback only.
"""
from __future__ import annotations

import dataclasses
import http.client
import socket
import threading
import time
from pathlib import Path
from typing import Any, Dict

import pytest

import _dualstack_echo as echo
import _dualstack_lab as lab
import _dualstack_latency as latency
import _dualstack_matrix as matrix
import _dualstack_services as services
from test_dualstack_services import DEAD_MAN, LOOP4, LOOP6, _need_ipv6_loopback

pytestmark = pytest.mark.unit


def wait_for(count, expected: int) -> int:
    """The accept is told by the worker of the server, a moment after the client's connect returns: waits for it, bounded."""
    deadline = time.monotonic() + DEAD_MAN
    while count() < expected and time.monotonic() < deadline:
        time.sleep(0.01)
    return count()


def test_the_echo_tells_each_connection_it_accepts_to_the_channel_of_the_network(tmp_path: Path):
    _need_ipv6_loopback()
    accepts = latency.Accepts(tmp_path / latency.PROFILE_FILE)
    server = echo.EchoServer(0, None, accepts)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = lab.client_of_source(LOOP6)
        for _ in range(2):
            with socket.create_connection((LOOP6, server.server_address[1]), timeout=DEAD_MAN):
                pass
        assert wait_for(lambda: accepts.count(client, 6), 2) == 2, "each connection of the client over IPv6 is one byte of the channel"
        assert accepts.count(client, 4) == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(DEAD_MAN)


def test_the_echo_without_a_channel_tells_nobody_and_serves(tmp_path: Path):
    _need_ipv6_loopback()
    server = echo.EchoServer(0, None)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection(LOOP6, server.server_address[1], timeout=DEAD_MAN)
        connection.request("GET", "/family")
        response = connection.getresponse()
        assert (response.status, response.read()) == (200, b'{"family": 6}')
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(DEAD_MAN)


@pytest.mark.parametrize("name", ["plain", "plain-page"])
def test_the_plain_site_tells_each_connection_it_accepts_to_the_channel_of_the_network(tmp_path: Path, name: str):
    _need_ipv6_loopback()
    network = latency.Profile(tmp_path / latency.PROFILE_FILE)
    group = services.Services(services.loopback_plan(), tmp_path / "out", namespace="unit", latency=network)
    ports = group.start()
    try:
        assert name in ports
        for address, family in ((LOOP4, 4), (LOOP6, 6)):
            with socket.create_connection((address, ports[name]), timeout=DEAD_MAN):
                pass
            assert wait_for(lambda address=address, family=family: network.accepts.count(lab.client_of_source(address), family), 1) == 1, "the %s accept at %s is in the channel" % (name, address)
    finally:
        leftovers = group.stop()
        assert leftovers == [], "threads of the services outlived their close: %s" % leftovers


def test_a_group_of_services_without_a_network_has_no_channel(tmp_path: Path):
    group = services.Services(services.loopback_plan(), tmp_path / "out", namespace="unit")
    assert group._accepts_of_the_network() is None


def test_the_text_of_the_lab_error_has_the_https_record_with_what_released_it():
    log: list[Dict[str, Any]] = [
        {"name": "dual.test", "type": "A", "arrived_wall": 100.000, "sent_wall": 100.018, "held": 0.0},
        {"name": "dual.test", "type": "AAAA", "arrived_wall": 100.001, "sent_wall": 100.002, "held": 0.0},
        {"name": "_443._https.dual.test", "type": "HTTPS", "arrived_wall": 100.002, "sent_wall": 110.002, "held": 10.0, "released_on": "guard"},
        {"name": "other.test", "type": "HTTPS", "arrived_wall": 100.003, "sent_wall": 100.004, "held": 0.0, "released_on": "accept"},
    ]
    text = matrix.dns_answers_text(log, "dual.test")
    assert "A asked at +0 ms, answered after 18 ms, held 0 ms; AAAA asked at +1 ms, answered after 1 ms, held 0 ms" in text, "the part about A and AAAA is as it was"
    assert "HTTPS asked at +2 ms, answered after 10000 ms, held 10000 ms, released_on guard" in text, text
    assert "other.test" not in text and text.count("HTTPS") == 1, "only the HTTPS record of the name"
    accept = [dict(log[2], released_on="accept", held=0.0, sent_wall=100.003)]
    assert "released_on accept" in matrix.dns_answers_text(log[:2] + accept, "dual.test")
