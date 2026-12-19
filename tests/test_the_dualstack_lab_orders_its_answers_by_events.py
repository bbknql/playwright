"""The dual-stack lab gives Happy Eyeballs its race by EVENTS, and the control judges it by events (``_dualstack_heorder``, ``_dualstack_latency``, ``_dualstack_dns``, ``_dualstack_services``).

* The control reads the preference of each attempt (``CreateHappyEyeballs ipPref=N``, ``third_party/rust/happy-eyeballs/src/lib.rs`` ``IpPreference``) and, on the network that holds nothing, judges the answer of the family the
  attempt prefers: it reached Happy Eyeballs before the other one or before the timer the attempt had set ran out, else the run is a lab error. The two real attempts below are the cases the rule comes from.
* The held answer of the lab is released when the site has accepted a connection of the same client over the other family, never after a time; a time is only the guard, and a guard that ran out is a lab blocked.
* The A answer of a name of a network that says ``aaaa_first`` is sent after an AAAA answer of the name was sent to the same client in the same run: the first lookup of a run is ordered, a later one finds the AAAA already
  sent and does not wait. A and AAAA are not paired one for one: on Linux glibc sends both of a lookup together from one socket and returns only when it holds both, and the lookup of Firefox that asks the A alone comes from another.
"""
from __future__ import annotations

import datetime
import json
import socket
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_dns as dns  # noqa: E402
import _dualstack_heorder as he  # noqa: E402
import _dualstack_latency as latency  # noqa: E402
import _dualstack_services as services  # noqa: E402
from test_the_dualstack_control_reads_what_happy_eyeballs_was_given import DATA, HOST, attempt_lines, lab_log, served, unheld_log  # noqa: E402
from test_the_lab_network_holds_one_answer_of_a_name import BOTH, DEADLINE, Running, query, zone  # noqa: E402

pytestmark = pytest.mark.unit

STARTED = 1_800_000_000.0
#: The two attempts of the logs of the runs the rule comes from, cut to the lines of one attempt (the lines of Happy Eyeballs, from its ctor to its dtor, as Firefox wrote them): retail on the IPv4-only home (``cli4``), where the
#: attempt for ``dual.test`` was created with ipPref=1 and the AAAA never reached Happy Eyeballs (run 50536673850, ``names-only-literal``'s reference), and retail on the dual-stack home with a first startup, where the A reached it 59 ms
#: and the AAAA 60 ms after the call, with the timer of 24 ms set at the failure of the HTTPS record (run 50531001205, ``remote-cli46``'s reference).
NAMES_ONLY_LITERAL = DATA / "names-only-literal.retail.moz.log"
REMOTE_CLI46 = DATA / "remote-cli46.retail.moz.log"
DUAL = "dual.test"


def dual_rows() -> List[Dict[str, Any]]:
    """The two questions of ``dual.test`` as the lab's DNS records them on the network that holds nothing."""
    return [{"name": DUAL, "type": kind, "arrived_wall": 1.0, "sent_wall": 1.0001, "answered_after": 0.0001, "client": "unknown", "held": 0.0} for kind in ("AAAA", "A")]


def judge(path: Path, side: str = "retail", **keywords: Any) -> List[str]:
    return he.control(side, None, [DUAL], dual_rows(), [path], happy_eyeballs=True, **keywords)


def stamp(offset: float) -> str:
    return datetime.datetime.fromtimestamp(STARTED + offset, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f") + " UTC"


def attempt_with_timer(tmp_path: Path, name: str, https_at: float, answers: Dict[str, float], timer_ms: int = 24) -> List[Path]:
    """The log of one attempt (ipPref=0) of ``HOST`` whose HTTPS record failed at ``https_at`` and set its timer then, as Firefox writes it (``SetupTimer`` right after the answer that started the wait), and whose address answers came at ``answers``."""
    head = "[Parent 1: Socket Thread]: V/nsHttp "
    lines = [(0.0, "HappyEyeballsConnectionAttempt ctor 20abc retryWithoutTRR=0"), (0.0, "CreateHappyEyeballs ipPref=0")]
    for index in (0, 1, 2):
        lines += [(0.0, "HappyEyeballsEvent::Tag::SendDnsQuery id=%d hostname=%s" % (index, HOST)), (0.0, "HappyEyeballsConnectionAttempt::SetupDnsFlags [this=20abc aType=%d] " % index)]
    lines += [(https_at, "HappyEyeballsConnectionAttempt::OnHTTPSRecord 20abc status=804b001e id=0"), (https_at, "HappyEyeballsConnectionAttempt::SetupTimer to %dms [this=20abc]." % timer_ms)]
    lines += [(offset, "HappyEyeballsConnectionAttempt::On%sRecord: this=20abc status 0 id=%d" % (kind, 1 if kind == "AAAA" else 2)) for kind, offset in answers.items()]
    lines.append((max(answers.values()) + 0.001, "HappyEyeballsConnectionAttempt dtor 20abc"))
    path = tmp_path / (name + ".moz.log")
    path.write_text("".join("%s - %s%s\n" % (stamp(offset), head, text) for offset, text in sorted(lines, key=lambda item: item[0])), encoding="utf-8")
    return [path]


# ---------------------------------------------------------------------------------------------------------------------------------------------- what the control reads of an attempt

def test_the_preference_and_the_instant_of_the_first_timer_are_read_from_the_log_of_the_attempt():
    (attempt,) = he.read_attempts(NAMES_ONLY_LITERAL.read_text(encoding="utf-8").splitlines())
    assert getattr(attempt, "ip_pref", None) == 1, "CreateHappyEyeballs ipPref=1 is the line after the ctor of the attempt: it prefers IPv4"
    assert attempt.timer_ms == 24 and getattr(attempt, "timer_at", None) is not None and abs((attempt.timer_at - attempt.started) - 0.000327) < 0.00002, "the first SetupTimer line, 24 ms, 327 us after the call"
    (remote,) = he.read_attempts(REMOTE_CLI46.read_text(encoding="utf-8").splitlines())
    assert getattr(remote, "ip_pref", None) == 0 and remote.timer_ms == 24 and abs((getattr(remote, "timer_at", 0.0) - remote.started) - 0.000096) < 0.00002


def test_the_preference_line_belongs_to_the_attempt_whose_ctor_came_just_before_it():
    def stamp(offset: float) -> str:
        import datetime
        return datetime.datetime.fromtimestamp(STARTED + offset, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f") + " UTC"

    lines = []
    for index, (pointer, pref) in enumerate((("aaa", 0), ("bbb", 1), ("ccc", None))):
        lines.append("%s - [Parent 1: Socket Thread]: V/nsHttp HappyEyeballsConnectionAttempt ctor %s retryWithoutTRR=0" % (stamp(index * 0.001), pointer))
        if pref is not None:
            lines.append("%s - [Parent 1: Socket Thread]: V/nsHttp CreateHappyEyeballs ipPref=%d" % (stamp(index * 0.001), pref))
    assert [getattr(a, "ip_pref", "missing") for a in he.read_attempts(lines)] == [0, 1, None], "an attempt whose ctor has no preference line after it has none"


# ---------------------------------------------------------------------------------------------------------------------------------------------- the preferred answer on the network that holds nothing

def test_a_client_with_ipv4_only_that_prefers_the_a_and_got_it_first_is_in_the_conditions_of_the_lab_though_the_aaaa_never_came():
    """names-only-literal: ipPref=1, the A reached Happy Eyeballs 0.34 ms after the call, the IPv4 connection succeeded 7.4 ms after it, the AAAA never reached it. The lab had nothing to order: the preferred answer was first."""
    assert judge(NAMES_ONLY_LITERAL) == []


def test_a_run_whose_preferred_aaaa_came_after_the_a_and_after_its_timer_is_a_lab_error_and_the_message_says_what_was_seen():
    """remote-cli46: ipPref=0, the timer of 24 ms was set at the failure of the HTTPS record (+0.1 ms), the A reached Happy Eyeballs at +59.3 ms and the AAAA at +59.7 ms: the machine ordered the two answers, not the lab."""
    problems = judge(REMOTE_CLI46)
    assert len(problems) == 1, problems
    text = problems[0]
    assert text.startswith("retail %s: lab error: retail was outside the conditions of the lab: " % DUAL), text
    assert "the AAAA answer, the one the attempt prefers (ipPref=0)" in text and "after the A answer" in text, text
    assert "A +59 ms" in text and "AAAA +60 ms" in text and "the timer was set at +0 ms for 24 ms" in text, "the inputs: when each answer reached Happy Eyeballs, the timer and the instant it was set: %s" % text
    assert "the lab's DNS sent it" in text, "and when the lab sent each answer"


def test_the_timer_runs_out_at_the_instant_of_its_line_plus_its_length_not_at_the_start_of_the_attempt(tmp_path):
    """The HTTPS record failed late (+30 ms) and the timer of 24 ms was set then: it runs out at +54 ms. The preferred AAAA that reached Happy Eyeballs at +40 ms, after the A at +31 ms, is inside the wait; at +60 ms it is not."""
    inside = he.control("ours", None, [HOST], unheld_log(STARTED), attempt_with_timer(tmp_path, "inside", 0.030, {"A": 0.031, "AAAA": 0.040}), happy_eyeballs=True)
    assert inside == []
    beyond = he.control("ours", None, [HOST], unheld_log(STARTED), attempt_with_timer(tmp_path, "beyond", 0.030, {"A": 0.031, "AAAA": 0.060}), happy_eyeballs=True)
    assert len(beyond) == 1 and "lab error" in beyond[0] and "6 ms after the timer it had set ran out (the timer was set at +30 ms for 24 ms)" in beyond[0], beyond


def test_an_attempt_that_prefers_the_a_and_got_it_after_the_aaaa_and_after_its_timer_is_a_lab_error(tmp_path):
    started = STARTED
    inside = he.control("ours", None, [HOST], unheld_log(started), served(tmp_path, started, {"AAAA": 0.003, "A": 0.020}, 24, ip_pref=1), happy_eyeballs=True)
    assert inside == [], "the A reached Happy Eyeballs inside the timer"
    (tmp_path / "b").mkdir()
    beyond = he.control("ours", None, [HOST], unheld_log(started), served(tmp_path / "b", started, {"AAAA": 0.003, "A": 0.040}, 24, ip_pref=1), happy_eyeballs=True)
    assert len(beyond) == 1 and "lab error: ours was outside the conditions of the lab" in beyond[0] and "the A answer, the one the attempt prefers (ipPref=1)" in beyond[0], beyond


def test_an_attempt_of_one_family_has_no_race_to_judge(tmp_path):
    started = STARTED
    for pref in (2, 3):      # Ipv6Only, Ipv4Only (the enum of Firefox 159)
        (tmp_path / str(pref)).mkdir()
        assert he.control("ours", None, [HOST], unheld_log(started), served(tmp_path / str(pref), started, {"A": 0.003}, 24, ip_pref=pref), happy_eyeballs=True) == [], pref


def test_an_attempt_with_no_preference_line_is_not_measured_and_is_a_problem(tmp_path):
    started = STARTED
    problems = he.control("ours", None, [HOST], unheld_log(started), served(tmp_path, started, {"AAAA": 0.003}, 24, ip_pref=None), happy_eyeballs=True)
    assert len(problems) == 1 and "not measured" in problems[0] and "ipPref" in problems[0], problems
    (tmp_path / "held").mkdir()
    held = he.control("ours", "A", [HOST], lab_log(started, "A", 0.080), served(tmp_path / "held", started, {"AAAA": 0.003}, 24, ip_pref=None), happy_eyeballs=True)
    assert len(held) == 1 and "not measured" in held[0], "on a network that holds a type too: an absence is not an accord"


# ---------------------------------------------------------------------------------------------------------------------------------------------- the lab's records: what released the answer, and the order

def test_a_held_answer_with_no_accept_to_release_it_is_a_problem_whatever_time_it_waited(tmp_path):
    """The lab that held the AAAA a long time and did not say the accept of the IPv4 connection released it: the hold was a time."""
    started = STARTED
    files = served(tmp_path, started, {"A": 0.003, "AAAA": 0.080}, 24)
    problems = he.control("ours", "AAAA", [HOST], lab_log(started, "AAAA", 10.0, released_on=None), files, happy_eyeballs=True)
    assert len(problems) == 1 and "held the AAAA answer" in problems[0] and "did not release it" in problems[0], problems
    assert he.control("ours", "AAAA", [HOST], lab_log(started, "AAAA", 0.080), files, happy_eyeballs=True) == []


def test_a_guard_that_ran_out_is_a_lab_blocked_and_is_named_so(tmp_path):
    started = STARTED
    files = served(tmp_path, started, {"A": 0.003, "AAAA": 0.080}, 24)
    problems = he.control("ours", "AAAA", [HOST], lab_log(started, "AAAA", 10.0, released_on="guard"), files, happy_eyeballs=True)
    assert len(problems) == 1 and problems[0].startswith("ours %s: blocked: " % HOST) and "for the client unknown" in problems[0], problems
    rows = [dict(row, order="after-aaaa", order_guard_expired=row["type"] == "A") for row in unheld_log(started)]
    (tmp_path / "order").mkdir()
    order = he.control("retail", None, [HOST], rows, served(tmp_path / "order", started, {"AAAA": 0.003, "A": 0.004}, 24), happy_eyeballs=True)
    assert len(order) == 1 and order[0].startswith("retail %s: blocked: " % HOST) and "AAAA answer of %s having been sent first to the client unknown" % HOST in order[0], order


def test_a_guard_that_ran_out_for_a_name_the_browser_asked_one_type_of_is_a_lab_blocked_too(tmp_path):
    """IPv6 off in the browser: the A alone was asked, and it went at its guard. The control judges no race there, and says the lab was blocked."""
    started = STARTED
    rows = [dict(row, order="after-aaaa", order_guard_expired=True, client="cli46") for row in unheld_log(started) if row["type"] == "A"]
    problems = he.control("ours", None, [HOST], rows, served(tmp_path, started, {"A": 0.003}, 24, ip_pref=3), happy_eyeballs=True)
    assert len(problems) == 1 and problems[0].startswith("ours %s: blocked: " % HOST) and "AAAA answer of %s having been sent first to the client cli46" % HOST in problems[0], problems
    held = [dict(row, released_on="guard", client="cli46") for row in lab_log(started, "A", 10.0, released_on=None) if row["type"] == "A"]
    (tmp_path / "held").mkdir()
    problems = he.control("ours", "A", [HOST], held, served(tmp_path / "held", started, {"A": 0.003}, 24, ip_pref=3), happy_eyeballs=True)
    assert len(problems) == 1 and "blocked: " in problems[0] and "held A answer" in problems[0] and "the client cli46" in problems[0], problems


def test_a_network_that_says_aaaa_first_has_the_lab_say_the_a_was_sent_after_the_aaaa(tmp_path):
    started = STARTED
    files = served(tmp_path, started, {"AAAA": 0.003, "A": 0.004}, 24)
    ordered = [dict(row, order="after-aaaa", order_guard_expired=False) if row["type"] == "A" else row for row in unheld_log(started)]
    assert he.control("ours", None, [HOST], ordered, files, happy_eyeballs=True, aaaa_first=True) == []
    problems = he.control("ours", None, [HOST], unheld_log(started), files, happy_eyeballs=True, aaaa_first=True)
    assert len(problems) == 1 and "was to send the AAAA answer first" in problems[0] and "order None" in problems[0], problems


# ---------------------------------------------------------------------------------------------------------------------------------------------- the profile

def test_the_profile_of_a_network_that_sends_the_aaaa_first_lists_the_names_and_a_held_type_cannot_come_with_it(tmp_path):
    profile = tmp_path / "latency.json"
    with pytest.raises(ValueError):
        latency.write_network(profile, he.HELD_AAAA, [BOTH], aaaa_first=True)
    with pytest.raises(ValueError):
        latency.write_profile(profile, he.HELD_A, [BOTH], 1.0, aaaa_first=True)
    latency.write_network(profile, None, [BOTH], aaaa_first=True)
    on = latency.Profile(profile)
    assert on.aaaa_first(BOTH) and not on.aaaa_first("v4only.test") and on.release_of(BOTH, "A") == latency.AFTER_AAAA and on.release_of(BOTH, "AAAA") is None and on.release_of("v4only.test", "A") is None
    assert on.delay_of(BOTH, "A") == 0.0, "the A is ordered, not held: its record says held 0"
    assert json.loads(profile.read_text(encoding="utf-8"))["aaaa_first"] is True
    latency.write_network(profile, None, [BOTH])
    assert not latency.Profile(profile).aaaa_first(BOTH) and json.loads(profile.read_text(encoding="utf-8"))["aaaa_first"] is False, "the default is the network that holds nothing"


def test_the_channel_of_the_accepts_is_derived_from_the_profile_file_and_counts_the_connections_of_a_client_and_a_family(tmp_path):
    profile = latency.Profile(tmp_path / "latency.json")
    reader = latency.Profile(tmp_path / "latency.json")      # another process: the same path, its own object
    assert reader.accepts.count("cli46", 4) == 0, "no file yet is no connection accepted"
    profile.accepts.record("cli46", 4)
    profile.accepts.record("cli46", 4)
    profile.accepts.record("cli46", 6)
    profile.accepts.record("cli4", 4)
    assert reader.accepts.count("cli46", 4) == 2 and reader.accepts.count("cli46", 6) == 1 and reader.accepts.count("cli4", 4) == 1 and reader.accepts.count("cli6", 4) == 0
    assert reader.accepts.count(None, 4) == 3 and reader.accepts.count(None, 6) == 1, "every client, for a reader that does not know whose question it answers"
    assert latency.Accepts(None).count("cli46", 4) == 0 and latency.Accepts(None).record("cli46", 4) is None


# ---------------------------------------------------------------------------------------------------------------------------------------------- the lab's DNS

def raw_profile(path: Path, held: Optional[str], names: List[str], seconds: float, aaaa_first: bool) -> None:
    """The file the harness writes, as the servers read it (its keys are the contract between the two): written here by hand."""
    path.write_text(json.dumps({"held": held, "names": names, "seconds": seconds, "aaaa_first": aaaa_first}, sort_keys=True) + "\n", encoding="utf-8")


def test_the_a_asked_first_is_answered_after_the_aaaa_on_a_network_that_sends_the_aaaa_first(tmp_path):
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        assert lab.ask_together(BOTH, ("A", "AAAA")) == ["AAAA", "A"], "the A was sent first on the wire and the lab answered the AAAA first"
        rows = lab.log()
    a = next(r for r in rows if r["type"] == "A")
    aaaa = next(r for r in rows if r["type"] == "AAAA")
    assert a.get("order") == "after-aaaa" and a.get("order_guard_expired") is False, a
    assert a["sent_mono"] >= aaaa["sent_mono"], "the A answer was sent after the AAAA answer"
    assert a["held"] == 0.0 and aaaa["held"] == 0.0 and "order" not in aaaa, "nothing is held by time, and only the A is ordered"


def test_the_aaaa_asked_first_leaves_the_a_nothing_to_wait_for(tmp_path):
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        assert lab.ask_together(BOTH, ("AAAA", "A")) == ["AAAA", "A"]
        rows = lab.log()
    assert next(r for r in rows if r["type"] == "A").get("order") == "after-aaaa"


def test_a_later_lookup_of_the_run_finds_the_aaaa_already_sent_and_its_a_does_not_wait(tmp_path):
    """The first lookup of a run is ordered (its A waits for its AAAA); the lookups that follow in the same run, of both types or of the A alone, find the AAAA sent and go out at once, never at the guard."""
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        assert lab.ask_together(BOTH, ("A", "AAAA")) == ["AAAA", "A"]
        assert sorted(lab.ask_together(BOTH, ("A", "AAAA"))) == ["A", "AAAA"], "the second lookup of the run: both answers came, the A with no wait"
        assert lab.ask_together(BOTH, ("A",)) == ["A"], "the A alone of a later lookup waited for an AAAA that no one asks"
        rows = lab.log()
    a_rows = [r for r in rows if r["type"] == "A"]
    assert len(a_rows) == 3, rows
    assert [(r.get("order"), r.get("order_guard_expired")) for r in a_rows] == [("after-aaaa", False)] * 3, "no A of the run went out at its guard"


def test_the_a_of_the_pair_glibc_sends_from_one_socket_and_the_a_asked_alone_from_another_both_go_after_the_aaaa_of_the_pair(tmp_path):
    """On Linux glibc sends the A and the AAAA of a lookup together from ONE socket (two identifiers) and returns only when it holds both, while the lookup of Firefox that asks the A alone comes from another socket: two A
    questions and one AAAA question of the name. Each A goes out after the AAAA, none at the guard (30 s), so that glibc is given its AAAA and Happy Eyeballs receives it."""
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        alone, pair = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            for sock in (alone, pair):
                sock.settimeout(DEADLINE)
            alone.sendto(query(BOTH, "A", 11), ("127.0.0.1", lab.port))
            pair.sendto(query(BOTH, "A", 21), ("127.0.0.1", lab.port))
            pair.sendto(query(BOTH, "AAAA", 22), ("127.0.0.1", lab.port))
            got = {"alone": [], "pair": []}
            for label, sock, count in (("pair", pair, 2), ("alone", alone, 1)):
                for _ in range(count):
                    try:
                        packet, _source = sock.recvfrom(4096)
                    except socket.timeout:
                        pytest.fail("the lookup of the %s got %s of its %d answers within the deadline: an A waited for an AAAA that was already sent (the guard is 30 s)" % (label, got[label], count))
                    got[label].append(struct.unpack(">H", packet[:2])[0])
        finally:
            alone.close()
            pair.close()
        rows = lab.log()
    assert got["pair"][0] == 22 and sorted(got["pair"]) == [21, 22] and got["alone"] == [11], got
    kinds = [r["type"] for r in rows]
    assert sorted(kinds) == ["A", "A", "AAAA"], kinds
    a_rows = [r for r in rows if r["type"] == "A"]
    aaaa = next(r for r in rows if r["type"] == "AAAA")
    assert all(r["sent_mono"] >= aaaa["sent_mono"] for r in a_rows), "the AAAA answer was sent before both A answers: %s" % [(r["type"], r["sent_mono"]) for r in rows]
    assert len(a_rows) == 2 and all(r.get("order") == "after-aaaa" and r.get("order_guard_expired") is False for r in a_rows), a_rows


def test_a_name_the_profile_does_not_list_is_answered_in_the_order_it_was_asked_on_a_network_that_sends_the_aaaa_first(tmp_path):
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        assert lab.ask_together("v4only.test", ("A", "AAAA")) == ["A", "AAAA"]
        rows = lab.log()
    assert all("order" not in r for r in rows if r["name"] == "v4only.test")


def test_an_a_with_no_aaaa_to_follow_goes_when_its_guard_runs_out_and_the_record_says_so(tmp_path):
    """IPv6 off in the browser on a network that says the AAAA is first: the A has no AAAA to wait for. It goes, at the guard, and the record names it (the control reads that as a lab blocked)."""
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 0.05, True)
        assert lab.ask_together(BOTH, ("A",)) == ["A"]
        rows = lab.log()
    assert rows[0].get("order") == "after-aaaa" and rows[0].get("order_guard_expired") is True, rows


def test_the_a_that_the_guard_let_go_does_not_release_the_a_of_the_next_run_before_its_aaaa(tmp_path):
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 0.05, True)
        assert lab.ask_together(BOTH, ("A",)) == ["A"]      # by the guard: no AAAA came
        raw_profile(lab.profile, None, [BOTH], 30.25, True)
        assert lab.ask_together(BOTH, ("A", "AAAA")) == ["AAAA", "A"]
        rows = lab.log()
    assert [r.get("order_guard_expired") for r in rows if r["type"] == "A"] == [True, False]


def test_the_aaaa_answers_of_a_run_that_was_left_behind_do_not_release_the_a_of_the_next_run(tmp_path):
    """The lab's DNS lives for many runs and the harness writes the profile before each of them: two AAAA answers of a run (a browser that asked more AAAA than A) are not the AAAA the A of the next run waits for."""
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        for ident in (1, 2):
            assert lab.ask_together(BOTH, ("AAAA",)) == ["AAAA"]
        lab.log()
        raw_profile(lab.profile, None, [BOTH], 30.25, True)      # the profile of the next run
        hold = lab.server._hold_of(dns.parse(query(BOTH, "A", 9)), "127.0.0.1", None)
        assert hold is not None and hold.kind == latency.AFTER_AAAA and not hold.ready(), "the A of the next run goes out before its own AAAA: an AAAA of the run before released it"


def test_the_a_asked_first_in_a_run_after_one_with_more_aaaa_than_a_is_answered_after_its_aaaa(tmp_path):
    with Running(tmp_path) as lab:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        for ident in (1, 2):
            assert lab.ask_together(BOTH, ("AAAA",)) == ["AAAA"]
        lab.log()
        raw_profile(lab.profile, None, [BOTH], 30.25, True)
        assert lab.ask_together(BOTH, ("A", "AAAA")) == ["AAAA", "A"], "the A of the next run went out before its AAAA"
        rows = lab.log()
    a = [r for r in rows if r["type"] == "A"][-1]
    assert a.get("order") == "after-aaaa" and a.get("order_guard_expired") is False, a


def test_a_held_answer_is_ready_when_a_connection_of_its_client_over_the_other_family_was_accepted_after_its_question(tmp_path):
    profile = tmp_path / "latency.json"
    raw_profile(profile, "AAAA", [BOTH], 30.0, False)
    server = dns.ZoneServer(["127.0.0.1"], 0, zone(), None, "test", latency.Profile(profile))
    accepts = latency.Profile(profile).accepts
    accepts.record("unknown", 4)      # a connection accepted BEFORE the question: it releases nothing
    held = server._hold_of(dns.parse(query(BOTH, "AAAA", 7)), "127.0.0.1", None)
    assert held is not None and held.kind == latency.ACCEPT and not held.ready(), "the accept that came before the question is not the one waited for"
    accepts.record("unknown", 6)
    assert not held.ready(), "a connection over the family of the held answer is not the one waited for"
    accepts.record("cli46", 4)
    assert not held.ready(), "a connection of another client is not the one waited for"
    accepts.record("unknown", 4)
    assert held.ready(), "the next IPv4 connection of its own client"
    other = server._hold_of(dns.parse(query(BOTH, "A", 8)), "127.0.0.1", None)
    assert other is None, "the type that is not held is sent at once"


# ---------------------------------------------------------------------------------------------------------------------------------------------- the services accept, the lab's DNS and DoH release

class _Lab:
    """The services of the lab on the loopback, the lab's DNS in this process, and the profile both read: the DNS and the site meet only through the profile file, as in the two processes of the lab."""

    def __init__(self, tmp_path: Path) -> None:
        self.profile = tmp_path / "latency.json"
        raw_profile(self.profile, "AAAA", [BOTH], 30.0, False)
        self.records: List[Dict[str, Any]] = []
        self.services = services.Services(services.loopback_plan(), tmp_path / "services", namespace="unit", latency=latency.Profile(self.profile))
        self.ports = self.services.start()
        self.dns = dns.ZoneServer(["127.0.0.1"], 0, zone(), self.records.append, "test", latency.Profile(self.profile))
        self.dns.start()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(DEADLINE)

    def close(self) -> None:
        self.sock.close()
        self.dns.stop()
        leftovers = self.services.stop()
        assert leftovers == [], "threads of the services outlived their close: %s" % leftovers

    def ask(self, kind: str, ident: int) -> None:
        self.sock.sendto(query(BOTH, kind, ident), ("127.0.0.1", self.dns.ports[("127.0.0.1", "udp")]))

    def answered(self) -> int:
        try:
            packet, _source = self.sock.recvfrom(4096)
        except socket.timeout:
            pytest.fail("no answer came: the held AAAA was not released by the accept of the connection of its client over IPv4 (and its guard is 30 s)")
        return struct.unpack(">H", packet[:2])[0]

    def connect(self, family: int) -> None:
        address = "127.0.0.1" if family == 4 else "::1"
        with socket.create_connection((address, self.ports["site"]), timeout=DEADLINE):
            pass


def test_the_site_that_accepts_the_ipv4_connection_of_a_client_releases_its_held_aaaa(tmp_path):
    lab = _Lab(tmp_path)
    try:
        lab.ask("AAAA", 1)
        lab.ask("A", 2)
        assert lab.answered() == 2, "the A is answered at once, the AAAA is held"
        lab.connect(4)      # what Happy Eyeballs does after the A: the site accepts, the lab's DNS (another process in the lab) reads it in the profile's folder
        assert lab.answered() == 1, "the AAAA goes out when the IPv4 connection of its client was accepted"
        lab.dns.flush()
        rows = {r["type"]: r for r in lab.records}
    finally:
        lab.close()
    assert rows["AAAA"].get("released_on") == "accept" and "released_on" not in rows["A"], rows
    assert rows["AAAA"]["held"] == 30.0, "the record keeps the guard it was given"


def test_the_doh_of_the_lab_holds_its_answer_until_the_same_accept(tmp_path):
    import _doh_servers as doh

    lab = _Lab(tmp_path)
    try:
        reply = lab.services.doh._answer("4", "POST", doh.DOH_PATH, "application/dns-message", doh.encode_query(BOTH, doh.QTYPE_AAAA, 1))
        due = 100.0 + reply.delay      # what the h2 loop of the DoH computes when it holds an answer, and compares with the clock
        assert not (due <= 100.0), "the answer is held while nothing was accepted"
        lab.connect(4)
        assert doh.wait_until(lambda: due <= 100.0, DEADLINE), "the IPv4 connection the site accepted does not release it (the accept is read in the worker of the site, after the connect returned)"
        plain = lab.services.doh._answer("4", "POST", doh.DOH_PATH, "application/dns-message", doh.encode_query(BOTH, doh.QTYPE_A, 2))
        assert plain.delay == 0.0, "the other type is sent at once"
    finally:
        lab.close()


def test_the_doh_of_the_lab_counts_the_aaaa_answers_of_the_run_that_asks_and_not_those_of_a_run_left_behind(tmp_path):
    import _doh_servers as doh

    lab = _Lab(tmp_path)
    try:
        raw_profile(lab.profile, None, [BOTH], 30.0, True)
        for ident in (1, 2):
            lab.services.doh._answer("4", "POST", doh.DOH_PATH, "application/dns-message", doh.encode_query(BOTH, doh.QTYPE_AAAA, ident))
        raw_profile(lab.profile, None, [BOTH], 30.25, True)      # the profile of the next run
        asked = lab.services.doh._answer("4", "POST", doh.DOH_PATH, "application/dns-message", doh.encode_query(BOTH, doh.QTYPE_A, 3))
        due = 100.0 + asked.delay
        assert not (due <= 100.0), "the A of the next run goes out before its own AAAA: an AAAA of the run before released it"
        lab.services.doh._answer("4", "POST", doh.DOH_PATH, "application/dns-message", doh.encode_query(BOTH, doh.QTYPE_AAAA, 4))
        assert due <= 100.0, "the AAAA of its own run releases it"
    finally:
        lab.close()
