"""Two sessions in two PID namespaces on one /tmp: the published package, on Debian 13, with a read-only HOME and no display.

Issue #635: on Codex Cloud (Debian 13, Python 3.12, no display, a read-only home) every launch of 0.59.0 and 0.60.0 ended with ``the browser exited during
startup`` and Firefox's own line ``Could not find profile folder.``, whatever cache, TMPDIR or timezone was tried. The profile the launch names was made a
moment before, in ``<TMPDIR>/invisible_profile_<pid>_<random>``, and was gone when Firefox opened it.

The mechanism (``invisible_core._owned_dirs``): a new session first sweeps the session directories of its temporary directory whose owner pid is not alive, and
asks whether a pid is alive with ``os.kill(pid, 0)``, in ITS pid namespace. A session of another pid namespace that shares the directory (a sandbox per run, one
/tmp) has a pid that is not alive here, so its live profile is taken for an orphan's and removed. That is what this file proves in the environment of the
report, with the package a user installs from the index:

* the job (``user-install.yml``, ``pid-namespaces``, through ``scripts/ci_pid_namespaces_in_debian.sh``) is a ``debian:trixie`` container, root, with HOME a
  read-only mount, no DISPLAY and no Xvfb; the package is installed from the index with ``uv`` into a fresh venv, the engine fetched into a cache of the
  workspace, TMPDIR a directory of the workspace shared by both sessions;
* session A and session B each run ``unshare --pid --fork --mount-proc`` (a pid namespace of their own, a /proc of their own) and each do: launch, a new page,
  ``goto`` a local file, read ``document.title``, stay open until the other has launched (a marker file: no fixed pause), close;
* B starts the moment A's profile directory exists, that is, while A is launching, and its python pid is far from A's (B burns ``BURN`` pids first), so that
  neither pid is alive in the other's namespace: the test checks that too, from the sessions themselves, and is red when the namespaces do not isolate pids,
  because a green there would prove nothing.

RED when: a session fails or its browser exits during startup, a profile directory of a live session is gone (when it launched, or after the other launched), a
log holds ``Could not find profile folder`` or ``exited during startup``, a title is not the page's, or the pid of one session is alive in the other's
namespace. The failure prints both logs and both records. The file is of the round after a publication (``tests/_post_publication.py``): only
``user-install.yml`` names it, and outside that job its preconditions say so and the test is red, never skipped.

The unit tests below run the verdict on known-bad records, with no browser.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

# The variables that must NOT cross into the venv or the sessions this file starts (a copy of ``invisible_core.install_job.LEAKS``, which this file cannot
# import: the job that runs it has no core on its runner; ``test_e2e_hermetic.py`` compares the copies).
_LEAKS = ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV",
          "INVISIBLE_PLAYWRIGHT_ENGINE_DIR", "INVISIBLE_PLAYWRIGHT_CACHE_DIR",
          "INVISIBLE_DOWNLOAD_DEADLINE", "STEALTHFOX_GITHUB_TOKEN", "GITHUB_TOKEN",
          "INVISIBLE_SEAL_FILE", "INVISIBLE_CORE_PIN", "INVISIBLE_CORE_AUTOFIX",
          "INVISIBLE_CORE_AUTOFIX_TIMEOUT", "UV", "STEALTHFOX_GEOIP_MMDB", "STEALTHFOX_SECURITY_STATE",
          "STEALTHFOX_FONT_MANIFEST", "STEALTHFOX_WEBRTC_NETWORK", "STEALTHFOX_WINDOWS_VERSION",
          "INVPW_CURSOR_TIMER", "REQUESTS_CA_BUNDLE", "INVISIBLE_CORE_AUTOFIX_ATTEMPTED", "STEALTHFOX_EXIT_HAS_NO_IPV4",
          "INVPW_SESSION_TOKEN", "INVPW_DESKTOP")


def _clean_env(base=None):
    """The environment to pass to a subprocess, without the variables that leak, and what was removed."""
    env = dict(os.environ if base is None else base)
    removed = [k for k in _LEAKS if k in env]
    for k in removed:
        env.pop(k, None)
    return env, removed


def _run(cmd, *, timeout: int = 600, check: bool = True, env=None, cwd=None):
    env, removed = _clean_env(env)
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, env=env,
                       cwd=str(cwd) if cwd is not None else None)
    if check and r.returncode != 0:
        note = "\n--- environment ---\nremoved before launching: %s" % ", ".join(removed) if removed else ""
        raise AssertionError("%s exited %s\n--- stdout ---\n%s\n--- stderr ---\n%s%s" % (
            " ".join(str(c) for c in cmd), r.returncode, r.stdout[-3000:], r.stderr[-3000:], note))
    return r


DIST = "invisible-playwright"
HERE = Path(__file__).resolve().parent
DRIVER = HERE / "_pid_namespace_session.py"
PROFILE_PREFIX = "invisible_profile_"
PROFILE_LOST = "Could not find profile folder"
EXITED_AT_START = "exited during startup"
PAGE_TITLE = "a page of a session in a pid namespace"

#: Processes session B starts and ends before its python: its pid is then far from A's (A's is 2), so that neither is alive in the other's namespace. Without
#: it both sessions would be low pids of two fresh namespaces, one pid would be alive in the other and the sweep would leave the directory, a green that
#: depends on the order of the forks.
BURN = 300

#: The deadlines (seconds): what a slow runner is allowed. A healthy install is minutes, a launch seconds.
INSTALL_S = 900
FETCH_S = 1800
SESSION_S = 900
EVENT_S = 300
TEST_DEADLINE_S = 3600

UNSHARE = ["unshare", "--pid", "--fork", "--mount-proc", "--kill-child"]
#: ``$1`` pids burned, then the command. The command is not the last of the script (bash would exec it as pid 1): its status is kept and returned.
WRAPPER = 'n="$1"; shift; while [ "$n" -gt 0 ]; do /bin/true; n=$((n - 1)); done; "$@"; code=$?; exit "$code"'


def wait_for(condition, seconds: float) -> bool:
    """Until ``condition()`` is true; False if ``seconds`` pass first."""
    deadline = time.monotonic() + seconds
    while True:
        if condition():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


# ── the verdict ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def problems_of(name: str, record, log: str, code) -> list:
    """What is wrong with one session, from its record, its log and its exit code; none when it did all it was asked."""
    out = []
    if not record:
        return ["%s: left no record (it never started, or the namespace could not be made): exit code %r" % (name, code)]
    if code != 0:
        out.append("%s: exited with code %r at stage %r" % (name, code, record.get("stage")))
    if record.get("stage") != "closed":
        out.append("%s: did not run to its close, stopped at stage %r: %s" % (name, record.get("stage"), record.get("error", "no error recorded")))
    if PROFILE_LOST in log:
        out.append("%s: its log holds %r, the report of #635" % (name, PROFILE_LOST))
    if EXITED_AT_START in log or EXITED_AT_START in str(record.get("error", "")):
        out.append("%s: its Firefox exited during startup" % name)
    if "title" in record and record["title"] != PAGE_TITLE:
        out.append("%s: document.title was %r, the page's is %r" % (name, record["title"], PAGE_TITLE))
    if "profile_at_launch" in record and not record["profile_at_launch"]:
        out.append("%s: its profile directory was not on disk when its page had loaded" % name)
    if "profile_after_peer" in record and not record["profile_after_peer"]:
        out.append("%s: its profile directory of a LIVE session disappeared while the other session launched" % name)
    if record.get("peer_launched") is False:
        out.append("%s: the other session never launched (the wait ended on its failure or at the deadline)" % name)
    if record.get("peer_pid_visible") is True:
        out.append("%s: the pid of the other session is alive in its pid namespace: the namespaces do not isolate pids and this run proves nothing" % name)
    if record.get("title_after_peer") not in (None, PAGE_TITLE):
        out.append("%s: document.title after the other launched was %r" % (name, record["title_after_peer"]))
    return out


def verdict(records: dict, logs: dict, codes: dict) -> list:
    """The problems of both sessions, and the one that no session can see alone: the two pids must differ."""
    out = []
    for name in sorted(records):
        out += problems_of(name, records[name], logs.get(name, ""), codes.get(name))
    pids = {n: r["pid"] for n, r in records.items() if r and "pid" in r}
    if len(pids) == 2 and len(set(pids.values())) == 1:
        out.append("both sessions have pid %s: the sweep skips its own pid, so this run proves nothing" % next(iter(pids.values())))
    return out


def _good(name: str, pid: int) -> dict:
    return {"name": name, "pid": pid, "stage": "closed", "title": PAGE_TITLE, "profile_at_launch": ["/t/invisible_profile_%d_x" % pid],
            "peer_launched": True, "peer_pid_visible": False, "profile_after_peer": ["/t/invisible_profile_%d_x" % pid],
            "title_after_peer": PAGE_TITLE, "profile_after_close": []}


@pytest.mark.unit
def test_a_run_in_which_both_sessions_did_all_they_were_asked_has_no_problem():
    assert verdict({"a": _good("a", 2), "b": _good("b", 303)}, {"a": "", "b": ""}, {"a": 0, "b": 0}) == []


@pytest.mark.unit
def test_the_report_of_635_is_red_whichever_way_it_shows():
    gone = dict(_good("a", 2), profile_after_peer=[])
    assert any("LIVE session disappeared" in p for p in verdict({"a": gone, "b": _good("b", 303)}, {"a": "", "b": ""}, {"a": 0, "b": 0}))
    failed = {"name": "b", "pid": 303, "stage": "failed",
              "error": "Error: BrowserType.launch: the browser exited during startup, before the protocol could be used.\n it printed:\n Could not find profile folder."}
    log = "*** You are running in headless mode.\n%s\n" % PROFILE_LOST
    found = verdict({"a": _good("a", 2), "b": failed}, {"a": "", "b": log}, {"a": 0, "b": 1})
    assert any(PROFILE_LOST in p for p in found) and any("exited during startup" in p for p in found) and any("exited with code 1" in p for p in found), found
    never = verdict({"a": None, "b": _good("b", 303)}, {"a": "", "b": ""}, {"a": 125, "b": 0})
    assert any("left no record" in p for p in never), never


@pytest.mark.unit
def test_a_run_whose_namespaces_do_not_isolate_the_pids_is_red_and_so_is_one_with_the_same_pid_twice():
    seen = dict(_good("b", 303), peer_pid_visible=True)
    assert any("do not isolate" in p for p in verdict({"a": _good("a", 2), "b": seen}, {"a": "", "b": ""}, {"a": 0, "b": 0}))
    assert any("both sessions have pid 2" in p for p in verdict({"a": _good("a", 2), "b": _good("b", 2)}, {"a": "", "b": ""}, {"a": 0, "b": 0}))


@pytest.mark.unit
def test_a_wrong_title_and_a_peer_that_never_launched_are_red():
    wrong = dict(_good("a", 2), title="Not found")
    never = dict(_good("b", 303), peer_launched=False)
    found = verdict({"a": wrong, "b": never}, {"a": "", "b": ""}, {"a": 0, "b": 0})
    assert any("document.title was" in p for p in found) and any("never launched" in p for p in found), found


@pytest.mark.unit
def test_the_wrapper_keeps_its_command_off_the_last_line_so_that_bash_does_not_exec_it_as_pid_1():
    """``bash -c 'a; b'`` may exec ``b``: the session would then be pid 1 of its namespace, alive in every namespace, and the sweep would never take its
    directory (a green for the wrong reason). The command is followed by two more statements, and the wrapper burns the number of pids it is given."""
    assert WRAPPER.index('"$@"') < WRAPPER.index("code=$?") < WRAPPER.index('exit "$code"')
    assert "/bin/true" in WRAPPER and WRAPPER.startswith('n="$1"; shift;')


# ── the environment of the report ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def os_release() -> dict:
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        return {}
    return dict((k, v.strip('"')) for k, v in re.findall(r"^(\w+)=(.*)$", text, re.M))


def environment_problems(env: dict) -> list:
    """What is not the environment of the report (#635), as sentences. Outside the job these say how to run the file: it is red, not skipped."""
    how = "run the file through scripts/ci_pid_namespaces_in_debian.sh in a privileged debian:trixie container (user-install.yml, job pid-namespaces)"
    out = []
    release = os_release()
    if sys.platform != "linux" or release.get("ID") != "debian" or release.get("VERSION_ID") != "13":
        out.append("this is not Debian 13 (%s %s): %s" % (release.get("ID"), release.get("VERSION_ID"), how))
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        if env.get(name):
            out.append("%s is set: the environment of the report has no display" % name)
    home = env.get("HOME", "")
    probe = Path(home) / ".invpw-write-probe"
    try:
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        out.append("HOME (%r) is writable: the environment of the report has a read-only home. %s" % (home, how))
    except OSError:
        pass
    if sys.platform == "linux":
        made = subprocess.run(UNSHARE + ["sh", "-c", "echo $$"], capture_output=True, text=True, timeout=60)
        if made.returncode != 0 or made.stdout.strip() != "1":
            out.append("`unshare --pid --fork --mount-proc` does not make a pid namespace here (exit %s, %r, %r): the container needs --privileged"
                       % (made.returncode, made.stdout.strip(), made.stderr.strip()[-300:]))
    return out


# ── the test ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def workspace() -> Path:
    root = Path(tempfile.mkdtemp(prefix="invpw-pidns-"))
    yield root
    shutil.rmtree(root, ignore_errors=True)


def _env_of_the_report(workspace: Path) -> dict:
    """The environment of the sessions: the caller's without what leaks, HOME as it is (read-only), no display, the cache and TMPDIR in the workspace."""
    env, _removed = _clean_env()
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        env.pop(name, None)
    shared_tmp = workspace / "tmp"
    shared_tmp.mkdir(exist_ok=True)
    env["INVISIBLE_PLAYWRIGHT_CACHE_DIR"] = str(workspace / "cache")
    env["XDG_CACHE_HOME"] = str(workspace / "cache")
    env["TMPDIR"] = env["TMP"] = env["TEMP"] = str(shared_tmp)
    env["UV_CACHE_DIR"] = str(workspace / "uv-cache")
    env["UV_NO_CACHE"] = "1"
    env["UV_PYTHON_DOWNLOADS"] = "never"
    return env


@pytest.fixture(scope="module")
def published(workspace: Path) -> Path:
    """The python of a fresh venv with the published package installed from the index by uv, and the engine fetched into the cache of the workspace."""
    env = _env_of_the_report(workspace)
    (workspace / "cache").mkdir(exist_ok=True)
    venv = workspace / "venv"
    version = "%d.%d" % sys.version_info[:2]
    _run([sys.executable, "-m", "uv", "venv", "--python", version, venv], env=env, timeout=INSTALL_S)
    python = venv / "bin" / "python"
    wanted = os.environ.get("INVPW_E2E_VERSION")
    _run([sys.executable, "-m", "uv", "pip", "install", "--python", python, "%s==%s" % (DIST, wanted) if wanted else DIST], env=env, timeout=INSTALL_S)
    _run([venv / "bin" / "invisible-playwright", "fetch"], env=env, timeout=FETCH_S)
    return python


def _start(workspace: Path, python: Path, name: str, peer: str, burn: int, env: dict, seed: int, page: Path):
    log = open(workspace / ("%s.log" % name), "wb")
    command = UNSHARE + ["bash", "-c", WRAPPER, "bash", str(burn), str(python), str(DRIVER), name, peer, str(workspace / "markers"), page.as_uri(), str(seed)]
    return subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL), log


@pytest.mark.timeout(TEST_DEADLINE_S)
@pytest.mark.e2e
def test_two_sessions_in_two_pid_namespaces_on_one_tmp_each_keep_their_profile(workspace: Path, published: Path):
    """#635: A launches; while its profile directory is there and its browser is starting, B launches in another pid namespace on the same TMPDIR. Neither
    may lose its profile, exit at startup or log ``Could not find profile folder``; both read the page's title and stay open until the other has launched."""
    stale = environment_problems(os.environ)
    assert not stale, "the environment is not the one of the report:\n  " + "\n  ".join(stale)

    env = _env_of_the_report(workspace)
    shared_tmp = Path(env["TMPDIR"])
    (workspace / "markers").mkdir()
    page = workspace / "page.html"
    page.write_text("<!doctype html><title>%s</title><p>a page</p>" % PAGE_TITLE, encoding="utf-8")

    sessions = {}
    logs = {}
    try:
        sessions["a"], logs["a"] = _start(workspace, published, "a", "b", 0, env, 1, page)
        # The event B waits for: A's profile directory is on disk, so A is launching. A session that ends first has nothing to wait for.
        a_is_launching = wait_for(lambda: any(p.name.startswith(PROFILE_PREFIX) for p in shared_tmp.iterdir()) or sessions["a"].poll() is not None, EVENT_S)
        assert a_is_launching, "session A made no profile directory in %s within %d s" % (shared_tmp, EVENT_S)
        sessions["b"], logs["b"] = _start(workspace, published, "b", "a", BURN, env, 2, page)
        codes = {}
        for name, proc in sessions.items():
            try:
                codes[name] = proc.wait(timeout=SESSION_S)
            except subprocess.TimeoutExpired:
                codes[name] = None
    finally:
        for proc in sessions.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=60)
        for log in logs.values():
            log.close()

    records = {}
    for name in ("a", "b"):
        try:
            records[name] = json.loads((workspace / "markers" / (name + ".json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            records[name] = None
    texts = {name: (workspace / ("%s.log" % name)).read_text(encoding="utf-8", errors="replace") for name in ("a", "b")}
    found = verdict(records, texts, codes)
    assert not found, ("#635 reproduced: two sessions in two pid namespaces on one TMPDIR:\n  " + "\n  ".join(found)
                       + "".join("\n\n--- log of session %s (exit %r) ---\n%s\n--- record of session %s ---\n%s"
                                 % (n.upper(), codes.get(n), texts[n][-6000:], n.upper(), json.dumps(records[n], indent=1)) for n in ("a", "b"))
                       + "\n\n--- %s now ---\n%s" % (shared_tmp, "\n".join(sorted(p.name for p in shared_tmp.iterdir()))))
