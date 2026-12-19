"""The judgement of the e2e of ``test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e.py`` is the one written there (no browser, no lab).

The e2e reads the records of a proxy that asks for credentials: for the birth (before the first ``MARK``) and each part of a visit (between two ``MARK`` records), the requests the proxy answered ``auth_failed`` (sent with no
``Proxy-Authorization``) at EVERY destination (any port, host or command), and, at the port of the site, the CONNECTs it served. Retail has a few at the start and none after. Ours may have as many as retail in the START (the birth and part 1
together: the first challenge can fall on any port) and none where retail has none in every later part. A judge that looked at the first part only would pass a driver of tunnels that sends its CONNECTs with no credentials in every later part
(``test_a_judge_of_the_first_part_alone_passes_the_defect``), and a judge that counted the port of the site only, or left the birth out (the judge the e2e was before: ``site_port_parts_only``, ``site_port_with_birth_only``), would pass a
request without credentials to the DoH, to the echoes of the exit, to port 80 or to a service of the background in a later part (``test_a_request_without_credentials_to_another_destination_in_a_later_part_is_red_and_the_judges_of_the_site_port_pass_it``).

The exit of ours is discovered through the double and the verdict of ours holds that the question went through it and an echo answered it (``exit_problem``): the questions of the exit are CONNECTs to ports that are not the one of the
sites and come before the first ``MARK``, so they move no count of a part (``test_the_questions_of_the_exit_move_no_count_of_a_part``).
"""
from __future__ import annotations

import contextlib
import types
from typing import Any, Dict, List

import pytest

import _proxy_lab
import test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e as e2e

pytestmark = pytest.mark.unit

PORT = 4433


def an_arm(unsigned: List[int], served: List[int] = None, problems: List[str] = None, birth: int = 0, birth_served: int = 0, elsewhere: List[int] = None, unnumbered: int = 0) -> Dict[str, Any]:
    """An arm as ``read_arm`` makes it: the vectors of the SEGMENTS parts at the port of the site (``unsigned``, ``served``) with the birth in front of them, ``all`` (the requests without credentials at every destination: the site's plus
    ``elsewhere``, one number for the birth and each part), and the records with no seq."""
    site_vector = [birth] + unsigned
    more = elsewhere or [0] * len(site_vector)
    return {"unsigned": site_vector, "served": [birth_served] + ([1] * len(unsigned) if served is None else served), "all": [a + b for a, b in zip(site_vector, more)], "where": [{} for _ in site_vector],
            "problems": problems or [], "unnumbered": unnumbered}


RETAIL = an_arm([3, 0, 0, 0])


def first_part_only(ours: Dict[str, Any], retail: Dict[str, Any]) -> List[str]:
    """The judge the e2e must not be: the CONNECTs without credentials of the first part alone."""
    return ["part 1"] if ours["unsigned"][1] > retail["unsigned"][1] else []


# ------------------------------------------------------------------------------------------------------- ours
def test_ours_with_no_connect_without_credentials_in_any_part_is_green():
    assert e2e.ours_problems(an_arm([0, 0, 0, 0]), RETAIL) == []


@pytest.mark.parametrize("ours", [[3, 0, 0, 0], [1, 0, 0, 0], [2, 0, 0, 0]])
def test_ours_with_no_more_than_retail_at_the_start_and_none_after_is_green(ours):
    assert e2e.ours_problems(an_arm(ours), RETAIL) == []


@pytest.mark.parametrize("part", [2, 3, 4])
def test_a_connect_without_credentials_in_a_part_after_the_first_is_red_and_names_the_part(part):
    unsigned = [0, 0, 0, 0]
    unsigned[part - 1] = 1
    red = e2e.ours_problems(an_arm(unsigned), RETAIL)
    assert len(red) == 1 and red[0].startswith("part %d:" % part) and "retail sent 0" in red[0], red


def test_a_connect_without_credentials_in_every_part_is_red_in_every_part():
    red = e2e.ours_problems(an_arm([3, 1, 1, 1]), RETAIL)
    assert [line.split(":")[0] for line in red] == ["part 2", "part 3", "part 4"], red


def test_more_connects_without_credentials_than_retail_at_the_start_is_red():
    red = e2e.ours_problems(an_arm([4, 0, 0, 0]), RETAIL)
    assert len(red) == 1 and red[0].startswith("part 1:") and "retail sent 3" in red[0], red


def test_a_judge_of_the_first_part_alone_passes_the_defect():
    defect = an_arm([3, 1, 2, 1])
    assert first_part_only(defect, RETAIL) == [], "the first part alone sees nothing: ours has as many as retail there"
    assert e2e.ours_problems(defect, RETAIL) != [], "the judge of the e2e sees the later parts"


def test_a_part_with_no_connect_served_is_red_even_with_no_connect_without_credentials():
    red = e2e.ours_problems(an_arm([0, 0, 0, 0], served=[2, 1, 0, 1]), RETAIL)
    assert len(red) == 1 and red[0].startswith("part 3:") and "no CONNECT served" in red[0], red


def test_what_went_wrong_in_the_visit_of_ours_is_kept():
    red = e2e.ours_problems(an_arm([0, 0, 0, 0], problems=["part 2: the page x did not load"]), RETAIL)
    assert red == ["part 2: the page x did not load"], red


def test_ours_with_a_missing_mark_is_red_not_green():
    red = e2e.ours_problems(an_arm([0, 0, 0]), RETAIL)
    assert len(red) == 1 and "MARK" in red[0], red


# ------------------------------------------------------------------------------------------------------- the control
def test_a_retail_run_that_was_asked_in_the_first_part_and_served_in_every_part_is_a_control():
    assert e2e.control_problems(RETAIL) == []


def test_retail_never_asked_for_the_credentials_is_a_broken_control():
    broken = e2e.control_problems(an_arm([0, 0, 0, 0]))
    assert len(broken) == 1 and "first part" in broken[0], broken


def test_retail_with_a_part_that_had_no_tunnel_served_is_a_broken_control():
    broken = e2e.control_problems(an_arm([3, 0, 0, 0], served=[1, 1, 0, 1]))
    assert len(broken) == 1 and "part 3" in broken[0], broken


def test_retail_that_did_not_load_a_page_is_a_broken_control():
    assert e2e.control_problems(an_arm([3, 0, 0, 0], problems=["part 2: the page x did not load"])) == ["part 2: the page x did not load"]


def test_a_retail_run_with_a_missing_mark_is_a_broken_control():
    broken = e2e.control_problems(an_arm([3, 0, 0]))
    assert len(broken) == 1 and "MARK" in broken[0], broken


# ------------------------------------------------------------------------------------------------------- the records
def record(command: str, outcome: str, seq: Any = None, port: Any = PORT, **more: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {"command": command, "outcome": outcome, "port": port}
    if seq is not None:
        out["seq"] = seq
    out.update(more)
    return out


def mark(part: int, seq: int) -> Dict[str, Any]:
    return {"command": "MARK", "mark": e2e.mark_name(part), "seq": seq}


def test_the_records_are_counted_by_the_part_between_two_marks():
    records = [
        record("CONNECT", "auth_failed", 1),              # the birth: no part
        mark(1, 2), record("CONNECT", "auth_failed", 3), record("CONNECT", "auth_failed", 4), record("CONNECT", "ok", 5),
        mark(2, 6), record("CONNECT", "ok", 7),
        mark(3, 8), record("CONNECT", "auth_failed", 9), record("CONNECT", "ok", 10),
        mark(4, 11), record("CONNECT", "ok", 12), record("CONNECT", "auth_failed", 13),
    ]
    assert e2e.count_by_part(records, PORT, "auth_failed") == [2, 0, 1, 1]
    assert e2e.count_by_part(records, PORT, "ok") == [1, 1, 1, 1]


def test_the_order_of_the_lines_does_not_decide_the_part_the_seq_does():
    records = [mark(1, 2), record("CONNECT", "auth_failed", 3), mark(2, 4), record("CONNECT", "auth_failed", 5)]
    assert e2e.count_by_part(list(reversed(records)), PORT, "auth_failed") == [1, 1]


def test_only_a_connect_to_the_port_of_the_sites_is_counted():
    records = [mark(1, 1), record("CONNECT", "auth_failed", 2, port=PORT + 1), record("GET", "auth_failed", 3), record("CONNECT", "auth_failed", 4, port=None), record("CONNECT", "auth_failed", 5)]
    assert e2e.count_by_part(records, PORT, "auth_failed") == [1]


def test_a_refusal_of_http2_that_has_only_its_authority_is_counted_by_the_port_of_it():
    records = [mark(1, 1), record("CONNECT", "auth_failed", 2, port=None, form="h2", authority="site.test:%d" % PORT),
               record("CONNECT", "auth_failed", 3, port=None, form="h2", authority="site.test:%d" % (PORT + 1))]
    assert e2e.count_by_part(records, PORT, "auth_failed") == [1]


def test_a_record_with_no_seq_is_before_the_first_part_and_counts_for_none():
    records = [record("CONNECT", "auth_failed"), mark(1, 1), record("CONNECT", "ok", 2)]
    assert e2e.count_by_part(records, PORT, "auth_failed") == [0]
    assert e2e.count_by_part(records, PORT, "ok") == [1]


def test_one_number_for_each_mark_and_none_with_no_mark():
    assert e2e.count_by_part([record("CONNECT", "ok", 1)], PORT, "ok") == []
    assert e2e.count_by_part([mark(1, 1), mark(2, 2), mark(3, 3)], PORT, "ok") == [0, 0, 0]


# ------------------------------------------------------------------------------------------------------- the exit of ours
ECHO = 443


def asked(outcome: str = "ok", port: Any = ECHO, command: str = "CONNECT") -> Dict[str, Any]:
    return {"command": command, "outcome": outcome, "port": port}


def test_the_question_of_the_exit_that_went_through_the_proxy_and_was_answered_is_green():
    assert e2e.exit_problem([asked(), asked(port=80, outcome="refused_by_the_lab")], [{"service": "echo"}], []) is None


@pytest.mark.parametrize("proxy_records,echo_records", [
    ([], [{"service": "echo"}]),                                   # nothing asked through the proxy (the exit was declared, or asked another way)
    ([asked("auth_failed")], [{"service": "echo"}]),               # asked, and the proxy never served it
    ([asked(port=PORT)], [{"service": "echo"}]),                   # a CONNECT served, but not to the port of the echoes
    ([asked(command="GET")], [{"service": "echo"}]),               # not a CONNECT
    ([asked()], []),                                               # served by the proxy, and no echo recorded a question
])
def test_a_question_of_the_exit_that_did_not_go_through_the_proxy_or_got_no_answer_is_red(proxy_records, echo_records):
    red = e2e.exit_problem(proxy_records, echo_records, [])
    assert red is not None and "did not discover its exit" in red and "Where:" in red and "What:" in red and "How to fix:" in red, red


def test_the_red_of_the_exit_says_what_the_proxy_and_the_echoes_saw_and_why_the_echoes_could_not_serve():
    red = e2e.exit_problem([asked("auth_failed"), asked("auth_failed")], [], ["echoes: SSLError: certificate verify failed"])
    assert "2 CONNECT(s) to port 443" in red and "0 question(s)" in red and "certificate verify failed" in red and "auth_failed" in red, red


def test_the_exit_of_ours_is_one_more_red_of_ours_and_an_arm_with_no_exit_to_say_is_as_it_was():
    arm = an_arm([0, 0, 0, 0])
    assert e2e.ours_problems(arm, RETAIL) == []
    assert e2e.ours_problems(dict(arm, exit=None), RETAIL) == []
    red = e2e.ours_problems(dict(arm, exit="the exit was not asked"), RETAIL)
    assert red == ["the exit was not asked"], red


def test_the_questions_of_the_exit_move_no_count_of_a_part():
    """The probes of the exit are CONNECTs to the port of the echoes (443) and to port 80, written during the launch, before the first MARK and with no seq or a seq below it: the vectors of the parts count the port of the h2 site and nothing else
    (the ones the proxy answered ``auth_failed`` are requests at another destination: ``test_a_request_without_credentials_to_another_destination_in_a_later_part_is_red_and_the_judges_of_the_site_port_pass_it``)."""
    probes = [record("CONNECT", "ok", port=ECHO), record("CONNECT", "auth_failed", port=80), record("CONNECT", "ok", 1, port=ECHO), record("CONNECT", "refused_by_the_lab", 2, port=80)]
    visit = [mark(1, 3), record("CONNECT", "auth_failed", 4), record("CONNECT", "ok", 5), mark(2, 6), record("CONNECT", "ok", 7)]
    for outcome in ("auth_failed", "ok"):
        assert e2e.count_by_part(probes + visit, PORT, outcome) == e2e.count_by_part(visit, PORT, outcome)


# ------------------------------------------------------------------------------------------------------- the trust the core is given for the question of the exit
def test_the_core_is_given_the_authority_of_the_echoes_and_the_one_that_signed_the_proxy(tmp_path):
    echoes_pem, lab_pem = tmp_path / "echoes.pem", tmp_path / "lab.pem"
    echoes_pem.write_bytes(b"-----BEGIN CERTIFICATE-----\nECHOES\n-----END CERTIFICATE-----\n")
    lab_pem.write_bytes(b"-----BEGIN CERTIFICATE-----\nLAB\n-----END CERTIFICATE-----\n")

    class Ca:
        ca_pem = lab_pem

    class Lab:
        ca = Ca()

    class Echoes:
        bundle = echoes_pem

    folder = tmp_path / "trust"
    folder.mkdir()
    bundle = _proxy_lab._trust_of(folder, Echoes(), Lab())
    assert bundle.parent == folder
    text = bundle.read_text(encoding="ascii")
    assert text.count("-----BEGIN CERTIFICATE-----") == 2 and "ECHOES" in text and "LAB" in text, text
    assert text.index("ECHOES") < text.index("LAB") and "END CERTIFICATE-----\n-----BEGIN" in text, "each certificate on lines of its own: %r" % text


# ------------------------------------------------------------------------------------------------------- the start and the other destinations
DOH_HOST, DOH_PORT = "doh.gateway.test", 5353
ECHO_HOST = "echo.test"
AF, OK = "auth_failed", "ok"


def site(outcome: str) -> Dict[str, Any]:
    return {"command": "CONNECT", "outcome": outcome, "port": PORT, "target": "site.test"}


def to(host: str, port: int, outcome: str = AF, command: str = "CONNECT") -> Dict[str, Any]:
    return {"command": command, "outcome": outcome, "port": port, "target": host}


def numbered(birth: List[Dict[str, Any]], parts: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """The records of a proxy numbered from the birth (``number_records`` before the browser starts), a MARK before each part."""
    out: List[Dict[str, Any]] = []
    for number, one in enumerate(list(birth) + [x for n, part in enumerate(parts, 1) for x in [{"command": "MARK", "mark": e2e.mark_name(n)}] + part], 1):
        out.append(dict(one, seq=number))
    return out


RETAIL_RECORDS = numbered([], [[site(AF)] * 3 + [site(OK)]] + [[site(OK)]] * 3)
CLEAN_PARTS = [[site(OK)] for _ in range(4)]


def arm_of(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    return e2e.read_arm(records, PORT, [])


RETAIL_ARM = arm_of(RETAIL_RECORDS)


def site_port_parts_only(ours: List[Dict[str, Any]], retail: List[Dict[str, Any]]) -> List[str]:
    """The judge the e2e was: the CONNECTs without credentials at the port of the site, in the parts of the visit, and nothing else (the birth is left out)."""
    mine, theirs = e2e.count_by_part(ours, PORT, AF), e2e.count_by_part(retail, PORT, AF)
    return ["part %d" % n for n, (o, r) in enumerate(zip(mine, theirs), 1) if o > r]


def site_port_with_birth_only(ours: List[Dict[str, Any]], retail: List[Dict[str, Any]]) -> List[str]:
    """The judge the e2e must not be: the port of the site with the birth, and no other destination."""
    mine, theirs = e2e.count_with_birth(ours, PORT, AF), e2e.count_with_birth(retail, PORT, AF)
    return ["part %d" % n for n, (o, r) in enumerate(zip(mine, theirs)) if o > r]


OTHERS = [
    pytest.param(to(DOH_HOST, DOH_PORT), DOH_HOST + ":" + str(DOH_PORT), id="the DoH of the lab"),
    pytest.param(to(ECHO_HOST, 443), ECHO_HOST + ":443", id="the echo of the question of the exit"),
    pytest.param(to("example.test", 80), "example.test:80", id="port 80"),
    pytest.param(to("detectportal.firefox.com", 80, command="GET"), "detectportal.firefox.com:80", id="a request of the absolute form to port 80"),
    pytest.param(to("firefox.settings.services.mozilla.com", 443), "firefox.settings.services.mozilla.com:443", id="a service of the background"),
    pytest.param({"command": "CONNECT", "outcome": AF, "port": None, "form": "h2", "authority": "counter.test:443", "status": 407}, "counter.test:443", id="a refusal of http2 that has only its authority"),
]


@pytest.mark.parametrize("part", [2, 3, 4])
@pytest.mark.parametrize("extra,named", OTHERS)
def test_a_request_without_credentials_to_another_destination_in_a_later_part_is_red_and_the_judges_of_the_site_port_pass_it(extra, named, part):
    parts = [list(p) for p in CLEAN_PARTS]
    parts[part - 1].append(extra)
    records = numbered([], parts)
    assert site_port_parts_only(records, RETAIL_RECORDS) == [] and site_port_with_birth_only(records, RETAIL_RECORDS) == [], "the judges of the site port see nothing"
    red = e2e.ours_problems(arm_of(records), RETAIL_ARM)
    assert len(red) == 1 and red[0].startswith("part %d:" % part) and named in red[0] and "retail sent 0" in red[0], red


@pytest.mark.parametrize("extra,named", OTHERS)
def test_a_request_without_credentials_to_another_destination_at_the_birth_within_the_start_of_retail_is_green(extra, named):
    """Retail is challenged three times in part 1 at the site; ours is challenged once at the birth at another destination: the start is the birth and part 1 together, and ours has no more than retail in them."""
    records = numbered([extra], CLEAN_PARTS)
    assert e2e.ours_problems(arm_of(records), RETAIL_ARM) == []


@pytest.mark.parametrize("extra,named", OTHERS[:3])
def test_a_request_without_credentials_to_another_destination_at_the_birth_beyond_the_start_of_retail_is_red_and_names_it(extra, named):
    records = numbered([extra] * 4, CLEAN_PARTS)
    red = e2e.ours_problems(arm_of(records), RETAIL_ARM)
    assert len(red) == 1 and red[0].startswith("part 1:") and "%s x4" % named in red[0] and "retail sent 3" in red[0], red
    assert site_port_with_birth_only(records, RETAIL_RECORDS) == [], "the judge of the site port does not see them"


def test_the_start_is_the_birth_and_part_1_together_at_every_destination():
    doh = to(DOH_HOST, DOH_PORT)
    assert e2e.ours_problems(arm_of(numbered([doh] * 3, CLEAN_PARTS)), RETAIL_ARM) == [], "the first challenge fell on the DoH, retail met its own at the site: three and three"
    assert e2e.ours_problems(arm_of(numbered([doh] * 2, [[site(AF), site(OK)]] + CLEAN_PARTS[1:])), RETAIL_ARM) == [], "two at the DoH and one at the site: three"
    red = e2e.ours_problems(arm_of(numbered([doh] * 3, [[site(AF), site(OK)]] + CLEAN_PARTS[1:])), RETAIL_ARM)
    assert len(red) == 1 and red[0].startswith("part 1:") and "4 request(s)" in red[0] and "retail sent 3" in red[0], red


def test_the_expected_number_is_the_one_of_the_retail_run_not_a_constant():
    retail = arm_of(numbered([to("bg.test", 443)], [[site(AF)] + [site(OK)]] + CLEAN_PARTS[1:]))
    assert e2e.ours_problems(arm_of(numbered([to("bg.test", 443), site(AF)], CLEAN_PARTS)), retail) == []
    assert len(e2e.ours_problems(arm_of(numbered([to("bg.test", 443), site(AF), site(AF)], CLEAN_PARTS)), retail)) == 1
    assert e2e.ours_problems(arm_of(numbered([], CLEAN_PARTS)), retail) == [], "fewer than retail is green"


def test_a_later_part_where_retail_has_a_request_without_credentials_allows_as_many():
    retail = arm_of(numbered([], [[site(AF)] * 3 + [site(OK)], [site(OK)], [site(OK), to("bg.test", 80)], [site(OK)]]))
    assert e2e.ours_problems(arm_of(numbered([], [CLEAN_PARTS[0], CLEAN_PARTS[1], [site(OK), to("other.test", 443)], CLEAN_PARTS[3]])), retail) == []
    red = e2e.ours_problems(arm_of(numbered([], [CLEAN_PARTS[0], CLEAN_PARTS[1], [site(OK), to("other.test", 443), to("other.test", 80)], CLEAN_PARTS[3]])), retail)
    assert len(red) == 1 and red[0].startswith("part 3:") and "2 request(s)" in red[0] and "retail sent 1" in red[0], red


def test_the_birth_needs_no_connect_served_and_the_parts_do():
    assert e2e.ours_problems(an_arm([0, 0, 0, 0], birth_served=0), RETAIL) == []
    assert e2e.control_problems(an_arm([3, 0, 0, 0], birth_served=0)) == []


def test_the_birth_is_counted_with_its_own_number_and_the_parts_as_before():
    records = numbered([site(AF), site(AF), site(OK)], [[site(AF), site(OK)], [site(OK)], [site(AF)], [site(OK)]])
    assert e2e.count_with_birth(records, PORT, AF) == [2, 1, 0, 1, 0]
    assert e2e.count_with_birth(records, PORT, OK) == [1, 1, 1, 0, 1]
    assert e2e.count_by_part(records, PORT, AF) == [1, 0, 1, 0]


def test_the_requests_without_credentials_are_counted_at_every_destination_by_part_with_where_they_went():
    records = numbered([to(DOH_HOST, DOH_PORT), site(AF)], [[to("a.test", 80, command="GET"), site(OK)], [to("a.test", 80, outcome=OK)], [], [to("a.test", 80, command="GET")]])
    counts, where = e2e.everywhere_by_part(records, AF)
    assert counts == [2, 1, 0, 0, 1]
    assert where[0] == {"%s:%d" % (DOH_HOST, DOH_PORT): 1, "site.test:%d" % PORT: 1} and where[1] == {"a.test:80": 1} and where[2] == {} and where[4] == {"a.test:80": 1}
    assert e2e.read_arm(records, PORT, [])["all"] == counts


# ------------------------------------------------------------------------------------------------------- a record with no seq
def test_a_record_with_no_seq_is_a_red_of_the_lab_with_its_message_and_is_never_left_out():
    records = numbered([], CLEAN_PARTS)
    records.insert(0, to(DOH_HOST, DOH_PORT))               # the birth written before number_records was called: no seq
    ours = arm_of(records)
    assert ours["unnumbered"] == 1
    red = e2e.ours_problems(ours, RETAIL_ARM)
    assert len(red) == 1 and red[0].startswith("LAB RED, no finding about ours") and "1 record(s) with no seq" in red[0] and "number_records" in red[0] and "Where:" in red[0] and "How to fix:" in red[0], red
    assert site_port_parts_only(records, RETAIL_RECORDS) == [], "the judge of before saw nothing of it"


def test_a_retail_record_with_no_seq_is_a_broken_control():
    records = numbered([], [[site(AF)] * 3 + [site(OK)]] + [[site(OK)]] * 3)
    records.append({"command": "CONNECT", "outcome": OK, "port": PORT})
    broken = e2e.control_problems(arm_of(records))
    assert len(broken) == 1 and broken[0].startswith("LAB RED"), broken


def test_every_record_numbered_is_no_red_of_the_lab():
    assert e2e.lab_problem(RETAIL_ARM) is None and e2e.lab_problem(an_arm([0, 0, 0, 0])) is None


# ------------------------------------------------------------------------------------------------------- the destinations
def test_a_destination_is_the_authority_of_a_refusal_of_http2_or_host_and_port_or_the_command():
    assert e2e.destination({"command": "CONNECT", "authority": "Site.Test:443", "port": None}) == "site.test:443"
    assert e2e.destination({"command": "CONNECT", "target": "Doh.Test", "port": 5353}) == "doh.test:5353"
    assert e2e.destination({"command": "CONNECT", "target": None, "port": 443}) == "?:443"
    assert e2e.destination({"command": "AUTH"}) == "AUTH"


def test_the_message_of_ours_prints_the_vectors_at_the_site_and_at_every_destination_and_where_the_requests_went():
    text = e2e._vectors(arm_of(numbered([site(AF), to(DOH_HOST, DOH_PORT)], [[site(AF), site(OK)]] + [[site(OK)]] * 3)))
    assert "at the port of the site, without credentials: birth [1], parts [1, 0, 0, 0]" in text and "served: birth [0], parts [1, 1, 1, 1]" in text, text
    assert "at every destination, without credentials: birth [2], parts [1, 0, 0, 0]" in text, text
    assert "birth: %s:%d x1, site.test:%d x1" % (DOH_HOST, DOH_PORT, PORT) in text and "part 1: site.test:%d x1" % PORT in text, text


# ------------------------------------------------------------------------------------------------------- the launch of ours is numbered from the first record
def test_the_launch_proxy_of_ours_is_numbered_before_the_browser_starts(monkeypatch, tmp_path):
    seen: Dict[str, Any] = {}

    class Proxy:
        records: List[Dict[str, Any]] = []
        numbered = False

        def number_records(self) -> None:
            self.numbered = True

    proxy = Proxy()

    @contextlib.contextmanager
    def ours_tab(lab, kind, model, directory, **kwargs):
        kwargs["routes"](proxy)          # ``_ours`` calls it with the launch proxy before the browser exists
        seen["numbered when the browser would start"] = proxy.numbered
        yield (lambda expression: None), (lambda: None), (lambda url: None), proxy

    @contextlib.contextmanager
    def echoes(lab):
        yield types.SimpleNamespace(hosts=frozenset({ECHO_HOST}), literals=frozenset({"203.0.113.9"}), records=[], failures=[])

    monkeypatch.setattr(e2e, "ours_tab", ours_tab)
    monkeypatch.setattr(e2e, "_echoes", echoes)
    monkeypatch.setattr(e2e, "_visit", lambda *args, **kwargs: [])
    lab = types.SimpleNamespace(h2_site=types.SimpleNamespace(port=PORT), doh=types.SimpleNamespace(port=DOH_PORT))
    e2e._ours_arm(lab, "http", None, tmp_path, [], [])
    assert seen == {"numbered when the browser would start": True}


# ------------------------------------------------------------------------------------------------------- the login of the proxy is saved the way Firefox 159 saves it
def test_the_login_of_the_proxy_is_added_with_the_promise_of_firefox_159_and_the_script_returns_it():
    assert "Services.logins.addLoginAsync(info).then(" in e2e.LOGIN_JS and "Services.logins.addLogin(" not in e2e.LOGIN_JS
    assert e2e.LOGIN_JS.index("return Services.logins.addLoginAsync") < e2e.LOGIN_JS.index("signon.autologin.proxy")


def test_the_port_of_the_echoes_is_the_one_the_lab_serves_them_on():
    import _dualstack_services

    assert e2e.ECHO_PORT == _dualstack_services.HTTPS_PORT
