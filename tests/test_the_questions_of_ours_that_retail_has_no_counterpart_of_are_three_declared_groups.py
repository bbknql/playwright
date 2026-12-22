"""``name.questions`` and ``machine.questions`` count the same perimeter on both sides: ours is retail plus three declared groups, each with the count of its own source, and red both ways (a question beyond them, a declared group gone).

THE THREE GROUPS (``_dualstack_machine_resolver``, ``GROUP_MEASURE``, ``GROUP_PINGS``, ``GROUP_GENERATOR``), all wanted by the product and none readable by a page:

* (a) THE MEASURE OF THE EXIT of the core: ``LOOKUPS_PER_MEASURE`` of each of A and AAAA for each measure, the measures of a cell read from its roads (``gateway_measures``, ``machine_expectation``), never written by hand;
* (b) THE PING PROCESSES: ``firefox --backgroundtask pingsender`` processes the close of ours starts, at most one question of each of A and AAAA for each, their NUMBER read from the tree of the run (``ProcessTree.processes``, ``record["machine_resolver"]["processes"]``);
* (c) THE GENERATOR OF THE SECURITY STATE: the first browser of a cache of the core (``-headless -no-remote -profile <empty>``), identified by its command line (``role_of_command``), which asks the names of the services of Firefox and none of a proxy.

Each group has its tests below: the declared count is green, a question beyond it is red, and the group gone is red. Where the tree was not read (``processes`` is not in the record) the groups are not told apart and the column is read strictly, as before.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import pytest

import _dualstack_machine_resolver as mr
import _dualstack_matrix as m
import _dualstack_services as services

pytestmark = pytest.mark.unit

GATEWAY = services.GATEWAY_HOST.lower()
PROBE = "p0123456789ab.machine-resolver-probe.test"
HARNESS = 4000
CORE, BROWSER, PING_1, PING_2, GENERATOR, SOCKET_OF_PING = 100, 200, 300, 400, 500, 410
TREE = {CORE: "python.exe", BROWSER: "firefox.exe", PING_1: "firefox.exe", PING_2: "firefox.exe", GENERATOR: "firefox.exe", SOCKET_OF_PING: "firefox.exe"}
ROLES = {PING_1: mr.ROLE_PING, PING_2: mr.ROLE_PING, SOCKET_OF_PING: mr.ROLE_PING, GENERATOR: mr.ROLE_GENERATOR}
#: The command lines of a run of ours: the core, the browser of the session, two ping processes with a socket process of the second, and the generator (``default_argv`` of the core and the profile it adds).
COMMANDS = {
    CORE: ["python", "-m", "pytest"],
    BROWSER: ["firefox.exe", "-no-remote", "-profile", "P", "-juggler-pipe", "-headless", "about:blank"],
    PING_1: ["firefox.exe", "--backgroundtask", "pingsender", "https://incoming.telemetry.mozilla.org/submit/x", "C:/ping1"],
    PING_2: ["firefox.exe", "--backgroundtask", "pingsender", "https://incoming.telemetry.mozilla.org/submit/y", "C:/ping2"],
    SOCKET_OF_PING: ["firefox.exe", "-contentproc", "--channel=1", "socket"],
    GENERATOR: ["firefox.exe", "-headless", "-no-remote", "-profile", "W"],
}


# ---------------------------------------------------------------------------------------------------------------------------------------------- the processes of each group are told apart by their command line

def test_a_ping_process_the_generator_and_a_browser_of_the_session_are_told_apart_by_their_command_line():
    from invisible_core import _security_state_generate as generation

    generator_line = generation.default_argv("firefox.exe") + ["-profile", "W"]
    assert mr.role_of_command("firefox.exe", generator_line) == mr.ROLE_GENERATOR, "the line the core launches for the generation of the security state (``default_argv`` and the profile it adds)"
    assert mr.role_of_command("firefox.exe", COMMANDS[BROWSER]) is None, "the browser of the session has -juggler-pipe: it is a browser, headless or not"
    assert mr.role_of_command("firefox.exe", ["firefox.exe", "-no-remote", "-profile", "P", "-marionette"]) is None
    assert mr.role_of_command("firefox.exe", COMMANDS[PING_1]) == mr.ROLE_PING == mr.role_of_command("firefox", ["firefox", "-backgroundtask", "pingsender", "u", "p"])
    assert mr.role_of_command("firefox.exe", ["firefox.exe", "--backgroundtask", "other"]) is None, "another background task is no ping process"
    assert mr.role_of_command("pingsender.exe", ["pingsender.exe", "https://x", "p"]) is None, "retail's own program of the pings is not the engine's background task"
    assert mr.role_of_command("python.exe", ["python", "-headless", "-no-remote", "-profile", "x"]) is None, "only the browser's image can be one of them"
    assert mr.role_of_command("firefox.exe", None) is None and mr.role_of_command("firefox.exe", []) is None, "a command line that could not be read is a browser or the core, as before"
    assert mr.role_of_command("firefox.exe", COMMANDS[SOCKET_OF_PING]) is None, "a child of a ping process has no role of its own: it takes its parent's (ProcessTree.roles)"


def snapshot() -> List[Any]:
    return [(CORE, 1, "python.exe", 10.0), (BROWSER, CORE, "firefox.exe", 11.0), (PING_1, BROWSER, "firefox.exe", 12.0), (PING_2, BROWSER, "firefox.exe", 12.1), (SOCKET_OF_PING, PING_2, "firefox.exe", 12.2),
            (GENERATOR, CORE, "firefox.exe", 13.0), (777, 1, "svchost.exe", 5.0)]


def test_the_number_of_ping_processes_and_of_generators_is_read_from_the_tree_of_the_run_and_a_child_of_a_ping_takes_its_role():
    tree = mr.ProcessTree(CORE, read=snapshot, read_command=lambda pid: COMMANDS.get(pid))
    tree.observe()
    assert tree.stop() == {pid: name for pid, name in TREE.items()}
    assert tree.processes() == {mr.ROLE_PING: 2, mr.ROLE_GENERATOR: 1}, "the socket process of a ping is one process of the ping group's tree and not a third ping"
    assert tree.roles() == ROLES
    blind = mr.ProcessTree(CORE, read=snapshot)
    blind.observe()
    assert blind.processes() == {mr.ROLE_PING: 0, mr.ROLE_GENERATOR: 0} and blind.roles() == {}, "a reader of the processes that is not the real one reads no command line: no role is given"
    one = mr.ProcessTree(CORE, read=lambda: [row for row in snapshot() if row[0] not in (PING_2, SOCKET_OF_PING)], read_command=lambda pid: COMMANDS.get(pid))
    one.observe()
    assert one.processes()[mr.ROLE_PING] == 1, "the number is what the run had, not a constant"


# ---------------------------------------------------------------------------------------------------------------------------------------------- the readings of Windows: each question goes to the group of the process that asked

def event(name: str, kind: str, pid: int, options: Optional[int] = None) -> Dict[str, Any]:
    found = {"name": name, "type": kind, "pid": pid, "record": 1}
    if options is not None:
        found["options"] = options      # the QueryOptions of the event 3006; an event with none says nothing of the TTL (the tests above are made so)
    return found


def windows(*asked: Dict[str, Any], with_roles: bool = True, processes: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    events = [event(PROBE, "A", HARNESS)] + list(asked)
    found = mr.windows_record(events, TREE, HARNESS, PROBE, [{"name": PROBE}], roles=ROLES if with_roles else None, processes=processes)
    assert found["lab_error"] is None, found
    return found


def both_types(name: str, pid: int, times: int = 1) -> List[Dict[str, Any]]:
    return [event(name, kind, pid) for _ in range(times) for kind in ("A", "AAAA")]


def expectation(measures: int = 1, **more: Any) -> Any:
    return mr.Expectation(frozenset({"dual.test"}), {GATEWAY: measures}, **more)


def findings(ours: Dict[str, Any], retail: Dict[str, Any], wanted: Any) -> List[str]:
    return [d.signature for d in mr.check(ours, retail, wanted)[0]]


def retail_record() -> Dict[str, Any]:
    return windows(*both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), with_roles=False)


COUNTS = {mr.ROLE_PING: 2, mr.ROLE_GENERATOR: 1}


def test_the_questions_of_a_ping_process_and_of_the_generator_are_counted_in_a_group_of_their_own_on_windows():
    found = windows(*both_types(GATEWAY, PING_1), *both_types(GATEWAY, SOCKET_OF_PING), event("incoming.telemetry.mozilla.org", "A", GENERATOR), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert found["counts"] == {"browser": {"dual.test/A": 1}, "core": {}, mr.ROLE_PING: {GATEWAY + "/A": 2, GATEWAY + "/AAAA": 2}, mr.ROLE_GENERATOR: {"incoming.telemetry.mozilla.org/A": 1}}
    assert found["processes"] == COUNTS
    plain = windows(event("dual.test", "A", BROWSER))
    assert "processes" not in plain and set(plain["counts"]) == {"browser", "core"}, "a record made with no reading of the processes is as it always was"
    unseparated = windows(*both_types(GATEWAY, PING_1), with_roles=False)
    assert unseparated["counts"]["browser"] == {GATEWAY + "/A": 1, GATEWAY + "/AAAA": 1}, "with no roles the question of a ping process is a question of a browser"


# ---------------------------------------------------------------------------------------------------------------------------------------------- group (a): the measure of the exit of the core

def asked_of_the_gateway(*kinds: str) -> List[Dict[str, Any]]:
    return [{"name": GATEWAY, "type": kind, "client": m.lab.PROXY_CLIENT} for kind in kinds]


def test_a_measure_of_the_exit_is_declared_one_lookup_of_each_type_for_each_measure_and_the_cell_says_how_many_measures_it_makes():
    declared = mr.DeclaredNameQuestions(measures=1, pings=0)
    green, problems, ours, retail = m.check_name_questions(asked_of_the_gateway("A", "A"), asked_of_the_gateway("A"), declared=declared)
    assert green == [] and problems == [] and ours["name.questions"] == "A:2" and retail["name.questions"] == "A:1", "retail asks once, the measure of the exit asks once more"
    assert ours["name.questions.declared"] == "exit-measure 1 x A,AAAA; ping-processes 0 x A,AAAA; security-state-generator 0" and retail["name.questions.declared"] == "none"
    beyond, _problems, _ours, _retail = m.check_name_questions(asked_of_the_gateway("A", "A", "A"), asked_of_the_gateway("A"), declared=declared)
    assert [d.signature for d in beyond] == ["name.questions ours=A:3 retail=A:1"], "one question beyond retail and the measure is outside the three groups"
    gone, _problems, _ours, _retail = m.check_name_questions(asked_of_the_gateway("A"), asked_of_the_gateway("A"), declared=declared)
    assert [d.signature for d in gone] == ["name.questions ours=A:1 retail=A:1"], "the lookup of the measure is not there: the declared group is gone, and the declaration is to be taken out with the change that did it"
    two = mr.DeclaredNameQuestions(measures=2, pings=0)
    assert m.check_name_questions(asked_of_the_gateway("A", "AAAA", "A", "AAAA", "A", "AAAA"), asked_of_the_gateway("A", "AAAA"), declared=two)[0] == [], "two measures, two lookups of each type"
    assert m.check_name_questions(asked_of_the_gateway("A", "A", "A"), asked_of_the_gateway("A"), declared=two)[0] == [], "a type of which the machine asks no AAAA is no finding: the total is what has to be there"
    assert m.check_name_questions(asked_of_the_gateway("A", "A"), asked_of_the_gateway("A"), declared=two)[0] != [], "two measures need two lookups in total"
    strict = m.check_name_questions(asked_of_the_gateway("A", "A"), asked_of_the_gateway("A"))[0]
    assert [d.signature for d in strict] == ["name.questions ours=A:2 retail=A:1"], "without a reading of the processes the column is strict, as it was"


def test_the_engine_of_ours_asks_the_name_once_for_each_endpoint_where_retail_asks_once_for_each_origin_attribute_and_the_measures_are_still_judged():
    # gateway-several-addresses-context, run 50780337162: retail asked A:3,AAAA:3 (the outcome run 2, the context run 1: one for each origin attribute); ours 2 measures + 1 of the engine (one key for the endpoint, final 8, 0aa69d89e09) + no ping process whose question fell in the window.
    declared = mr.DeclaredNameQuestions(measures=2, pings=3)
    three = ("A", "AAAA") * 3
    assert m.check_name_questions(asked_of_the_gateway(*three), asked_of_the_gateway(*three), declared=declared)[0] == [], "2 measures + 1 question of the engine for each type is what ours asks, whatever the origin attributes of retail"
    assert m.check_name_questions(asked_of_the_gateway("A", "AAAA"), asked_of_the_gateway(*three), declared=declared)[0] != [], "one question of each type for two measures: the lookups of the measures are gone"
    assert m.check_name_questions(asked_of_the_gateway("A", "AAAA", "A", "AAAA", "A", "AAAA"), asked_of_the_gateway("A", "AAAA"), declared=declared)[0] == []
    assert m.check_name_questions(asked_of_the_gateway(*(("A", "AAAA") * 9)), asked_of_the_gateway(*three), declared=declared)[0] != [], "beyond retail, the measures and the ping processes is still outside the three groups"
    assert m.check_name_questions(asked_of_the_gateway("A", "A"), asked_of_the_gateway("A", "A", "A"), declared=mr.DeclaredNameQuestions(measures=1, pings=0))[0] == [], "the engine asks once where retail asks three times: not fewer than retail by itself"
    # the measures are still judged: of two measures, each type needs the engine's question plus one lookup for each measure (retail 3: at least 3 of each type); one measure lost is red
    two = mr.DeclaredNameQuestions(measures=2, pings=3)
    assert m.check_name_questions(asked_of_the_gateway(*(("A", "AAAA") * 2)), asked_of_the_gateway(*three), declared=two)[0] != [], "A:2,AAAA:2 against retail A:3,AAAA:3: the engine and only one of the two measures, the other is gone"
    assert m.check_name_questions(asked_of_the_gateway(*three), asked_of_the_gateway(*three), declared=two)[0] == [], "A:3,AAAA:3: the engine and both measures"
    assert m.check_name_questions(asked_of_the_gateway("A", "A", "AAAA", "AAAA", "AAAA"), asked_of_the_gateway(*three), declared=two)[0] != [], "a type of which one measure is gone, the other has both"
    assert m.check_name_questions(asked_of_the_gateway("A", "A"), asked_of_the_gateway("A"), declared=mr.DeclaredNameQuestions(measures=1, pings=0))[0] == [] and m.check_name_questions(asked_of_the_gateway("A"), asked_of_the_gateway("A"), declared=mr.DeclaredNameQuestions(measures=1, pings=0))[0] != []


def _arrived(*moments: float, kind: str = "A") -> List[Dict[str, Any]]:
    return [{"name": GATEWAY, "type": kind, "client": m.lab.PROXY_CLIENT, "arrived_wall": at, m.lab.TRAP_GATEWAY_FIELD: True} for at in moments]


def test_the_engine_of_ours_that_asks_once_for_the_endpoint_is_read_against_retail_that_asks_once_for_each_origin_attribute_and_is_red_when_ours_asks_as_retail_does():
    """The difference ``ours asks the name of the proxy once for the endpoint, retail once for each origin attribute`` (``_proxy_class_proxy_by_name``, \"THE QUESTIONS FOR THE NAME DO NOT GROW\", final 8, 0aa69d89e09) is measured here against retail's own reading of the same workload, through the check of the cell
    ``by-name-http-contexts-sites`` (``check_name_questions_flat``, columns ``name.questions.first`` and ``name.questions.whole``): retail's questions grow with the contexts and the sites (one for each origin attribute), the ones of ours do not; an engine of ours that asks as retail does (or more) is red there."""
    ends = [10.0, 11.0, 12.0, 13.0]
    retail_asked = _arrived(1.0, 2.0, 3.0, 10.5, 11.5, 12.5) + _arrived(1.0, 2.0, 3.0, 10.5, 11.5, 12.5, kind="AAAA")
    ours_asked = _arrived(1.0) + _arrived(1.0, kind="AAAA")
    retail_found, retail_shown = m.check_name_questions_flat(retail_asked, ends)
    ours_found, ours_shown = m.check_name_questions_flat(ours_asked, ends)
    assert [d.column for d in retail_found] == ["name.questions.flat"] and retail_shown["name.questions.whole"] == "A:6,AAAA:6", "retail asks for each origin attribute: its questions grow with the contexts and the sites"
    assert ours_found == [] and ours_shown == {"name.questions.first": "A:1,AAAA:1", "name.questions.whole": "A:1,AAAA:1"}, "the engine of ours asks once for the endpoint: its questions do not grow"
    assert ours_shown["name.questions.whole"] != retail_shown["name.questions.whole"], "the difference exists and is the one declared"
    as_retail, _shown = m.check_name_questions_flat(retail_asked, ends)
    assert [d.signature for d in as_retail] == ["name.questions.flat first visit=A:3,AAAA:3 whole workload=A:6,AAAA:6"], "an engine of ours that asks as retail does is red"


def test_the_measures_of_a_cell_are_read_from_its_roads_and_not_written():
    ports = m.Ports(40001, 443, 40002, 40003, {r.name: ("192.0.2.1", 41000 + n) for n, r in enumerate(m.all_roads())}, 40004, 40005)
    for cell_id, measures in (("by-name-http", 1), ("by-name-socks5-udp", 1), ("gateway-several-addresses", 1), ("by-name-socks5-context", 2), ("socks5-names-only", 0)):
        assert m.gateway_measures(m.cell_by_id(cell_id), ports) == measures, cell_id
    assert m.gateway_measures(m.cell_by_id("direct-cli46"), ports) == 0, "no proxy, no measure"


def test_the_questions_for_the_name_are_judged_against_the_declared_groups_through_the_cell_and_a_run_whose_tree_was_not_read_is_judged_strictly():
    cell = m.cell_by_id("by-name-socks5-udp")
    client = m.machine_client(cell, "windows")

    def linux(kinds: List[str], processes: Optional[Dict[str, int]]) -> m.RunData:
        record = {"machine_resolver": {"questions": [], "processes": processes}} if processes is not None else {}
        return m.RunData(record, trap_log=[dict(r, **{m.lab.TRAP_GATEWAY_FIELD: True}) for r in asked_of_the_gateway(*kinds)])

    def judged(ours: m.RunData, retail: m.RunData, measures: int = 1) -> m.CellResult:
        result = m.CellResult(cell.id, [])
        m.record_name_questions(result, [ours], [retail], client, measures=measures)
        return result

    retail = linux(["A"], None)
    green = judged(linux(["A", "A", "A", "A"], {mr.ROLE_PING: 2, mr.ROLE_GENERATOR: 0}), retail)
    assert [d for d in green.differences if d.column == "name.questions"] == [] and green.readings_ours["name.questions"] == "A:4" and green.readings_retail["name.questions"] == "A:1", "ours = retail 1 + 1 measure + 2 ping processes"
    assert green.readings_ours["name.questions.declared"].startswith("exit-measure 1 x A,AAAA; ping-processes 2 x A,AAAA")
    red = judged(linux(["A"] * 5, {mr.ROLE_PING: 2, mr.ROLE_GENERATOR: 0}), retail)
    assert [d.signature for d in red.differences] == ["name.questions ours=A:5 retail=A:1"]
    strict = judged(linux(["A"] * 4, None), retail)
    assert [d.signature for d in strict.differences] == ["name.questions ours=A:4 retail=A:1"] and "name.questions.declared" not in strict.readings_ours, "no reading of the tree: no group is told apart"
    assert m.declared_name_questions([linux(["A"], {mr.ROLE_PING: 3})], 2) == mr.DeclaredNameQuestions(2, 3), "the processes are the run's, the measures the cell's"
    assert m.declared_name_questions([linux(["A"], {mr.ROLE_PING: 3}), linux(["A"], {mr.ROLE_PING: 1})], 0) == mr.DeclaredNameQuestions(0, 4)
    assert m.declared_name_questions([linux(["A"], None)], 1) is None and m.declared_name_questions([], 1) is None


def test_on_windows_the_name_for_the_proxy_is_read_by_the_types_put_and_a_declared_group_adds_the_types_it_asks_and_no_other():
    declared = mr.DeclaredNameQuestions(measures=1, pings=2)
    pairs = lambda *kinds: [{"name": GATEWAY, "type": kind, "client": "home"} for kind in kinds]
    assert m.check_name_questions(pairs("A", "AAAA", "A"), pairs("A"), counted=False, declared=declared)[0] == [], "the core and the ping processes ask A and AAAA: a type beyond retail's that a declared group asks"
    assert m.check_name_questions(pairs("A", "AAAA"), pairs("A"), counted=False, declared=mr.DeclaredNameQuestions(0, 0))[0] != [], "no declared group asks AAAA"
    assert m.check_name_questions(pairs("A", "HTTPS"), pairs("A"), counted=False, declared=declared)[0] != [], "a type that no group asks is outside them"
    assert m.check_name_questions(pairs("A"), pairs("A", "AAAA"), counted=False, declared=declared)[0] != [], "a type that retail put and ours did not is less than retail"


# ---------------------------------------------------------------------------------------------------------------------------------------------- group (b): the ping processes of the close

def test_the_ping_processes_are_declared_one_question_of_each_type_for_each_process_and_the_number_is_the_runs():
    ours = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), *both_types(GATEWAY, PING_1), *both_types(GATEWAY, PING_2), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert findings(ours, retail_record(), expectation()) == [], "the browser as retail, the core at its one lookup, each of the two ping processes at one question of each type"
    beyond = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), *both_types(GATEWAY, PING_1, 2), *both_types(GATEWAY, PING_2), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert findings(beyond, retail_record(), expectation()) == ["machine.questions proxy name %s/A of the ping processes: ours 3 > 1 x 2 processes" % GATEWAY, "machine.questions proxy name %s/AAAA of the ping processes: ours 3 > 1 x 2 processes" % GATEWAY]
    fewer_processes = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), *both_types(GATEWAY, PING_1), *both_types(GATEWAY, PING_2), event("dual.test", "A", BROWSER), processes={mr.ROLE_PING: 1, mr.ROLE_GENERATOR: 0})
    assert len(findings(fewer_processes, retail_record(), expectation())) == 2, "the allowance is the number of processes the run had: two processes' questions, one process seen"
    unread = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), *both_types(GATEWAY, PING_1), event("dual.test", "A", BROWSER), with_roles=False)
    assert findings(unread, retail_record(), expectation()) == ["machine.questions proxy name %s/A of the browser: ours 2 > retail 1" % GATEWAY, "machine.questions proxy name %s/AAAA of the browser: ours 2 > retail 1" % GATEWAY], "with no reading of the tree a ping process is a browser: the old verdict"


def test_on_linux_the_ping_processes_add_one_question_of_each_type_each_to_the_total_of_ours():
    def linux(kinds: List[str], processes: Optional[Dict[str, int]]) -> Dict[str, Any]:
        records = [{"client": "clipx", "name": PROBE, "type": "A"}] + [{"client": "clipx", "name": GATEWAY, "type": kind} for kind in kinds]
        return mr.linux_record(records, "clipx", PROBE, processes)

    retail = linux(["A"], None)
    assert findings(linux(["A"] * 4, COUNTS), retail, expectation()) == [], "retail 1 + 1 lookup of the measure + 2 ping processes"
    assert findings(linux(["A"] * 5, COUNTS), retail, expectation()) == ["machine.questions proxy name %s/A: ours 5 > retail 1 + core 1 x 1 measure + ping processes 1 x 2" % GATEWAY]
    assert findings(linux(["A"] * 4, None), retail, expectation()) == ["machine.questions proxy name %s/A: ours 4 > retail 1 + core 1 x 1 measure" % GATEWAY], "no reading of the tree: no ping process is declared"
    assert linux(["A"], COUNTS)["processes"] == COUNTS and "processes" not in linux(["A"], None)


def test_a_declared_group_of_the_pings_that_is_gone_is_a_difference_where_the_rule_of_the_cell_says_the_run_has_them_and_not_otherwise():
    ours = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), processes={mr.ROLE_PING: 0, mr.ROLE_GENERATOR: 0})
    assert findings(ours, retail_record(), expectation()) == [], "the rule of the cell does not say the run has ping processes (the close may cut them before they start): none is no finding"
    gone = findings(ours, retail_record(), expectation(pings_expected=True))
    assert gone == ["machine.questions declared group ping-processes is gone: the tree of ours has no ping process"]
    there = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert findings(there, retail_record(), expectation(pings_expected=True)) == [], "two ping processes are there, whatever they asked"


def test_the_lookups_of_the_measures_that_the_core_no_longer_makes_are_a_difference_once_the_groups_are_measured():
    no_core = windows(*both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert findings(no_core, retail_record(), expectation()) == ["machine.questions proxy name %s of the core: the lookups of the measures of the exit are gone, ours 0 < 1 measure" % GATEWAY]
    assert findings(no_core, retail_record(), expectation(measures=0)) == [], "a cell with no measure at that name declares no lookup"
    unmeasured = windows(*both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER))
    assert findings(unmeasured, retail_record(), expectation()) == [], "where the tree was not read the old verdict stands: the ceiling alone"


# ---------------------------------------------------------------------------------------------------------------------------------------------- group (c): the generator of the security state

def test_the_generator_of_the_security_state_asks_its_own_names_and_none_of_a_proxy():
    own = "incoming.telemetry.mozilla.org"
    ours = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event(own, "A", GENERATOR), event(own, "A", GENERATOR), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert findings(ours, retail_record(), expectation()) == [], "a name that only the generator asks is its own: shown in the counts, not a name of ours that retail does not ask"
    assert ours["counts"][mr.ROLE_GENERATOR] == {own + "/A": 2}
    by_the_browser = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event(own, "A", BROWSER), event("dual.test", "A", BROWSER), processes=COUNTS)
    other = findings(by_the_browser, retail_record(), expectation())
    assert len(other) == 1 and other[0].startswith("machine.questions other %s: ours asked it" % own), "the same name asked by the browser is outside the groups"
    shared = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event(own, "A", GENERATOR), event(own, "A", BROWSER), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert len(findings(shared, retail_record(), expectation())) == 1, "a name that the browser asks too is not the generator's alone"
    proxy = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event(GATEWAY, "A", GENERATOR), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert findings(proxy, retail_record(), expectation()) == ["machine.questions proxy name %s/A of the generator of the security state: ours 1 > 0, it is given no proxy" % GATEWAY]


def test_a_generator_that_is_gone_is_a_difference_only_where_the_cell_says_the_run_has_one_because_it_runs_once_for_each_cache():
    no_generator = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), processes={mr.ROLE_PING: 0, mr.ROLE_GENERATOR: 0})
    assert findings(no_generator, retail_record(), expectation()) == [], "the state it makes is kept and copied into every profile: a run that has no generation is no regression"
    gone = findings(no_generator, retail_record(), expectation(generator_expected=True))
    assert gone == ["machine.questions declared group security-state-generator is gone: the tree of ours has no generator process"]
    has_one = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), processes={mr.ROLE_PING: 0, mr.ROLE_GENERATOR: 1})
    assert findings(has_one, retail_record(), expectation(generator_expected=True)) == []


# ---------------------------------------------------------------------------------------------------------------------------------------------- the questions of the TTL are a declared group of their own, and the counts above are of the entries

FLAG = 0x100000      # DNS_QUERY_DONT_RESET_TTL_VALUES of windns.h, the flag of the DnsQuery_A of necko for the TTL (GetAddrInfo.cpp:150-156)


def entries(name: str, pid: int, kinds: Any = ("A", "AAAA"), renewals: int = 0) -> List[Dict[str, Any]]:
    """What necko of Windows asks for each entry of its cache and for each type (``nsHostResolver.cpp:1665-1681``, ``GetAddrInfo.cpp:418-441``): the resolution, one more ``getaddrinfo`` and the ``DnsQuery_A`` with the flag of the TTL; each renewal one of each of the last two."""
    asked = []
    for kind in kinds:
        asked += [event(name, kind, pid, 0), event(name, kind, pid, 0), event(name, kind, pid, FLAG)]
        for _ in range(renewals):
            asked += [event(name, kind, pid, 0), event(name, kind, pid, FLAG)]
    return asked


def lookups(name: str, pid: int, kinds: Any = ("A", "AAAA")) -> List[Dict[str, Any]]:
    """The core (python) asks with ``getaddrinfo`` and has no question of the TTL."""
    return [event(name, kind, pid, 0) for kind in kinds]


def run_of_ours(*asked: Dict[str, Any], processes: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    return windows(*lookups(GATEWAY, CORE), *asked, processes=processes if processes is not None else {mr.ROLE_PING: 3, mr.ROLE_GENERATOR: 0})


def retail_with_ttl(*asked: Dict[str, Any]) -> Dict[str, Any]:
    return windows(*(asked or (*entries(GATEWAY, BROWSER), *entries("dual.test", BROWSER, ("A",)))), with_roles=False)


BROWSER_ENTRIES = (*entries(GATEWAY, BROWSER), *entries("dual.test", BROWSER, ("A",)))


def test_the_ping_of_windows_1_nine_events_of_three_processes_three_of_them_with_the_flag_is_three_entries_and_no_difference():
    # run 50841789782, windows.1: ``ping 9 > 1 x 3``; the 3 processes of the ping asked, each, one entry of the proxy name for A (3 events, 1 with the flag)
    pings = [event for pid in (PING_1, PING_2, SOCKET_OF_PING) for event in entries(GATEWAY, pid, ("A",))]
    assert len(pings) == 9 and sum(1 for e in pings if e["options"] & FLAG) == 3
    ours = run_of_ours(*BROWSER_ENTRIES, *pings)
    assert ours["counts"][mr.ROLE_PING] == {GATEWAY + "/A": 3}, "the entries, not the events"
    assert ours["ttl"][mr.ROLE_PING] == {GATEWAY + "/A": 3}
    assert findings(ours, retail_with_ttl(), expectation()) == []
    reading = mr.check(ours, retail_with_ttl(), expectation())[2]
    assert reading[mr.TTL_COLUMN] == "browser dual.test/A:1,%s/A:1,%s/AAAA:1; ping %s/A:3" % (GATEWAY, GATEWAY, GATEWAY) and "ping %s/A:3" % GATEWAY in reading[mr.COUNT_COLUMN]


def test_the_browser_of_windows_7_eight_events_against_five_with_the_renewals_is_ours_not_more_than_retail_in_entries():
    # run 50841789782, windows.7: ``browser 8 > 5``. ours: one entry (3 events) + one half (1) + two renewals (4) = 8 events, 2 entries; retail: one entry + two halves = 5 events, 3 entries
    ours_asked = entries(GATEWAY, BROWSER, ("A",), renewals=2) + [event(GATEWAY, "A", BROWSER, 0)]
    retail_asked = entries(GATEWAY, BROWSER, ("A",)) + [event(GATEWAY, "A", BROWSER, 0), event(GATEWAY, "A", BROWSER, 0)]
    assert len(ours_asked) == 8 and len(retail_asked) == 5
    ours = run_of_ours(*ours_asked, *entries("dual.test", BROWSER, ("A",)), processes={mr.ROLE_PING: 0, mr.ROLE_GENERATOR: 0})
    retail = windows(*retail_asked, *entries("dual.test", BROWSER, ("A",)), with_roles=False)
    assert ours["counts"]["browser"][GATEWAY + "/A"] == 2 and retail["counts"]["browser"][GATEWAY + "/A"] == 3
    assert [f for f in findings(ours, retail, expectation()) if "ours" in f and ">" in f] == [], "2 entries <= 3 entries"
    assert mr.check(ours, retail, expectation())[2][mr.TTL_COLUMN].startswith("browser dual.test/A:1,%s/A:3(+1 renewal)" % GATEWAY), "the questions of the TTL beyond the entries are shown with their number (a half entry has none, so it is a lower bound)"


def test_one_entry_more_in_the_ping_processes_than_one_for_each_type_and_process_is_still_red():
    pings = [event for pid in (PING_1, PING_2, SOCKET_OF_PING) for event in entries(GATEWAY, pid, ("A",))] + entries(GATEWAY, PING_1, ("A",))
    assert findings(run_of_ours(*BROWSER_ENTRIES, *pings), retail_with_ttl(), expectation()) == ["machine.questions proxy name %s/A of the ping processes: ours 4 > 1 x 3 processes" % GATEWAY]


def test_a_question_of_the_ttl_with_no_entry_of_its_own_is_red_and_a_flag_with_no_resolution_is_a_reading_that_does_not_hold():
    only_the_question = windows(*lookups(GATEWAY, CORE), *BROWSER_ENTRIES, event(GATEWAY, "A", PING_1, FLAG), event(GATEWAY, "A", PING_1, 0), processes={mr.ROLE_PING: 1, mr.ROLE_GENERATOR: 0})
    assert only_the_question["counts"][mr.ROLE_PING] == {} and only_the_question["ttl"][mr.ROLE_PING] == {GATEWAY + "/A": 1}
    assert "machine.questions ttl %s/A of the ping: a question of the TTL with no resolution of its own" % GATEWAY in findings(only_the_question, retail_with_ttl(), expectation())
    unread = mr.windows_record([event(PROBE, "A", HARNESS), event(GATEWAY, "A", PING_1, FLAG)], TREE, HARNESS, PROBE, [{"name": PROBE}], roles=ROLES)
    assert unread["lab_error"] and "more questions of the TTL than resolutions" in unread["lab_error"], "fewer resolutions than questions of the TTL is not a zero: the reading is not valid"
    assert [d.signature for d in mr.check(unread, retail_with_ttl(), expectation())[0]][0].startswith("machine.questions ours=unmeasured")


def test_an_entry_with_no_question_of_the_ttl_is_not_red_because_not_every_resolution_of_firefox_asks_it_and_a_flag_on_a_type_that_is_not_a_lookup_is_red_and_a_record_with_no_options_says_nothing_of_the_ttl():
    no_question = run_of_ours(*entries(GATEWAY, BROWSER), event("dual.test", "A", BROWSER, 0), *entries(GATEWAY, PING_1, ("A",)), processes={mr.ROLE_PING: 1, mr.ROLE_GENERATOR: 0})
    assert findings(no_question, retail_with_ttl(), expectation()) == [], "ipv4only.arpa is resolved by Firefox with no second lookup of the TTL, on retail as on ours: the questions of the TTL are Mozilla's behaviour on both sides, and they are only shown"
    assert mr.TTL_COLUMN in mr.check(no_question, retail_with_ttl(), expectation())[2]
    odd = run_of_ours(*BROWSER_ENTRIES, *entries("dual.test", BROWSER, ("HTTPS",)), processes={mr.ROLE_PING: 0, mr.ROLE_GENERATOR: 0})
    assert "machine.questions ttl dual.test/HTTPS of the browser: an event with the flag of the TTL that is neither a resolution nor a question of the TTL paired with one (the TTL is asked for A and AAAA)" in findings(odd, retail_with_ttl(), expectation())
    plain = windows(*both_types(GATEWAY, CORE), *both_types(GATEWAY, BROWSER), event("dual.test", "A", BROWSER), processes=COUNTS)
    assert "ttl" not in plain and mr.TTL_COLUMN not in mr.check(plain, retail_record(), expectation())[2], "the events of this file made by hand carry no QueryOptions: the record says nothing of the TTL"


def test_the_query_options_of_an_event_are_read_as_a_decimal_or_a_hex_number_and_a_text_that_is_neither_is_a_lab_error():
    assert [mr._options_of(t) for t in ("1048576", "0x100000", "0X100000", " 0 ", "x", "", "0x")] == [1048576, 1048576, 1048576, 0, None, None, None]

    def asked(options: Optional[str]) -> List[Dict[str, Any]]:
        data = {"QueryName": GATEWAY, "QueryType": "1"}
        if options is not None:
            data["QueryOptions"] = options
        return mr.queries_of([{"event": mr.EVENT_DNS_QUERY, "data": data, "pid": PING_1, "record": 1}])

    assert mr.DONT_RESET_TTL_VALUES == FLAG and asked("0x100000")[0]["options"] == FLAG and "options" not in asked(None)[0] and asked("zz")[0]["options"] is None
    bad = mr.windows_record([event(PROBE, "A", HARNESS)] + asked("zz") + [event(PROBE, "A", HARNESS)], TREE, HARNESS, PROBE, [{"name": PROBE}], roles=ROLES)
    assert bad["lab_error"] and "not a number" in bad["lab_error"]


def test_linux_reads_no_question_of_the_ttl():
    records = [{"client": "clipx", "name": PROBE, "type": "A"}, {"client": "clipx", "name": GATEWAY, "type": "A"}]
    linux = mr.linux_record(records, "clipx", PROBE, None)
    assert "ttl" not in linux and mr.TTL_COLUMN not in mr.check(linux, linux, expectation())[2]


def _linux_lookups_gone(ours: Dict[str, int], measures: int) -> List[str]:
    """The findings of the group of the measures on Linux, ours against a retail that asked the name twice with each type (one for each origin attribute)."""
    return mr._lookups_gone_findings(GATEWAY, measures, {"all": ours}, {"all": {"A": 2, "AAAA": 2}})


def test_on_linux_ours_that_asks_once_for_the_engine_and_once_for_the_measure_keeps_the_group_of_the_measures():
    assert _linux_lookups_gone({"A": 2, "AAAA": 2}, 1) == [], "the engine asks once for each endpoint, retail once for each origin attribute, and no ping process asked at the close"


@pytest.mark.parametrize("ours, measures, short", [
    ({"A": 1, "AAAA": 1}, 1, ["A", "AAAA"]),
    ({"A": 1, "AAAA": 2}, 1, ["A"]),
    ({"A": 2, "AAAA": 2}, 2, ["A", "AAAA"]),
], ids=["the-measure-is-gone", "the-measure-of-one-type-is-gone", "one-measure-of-two-is-gone"])
def test_on_linux_a_measure_that_is_gone_is_a_difference_of_each_type_that_is_short(ours, measures, short):
    text = "1 measure" if measures == 1 else "%d measures" % measures
    assert _linux_lookups_gone(ours, measures) == [
        "proxy name %s: the lookups of the measures of the exit are gone, %s: ours %d < the engine floor 1 + %s" % (GATEWAY, kind, ours[kind], text) for kind in short]
