"""The double of the class ``udp-only-to-port-443``: a SOCKS5 gateway that accepts the UDP ASSOCIATE and relays datagrams only to destination port 443, and drops every other port.

The class (``classes/udp-only-to-port-443.json`` of the catalogue, commit f293b9f): two entries (``p1-socks5-b`` of P1 and ``p3-socks5-a`` of P3, residential, ``seen[].ingress`` socks5) accepted the ASSOCIATE with ``REP=0 succeeded``
(``double.parameters.udp_associate_reply``) and answered the datagrams sent to port 443 (30 of 36, ``response.answered_by_port``: 12 of 18 probes on one entry and 18 of 18 on the other, ``seen[0].what`` and ``seen[1].what``) and none
sent to port 3478 or 19302 (0 of 36 on the census, ``seen[].non_443``; 0 of 72 in ``response.answered_by_port``), whatever the STUN operator (``description``). The catalogue says the relay carries ``datagrams_relayed_to_ports``
[443] and drops ``datagrams_dropped_to_ports`` "every other port" (``double.parameters``).

THE DOUBLE. The ASSOCIATE is the plain proxy's with the ``udp`` mode ``both`` (reply 0, a relay address); what the module states is the relay: ``udp_forwards`` takes a datagram to port 443 and drops one to any other port (recorded
``dropped_class``), whatever the family or the name. It overrides that and nothing else. The exit, the greeting and every CONNECT are the plain proxy's: the exit is fixed (the plain proxy has one), though the two entries change exit at
every connection (``ingress.by_entry.<entry>.exit_across_6_requests`` "6 exits in 6 requests"): that is the class ``exit-changes-every-connection-without-session``, not this one, and the catalogue gives this class no exit of its own.
NO "SOMETIMES". The catalogue has no answer outside 443 (0 of 36 on the census, ``seen[].non_443``) and the double keeps no state. THE WAIT. The catalogue has no delay for the datagrams; the double never waits (the 11 s of the core's
measurement in ``seen[2..5]`` is the core's wait for an answer that never comes, not a delay of the relay).

THE EXIT POLICY, ``v6first``. The two entries are in ``classes/dual-stack-name-resolves-to-ipv6.json`` (``seen[]``: ``p1-socks5-b`` and ``p3-socks5-a``, "a name with both A and AAAA records arrives in ipv6 in every probe"; ``double.parameters.
dual_stack_name_resolves_to`` "ipv6", ``connect_reply`` "accepted") and in neither of ``dual-stack-name-resolves-to-ipv4.json``: the two entries do not diverge. Both accept the IPv6-only name (``classes/udp-only-to-port-443.json``
``ingress.by_entry.<entry>.ipv6_by_name`` "6 of 6 IPv6-only-name probes accepted") and the IPv4-only name (``ipv4_by_name`` 6 of 6), so the exit has both families and the name goes to IPv6 first: the policy of the plain proxy that
does it is ``v6first`` (``_dualstack_proxies``, ``order``). THE FORM OF THE TARGET: both entries accept a CONNECT to an IPv4 address and to a name (``classes/accepts-connect-by-address-and-name.json`` ``seen[]``, ``p1-socks5-b`` and
``p3-socks5-a``) and none is in ``refuses-connect-to-address-accepts-name.json`` (P5 only), so the road is not ``names_only``. The two entries have several addresses behind the name of the gateway (``classes/gateway-name-has-several-addresses.json``
``seen[]``): that is a class of its own and the road here is not ``by_name``.

THE PORT OF THE LAB'S SITE. The lab serves its ``site`` at a port the system picks (``_dualstack_services.default_plan``, ``site_port=0``), which stands for the 443 of the page (``_proxy_class_http454`` is the module that maps it). The
double does NOT map it: a SOCKS5 proxy gets no list of ports (``ProxyConfig.connect_ports`` is an option of an http or https proxy, ``_dualstack_proxies.py:290-292``, and ``_dualstack_matrix.proxy_configs`` writes it only for a road with
``ssl_ports_only``, ``_dualstack_matrix.py:1245-1248``), so the class has no way to learn it. It does not need it: the cell's workload ``hint`` visits ``h3hint`` at ``hint_port``, which is the REAL 443 (``_dualstack_services.default_plan``,
``hint_port=HTTPS_PORT``, line 327), so the QUIC datagrams of the page go to a port the double relays as it is. The real 443 is carried too, where the lab's STUN answers (``_dualstack_services.STUN_FIXED_PORTS``).

THE ROAD AND THE CELLS (``cells``): both are on the same road, SOCKS5 (``seen[].ingress``), the exit policy ``v6first``, ``udp`` ``both``, and the outcome is judged against retail through THE SAME double (``_proxy_classes.class_cell``).

Both cells launch ours with the STUN list of the core in production, carried to the lab (``Cell.exit_stun_core``): for each entry of ``invisible_core._udp_exit.DEFAULT_STUN_SERVERS`` (read from the core installed when the case is built, never copied)
the lab's STUN of the same family at the same port, in the order of the list (``_dualstack_matrix.build_case``, ``core_stun_on_the_lab``). The cell measures the product, not the list of the census. With the list of the core today (every entry at port 3478) the relay drops
every datagram of the measurement, so the verdict expected of the core is ``unmeasured``: a prediction, not a fact, and the list of the core can change. The true verdict, and what it was measured with, is recorded for each cell: ``exit_udp`` of the record of ours (``_dualstack_cells.exit_udp_record``: the verdict, the probe, the
exit, the road the engine is told and the servers) and ``exit.udp`` of the entry of the cell in the report (reported, never judged).

* ``udp-443-socks5``: the workload ``hint`` loaded through the double: ``WORKLOADS["hint"]`` has ``h3_visits`` 3 and no WebRTC (``webrtc`` None), so the cell reads that HTTP/3 passes through the relay (``road_references`` gives a SOCKS5
  road with ``udp`` ``both`` the home line of its families, ``cli46``, a network that carries UDP, so ``quic_road`` of the cell is true and the visits are repeated until the log of the sites records a request over QUIC). The core measures the UDP of its exit with
  the list above, at 3478 only; the relay drops those datagrams, so the verdict expected of the core is ``unmeasured`` and the ``udp`` of its road ``none`` (``_exit.py`` ``udp_road`` and ``to_road``); what it really was is in ``exit_udp`` of the record, reported and never judged. The one datagram of ours toward 443 is the QUIC of the
  page, and HTTP/3 against the home line is the reading the cell judges. ``rule_fired`` does NOT ask for that datagram in the log: with the list of the core it is the judged reading, so asking it in ``rule_fired`` would make a product red (no HTTP/3 where the home line has it) a "lab error" of the rule, and would hide it.  That the double carries 443 and drops the others is proved by the unit test of ``udp_forwards``.
* ``udp-443-socks5-webrtc``: the workload ``permission`` (``WORKLOADS["permission"]``, ``_dualstack_matrix.py:398``: the destination ``dual``, WebRTC with the lab's STUN at ``ports.stun``, no HTTP/3 visit). The page asks
  nothing of the relay: the UDP of the lab's STUN is the core's own measurement, and it goes to 3478 (the list of the core, as in the other cell); the relay drops it. The verdict expected of the core, with the list of today, is then ``unmeasured`` (no answer, ``_exit.udp_verdict_of``; the true one is in ``exit_udp`` of the record),
  the ``udp`` of its road is ``none`` (``_exit.py:191-194`` ``udp_road``, ``_exit.py:251`` ``to_road``) and the engine
  sends the WebRTC of the page no UDP (``_udp_exit.py:19-21`` and ``webrtc_udp_leaves_by_the_exit``). WHAT THE CELL READS OF THAT, and where: the verdict reaches the page as the candidates, the columns ``webrtc.reflexive`` and
  ``webrtc.relation.srflx`` (``UDP_WEBRTC_COLUMNS``, ``_dualstack_matrix.py:82``), which are of the UDP slot (``slot_of``, ``_dualstack_matrix.py:1272``) and are read by ``compare`` against ``Cell.udp_reference``
  (``_dualstack_matrix.py:307``: ``ref_udp`` or, as here, ``ref_family``), the home line ``cli46`` that ``class_cell`` takes from ``road_references`` (``_dualstack_matrix.py:437-438``). No check is needed to read them: the loop of
  the columns of ``judge_cell`` compares every column of the record once the outcome is green. The check ``declaration`` is not the verdict: it reads ``v6`` of ``STEALTHFOX_WEBRTC_NETWORK`` (``check_declaration``,
  ``_dualstack_matrix.py:1581``), which follows the families of the exit and "does not depend on the UDP verdict" (``invisible_core/_webrtc_network.py:22``), so the cell carries ``exit-asked`` only, as the other cell.
  The rule: ``rule_fired`` is None for this cell when the log holds a datagram dropped by the class toward a port other than 443 (the core's request, or the WebRTC of the page).

The outcome is judged against retail through THE SAME double. ``LEGS_WITHOUT_THE_REQUEST`` names the leg that sends no ASSOCIATE (retail), in both cells.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "udp-only-to-port-443"
CELL_ID = "udp-443-socks5"
#: The workload of the cell: HTTP/3 visits (``h3_visits`` > 0) and no WebRTC (``webrtc`` None), ``_dualstack_matrix.WORKLOADS["hint"]``.
WORKLOAD = "hint"
#: The cell that reads the UDP verdict of the core and the WebRTC candidates on the same road, and the workload it loads: ``_dualstack_matrix.WORKLOADS["permission"]`` (destination ``dual``, WebRTC with the lab's STUN at the port the
#: system gave it, no HTTP/3 visit). Both cells launch ours with the STUN list of the core (``exit_stun_core``, see THE ROAD AND THE CELLS in the docstring of the module).
WEBRTC_CELL_ID = "udp-443-socks5-webrtc"
WEBRTC_WORKLOAD = "permission"

#: The only port the relay carries: classes/udp-only-to-port-443.json, double.parameters.datagrams_relayed_to_ports ([443]).
RELAYED_PORT = 443
#: The ports the relay drops, named by the census: classes/udp-only-to-port-443.json, response.answered_by_port (3478 and 19302, 0 of 60 and 0 of 12), ``double.parameters.datagrams_dropped_to_ports`` ("every other port").
DROPPED_PORTS = (3478, 19302)
#: The reply to the UDP ASSOCIATE: classes/udp-only-to-port-443.json, double.parameters.udp_associate_reply ("REP=0 succeeded").
ACCEPTED_REPLY = 0


class UdpOnlyTo443Proxy(proxies.Proxy):
    """A SOCKS5 proxy that relays a datagram to port 443 and drops one to any other port (the class); the ASSOCIATE, the CONNECT, the greeting and the exit are the plain proxy's. It overrides ``udp_forwards`` and nothing else."""

    def udp_forwards(self, host: str, port: int, family: Optional[int]) -> bool:
        """True for a datagram to port 443, of any family and of a name (classes/udp-only-to-port-443.json, double.parameters.datagrams_relayed_to_ports: [443]); False for every other port
        (double.parameters.datagrams_dropped_to_ports: "every other port")."""
        return port == RELAYED_PORT


PROXY = UdpOnlyTo443Proxy


#: The leg of the cell that sends no ASSOCIATE through the relay: retail. ``classes/udp-only-to-port-443.json``, ``stock.sends_this_request`` false and ``stock.udp_associate_in_the_relay_log`` 0 (``p1-socks5-b``) and 0 (``p3-socks5-a``): retail
#: sent no ASSOCIATE in its page load behind either entry; and the retail run of the cell goes through the double (``ref_outcome`` has a road), so ``quic_road`` of it is false and its workload makes no extra visit looking for HTTP/3
#: (``_dualstack_matrix.extra_visits``). The request is the core's own, its UDP measurement (``request.sent_by.product``). Ours is not here: its launch sends the request.
_RETAIL_SENDS_NO_ASSOCIATE = ("retail sends no UDP ASSOCIATE through the relay: classes/udp-only-to-port-443.json stock.sends_this_request is false and stock.udp_associate_in_the_relay_log is 0 (p1-socks5-b) and 0 (p3-socks5-a), "
                              "and its run goes through the double (ref_outcome has a road), so quic_road is false and the workload hint makes no visit looking for HTTP/3 (_dualstack_matrix.extra_visits); "
                              "the ASSOCIATE and the datagrams are the core's UDP measurement (request.sent_by.product)")
#: The same leg of the WebRTC cell. Its workload has WebRTC and no HTTP/3 visit; retail's page sends no ASSOCIATE through a SOCKS5 proxy for it either: the SOCKS client of Firefox 159 writes the command CONNECT only (netwerk/socket/nsSOCKSIOLayer.cpp:829 for
#: SOCKS5, :644 for SOCKS4; the one UDP-capable use of the proxy settings in the WebRTC code, ``WebrtcTCPSocket::OpenWithoutHttpProxy``, opens a TCP transport), so the ICE of retail reaches the lab's STUN directly, and its run goes through the double
#: (``ref_outcome`` has a road) so ``quic_road`` is false and the workload makes no visit looking for HTTP/3; the ASSOCIATE and the datagram are the core's UDP measurement (``request.sent_by.product``).
_RETAIL_SENDS_NO_ASSOCIATE_WEBRTC = ("retail sends no UDP ASSOCIATE through the relay in the WebRTC cell: the SOCKS client of Firefox 159 writes the command CONNECT only (netwerk/socket/nsSOCKSIOLayer.cpp:829 and :644) and the WebRTC code "
                                     "opens a TCP transport through the proxy settings (WebrtcTCPSocket::OpenWithoutHttpProxy), so its ICE sends its datagrams directly; its run goes through the double (ref_outcome has a road), so quic_road is false and "
                                     "the workload permission makes no visit looking for HTTP/3 (_dualstack_matrix.extra_visits); the ASSOCIATE and the datagram are the core's UDP measurement (request.sent_by.product)")
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {CELL_ID: {"retail": _RETAIL_SENDS_NO_ASSOCIATE}, WEBRTC_CELL_ID: {"retail": _RETAIL_SENDS_NO_ASSOCIATE_WEBRTC}}


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """Whether the rule of the class, a relay that carries port 443 and drops the others, fired on ``leg`` (``ours`` or ``retail``) of ``cell``: ``records`` are the records of the log of the double of that leg on the road of the cell.

    Both cells: None when the log holds a datagram dropped by the class toward a port other than 443 (the core's request of the UDP measurement, or the WebRTC of the page), otherwise the text that says there is none. The cell ``udp-443-socks5``
    does not ask for a datagram carried toward 443 (see the docstring of the module: the one datagram of ours toward 443 is the QUIC of the page, a reading the cell judges; the double carrying 443 is the unit test of ``udp_forwards``). It says what the records of the leg hold, also on a leg of ``LEGS_WITHOUT_THE_REQUEST`` (there the text is the
    expected answer: the verification of the matrix reads None as a false declaration)."""
    if cell.id not in (CELL_ID, WEBRTC_CELL_ID):
        raise ValueError("rule_fired is the rule of the cells %s and %s, not of %s" % (CELL_ID, WEBRTC_CELL_ID, cell.id))
    if leg not in ("ours", "retail"):
        raise ValueError("the leg is ours or retail, not %r" % (leg,))
    out = [record for record in records if record.get("command") == "UDP" and record.get("direction") == "out"]
    carried = sorted({record.get("port") for record in out if record.get("outcome") == proxies.FORWARDED and record.get("port") is not None})
    dropped = sorted({record.get("port") for record in out if record.get("outcome") == proxies.DROPPED_CLASS and record.get("port") is not None})
    missing = []
    if not any(port != RELAYED_PORT for port in dropped):
        missing.append("no datagram dropped toward a port other than %d" % RELAYED_PORT)
    if not missing:
        return None
    return "the relay of the class held, in the %s leg, %s (it carried toward %s, it dropped toward %s)" % (
        leg, " and ".join(missing), ", ".join(str(port) for port in carried) or "none", ", ".join(str(port) for port in dropped) or "none")


def cells() -> List["Cell"]:    # noqa: F821
    """The cells of the class, both through the SOCKS5 road with the exit policy ``v6first`` and ``udp`` ``both``, the outcome judged against retail through the same double. ``udp-443-socks5``: the workload ``hint`` (HTTP/3 visits, no WebRTC);
    both launch ours with the STUN list of the core in production carried to the lab (``exit_stun_core``)."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    road = m.road(proxies.SOCKS5, proxies.V6FIRST, proxies.UDP_BOTH, klass=KLASS)
    return [dataclasses.replace(class_cell(cell_id, road, workload), exit_stun_core=True) for cell_id, workload in ((CELL_ID, WORKLOAD), (WEBRTC_CELL_ID, WEBRTC_WORKLOAD))]
