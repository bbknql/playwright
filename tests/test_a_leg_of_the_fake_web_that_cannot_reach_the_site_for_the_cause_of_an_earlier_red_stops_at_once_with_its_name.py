"""A leg of the fake web that cannot reach the site for the cause of an earlier red stops at once with its name.

Run 50523740899 (Linux and Windows): in ``test_the_fake_web_behind_a_proxy_double_ends_as_stock_behind_the_same_double_e2e.py`` the leg of ours of P2 behind ``socks5-names-only`` failed in ``_checked``
("OURS DID NOT GO THROUGH THE DOUBLE"), and the leg of ours of P4 behind the same double then walked every step to the guard of 120 s (``profile_p4.HANG_GUARD_MS``): the step of the job ended at 25 minutes
and the cells of the other doubles never ran. The cause of the red is the double and the leg, not the profile, so the end of the next leg follows the EVENT of the red, never a time. Held here, with no browser
(the stock client, the echoes, the double, ``_control`` and ``_ours`` are fakes):

* ``_checked`` writes ``(double, leg)`` in ``_UNREACHED`` when a leg did not reach the site (a broken control too), with the profile and the head of its message;
* ``_legs`` of the next profile stops a leg whose key is there BEFORE it starts the double of the leg, with ``pytest.fail``: the name of the leg, of the profile and of the double, and the citation of the earlier red;
  the control of P4 still runs when only ours was red in P2; a leg behind another double is not stopped (the key is the double); a P2 that was green registers nothing and both legs of P4 run.

No assertion of the cell is removed or loosened, no time is added: the cell stays red, and only stops at once.

Known-bad inputs: the old cell (no ``_UNREACHED``: ours of P4 starts its double and is driven again), a stop keyed by the leg alone (the red behind ``socks5-names-only`` stops a leg behind ``socks5``), a stop that
also takes the leg that was green, a P2 that was green that leaves a mark.
"""
from __future__ import annotations

import contextlib
from typing import Any, Dict, List, Tuple

import pytest

import test_the_fake_web_behind_a_proxy_double_ends_as_stock_behind_the_same_double_e2e as cell

pytestmark = pytest.mark.unit

SITE_PORT = 41234
ORIGIN = "http://t1.test:%d" % SITE_PORT
NAMES_ONLY = "socks5-names-only"


class _Proxy:
    port = 7777

    def __init__(self, records: List[Dict[str, Any]]) -> None:
        self.records = records
        self.stopped = False
        self.routes: List[Tuple[Any, ...]] = []

    def number_records(self) -> None:
        pass

    def serve_hosts(self, hosts: Any, at: Any, port: int) -> None:
        """``_legs`` ends the CONNECT to the DoH at the FakeDoh of the lab on every double (``_route_doh``): the call is recorded."""
        self.routes.append((list(hosts), at, port))

    def stop(self) -> None:
        self.stopped = True


class _Doh:
    port = 45678
    tls_failures: List[Any] = []


class _Lab:
    doh = _Doh()


class _Echoes:
    records: List[Any] = []
    failures: List[str] = []

    def served_by(self, proxy: Any) -> None:
        pass


class _World:
    """The fakes of one test: which legs reach the site (``reaches``, ``(double, leg)``, anything not named reaches it) and what was started and driven."""

    def __init__(self) -> None:
        self.reaches: Dict[Tuple[str, str], bool] = {}
        self.started: List[str] = []
        self.driven: List[str] = []
        self.doubles: List[_Proxy] = []

    def start_proxy(self, lab: Any, kind: str, name: str, udp: Any, names_only: bool = False) -> _Proxy:
        self.started.append(name)
        double, leg = name[len("fakeweb-"):].rsplit("-", 1)
        served = self.reaches.get((double, leg), True)
        double_made = _Proxy([{"command": "CONNECT", "target_kind": "name", "target": "t1.test", "port": SITE_PORT, "outcome": cell.dsp.OK if served else "refused"}])
        self.doubles.append(double_made)
        return double_made

    def control(self, sync_playwright: Any, proxy: Any, kind: str, run: Any) -> str:
        self.driven.append("control")
        return "control-outcome"

    def ours(self, sync_playwright: Any, lab: Any, proxy: Any, kind: str, binary: str, run: Any, echoes: Any) -> str:
        self.driven.append("ours")
        return "ours-outcome"

    def legs(self, profile: str, double: str = NAMES_ONLY) -> Dict[str, Any]:
        return cell._legs(_Lab(), "socks5", True, "/the/binary", lambda leg: None, double, ORIGIN, profile)


@pytest.fixture
def world(monkeypatch):
    made = _World()
    monkeypatch.setattr(cell, "_UNREACHED", {}, raising=False)      # raising=False: on the old cell the tests are red in their bodies, not in the fixture
    monkeypatch.setattr(cell, "_stock_client", lambda: object())
    monkeypatch.setattr(cell, "_echoes", lambda lab: contextlib.nullcontext(_Echoes()))
    monkeypatch.setattr(cell.lab_of, "_start_proxy", made.start_proxy)
    monkeypatch.setattr(cell, "_control", made.control)
    monkeypatch.setattr(cell, "_ours", made.ours)
    return made


def _failure_of(call: Any) -> str:
    with pytest.raises(pytest.fail.Exception) as raised:
        call()
    return str(raised.value)


def test_the_leg_of_ours_of_p4_stops_at_once_after_the_red_of_the_leg_of_ours_of_p2_behind_the_same_double(world):
    world.reaches[(NAMES_ONLY, "ours")] = False
    first = _failure_of(lambda: world.legs("P2"))
    assert first.startswith("OURS DID NOT GO THROUGH THE DOUBLE")
    assert world.driven == ["control", "ours"] and world.started == ["fakeweb-%s-control" % NAMES_ONLY, "fakeweb-%s-ours" % NAMES_ONLY]
    world.driven.clear()
    world.started.clear()
    text = _failure_of(lambda: world.legs("P4"))
    assert text.startswith("THE LEG OF OURS OF P4 BEHIND %s CANNOT REACH THE SITE" % NAMES_ONLY), text[:200]
    assert "P2: OURS DID NOT GO THROUGH THE DOUBLE" in text, "the message cites the red of P2"
    assert cell.RULE in text
    assert world.driven == ["control"], "the control of P4 runs as it did, and ours is not driven"
    assert world.started == ["fakeweb-%s-control" % NAMES_ONLY], "the double of ours is not even started"


def test_a_broken_control_of_p2_stops_the_control_of_p4_behind_the_same_double_at_once(world):
    world.reaches[(NAMES_ONLY, "control")] = False
    first = _failure_of(lambda: world.legs("P2"))
    assert first.startswith("BROKEN CONTROL")
    assert world.driven == ["control"], "the first red of P2 ends P2 at its control"
    world.driven.clear()
    world.started.clear()
    text = _failure_of(lambda: world.legs("P4"))
    assert text.startswith("THE LEG OF THE CONTROL OF P4 BEHIND %s CANNOT REACH THE SITE" % NAMES_ONLY), text[:200]
    assert "P2: BROKEN CONTROL" in text
    assert world.driven == [] and world.started == [], "neither the double nor the control of P4 starts"


def test_a_red_behind_socks5_names_only_does_not_stop_a_leg_behind_socks5(world):
    world.reaches[(NAMES_ONLY, "ours")] = False
    _failure_of(lambda: world.legs("P2"))
    world.driven.clear()
    out = world.legs("P4", double="socks5")
    assert world.driven == ["control", "ours"] and out["ours"][0] == "ours-outcome"


def test_a_green_p2_registers_nothing_and_both_legs_of_p4_run(world):
    first = world.legs("P2")
    assert first["control"][0] == "control-outcome" and first["ours"][0] == "ours-outcome"
    assert cell._UNREACHED == {}
    assert len(world.doubles) == 2 and all(any(route[2] == 443 and "doh.gateway.test" in route[0] for route in double.routes) for double in world.doubles), "each double of a leg is routed to the FakeDoh"
    world.driven.clear()
    second = world.legs("P4")
    assert world.driven == ["control", "ours"] and second["ours"][0] == "ours-outcome"


def test_a_p4_run_alone_is_judged_by_its_own_records_and_a_checked_without_a_profile_registers_nothing(world):
    world.reaches[(NAMES_ONLY, "ours")] = False
    text = _failure_of(lambda: cell._checked("ours", NAMES_ONLY, SITE_PORT, "x", [{"port": 1, "outcome": "refused"}]))
    assert text.startswith("OURS DID NOT GO THROUGH THE DOUBLE") and cell._UNREACHED == {}
    own = _failure_of(lambda: world.legs("P4"))
    assert own.startswith("OURS DID NOT GO THROUGH THE DOUBLE"), "no earlier red is registered: ours of P4 is driven and judged by what its double saw"
    assert world.driven == ["control", "ours"]
