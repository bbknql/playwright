"""The ``env`` fixture of the dual-stack proxy tests judges the threads of the test and of the proxies, and leaves the threads of the sites to the ``sites`` fixture.

``sites`` (``FamilyTargets``, scope module) answers a connection in a thread of its own, and only its own teardown, which comes after the one of ``env``, joins it. A test that holds a
connection open (a head that is not finished) therefore has a site thread alive when ``env`` looks, and ``env`` counted it as a thread the test had left: candidate run 49468912243, job 152306458228
(``wrapper.unit.all.windows``).

Two sessions of pytest are run on files written here, with the real fixtures ``sites`` and ``env`` of ``test_dualstack_proxies``:

* a test holds a connection to a site open while the proxies stop (the socket is closed by a fixture that is torn down AFTER ``env``): the session passes;
* a test starts a thread of its own and leaves it alive: the session has one error, the one of ``env`` (nothing was loosened: a thread of the test is still judged).
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Dict, Tuple

import pytest

pytestmark = pytest.mark.unit

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"
#: A session that has not finished in this many seconds is stuck, not slow: a bound for a failure message, never a pace.
DEAD_MAN = 120.0

#: The inner file imports the fixtures as they are: ``sites`` and ``env`` are the ones under test.
HEADER = '''
import socket
import threading

import pytest

from test_dualstack_proxies import DEAD_MAN, LOOP4, env, sites  # noqa: F401
'''

HELD_CONNECTION = HEADER + '''

@pytest.fixture
def held(sites):
    """Closes what the test holds open. Requested BEFORE ``env``: it is torn down AFTER it."""
    sockets = []
    yield sockets
    for sock in sockets:
        sock.close()


def test_a_connection_held_open_while_the_proxies_stop(sites, held, env, monkeypatch):
    spawned = threading.Condition()
    answers = []
    begin = sites._spawn

    def spawn(target, *args):
        thread = begin(target, *args)
        with spawned:
            answers.append(thread.name)
            spawned.notify_all()
        return thread

    monkeypatch.setattr(sites, "_spawn", spawn)
    held.append(socket.create_connection((LOOP4, sites.tcp_port), timeout=DEAD_MAN))
    held[0].sendall(b"GET / HTTP/1.1\\r\\nHost: a.test\\r\\n")        # the head is not finished: the thread of the site stays in recv
    with spawned:
        if not spawned.wait_for(lambda: "site-_answer" in answers, DEAD_MAN):
            pytest.fail("the site made no thread to answer the connection in %.0f s; the threads it made were: %s" % (DEAD_MAN, answers))
'''

OWN_THREAD = HEADER + '''

@pytest.fixture
def parked(sites):
    """A thread of the test that is left alive; it is stopped AFTER ``env`` has looked (requested before it), so no process stays behind."""
    release = threading.Event()
    thread = threading.Thread(target=release.wait, args=(DEAD_MAN,), name="the-test-own-thread", daemon=True)
    yield thread
    release.set()
    thread.join(DEAD_MAN)


def test_a_thread_of_the_test_left_alive(sites, parked, env):
    parked.start()
'''


def _run(tmp_path: Path, body: str) -> Tuple[str, Dict[str, int]]:
    inner = tmp_path / "test_inner_session.py"
    inner.write_text(textwrap.dedent(body), encoding="utf-8")
    report = tmp_path / "report.xml"
    environment = {k: v for k, v in os.environ.items() if k not in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTEST_CURRENT_TEST")}
    environment["PYTHONPATH"] = os.pathsep.join([str(TESTS), str(SRC)])
    command = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=", "--rootdir", str(tmp_path), "--junitxml", str(report), "-q", "-rA", str(inner)]
    try:
        done = subprocess.run(command, cwd=str(tmp_path), env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=DEAD_MAN, text=True, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as stuck:
        out = stuck.stdout.decode("utf-8", "replace") if isinstance(stuck.stdout, bytes) else (stuck.stdout or "")
        pytest.fail("the inner pytest session did not finish in %.0f s; its output so far:\n%s" % (DEAD_MAN, out))
    assert report.exists(), "the inner pytest session wrote no report (exit code %d); its output:\n%s" % (done.returncode, done.stdout)
    suite = ElementTree.parse(report).getroot().find("testsuite")
    counts = {name: int(suite.attrib[name]) for name in ("tests", "errors", "failures", "skipped")}
    counts["exit"] = done.returncode
    return done.stdout, counts


def test_a_site_thread_waiting_for_its_connection_is_not_a_thread_the_test_left_alive(tmp_path):
    output, counts = _run(tmp_path, HELD_CONNECTION)
    assert counts == {"tests": 1, "errors": 0, "failures": 0, "skipped": 0, "exit": 0}, "the session of a test that holds a connection to a site open must pass, and it gave %s; its output:\n%s" % (counts, output)


def test_a_thread_the_test_itself_left_alive_is_still_an_error_of_env(tmp_path):
    output, counts = _run(tmp_path, OWN_THREAD)
    assert counts["errors"] == 1 and counts["failures"] == 0 and counts["tests"] == 1, "a thread of the test left alive must be exactly one error of env, and the session gave %s; its output:\n%s" % (counts, output)
    assert "threads started during the test are still alive" in output and "the-test-own-thread" in output, "the error of env must name the thread of the test; the output:\n%s" % output
