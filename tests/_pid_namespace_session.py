"""One browser session of ``test_sessions_in_other_pid_namespaces_e2e.py``, run by the venv python of the published package inside a PID namespace.

    python _pid_namespace_session.py <name> <peer> <markers directory> <page url> <seed>

The session launches a headless browser, opens a page, reads its title, and keeps the browser open until the OTHER session has launched too (its marker file
appears, or its failure marker does: a failed peer must not leave this one waiting). While it waits it has nothing to do but be alive: what the test looks for
is what the other session does to the directories of this one at its own launch (the sweep of ``invisible_core._owned_dirs``). Each stage is written to
``<markers>/<name>.json``, replaced in one step, and the launch is announced by the empty file ``<markers>/launched-<name>``.

No fixed pause: the waits end on the marker of the peer, with a deadline far beyond a healthy run. The session never writes outside the markers directory and
the browser's own profile.
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path

PROFILE_PREFIX = "invisible_profile_"
#: A healthy launch is seconds; the deadline is what a slow runner is allowed, not the time the test expects.
GIVE_UP_S = 900.0
PAGE_TIMEOUT_MS = 60000


def wait_for(condition, seconds: float) -> bool:
    """Until ``condition()`` is true; False if ``seconds`` pass first."""
    deadline = time.monotonic() + seconds
    while True:
        if condition():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


def own_profiles(directory: str, pid: int) -> list:
    """The profile directories of this process in ``directory``: ``invisible_profile_<pid>_*``."""
    return sorted(str(p) for p in Path(directory).glob("%s%d_*" % (PROFILE_PREFIX, pid)) if p.is_dir())


def pid_is_alive_here(pid: int) -> bool:
    """Whether a process with this pid exists in THIS pid namespace (what the sweep of the core asks)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def main(argv: list) -> int:
    name, peer, markers, url, seed = argv[1], argv[2], Path(argv[3]), argv[4], int(argv[5])
    shared_tmp = os.environ["TMPDIR"]
    pid = os.getpid()
    result = {"name": name, "pid": pid, "stage": "started"}

    def record(**fields) -> None:
        result.update(fields)
        part = markers / (name + ".json.part")
        part.write_text(json.dumps(result), encoding="utf-8")
        os.replace(part, markers / (name + ".json"))

    def peer_pid():
        try:
            return int(json.loads((markers / (peer + ".json")).read_text(encoding="utf-8"))["pid"])
        except (OSError, ValueError, KeyError):
            return None

    record()
    try:
        from invisible_playwright import InvisiblePlaywright

        with InvisiblePlaywright(headless=True, timezone="UTC", seed=seed) as browser:
            record(stage="browser")
            page = browser.new_context().new_page()
            page.goto(url, timeout=PAGE_TIMEOUT_MS)
            title = page.evaluate("document.title")
            profiles = own_profiles(shared_tmp, pid)
            record(stage="launched", title=title, profile_at_launch=profiles)
            (markers / ("launched-" + name)).write_text("", encoding="utf-8")

            peer_done = lambda: (markers / ("launched-" + peer)).exists() or (markers / ("failed-" + peer)).exists()  # noqa: E731
            peer_ended_the_wait = wait_for(peer_done, GIVE_UP_S)
            other = peer_pid()
            record(stage="peer-launched", peer_ended_the_wait=peer_ended_the_wait,
                   peer_launched=(markers / ("launched-" + peer)).exists(),
                   peer_pid_visible=None if other is None else pid_is_alive_here(other),
                   profile_after_peer=own_profiles(shared_tmp, pid),
                   title_after_peer=page.evaluate("document.title"))
        record(stage="closed", profile_after_close=own_profiles(shared_tmp, pid))
        return 0
    except BaseException as error:  # noqa: BLE001 - the verdict is the test's; this only leaves the evidence and a marker for the peer
        record(stage="failed", error="%s: %s" % (type(error).__name__, error))
        (markers / ("failed-" + name)).write_text("", encoding="utf-8")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
