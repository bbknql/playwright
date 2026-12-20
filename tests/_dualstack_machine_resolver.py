"""The questions the processes of a run put to the resolver of the machine, for the cells with a proxy at the launch (column ``machine.questions``).

Behind a proxy the browser has no reason to ask the resolver of its own machine for the names of the page: the proxy names the site, and the core resolves what it needs through its DoH. A question that ours puts to the
resolver of the machine and that retail through the SAME proxy does not put is a request to the user's environment that retail does not make (the fourth question of the repository), so the column is read against retail, never
against zero: a name the machine is asked for by retail too (the connectivity service of Firefox, the name of the proxy) is not a difference.

WHERE EACH SYSTEM READS THEM. Linux: the questions of the client of the run in the log of the resolver of its network (the trap of the lab for the network of a browser behind a proxy, the lab's DNS otherwise); the namespace of the run has one client, so
the client says whose question it is. Windows: the lab's DNS is the one resolver of the whole machine and writes the client ``unknown`` for every process, so it cannot say who asked; the questions are read from the event log of the DNS
client of the system itself (``CHANNEL``, event 3006, the name, the type and, in the header of the event, the id of the process that asked), and the questions that count are those of the processes of the tree of the run (``ProcessTree``),
which starts at the executor of the run and follows every child, including the child of a parent that has already ended (the launcher of Firefox on Windows ends and leaves the browser behind it).

THE GUARD. A reading of zero questions is only worth anything if the reader can see a question at all. Each run therefore begins with a question of the test itself, for a name that exists once (``probe_name``), asked by the process of the test
from the same place a browser asks from. The record of the run is a lab error, never an empty list, when: no event of the channel carries the name (the channel is off, too small or cut); the events carry it but none with the id of the process of
the test (the system wrote the id of a service that asks for the process: a slice by process would read zero in silence); the lab's DNS did not see the name either; the tree of the run holds no process whose image name starts with ``BROWSER_IMAGE_PREFIX`` (a tree that does not
see the browser proves nothing: the executor and any child, the console host or the python of the core, would read ``none`` for the browser in silence).
"""
from __future__ import annotations

import contextlib
import re
import subprocess
import sys
import threading
import uuid
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import _dualstack_lab as lab

COLUMN = "machine.questions"
CHANNEL = "Microsoft-Windows-DNS-Client/Operational"
EVENT_DNS_QUERY = 3006
#: The size the channel is given while the matrix runs (bytes): the default of 1 MiB holds a few thousand events, and a run that fills it drops the oldest, among them the probe.
CHANNEL_MAX_SIZE = 67108864
#: The deadline of one command of ``wevtutil`` or of the probe of the test (seconds): a guard against a block, never a pace; the suite counts a deadline under 30 s on a wait as a clock (``_e2e_clocks``).
COMMAND_DEADLINE_S = 120.0
#: The step of the reader of the tree of processes (seconds) and the wait for its thread to end.
TREE_STEP_S = 0.05
TREE_JOIN_S = 60.0

#: The image names of the browser start with this (lower case): a process of the tree whose name does, is the browser, any other process of the tree (the python of the core and of the executor) is the core, in ``counts``.
BROWSER_IMAGE_PREFIX = "firefox"
COUNT_COLUMN = COLUMN + ".count"
#: The groups of ``counts`` in the order a reading tells them: the browser, the core, and ``all`` (Linux: the client of the network does not tell the core from the browser).
COUNT_GROUPS = ("browser", "core", "all")

PROBE_SUFFIX = ".machine-resolver-probe.test"
_PROBE = re.compile(r"p[0-9a-f]{12}" + re.escape(PROBE_SUFFIX))
#: The mnemonic of each type of question a browser puts; any other is ``TYPE<n>``.
TYPES = {1: "A", 5: "CNAME", 12: "PTR", 16: "TXT", 28: "AAAA", 33: "SRV", 64: "SVCB", 65: "HTTPS"}
#: What the test's own question runs on Linux: the question for the name, from the namespace of the run, whose answer (an error is the answer of a name that does not exist) is of no interest.
LINUX_PROBE_CODE = ("import socket, sys\n"
                    "try:\n"
                    "    socket.getaddrinfo(sys.argv[1], None)\n"
                    "except OSError:\n"
                    "    pass\n")


def probe_name() -> str:
    """The name of the test's own question of one run: it exists once (twelve hex digits of a random id) under the zone ``.test`` that the lab's DNS answers on both systems."""
    return "p%s%s" % (uuid.uuid4().hex[:12], PROBE_SUFFIX)


def is_probe(name: str) -> bool:
    return _PROBE.fullmatch(_name(name)) is not None


def _name(name: str) -> str:
    return str(name).strip().rstrip(".").lower()


def type_name(number: int) -> str:
    return TYPES.get(number, "TYPE%d" % number)


# ---------------------------------------------------------------------------------------------------------------------------------------------- the event log of Windows

def _wevtutil(argv: Sequence[str]) -> str:
    """The output of ``wevtutil`` with ``argv``; ``lab.LabError`` with what it said when it cannot run or exits with an error."""
    try:
        done = subprocess.run(["wevtutil"] + list(argv), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=COMMAND_DEADLINE_S)
    except (OSError, subprocess.TimeoutExpired) as failure:
        raise lab.LabError("wevtutil %s could not run: %s" % (" ".join(argv), failure)) from failure
    if done.returncode != 0:
        raise lab.LabError("wevtutil %s exited %d: %s %s" % (" ".join(argv), done.returncode, done.stdout.strip(), done.stderr.strip()))
    return done.stdout


def channel_state(text: str) -> Dict[str, Any]:
    """``{"enabled": bool, "max_size": int}`` of the output of ``wevtutil gl``."""
    enabled = re.search(r"^\s*enabled:\s*(\S+)", text, re.MULTILINE | re.IGNORECASE)
    size = re.search(r"^\s*maxSize:\s*(\d+)", text, re.MULTILINE | re.IGNORECASE)
    if enabled is None or size is None:
        raise lab.LabError("wevtutil gl %s gave no enabled and maxSize: %r" % (CHANNEL, text[:300]))
    return {"enabled": enabled.group(1).lower() == "true", "max_size": int(size.group(1))}


def _configure(enabled: bool, max_size: int) -> None:
    _wevtutil(["sl", CHANNEL, "/e:false"])      # a log that is on keeps the size it has: off first, so the new one is taken and the channel starts empty of the old file's limit
    _wevtutil(["sl", CHANNEL, "/ms:%d" % max_size])
    _wevtutil(["sl", CHANNEL, "/e:%s" % ("true" if enabled else "false")])


def enable_channel() -> Dict[str, Any]:
    """The channel of the DNS client turned on with room for a whole run; the state it had (``restore_channel``). ``lab.LabError`` with the text of ``wevtutil`` when it cannot be turned on; what was changed is put back first."""
    previous = channel_state(_wevtutil(["gl", CHANNEL]))
    try:
        _configure(True, max(CHANNEL_MAX_SIZE, previous["max_size"]))
    except lab.LabError:
        with contextlib.suppress(lab.LabError):      # the error to report is the one that could not turn it on
            _configure(previous["enabled"], previous["max_size"])
        raise
    return previous


def restore_channel(previous: Dict[str, Any]) -> None:
    """The channel as it was before ``enable_channel`` (its size, on or off). ``lab.LabError`` when that cannot be done."""
    _configure(bool(previous["enabled"]), int(previous["max_size"]))


def parse_events(text: str) -> List[Dict[str, Any]]:
    """The events of the output of ``wevtutil qe ... /f:xml`` (a sequence of ``Event`` elements with no root): ``{"record", "event", "pid", "data"}`` each, ``data`` the ``Data`` items of the event by name. The default namespace each
    ``Event`` declares is taken off first, so an element is found by its own name."""
    body = re.sub(r"\sxmlns=\"[^\"]*\"", "", re.sub(r"<\?xml[^>]*\?>", "", text))
    if not body.strip():
        return []
    found = []
    for event in ET.fromstring("<Events>%s</Events>" % body):
        system = event.find("System")
        if system is None:
            continue
        execution = system.find("Execution")
        data = {item.get("Name", ""): item.text or "" for item in event.findall("EventData/Data")}
        found.append({"record": int(system.findtext("EventRecordID", "0")), "event": int(system.findtext("EventID", "0")),
                      "pid": int(execution.get("ProcessID", "0")) if execution is not None else 0, "data": data})
    return found


def queries_of(events: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """``{"name", "type", "pid", "record"}`` of each event 3006 that names a question: the name lower case without the final dot, the type as its mnemonic."""
    found = []
    for event in events:
        name = event["data"].get("QueryName")
        if event["event"] != EVENT_DNS_QUERY or not name:
            continue
        kind = event["data"].get("QueryType", "")
        found.append({"name": _name(name), "type": type_name(int(kind)) if kind.strip().isdigit() else (kind.strip().upper() or "TYPE?"), "pid": event["pid"], "record": event["record"]})
    return found


def last_record_id() -> int:
    """The id of the last event of the channel (0 when it is empty): the mark a run reads from."""
    events = parse_events(_wevtutil(["qe", CHANNEL, "/c:1", "/rd:true", "/f:xml"]))
    return max([e["record"] for e in events] or [0])


def read_queries(after: int) -> List[Dict[str, Any]]:
    """The questions the channel holds with an event id greater than ``after`` (``queries_of``)."""
    return queries_of(parse_events(_wevtutil(["qe", CHANNEL, "/q:*[System[(EventID=%d) and (EventRecordID>%d)]]" % (EVENT_DNS_QUERY, after), "/f:xml"])))


# ---------------------------------------------------------------------------------------------------------------------------------------------- the processes of a run

def _read_processes() -> List[Tuple[int, int, str, float]]:
    """``(pid, ppid, name, create_time)`` of each process of the machine now."""
    import psutil

    found = []
    for process in psutil.process_iter(["pid", "ppid", "name", "create_time"]):
        info = process.info
        found.append((info["pid"], info["ppid"] or 0, info["name"] or "", info["create_time"] or 0.0))
    return found


class ProcessTree:
    """The processes of a run: the root and, each ``TREE_STEP_S``, every process whose parent is already in the set, to the fixed point of that reading. A parent that has ended does not take its child out of the set (the launcher of Firefox
    on Windows ends and leaves the browser an orphan whose ``ppid`` is still its pid), and the set only grows: a process that started and ended between two readings is missed, the reading that is made once more when ``stop`` is called is
    the last. A process joins only if it was created after its parent, so a pid that the system gave again to a process that has nothing to do with the run is not taken for the parent of one."""

    def __init__(self, root_pid: int, read: Callable[[], List[Tuple[int, int, str, float]]] = _read_processes, step_s: float = TREE_STEP_S) -> None:
        self.root_pid = root_pid
        self._read = read
        self._step_s = step_s
        self._members: Dict[int, Tuple[str, float]] = {}
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="process-tree-%d" % root_pid, daemon=True)

    def observe(self) -> None:
        """One reading of the processes of the machine added to the set."""
        processes = self._read()
        for pid, _ppid, name, created in processes:
            if pid == self.root_pid and pid not in self._members:
                self._members[pid] = (name, created)
        grown = True
        while grown:
            grown = False
            for pid, ppid, name, created in processes:
                if pid not in self._members and ppid in self._members and created >= self._members[ppid][1]:
                    self._members[pid] = (name, created)
                    grown = True

    def _loop(self) -> None:
        while True:
            self.observe()
            if self._stopped.wait(self._step_s):
                break

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> Dict[int, str]:
        """Ends the reader, reads once more and gives ``{pid: name}`` of every process the run had."""
        self._stopped.set()
        if self._thread.is_alive():
            self._thread.join(TREE_JOIN_S)
        self.observe()
        return {pid: name for pid, (name, _created) in self._members.items()}


# ---------------------------------------------------------------------------------------------------------------------------------------------- the question of the test

def send_probe(prefix: List[str], name: str) -> Optional[str]:
    """The test's own question for ``name``, from the place a browser asks from: on Windows (no ``prefix``) the process of the test itself asks, the name with its final dot so that no suffix of the machine is tried; on Linux a child of the test
    runs under ``prefix`` (the namespace of the run). The answer is of no interest (a name that does not exist gives an error: the expected outcome). None when the question was put, the text of the failure when it was not."""
    if not prefix:
        import socket

        try:
            socket.getaddrinfo(name + ".", None)
        except socket.gaierror:
            pass
        except Exception as failure:      # anything else is a question that was not put
            return "%s: %s" % (type(failure).__name__, failure)
        return None
    try:
        done = subprocess.run(list(prefix) + [sys.executable, "-c", LINUX_PROBE_CODE, name], capture_output=True, text=True, timeout=COMMAND_DEADLINE_S)
    except (OSError, subprocess.TimeoutExpired) as failure:
        return "%s: %s" % (type(failure).__name__, failure)
    return None if done.returncode == 0 else "exited %d: %s" % (done.returncode, (done.stderr or done.stdout).strip())


# ---------------------------------------------------------------------------------------------------------------------------------------------- the record of a run

def failed_record(probe: str, why: str) -> Dict[str, Any]:
    """The record of a run whose questions could not be read: a lab error (``why``), never an empty list."""
    return {"questions": [], "counts": {}, "probe": probe, "lab_error": why, "other": []}


def _pair(name: str, kind: str) -> str:
    return "%s/%s" % (name, kind)


def windows_record(events: Sequence[Dict[str, Any]], tree: Dict[int, str], harness_pid: int, probe: str, lab_dns_slice: Sequence[Dict[str, Any]],
                   name_of: Callable[[int], Optional[str]] = lambda pid: None) -> Dict[str, Any]:
    """The record of a run on Windows: ``questions`` (``name/TYPE``, sorted, once each, the probe left out) of the processes of ``tree``, ``other`` (the questions of the rest of the machine, ``name/TYPE <pid> <process if known>``, for the report
    and never judged), ``counts`` (``{"browser": {"name/TYPE": events}, "core": {...}}``: how many events 3006 each pair has from the processes of the tree whose image name starts with ``BROWSER_IMAGE_PREFIX`` and from every other process of the tree;
    reported and never judged), ``probe`` and ``lab_error`` (None, or what makes the reading worth nothing: see the guard in the head of this module). ``harness_pid`` is the process of the test that asked the probe; ``lab_dns_slice`` the records of the
    lab's DNS written during the run."""
    asked = _name(probe)
    seen = [e for e in events if e["name"] == asked]
    pids = sorted({e["pid"] for e in seen})
    lab_error: Optional[str] = None
    if not seen:
        lab_error = "no event %d of %s carries the name %s that the test asked: the channel is off, was cut or does not log this process" % (EVENT_DNS_QUERY, CHANNEL, asked)
    elif harness_pid not in pids:
        lab_error = "the events of the name %s carry the process ids %s and none is the process of the test (%d): the id in the header of an event is not the process that asked, so a reading by process would find no question in silence" % (asked, pids, harness_pid)
    elif asked not in {_name(r.get("name", "")) for r in lab_dns_slice}:
        lab_error = "the lab's DNS did not see the name %s that the test asked: the question did not leave the machine by the road of a browser" % asked
    elif not any(name.lower().startswith(BROWSER_IMAGE_PREFIX) for name in tree.values()):
        lab_error = "the tree of the run holds no process of the browser (%s): a tree that does not see the browser proves nothing" % ", ".join("%d %s" % (pid, name) for pid, name in sorted(tree.items()))
    counted, other = set(), set()
    counts: Dict[str, Dict[str, int]] = {"browser": {}, "core": {}}
    for event in events:
        if event["name"] == asked:
            continue
        if event["pid"] in tree:
            pair = _pair(event["name"], event["type"])
            counted.add(pair)
            group = counts["browser" if tree[event["pid"]].lower().startswith(BROWSER_IMAGE_PREFIX) else "core"]
            group[pair] = group.get(pair, 0) + 1
        else:
            known = name_of(event["pid"])
            other.add("%s %d%s" % (_pair(event["name"], event["type"]), event["pid"], " " + known if known else ""))
    return {"questions": sorted(counted), "counts": counts, "probe": asked, "lab_error": lab_error, "other": sorted(other)}


def linux_record(records: Sequence[Dict[str, Any]], client: str, probe: str) -> Dict[str, Any]:
    """The record of a run on Linux: the questions of ``client`` in ``records`` (the slice of the log of the resolver of the network of the run: the trap for the network of a browser behind a proxy, the lab's DNS otherwise), the probe left out;
    a lab error when the probe is not among them (the client did not reach that resolver). ``counts`` has the one group ``all``: how many questions each pair has in the log, the core and the browser together, because the client of a network is
    the same for every process of the run and does not tell them apart."""
    asked = _name(probe)
    mine = [r for r in records if r.get("client") == client and r.get("name")]
    if asked not in {_name(r["name"]) for r in mine}:
        return failed_record(asked, "the resolver of the network did not see the name %s that the test asked as the client %s: the log was not read or the question went elsewhere" % (asked, client))
    pairs = [_pair(_name(r["name"]), str(r.get("type", "TYPE?")).upper()) for r in mine if _name(r["name"]) != asked]
    return {"questions": sorted(set(pairs)), "counts": {"all": {pair: pairs.count(pair) for pair in sorted(set(pairs))}}, "probe": asked, "lab_error": None, "other": []}


# ---------------------------------------------------------------------------------------------------------------------------------------------- the verdict

def _reading(pairs: Sequence[str]) -> str:
    return ",".join(pairs) if pairs else "none"


def _count_reading(record: Optional[Dict[str, Any]]) -> str:
    """The reading ``COUNT_COLUMN`` of a record: ``browser a/A:3,b/AAAA:1; core c/A:25`` (the groups in the order of ``COUNT_GROUPS``, the pairs sorted, a group with no question left out), ``none`` for no question and ``unmeasured`` for a record that has a
    lab error or is missing."""
    from _dualstack_matrix import UNMEASURED

    if record is None or record.get("lab_error"):
        return UNMEASURED
    counts = record.get("counts") or {}
    groups = ["%s %s" % (group, ",".join("%s:%d" % (pair, n) for pair, n in sorted(counts[group].items()))) for group in COUNT_GROUPS if counts.get(group)]
    return "; ".join(groups) if groups else "none"


def check(ours_record: Optional[Dict[str, Any]], retail_record: Optional[Dict[str, Any]]) -> Tuple[List[Any], List[str], Dict[str, str], Dict[str, str]]:
    """``(the differences, what is wrong with the reference, the readings of ours, the readings of retail)`` of the column ``COLUMN``: the questions ours put to the resolver of the machine that retail through the same proxy did not. Retail is
    the meter, not zero: a question that both put is no difference, and one that only retail puts is not a finding about ours.

    * ours with no record or with a lab error: not measured (``unmeasured``, red), never an agreement;
    * retail with no record or with a lab error: a problem of the reference, ``lab error, no finding about ours``;
    * a question ours put and retail did not: a difference that names it and says what retail asked.
    The readings are the questions joined by ``,``, ``none`` for no question and ``unmeasured`` for a run that has no reading. Beside each there is ``COUNT_COLUMN``, how many times each pair was asked, by group (the browser and the core on Windows):
    reported and never judged, no difference is made of a number."""
    from _dualstack_matrix import UNMEASURED, Difference, _unmeasured

    differences: List[Any] = []
    problems: List[str] = []
    mine = ours_record if isinstance(ours_record, dict) else None
    theirs = retail_record if isinstance(retail_record, dict) else None
    readings_ours = {COLUMN: UNMEASURED}
    readings_retail = {COLUMN: UNMEASURED}
    if mine is None or mine.get("lab_error"):
        differences.append(_unmeasured(COLUMN, "the questions of the processes of ours to the resolver of the machine (%s)" % (mine.get("lab_error") if mine is not None else "the run has no record of them")))
    else:
        readings_ours[COLUMN] = _reading(mine.get("questions") or [])
    if theirs is None or theirs.get("lab_error"):
        problems.append("lab error, no finding about ours: the retail run through the same proxy has no reading of %s (%s)" % (COLUMN, theirs.get("lab_error") if theirs is not None else "the run has no record of them"))
    else:
        readings_retail[COLUMN] = _reading(theirs.get("questions") or [])
    if readings_ours[COLUMN] != UNMEASURED and readings_retail[COLUMN] != UNMEASURED:
        extra = [pair for pair in (mine or {}).get("questions") or [] if pair not in ((theirs or {}).get("questions") or [])]
        if extra:
            differences.append(Difference(COLUMN, "%s ours asked %s that retail through the same proxy did not (retail asked: %s)" % (COLUMN, ",".join(extra), readings_retail[COLUMN])))
    readings_ours[COUNT_COLUMN] = _count_reading(mine)
    readings_retail[COUNT_COLUMN] = _count_reading(theirs)
    return differences, problems, readings_ours, readings_retail
