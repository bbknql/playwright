"""The judgement of the e2e of ``test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e.py`` is the one written there (no browser, no lab).

The e2e reads the records of a proxy that asks for credentials: for each part of a visit (between two ``MARK`` records), the CONNECTs to the sites that the proxy answered ``auth_failed`` (sent with no ``Proxy-Authorization``)
and the ones it served. Retail has a few at the start and none after; ours must have no more than retail in EVERY part. A judge that looked at the first part only would pass a driver of tunnels that sends its CONNECTs
with no credentials in every later part, which is the defect the e2e exists for (``test_a_judge_of_the_first_part_alone_passes_the_defect``).
"""
from __future__ import annotations

from typing import Any, Dict, List

import pytest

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
