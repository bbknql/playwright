"""The double of the class ``http-525-after-about-ten-seconds`` (``_proxy_class_http525``): what it decides for each kind of CONNECT, the codes it writes on the wire and in its records, and the state it puts back.

* The decisions: an IPv4-only name and an IPv4 literal at port 80 are answered 525 after the wait of the entry; the first two IPv4 literals at port 443 are served after the two waits of the entry and the later ones
  are answered 525; an IPv6 literal and an IPv6-only name are answered 400; a name with both families, a name whose lookup fails, a name with no record and every other port are served at once.
* The wire and the records: the status the client reads and the ``scripted_reply`` record (the code and the order) of the 525 and of the 400, and a plain tunnel for what is served (the waits are put to zero here, so no test
  waits: the waits themselves are the constants of the module, read by the first test, and the decisions carry them).
* The count of the literals is put back by ``reset_state``, so the second run on the same process is answered as the first.
* The cell goes through the HTTP road of the class, with an exit that has IPv4 only, and is judged against retail through the same double.

No test waits for a time, reads a clock or asserts a number of seconds: the waits are asserted as the values the decisions carry, never as how long an answer took. Loopback only (the IPv4 one).
"""
from __future__ import annotations

import contextlib
import socket
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import pytest

import _dualstack_matrix as m
import _dualstack_proxies as px
import _proxy_class_http525 as http525
import _proxy_classes as pc
from test_proxy_classes import DEAD_MAN, LOOP4, decisions, listening

pytestmark = pytest.mark.unit

V4_ONLY, V6_ONLY, DUAL, NO_RECORD, FAILING = "v4only.test", "v6only.test", "dual.test", "nowhere.test", "fails.test"
SERVED = px.SERVE_NOW


def resolver(name: str) -> List[Tuple[int, str]]:
    """The lab's DNS as the double asks it: a name with IPv4 only, one with IPv6 only, one with both, one the zone has not, and one whose lookup fails."""
    if name == FAILING:
        raise OSError("the DNS server did not answer")
    return {V4_ONLY: [(4, LOOP4)], V6_ONLY: [(6, "::1")], DUAL: [(4, LOOP4), (6, "::1")]}.get(name, [])


@contextlib.contextmanager
def serving(on_record: Optional[Callable[[Dict[str, Any]], None]] = None) -> Iterator[Tuple[Any, List[Dict[str, Any]]]]:
    """The double started as the road makes it (HTTP, exit ``v4``), on the IPv4 loopback, with the resolver above; stopped when the block ends, with no thread left."""
    records: List[Dict[str, Any]] = []

    def log(record: Dict[str, Any]) -> None:
        records.append(record)
        if on_record is not None:
            on_record(record)

    config = px.ProxyConfig(name="unit-http525", kind=px.HTTP, host=LOOP4, port=0, policy=px.V4, klass=http525.KLASS)
    proxy = http525.PROXY(config, resolver, log)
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


def status_of(head: bytes) -> int:
    return int(head.split(b"\r\n", 1)[0].split(b" ")[1])


def test_the_waits_and_the_codes_of_the_double_are_the_values_of_its_catalogue_entry():
    """The values of ``classes/http-525-after-about-ten-seconds.json`` (``response.answers`` 525 after a median of 10341 ms, ``response.same_session_others`` 200 after 2181 and after 8223 ms,
    ``response.ipv6_family_in_all_sessions`` 400 after a median of 3245.5 ms, ``request.ports`` 80 and 443), read here as the numbers the module holds."""
    assert (http525.REFUSE_STATUS, http525.REFUSE_AFTER_MS) == (525, 10341)
    assert (http525.FIRST_OK_AFTER_MS, http525.SECOND_OK_AFTER_MS, http525.LITERAL_OK_PORT) == (2181, 8223, 443)
    assert (http525.V6_STATUS, http525.V6_AFTER_MS) == (400, 3246) and px.STATUS_REASONS[400] == "Bad Request"
    assert http525.PORTS == (80, 443)


def test_a_connect_to_a_name_is_answered_by_the_families_the_lab_dns_gives_it():
    """IPv4 only: 525 (ports 80 and 443). IPv6 only: 400. Both families, no record and a lookup that fails: served at once, as the plain proxy does."""
    refused, v6 = px.reply_after(525, 10341), px.reply_after(400, 3246)
    with serving() as (proxy, _records):
        assert decisions(proxy, [(V4_ONLY, 443, None), (V4_ONLY, 80, None)]) == [refused, refused]
        assert decisions(proxy, [(V6_ONLY, 443, None), (V6_ONLY, 80, None)]) == [v6, v6]
        assert decisions(proxy, [(DUAL, 443, None), (DUAL, 80, None), (NO_RECORD, 443, None), (FAILING, 443, None)]) == [SERVED] * 4, "the page, the hosts of the browser's services, an unknown name and a failed lookup are served"


def test_the_first_two_ipv4_literals_at_port_443_are_served_after_the_two_waits_and_every_other_ipv4_literal_is_answered_525():
    refused = px.reply_after(525, 10341)
    with serving() as (proxy, _records):
        assert decisions(proxy, [(LOOP4, 443, 4)] * 5) == [px.serve_after(2181), px.serve_after(8223), refused, refused, refused]
    with serving() as (proxy, _records):
        assert decisions(proxy, [(LOOP4, 80, 4), (LOOP4, 80, 4)]) == [refused, refused], "an IPv4 literal at port 80 is refused"
        assert decisions(proxy, [(LOOP4, 443, 4), (LOOP4, 80, 4), (LOOP4, 443, 4), (LOOP4, 443, 4)]) == [px.serve_after(2181), refused, px.serve_after(8223), refused], "a literal at port 80 is not one of the two that are served"
        assert decisions(proxy, [(V4_ONLY, 443, None), (DUAL, 443, None), (LOOP4, 443, 4)]) == [refused, SERVED, refused], "a name is no literal: the names do not take the count"


def test_an_ipv6_literal_is_answered_400_at_port_80_and_443_and_it_does_not_take_the_count_of_the_ipv4_literals():
    v6 = px.reply_after(400, 3246)
    with serving() as (proxy, _records):
        assert decisions(proxy, [("::1", 443, 6), ("::1", 80, 6), (LOOP4, 443, 4)]) == [v6, v6, px.serve_after(2181)]


def test_a_connect_to_any_other_port_is_served_at_once_whatever_the_destination():
    with serving() as (proxy, _records):
        sequence = [(host, 8443, family) for host, family in ((LOOP4, 4), ("::1", 6), (V4_ONLY, None), (V6_ONLY, None), (DUAL, None))] + [(LOOP4, 9, 4), (V4_ONLY, 8080, None)]
        assert decisions(proxy, sequence) == [SERVED] * len(sequence)
        assert decisions(proxy, [(LOOP4, 443, 4)]) == [px.serve_after(2181)], "a literal at another port did not take the count"


def test_the_double_puts_the_count_of_its_literals_back_with_reset_state():
    sequence = [(LOOP4, 443, 4)] * 3 + [(V4_ONLY, 443, None), (LOOP4, 80, 4)]
    with serving() as (proxy, _records):
        first = decisions(proxy, sequence)
        assert first[:2] == [px.serve_after(2181), px.serve_after(8223)] and first[2] == px.reply_after(525, 10341)
        assert decisions(proxy, sequence) != first, "without the reset the proxy remembers the literals it served"
        proxy.reset_state()
        assert decisions(proxy, sequence) == first
        proxy.reset_state()
        proxy.reset_state()
        assert decisions(proxy, sequence) == first, "a reset on a proxy that holds nothing changes nothing"


def test_the_status_on_the_wire_and_the_record_of_a_525_and_of_a_400_and_a_tunnel_for_what_is_served(monkeypatch):
    """The waits are put to zero so the test never waits; what it reads is the status the client gets, the record the proxy writes (the code and the order, not a time) and that nothing is dialled for a refusal."""
    for wait in ("REFUSE_AFTER_MS", "V6_AFTER_MS", "FIRST_OK_AFTER_MS", "SECOND_OK_AFTER_MS"):
        monkeypatch.setattr(http525, wait, 0)
    with listening() as site, serving() as (proxy, records):
        port = site.getsockname()[1]
        answers = []
        for target in ("%s:443" % V4_ONLY, "[::1]:80", "%s:80" % V6_ONLY, "%s:%d" % (DUAL, port)):
            client, head = connect(proxy, target)
            with contextlib.closing(client):
                answers.append(status_of(head))
                if answers[-1] == 200:
                    peer, _ = site.accept()
                    peer.close()
        assert answers == [525, 400, 400, 200]
        scripted = [(r["code"], r["order"]) for r in records if r["outcome"] == px.SCRIPTED_REPLY]
        assert scripted == [(525, 1), (400, 2), (400, 3)], "the 525 and the two 400 are records of an answer of the class, in the order the CONNECTs came"
        assert [r["target"] for r in records if r["outcome"] == px.SCRIPTED_REPLY and r["code"] == 525] == [V4_ONLY]
        assert [r["outcome"] for r in records if r["command"] == "CONNECT"].count(px.OK) == 1, "only the tunnel to the name with both families was dialled"


def test_the_cell_of_the_class_goes_through_the_http_road_with_an_exit_that_has_ipv4_only_and_the_registry_names_its_module_and_its_rule():
    entry = pc.CLASSES[http525.KLASS]
    assert entry.module == "_proxy_class_http525" and not entry.pending and entry.sometimes.strip(), "the class has its module and says how a fixed rule stands for the sometimes of the real gateway"
    assert pc.proxy_class(http525.KLASS) is http525.PROXY and http525.PROXY.__mro__[1] is px.Proxy
    assert {name for name in vars(http525.PROXY) if not name.startswith("__")} == {"decide_connect", "reset_state", "_name_families"}, "it overrides decide_connect and reset_state, and keeps one helper"
    found = http525.cells()
    assert [c.id for c in found] == [http525.CELL_ID, http525.CONTEXT_CELL_ID] and found[0].workload == "dual-only" and found[0].checks == ("exit-asked",)
    road = found[0].road
    assert (road.kind, road.policy, road.udp, road.names_only, road.by_name, road.klass, road.where) == ("http", "v4", "none", False, False, http525.KLASS, m.WHERE_PX)
    assert found[0].ref_outcome == m.Reference("clipx", "dual-only", road=road)
    assert "_proxy_class_http525" in m.CELL_MODULES and http525.CELL_ID in [c.id for c in m.cells_catalogue()]


def test_the_cell_with_a_second_context_is_the_cell_of_the_class_with_a_context_on_the_same_road():
    first, second = http525.cells()
    assert (first.id, second.id) == ("http-525-late", "http-525-late-context") == (http525.CELL_ID, http525.CONTEXT_CELL_ID)
    assert first.contexts == () and len(second.contexts) == 1
    context = second.contexts[0]
    assert (context.name, context.road, context.destinations) == (m.SECOND_CONTEXT, second.road, tuple(m.reads_of(second.workload))) and second.road == first.road and second.road.klass == http525.KLASS
    assert second.ref_context_outcome is None and second.ref_outcome == first.ref_outcome and second.ref_outcome.road == second.road
    assert [f for f in second.__dataclass_fields__ if getattr(second, f) != getattr(first, f)] == ["id", "contexts"], "it differs from the cell of the class by its id and its context only"
    assert pc.check_cells("_proxy_class_http525", [first, second]) == [first, second]
    assert set(http525.LEGS_WITHOUT_THE_REQUEST) == {first.id, second.id} and all(set(legs) == {"retail"} for legs in http525.LEGS_WITHOUT_THE_REQUEST.values())
    assert {c.id for c in m.cells_catalogue()} >= {first.id, second.id}


def test_the_rule_of_the_class_reads_the_second_cell_as_the_first():
    first, second = http525.cells()
    records = [{"command": "CONNECT", "port": 443, "outcome": px.SCRIPTED_REPLY, "code": http525.REFUSE_STATUS, "delay_ms": http525.REFUSE_AFTER_MS}]
    assert http525.rule_fired(first, "ours", records) is None and http525.rule_fired(second, "ours", records) is None
    text = http525.rule_fired(second, "ours", [])
    assert text is not None and second.id in text
