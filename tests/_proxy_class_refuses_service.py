"""The double of the class ``socks-reply-4-after-three-seconds-to-a-service-of-mozilla``: a SOCKS5 proxy that refuses, with reply 4 (host unreachable) about three seconds after it got it, the CONNECT by name to the two hosts of Mozilla
that the browser asks in its own background (the server of Remote Settings and the host of the chain that signs its collections), and serves everything else.

WHAT WAS MEASURED. Retail Firefox 159.0.1, behind a SOCKS5 proxy that answers REP 4 after 3.0 s to the CONNECT to ``content-signature-2.cdn.mozilla.net``, resolves that name itself and connects to it direct; behind an HTTP proxy that answers 407 with
``Connection: close`` to the CONNECT to ``firefox.settings.services.mozilla.com`` it goes direct too, 8 runs out of 8. Both measures are of retail 159.0.1 behind a double of the lab. The code of Mozilla
that does it: ``netwerk/protocol/http/nsHttpChannel.cpp:9777-9788`` and ``4047-4081``, the pref ``network.proxy.failover_direct`` (true), for the channels that are be-conservative (the requests the browser makes for itself). Our build has
``failover_direct`` false (``invisible_core`` ``prefs.py:450``), so it never goes direct after a refusal; the cell reads the difference (``_dualstack_matrix.check_direct_after_refusal``, the column ``direct.after_refusal``).

THE RULE. Fixed and declared, never random (how it stands for the refusal of one name in the measure is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place). ``decide_connect`` answers ``proxies.reply_after(REPLY_CODE, REPLY_AFTER_MS)`` to EVERY CONNECT by name to a
host of ``refused_hosts()`` at port ``PORT``, whatever its order; every other name, every other port and every address literal is served. The hosts are the two names the lab answers for Mozilla (``_dualstack_mozilla.hosts()``, read from the pinned record and never typed
here); the lab's zone leads them to one address (``_dualstack_services.MOZILLA4`` and ``MOZILLA6``), so a browser of either leg sends the same CONNECTs through the double. Nothing here sleeps or reads a clock: the wait is the ``delay_ms`` of the decision.

THE CELL, OUT OF THE MATRIX. The matrix has no cell of this class (``cells()`` is empty, ``ClassEntry.cellless`` in the registry says why); the cell that was here is ``the_cell_out_of_the_matrix``, kept for the unit tests of the check. It was one cell on a SOCKS5 road (exit ``v4``, no UDP), the page ``dual.test`` loaded through the double, judged on the outcome against retail through the same double, and read on ``direct.after_refusal``: of the names the double refused, how many the browser then
asks the resolver of its own machine for. Expected: retail at least one, ours none. The difference is not declared in ``tests/gates/dualstack_known_differences.json`` yet: its signature is read from the first run.

WHEN THE RUNS CLOSE (``closes_on_the_mark``, ``retail_waits_for``). The CONNECT to the server of Remote Settings is asked by the browser in its own background, not by the page, so a run does not close until the double has recorded the answered
refusal (``scripted_reply``). Then the two legs end the window on the SAME event, which the lab builds: each browser loads one page of the lab's site with a visit number that no visit uses (the mark, ``_dualstack_matrix.REFUSAL_MARK_VISIT``), and the window
closes when the log of the lab's sites records the request of that page (``_dualstack_cells.wait_for_refusal``), never at the end of a load of the browser. What the cell reads is inside that window: the questions of the browser to the resolver of its
machine, counted when the mark arrived, so a question that comes after it is read in neither leg. A question to the resolver closes nothing: retail that asks it later than the mark is read as a retail that did not go direct (a problem of the reference,
red), and ours that asks it before the mark is read as having asked. Each wait is bound to its event and its guard ends only a hang: the run then reads ``blocked`` with the guard's name (the refusal never answered, or the mark that reached no server), never a "did not ask".
A leg whose refusal was not answered (``client_gone``) is a lab error of ``rule_fired``, never a zero read as ours.

NOT COVERED. The HTTP variant of the measure (407 with ``Connection: close``): behind an HTTP proxy that takes addresses ours resolves the names by the DoH of the core and the CONNECT names the address, so the rule by name would reach retail's leg only, and the
form of the 407 that was measured (its headers) is not in what the note gives.
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

ID = "socks-reply-4-after-three-seconds-to-a-service-of-mozilla"

#: The SOCKS5 reply of the class: 4, host unreachable (the reply retail 159.0.1 was measured to go direct after, to the CONNECT to content-signature-2.cdn.mozilla.net).
REPLY_CODE = 4
#: How long the proxy waits before it answers: 3000 ms, the wait of the measure on retail.
REPLY_AFTER_MS = 3000
#: The port of the CONNECTs that are refused: the services of Mozilla are https (the measured CONNECT to content-signature-2.cdn.mozilla.net was to 443).
PORT = 443


def _normal(name: str) -> str:
    return name.strip().rstrip(".").lower()


@functools.lru_cache(maxsize=1)
def refused_hosts() -> Tuple[str, ...]:
    """The names the double refuses: the two hosts of Mozilla of the lab (``_dualstack_mozilla.hosts()``), lower case. Read the first time a CONNECT needs them, so the process of the doubles does not load the record to start."""
    import _dualstack_mozilla as mozilla
    return tuple(_normal(name) for name in mozilla.hosts())


class RefusesService(proxies.Proxy):
    """A SOCKS5 proxy that answers ``REPLY_CODE`` after ``REPLY_AFTER_MS`` to a CONNECT by name to a host of ``refused_hosts()`` at ``PORT``, and serves every other CONNECT as the plain proxy does. A proxy of this class that is not SOCKS5 refuses nothing."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if self.config.kind == proxies.SOCKS5 and family is None and port == PORT and _normal(host) in refused_hosts():
            return proxies.reply_after(REPLY_CODE, REPLY_AFTER_MS)
        return super().decide_connect(host, port, family, order)


PROXY = RefusesService


def retail_waits_for() -> Dict[str, str]:
    """The record of the double the retail run waits for before it closes (optional name of the contract in ``_proxy_classes``): the answered refusal of the CONNECT by name to the server of Remote Settings, the first of the two hosts the browser asks. The matrix adds the name of the road."""
    import _nimbus_record as record
    return {"command": "CONNECT", "target_kind": proxies.KIND_NAME, "target": record.settings_host(), "outcome": proxies.SCRIPTED_REPLY}


def closes_on_the_mark() -> bool:
    """Whether the retail run of a cell of this class ends its window at the arrival of the mark that follows the refusal (optional name of the contract in ``_proxy_classes``): it does, as ours does; the matrix then gives it ``wait_for_refusal`` and not ``wait_for_record``."""
    return True


#: The legs that never send the request the rule acts on: none. Ours behind SOCKS5 sends the names to the double (it resolves nothing of its own), as retail does.
LEGS_WITHOUT_THE_REQUEST: dict = {}


def rule_fired(cell: "object", leg: str, records: List[dict]) -> Optional[str]:
    """``None`` when the rule of the class fired in this leg of the cell (``leg`` ``ours`` or ``retail``; ``records`` are the records of the double of the road of the cell in that leg, as ``Proxy._record`` wrote them): a CONNECT by name to a host of ``refused_hosts()`` at
    ``PORT`` was ANSWERED ``REPLY_CODE`` after ``REPLY_AFTER_MS`` (``scripted_reply``). A refusal whose client left during the wait (``client_gone``) does not count: what the browser does after a refusal it never got is not known. Otherwise the text of what is missing."""
    connects = [r for r in records if r.get("command") == "CONNECT"]
    for r in connects:
        if (r.get("outcome") == proxies.SCRIPTED_REPLY and r.get("code") == REPLY_CODE and r.get("delay_ms") == REPLY_AFTER_MS and r.get("port") == PORT
                and r.get("target_kind") == proxies.KIND_NAME and _normal(str(r.get("target") or "")) in refused_hosts()):
            return None
    gone = [r for r in connects if r.get("outcome") == proxies.CLIENT_GONE and _normal(str(r.get("target") or "")) in refused_hosts()]
    return ("the %s leg of the cell %s sent %d CONNECTs to the double of %s and none by name to a host of Mozilla at port %d was answered %d after %d ms (scripted_reply); %d left by the client during the wait (client_gone)"
            % (leg, cell.id, len(connects), ID, PORT, REPLY_CODE, REPLY_AFTER_MS, len(gone)))


def cells() -> List["object"]:
    """No cell: the class has its double and the check of the ``direct.after_refusal`` column keeps its unit tests, but the matrix has no cell of it. The cell that was here (``the_cell_out_of_the_matrix``) proved nothing about the product: the browser of ours never puts to the proxy
    the names of the services of Mozilla that the double refuses, so there was no refusal for ours to answer and the cell read the browser of ours against a refusal it never met. The registry says so (``ClassEntry.cellless``)."""
    return []


def the_cell_out_of_the_matrix() -> "object":
    """The cell that is NOT in the matrix: ``socks5-refused-service-of-mozilla``, the dual name of the page behind a SOCKS5 proxy whose exit has IPv4 only and that carries no UDP, judged on the outcome against retail through the same double, and read on ``direct.after_refusal``
    (``_dualstack_matrix.DIRECT_AFTER_REFUSAL_CHECK``). It is built here only for the unit tests of that check, of the wait that ends on the mark and of the reading of a log with no file, which run the check on the records of this cell; no run of the lab uses it."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return class_cell("socks5-refused-service-of-mozilla", m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, klass=ID), "dual-only", checks=("exit-asked", m.DIRECT_AFTER_REFUSAL_CHECK))
