"""The two defects of the cell ``e2-plain-http`` of the run 156705542031 (Windows), closed at the lab: ``retail was outside the conditions of the lab: the retail run cli46/plain read tcp.dual over IPv4 and the lab declared IPv6 for it``.

* A HELD ANSWER IS RELEASED BY ITS EVENT, NEVER BY A PACE. The lab's DNS (and its DoH) read the accepts of the site and the AAAA answers it sent by looking at them every ``POLL_SECONDS``; on Windows a wait that short is rounded up to the tick of the
  clock (15.6 ms), the A answer reached Happy Eyeballs up to 16 ms after the AAAA and the timer of 25 ms of the browser ran out between the two. Now the answer waits on a socket that the event itself wakes (the accept of the site, the AAAA that was
  sent, the close of the server); the one time left is the guard that stops a lab that blocks. Each test below takes away the pace the old code waited by (a pace of an hour) and the guard is long: an answer that does not come is a lab that still waits by
  a pace, and the test says it did not come.
* THE FAMILY OF AN ORDER IS CHECKED ON WHAT THE RUN DID. ``declared_family`` declares IPv6 for a network that says ``aaaa_first``, a condition nobody verified on the run: the plain run of retail has no Happy Eyeballs log. The lab's DNS log of the run
  says whether its A answer went out after its AAAA answer (``_dualstack_heorder.aaaa_sent_first``), and a run whose log does not say it is a lab error of its own.
"""
from __future__ import annotations

import socket
import struct
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_dns as dns  # noqa: E402
import _dualstack_heorder as he  # noqa: E402
import _dualstack_latency as latency  # noqa: E402
import _dualstack_matrix as m  # noqa: E402
import _dualstack_services as services  # noqa: E402
from test_dualstack_matrix_verdict import declared, fake_ports, lab_dns_rows, lab_errors_of, run, standard_record  # noqa: E402
from test_the_dualstack_lab_orders_its_answers_by_events import _Lab, raw_profile  # noqa: E402
from test_the_lab_network_holds_one_answer_of_a_name import BOTH, DEADLINE, Running, query  # noqa: E402

pytestmark = pytest.mark.unit

#: A guard that nothing in a test reaches: an answer is released by its event or the test fails at DEADLINE.
LONG_GUARD = 3600.0
#: The pace the old code waited by, taken away: an hour is a pace no event is waited for by.
NO_PACE = 3600.0


@pytest.fixture(autouse=True)
def the_lab_has_no_pace(monkeypatch):
    for module in (dns, latency, services):
        monkeypatch.setattr(module, "POLL_SECONDS", NO_PACE, raising=False)


# ---------------------------------------------------------------------------------------------------------------------------------------------- the answers are released by their event

def test_the_aaaa_that_waits_for_the_accept_goes_out_when_the_site_accepts_though_the_lab_has_no_pace(tmp_path):
    lab = _Lab(tmp_path)
    try:
        raw_profile(lab.profile, "AAAA", [BOTH], LONG_GUARD, False)
        lab.ask("AAAA", 1)
        lab.ask("A", 2)
        assert lab.answered() == 2, "the A is answered at once, the AAAA is held"
        lab.connect(4)
        assert lab.answered() == 1, "the AAAA waits for the event by a pace: the accept of the site does not wake it"
        lab.dns.flush()
        rows = {r["type"]: r for r in lab.records}
    finally:
        lab.close()
    assert rows["AAAA"].get("released_on") == "accept", rows


def test_the_a_that_waits_for_the_aaaa_goes_out_when_the_aaaa_was_sent_though_the_lab_has_no_pace(tmp_path):
    with Running(tmp_path, seconds=LONG_GUARD) as lab:
        raw_profile(lab.profile, None, [BOTH], LONG_GUARD, True)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(DEADLINE)
        try:
            sock.sendto(query(BOTH, "A", 1), ("127.0.0.1", lab.port))
            sock.sendto(query(BOTH, "AAAA", 2), ("127.0.0.1", lab.port))
            order = []
            for _ in range(2):
                try:
                    packet, _source = sock.recvfrom(4096)
                except socket.timeout:
                    pytest.fail("the A did not go out after the AAAA that was sent: the lab waits for its order by a pace (answers read: %s)" % order)
                order.append("A" if struct.unpack(">H", packet[:2])[0] == 1 else "AAAA")
        finally:
            sock.close()
        rows = lab.log()
    assert order == ["AAAA", "A"]
    a = next(r for r in rows if r["type"] == "A")
    assert a.get("order") == "after-aaaa" and a.get("order_guard_expired") is False, a


def wait_until_held(server: "dns.ZoneServer", when_nothing_is_held=None) -> None:
    """Returns when the server read the question and holds its answer (the answer waits on a ``Waiter`` of the server), or fails at DEADLINE. A question that is still in the socket when ``stop`` shuts it is a question the lab never read:
    it has no record, and the test that closes the server has nothing to look at. ``when_nothing_is_held`` is called once, at the first look that finds nothing held."""
    end = time.monotonic() + DEADLINE
    while time.monotonic() < end:
        with server._order_lock:
            if server._waiters:
                return
        if when_nothing_is_held is not None:
            when_nothing_is_held()
            when_nothing_is_held = None
        time.sleep(0.001)
    pytest.fail("the lab did not read the question and hold its answer within %.0f s" % DEADLINE)


@pytest.mark.parametrize("read_late", [False, True], ids=["read-at-once", "read-late"])
def test_the_a_that_waits_for_the_aaaa_goes_out_when_the_server_is_closed_and_says_so(tmp_path, monkeypatch, read_late):
    """The question is closed on only once the lab holds its answer: with a loop of the server that reads the datagram late (``read-late``, the case of a runner under load) the close came before the read and the row was not there (run 50820403378)."""
    reads = threading.Event()
    if read_late:
        begin = dns.ZoneServer._begin

        def late(self):
            reads.wait(DEADLINE)                    # the loop of the server reads the datagram only after the test looked once and found nothing held
            return begin(self)

        monkeypatch.setattr(dns.ZoneServer, "_begin", late)
    else:
        reads.set()
    with Running(tmp_path, seconds=LONG_GUARD) as lab:
        raw_profile(lab.profile, None, [BOTH], LONG_GUARD, True)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.sendto(query(BOTH, "A", 1), ("127.0.0.1", lab.port))
            wait_until_held(lab.server, reads.set)
        finally:
            sock.close()
        stopper = threading.Thread(target=lab.server.stop, daemon=True)
        stopper.start()
        stopper.join(DEADLINE)
        assert not stopper.is_alive(), "the close of the server waits for an answer by a pace"
        rows = lab.log()
    a = next(r for r in rows if r["type"] == "A")
    assert a.get("order") == "stopped", a


def test_the_doh_that_holds_an_answer_in_its_connection_releases_it_at_the_accept_and_at_its_close(tmp_path):
    lab = _Lab(tmp_path)
    try:
        accepts = lab.services.doh.lab_latency.accepts
        result: Dict[str, str] = {}
        waiting = threading.Thread(target=lambda: result.update(on=lab.services.doh._wait_released(lambda: accepts.count(None, 4) >= 1, LONG_GUARD)), daemon=True)
        waiting.start()
        lab.connect(4)
        waiting.join(DEADLINE)
        assert not waiting.is_alive(), "the answer of the DoH waits for the accept by a pace"
        assert result == {"on": "accept"}, result
        second: Dict[str, str] = {}
        closing = threading.Thread(target=lambda: second.update(on=lab.services.doh._wait_released(lambda: False, LONG_GUARD)), daemon=True)
        closing.start()
        lab.services.doh.close()
        closing.join(DEADLINE)
        assert not closing.is_alive(), "the close of the DoH waits for its answers by a pace"
        assert second == {"on": "stop"}, second
    finally:
        lab.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------- the order is declared where the run says it was kept

def test_the_log_of_a_run_says_the_order_was_kept_only_when_the_a_was_marked_and_sent_after_the_aaaa():
    host = "dual.test"
    assert he.aaaa_sent_first(lab_dns_rows(host), host)
    assert not he.aaaa_sent_first(lab_dns_rows(host, ordered=False), host), "no mark on the A: the lab did not order it"
    unmarked = lab_dns_rows(host)
    del unmarked[0]["order"]
    assert not he.aaaa_sent_first(unmarked, host)
    expired = lab_dns_rows(host)
    expired[0]["order_guard_expired"] = True
    assert not he.aaaa_sent_first(expired, host), "an A that went out at its guard was not ordered by the AAAA"
    early = lab_dns_rows(host)
    early[0]["sent_mono"] = early[1]["sent_mono"] - 0.001
    assert not he.aaaa_sent_first(early, host), "the A went out before the AAAA"
    unclocked = lab_dns_rows(host)
    del unclocked[1]["sent_mono"]
    assert not he.aaaa_sent_first(unclocked, host), "no clock on the AAAA: nothing says the order"
    assert not he.aaaa_sent_first([r for r in lab_dns_rows(host) if r["type"] == "A"], host), "no AAAA answer in the log"
    assert not he.aaaa_sent_first([], host) and not he.aaaa_sent_first(lab_dns_rows("other.test"), host)


def judge_remote(dns_rows: List[Dict[str, Any]]) -> m.CellResult:
    """remote-cli46 (the cell of the run 50541882455): retail read IPv4 on a network that declares the AAAA answer first; ours reads IPv6."""
    cell = m.cell_by_id("remote-cli46")
    zone_of = {m.address_seen("cli46", 6): "Europe/Lisbon", m.address_seen("cli46", 4): "Europe/Berlin"}.get
    return m.judge_cell(cell, run(standard_record(), declared(1)), {cell.ref_family.id: run(standard_record(dual=4, h3hint=4), dns_log=dns_rows)}, fake_ports(), zone_of)


def both_names(**keywords: Any) -> List[Dict[str, Any]]:
    return lab_dns_rows("dual.test", **keywords) + lab_dns_rows("h3hint.test", **keywords)


def test_a_retail_that_read_ipv4_after_the_lab_sent_its_aaaa_first_is_outside_the_conditions_of_the_lab():
    result = judge_remote(both_names())
    problems = lab_errors_of(result)
    assert len(problems) == 2 and all(p.startswith("lab error: retail was outside the conditions of the lab: ") for p in problems), problems
    assert [d.signature for d in result.differences if d.column.startswith("tcp.")] == []


@pytest.mark.parametrize("fault", ["unmarked", "guard-expired", "aaaa-after-the-a"])
def test_a_retail_that_read_ipv4_where_the_lab_did_not_keep_the_order_it_declared_is_a_lab_error_of_the_order(fault):
    rows = both_names()
    for row in rows:
        if row["type"] != "A":
            continue
        if fault == "unmarked":
            del row["order"]
        elif fault == "guard-expired":
            row["order_guard_expired"] = True
        else:
            row["sent_mono"] -= 0.01      # the A went out before the AAAA
    result = judge_remote(rows)
    problems = lab_errors_of(result)
    assert len(problems) == 2, problems
    assert all(p.startswith("lab error: the lab did not keep the order the network declared for the retail run ") for p in problems), problems
    assert "dual.test" in problems[0] and "h3hint.test" in problems[1] and not any("outside the conditions" in p for p in problems)
    assert [d.signature for d in result.differences if d.column.startswith("tcp.")] == [], "retail's reading is no difference of ours, with the lab at fault"


def test_a_retail_that_read_the_declared_family_is_no_lab_error_whatever_the_order_of_the_lab_log():
    cell = m.cell_by_id("remote-cli46")
    zone_of = {m.address_seen("cli46", 6): "Europe/Lisbon", m.address_seen("cli46", 4): "Europe/Berlin"}.get
    result = m.judge_cell(cell, run(standard_record(), declared(1)), {cell.ref_family.id: run(standard_record(), dns_log=both_names(ordered=False))}, fake_ports(), zone_of)
    assert lab_errors_of(result) == [] and [d.signature for d in result.differences if d.column.startswith("tcp.")] == []


def test_the_plain_run_of_retail_is_not_observed_so_its_family_is_checked_on_the_log_of_the_lab():
    cell = m.cell_by_id("e2-plain-http")
    assert cell.ref_family.aaaa_first and m.declared_family(cell.ref_family) == 6, "the condition the lab declared for the cell of the run 156705542031"
