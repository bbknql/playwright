"""A cell of a class of proxies that is green proves something only if the rule of its double fired: when it did not fire in a leg that was due, that is an error of the laboratory, never a finding.

* The verification (``_dualstack_matrix.verify_class_rule_fired``, the third row of ``OUTCOME_VERIFICATIONS``): for each leg (ours, retail) of a cell whose road has a class that the registry holds and has written, the module of the
  class says whether the rule fired in the records of that leg. A due leg where it did not is a ``lab error`` in ``reference_problems``; a leg declared without the request (``LEGS_WITHOUT_THE_REQUEST``) where the rule did fire
  is a lab error too (the declaration is false); a cell with no class, a class whose module is outside the registry, and a leg declared and not fired say nothing. The records the module is given are those of the road of the cell.
* ``rule_fired`` of each of the five modules (the connect that waits five seconds, the CONNECT left unanswered, reply 4 late, 522 late, 525 late), on records written by ``Proxy._record`` itself, as the process of the doubles
  writes them: one case where the rule fired and one where it did not, for the leg that is due.
* The waits of the five modules are the median of the field of the catalogue they cite, rounded half up.

No test waits for a time, reads a clock or asserts a number of seconds as a duration.
"""
from __future__ import annotations

import inspect
import math
import sys
import types
from typing import Any, Dict, List, Optional

import pytest

import _dualstack_matrix as m
import _dualstack_proxies as px
import _proxy_class_522_late as late522
import _proxy_class_connect_5s as connect5s
import _proxy_class_http525 as http525
import _proxy_class_reply4_late as reply4
import _proxy_class_unanswered as unanswered
import _proxy_classes as pc

pytestmark = pytest.mark.unit

FAKE_MODULE, FAKE_CLASS, FAKE_CELL = "_proxy_class_fake_for_the_test", "a-fake-class", "a-fake-cell"
ROAD = m.road(px.HTTP, px.V4, klass=FAKE_CLASS)
OTHER_ROAD = m.road(px.SOCKS5, px.V4, px.UDP_NONE, klass=FAKE_CLASS)
MODULES = (connect5s, unanswered, reply4, late522, http525)


def write(records: List[Dict[str, Any]], command: str, outcome: str, proxy_kind: str = px.HTTP, name: str = "a-road", **fields: Any) -> None:
    """A record as ``Proxy._record`` writes it (the same function, so the keys and the order are the proxy's); ``kind`` among the fields is the kind of the target."""
    config = px.ProxyConfig(name=name, kind=proxy_kind, host="127.0.0.1")
    px.Proxy._record(types.SimpleNamespace(log=records.append, config=config), command, outcome, **fields)


def connect(records: List[Dict[str, Any]], outcome: str = px.OK, target: str = "dual.test", port: int = 443, kind: str = px.KIND_NAME, proxy_kind: str = px.HTTP, **fields: Any) -> None:
    write(records, "CONNECT", outcome, proxy_kind, kind=kind, target=target, port=port, order=1, **fields)


CELL = types.SimpleNamespace(id=FAKE_CELL, road=ROAD)


# ---------------------------------------------------------------------------------------------------------------------------------------------- the verification
class Module:
    """A module of a class as the verification reads it: ``rule_fired`` records what it was given and answers from ``answers`` (leg -> text or None)."""

    def __init__(self, answers: Dict[str, Optional[str]], legs: Optional[Dict[str, Dict[str, str]]] = None) -> None:
        self.calls: List[Any] = []
        self.answers = answers
        if legs is not None:
            self.LEGS_WITHOUT_THE_REQUEST = legs

    def rule_fired(self, cell: Any, leg: str, records: List[Dict[str, Any]]) -> Optional[str]:
        self.calls.append((cell, leg, list(records)))
        return self.answers[leg]


@pytest.fixture
def registered(monkeypatch):
    """The registry holds one class with a module of the test; ``install(module)`` puts the module where ``load_module`` finds it."""
    monkeypatch.setattr(pc, "CLASSES", {FAKE_CLASS: pc.ClassEntry(FAKE_CLASS, module=FAKE_MODULE)})

    def install(module: Any) -> Any:
        monkeypatch.setitem(sys.modules, FAKE_MODULE, module)
        return module

    return install


def verify(cell: Any, ours: List[Dict[str, Any]], retail: List[Dict[str, Any]]) -> List[str]:
    result = m.CellResult(cell.id, [])
    m.verify_class_rule_fired(cell, types.SimpleNamespace(proxy_log=ours), types.SimpleNamespace(proxy_log=retail), object(), result)
    assert result.differences == [], "a rule that did not fire is a lab error, never a finding about ours"
    return result.reference_problems


def test_the_verification_is_the_third_row_of_the_verifications_of_an_outcome_and_has_their_signature():
    assert m.OUTCOME_VERIFICATIONS[2] == ("_dualstack_matrix", "verify_class_rule_fired") and len(set(m.OUTCOME_VERIFICATIONS)) == len(m.OUTCOME_VERIFICATIONS)
    rows = m.outcome_verifications()
    assert rows[2][1] is m.verify_class_rule_fired
    assert list(inspect.signature(m.verify_class_rule_fired).parameters) == ["cell", "ours", "outcome_run", "ports", "result"]


def test_a_cell_whose_rule_fired_in_both_legs_has_no_lab_error(registered):
    module = registered(Module({"ours": None, "retail": None}))
    assert verify(CELL, [], []) == []
    assert [call[1] for call in module.calls] == ["ours", "retail"]


@pytest.mark.parametrize("leg", ["ours", "retail"])
def test_a_leg_that_is_due_and_whose_rule_did_not_fire_is_a_lab_error_that_names_the_leg_the_cell_and_what_was_missing(registered, leg):
    answers: Dict[str, Optional[str]] = {"ours": None, "retail": None}
    answers[leg] = "no CONNECT was held"
    registered(Module(answers))
    problems = verify(CELL, [], [])
    assert len(problems) == 1 and problems[0].startswith("lab error: ")
    assert FAKE_CLASS in problems[0] and FAKE_CELL in problems[0] and "leg " + leg in problems[0] and "no CONNECT was held" in problems[0]


def test_a_leg_declared_without_the_request_whose_rule_did_not_fire_says_nothing_and_one_whose_rule_fired_is_a_lab_error(registered):
    registered(Module({"ours": "missing", "retail": None}, {FAKE_CELL: {"ours": "ours sends the address, the rule is by name"}}))
    assert verify(CELL, [], []) == []
    registered(Module({"ours": None, "retail": None}, {FAKE_CELL: {"ours": "ours sends the address, the rule is by name"}}))
    problems = verify(CELL, [], [])
    assert len(problems) == 1 and problems[0].startswith("lab error: ") and "declared without the request" in problems[0] and "ours sends the address, the rule is by name" in problems[0]
    assert "leg ours" in problems[0] and FAKE_CELL in problems[0]


def test_a_declaration_for_another_cell_does_not_excuse_this_one(registered):
    registered(Module({"ours": "missing", "retail": None}, {"another-cell": {"ours": "why"}}))
    problems = verify(CELL, [], [])
    assert len(problems) == 1 and "missing" in problems[0]


def test_a_cell_with_no_class_is_not_read(registered):
    module = registered(Module({"ours": "missing", "retail": "missing"}))
    assert verify(types.SimpleNamespace(id="a-plain-cell", road=m.road(px.HTTP, px.V4)), [], []) == []
    assert verify(types.SimpleNamespace(id="a-direct-cell", road=None), [], []) == []
    assert module.calls == []


def test_a_class_whose_module_the_registry_does_not_hold_is_not_read(registered):
    module = registered(Module({"ours": "missing", "retail": "missing"}))
    pc.CLASSES.clear()
    assert verify(CELL, [], []) == []
    pc.CLASSES.update({FAKE_CLASS: pc.ClassEntry(FAKE_CLASS, module=FAKE_MODULE, pending=True, note="not written yet")})
    assert verify(CELL, [], []) == []
    assert module.calls == []


def test_the_module_is_given_the_records_of_the_road_of_the_cell_in_each_leg_and_no_other(registered):
    module = registered(Module({"ours": None, "retail": None}))
    ours: List[Dict[str, Any]] = []
    retail: List[Dict[str, Any]] = []
    connect(ours, name=ROAD.name)
    connect(ours, name=OTHER_ROAD.name, target="elsewhere.test")
    connect(retail, name=ROAD.name, target="retail.test")
    write(retail, px.MARK, px.MARKED, name=OTHER_ROAD.name, seq=3)
    assert verify(CELL, ours, retail) == []
    (_c1, leg1, given_ours), (_c2, leg2, given_retail) = module.calls
    assert (leg1, leg2) == ("ours", "retail")
    assert [r["target"] for r in given_ours] == ["dual.test"] and [r["target"] for r in given_retail] == ["retail.test"]
    assert all(r["proxy"] == ROAD.name for r in given_ours + given_retail)


def test_a_module_that_is_written_and_has_no_rule_fired_is_a_lab_error_that_names_it(registered):
    registered(types.ModuleType(FAKE_MODULE))
    problems = verify(CELL, [], [])
    assert len(problems) == 1 and problems[0].startswith("lab error: ") and FAKE_MODULE in problems[0] and "rule_fired" in problems[0]


# ---------------------------------------------------------------------------------------------------------------------------------------------- the five modules
@pytest.mark.parametrize("module", MODULES, ids=lambda module: module.__name__)
def test_a_module_has_rule_fired_and_its_declarations_name_cells_of_its_own_and_legs_that_exist(module):
    assert list(inspect.signature(module.rule_fired).parameters) == ["cell", "leg", "records"]
    ids = {cell.id for cell in module.cells()}
    for cell_id, legs in getattr(module, "LEGS_WITHOUT_THE_REQUEST", {}).items():
        assert cell_id in ids, "%s declares legs of a cell that is not its own: %s" % (module.__name__, cell_id)
        assert legs and set(legs) <= {"ours", "retail"}
        assert all(isinstance(why, str) and why.strip() for why in legs.values())
        assert set(legs) != {"ours", "retail"}, "a cell with no leg that sends the request proves nothing"


@pytest.mark.parametrize("module", MODULES, ids=lambda module: module.__name__)
def test_a_module_that_has_no_record_of_its_rule_says_what_was_missing_and_for_which_leg_and_cell(module):
    texts = [module.rule_fired(types.SimpleNamespace(id="a-cell"), leg, []) for leg in ("ours", "retail")]
    assert all(isinstance(text, str) and "a-cell" in text for text in texts)
    assert "ours" in texts[0] and "retail" in texts[1]


# The wait of each module is the median of a field of the catalogue (``classes/<id>.json``), a whole number of milliseconds, and a median that ends in .5 is rounded half up.
WAITS = (
    (connect5s, "ACCEPT_AFTER_MS", "accepts-connect-after-about-five-seconds", "response.slow_accept_ms.median", 5391),
    (reply4, "REPLY_AFTER_MS", "socks-reply-4-after-three-seconds-to-connect-by-name", "response.refuses.after_ms.median", 3029.5),
    (late522, "REPLY_AFTER_MS", "http-522-after-three-seconds-to-connect-by-name", "response.refuses.after_ms.median", 3051),
    (http525, "REFUSE_AFTER_MS", "http-525-after-about-ten-seconds", "response.answers.after_ms.median", 10341),
    (http525, "V6_AFTER_MS", "http-525-after-about-ten-seconds", 'response.ipv6_family_in_all_sessions["400"].ms.median', 3245.5),
    (http525, "FIRST_OK_AFTER_MS", "http-525-after-about-ten-seconds", "response.same_session_others[0].after_ms", 2181),
    (http525, "SECOND_OK_AFTER_MS", "http-525-after-about-ten-seconds", "response.same_session_others[1].after_ms", 8223),
)


@pytest.mark.parametrize("module, name, klass, field, median", WAITS, ids=lambda value: value if isinstance(value, str) and value.endswith("_MS") else None)
def test_a_wait_of_a_double_is_the_median_of_the_field_it_cites_rounded_half_up(module, name, klass, field, median):
    assert getattr(module, name) == math.floor(median + 0.5)
    source = inspect.getsource(module)
    assert klass in source and field in source, "the constant %s of %s names the entry and the field of the catalogue it comes from" % (name, module.__name__)


# ---------------------------------------------------------------------------------------------------------------------------------------------- connect_5s
def test_the_connect_that_waits_fired_when_a_connect_was_accepted_late_or_the_client_left_during_the_wait():
    cell = types.SimpleNamespace(id="connect-5s-doh")
    late, gone, quick, other_wait = [], [], [], []
    connect(late, delay_ms=connect5s.ACCEPT_AFTER_MS, seq=1, form="connect")
    connect(gone, px.CLIENT_GONE, target="doh.gateway.test")
    connect(quick, seq=1, form="connect")
    connect(other_wait, delay_ms=connect5s.ACCEPT_AFTER_MS - 1)
    write(quick, "GET", px.OK, kind=px.KIND_NAME, target="dual.test", port=80, form="absolute", delay_ms=connect5s.ACCEPT_AFTER_MS)
    assert connect5s.rule_fired(cell, "retail", late) is None
    assert connect5s.rule_fired(cell, "ours", gone) is None
    for records in (quick, other_wait, []):
        text = connect5s.rule_fired(cell, "retail", records)
        assert text is not None and "retail" in text and "connect-5s-doh" in text


# ---------------------------------------------------------------------------------------------------------------------------------------------- unanswered
def test_the_connect_left_unanswered_fired_when_a_connect_to_a_port_outside_443_and_80_was_held_and_not_when_only_those_ports_or_the_greeting_were():
    cell = types.SimpleNamespace(id="unanswered-socks5")
    page_port = 43315
    held_page, held_page_by_address, only_request_ports, greeting, served = [], [], [], [], []
    connect(held_page, px.HELD, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, port=page_port)
    connect(held_page_by_address, px.HELD, proxy_kind=px.SOCKS5, atyp=px.ATYP_V6, kind=px.KIND_LIT6, target="2001:db8:651::65", port=page_port)
    connect(only_request_ports, px.HELD, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, port=443)
    connect(only_request_ports, px.HELD, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, port=80)
    write(greeting, "AUTH", px.HELD, px.SOCKS5, order=2)
    connect(served, px.OK, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, port=page_port)
    connect(served, px.CLIENT_GONE, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, port=page_port)
    assert unanswered.rule_fired(cell, "ours", held_page) is None and unanswered.rule_fired(cell, "retail", held_page_by_address) is None
    for records in (only_request_ports, greeting, served, []):
        text = unanswered.rule_fired(cell, "ours", records)
        assert text is not None and "ours" in text and "unanswered-socks5" in text
    assert page_port not in unanswered.REQUEST_PORTS and unanswered.REQUEST_PORTS == (443, 80)


# ---------------------------------------------------------------------------------------------------------------------------------------------- reply 4
def test_reply_4_late_fired_when_a_connect_was_answered_4_after_the_wait_or_a_name_that_fails_was_left_during_it(monkeypatch):
    monkeypatch.setattr(reply4, "_mozilla_hosts", lambda: ("settings.mozilla.test",))
    monkeypatch.setattr(reply4, "_core_start_names", lambda: ("echo.lab.test",))
    cell = types.SimpleNamespace(id="socks5-reply4-late-by-name-names-only")
    answered, gone_mozilla, gone_echo = [], [], []
    connect(answered, px.SCRIPTED_REPLY, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="settings.mozilla.test", code=reply4.REPLY_CODE, delay_ms=reply4.REPLY_AFTER_MS)
    connect(gone_mozilla, px.CLIENT_GONE, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="settings.mozilla.test")
    connect(gone_echo, px.CLIENT_GONE, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="echo.lab.test")
    assert reply4.rule_fired(cell, "retail", answered) is None
    assert reply4.rule_fired(cell, "ours", gone_mozilla) is None
    assert reply4.rule_fired(cell, "ours", gone_echo) is None
    other_code, other_wait, page, literal, tunnelled = [], [], [], [], []
    connect(other_code, px.SCRIPTED_REPLY, proxy_kind=px.SOCKS5, code=2, delay_ms=reply4.REPLY_AFTER_MS)
    connect(other_wait, px.SCRIPTED_REPLY, proxy_kind=px.SOCKS5, code=reply4.REPLY_CODE, delay_ms=0)
    connect(page, px.CLIENT_GONE, proxy_kind=px.SOCKS5, target="dual.test")
    connect(literal, px.CLIENT_GONE, proxy_kind=px.SOCKS5, kind=px.KIND_LIT4, target="198.51.100.9", atyp=px.ATYP_V4)
    connect(tunnelled, px.OK, proxy_kind=px.SOCKS5, target="settings.mozilla.test")
    for records in (other_code, other_wait, page, literal, tunnelled, []):
        text = reply4.rule_fired(cell, "ours", records)
        assert text is not None and "ours" in text and cell.id in text


def test_no_cell_of_reply_4_declares_a_leg_without_the_request_because_ours_asks_its_exit_by_name_on_the_road_of_addresses_too(monkeypatch):
    """Run 50514651613, ``proxies-px-log`` of the road of the class (job 155866680603, pair 4, part 7): the leg of ours of ``socks5-reply4-late-by-name`` (the road that takes addresses) has the core's exit measurement by
    literals (CONNECT 1.0.0.1, 1.1.1.1, 162.159.36.1: ok; the IPv6 literals: family_not_allowed) and by names: ``api.ipify.org`` answered 4 after 3030 ms (``scripted_reply``, ports 443 and 80), ``api6.ipify.org`` left by the core
    during the wait (``client_gone``, ports 443 and 80), ``ipv6.icanhazip.com`` and the other names served or ``no_address``. The rule fired in ours, so the declaration that said it did not was false and the leg is due."""
    monkeypatch.setattr(reply4, "_mozilla_hosts", lambda: ("settings.mozilla.test",))
    monkeypatch.setattr(reply4, "_core_start_names", lambda: ("api.ipify.org", "api6.ipify.org"))
    assert reply4.LEGS_WITHOUT_THE_REQUEST == {}
    assert {cell.id for cell in reply4.cells()} == {"socks5-reply4-late-by-name", "socks5-reply4-late-by-name-names-only"}
    cell = types.SimpleNamespace(id="socks5-reply4-late-by-name")
    ours: List[Dict[str, Any]] = []
    connect(ours, px.OK, proxy_kind=px.SOCKS5, kind=px.KIND_LIT4, target="1.0.0.1", atyp=px.ATYP_V4, family=4)
    connect(ours, px.FAMILY_NOT_ALLOWED, proxy_kind=px.SOCKS5, kind=px.KIND_LIT6, target="2606:4700:4700::1111", atyp=px.ATYP_V6)
    connect(ours, px.OK, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="ipv4.icanhazip.com", family=4)
    connect(ours, px.NO_ADDRESS, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="ipv6.icanhazip.com")
    assert reply4.rule_fired(cell, "ours", ours) is not None
    connect(ours, px.CLIENT_GONE, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="api6.ipify.org")
    connect(ours, px.SCRIPTED_REPLY, proxy_kind=px.SOCKS5, atyp=px.ATYP_NAME, target="api.ipify.org", code=reply4.REPLY_CODE, delay_ms=reply4.REPLY_AFTER_MS)
    assert reply4.rule_fired(cell, "ours", ours) is None


# ---------------------------------------------------------------------------------------------------------------------------------------------- 522
def test_522_late_fired_when_a_connect_was_answered_522_after_the_wait_or_the_name_of_the_chain_was_left_during_it(monkeypatch):
    monkeypatch.setattr(late522, "failing_name", lambda: "chain.mozilla.test")
    cell = types.SimpleNamespace(id="http-522-late-names-only")
    answered, gone = [], []
    connect(answered, px.SCRIPTED_REPLY, target="chain.mozilla.test", code=late522.REPLY_STATUS, delay_ms=late522.REPLY_AFTER_MS)
    connect(gone, px.CLIENT_GONE, target="Chain.Mozilla.Test.")
    assert late522.rule_fired(cell, "retail", answered) is None
    assert late522.rule_fired(cell, "ours", gone) is None
    other_status, other_name, tunnelled = [], [], []
    connect(other_status, px.SCRIPTED_REPLY, target="chain.mozilla.test", code=400, delay_ms=late522.REPLY_AFTER_MS)
    connect(other_name, px.CLIENT_GONE, target="dual.test")
    connect(tunnelled, px.OK, target="chain.mozilla.test")
    for records in (other_status, other_name, tunnelled, []):
        text = late522.rule_fired(cell, "ours", records)
        assert text is not None and "ours" in text and cell.id in text


def test_the_cells_of_522_on_the_roads_of_addresses_declare_ours_without_the_request_and_the_cell_that_takes_names_only_has_both_legs_due():
    cells = {cell.id: cell for cell in late522.cells()}
    assert set(cells) == {"http-522-late-v4first", "http-522-late-v6first", "http-522-late-names-only"}
    assert {cell_id: set(legs) for cell_id, legs in late522.LEGS_WITHOUT_THE_REQUEST.items()} == {"http-522-late-v4first": {"ours"}, "http-522-late-v6first": {"ours"}}
    road = cells["http-522-late-names-only"].road
    assert road.names_only and road.kind == px.HTTP and road.klass == late522.KLASS
    assert cells["http-522-late-names-only"].ref_outcome.road == road, "retail goes through the same double"


# ---------------------------------------------------------------------------------------------------------------------------------------------- 525
def test_525_late_fired_when_a_connect_was_answered_with_a_code_of_the_class_after_its_wait_or_served_after_one_of_its_waits_or_left_during_a_wait():
    cell = types.SimpleNamespace(id=http525.CELL_ID)
    refused, refused_v6, first, second, gone = [], [], [], [], []
    connect(refused, px.SCRIPTED_REPLY, kind=px.KIND_LIT4, target="198.51.100.9", code=http525.REFUSE_STATUS, delay_ms=http525.REFUSE_AFTER_MS)
    connect(refused_v6, px.SCRIPTED_REPLY, kind=px.KIND_LIT6, target="2001:db8::1", code=http525.V6_STATUS, delay_ms=http525.V6_AFTER_MS, port=80)
    connect(first, px.OK, kind=px.KIND_LIT4, target="198.51.100.9", delay_ms=http525.FIRST_OK_AFTER_MS)
    connect(second, px.OK, kind=px.KIND_LIT4, target="198.51.100.9", delay_ms=http525.SECOND_OK_AFTER_MS)
    connect(gone, px.CLIENT_GONE, kind=px.KIND_LIT4, target="198.51.100.9")
    for records in (refused, refused_v6, first, second, gone):
        assert http525.rule_fired(cell, "ours", records) is None
    wrong_wait, wrong_code, quick, other_port, other_command = [], [], [], [], []
    connect(wrong_wait, px.SCRIPTED_REPLY, code=http525.REFUSE_STATUS, delay_ms=http525.REFUSE_AFTER_MS - 1)
    connect(wrong_code, px.SCRIPTED_REPLY, code=502, delay_ms=http525.REFUSE_AFTER_MS)
    connect(quick, px.OK)
    connect(other_port, px.CLIENT_GONE, port=8080)
    write(other_command, "GET", px.CLIENT_GONE, kind=px.KIND_NAME, target="dual.test", port=80, form="absolute")
    for records in (wrong_wait, wrong_code, quick, other_port, other_command, []):
        text = http525.rule_fired(cell, "ours", records)
        assert text is not None and "ours" in text and http525.CELL_ID in text


def test_the_cell_of_525_declares_retail_without_the_request_and_ours_is_due():
    assert list(http525.LEGS_WITHOUT_THE_REQUEST) == [http525.CELL_ID, http525.CONTEXT_CELL_ID] and all(set(legs) == {"retail"} for legs in http525.LEGS_WITHOUT_THE_REQUEST.values())
