"""``speak()`` of an utterance under the voices a launch declares ends as retail Firefox 159 does on Windows, and ends with ``error`` on Linux (the declared difference of Linux).

The decision (20/12, "``speak()`` stays as it is today"): the request of the page goes to the speech service of the host, as in retail, and the page reads what that service
answers. The source of the expected sequence is the retail capture ``RetailCaptures`` ``captures/speech-voices/20261220`` (``notes/speech-voices.md``, section "speak()"): ``start``,
``boundary`` of the sentence, one ``boundary`` of a word for each word, ``end``. The test does not copy that sequence: it reads it, in the same run and on the same runner, from the retail
build that ``INVPW_RETAIL_FIREFOX`` names, and compares ours with it.

What is read, on both sides, is the order of the events of one utterance of two words at ``volume = 0``: ``start``, ``end``, ``error`` and ``boundary`` (with its ``name``). The wait is
the final event (``end`` or ``error``), delivered on the same channel as the others, never a time; the only clock is the deadline of 30 s of ``wait_until``.

THE DECLARED DIFFERENCE, in one place (``OS_NAME``). On Windows the host has the speech service retail uses (SAPI), so ours and retail give the same sequence. On Linux the runner has
no speech engine of the kind retail uses (speech-dispatcher is not installed), so ``speak()`` of ours ends with ``error`` alone, and the sequence of retail Windows is not the one of
ours. The test is red when the difference is not where it is declared: on Windows when the two sequences differ, on Linux when they are the same (the difference has vanished, and
the declaration has to go) or when ours is not the one ``error``.

A missing retail build is red (``MissingReference``), never a skip.

Where it runs. Part 4 of the jobs ``e2e-network-cells`` (Linux) and ``e2e-network-cells-windows`` of ``.github/workflows/e2e.yml``, on the published engine, and the row ``wrapper.e2e.doh``
of ci/required-suites.json (Linux and Windows, the legs that install retail), on the engine under test of the series' gate.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from _fission_frames import Sites  # noqa: E402
from _retail_reference import RetailDriver, RetailSession, retail_executable  # noqa: E402
from _session_end import EndingPlaywright  # noqa: E402
from _waits import wait_until  # noqa: E402

pytestmark = pytest.mark.e2e

#: THE ONE PLACE of the declared difference: on Linux the host has no speech engine of the retail's kind, so ``speak()`` of ours ends with ``error``. On Windows the sequence of ours is the retail's.
OS_NAME = "windows" if sys.platform == "win32" else "linux"
SPEAK_JS = r"""
window.__seq = []; window.__done = false;
const u = new SpeechSynthesisUtterance('hello world'); u.volume = 0;
for (const t of ['start', 'end', 'error']) u.addEventListener(t, () => { window.__seq.push(t); if (t !== 'start') window.__done = true; });
u.addEventListener('boundary', e => window.__seq.push('boundary:' + e.name));
speechSynthesis.speak(u);
"""


def test_speak_of_a_declared_voice_ends_as_retail_on_windows_and_as_error_on_linux(firefox_binary):
    executable = retail_executable()
    with Sites() as sites:
        sites.route("A", "/speak", "<!doctype html><title>speak</title><script>%s</script>" % SPEAK_JS)
        with EndingPlaywright(seed=42, binary_path=firefox_binary, headless=True, locale="en-US", timezone="America/New_York") as browser:
            page = browser.new_page()
            page.goto(sites.url("A", "/speak"))
            assert wait_until(lambda: page.evaluate("() => window.__done"), 30, lambda: page.wait_for_timeout(100)), \
                "the utterance of ours never ended nor failed: %r" % page.evaluate("() => window.__seq")
            ours = page.evaluate("() => window.__seq")
        with RetailSession(executable, 1.0) as session:
            driver = RetailDriver(session)
            driver.goto(sites.url("A", "/speak"))
            assert wait_until(lambda: driver.eval("window.__done"), 30, lambda: driver.wait_for_timeout(100)), \
                "the utterance of retail never ended nor failed: %r" % driver.eval("window.__seq")
            retail = driver.eval("window.__seq")
    if OS_NAME == "windows":
        assert ours == retail, ("ours and retail differ on Windows", ours, retail)
    else:
        assert ours == ["error"], ("ours does not end with the one error on Linux", ours)
        assert retail != ours, ("the declared difference of Linux is gone: retail gives the same sequence as ours", ours, retail)
