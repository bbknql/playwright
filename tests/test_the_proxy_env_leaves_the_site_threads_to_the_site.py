"""The ``env`` fixture of the dual-stack proxy tests judges the threads of the test and of the proxies, waits for the end of the site threads begun during the test, and is red when a site
connection ended by timeout.

``sites`` (``FamilyTargets``, scope module) answers a connection in a thread of its own, and only its own teardown, which comes after the one of ``env``, joins it. A test whose connection
to a site is over therefore can have a site thread that is still finishing when ``env`` looks, and ``env`` counted it as a thread the test had left: candidate run 49468912243, job 152306458228
(``wrapper.unit.all.windows``). Leaving the site threads out of the count altogether (6bada565) lost the check the count made by accident: a proxy that opens a connection to a site and never
closes or uses it leaves the site thread in ``recv`` until its timeout, and nothing was red. The site now records how each connection ended, and ``env`` waits for the end of the threads (the
event is the thread ending; ``DEAD_MAN`` only bounds a wait) and is red when one ended by timeout, naming the site, the peer and the proxy.

Four sessions of pytest are run on files written here, with the real fixtures ``sites`` and ``env`` of ``test_dualstack_proxies``:

* a test's connection to a site is over and the site thread is still finishing (it is held until something joins it): the session passes, and ``env`` is what joined it;
* a test starts a thread of its own and leaves it alive: the session has one error, the one of ``env`` (nothing was loosened: a thread of the test is still judged);
* a proxy connects to a site, answers its client with a refusal and keeps the connection to the site open: the session has one error, the one of ``env``, which says the connection ended by
  timeout and names the proxy (``DEAD_MAN`` is lowered inside that session only, so the timeout is short);
* the same, with the site not having accepted the connection yet when ``env`` closes (its loop is held until ``env`` waits for the acceptance): the same one error.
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

FINISHING_THREAD = HEADER + '''

@pytest.fixture
def finishing():
    """The site thread waits for this after it has answered, and is let go when something joins it (the wait of ``env``) or, at the latest, after ``env`` has looked (requested before it)."""
    released = threading.Event()
    yield released
    released.set()


def test_a_connection_that_is_over_while_its_site_thread_is_still_finishing(sites, finishing, monkeypatch, env):
    held = set()
    begin = sites._spawn
    join = threading.Thread.join

    def spawn(target, *args):
        if target.__name__ != "_answer":
            return begin(target, *args)

        def _answer(*given):
            held.add(threading.current_thread())
            try:
                target(*given)
            finally:
                finishing.wait(DEAD_MAN)

        return begin(_answer, *args)

    def joined(self, timeout=None):
        if self in held:
            finishing.set()
        return join(self, timeout)

    monkeypatch.setattr(sites, "_spawn", spawn)
    monkeypatch.setattr(threading.Thread, "join", joined)
    with socket.create_connection((LOOP4, sites.tcp_port), timeout=DEAD_MAN) as client:
        client.sendall(b"GET / HTTP/1.1\\r\\nHost: a.test\\r\\n\\r\\n")
        answer = b""
        while True:
            chunk = client.recv(65536)
            if not chunk:
                break
            answer += chunk
    assert answer.startswith(b"HTTP/1.1 200"), "the site did not answer: %r" % answer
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


PROXY_KEEPS_THE_CONNECTION = HEADER + '''
import test_dualstack_proxies as lab
import _dualstack_proxies as px


@pytest.fixture
def kept(sites):
    """The sockets the fake proxy keeps referenced (so nothing closes them) and the test closes AFTER ``env`` has looked (requested before it)."""
    sockets = []
    yield sockets
    for sock in sockets:
        sock.close()


@pytest.mark.parametrize("case", ["a-refusal-after-the-connection"])
def test_a_proxy_that_connects_to_a_site_and_refuses_its_client_keeps_the_connection(sites, kept, monkeypatch, env, case):
    monkeypatch.setattr(lab, "DEAD_MAN", 1.0)       # this session only: the site gives up on a silent peer after one second
    proxy = env.proxy(px.HTTP)
    dial = proxy._dial

    def dial_and_keep(host, port, declared_name=False):
        found = dial(host, port, declared_name)
        if found.upstream is not None:
            kept.append(found.upstream)             # connected, never used and never closed
            found.upstream, found.outcome = None, px.CONNECT_FAILED
        return found

    monkeypatch.setattr(proxy, "_dial", dial_and_keep)
    status, _body = lab.http_absolute(proxy, "http://%s:%d/family" % (LOOP4, sites.tcp_port))
    assert status == 502 and kept, "the fake proxy was meant to connect and then refuse: status %s, %d sockets kept" % (status, len(kept))
'''

#: The same connection, with the site not having accepted it yet when ``env`` closes: the loop of the sites is held before it begins the thread of the connection (the system has already completed
#: it for the proxy), and is let go when ``env`` waits for the acceptance or, at the latest, after ``env`` has looked (requested before it).
NOT_YET_ACCEPTED = PROXY_KEEPS_THE_CONNECTION.replace('''
@pytest.mark.parametrize''', '''
@pytest.fixture
def held(sites, monkeypatch):
    release = threading.Event()
    begin = sites._spawn
    wait = getattr(sites, "wait_accepted", None)

    def spawn(target, *args):
        if target.__name__ == "_answer":
            release.wait(DEAD_MAN)
        return begin(target, *args)

    def waiting(*args):
        release.set()
        return wait(*args)

    monkeypatch.setattr(sites, "_spawn", spawn)
    monkeypatch.setattr(sites, "wait_accepted", waiting, raising=False)
    yield release
    release.set()


@pytest.mark.parametrize''').replace("(sites, kept, monkeypatch, env, case):", "(sites, held, kept, monkeypatch, env, case):")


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
    output, counts = _run(tmp_path, FINISHING_THREAD)
    assert counts == {"tests": 1, "errors": 0, "failures": 0, "skipped": 0, "exit": 0}, "the session of a test whose connection to a site is over, with the site thread still finishing, must pass, and it gave %s; its output:\n%s" % (counts, output)


def test_a_thread_the_test_itself_left_alive_is_still_an_error_of_env(tmp_path):
    output, counts = _run(tmp_path, OWN_THREAD)
    assert counts["errors"] == 1 and counts["failures"] == 0 and counts["tests"] == 1, "a thread of the test left alive must be exactly one error of env, and the session gave %s; its output:\n%s" % (counts, output)
    assert "threads started during the test are still alive" in output and "the-test-own-thread" in output, "the error of env must name the thread of the test; the output:\n%s" % output


def test_a_connection_a_proxy_left_open_to_a_site_is_an_error_of_env_that_names_the_timeout_and_the_proxy(tmp_path):
    output, counts = _run(tmp_path, PROXY_KEEPS_THE_CONNECTION)
    assert counts["errors"] == 1 and counts["failures"] == 0 and counts["tests"] == 1, "a connection a proxy opened to a site and kept open must be exactly one error of env, and the session gave %s; its output:\n%s" % (counts, output)
    assert "ended by timeout" in output and "made by proxy http-0" in output and "tcp4:" in output and "a-refusal-after-the-connection" in output, "the error of env must say the connection ended by timeout, and name the site, the proxy and the case; the output:\n%s" % output


def test_a_connection_left_open_that_the_site_has_not_accepted_yet_is_still_an_error_of_env(tmp_path):
    output, counts = _run(tmp_path, NOT_YET_ACCEPTED)
    assert counts["errors"] == 1 and counts["failures"] == 0 and counts["tests"] == 1, "a connection left open that the site accepts only while env closes must be exactly one error of env, and the session gave %s; its output:\n%s" % (counts, output)
    assert "ended by timeout" in output and "made by proxy http-0" in output and "a-refusal-after-the-connection" in output, "the error of env must say the connection ended by timeout, and name the proxy and the case; the output:\n%s" % output
