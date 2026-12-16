"""What Happy Eyeballs was given to decide with: the control column of the dual-stack matrix (``he.control``).

With Happy Eyeballs on, the family of the first connection to a name that has both families is decided by WHEN each answer reaches it (``third_party/rust/happy-eyeballs/src/lib.rs`` ``wait_for_preferred_address``:
the HTTPS record fails at once, ``network.http.happy_eyeballs_resolution_delay`` is waited for, then the first address wins). The lab gives every browser the same network (``_dualstack_latency``): for
``dual.test`` and ``h3hint.test`` one type of answer (the HELD one) comes back a multiple of that delay after its question, the other at once. Retail and ours then decide on the same facts whatever the DNS client
of the host does, and ``tcp.<dest>`` is a comparison and not a race (run 49732743388: Windows sent retail's questions 42-47 ms after the call and ours 1 ms after, and the family differed).

The control reads two things of each run that resolved the names itself (a direct run), both of the run's own records:

* the lab's DNS (``dns_log``): the held answer of the name was sent at least ``MARGIN_FACTOR`` times the resolution delay after the other one was (the input of the run, the same for both browsers). A name the browser
  asked for one type only (IPv6 off in the browser, or a host that has none) has no two answers to order: it is not judged here, and the family it chose is the difference ``tcp.<dest>`` reads;
* the Firefox log (``MOZ_LOG`` ``nsHttp``): in the first Happy Eyeballs attempt of the name the answer of the OTHER type reached Happy Eyeballs before the held one (a held answer that never reached it before the
  attempt ended is the same fact), and when both reached it, more than the timer Happy Eyeballs set for its own wait apart.

A run where either does not hold is red and the message prints the inputs: the call (the attempt's start), when each question reached the lab and when it was answered, and when each answer reached Happy Eyeballs.
A log with no Happy Eyeballs line at all is a browser that does not run it (the part of the browser's log is then not applicable); no log file is a run that was not observed, and red.

The module holds nothing of the matrix: ``read_attempts`` and ``control`` take lines and records.
"""
from __future__ import annotations

import datetime
import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
DELAY_PATH = ROOT / "ci" / "firefox-happy-eyeballs-delay.json"
#: How many times the resolution delay the held answer is held (``_dualstack_latency.held_seconds``), and how many times it the held answer must be behind the other one for the run to count (half of that).
HELD_FACTOR = 4
MARGIN_FACTOR = HELD_FACTOR / 2
HELD_A, HELD_AAAA = "A", "AAAA"
HELD_TYPES = (HELD_A, HELD_AAAA)
OTHER = {HELD_A: HELD_AAAA, HELD_AAAA: HELD_A}
#: The id Happy Eyeballs gives each question of an attempt (``HappyEyeballsEvent::Tag::SendDnsQuery id=N``), and the type of each.
QUERY_IDS = {0: "HTTPS", 1: "AAAA", 2: "A"}
#: The lines of the Firefox log the control reads all say this: the log of a run kept for the control is cut to them.
LOG_MARK = "HappyEyeballs"
#: The modules of the Firefox log of a run observed by the control.
MOZ_LOG = "timestamp,sync,nsHttp:5"


def resolution_delay_ms() -> int:
    """``network.http.happy_eyeballs_resolution_delay`` of Firefox 159 in ms, as ``ci/firefox-happy-eyeballs-delay.json`` holds it (written by ``scripts/extract_happy_eyeballs_delay.py``)."""
    data = json.loads(DELAY_PATH.read_text(encoding="utf-8"))
    value = data["value_ms"]
    if not isinstance(value, int) or value <= 0:
        raise ValueError("%s: value_ms is %r, a whole number of milliseconds above zero was expected" % (DELAY_PATH, value))
    return value


ENABLED_PREF = "network.http.happy_eyeballs_enabled"


def happy_eyeballs_default() -> bool:
    """Whether Happy Eyeballs is on in a release build of Firefox 159 that nobody set the preference on, as ``ci/firefox-happy-eyeballs-delay.json`` holds it (``@IS_NIGHTLY_BUILD@`` of the list is false in a release build)."""
    value = json.loads(DELAY_PATH.read_text(encoding="utf-8"))["enabled_by_default"]["value"]
    if value not in ("true", "false", "@IS_NIGHTLY_BUILD@"):
        raise ValueError("%s: enabled_by_default is %r, which is not a value the list of preferences gives" % (DELAY_PATH, value))
    return value == "true"


def happy_eyeballs_on(prefs: Optional[Iterable[Tuple[str, Any]]]) -> bool:
    """Whether the run has Happy Eyeballs on: the preference its case (or its reference) sets, else the default of the release build."""
    return bool(dict(prefs or ()).get(ENABLED_PREF, happy_eyeballs_default()))


def held_seconds() -> float:
    return HELD_FACTOR * resolution_delay_ms() / 1000.0


@dataclass
class Attempt:
    """One ``HappyEyeballsConnectionAttempt`` of the log: when it started (the call), the name, the timer it set first, when each answer reached it (type -> (time, ok)) and the family of its first connection."""
    pointer: str
    started: float
    host: Optional[str] = None
    timer_ms: Optional[int] = None
    answers: Dict[str, Tuple[float, bool]] = field(default_factory=dict)
    family: Optional[int] = None


_TIME = re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\.(\d{6}) UTC")
_CTOR = re.compile(r"HappyEyeballsConnectionAttempt ctor (\S+)")
_DTOR = re.compile(r"HappyEyeballsConnectionAttempt dtor (\S+)")
_SEND = re.compile(r"HappyEyeballsEvent::Tag::SendDnsQuery id=(\d+) hostname=(\S+)")
_FLAGS = re.compile(r"HappyEyeballsConnectionAttempt::SetupDnsFlags \[this=(\S+) aType=(\d+)\]")
_ANSWER = re.compile(r"HappyEyeballsConnectionAttempt::On(A|AAAA|HTTPS)Record:? (?:this=)?(\S+) status (\S+) id=(\d+)")
_TIMER = re.compile(r"HappyEyeballsConnectionAttempt::SetupTimer to (\d+)ms \[this=(\S+)\]")
_RESULT = re.compile(r"HappyEyeballsConnectionAttempt::HandleConnectionResult (\S+) addr=\S+ family=\[(\d+)\]")


def parse_time(line: str) -> Optional[float]:
    """The time of a line of the log (UTC, microseconds) as seconds since the epoch, None for a line with no time."""
    found = _TIME.match(line)
    if found is None:
        return None
    year, month, day, hour, minute, second, micro = (int(g) for g in found.groups())
    return datetime.datetime(year, month, day, hour, minute, second, micro, tzinfo=datetime.timezone.utc).timestamp()


def read_attempts(lines: Iterable[str]) -> List[Attempt]:
    """The attempts of one process's log, in the order they started. A line that is not about Happy Eyeballs is ignored; an answer of an attempt the log did not see start is ignored."""
    attempts: List[Attempt] = []
    live: Dict[str, Attempt] = {}
    last_host: Dict[int, str] = {}
    for line in lines:
        if LOG_MARK not in line:
            continue
        at = parse_time(line)
        if at is None:
            continue
        found = _CTOR.search(line)
        if found:
            attempt = Attempt(found.group(1), at)
            live[attempt.pointer] = attempt
            attempts.append(attempt)
            continue
        found = _SEND.search(line)
        if found:
            last_host[int(found.group(1))] = found.group(2)
            continue
        found = _FLAGS.search(line)
        if found and found.group(1) in live:
            attempt = live[found.group(1)]
            attempt.host = attempt.host or last_host.get(int(found.group(2)))
            continue
        found = _ANSWER.search(line)
        if found and found.group(2) in live:
            kind, ok = found.group(1), found.group(3) == "0"
            live[found.group(2)].answers.setdefault(kind, (at, ok))
            continue
        found = _TIMER.search(line)
        if found and found.group(2) in live:
            attempt = live[found.group(2)]
            attempt.timer_ms = attempt.timer_ms if attempt.timer_ms is not None else int(found.group(1))
            continue
        found = _RESULT.search(line)
        if found and found.group(1) in live:
            attempt = live[found.group(1)]
            attempt.family = attempt.family if attempt.family is not None else (6 if found.group(2) == "23" else 4 if found.group(2) == "2" else None)
            continue
        found = _DTOR.search(line)
        if found:
            live.pop(found.group(1), None)
    return attempts


def read_files(paths: Sequence[Path]) -> List[Attempt]:
    """The attempts of every file of a run's Firefox log (one per process, each compressed or not), by start time."""
    out: List[Attempt] = []
    for path in paths:
        opener = gzip.open if str(path).endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", errors="replace") as handle:      # type: ignore[operator]
            out += read_attempts(handle)
    return sorted(out, key=lambda a: a.started)


def _first_record(dns_log: Sequence[Dict[str, Any]], host: str, kind: str) -> Optional[Dict[str, Any]]:
    for record in dns_log:
        if record.get("name") == host and record.get("type") == kind:
            return record
    return None


def _ms(value: Optional[float], origin: float) -> str:
    return "never" if value is None else "%+.0f ms" % ((value - origin) * 1000.0)


def answered_after(record: Optional[Dict[str, Any]]) -> Optional[float]:
    """How long the lab's DNS took to answer a question, from its record: ``answered_after`` (the clock of fine grain) when the server wrote it, else the wall times of the arrival and of the answer."""
    if record is None:
        return None
    if isinstance(record.get("answered_after"), (int, float)):
        return float(record["answered_after"])
    if record.get("sent_wall") is None or record.get("arrived_wall") is None:
        return None
    return float(record["sent_wall"]) - float(record["arrived_wall"])


def _lab_input(record: Optional[Dict[str, Any]], origin: float) -> str:
    """How the lab's DNS saw one question: when it arrived (from the start of the attempt) and how long it held the answer."""
    if record is None:
        return "not asked"
    took = answered_after(record)
    return "asked %s, %s" % (_ms(record.get("arrived_wall"), origin), "never answered" if took is None else "answered after %.0f ms" % (took * 1000.0))


def inputs_of(host: str, held: str, lab: Dict[str, Optional[Dict[str, Any]]], attempt: Optional[Attempt]) -> str:
    """The inputs of one name in a run, as the messages print them: the call (the start of the attempt, 0), each question at the lab (when it arrived, how long it was held) and each answer at Happy Eyeballs."""
    other = OTHER[held]
    origin = attempt.started if attempt is not None else ((lab[other] or {}).get("arrived_wall") or 0.0)
    parts = ["%s %s" % (kind, _lab_input(lab[kind], origin)) for kind in (other, held)]
    if attempt is None:
        parts.append("no attempt of Happy Eyeballs")
    else:
        got = ["%s %s%s" % (kind, _ms(attempt.answers[kind][0], origin), "" if attempt.answers[kind][1] else " (failed)") for kind in (other, held) if kind in attempt.answers]
        parts.append("Happy Eyeballs from the call (+0 ms): " + (", ".join(got) if got else "no address answer"))
    return "; ".join(parts)


def control(side: str, held: str, hosts: Sequence[str], dns_log: Sequence[Dict[str, Any]], mozlog: Optional[Sequence[Path]],
            attempts: Optional[Sequence[Attempt]] = None, *, happy_eyeballs: bool) -> List[str]:
    """The problems of one run against the control of this module (empty: the run was given the network the lab says), for each name of ``hosts`` it visited. ``side`` names the run in the messages
    (``ours``, ``retail``), ``held`` is the type its network holds, ``dns_log`` the questions the lab's DNS answered during the run, ``mozlog`` the files of its Firefox log (None: the run was not observed,
    nothing is judged; an empty list: observed and no file was written, red), ``attempts`` the attempts already read from those files (read here when None), ``happy_eyeballs`` whether the run has Happy Eyeballs on (``happy_eyeballs_on``): an observed run that has it on and wrote no
    Happy Eyeballs line is not measured and is red; one that has it off has nothing of it to judge."""
    if mozlog is None:
        return []
    if held not in HELD_TYPES:
        return ["%s: the network of the run holds %r, one of %s was expected" % (side, held, ", ".join(HELD_TYPES))]
    if not mozlog:
        return ["%s: the run was observed and its Firefox log has no file: what Happy Eyeballs was given is not measured" % side]
    found = list(attempts) if attempts is not None else read_files(mozlog)
    other = OTHER[held]
    delay_s = resolution_delay_ms() / 1000.0
    problems: List[str] = []
    for host in hosts:
        lab = {kind: _first_record(dns_log, host, kind) for kind in (held, other)}
        attempt = next((a for a in found if a.host == host), None)
        inputs = inputs_of(host, held, lab, attempt)
        # the lab's input
        if lab[held] is None or lab[other] is None:
            continue      # the browser asked for one type of this name only (IPv6 off, or a host with no IPv6): there is no race between two answers to control, and what it chose is read by ``tcp.<dest>``
        else:
            hold, quick = answered_after(lab[held]), answered_after(lab[other])
            if hold is None or quick is None or hold - quick < MARGIN_FACTOR * delay_s:
                problems.append("%s %s: the network held the %s answer %s ms behind the %s answer, and %g times the %d ms of Happy Eyeballs (%g ms) was the least (%s)"
                                % (side, host, held, "?" if hold is None or quick is None else "%.0f" % ((hold - quick) * 1000.0), other, MARGIN_FACTOR, resolution_delay_ms(), MARGIN_FACTOR * resolution_delay_ms(), inputs))
        # the browser
        if not found:
            if happy_eyeballs:
                problems.append("%s %s: Happy Eyeballs is on in this run (%s) and its Firefox log has no Happy Eyeballs line: what it was given is not measured (%s)" % (side, host, ENABLED_PREF, inputs))
            continue      # Happy Eyeballs is off in this run (the default of a release build, ci/firefox-happy-eyeballs-delay.json, or the preference of the case): nothing of it to judge
        if attempt is None:
            problems.append("%s %s: Happy Eyeballs made no attempt for the name (%s)" % (side, host, inputs))
            continue
        first, behind = attempt.answers.get(other), attempt.answers.get(held)
        timer = (attempt.timer_ms if attempt.timer_ms is not None else resolution_delay_ms()) / 1000.0
        if behind is not None and (first is None or behind[0] <= first[0]):
            problems.append("%s %s: the %s answer reached Happy Eyeballs before the %s answer (%s)" % (side, host, held, other, inputs))
        elif behind is not None and first is not None and behind[0] - first[0] <= timer:
            problems.append("%s %s: the %s answer reached Happy Eyeballs only %.0f ms after the %s answer, within the %.0f ms Happy Eyeballs waits (%s)"
                            % (side, host, held, (behind[0] - first[0]) * 1000.0, other, timer * 1000.0, inputs))
        elif first is None and behind is None:
            problems.append("%s %s: neither address answer reached Happy Eyeballs (%s)" % (side, host, inputs))
    return problems
