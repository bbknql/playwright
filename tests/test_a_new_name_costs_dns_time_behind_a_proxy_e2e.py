"""E2E: the time a browser spends resolving a name it has never seen is DNS time for the page, behind an HTTP, an HTTPS and a SOCKS5 proxy as on retail.

What a page reads. Resource Timing of a fetch to a new name gives three numbers: ``gap`` (``domainLookupStart - startTime``, what passed before the DNS phase began),
``dns`` (``domainLookupEnd - domainLookupStart``) and ``connect`` (``connectEnd - connectStart``). On retail Firefox 159 connected directly the time of the resolution is
the DNS phase: ``dns`` is the time the answer took and ``gap`` is small. A browser that spends that time before ``domainLookupStart`` instead (the transaction is
held while the name is resolved, and the phase is marked afterwards) shows ``dns`` about 0 and a ``gap`` as long as the resolution: a page reads that as a browser that
never resolved the name.

The stimulus. ``FakeDoh`` holds every answer for the names of the test's zone by ``DELAY_S``, a named delay and not a wait: the resolution of a new name takes that long on
every browser of the test, so the verdict reads where that time falls, and no load of the machine can move it into or out of the DNS phase. The test needs no fixed pause:
what it waits for is the end of a fetch, with a deadline.

The four arms, one lab, loopback only (the lab proxies refuse every address outside it, the names resolve at the FakeDoh and nowhere else, the machine's network and hosts file
are not touched):

* retail Firefox 159 connected directly, DNS over HTTPS (TRR mode 3) to the same FakeDoh: the reference, the model of a user at the exit (``dualstack_known_differences.json``);
* ours behind the lab HTTP proxy, ours behind the lab HTTPS proxy, ours behind the lab SOCKS5 proxy, each launched as the product launches it: the proxy goes to the core, the DoH
  provider and its bootstrap address are the FakeDoh's.

The verdict of an arm is two conditions on the median of its visits: ``dns >= DELAY_MS - 1`` (the browser clamps these timings to one millisecond) and ``gap < DELAY_MS``.
Retail must pass both, or the lab is broken and nothing is said about ours (``BrokenControl``).
The second name of a browser is judged on its own too, by the same two conditions: it is fetched with the page open and, behind a proxy, with the first connections of the browser to the proxy
already made, and the record of the proxy says which case it is (a new tunnel, on a new connection to the proxy or on the one that was open) and must show a tunnel of its own for it. Retail
fetches the same second name.

Every visit fetches ``https://<a new random label>.<zone>:<port>/`` from a lab server whose certificate the profile trusts through the lab CA, so no name was ever resolved
before by that browser, and the name is a new one in the FakeDoh's zone for every visit.
"""
from __future__ import annotations

import statistics
from typing import Any, Dict, List

import pytest

from invisible_core import SessionGeo, decide_session_locale
from _stock_twin import BrokenControl
from invisible_playwright import InvisiblePlaywright

import _dualstack_cells as cells
import _lab_egress
import _proxy_lab as lab_of
import _retail_reference as retail
from _proxy_lab import KINDS, Lab, ours_page, retail_page, visit

pytestmark = [pytest.mark.e2e, pytest.mark.wall_clock]

#: The delay every answer of the zone is held, a stimulus the FakeDoh makes (``delay_names``).
DELAY_MS = 60
DELAY_S = DELAY_MS / 1000.0
#: Visits to a new name in one browser: the verdict reads the median, so one visit that the machine stalled cannot decide it.
VISITS = 3
GEO = SessionGeo("America/New_York", _lab_egress.an_exit(), latitude=40.7128, longitude=-74.0060, locale=decide_session_locale("en-US"))


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    import h2  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

    made = Lab(tmp_path_factory.mktemp("dns-timing"), DELAY_S)
    yield made
    made.close()


@pytest.fixture(scope="module")
def trust_model(lab, tmp_path_factory):
    """The files of a profile that trusts the CA of the lab, written by the retail browser (``trust_roots``) and copied into the profile of every launch of ours."""
    return cells.prepare_trust_model(retail.retail_executable(), str(lab.ca.ca_pem), tmp_path_factory.mktemp("dns-timing-trust"))


@pytest.fixture(autouse=True)
def _hermetic_session(monkeypatch):
    """No egress lookup on the internet and no egress drift check through the proxy: this test is about the browser's resolution, so the exit is declared."""
    monkeypatch.setattr("invisible_playwright.launcher.prepare_session_geo", lambda tz, proxy, locale, **_kw: GEO)
    monkeypatch.setattr(InvisiblePlaywright, "_assert_uscita_invariata", lambda self: None)
    monkeypatch.setattr("invisible_core._geo._http_get", _lab_egress.echoes_of(GEO.exit.v4))


# ------------------------------------------------------------------------------------------------------- what an arm reads
def _visits(lab: Lab, evaluate: Any, pause: Any, **kwargs: Any) -> List[Dict[str, Any]]:
    """``VISITS`` fetches of new names in the one browser; a fetch that fails is a failure of the lab, with what the page said and what the proxy recorded."""
    out = []
    for _ in range(VISITS):
        reading = visit(lab, evaluate, pause, **kwargs)
        if "error" in reading:
            pytest.fail("the fetch of %s failed: %s (the proxy recorded: %s)" % (reading["url"], reading["error"], lab_of.seen_by_the_proxy(lab, reading["url"])), pytrace=False)
        out.append(dict(reading["timing"], url=reading["url"], tunnels=reading["tunnels"], connections=reading["connections"]))
    return out


def _passes(reading: Dict[str, Any]) -> bool:
    return reading["dns"] >= DELAY_MS - 1 and reading["gap"] < DELAY_MS


def _case(visit_: Dict[str, Any]) -> str:
    """What the proxy's record says the visit did: the tunnels it asked for and the connections to the proxy it needed (None with no proxy)."""
    if visit_["connections"] is None:
        return "no proxy"
    if visit_["tunnels"] < 1:
        return "no tunnel of its own"
    if visit_["connections"] >= 1:
        return "a new tunnel on a new connection to the proxy"
    return "a new tunnel on the connection to the proxy that was open"


def _arm(visits: List[Dict[str, Any]], name: str) -> Dict[str, Any]:
    """The median of each number over the visits of an arm, the second name on its own, and the verdict on both (the second name is fetched with the page open and, behind a proxy,
    the browser's first connections to the proxy already made)."""
    median = {key: statistics.median(v[key] for v in visits) for key in ("gap", "dns", "connect")}
    why = []
    if median["dns"] < DELAY_MS - 1:
        why.append("dns %.1f ms < %d ms: the time of the resolution is not in the DNS phase" % (median["dns"], DELAY_MS - 1))
    if median["gap"] >= DELAY_MS:
        why.append("gap %.1f ms >= %d ms: the time of the resolution passed before domainLookupStart" % (median["gap"], DELAY_MS))
    second = visits[1]
    if not _passes(second):
        why.append("the second name: dns %.1f ms (needs >= %d), gap %.1f ms (needs < %d)" % (second["dns"], DELAY_MS - 1, second["gap"], DELAY_MS))
    if second["connections"] is not None and second["tunnels"] < 1:
        why.append("the second name opened no tunnel of its own through the proxy, so the lab cannot say what the browser did for it")
    return {"name": name, "visits": visits, **median, "ok": not why, "why": why}


def _line(arm: Dict[str, Any]) -> str:
    each = "; ".join("gap %.1f dns %.1f connect %.1f" % (v["gap"], v["dns"], v["connect"]) for v in arm["visits"])
    second = arm["visits"][1]
    return "%-7s gap %6.1f ms  dns %6.1f ms  connect %6.1f ms  -> %s  (visits: %s; second name: %s)" % (
        arm["name"], arm["gap"], arm["dns"], arm["connect"], "ok" if arm["ok"] else "RED: " + " and ".join(arm["why"]), each, _case(second))


def _report(lab: Lab) -> str:
    return "\n  " + "\n  ".join(_line(lab.arms[name]) for name in ("retail",) + KINDS if name in lab.arms)


@pytest.fixture(scope="module")
def retail_arm(lab):
    """Retail Firefox 159, directly connected, resolving by DoH to the FakeDoh: the arm the others are judged by. Its numbers are read once per module."""
    with retail_page(lab) as (evaluate, pause):
        lab.arms["retail"] = _arm(_visits(lab, evaluate, pause), "retail")
    return lab.arms["retail"]


# ============================================================================================================ tests
@pytest.mark.parametrize("kind", KINDS)
def test_a_new_name_costs_dns_time_behind_a_proxy(kind, lab, retail_arm, trust_model, engine_at_least, tmp_path):
    """The time of resolving a name never seen is in the DNS phase of the fetch behind a ``kind`` proxy, as on retail connected directly.

    The control first: retail must put the delay in the DNS phase and leave the gap small, else the lab says nothing about ours. Then the arm of ours: its ``dns`` is the delay and
    its ``gap`` is under it."""
    engine_at_least("firefox-74")
    if not retail_arm["ok"]:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159, connected directly with DNS over HTTPS to the FakeDoh that holds each answer %d ms, does not put that time in the DNS phase: %s%s"
                            % (DELAY_MS, "; ".join(retail_arm["why"]), _report(lab)))
    with ours_page(lab, kind, trust_model, tmp_path) as (evaluate, pause, proxy):
        lab.arms[kind] = _arm(_visits(lab, evaluate, pause, proxy=proxy), kind)
    print("dns timing, one line per arm (median of %d visits):%s" % (VISITS, _report(lab)))
    assert lab.arms[kind]["ok"], ("a name never seen costs no DNS time behind the %s proxy (the lab holds each answer %d ms; retail puts it in the DNS phase, each arm is judged by dns >= %d ms and gap < %d ms):%s"
                                  % (kind, DELAY_MS, DELAY_MS - 1, DELAY_MS, _report(lab)))
