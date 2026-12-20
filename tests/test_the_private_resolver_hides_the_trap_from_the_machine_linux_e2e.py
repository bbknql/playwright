"""The private resolver (scripts/ci_run_in_private_resolver.sh) keeps the resolver trap off the machine's /etc/resolv.conf, and what the tests measure stays the resolver of the machine (Linux, root).

The resolver trap points /etc/resolv.conf at a counting resolver and puts the file back in its `__exit__`. A pytest killed by the timeout of its step never runs it: the file of the
runner stayed on the trap, its agent could no longer resolve GitHub, and the job that had finished its steps stayed open for 45 minutes (jobs 156356711370, 156361100973,
156361259018). The script runs the command in a mount namespace of its own, with a copy of the file mounted over /etc/resolv.conf. Two cases, each in a child run through the
script (no browser: the asker is a lookup of the child itself, `socket.getaddrinfo`, which reads /etc/resolv.conf as the browser's resolver does):

  * the lookup of a name of the zone the trap answers is COUNTED by the trap (the reading the e2e measure is still the resolver of the machine, through the path /etc/resolv.conf),
    the child reads the trap's address in its own /etc/resolv.conf, and once it has ended the file of the machine is byte for byte what it was before;
  * the child is killed with SIGKILL while the trap is live (no `__exit__` runs): the file of the machine was the same while the trap was live, and is the same after the kill.

The test saves the bytes of the file before and puts them back in a `finally` if they differ, so that a script that did not isolate the file (the old behaviour) fails this test and does not
leave the machine on the trap. `INVPW_REQUIRE_TRAP=1` is set for the children and the test fails, never skips, where the trap cannot run (not Linux, not root, no `unshare`).
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import _trap_policy
from _leaks import RESOLV_CONF, ResolverTrap

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci_run_in_private_resolver.sh"
#: The zone the trap answers (at 127.0.0.1) and the name asked in it: a name that no real resolver knows.
ZONE = "private-resolver.test"
NAME = "probe." + ZONE
#: How long the child may take to say it is ready, and to end.
LIMIT_S = 60


# ------------------------------------------------------------------------------------------------ the child
def probe_ask():
    """In the child: a trap that counts the child's own questions, one lookup of NAME, and what the child saw (JSON on the last line)."""
    me = os.getpid()
    with ResolverTrap(zones={ZONE: "127.0.0.1"}, is_browser=lambda pid: pid == me) as trap:
        inside = RESOLV_CONF.read_bytes().decode("ascii")
        answer = socket.getaddrinfo(NAME, 80, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        print(json.dumps({"inside": inside, "answer": answer, "asked": [q.name for q in trap.asked(NAME)], "foreign": len(trap.foreign)}), flush=True)


def probe_hold():
    """In the child: a live trap, then LIVE, then nothing (it waits for a signal, not for a time) until the parent kills it (no `__exit__` runs)."""
    with ResolverTrap(zones={ZONE: "127.0.0.1"}):
        print("LIVE", flush=True)
        signal.pause()


# ------------------------------------------------------------------------------------------------ the parent
def _the_trap_can_run_here():
    """A trap that cannot run is a failure, whatever the environment says: this test is the one that holds the root step's isolation."""
    why = ""
    if not sys.platform.startswith("linux"):
        why = "this test is for Linux (the trap rewrites /etc/resolv.conf)"
    elif os.geteuid() != 0:
        why = "this test needs root (port 53, /etc/resolv.conf and a mount namespace)"
    elif shutil.which("unshare") is None or shutil.which("bash") is None:
        why = "`unshare` and `bash` are needed by scripts/ci_run_in_private_resolver.sh"
    if why:
        pytest.fail(_trap_policy.failure({_trap_policy.ENV: "1"}, False, why))


def _child(probe) -> subprocess.Popen:
    """The probe, run through the script as the root step runs pytest: `bash scripts/ci_run_in_private_resolver.sh COMMAND`."""
    env = dict(os.environ, **{_trap_policy.ENV: "1"})
    return subprocess.Popen(["bash", str(SCRIPT), sys.executable, str(Path(__file__)), probe.__name__], env=env, cwd=str(ROOT),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _put_back(before: bytes) -> None:
    """The bytes of the file as they were, in place (in a container the file is often a bind mount)."""
    if RESOLV_CONF.read_bytes() != before:
        with open(RESOLV_CONF, "wb") as handle:
            handle.write(before)


def test_a_lookup_in_the_private_resolver_is_counted_by_the_trap_and_the_file_of_the_machine_stays_as_it_was():
    _the_trap_can_run_here()
    before = RESOLV_CONF.read_bytes()
    try:
        child = _child(probe_ask)
        try:
            out, err = child.communicate(timeout=LIMIT_S)
        except subprocess.TimeoutExpired:
            child.kill()
            out, err = child.communicate()
            pytest.fail("the probe did not end in %d s: %s %s" % (LIMIT_S, out[-500:], err[-500:]))
        after = RESOLV_CONF.read_bytes()
    finally:
        _put_back(before)
    assert child.returncode == 0, "the probe failed (%s): %s" % (child.returncode, err[-1500:])
    seen = json.loads(out.strip().splitlines()[-1])
    assert seen["answer"] == "127.0.0.1" and len(seen["asked"]) >= 1 and seen["foreign"] == 0, "the trap did not count the lookup of %s: %s" % (NAME, seen)
    assert seen["inside"].startswith("nameserver 127.") and seen["inside"].encode("ascii") != before, "the child did not read the trap in its /etc/resolv.conf: %r" % seen["inside"]
    assert after == before, "the file of the machine is not what it was: %r (was %r)" % (after, before)


def test_a_pytest_killed_while_the_trap_is_live_leaves_the_file_of_the_machine_as_it_was():
    _the_trap_can_run_here()
    before = RESOLV_CONF.read_bytes()
    child = None
    try:
        child = _child(probe_hold)
        timer = threading.Timer(LIMIT_S, child.kill)    # a child that never says LIVE is killed, and its end is a red below
        timer.start()
        try:
            ready = child.stdout.readline().strip()
        finally:
            timer.cancel()
        while_live = RESOLV_CONF.read_bytes()
        os.kill(child.pid, signal.SIGKILL)               # no `__exit__`, no `finally`: the kill of a step that timed out
        child.wait(timeout=LIMIT_S)
        after = RESOLV_CONF.read_bytes()
        err = child.stderr.read()
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            child.wait()
        _put_back(before)
    assert ready == "LIVE", "the probe did not get its trap live: %r %s" % (ready, err[-1500:])
    assert child.returncode == -signal.SIGKILL, child.returncode
    assert while_live == before, "while the trap was live the file of the machine was not what it was: %r (was %r)" % (while_live, before)
    assert after == before, "after the kill the file of the machine is not what it was: %r (was %r)" % (after, before)


if __name__ == "__main__":      # the child: `python <this file> probe_ask|probe_hold`, run through the script by the tests above
    {"probe_ask": probe_ask, "probe_hold": probe_hold}[sys.argv[1]]()
