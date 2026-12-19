"""The double of the class ``udp-carries-every-port``: a SOCKS5 gateway that accepts the UDP ASSOCIATE and relays every IPv4 datagram on any port, and whose exit has no IPv6.

The class (``classes/udp-carries-every-port.json`` of the catalogue): one entry (``p2-socks5-a``, an ISP exit, ``seen[]`` of 18/12) accepted the ASSOCIATE with ``REP=0 succeeded`` (``double.parameters.udp_associate_reply``) and every
IPv4 STUN and QUIC target answered, on ports 3478, 19302 and 443 (``request.ports``, ``seen[].what``: 48 of 48), and the address a STUN server saw was the TCP exit (``seen[].stun_mapped_equal_to_exit``: 36 of 36;
``double.parameters.mapped_address``); the IPv6 STUN target never answered (6 of 6 probes, the exit has no IPv6: ``double.parameters.ipv6_datagrams`` "not answered"). The core's verdict on it is ``coherent``
(``response.core_verdict``).

THE DOUBLE. The ASSOCIATE is the plain proxy's with the ``udp`` mode ``both`` (reply 0, a relay address); what the module states is the relay: ``udp_forwards`` takes a datagram to ANY port (``double.parameters.datagrams_relayed_to_ports``
"all (IPv4)", the lab's destination is its own STUN at the fixed ports of ``_dualstack_services.STUN_FIXED_PORTS``) and never one to an IPv6 literal (recorded ``dropped_class``); the exit policy of the road, ``v4``, drops a
name that has no IPv4 address as well (``dropped_family``). THE ADDRESS THE SERVER SEES. The relay sends from the exit socket of the proxy and the proxy dials the TCP exit from the same host, and the lab's STUN and echoes
report the address the request came from (or the declared exit of its family), so the mapped address and the TCP exit are one: no code of the double makes them so, and the test of the module reads both through the double. THE WAIT.
The catalogue has no delay for this class; the double never waits.

NO "SOMETIMES". Every datagram of the census was answered (48 of 48) and the core's rule gave ``coherent`` on each of the two runs, so the entry of ``_proxy_classes.CLASSES`` has no ``sometimes`` and the double keeps no state.

THE ROAD AND THE CELL (``cells``): SOCKS5 (``seen[].ingress``), the exit policy ``v4`` (the exit has no IPv6; ``ingress.by_entry.p2-socks5-a.ipv6_by_name`` 0 of 6), ``udp`` ``both``, and the dual-name page of the lab loaded through the
double. ``road_references`` gives such a road the home line of its families (an exit with IPv4 only) and no reference of the UDP of its own: the relay carries the families of the exit, as the home does. The outcome is judged against
retail through THE SAME double (``_proxy_classes.class_cell``). The launch of ours in this cell measures the UDP of its exit at the lab's STUN at EVERY port the class carries (``Cell.exit_stun_ports`` = ``PORTS``, set in ``cells()``; ``_dualstack_matrix.build_case`` writes ``udp_stun_servers`` as the lab's STUN over IPv4 at 3478, 19302 and 443 on Linux and on Windows, from any engine): the core sends each transmission of its Binding request to every server of the list (``_udp_exit.probe_udp_exit``, one association) and the engine asks every server at once (``StealthExitStun.cpp``, ``StealthExitStunBinding::Begin``), so the relay carries a datagram toward each port. The list has no IPv6 entry because the class has none: its IPv6 STUN target never answers (``seen[].what``, 6 of 6) and its exit has no IPv6, so nothing on the road could answer one and the double drops an IPv6 literal. ``rule_fired`` reads the log of the double of a leg and says which of the three ports the relay carried nothing toward; ``LEGS_WITHOUT_THE_REQUEST`` names the leg that sends no UDP at all.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "udp-carries-every-port"
CELL_ID = "udp-every-port-socks5"

#: The ports a datagram was answered at: classes/udp-carries-every-port.json, request.ports ([3478, 19302, 443]). The double relays every port; these are the ones the census names.
PORTS = (3478, 19302, 443)
#: The reply to the UDP ASSOCIATE: classes/udp-carries-every-port.json, double.parameters.udp_associate_reply ("REP=0 succeeded").
ACCEPTED_REPLY = 0


class UdpEveryPortProxy(proxies.Proxy):
    """A SOCKS5 proxy that relays a datagram to any port and to no IPv6 literal (the class); the ASSOCIATE, the CONNECT, the greeting and the exit are the plain proxy's. It overrides ``udp_forwards`` and nothing else."""

    def udp_forwards(self, host: str, port: int, family: Optional[int]) -> bool:
        """True for a datagram to any port of an IPv4 literal or of a name (classes/udp-carries-every-port.json, double.parameters.datagrams_relayed_to_ports: "all (IPv4)"); False for an IPv6 literal
        (double.parameters.ipv6_datagrams: "not answered")."""
        return family != 6


PROXY = UdpEveryPortProxy


#: The legs of the cell that send no datagram through the relay: retail. Its workload is ``dual-only``: no WebRTC (``_dualstack_matrix.WORKLOADS["dual-only"]["webrtc"]`` is None, and ``measure_webrtc`` of ``_dualstack_cells`` runs only when the case has one) and no visit
#: looking for HTTP/3 (``h3_visits`` 0, and ``quic_road`` is false for a reference with a road), and the measurement of the UDP of the exit is the core's: retail has none. The catalogue has not measured stock for datagrams (``request.sent_by.stock``), so this is
#: the workload's and the code's statement, and the test of the module reads each of those facts. Ours is not here: its launch sends the request.
_RETAIL_SENDS_NO_DATAGRAM = ("retail sends no datagram through the relay: the workload dual-only has no WebRTC (_dualstack_matrix.WORKLOADS['dual-only']['webrtc'] is None) and no visit looking for HTTP/3 (h3_visits 0, quic_road false for a reference with a road), "
                             "and the measurement of the UDP of the exit is the core's, which retail has not; the catalogue has not measured stock for datagrams (request.sent_by.stock)")
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {CELL_ID: {"retail": _RETAIL_SENDS_NO_DATAGRAM}}


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """Whether the rule of the class, a relay that carries a datagram to every port of ``PORTS``, fired on ``leg`` (``ours`` or ``retail``) of ``cell``: ``records`` are the records of the log of the double of that leg on the road of the cell.

    None when the relay carried a datagram toward each of the three ports (a record of ``command`` ``UDP``, ``direction`` ``out`` and ``outcome`` ``forwarded``, written by ``_dualstack_proxies.Proxy._udp_out``), otherwise the text that
    names the ports it carried nothing toward. A datagram the class dropped (an IPv6 literal) or one that was only delivered back is not a datagram carried toward a port. It says what the records of the leg hold, also on a leg of ``LEGS_WITHOUT_THE_REQUEST`` (there the text is the expected answer: the verification of the matrix reads None as a false declaration)."""
    if cell.id != CELL_ID:
        raise ValueError("rule_fired is the rule of the cell %s, not of %s" % (CELL_ID, cell.id))
    if leg not in ("ours", "retail"):
        raise ValueError("the leg is ours or retail, not %r" % (leg,))
    carried = {record.get("port") for record in records if record.get("command") == "UDP" and record.get("direction") == "out" and record.get("outcome") == proxies.FORWARDED}
    missing = [port for port in PORTS if port not in carried]
    if not missing:
        return None
    return "the relay of the class carried no datagram of %s toward port%s %s (it carried %s)" % (
        leg, "s" if len(missing) > 1 else "", ", ".join(str(port) for port in missing), ", ".join(str(port) for port in sorted(p for p in carried if p is not None)) or "none")


def cells() -> List["Cell"]:    # noqa: F821
    """The cell of the class: the dual-name page loaded through the SOCKS5 road with the exit policy ``v4`` and ``udp`` ``both``, the workload ``dual-only`` and the outcome judged against retail through the same double; ours measures the UDP of its exit at
    the lab's STUN at the ports of the class (``exit_stun_ports``)."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [dataclasses.replace(class_cell(CELL_ID, m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_BOTH, klass=KLASS), "dual-only"), exit_stun_ports=PORTS)]
