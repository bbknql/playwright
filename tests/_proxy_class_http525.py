"""The double of the class ``http-525-after-about-ten-seconds``: an HTTP gateway that takes the CONNECTs of the IPv4 family and answers most of them 525 after about ten seconds, a few 200 after two and after eight, and refuses
the IPv6 family with 400 after about three.

The class (``classes/http-525-after-about-ten-seconds.json`` of the catalogue): a real HTTP gateway that takes a CONNECT by an IPv4 address or by an IPv4-only name, to port 80 or 443, holds it and answers 525 about ten seconds
later, long after a client with a read timeout of five seconds has gone (``response.answers.client_gone_ms``); in the one session of three where it did so, it also served two CONNECTs of the family with 200, after 2181 ms
and after 8223 ms (``response.same_session_others``), and the CONNECTs of the IPv6 family were answered 400 after about three seconds in every session (``response.ipv6_family_in_all_sessions``). Retail sends none of these
requests (``stock``): its CONNECTs by name to the hosts of the page, which have both families, were all 200. The class matters for the deadline of the product's measurement of its exit: the core of b2d31a1 read the reply at
five seconds and failed the launch, the core of today waits for the reply inside its budget. The double reproduces the answers and nothing else: the greeting, the credentials, the exit, the UDP and the headers are those of
``Proxy``. It overrides ``decide_connect`` and ``reset_state`` and nothing else.

WHICH CONNECTs GET WHICH ANSWER (the rule is FIXED and declared, never random; how it stands for the "sometimes" of the real gateway is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place). Only a CONNECT to port 80 or
443 is of the class (``request.ports``); a CONNECT to any other port is served as the plain proxy serves it. For the family of the destination:

* IPv6 (an IPv6 literal, or a name whose lab DNS has AAAA and no A): ``V6_STATUS`` after ``V6_AFTER_MS``, every time.
* IPv4, by an address: the first CONNECT to an IPv4 literal at port 443 of the run is served after ``FIRST_OK_AFTER_MS`` and the second after ``SECOND_OK_AFTER_MS`` (the two 200 of the entry were both ``v4-literal`` at
  port 443, ``same_session_others[].form`` and ``.port``); every other CONNECT to an IPv4 literal (the later ones at 443, every one at 80) is answered ``REFUSE_STATUS`` after ``REFUSE_AFTER_MS``.
* IPv4, by a name: a name whose lab DNS has A and no AAAA (an IPv4-only name, ``applies_to``: the echo services of the core are such names) is answered ``REFUSE_STATUS`` after ``REFUSE_AFTER_MS``.
* A name with both families (the page of the lab, the hosts of Firefox's own services: the hosts retail asks, ``stock.retail_connects_by_reply``), a name whose lookup fails and a name with no record at all are served as the
  plain proxy serves them. So retail, which asks the page and its hosts by name, loads through this double, and the CONNECTs that wait are the ones the product's measurement of its exit sends.

THE ANSWER. The status is written by the proxy in its minimal form (``Proxy._status``: the status line, ``Content-Length``, ``Connection: close`` and a short body, then the close). The reason phrase of 525 is not in the entry of
the catalogue (it records the status and the delay, no status line), so ``_dualstack_proxies.STATUS_REASONS`` has no line for 525 and the proxy writes its default (``Error``); the status code is the datum. The 400 has its line.
Nothing of this module waits or reads a clock: the wait is the one of ``ConnectDecision.delay_ms``, carried out by the proxy in the thread of the connection and ended when the proxy closes.

STATE. The count of the IPv4 literals asked at port 443 (``_literals``) is what decides the two that are served; ``reset_state`` puts it back (the lab calls it at the birth of every browser run).

THE CELL (``cells``): the dual-name page loaded through the double on the HTTP road with an exit that has IPv4 only (the policy ``v4``: ``exit_families_seen_by_the_core`` of the entry is v4 in 3 of 3 sessions and v6 in none).
The outcome is judged against retail through THE SAME double. The cell ``http-525-late-context`` is the same cell with a second context of the same browser on the road of the cell (``Cell.contexts``: ``SECOND_CONTEXT``
loading the same page, as the cell of the HTTPS record has): ``_dualstack_deadlines`` reads, for it and for ``http-525-late`` and ``gateway-several-addresses``, how long the launch and the opening of the context took against
the deadline of the core for the measurement of the exit, with retail through the same double as the meter. Its retail leg is declared without the request like the one of the first cell: the retail run is the same run.

WHAT THE CELL SAID (measured, the same double on both cores). Core c569679: red, ``load.dual ours=error retail=ok`` (branch run 50527066501, cell http-525-late on Linux and on Windows). Core df4818cf: green on Linux and on
Windows, the outcome of retail (dispatch run 50525539956, e2e ``only=dualstack`` with ``core_ref`` df4818cf, cell http-525-late on each system: ``same``). The cell is the test that is red on the old core and green on the new one.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "http-525-after-about-ten-seconds"
CELL_ID = "http-525-late"
#: The cell that also opens a second context of the same browser on the road of the cell (``cells``): ``_dualstack_deadlines`` reads how long that opening took.
CONTEXT_CELL_ID = "http-525-late-context"

#: The ports of the class: classes/http-525-after-about-ten-seconds.json, request.ports ([80, 443]).
PORTS = (80, 443)
#: The port at which the two CONNECTs to an IPv4 literal that were served were made: classes/http-525-after-about-ten-seconds.json, response.same_session_others[].port (443, both).
LITERAL_OK_PORT = 443

#: Every wait below is a whole number of milliseconds: the median of the field of the entry that is cited (a one-value field is its own median), and a median that ends in .5 is rounded UP (the same rule in every module).

#: The status of the refusal: classes/http-525-after-about-ten-seconds.json, response.answers.status (525, in 10 of 10 answers).
REFUSE_STATUS = 525
#: The wait before the 525, in milliseconds: classes/http-525-after-about-ten-seconds.json, response.answers.after_ms.median (also double.parameters.after_ms.median; min 10331, max 10355).
REFUSE_AFTER_MS = 10341

#: The wait before the first CONNECT to an IPv4 literal at port 443 is served, in milliseconds: classes/http-525-after-about-ten-seconds.json, response.same_session_others[0].after_ms (one CONNECT, so its value is its median; ``late`` false).
FIRST_OK_AFTER_MS = 2181
#: The wait before the second, in milliseconds: classes/http-525-after-about-ten-seconds.json, response.same_session_others[1].after_ms (one CONNECT, so its value is its median; ``late`` true).
SECOND_OK_AFTER_MS = 8223

#: The status of a CONNECT of the IPv6 family: classes/http-525-after-about-ten-seconds.json, response.ipv6_family_in_all_sessions["400"] (24 of 24).
V6_STATUS = 400
#: The wait before the 400, in milliseconds: classes/http-525-after-about-ten-seconds.json, response.ipv6_family_in_all_sessions["400"].ms.median (3245.5; the wait is a whole number of milliseconds, so it is rounded up).
V6_AFTER_MS = 3246

_LOCK = threading.Lock()


class Http525(proxies.Proxy):
    """A proxy that answers the CONNECTs to port 80 and 443 as the real gateway does (see the module) and serves every other CONNECT as the plain proxy does."""

    def _name_families(self, name: str) -> Optional[frozenset]:
        """The families of the lab's DNS answer for ``name``, or None when the lookup fails (the plain path answers its own error)."""
        try:
            return frozenset(kind for kind, _address in self._resolve_name(name))
        except (OSError, ValueError):
            return None

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if port not in PORTS:
            return super().decide_connect(host, port, family, order)
        if family == 6:
            return proxies.reply_after(V6_STATUS, V6_AFTER_MS)
        if family == 4:
            if port != LITERAL_OK_PORT:
                return proxies.reply_after(REFUSE_STATUS, REFUSE_AFTER_MS)
            with _LOCK:      # the connections are served on their own threads: the count of the literals is taken once for each
                count = self.__dict__.get("_literals", 0) + 1
                self.__dict__["_literals"] = count
            if count == 1:
                return proxies.serve_after(FIRST_OK_AFTER_MS)
            if count == 2:
                return proxies.serve_after(SECOND_OK_AFTER_MS)
            return proxies.reply_after(REFUSE_STATUS, REFUSE_AFTER_MS)
        families = self._name_families(host)
        if families is not None and 4 in families and 6 not in families:
            return proxies.reply_after(REFUSE_STATUS, REFUSE_AFTER_MS)
        if families is not None and 6 in families and 4 not in families:
            return proxies.reply_after(V6_STATUS, V6_AFTER_MS)
        return super().decide_connect(host, port, family, order)

    def reset_state(self) -> None:
        """The count of the IPv4 literals asked at port 443 starts again: the proxy is the one a new instance is, whose first two literals are served (the lab calls this at the birth of every browser run)."""
        with _LOCK:
            self.__dict__.pop("_literals", None)


PROXY = Http525

#: The legs that, by the way the road is built, never send the request the rule acts on: ``{cell id: {leg: why}}``. The requests of the class are a CONNECT to an IPv4 literal, to an IPv4-only name or to the IPv6 family, at port 80
#: or 443; retail, which asks the page and the hosts of the browser by name, asks names that have both families and the double serves them at once (``Http525.decide_connect``, the last branch; ``stock.retail_connects_by_reply``
#: of the entry: 22 CONNECTs, all 200), while the product's measurement of its exit sends the IPv4 literals and the names of the echo services (``request.sent_by.product``).
_RETAIL_WITHOUT_THE_REQUEST = {"retail": "retail asks the page and the hosts of the browser by name, names that have both families, which the double serves at once (_proxy_class_http525.py:95-101, the names with both families fall to the plain decision; "
                        "classes/http-525-after-about-ten-seconds.json, stock.retail_connects_by_reply: 22 CONNECTs, all 200); the CONNECTs to IPv4 literals and IPv4-only names are the product's measurement of its exit "
                        "(request.sent_by.product)"}
LEGS_WITHOUT_THE_REQUEST = {CELL_ID: _RETAIL_WITHOUT_THE_REQUEST, CONTEXT_CELL_ID: _RETAIL_WITHOUT_THE_REQUEST}


def rule_fired(cell: "Cell", leg: str, records: List[dict]) -> Optional[str]:    # noqa: F821
    """``None`` when the rule of the class fired in this leg of the cell (``leg`` ``ours`` or ``retail``; ``records`` are the records of the double of the road of the cell in that leg, as ``Proxy._record`` wrote them):
    a CONNECT to port 80 or 443 was answered with the code and after the wait of the class (``scripted_reply``: ``REFUSE_STATUS`` after ``REFUSE_AFTER_MS``, or ``V6_STATUS`` after ``V6_AFTER_MS``), or was served after one of the
    two waits of the literals at 443 (``delay_ms`` ``FIRST_OK_AFTER_MS`` or ``SECOND_OK_AFTER_MS``), or the client went away during a wait (``client_gone``, at one of the ports of the class: the core's own timeout is shorter
    than the 525). Otherwise the text of what is missing. It says what the records of the leg hold, also on a leg of ``LEGS_WITHOUT_THE_REQUEST`` (the text is the expected answer there)."""
    answers = {(REFUSE_STATUS, REFUSE_AFTER_MS), (V6_STATUS, V6_AFTER_MS)}
    connects = [r for r in records if r.get("command") == "CONNECT" and r.get("port") in PORTS]
    for r in connects:
        if r.get("outcome") == proxies.SCRIPTED_REPLY and (r.get("code"), r.get("delay_ms")) in answers:
            return None
        if r.get("delay_ms") in (FIRST_OK_AFTER_MS, SECOND_OK_AFTER_MS) or r.get("outcome") == proxies.CLIENT_GONE:
            return None
    return ("the %s leg of the cell %s sent %d CONNECTs to port 80 or 443 of the double of %s and none waited: no scripted_reply %d after %d ms or %d after %d ms, no CONNECT served after %d or %d ms and none client_gone"
            % (leg, cell.id, len(connects), KLASS, REFUSE_STATUS, REFUSE_AFTER_MS, V6_STATUS, V6_AFTER_MS, FIRST_OK_AFTER_MS, SECOND_OK_AFTER_MS))


def cells() -> List["Cell"]:    # noqa: F821
    """The cells of the class: the dual-name page through the HTTP road of the class with an exit that has IPv4 only, the workload ``dual-only`` (the response kind of the entry is a late answer: the page the proxy does tunnel is
    what the cell reads) and the outcome judged against retail through the same double; and ``CONTEXT_CELL_ID``, the same cell with a second context of the same browser on the same road (``SECOND_CONTEXT``, the same
    destinations)."""
    import dataclasses

    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    road = m.road(proxies.HTTP, proxies.V4, klass=KLASS)
    cell = class_cell(CELL_ID, road, "dual-only")
    return [cell, dataclasses.replace(cell, id=CONTEXT_CELL_ID, contexts=(m.Context(m.SECOND_CONTEXT, road, tuple(m.reads_of(cell.workload))),))]
