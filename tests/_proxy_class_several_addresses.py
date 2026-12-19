"""The double of the class ``gateway-name-has-several-addresses``: a SOCKS5 gateway whose host name has ten IPv4 addresses, all reaching the one proxy, whose exit has no IPv6 and which never answers a CONNECT to IPv6.

The class (``classes/gateway-name-has-several-addresses.json`` of the study repository, ``description``): the host name of the gateway has several addresses, and a client that asks every address in turn after a failed request
sends the gateway the same request once per address. What the lab makes of it:

* THE NAME. ``_dualstack_services.GATEWAY_HOST`` has ``ADDRESSES`` A records and no AAAA in the lab's zone (``gateway_zone``) and in the resolver of the browser's machine (the trap: a browser given its proxy by name asks it of the
  home's resolver); the proxy listens at every one of them, at the one port (``ProxyConfig.also_listen``, ``lab.GATEWAY_ADDRESSES``: Linux holds them in the namespace of the proxies, Windows on its adapter).
  Both ours (the core, which looks the name up once per measurement and tries the next address when the connection to one fails, and our browser) and retail Firefox are given the proxy BY NAME (``Road.by_name``).
* THE HOLD. The CONNECT towards the family the exit does not have (IPv6: the exit policy of the road is ``v4``) is held: no answer at all (``hold_until_closed``), for an IPv6 literal and for a name that has no A record in
  the lab's DNS (the IPv6 echo name of the core's exit measurement is one). A CONNECT towards IPv4 is served at once. The old core (b2d31a1) sent the held CONNECT again at each of the addresses, once per address up to ten
  times; the core of today sends it once. The road takes names only (below), so the lab's proxy refuses an IPv6 LITERAL (reply 2) before the class is asked: the literal branch of ``decide_connect`` is for a road that takes
  addresses.
* THE CELL judges the outcome against retail through the same double (``_proxy_classes.class_cell``): the page loads where retail loads it. How many times the gateway was sent the same CONNECT is in its record (every
  held CONNECT is a record ``held`` with its ``order``); the cell does not judge it, and no number of seconds.

The road, from the catalogue (the entry that has the largest number of addresses on a SOCKS5 ingress is ``p5-socks5-a``, and it is also a seen entry of the two classes below):

* ``socks5``, ``seen[].ingress`` of ``p5-socks5-a`` in this class;
* ``names_only``: ``p5-socks5-a`` is a seen entry of ``refuses-connect-to-address-accepts-name`` (``seen[].what``: "CONNECT to an address refused, same hosts by name accepted");
* exit without IPv6 (policy ``v4``): ``p5-socks5-a`` is a seen entry of ``exit-without-ipv6-family`` ("IPv6-only name fails (6 of 6)", and 320 of 320 attempts of the IPv6-only name failed in the runs of the core b2d31a1 whose exit had no IPv6);
* no UDP (``udp`` ``none``): ``p5-socks5-a`` is a seen entry of ``refuses-udp-associate`` ("UDP ASSOCIATE refused", 2 of 2), the way the road of ``_dualstack_matrix.NAMES_ONLY_SOCKS5_ROAD`` already is.

Imports only ``_dualstack_proxies`` at the top (the contract of ``_proxy_classes``): the matrix is imported inside ``cells()``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

if TYPE_CHECKING:
    from _dualstack_matrix import Cell

#: The id of the class this module is the double of.
KLASS = "gateway-name-has-several-addresses"
#: How many addresses the name of the gateway has: the largest number any SOCKS5 entry has, 10 (``ingress.name_addresses.p5-socks5-a`` of ``classes/gateway-name-has-several-addresses.json``, for both cores measured,
#: b2d31a1 and b5cb55d; the same number is ``double.parameters.addresses_by_entry.p5-socks5-a``). ``_dualstack_lab.GATEWAY_ADDRESSES`` holds this many (``test_a_gateway_with_several_addresses``).
ADDRESSES = 10
#: The cell of the class: the dual-stack name behind the gateway, the workload of ``dual-only`` (the class has no other workload in the catalogue: its response kind is ``accepts``).
CELL_ID = "gateway-several-addresses"
WORKLOAD = "dual-only"


class _GatewayWithSeveralAddresses(proxies.Proxy):
    """A proxy that holds every CONNECT towards a family its exit does not have and serves the others at once. Overrides ``decide_connect`` and nothing else."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        """``hold_until_closed()`` for a CONNECT to an address of a family the exit policy does not allow (an IPv6 literal on a ``v4`` exit) and for a name none of whose addresses, in the lab's DNS, is of a family the
        policy allows (no A record: an IPv6-only name or a name the zone does not have); ``SERVE_NOW`` for every other. A name whose lookup fails is served: the plain path answers its own error."""
        allowed = proxies.preference(self.config.policy)
        if family is not None:
            return proxies.SERVE_NOW if family in allowed else proxies.hold_until_closed()
        try:
            found = list(self._resolve_name(host))
        except (OSError, ValueError):
            return proxies.SERVE_NOW
        return proxies.SERVE_NOW if any(kind in allowed for kind, _address in found) else proxies.hold_until_closed()


PROXY = _GatewayWithSeveralAddresses


def road():
    """The road of the class: SOCKS5 with an exit that has IPv4 only, no UDP, taking names only, and given to the browser by the name of the gateway (``Road.by_name``). Call it inside ``cells()`` or a test."""
    import _dualstack_matrix as m
    return m.road(proxies.SOCKS5, proxies.V4, proxies.UDP_NONE, names_only=True, by_name=True, klass=KLASS)


def cells() -> List["Cell"]:
    import _proxy_classes
    return [_proxy_classes.class_cell(CELL_ID, road(), WORKLOAD)]
