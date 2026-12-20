"""The double of the class ``rewrites-request-headers-absolute-form`` (``_proxy_class_rewrites_headers``): what it does to a request of the absolute form and to a CONNECT, the registry entry and the cell, judged against retail through the same double.

* The values: the form of the request the site gets (the origin), the headers the census sent, the ones the double does not forward, the port of the page.
* The headers: the lines of a request of the absolute form go to the site in the order of their names, with no ``Proxy-Authorization`` and no ``Proxy-*`` line, and with the ``Connection`` of the proxy (``close``) after them in the place of the browser's; the request line is the one of the origin.
  This is read on the wire: the double is started for real and a site on loopback keeps the bytes it was sent.
* A CONNECT is carried as it is: to port 80 and to any other port it is served at once, and the bytes written inside the tunnel reach the site as they were written, in the order they were written.
* The registry: the module, not pending, with its ``sometimes`` and off the path of the release; the proxy overrides ``request_headers`` and nothing else, and keeps no state.
* The rule: in the leg of retail a request of the absolute form to the page that was served; in the leg of ours that or a CONNECT to the page that was carried as it is; the core's own tunnel to an echo is not the page.
* The cell goes through the HTTP road of the class with the exit policy ``v4first``, with the workload ``plain-80``, and is judged against retail through the same double (the signatures it declares are held in ``test_the_http_page_on_port_80_is_read_at_the_proxy_and_at_the_site.py``).

No test waits for a time, reads a clock or asserts a number of seconds. Loopback only (the IPv4 one).
"""
from __future__ import annotations

import contextlib
import socket
from typing import Any, Dict, List, Tuple

import pytest

import _dualstack_matrix as m
import _dualstack_proxies as px
import _proxy_class_rewrites_headers as rw
import _proxy_classes as pc
from test_proxy_classes import DEAD_MAN, LOOP4, decisions, listening, read_all, read_n, running

pytestmark = pytest.mark.unit

PATH = "/family?v=1"
#: The values of the headers a browser sends, one for each name of the census's list: what the double is given. ``Proxy-Authorization`` is the one of a proxy that wants credentials, which the lab's roads do not have.
VALUES = {"Host": "dual.test", "User-Agent": "Mozilla/5.0", "Accept": "text/html", "Accept-Language": "en-US,en;q=0.5", "Accept-Encoding": "gzip, deflate", "Connection": "keep-alive",
          "Upgrade-Insecure-Requests": "1", "Priority": "u=0, i", "Proxy-Authorization": "Basic dXNlcjpwYXNz"}
SENT = [(name, VALUES[name]) for name in rw.HEADERS_SENT]


def head_of(target: str, lines: List[Tuple[str, str]]) -> bytes:
    return ("GET %s HTTP/1.1\r\n%s\r\n" % (target, "".join("%s: %s\r\n" % pair for pair in lines))).encode("latin-1")


def site_head(site: socket.socket, written: bytes) -> Tuple[bytes, Any]:
    """What a site on loopback reads of a connection the proxy opens after ``written`` was sent to it: the bytes of the head of the request, and the proxy's socket (answered with an empty 200 and closed by the caller)."""
    peer, _ = site.accept()
    peer.settimeout(DEAD_MAN)
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = peer.recv(4096)
        if not chunk:
            break
        data += chunk
    return data.split(b"\r\n\r\n", 1)[0], peer


def lines_of(head: bytes) -> Tuple[str, List[Tuple[str, str]]]:
    request, *rest = head.decode("latin-1").split("\r\n")
    return request, [(k, v.strip()) for k, _, v in (line.partition(":") for line in rest)]


def test_the_values_of_the_double_are_the_fields_of_its_catalogue_entry():
    """``response.constant_in_every_probe.request_form_seen_by_site`` ["origin"]; ``request.headers_sent``; ``request.ports`` [80]."""
    assert rw.FORM_SEEN_BY_SITE == "origin" and rw.PORT == 80 and rw.KLASS == "rewrites-request-headers-absolute-form" and rw.PROXY.__mro__[1] is px.Proxy
    assert rw.HEADERS_SENT == ("Host", "User-Agent", "Accept", "Accept-Language", "Accept-Encoding", "Connection", "Upgrade-Insecure-Requests", "Priority", "Proxy-Authorization")
    assert rw.NOT_FORWARDED == ("Proxy-Authorization", "Connection") and set(rw.NOT_FORWARDED) <= set(rw.HEADERS_SENT)


def test_the_lines_of_a_request_are_written_in_the_order_of_their_names_and_a_name_written_twice_keeps_its_order():
    lines = [("b", "1"), ("A", "2"), ("c", "3"), ("a", "4"), ("B", "5")]
    assert rw.reordered(lines) == [("A", "2"), ("a", "4"), ("b", "1"), ("B", "5"), ("c", "3")], "by the name in lower case, a stable sort"
    assert rw.reordered([]) == [] and rw.reordered(SENT) != SENT and sorted(rw.reordered(SENT)) == sorted(SENT), "the census's headers move and none is lost"
    assert [name for name, _v in rw.reordered(SENT)] == ["Accept", "Accept-Encoding", "Accept-Language", "Connection", "Host", "Priority", "Proxy-Authorization", "Upgrade-Insecure-Requests", "User-Agent"]


def test_the_double_gives_the_site_the_lines_in_the_order_of_their_names_without_proxy_authorization_or_the_browsers_connection():
    """The point ``request_headers`` of the double, given the headers of the census as the proxy splits them (the value keeps its leading blank)."""
    with running(rw.PROXY, px.HTTP) as (proxy, _records):
        given = proxy.request_headers("GET", "http://dual.test" + PATH, [(name, " " + value) for name, value in SENT])
    assert [name for name, _v in given] == ["Accept", "Accept-Encoding", "Accept-Language", "Host", "Priority", "Upgrade-Insecure-Requests", "User-Agent"], "no Proxy-Authorization, no Connection, the rest by name"
    assert dict(given) == {name: " " + VALUES[name] for name in VALUES if name not in rw.NOT_FORWARDED}, "every other line is passed with its value"
    with running(px.Proxy, px.HTTP) as (plain, _records):
        assert [name for name, _v in plain.request_headers("GET", "http://dual.test" + PATH, [(n, " " + v) for n, v in SENT])] == [n for n in rw.HEADERS_SENT if n not in rw.NOT_FORWARDED], "the plain proxy keeps the order of the browser"


def test_on_the_wire_the_site_reads_the_form_of_the_origin_with_the_lines_in_order_of_their_names_and_the_connection_of_the_proxy_last():
    with listening() as site, running(rw.PROXY, px.HTTP) as (proxy, records):
        client = socket.create_connection((LOOP4, proxy.port), timeout=DEAD_MAN)
        with contextlib.closing(client):
            sent = SENT + [("Proxy-Connection", "keep-alive")]
            client.sendall(head_of("http://dual.test:%d%s" % (site.getsockname()[1], PATH), sent))
            head, peer = site_head(site, b"")
            peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            peer.close()
            assert read_all(client).startswith(b"HTTP/1.1 200 OK")
    request, lines = lines_of(head)
    assert request == "GET /family?v=1 HTTP/1.1", "the form of the origin: the path and the query, no scheme and no host"
    names = [name for name, _v in lines]
    assert names == ["Accept", "Accept-Encoding", "Accept-Language", "Host", "Priority", "Upgrade-Insecure-Requests", "User-Agent", "Connection"], names
    assert dict(lines)["Connection"] == "close" and "Proxy-Authorization" not in names and "Proxy-Connection" not in names
    assert [(r["command"], r["form"], r["target"], r["outcome"]) for r in records] == [("GET", "absolute", "dual.test", px.OK)], "the record of the double is the one the cells read"


def test_a_connect_is_carried_as_it_is_to_port_80_and_to_any_other_port_and_what_is_written_inside_the_tunnel_reaches_the_site_as_it_was_written():
    with running(rw.PROXY, px.HTTP) as (proxy, _records):
        assert decisions(proxy, [(LOOP4, 80, 4), ("dual.test", 80, None), (LOOP4, 443, 4), ("dual.test", 443, None), (LOOP4, 8080, 4)]) == [px.SERVE_NOW] * 5
    assert {name for name in vars(rw.PROXY) if not name.startswith("__")} == {"request_headers"}, "it overrides request_headers and nothing else: decide_connect is the plain proxy's, and it keeps no state"
    assert rw.PROXY.reset_state is px.Proxy.reset_state and rw.PROXY.decide_connect is px.Proxy.decide_connect
    with listening() as site, running(rw.PROXY, px.HTTP) as (proxy, records):
        number = site.getsockname()[1]
        client = socket.create_connection((LOOP4, proxy.port), timeout=DEAD_MAN)
        with contextlib.closing(client):
            client.sendall(("CONNECT dual.test:%d HTTP/1.1\r\nHost: dual.test:%d\r\nProxy-Authorization: Basic x\r\n\r\n" % (number, number)).encode("ascii"))
            answer = b""
            while b"\r\n\r\n" not in answer:
                answer += client.recv(4096)
            assert answer.startswith(b"HTTP/1.1 200 ")
            written = head_of(PATH, [(name, VALUES[name]) for name in rw.HEADERS_SENT if name != "Proxy-Authorization"])
            client.sendall(written)
            peer, _ = site.accept()
            peer.settimeout(DEAD_MAN)
            received = read_n(peer, len(written))
            peer.close()
    assert received == written, "the tunnel changes nothing: the order of the browser, its Connection, as it wrote them"
    assert [(r["command"], r["form"], r["target"], r["port"], r["outcome"]) for r in records if r["command"] == "CONNECT"] == [("CONNECT", "connect", "dual.test", number, px.OK)]


def test_the_registry_has_the_module_of_the_class_with_its_sometimes_and_off_the_path_and_the_matrix_names_it():
    entry = pc.CLASSES[rw.KLASS]
    assert entry.module == "_proxy_class_rewrites_headers" and not entry.pending and not entry.due and not entry.path and not entry.reason and not entry.covered_by
    assert entry.sometimes.strip() and "Nothing is random" in entry.sometimes and "Via" in entry.sometimes, "the entry says what the double does of what some entries did"
    assert pc.proxy_class(rw.KLASS) is rw.PROXY and pc.modules()["_proxy_class_rewrites_headers"] == (rw.KLASS,)
    assert "_proxy_class_rewrites_headers" in m.CELL_MODULES and rw.KLASS not in pc.pending_ids()


def test_the_cell_goes_through_the_http_road_with_an_exit_that_has_both_families_and_is_judged_against_retail_through_the_same_double():
    found = rw.cells()
    assert [c.id for c in found] == [rw.CELL_ID] == ["rewrites-headers-page"]
    cell = found[0]
    road = cell.road
    assert (road.kind, road.policy, road.udp, road.names_only, road.by_name, road.klass, road.where) == ("http", "v4first", "none", False, False, rw.KLASS, m.WHERE_PX)
    assert (cell.workload, cell.executor, cell.checks) == (rw.WORKLOAD, m.EXECUTOR_PLAIN, ("exit-asked", m.ABSOLUTE_FORM_CHECK)) and rw.WORKLOAD in m.WORKLOADS
    assert cell.ref_outcome == m.retail_through(rw.WORKLOAD, road, m.EXECUTOR_PLAIN) and pc.check_cells("_proxy_class_rewrites_headers", list(found)) == list(found)
    assert rw.CELL_ID in [c.id for c in m.cells_catalogue()] and [c.id for c in m.cells_catalogue() if c.road is not None and c.road.klass == rw.KLASS] == [rw.CELL_ID]
    assert getattr(rw, "LEGS_WITHOUT_THE_REQUEST", {}) == {}, "both legs send the request the rule acts on"


def served(command: str, form: str, target: str, port: int = 80, outcome: str = px.OK) -> Dict[str, Any]:
    return {"proxy": "x", "command": command, "form": form, "target": target, "target_kind": "name", "port": port, "outcome": outcome}


def test_the_rule_is_a_request_of_the_page_that_the_double_served_in_the_form_each_leg_sends_it_and_says_what_was_missing_otherwise():
    cell = rw.cells()[0]
    name, address = m.lab.destination_host("dual"), str(m.lab.SITE4)
    rewritten, tunnel = served("GET", "absolute", name), served("CONNECT", "connect", name)
    assert rw.rule_fired(cell, "retail", [rewritten]) is None and rw.rule_fired(cell, "ours", [rewritten]) is None
    assert rw.rule_fired(cell, "ours", [tunnel]) is None and rw.rule_fired(cell, "ours", [served("CONNECT", "connect", address)]) is None and rw.rule_fired(cell, "ours", [served("GET", "absolute", "[%s]" % m.lab.SITE6)]) is None
    assert "no request of the page served in the retail leg" in rw.rule_fired(cell, "retail", [tunnel]), "retail owes the request in the absolute form, which the double rewrote: a tunnel proves nothing about the rewrite"
    for leg in ("ours", "retail"):
        for records, why in (([], "no record"), ([served("GET", "absolute", name, outcome="connect_failed")], "not served"), ([served("GET", "absolute", "echo.test")], "not the page"), ([served("GET", "absolute", name, port=8080)], "not port 80"),
                             ([served("CONNECT", "connect", "api64.ipify.org")], "the core's tunnel to an echo")):
            text = rw.rule_fired(cell, leg, records)
            assert text and leg in text and "no request of the page served" in text, (leg, why)
    with pytest.raises(ValueError, match="a leg is ours or retail"):
        rw.rule_fired(cell, "both", [])
