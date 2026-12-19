"""The double of the class ``fails-sometimes-inside-session`` (``_proxy_class_fails_sometimes``): which CONNECT it answers with reply 4 and which it serves, the state it puts back, the rule that reads its records, and its cell.

* The decisions: of the CONNECTs to an echo name of the core, counted from 1 in a run, the 5th and every 6th after it (the 11th, the 17th) are answered with reply 4 at once; every other one is served. A CONNECT to a name that is not an
  echo (the page, the services of the browser) and one to an address are served and take no count.
* The wire and the records: the client reads REP 4 for the failing CONNECT and REP 0 for the others, and the record is a ``scripted_reply`` with the code, the name and the order; nothing is dialled for the failure.
* ``reset_state`` puts the count back: two runs in a row on the same proxy see the same rule.
* ``rule_fired``: ``None`` when the records of ours have a ``scripted_reply`` with code 4 to an echo name, the text of what they had when not; the leg of retail is declared without the request (``LEGS_WITHOUT_THE_REQUEST``).
* The registry and the cell: the road (SOCKS5, names only, exit ``v4``, no UDP), the outcome judged against retail through the same double.

No test waits for a time, reads a clock or asserts a number of seconds. Loopback only (the IPv4 one).
"""
from __future__ import annotations

import contextlib
import types
from typing import Any, Dict, List
from urllib.parse import urlsplit

import pytest

import _dualstack_matrix as m
import _dualstack_proxies as px
import _proxy_class_fails_sometimes as fails
import _proxy_classes as pc
from test_proxy_classes import LOOP4, decisions, listening, running, socks5_connect

pytestmark = pytest.mark.unit

ECHOES = ("echo-a.test", "echo-b.test", "echo-c.test")
PAGE = "dual.test"
SERVED = px.SERVE_NOW
FAILED = px.reply_after(4, 0)


@pytest.fixture(autouse=True)
def the_echoes_of_the_core_are_these_names(monkeypatch):
    """The names of the echoes of the core are fixed for the tests of the rule; the one test that reads the installed core clears this."""
    monkeypatch.setattr(fails, "echo_names", lambda: ECHOES)


def echo_sequence(count: int, *, port: int = 443) -> List[Any]:
    """``count`` CONNECTs by name to the echoes, in turn, at ``port``."""
    return [(ECHOES[i % len(ECHOES)], port, None) for i in range(count)]


@contextlib.contextmanager
def serving(on_record=None):
    """The double started as the road makes it (SOCKS5, exit ``v4``, no UDP, names only), on the IPv4 loopback; stopped when the block ends, with no thread left."""
    with running(fails.PROXY, px.SOCKS5, on_record, udp=px.UDP_NONE, names_only=True, klass=fails.KLASS) as started:
        yield started


def test_the_values_of_the_double_are_the_fields_of_its_catalogue_entry():
    """``response.failures[].reply`` "REP=4 host unreachable" with no wait, ``double.parameters.position_in_run`` [5, 5, 6] (the median is 5) and ``requests_per_sticky_run`` [6]."""
    assert (fails.REPLY_CODE, fails.REPLY_AFTER_MS, fails.FAILS_AT_POSITION, fails.REQUESTS_PER_RUN) == (4, 0, 5, 6)
    assert fails.KLASS == "fails-sometimes-inside-session" and fails.PROXY.__mro__[1] is px.Proxy


def test_the_installed_core_names_the_echoes_the_rule_counts(monkeypatch):
    """The names are those of the table of the core (``_NAME_ECHOES``), every question and every name, and they are at least as many as the position that fails: the core asks enough echoes in one measurement for the rule to fire."""
    import invisible_core._geo as geo
    monkeypatch.undo()      # the fixture that fixes the names goes: this test reads the installed core
    fails.echo_names.cache_clear()
    try:
        expected = {urlsplit(url).hostname.lower() for urls in geo._NAME_ECHOES.values() for url in urls}
        assert set(fails.echo_names()) == expected and len(expected) >= fails.FAILS_AT_POSITION
        assert all(fails.is_echo(name) for name in expected) and not fails.is_echo(PAGE)
    finally:
        fails.echo_names.cache_clear()


@pytest.mark.parametrize("count, position", [(1, False), (4, False), (5, True), (6, False), (10, False), (11, True), (12, False), (16, False), (17, True), (23, True)])
def test_the_fifth_connect_to_an_echo_and_every_sixth_after_it_fails(count, position):
    assert fails.fails_at(count) is position


def test_of_the_connects_to_the_echoes_the_5th_and_every_6th_after_it_get_reply_4_and_every_other_is_served():
    with serving() as (proxy, _records):
        answers = decisions(proxy, echo_sequence(18))
    failing = [number for number, decision in enumerate(answers, 1) if decision != SERVED]
    assert failing == [5, 11, 17]
    assert all(answers[number - 1] == FAILED for number in failing), "the answer is reply 4, at once"


def test_the_rule_counts_the_connects_to_the_echoes_at_every_port_and_by_name_only():
    """The core asks each echo at 443 and its twin at 80: both are requests to the echo. A name that is not an echo and an address are not, and do not take the count."""
    sequence = [(ECHOES[0], 443, None), (ECHOES[0], 80, None), (PAGE, 443, None), (LOOP4, 443, 4), ("::1", 443, 6), (ECHOES[1], 443, None), (ECHOES[1], 80, None), (PAGE, 80, None), (ECHOES[2], 443, None)]
    with serving() as (proxy, _records):
        answers = decisions(proxy, sequence)
    echo_positions = [i for i, (host, _port, family) in enumerate(sequence) if family is None and host in ECHOES]
    assert [answers[i] for i in echo_positions] == [SERVED, SERVED, SERVED, SERVED, FAILED], "the fifth echo CONNECT fails, at port 443 or 80"
    assert [answers[i] for i in range(len(sequence)) if i not in echo_positions] == [SERVED] * 4, "the page and the addresses are served"


def test_a_name_is_an_echo_whatever_its_case_and_a_trailing_dot():
    with serving() as (proxy, _records):
        answers = decisions(proxy, [(ECHOES[0].upper(), 443, None), (ECHOES[1] + ".", 443, None), (ECHOES[2], 443, None), (ECHOES[0], 443, None), (ECHOES[1].upper() + ".", 443, None)])
    assert answers == [SERVED] * 4 + [FAILED]


def test_the_double_puts_the_count_back_with_reset_state_so_two_runs_see_the_same_rule():
    # A run of 9 echoes, not a multiple of fails.REQUESTS_PER_RUN (6): after 12 echoes the rule (the 5th, then every 6th) is back at the same place, so a second run of 12
    # would fail at the same places with or without the reset and the first assertion below could never be red (run 50518071631).
    run = 9
    assert run % fails.REQUESTS_PER_RUN != 0
    with serving() as (proxy, _records):
        first = decisions(proxy, echo_sequence(run))
        assert [d == FAILED for d in first] == [n in (5, 11) for n in range(1, run + 1)]
        assert decisions(proxy, echo_sequence(run)) != first, "without the reset the proxy goes on counting where the first run stopped"
        proxy.reset_state()
        assert decisions(proxy, echo_sequence(run)) == first
        proxy.reset_state()
        proxy.reset_state()
        assert decisions(proxy, echo_sequence(run)) == first, "a reset on a proxy that holds a count again changes nothing"


def test_the_order_the_proxy_counts_is_not_the_count_of_the_rule():
    """``order`` counts every CONNECT that reaches the decision; the rule counts the echoes only, so the connects of the page before the fifth echo do not move it."""
    with serving() as (proxy, _records):
        answers = [proxy.decide_connect(host, 443, None, order) for order, host in enumerate([PAGE] * 7 + [ECHOES[i % len(ECHOES)] for i in range(5)], 1)]
    assert [n for n, d in enumerate(answers, 1) if d == FAILED] == [12]


def test_the_double_is_a_socks5_proxy_only():
    config = px.ProxyConfig(name="unit-http", kind=px.HTTP, host=LOOP4, port=0, policy=px.V4, klass=fails.KLASS)
    with pytest.raises(ValueError, match="SOCKS5"):
        fails.PROXY(config, lambda name: [(4, LOOP4)], lambda record: None)


def test_the_client_reads_reply_4_for_the_fifth_echo_and_reply_0_for_the_others_and_the_record_names_the_code_the_name_and_the_order():
    """Six CONNECTs by name (ATYP 3) one after the other, to a site the test listens on; the fifth gets REP 4 and nothing is dialled for it. The records are read when the proxy is closed, so every one is written."""
    replies = []
    with listening() as site, serving() as (proxy, records):
        port = site.getsockname()[1]
        for number in range(1, 7):
            client, answer = socks5_connect(proxy, 3, ECHOES[number % len(ECHOES)], port)
            with contextlib.closing(client):
                replies.append(answer[1])
                if answer[1] == 0:
                    peer, _ = site.accept()
                    peer.close()
    assert replies == [0, 0, 0, 0, 4, 0], "the fifth is answered with REP 4 and the sixth is served"
    assert [(r["code"], r["target"], r["order"], r["port"]) for r in records if r["outcome"] == px.SCRIPTED_REPLY] == [(4, ECHOES[5 % len(ECHOES)], 5, port)]
    assert [r["outcome"] for r in records if r["command"] == "CONNECT"].count(px.OK) == 5, "only the CONNECTs that were served were dialled"


def test_an_address_is_refused_by_the_names_only_road_before_the_class_and_takes_no_count():
    with listening() as site, serving() as (proxy, _records):
        port = site.getsockname()[1]
        for _ in range(6):
            client, answer = socks5_connect(proxy, 1, LOOP4, port)
            with contextlib.closing(client):
                assert answer[1] == 2, "the road takes names only: an address is refused (reply 2) before the class is asked"
        client, answer = socks5_connect(proxy, 3, ECHOES[0], port)
        with contextlib.closing(client):
            assert answer[1] == 0, "the first echo CONNECT is the first of the count: the six addresses took none"
            peer, _ = site.accept()
            peer.close()


def cell_stub(cell_id: str = fails.CELL_ID) -> Any:
    return types.SimpleNamespace(id=cell_id)


def record(outcome: str, target: Any, code: Any = None, command: str = "CONNECT") -> Dict[str, Any]:
    found = {"proxy": "p", "command": command, "outcome": outcome, "target": target, "port": 443, "target_kind": "name"}
    if code is not None:
        found["code"] = code
    return found


def test_the_rule_fired_when_the_records_have_a_reply_4_to_an_echo_name():
    records = [record(px.OK, ECHOES[0]), record(px.SCRIPTED_REPLY, ECHOES[1], 4), record(px.OK, PAGE)]
    assert fails.rule_fired(cell_stub(), "ours", records) is None
    assert fails.rule_fired(cell_stub(), "ours", [record(px.SCRIPTED_REPLY, ECHOES[2].upper() + ".", 4)]) is None, "the name is read as the double reads it"


@pytest.mark.parametrize("records", [
    [],
    [record(px.OK, ECHOES[0]), record(px.OK, ECHOES[1])],
    [record(px.SCRIPTED_REPLY, ECHOES[0], 3)],
    [record(px.SCRIPTED_REPLY, PAGE, 4)],
    [record(px.HELD, ECHOES[0])],
    [record(px.SCRIPTED_REPLY, None, 4)],
    [record(px.SCRIPTED_REPLY, ECHOES[0], 4, command="AUTH")],
])
def test_the_rule_did_not_fire_when_no_echo_name_got_a_reply_4(records):
    text = fails.rule_fired(cell_stub(), "ours", records)
    assert isinstance(text, str) and "reply 4" in text and fails.KLASS in text


def test_the_text_of_a_rule_that_did_not_fire_says_what_the_records_had():
    text = fails.rule_fired(cell_stub(), "ours", [record(px.OK, ECHOES[0]), record(px.OK, ECHOES[1]), record(px.OK, PAGE)])
    assert "2 records of CONNECTs to an echo name" in text and "5th" in text


def test_the_leg_of_retail_is_declared_without_the_request_and_its_records_say_the_rule_did_not_fire():
    assert set(fails.LEGS_WITHOUT_THE_REQUEST) == {fails.CELL_ID} and set(fails.LEGS_WITHOUT_THE_REQUEST[fails.CELL_ID]) == {"retail"}
    reason = fails.LEGS_WITHOUT_THE_REQUEST[fails.CELL_ID]["retail"]
    assert "_NAME_ECHOES" in reason and reason.strip()
    said = fails.rule_fired(cell_stub(), "retail", [record(px.OK, PAGE)])
    assert isinstance(said, str) and "retail leg" in said, "asked for the leg of retail, the answer is what its records hold (no echo answered with reply 4), never a pass"
    assert fails.rule_fired(cell_stub(), "retail", [record(px.SCRIPTED_REPLY, ECHOES[0], 4)]) is None, "a rule that fired in the records of retail is reported as fired: the verification of the matrix then calls the declaration false"


def test_a_cell_or_a_leg_that_is_not_the_class_s_is_an_error():
    with pytest.raises(ValueError, match="not the cell"):
        fails.rule_fired(cell_stub("socks5-names-only"), "ours", [])
    with pytest.raises(ValueError, match="ours or retail"):
        fails.rule_fired(cell_stub(), "stock", [])


def test_the_cell_of_the_class_goes_through_the_names_only_socks5_road_with_an_exit_that_has_ipv4_only_and_is_judged_against_retail_through_the_same_double():
    assert fails.KLASS in pc.CLASSES
    assert {name for name in vars(fails.PROXY) if not name.startswith("__")} == {"decide_connect", "reset_state"}, "it overrides decide_connect and reset_state"
    found = fails.cells()
    assert [c.id for c in found] == [fails.CELL_ID] and found[0].workload == "dual-only" and found[0].checks == ("exit-asked",)
    road = found[0].road
    assert (road.kind, road.policy, road.udp, road.names_only, road.by_name, road.klass, road.where) == ("socks5", "v4", "none", True, False, fails.KLASS, m.WHERE_PX)
    assert found[0].ref_outcome == m.Reference("clipx", "dual-only", road=road)
    assert road.name == "socks5-none-v4-names-only-" + fails.KLASS, "the class is part of the name of the road: the double is a proxy of its own"
