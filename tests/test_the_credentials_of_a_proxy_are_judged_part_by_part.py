"""The judgement of the e2e of ``test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e.py`` is the one written there (no browser, no lab).

The e2e reads the records of a proxy that asks for credentials: for each part of a visit (between two ``MARK`` records), the CONNECTs to the sites that the proxy answered ``auth_failed`` (sent with no ``Proxy-Authorization``)
and the ones it served. Retail has a few at the start and none after; ours must have no more than retail in EVERY part. A judge that looked at the first part only would pass a driver of tunnels that sends its CONNECTs
with no credentials in every later part, which is the defect the e2e exists for (``test_a_judge_of_the_first_part_alone_passes_the_defect``).

The exit of ours is discovered through the double and the verdict of ours holds that the question went through it and an echo answered it (``exit_problem``): the questions of the exit are CONNECTs to ports that are not the one of the
sites and come before the first ``MARK``, so they move no count of a part (``test_the_questions_of_the_exit_move_no_count_of_a_part``).
"""
from __future__ import annotations

from typing import Any, Dict, List

import pytest

import _proxy_lab
import test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e as e2e

pytestmark = pytest.mark.unit

PORT = 4433


def an_arm(unsigned: List[int], served: List[int] = None, problems: List[str] = None) -> Dict[str, Any]:
    return {"unsigned": unsigned, "served": [1] * len(unsigned) if served is None else served, "problems": problems or []}


RETAIL = an_arm([3, 0, 0, 0])


def first_part_only(ours: Dict[str, Any], retail: Dict[str, Any]) -> List[str]:
    """The judge the e2e must not be: the CONNECTs without credentials of the first part alone."""
    return ["part 1"] if ours["unsigned"][0] > retail["unsigned"][0] else []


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
    """The probes of the exit are CONNECTs to the port of the echoes (443) and to port 80, written during the launch, before the first MARK and with no seq or a seq below it: the parts count the port of the h2 site and nothing else."""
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
