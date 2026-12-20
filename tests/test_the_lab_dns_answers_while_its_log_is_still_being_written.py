"""The DNS of the dual-stack lab answers a query without waiting for the write of any record.

The record of a query used to be written, and flushed under a lock, BEFORE the answer was built, by the one thread that serves a socket: an AAAA that arrived right behind an A waited for the
disk write of the A. On a loaded Windows runner that made the AAAA answer about 28 ms late, a retail Firefox went IPv4 by Happy Eyeballs, and the matrix judged the cell red. A browser
reads the answer time of a lab DNS (the order in which A and AAAA come back is what Happy Eyeballs decides on), so the answer path must have no disk and no shared lock.

What is held:

* with a log sink that is blocked, an A and an AAAA sent back to back are both answered (the first test uses nothing but the constructor, ``start``, the port and ``stop``);
* when the sink is released and the server flushed, each record has the fields it always had plus when the packet was read and when its answer was sent, and the sink saw the records in the order the queries came;
* ``stop`` returns with every record passed to the sink;
* a ``_dualstack_dns.py serve`` child answers the line ``flush`` of its standard input with ``FLUSHED``, and then every query it answered is in its file (``lab.ServerProcess.flush``).
* the questions of a browser are told from none on Windows as on Linux. There the one adapter holds every address of the lab, so a question reaches the lab's DNS from an address that is the lab's own and no client of the plan
  (``lab.client_of_source`` says ``unknown``); the server of that lab is given the home it was built for (``--client``, ``lab.dns_argv``) and writes it in every record, and a reader of the questions for the name of the
  gateway (``_dualstack_matrix.gateway_questions``, ``names_asked_of_the_machine``) finds them. A log that holds no question of that client is still read as no question, never as an agreement.

None of them has a threshold of time: the sink is blocked on an event and the answers are awaited on the socket.
"""
from __future__ import annotations

import json
import socket
import struct
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pytest

import _dualstack_dns as dns
import _dualstack_lab as lab
import _dualstack_matrix as matrix
import _dualstack_services as services
from _doh_servers import QTYPE_A, QTYPE_AAAA, encode_query

pytestmark = pytest.mark.unit

LOOP4 = "127.0.0.1"
NAME = "dual.test"
ZONE = {NAME: {"A": ["192.0.2.1"], "AAAA": ["2001:db8::1"]}}
#: A server that never answers is cut here: a deadline for a failure message, never what a working wait waits for (the answers come as soon as they are sent).
NEVER_ANSWERED_S = 20.0
A_ID, AAAA_ID = 0x1111, 0x2222


def _question_type(message: bytes) -> int:
    """The type of the first question of a message (an answer echoes the question)."""
    at = 12
    while message[at]:
        at += 1 + message[at]
    return struct.unpack(">H", message[at + 1:at + 3])[0]


def _port(server: dns.ZoneServer) -> int:
    return server._sockets[0].getsockname()[1]      # the UDP socket is the first one made


def _udp_client() -> socket.socket:
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(NEVER_ANSWERED_S)
    return client


def _answers_to(client: socket.socket, count: int) -> List[Tuple[int, int]]:
    """``(id, type)`` of the answers that arrive, up to ``count``; fewer when the server has not answered by ``NEVER_ANSWERED_S``."""
    seen: List[Tuple[int, int]] = []
    while len(seen) < count:
        try:
            message = client.recvfrom(4096)[0]
        except socket.timeout:
            break
        seen.append((struct.unpack(">H", message[:2])[0], _question_type(message)))
    return seen


def test_an_aaaa_behind_an_a_is_answered_while_the_log_of_the_a_is_still_being_written():
    release = threading.Event()
    written: List[Dict[str, object]] = []

    def sink(record: Dict[str, object]) -> None:
        release.wait()      # the write of a record that does not end: the disk of a loaded runner
        written.append(record)

    server = dns.ZoneServer([LOOP4], 0, ZONE, sink, "unit")
    server.start()
    try:
        with _udp_client() as client:
            client.sendto(encode_query(NAME, QTYPE_A, A_ID), (LOOP4, _port(server)))
            client.sendto(encode_query(NAME, QTYPE_AAAA, AAAA_ID), (LOOP4, _port(server)))
            seen = _answers_to(client, 2)
        assert sorted(seen) == [(A_ID, QTYPE_A), (AAAA_ID, QTYPE_AAAA)], (
            "the DNS answered %d of the 2 queries (ids and types seen: %s) while the log sink was still blocked (released: %s, records written: %d): the answer waits for the log" % (
                len(seen), [("0x%04x" % ident, qtype) for ident, qtype in seen], release.is_set(), len(written)))
    finally:
        release.set()
        server.stop()


def _ask_in_turn(server: dns.ZoneServer, names: List[str]) -> None:
    """One A query for each name, each sent after the answer to the one before."""
    with _udp_client() as client:
        for index, name in enumerate(names):
            client.sendto(encode_query(name, QTYPE_A, index + 1), (LOOP4, _port(server)))
            assert _answers_to(client, 1) == [(index + 1, QTYPE_A)], "the DNS did not answer the query for %s" % name


def test_each_record_has_its_old_fields_and_when_the_packet_was_read_and_its_answer_sent_and_they_come_in_the_order_of_the_queries():
    release = threading.Event()
    written: List[Dict[str, object]] = []

    def sink(record: Dict[str, object]) -> None:
        release.wait()
        written.append(record)

    names = ["one.test", NAME, "three.test", "four.test", "five.test"]
    server = dns.ZoneServer([LOOP4], 0, ZONE, sink, "unit")
    server.start()
    try:
        _ask_in_turn(server, names)      # every answer is in hand and the sink has not taken a record
        assert written == [], "the sink was blocked and yet it has records: %s" % written
        release.set()
        server.flush()
        assert [r["name"] for r in written] == names, "the records are in the order of the queries: %s" % [r["name"] for r in written]
        for record in written:
            assert {"name", "type", "family", "client", "ns", "transport"} <= set(record), "a record has the fields it always had: %s" % sorted(record)
            assert (record["type"], record["family"], record["ns"], record["transport"]) == ("A", 4, "unit", "udp"), record
            assert {"arrived_mono", "arrived_wall", "sent_mono", "sent_wall"} <= set(record), "a record has when the packet was read and when its answer was sent: %s" % sorted(record)
            assert record["arrived_mono"] <= record["sent_mono"], "the packet is read before its answer is sent: %s" % record  # type: ignore[operator]
            assert isinstance(record["arrived_wall"], float) and isinstance(record["sent_wall"], float), "the wall clock times are numbers (the wall clock can step, so they are not ordered): %s" % record
        assert [r["arrived_mono"] for r in written] == sorted(r["arrived_mono"] for r in written), "the sink saw the records in the order the packets arrived"  # type: ignore[type-var]
    finally:
        release.set()
        server.stop()


def test_stop_returns_with_every_record_passed_to_the_sink():
    release = threading.Event()
    written: List[str] = []

    def sink(record: Dict[str, object]) -> None:
        release.wait()
        written.append(str(record["name"]))

    names = ["one.test", "two.test", "three.test"]
    server = dns.ZoneServer([LOOP4], 0, ZONE, sink, "unit")
    server.start()
    try:
        _ask_in_turn(server, names)
        assert written == [], "the sink was blocked and yet it has records: %s" % written
    finally:
        release.set()
        server.stop()
    assert written == names, "stop returned with %s of the records %s logged" % (written, names)


def test_the_serve_command_writes_every_query_it_answered_to_its_file_before_it_says_flushed(tmp_path: Path):
    log = tmp_path / "dns-log.jsonl"
    ports_file = tmp_path / "dns-ports.json"
    argv = [sys.executable, str(lab.DNS_SCRIPT), "serve", "--ns", "unit", "--log", str(log), "--port", "0", "--bind", LOOP4, "--ports-file", str(ports_file)]
    server = lab.ServerProcess("dns", argv, tmp_path, flushable=True)
    names = ["q%d.test" % n for n in range(20)]
    server.start()
    try:
        port = json.loads(ports_file.read_text(encoding="utf-8"))["ports"][LOOP4]["udp"]      # written by the server before it printed READY: the system's pick, no port chosen here
        with _udp_client() as client:
            for index, name in enumerate(names):
                client.sendto(encode_query(name, QTYPE_A, index + 1), (LOOP4, port))
                assert _answers_to(client, 1) == [(index + 1, QTYPE_A)], "the command did not answer the query for %s" % name
        server.flush()
        written = lab.read_jsonl(log)
        assert [r["name"] for r in written] == names, "after FLUSHED the file holds the %d queries answered, it holds %s" % (len(names), [r["name"] for r in written])
        assert all("sent_mono" in r for r in written), "and each record has the time its answer was sent: %s" % written[:1]
        server.flush()      # the barrier can be asked again, and by then the file is the same
        assert len(lab.read_jsonl(log)) == len(names)
    finally:
        server.stop()


HOME = "cli4"


def _ask_the_gateway(server: dns.ZoneServer) -> None:
    """An A and an AAAA for the name of the gateway, each sent after the answer to the one before."""
    with _udp_client() as client:
        for index, qtype in enumerate((QTYPE_A, QTYPE_AAAA)):
            client.sendto(encode_query(services.GATEWAY_HOST, qtype, index + 1), (LOOP4, _port(server)))
            assert _answers_to(client, 1) == [(index + 1, qtype)], "the DNS did not answer the type %d for %s" % (qtype, services.GATEWAY_HOST)


def _records_of_a_server(client: Optional[str]) -> List[Dict[str, object]]:
    """The records a server of the zone of the gateway writes for the two questions of ``_ask_the_gateway``, from a source that is the lab's own (here the loopback)."""
    written: List[Dict[str, object]] = []
    server = dns.ZoneServer([LOOP4], 0, services.gateway_zone(), written.append, "unit", client=client)
    server.start()
    try:
        _ask_the_gateway(server)
        server.flush()
    finally:
        server.stop()
    return written


def test_a_server_given_a_client_writes_it_in_every_record_and_the_source_the_socket_gave():
    records = _records_of_a_server(HOME)
    assert [(r["name"], r["type"], r["client"], r["source"]) for r in records] == [(services.GATEWAY_HOST, "A", HOME, LOOP4), (services.GATEWAY_HOST, "AAAA", HOME, LOOP4)], records


def test_a_server_given_no_client_names_one_from_the_source_and_a_source_of_no_client_is_unknown():
    records = _records_of_a_server(None)
    assert [(r["client"], r["source"]) for r in records] == [("unknown", LOOP4)] * 2, records


def test_the_questions_for_the_name_of_the_gateway_are_read_from_the_log_of_the_lab_of_windows_and_a_log_without_the_client_reads_none():
    run = matrix.RunData(record={}, dns_log=_records_of_a_server(HOME))
    found = matrix.gateway_questions(run, HOME)
    assert found is not None and matrix.questions_reading(found) == "A:1,AAAA:1", found
    assert matrix.names_asked_of_the_machine(run, HOME) == {services.GATEWAY_HOST}
    other = matrix.RunData(record={}, dns_log=_records_of_a_server(None))
    assert matrix.questions_reading(matrix.gateway_questions(other, HOME) or []) == matrix.UNMEASURED, "a question of no client of the plan is not the browser's: the reading stays unmeasured"
    assert matrix.names_asked_of_the_machine(other, HOME) == set()


def test_the_serve_command_given_a_client_writes_it_in_the_records_of_the_file(tmp_path: Path):
    log = tmp_path / "dns-log.jsonl"
    ports_file = tmp_path / "dns-ports.json"
    argv = [sys.executable, str(lab.DNS_SCRIPT), "serve", "--ns", "unit", "--log", str(log), "--port", "0", "--bind", LOOP4, "--ports-file", str(ports_file), "--client", HOME]
    server = lab.ServerProcess("dns", argv, tmp_path, flushable=True)
    server.start()
    try:
        port = json.loads(ports_file.read_text(encoding="utf-8"))["ports"][LOOP4]["udp"]
        with _udp_client() as client:
            client.sendto(encode_query(NAME, QTYPE_A, 1), (LOOP4, port))
            assert _answers_to(client, 1) == [(1, QTYPE_A)]
        server.flush()
        written = lab.read_jsonl(log)
        assert [(r["name"], r["client"]) for r in written] == [(NAME, HOME)], written
    finally:
        server.stop()


def test_the_dns_of_the_lab_of_windows_is_started_with_the_home_it_was_built_for_and_that_of_a_lab_of_linux_without():
    log = Path("dns-log.jsonl")
    argv = lab.dns_argv(lab.LABEL_ON_WINDOWS, log, families=(4,), client=HOME)
    assert argv[argv.index("--client") + 1] == HOME and argv[argv.index("--ns") + 1] == lab.LABEL_ON_WINDOWS, argv
    with pytest.raises(lab.LabError):
        lab.dns_argv(lab.LABEL_ON_WINDOWS, log)      # every question would read unknown
    assert "--client" not in lab.dns_argv(lab.server_ns(), log)
    with pytest.raises(lab.LabError):
        lab.dns_argv(lab.server_ns(), log, client=HOME)      # on Linux the client is read from the source
