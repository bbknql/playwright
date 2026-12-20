"""The echoes of the lab, for a launch of ours behind a proxy double of the lab: where the core asks where it leaves from, through the double.

A launch behind a proxy asks, before its first page, where it leaves from (``invisible_core._geo``: the echoes by name and by literal, ``_dualstack_services.echo_hosts``), and the
double must carry that question to an echo, never to the internet and never past it with an answer written in the test. ``_echoes`` starts the service the dual-stack lab runs for it
(``EchoServer``) on loopback, HTTPS under an authority of its own; ``Echoes.served_by`` routes the CONNECTs of a double to port 443 of every echo name and literal at it; the authority
(``Echoes.bundle``) is what the core is given to trust them, for the length of the session (``REQUESTS_CA_BUNDLE``, ``_dualstack_cells.CA_BUNDLE_VARIABLE``).

Three cells use it: the fake web behind a proxy double (``test_the_fake_web_behind_a_proxy_double_ends_as_stock_behind_the_same_double_e2e.py``), the one of the CONNECTs to a proxy that
asks for credentials (``test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e.py``, through ``_proxy_lab.ours_tab``) and the one of the DoH questions of a visit behind a proxy
(``test_the_doh_questions_of_a_visit_behind_a_proxy_are_the_ones_retail_asks_direct_per_host_and_type_e2e.py``, through ``_proxy_lab.ours_tab``). The code is the one the fake web cell had, moved
here and nothing else changed.
"""
from __future__ import annotations

import contextlib
import pathlib
import secrets
from typing import TYPE_CHECKING, Any, Dict, FrozenSet, Iterator, List

import _dualstack_services as services
import _lab_egress

if TYPE_CHECKING:
    from _proxy_lab import Lab, LabProxy


class Echoes:
    """The echoes of the lab as a launch of ours meets them: ``hosts`` (the echo names the core asks where it leaves from), ``literals`` (the echo addresses it asks), ``port`` (where they listen, on loopback), ``bundle`` (the authority the
    core is given to trust them), ``records`` (one dict for each question an echo answered) and ``failures`` (a connection an echo could not serve: a client that refused its certificate)."""

    def __init__(self, hosts: FrozenSet[str], literals: FrozenSet[str], bundle: pathlib.Path) -> None:
        self.hosts, self.literals, self.bundle = hosts, literals, bundle
        self.port = 0
        self.records: List[Dict[str, Any]] = []
        self.failures: List[str] = []

    def served_by(self, proxy: "LabProxy") -> None:
        """The double ends a CONNECT to port 443 of every echo name and every echo literal at the echoes."""
        proxy.serve_hosts(sorted(self.hosts) + sorted(self.literals), ("127.0.0.1", self.port), services.HTTPS_PORT)


@contextlib.contextmanager
def _echoes(lab: "Lab") -> Iterator[Echoes]:
    """The service the dual-stack lab runs for the question of the exit (``EchoServer``), on loopback: HTTPS for every echo name and every echo literal the installed core asks (``echo_hosts``), under an authority of the lab and ONE certificate
    that holds the names and the addresses, and the answer is the public address every direct launch of the tests declares (``_lab_egress.LAB_EGRESS_IP``), which the lab's GeoIP database maps to New York and en-US."""
    hosts, literals = services.echo_hosts()
    addresses = sorted({address for _family, address in literals})
    authority = services.LabAuthority(lab.directory / ("lab-echoes-" + secrets.token_hex(4)))
    certificate, key = authority.issue("echoes", sorted(hosts), addresses)
    found = Echoes(frozenset(hosts), frozenset(addresses), authority.bundle)
    server = services.EchoServer(services.open_sockets(("127.0.0.1",), ("tcp",), 0), certificate, key, found.records.append,
                                 lambda service, failure: found.failures.append("%s: %s: %s" % (service, type(failure).__name__, failure)), services.parse_declared_exits(_lab_egress.LAB_EGRESS_IP))
    found.port = server.port
    server.start()
    try:
        yield found
    finally:
        server.stop()
