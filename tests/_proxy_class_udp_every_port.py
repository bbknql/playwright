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
retail through THE SAME double (``_proxy_classes.class_cell``). The launch of ours in this cell measures the UDP of its exit at the lab's STUN of the system's port (``_dualstack_matrix.build_case``: the same in every cell), so the
cell proves that the page loads and the exit is measured through a relay that carries UDP; the fixed ports are proved by the test of the module, which sends a datagram to each through the double.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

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


def cells() -> List["Cell"]:    # noqa: F821
    """The cell of the class: the dual-name page loaded through the SOCKS5 road with the exit policy ``v4`` and ``udp`` ``both``, the workload ``dual-only`` and the outcome judged against retail through the same double."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell(CELL_ID, m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_BOTH, klass=KLASS), "dual-only")]
