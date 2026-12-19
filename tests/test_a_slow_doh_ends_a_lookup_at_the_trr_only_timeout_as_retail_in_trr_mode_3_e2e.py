"""E2E: when the DoH answers slower than ``network.trr.request_timeout_mode_trronly_ms``, a page behind a SOCKS5 proxy loads as it does on the stock Firefox 159 behind the same proxy, and the browser gave up the DoH request at the timeout of TRR mode 3 (the cell ``doh.slow``).

What it proves. Our channel behind a proxy runs the same TRR mechanism as Mozilla's TRR channel for the timeout of a lookup: a DoH request not answered inside ``network.trr.request_timeout_mode_trronly_ms`` is given up at that timeout, with no fallback to the resolver of the machine, and the page then ends as on the stock browser behind the same proxy. Why the controls are retail in TRR mode 3 and not default retail: default retail has no DoH in its profile and resolves through the system or the proxy, so mode 3 with the lab's DoH provider is the only way to make retail use the same resolver as ours.
It is NOT the parity of a page with the user at home. No cell of the matrix compares this reading with the user at home yet.

What a site can read. A fetch of a name whose DNS answer comes late either loads or fails with a network error, and how long the page waited for either. In TRR mode 3 (``network.trr.mode`` 3, DoH only) a TRR request
that is not answered inside the timeout of that mode ends with a failure and there is no fallback to the resolver of the machine; the timeout of mode 3 is ``network.trr.request_timeout_mode_trronly_ms``
(default 30000), the other one, ``network.trr.request_timeout_ms`` (default 1500), is the timeout of the modes that fall back (modules/libpref/init/StaticPrefList.yaml:16240 and :16246). Behind a proxy that takes the
name the lookup of the DoH is not the end of the page: the name goes to the proxy once the DoH request ended, so the outcome of the fetch is the stock browser's behind the same proxy, and the timeout that ended the DoH
request is read from the request itself (below).

The stimulus. One lab (``_proxy_lab.Lab``, loopback only) whose FakeDoh holds every answer for the names of the zone ``DELAY_S`` seconds (``delay_names``, a named delay and never a wait), and one fetch from the
lab's page of a new name of the zone (``_proxy_lab.visit``, the visit of the DNS-time tests). The answer comes long after ``network.trr.request_timeout_mode_trronly_ms`` 1000 (``TIMEOUT_PREFS``, given to the arms that
use DoH, together with ``network.trr.request_timeout_ms`` 60000, which is longer than the delay).

The arms, retail Firefox 159 (``INVPW_RETAIL_FIREFOX``; a missing reference is red, never a skip):
* ``retail, timeouts``: directly connected, resolving by DoH to the FakeDoh (``_proxy_lab.RETAIL_PREFS`` plus ``network.trr.mode`` 3 and the provider of the lab), given ``TIMEOUT_PREFS``: the control that mode 3 gives up
  at its own timeout;
* ``retail, defaults``: the same, given no timeout pref: the control that the slow DoH works and the name resolves;
* ``stock, behind the same proxy``: the stock browser with its default prefs and no TRR pref behind a SOCKS5 proxy of the lab of the same kind as ours (``_proxy_lab.stock_page``: ``RETAIL_PREFS`` and the prefs of the
  road, ``_dualstack_cells.retail_road_prefs``), the reference for the outcome;
* ``ours``: behind the SOCKS5 lab proxy, launched as the product launches it (the proxy goes to the core, the provider and the two prefs are its ``extra_prefs``: the core overlays ``extra_prefs`` on its prefs without
  refusing a ``network.trr.*`` one, ``invisible_core/prefs.py`` ``_apply_caller_overlay``).

The reading, per arm: the outcome class of the fetch, ``ok`` or ``error``, the seconds the test waited for it (printed, never judged by a number), and what the FakeDoh did with the type A question of the name: ``answered``
(the answer was sent to the client), ``cancelled`` (the client reset the stream, or closed the connection, before the answer: ``FakeDoh.cancelled_for``), or ``not asked``. The test waits for the FakeDoh to log one of
the two, with a deadline that is a declared guard (``DohOutcomeBlocked``), never an outcome.

The controls (``_stock_twin.BrokenControl`` otherwise, with every reading in the message: the lab or the reference is broken, and that says nothing about ours). ``retail, timeouts`` reads ``error`` and the DoH request
of the A question was cancelled (the failure is the timeout of mode 3, not a lookup that never reached the DoH); ``retail, defaults`` reads ``ok`` and the answer was sent; the stock browser behind the proxy reads ``ok``.
What the stock browser asked the DoH is printed and not judged: it does not use it.

The verdict. Ours reads the outcome class of the stock browser behind the same proxy, and the FakeDoh logged that ours cancelled the DoH request of the A question before the answer: the engine ended the request at
the timeout of mode 3 (1000 ms). On an engine that reads ``network.trr.request_timeout_ms`` for the DoH request of a proxied context, which is 60000 here, the answer is received after ``DELAY_S`` seconds and the test is red.

Where it runs. The row ``wrapper.e2e.doh`` of ci/required-suites.json (Linux and Windows, the legs that install retail), on the engine under test of the series' gate.
"""
from __future__ import annotations

import time
from typing import Any, Dict

import pytest

import _proxy_lab as lab_of
import _trr_columns as shared
from _doh_servers import QTYPE_A
from _proxy_lab import Lab, ours_page, retail_page, stock_page, visit
from _stock_twin import BrokenControl
from _waits import wait_until

pytestmark = [pytest.mark.e2e, pytest.mark.wall_clock]

#: The seconds the FakeDoh holds every answer of the zone: the stimulus, a named delay, far after the timeout of mode 3.
DELAY_S = 5.0
#: The two prefs the DoH arms are given (cell ``doh.slow``): the timeout of the modes that fall back is longer than the delay, the one of mode 3 is shorter than it.
TIMEOUT_PREFS: Dict[str, Any] = {"network.trr.request_timeout_ms": 60000, "network.trr.request_timeout_mode_trronly_ms": 1000}
#: The guard of the wait for the FakeDoh to log what became of the A question, in seconds: an anti-block guard and nothing else (the hold ends by itself after ``DELAY_S``). When it ends the test is red as ``DohOutcomeBlocked``.
DOH_OUTCOME_GUARD_S = lab_of.FETCH_DEADLINE_S


class DohOutcomeBlocked(AssertionError):
    """BLOCKED: the FakeDoh logged neither an answer nor a cancellation of the A question within ``DOH_OUTCOME_GUARD_S``. The test is red under this name and no outcome of the comparison is read from it."""


@pytest.fixture(autouse=True)
def _hermetic_session(monkeypatch):
    shared.make_hermetic(monkeypatch)


def _arm(lab: Lab, evaluate: Any, pause: Any) -> Dict[str, Any]:
    """One fetch of a new name of the zone: its outcome class, the seconds the test waited, and what the FakeDoh did with the type A question of the name: ``answered``, ``cancelled`` or ``not asked``."""
    began = time.perf_counter()
    reading = visit(lab, evaluate, pause)
    seconds = time.perf_counter() - began
    name = lab_of.host_of(reading["url"])
    doh = "not asked"
    if lab.doh.queries_for(name, QTYPE_A):
        if not wait_until(lambda: lab.doh.cancelled_for(name, QTYPE_A) or lab.doh.answers_for(name, QTYPE_A), DOH_OUTCOME_GUARD_S, pause):
            raise DohOutcomeBlocked("BLOCKED, no outcome of the comparison: the FakeDoh logged neither an answer nor a cancellation of the A question of %s within the guard of %d s (DOH_OUTCOME_GUARD_S)" % (name, DOH_OUTCOME_GUARD_S))
        doh = "cancelled" if lab.doh.cancelled_for(name, QTYPE_A) else "answered"
    return {"class": "error" if "error" in reading else "ok", "seconds": seconds, "doh": doh, "page": reading.get("error", "")}


def _line(label: str, reading: Dict[str, Any]) -> str:
    return "%s: %s after %.2f s, the A question of the DoH: %s%s" % (label, reading["class"], reading["seconds"], reading["doh"], " (%s)" % reading["page"] if reading["page"] else "")


def test_a_slow_doh_ends_a_lookup_at_the_trr_only_timeout_behind_a_proxy_as_retail_does(tmp_path):
    lab = Lab(tmp_path, DELAY_S)
    try:
        readings: Dict[str, Dict[str, Any]] = {}
        with retail_page(lab, prefs=TIMEOUT_PREFS) as (evaluate, pause):
            readings["retail, timeouts"] = _arm(lab, evaluate, pause)
        with retail_page(lab) as (evaluate, pause):
            readings["retail, defaults"] = _arm(lab, evaluate, pause)
        with stock_page(lab, "socks5") as (evaluate, pause, _stock_proxy):
            readings["stock, behind the same proxy"] = _arm(lab, evaluate, pause)
        labels = ("retail, timeouts", "retail, defaults", "stock, behind the same proxy")
        listing = "; ".join(_line(label, readings[label]) for label in labels)
        if readings["retail, timeouts"]["class"] != "error" or readings["retail, timeouts"]["doh"] != "cancelled" or readings["retail, defaults"]["class"] != "ok" or readings["retail, defaults"]["doh"] != "answered" \
                or readings["stock, behind the same proxy"]["class"] != "ok":
            raise BrokenControl("retail Firefox 159 in TRR mode 3 did not cancel the DoH request that the DoH answers after %.0f s when network.trr.request_timeout_mode_trronly_ms is 1000 (and fail the page), or did not "
                                "load it and receive the answer with the defaults, or the stock browser did not load the page behind the SOCKS5 proxy of the lab, so the lab or the reference is broken and this says nothing about ours. %s"
                                % (DELAY_S, listing))
        trust_model = lab.trust_model()
        with ours_page(lab, "socks5", trust_model, tmp_path, extra_prefs=TIMEOUT_PREFS) as (evaluate, pause, _proxy):
            readings["ours"] = _arm(lab, evaluate, pause)
        stock = readings["stock, behind the same proxy"]
        ours = readings["ours"]
        assert ours["class"] == stock["class"], ("ours behind a SOCKS5 proxy read the outcome %s where the stock browser behind the same proxy reads %s. %s; %s" % (ours["class"], stock["class"], listing, _line("ours", ours)))
        assert ours["doh"] == "cancelled", ("ours behind a SOCKS5 proxy did not cancel the DoH request of the A question before the answer that comes after %.0f s (FakeDoh: %s): the engine read a timeout longer than "
                                            "network.trr.request_timeout_mode_trronly_ms (1000 ms), network.trr.request_timeout_ms (60000 ms) or none, where retail in TRR mode 3 cancels at the first. %s; %s"
                                            % (DELAY_S, ours["doh"], listing, _line("ours", ours)))
    finally:
        lab.close()
