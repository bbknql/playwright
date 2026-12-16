"""The control column of the dual-stack matrix (``he.control``, ``_dualstack_heorder.py``): a run is given the network the lab says, or the cell is red and prints what Happy Eyeballs was given.

The cases that were seen are the fragments of run 49732743388 (wrapper#690, cell windows.1), kept in ``tests/data/dualstack_he``: the Firefox log (the lines of Happy Eyeballs of the first attempt for h3hint.test)
and the questions the lab's DNS answered for the attempt, of the retail run (``cli46/standard``: the A reached Happy Eyeballs 37 ms after the call, the AAAA 42 ms, and the first connection was over IPv4) and of
ours (``direct-cli46``: both answers within a millisecond of the call, the first connection over IPv6). Windows' DNS client sent retail's questions 37-42 ms after the call and ours at once: the family of the
first visit was the machine's, not the browser's. The control reads the same two things of any run: that the lab held the answer of one type behind the other, and that Happy Eyeballs saw them in that order.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_heorder as he  # noqa: E402
import _dualstack_matrix as matrix  # noqa: E402

pytestmark = pytest.mark.unit

DATA = Path(__file__).resolve().parent / "data" / "dualstack_he"
HOST = "h3hint.test"
DELAY_S = he.resolution_delay_ms() / 1000.0


def lab_rows(side: str) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in (DATA / (side + ".dns-log.jsonl")).read_text(encoding="utf-8").splitlines() if line.strip()]


def attempt_lines(started: float, answers: Dict[str, float], timer_ms: int = 24, pointer: str = "20abc") -> str:
    """The lines of Happy Eyeballs of one attempt of ``HOST`` as Firefox writes them, from ``started`` (epoch seconds): the call, the three questions, each answer at its offset (in seconds) and the end."""
    def stamp(at: float) -> str:
        import datetime
        return datetime.datetime.fromtimestamp(at, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f") + " UTC"

    head = "%s - [Parent 1: Socket Thread]: V/nsHttp " % stamp(started)
    out = [head + "HappyEyeballsConnectionAttempt ctor %s retryWithoutTRR=0\n" % pointer]
    for index in (0, 1, 2):
        out.append(head + "HappyEyeballsEvent::Tag::SendDnsQuery id=%d hostname=%s\n" % (index, HOST))
        out.append(head + "HappyEyeballsConnectionAttempt::SetupDnsFlags [this=%s aType=%d] \n" % (pointer, index))
    out.append(head + "HappyEyeballsConnectionAttempt::SetupTimer to %dms [this=%s].\n" % (timer_ms, pointer))
    for kind, offset in sorted(answers.items(), key=lambda item: item[1]):
        tag = "[Parent 1: Socket Thread]: V/nsHttp HappyEyeballsConnectionAttempt::On%sRecord: this=%s status 0 id=%d\n" % (kind, pointer, 1 if kind == "AAAA" else 2)
        out.append("%s - %s" % (stamp(started + offset), tag))
    out.append(head + "HappyEyeballsConnectionAttempt dtor %s\n" % pointer)
    return "".join(out)


def served(tmp_path: Path, started: float, answers: Dict[str, float], timer_ms: int = 24) -> List[Path]:
    path = tmp_path / "run.moz.log"
    path.write_text(attempt_lines(started, answers, timer_ms), encoding="utf-8")
    return [path]


def lab_log(started: float, held: str, hold: float, quick: float = 0.0001) -> List[Dict[str, Any]]:
    """The two questions of an attempt as the lab's DNS records them: the held type answered after ``hold`` seconds, the other after ``quick``."""
    rows = []
    for kind in ("AAAA", "A"):
        seconds = hold if kind == held else quick
        rows.append({"name": HOST, "type": kind, "arrived_wall": started + 0.001, "sent_wall": started + 0.001 + seconds, "client": "unknown"})
    return rows


# ---------------------------------------------------------------------------------------------------------------------------------------------- the runs of wrapper#690

def test_the_retail_run_of_the_red_cell_is_red_with_the_a_before_the_aaaa_and_the_inputs_printed():
    problems = he.control("retail", "A", [HOST], lab_rows("retail"), [DATA / "retail.moz.log"])
    assert problems, "the retail run of run 49732743388 got its A 37 ms and its AAAA 42 ms after the call: it was not given the network of the lab"
    text = "\n".join(problems)
    assert "the A answer reached Happy Eyeballs before the AAAA answer" in text
    assert "A +37 ms" in text and "AAAA +42 ms" in text, "the message prints when each answer reached Happy Eyeballs, from the call"
    assert "asked +37 ms" in text and "asked +42 ms" in text, "and when each question reached the lab"
    assert "held the A answer" in text, "the lab's input is read too: it held nothing"


def test_the_ours_run_of_the_red_cell_is_red_because_its_answers_came_within_the_same_millisecond():
    problems = he.control("ours", "A", [HOST], lab_rows("ours"), [DATA / "ours.moz.log"])
    assert problems and any("held the A answer" in p for p in problems)
    assert any("before the AAAA answer" in p or "within the" in p for p in problems), "both answers reached Happy Eyeballs at +0 ms: nothing separated them"


def test_the_two_runs_of_the_red_cell_were_not_given_the_same_input_as_each_other_either():
    ours = he.control("ours", "A", [HOST], lab_rows("ours"), [DATA / "ours.moz.log"])
    retail = he.control("retail", "A", [HOST], lab_rows("retail"), [DATA / "retail.moz.log"])
    assert ours and retail, "neither run of the cell was the network of the lab: the family of the first visit was the machine's DNS client, as run 49732743388 read it (ok/4 against ok/6)"


# ---------------------------------------------------------------------------------------------------------------------------------------------- the network of the lab

def test_a_run_whose_a_was_held_and_whose_aaaa_came_first_is_given_the_network(tmp_path):
    started = 1_800_000_000.0
    hold = he.held_seconds()
    # the AAAA reaches Happy Eyeballs at once and the A is held 100 ms behind it; the connection over IPv6 ends the attempt before the A comes
    assert he.control("ours", "A", [HOST], lab_log(started, "A", hold), served(tmp_path, started, {"AAAA": 0.003})) == []
    # the A came too, long after the AAAA: the same fact
    assert he.control("retail", "A", [HOST], lab_log(started, "A", hold), served(tmp_path, started, {"AAAA": 0.003, "A": 0.003 + hold})) == []


def test_the_twin_network_holds_the_aaaa_and_a_run_given_it_reads_the_a_first(tmp_path):
    started = 1_800_000_000.0
    hold = he.held_seconds()
    assert he.control("retail", "AAAA", [HOST], lab_log(started, "AAAA", hold), served(tmp_path, started, {"A": 0.003, "AAAA": 0.003 + hold})) == []
    assert he.control("retail", "A", [HOST], lab_log(started, "AAAA", hold), served(tmp_path, started, {"A": 0.003, "AAAA": 0.003 + hold})), "the run was given the twin network and judged by the first one: red"


def test_the_held_answer_first_is_red(tmp_path):
    started = 1_800_000_000.0
    problems = he.control("ours", "A", [HOST], lab_log(started, "A", he.held_seconds()), served(tmp_path, started, {"A": 0.002, "AAAA": 0.060}))
    assert any("the A answer reached Happy Eyeballs before the AAAA answer" in p for p in problems)


def test_a_gap_within_the_wait_of_happy_eyeballs_is_red_and_one_beyond_it_is_not(tmp_path):
    started = 1_800_000_000.0
    hold = he.held_seconds()
    inside = he.control("ours", "A", [HOST], lab_log(started, "A", hold), served(tmp_path, started, {"AAAA": 0.003, "A": 0.003 + DELAY_S - 0.005}))
    assert any("within the 24 ms Happy Eyeballs waits" in p for p in inside)
    beyond = he.control("ours", "A", [HOST], lab_log(started, "A", hold), served(tmp_path, started, {"AAAA": 0.003, "A": 0.003 + DELAY_S + 0.005}))
    assert beyond == []


def test_a_network_that_held_nothing_is_red_whatever_the_browser_read(tmp_path):
    """The old lab: both answers within a few ms. A run that happens to read the AAAA first is red all the same, because the input was not the network: the control does not depend on the race it controls."""
    started = 1_800_000_000.0
    problems = he.control("ours", "A", [HOST], lab_log(started, "A", 0.003), served(tmp_path, started, {"AAAA": 0.003}))
    assert len(problems) == 1 and "held the A answer" in problems[0] and "was the least" in problems[0]


def test_a_name_asked_for_one_type_only_has_no_race_to_control_and_the_family_it_chose_is_read_by_the_column(tmp_path):
    started = 1_800_000_000.0
    only_a = [row for row in lab_log(started, "A", he.held_seconds()) if row["type"] == "A"]
    assert he.control("ours", "A", [HOST], only_a, served(tmp_path, started, {"A": 0.003})) == [], "IPv6 off in the browser: it asked the A alone, nothing to order"


def test_a_run_that_was_observed_and_left_no_file_is_red_and_one_that_was_not_observed_is_not(tmp_path):
    assert he.control("ours", "A", [HOST], [], []) and "no file" in he.control("ours", "A", [HOST], [], [])[0]
    assert he.control("ours", "A", [HOST], [], None) == []


def test_a_log_with_no_line_of_happy_eyeballs_is_a_browser_that_does_not_run_it(tmp_path):
    path = tmp_path / "plain.moz.log"
    path.write_text("2026-12-16 06:28:51.742000 UTC - [Parent 1: Main Thread]: V/nsHttp nothing of it\n", encoding="utf-8")
    started = 1_800_000_000.0
    assert he.control("ours", "A", [HOST], lab_log(started, "A", he.held_seconds()), [path]) == []
    assert he.control("ours", "A", [HOST], lab_log(started, "A", 0.001), [path]), "the lab's input is judged all the same"


def test_a_log_that_has_attempts_and_none_for_the_name_is_red(tmp_path):
    started = 1_800_000_000.0
    path = tmp_path / "run.moz.log"
    path.write_text(attempt_lines(started, {"AAAA": 0.003}).replace(HOST, "other.test"), encoding="utf-8")
    assert any("made no attempt for the name" in p for p in he.control("ours", "A", [HOST], lab_log(started, "A", he.held_seconds()), [path]))


def test_the_delay_is_read_from_the_file_the_extractor_writes_and_the_hold_is_four_times_it():
    data = json.loads((Path(__file__).resolve().parent.parent / "ci" / "firefox-happy-eyeballs-delay.json").read_text(encoding="utf-8"))
    assert data["pref"] == "network.http.happy_eyeballs_resolution_delay" and he.resolution_delay_ms() == data["value_ms"]
    assert he.held_seconds() == pytest.approx(4 * data["value_ms"] / 1000.0)


# ---------------------------------------------------------------------------------------------------------------------------------------------- the cell

def test_a_direct_cell_that_was_observed_is_red_through_its_references_and_one_that_was_not_is_not():
    cell = next(c for c in matrix.cells_catalogue() if c.id == "direct-cli46")
    retail = matrix.RunData({}, dns_log=lab_rows("retail"), mozlog=[DATA / "retail.moz.log"])
    ours = matrix.RunData({}, dns_log=lab_rows("ours"), mozlog=[DATA / "ours.moz.log"])
    problems, mine, theirs = matrix.he_control(cell, ours, retail)
    assert problems and all(p.startswith("he.control ") for p in problems)
    assert mine["he.control"].startswith("red") and theirs["he.control"].startswith("red")
    quiet = matrix.he_control(cell, matrix.RunData({}), matrix.RunData({}))
    assert quiet == ([], {}, {}), "a run the harness did not observe is not judged"


def test_a_run_behind_a_road_resolves_nothing_itself_and_is_not_observed():
    proxy = next(c for c in matrix.cells_catalogue() if c.road is not None and c.executor == matrix.EXECUTOR_CELLS)
    assert not matrix.observed_by_the_control(proxy.executor, proxy.road, proxy.workload)
    direct = next(c for c in matrix.cells_catalogue() if c.id == "direct-cli46")
    assert matrix.observed_by_the_control(direct.executor, direct.road, direct.workload)
