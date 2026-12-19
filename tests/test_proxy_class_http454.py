"""The double of the class ``http-454-to-ipv6-literal`` (``_proxy_class_http454``): what it decides for each kind of CONNECT, what it writes on the wire and in its records, and that it keeps no state.

* The decisions: EVERY CONNECT to an IPv6 literal at port 80 or 443 is answered 454 after the wait of the entry, however many times it comes and however the literal is written; the lab's address of the page (its port is the
  system's pick and stands for the 443 of the page) is answered the same way; a name (even one with AAAA only), an IPv4 literal and every other port of another literal are served at once.
* The wire and the records: the status line the client reads (the one of the census, ``HTTP/1.1 454 status code 454``, with ``Content-Length: 0`` and ``Connection: close``, then the close), the ``scripted_reply``
  record (the code and the order), and a plain tunnel for what is served (the wait is put to zero here, so no test waits: the wait itself is the constant of the module, read by the first test, and the decision carries it).
* The double keeps no state: it has no ``reset_state`` of its own, and the same sequence is answered the same way again.
* The cell goes through the HTTP road of the class, with the policy ``v6first``, and is judged against retail through the same double.

No test waits for a time, reads a clock or asserts a number of seconds: the wait is asserted as the value the decision carries, never as how long an answer took. Loopback only (the IPv4 one).
"""
from __future__ import annotations

import contextlib
import socket
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import pytest

import _dualstack_lab as lab
import _dualstack_matrix as m
import _dualstack_proxies as px
import _proxy_class_http454 as http454
import _proxy_classes as pc
from test_proxy_classes import DEAD_MAN, LOOP4, decisions, listening

pytestmark = pytest.mark.unit

DUAL, V6_ONLY = "dual.test", "v6only.test"
SERVED = px.SERVE_NOW
REFUSED = px.reply_after(454, 1217)
V6_A, V6_B = "2001:db8::1", "2001:db8::2"


def resolver(name: str) -> List[Tuple[int, str]]:
    """The lab's DNS as the double asks it: a name the site answers at the IPv4 loopback (the one that is tunnelled) and a name with IPv6 only (never dialled: the decisions only)."""
    return {DUAL: [(4, LOOP4)], V6_ONLY: [(6, "::1")]}.get(name, [])


@contextlib.contextmanager
def serving(on_record: Optional[Callable[[Dict[str, Any]], None]] = None) -> Iterator[Tuple[Any, List[Dict[str, Any]]]]:
    """The double started as the road makes it (HTTP, exit ``v6first``), on the IPv4 loopback, with the resolver above; stopped when the block ends, with no thread left."""
    records: List[Dict[str, Any]] = []

    def log(record: Dict[str, Any]) -> None:
        records.append(record)
        if on_record is not None:
            on_record(record)

    config = px.ProxyConfig(name="unit-http454", kind=px.HTTP, host=LOOP4, port=0, policy=px.V6FIRST, klass=http454.KLASS)
    proxy = http454.PROXY(config, resolver, log)
    proxy.start()
    try:
        yield proxy, records
    finally:
        survivors = proxy.stop()
    assert survivors == [], "threads of the proxy outlived its close: %s" % survivors


def connect(proxy: Any, target: str) -> Tuple[socket.socket, bytes]:
    """A CONNECT to ``target`` (``host:port``) through ``proxy`` (HTTP/1.1): the client socket and the head of the answer."""
    client = socket.create_connection((LOOP4, proxy.port), timeout=DEAD_MAN)
    client.sendall(("CONNECT %s HTTP/1.1\r\nHost: %s\r\n\r\n" % (target, target)).encode("ascii"))
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = client.recv(4096)
        if not chunk:
            break
        head += chunk
    return client, head


def test_the_status_the_wait_and_the_ports_of_the_double_are_the_values_of_its_catalogue_entry():
    """The values of ``classes/http-454-to-ipv6-literal.json`` (``response.refuses.status`` 454, ``response.refuses.transparent_run.after_ms.median`` 1217 ms, ``request.ports`` 443 and 80, the status line of the census
    ``HTTP/1.1 454 status code 454``), read here as the numbers and the phrase the module and the proxy hold."""
    assert (http454.REPLY_STATUS, http454.REPLY_AFTER_MS) == (454, 1217) and http454.PORTS == (80, 443)
    assert px.STATUS_REASONS[454] == "status code 454"


def test_every_connect_to_an_ipv6_literal_at_a_port_of_the_class_is_answered_454_each_time_and_the_page_of_the_lab_is_one_of_them():
    with serving() as (proxy, _records):
        assert decisions(proxy, [(V6_A, 443, 6), (V6_A, 443, 6), (V6_A, 80, 6), (V6_A, 80, 6), (V6_B, 443, 6), (V6_A, 443, 6), (V6_B, 80, 6)]) == [REFUSED] * 7, "every CONNECT, the first and the later ones, at 80 and at 443"
        assert decisions(proxy, [("2001:db8::1", 443, 6), ("2001:0db8:0:0:0:0:0:1", 443, 6), ("2001:DB8::1", 443, 6)]) == [REFUSED] * 3, "one literal written three ways is one literal, refused every time"
        assert decisions(proxy, [(lab.SITE6, 40000, 6), (lab.SITE6, 51234, 6), (lab.SITE6.upper(), 40000, 6)]) == [REFUSED] * 3, "the lab's address of the page, at the port the system picked, stands for the 443 of the page"


def test_a_connect_to_a_name_to_an_ipv4_literal_or_to_another_port_of_another_literal_is_served_at_once():
    with serving() as (proxy, _records):
        sequence = [(DUAL, 443, None), (V6_ONLY, 443, None), (V6_ONLY, 80, None), (LOOP4, 443, 4), (LOOP4, 80, 4), (lab.SITE4, 40000, 4), (V6_A, 8443, 6), (V6_A, 9, 6), (DUAL, 80, None), (lab.NAMES["dual"], 40000, None)]
        assert decisions(proxy, sequence) == [SERVED] * len(sequence), "names (the AAAA-only one too), IPv4 literals (the lab's address of the page too) and the other ports of an IPv6 literal that is not the page are served"
        assert decisions(proxy, [(V6_A, 443, 6)]) == [REFUSED], "nothing above changed what an IPv6 literal is answered"


def test_the_double_keeps_no_state_and_answers_the_same_sequence_the_same_way_every_time():
    sequence = [(V6_A, 443, 6), (V6_A, 443, 6), (V6_B, 80, 6), (DUAL, 443, None), (LOOP4, 443, 4), (V6_A, 8443, 6)]
    expected = [REFUSED, REFUSED, REFUSED, SERVED, SERVED, SERVED]
    assert "reset_state" not in vars(http454.PROXY) and http454.PROXY.reset_state is px.Proxy.reset_state, "the double has no state to put back"
    with serving() as (proxy, _records):
        assert [decisions(proxy, sequence) for _ in range(3)] == [expected] * 3
        proxy.begin_run()
        assert decisions(proxy, sequence) == expected, "a new run is answered as the others"
    with serving() as (other, _records):
        assert decisions(other, sequence) == expected, "a new instance is answered as the one that had been asked"


def test_the_status_line_on_the_wire_and_the_record_of_a_454_and_a_tunnel_for_what_is_served(monkeypatch):
    """The wait is put to zero so the test never waits; what it reads is the head the client gets (the status line of the census, no body, the close), the record the proxy writes (the code and the order, not a time) and
    that nothing is dialled for a refusal."""
    monkeypatch.setattr(http454, "REPLY_AFTER_MS", 0)
    with listening() as site, serving() as (proxy, records):
        port = site.getsockname()[1]
        heads = []
        for target in ("[::1]:443", "[::1]:80", "%s:%d" % (DUAL, port)):
            client, head = connect(proxy, target)
            with contextlib.closing(client):
                heads.append(head)
                if head.startswith(b"HTTP/1.1 200"):
                    peer, _ = site.accept()
                    peer.close()
                else:
                    assert client.recv(4096) == b"", "the proxy closes after a refusal"
        refusal = b"HTTP/1.1 454 status code 454\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        assert heads[:2] == [refusal, refusal] and heads[2].startswith(b"HTTP/1.1 200")
        scripted = [(r["code"], r["order"]) for r in records if r["outcome"] == px.SCRIPTED_REPLY]
        assert scripted == [(454, 1), (454, 2)], "the two 454 are records of an answer of the class, in the order the CONNECTs came"
        assert [r["outcome"] for r in records if r["command"] == "CONNECT"].count(px.OK) == 1, "only the tunnel to the name was dialled"


def test_the_cell_of_the_class_goes_through_the_http_road_with_an_exit_that_has_both_families_and_the_registry_names_its_module_and_its_rule():
    entry = pc.CLASSES[http454.KLASS]
    assert entry.module == "_proxy_class_http454" and not entry.pending and not entry.note and entry.sometimes.strip(), "the class has its module and says how a fixed rule stands for the sometimes of the real gateway"
    assert pc.proxy_class(http454.KLASS) is http454.PROXY and http454.PROXY.__mro__[1] is px.Proxy
    assert {name for name in vars(http454.PROXY) if not name.startswith("__")} == {"decide_connect"}, "it overrides decide_connect and nothing else"
    found = http454.cells()
    assert [c.id for c in found] == [http454.CELL_ID] and found[0].workload == "dual-only" and found[0].checks == ("exit-asked",)
    road = found[0].road
    assert (road.kind, road.policy, road.udp, road.names_only, road.by_name, road.klass, road.where) == ("http", "v6first", "none", False, False, http454.KLASS, m.WHERE_PX)
    assert found[0].ref_outcome == m.Reference("clipx", "dual-only", road=road)
    assert "_proxy_class_http454" in m.CELL_MODULES and http454.CELL_ID in [c.id for c in m.cells_catalogue()]
