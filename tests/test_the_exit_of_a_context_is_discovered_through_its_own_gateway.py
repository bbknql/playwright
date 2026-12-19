"""The core measures the exit of a context's proxy by asking the PROXY, by ADDRESS, and nothing else leaves.

When a context is given a SOCKS5 proxy, the core measures what it needs before it sends ``Browser.setContextProxy``
(``invisible_core._udp_exit.context_exit``, which is ``measure_exit`` on the road of that proxy): the exit through that proxy, with the services of the core
(``_geo._LITERAL_ECHOES`` by address, one list per address family, and ``_geo._NAME_ECHOES`` by name, each with its twin on port 80), and the UDP exit
beside it. The destination is an address (ATYP 1 or 4) or a name (ATYP 3, which the proxy resolves), so the host's own resolver is never asked, through
the gateway of THAT context and no other. The DoH e2e declare this measurement away (their subject is the roads of the BROWSER, and the asserts on
the CONNECTs of a gateway would otherwise see the core's addresses), so this test keeps what the declaration hides: the measurement goes through the
gateway of the context, by address, only to the services of the core, each family's echoes once, and a gateway that refuses them never
makes the measurement say ``coherent``.

The connection of a SOCKS probe has a backup beside it, as Firefox's has: one that has not finished 250 ms after it began (the TCP connection and the
negotiation) gets a second connection to the same proxy, and the first of the two to succeed is the one used (``_geo.py:672`` ``_SOCKS_BACKUP_AFTER``
and ``_geo.py:740`` ``_connect_with_backup`` of the core; ``netwerk/protocol/http/DnsAndConnectSocket.cpp:313-327``). The backup is the design, and on a
loaded runner it starts for the echo that was slow, so a count of CONNECTs that wants "each echo once" cannot be left to the speed of the machine: the cases
that count each echo once put the time of the backup out of reach of loopback (the core reads it at the call), and the case of the backup holds the
reply to the first CONNECT to an echo until the second one arrives, and then counts exactly two.
"""
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

import pytest

from _doh_servers import DohGateway
from _servers import LocalServer
from invisible_core import _geo, _udp_exit

pytestmark = pytest.mark.unit


def _asked(question):
    """``(host, 443)`` of each echo of ``question`` (``v4``, ``v6``) the core asks by literal, in the core's order (https, so port 443)."""
    return [(urlsplit(url).hostname, 443) for url in _geo._LITERAL_ECHOES[question]]


def _services():
    """``(host, port)`` of every destination the core asks a proxy for the exit (``_geo._probe_the_road``): each echo by address (``_LITERAL_ECHOES``) and each
    echo by name (``_NAME_ECHOES``, a destination of type 3 that the proxy resolves), on port 443 and its twin on port 80, read from the core."""
    urls = [url for table in (_geo._LITERAL_ECHOES, _geo._NAME_ECHOES) for group in table.values() for url in group]
    return {(urlsplit(url).hostname, port) for url in urls for port in (443, 80)}


ECHO4, ECHO6 = _asked("v4"), _asked("v6")
SERVICES = _services()


@pytest.fixture
def no_backup_connection(monkeypatch):
    """The backup connection of a probe never starts: its time is a minute, which the connect to a gateway on loopback never reaches (and which is more than the time
    a question has, so ``_connect_with_backup`` does not even arm it). The core reads ``_SOCKS_BACKUP_AFTER`` at each call (``_geo.py:748``), so this is the one
    place the test needs to touch."""
    monkeypatch.setattr(_geo, "_SOCKS_BACKUP_AFTER", 60.0)


def test_the_exit_of_a_context_is_asked_to_its_own_gateway_by_address(gateway, no_backup_connection):
    mine = gateway("gw-mine")
    other = gateway("gw-other")
    command = _udp_exit.context_proxy_command(mine.proxy, _udp_exit.context_exit(mine.proxy))
    assert command is not None
    # The probes of a road are made side by side, a thread for each (``_geo._probe_the_road``): the order the connections arrive in is the scheduler's, and
    # the core's order is the one its answers are preferred in (``judge_probes``), so each echo is asked once, whichever came first.
    assert sorted(c for c in mine.connects if c in ECHO4) == sorted(ECHO4), "the IPv4 echoes go through the gateway of the context, by address, each once"
    assert sorted(c for c in mine.connects if c in ECHO6) == sorted(ECHO6), "and the IPv6 echoes, each once"
    assert set(mine.connects) <= SERVICES, "only the services of the core are asked through it: %s" % (mine.connects,)
    assert other.connects == [], "the gateway of another context never sees it: %s" % (other.connects,)


def test_a_gateway_that_refuses_the_services_never_gives_a_coherent_udp(gateway, no_backup_connection):
    gw = gateway("gw-refusing")
    command = _udp_exit.context_proxy_command(gw.proxy, _udp_exit.context_exit(gw.proxy))
    assert command["type"] == "socks"
    assert sorted(c for c in gw.refused if c in ECHO4) == sorted(ECHO4), "the gateway refused the services: %s" % (gw.refused,)
    assert command["road"]["exit"]["udp"] != "whole", "a measurement that could not run is never whole (coherent): %s" % (command,)


class SlowFirstConnect(DohGateway):
    """A gateway that holds the reply to the FIRST CONNECT to ``slow`` until a SECOND CONNECT to ``slow`` has been read: a connection that is slow (the negotiation
    does not finish), as the backup of the core is for. The event is the arrival of that second CONNECT, never a time. ``arrivals`` counts the CONNECTs to ``slow``
    as they are read (``connects`` only has the ones that were let through), and closing the gateway lets a held reply go, so that a core with no backup beside a
    slow connection ends with its own limit and one arrival, and fails on the count."""

    def __init__(self, name, doh, slow, **gateway):
        self.slow = slow
        self.arrivals = 0
        self.backup_arrived = threading.Event()
        self._arrivals_lock = threading.Lock()
        super().__init__(name, doh, **gateway)

    def _connect(self, c, host, port):
        if (host, port) == self.slow:
            with self._arrivals_lock:
                self.arrivals += 1
                first = self.arrivals == 1
            if first:
                self.backup_arrived.wait()
            else:
                self.backup_arrived.set()
        super()._connect(c, host, port)

    def close(self):
        self.backup_arrived.set()
        super().close()


class _Trace(BaseHTTPRequestHandler):
    """The echo of the core by address (``ip=`` line of ``/cdn-cgi/trace``), counting the requests it is asked."""

    timeout = 5

    def do_GET(self):
        self.server.questions += 1
        body = ("fl=0\nip=%s\n" % self.server.exit_ip).encode("ascii")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args, **kwargs):
        pass


def test_a_slow_connection_has_its_backup_beside_it_and_exactly_one_answer_is_used(doh, monkeypatch):
    """The echo of the road is asked through a gateway whose first connection to it never finishes its negotiation until the backup arrives: the core makes exactly two
    CONNECTs to that echo (the primary and its backup, ``_geo.py:740``; never a third, ``DnsAndConnectSocket.cpp:272-291``), the echo is asked once (one of the two
    connections is used, the other is closed), and the exit measured is the one the echo says."""
    from _socks_servers import EXIT

    echo = LocalServer(("127.0.0.1", 0), _Trace)
    echo.questions, echo.exit_ip = 0, EXIT
    threading.Thread(target=echo.serve_forever, daemon=True).start()
    target = ("127.0.0.1", echo.server_address[1])
    # The only echo of the road is the double on loopback, by address (a literal host: ATYP 1); no echo by name, none of IPv6.
    monkeypatch.setattr(_geo, "_LITERAL_ECHOES", {"v4": ("http://%s:%d/cdn-cgi/trace" % target,), "v6": ()})
    monkeypatch.setattr(_geo, "_NAME_ECHOES", {"v4": (), "v6": ()})
    # A short time of backup, so the case does not wait for the 250 ms of serie: what holds the primary is the gateway, and the backup is armed whatever the speed of the machine.
    monkeypatch.setattr(_geo, "_SOCKS_BACKUP_AFTER", 0.05)
    gw = SlowFirstConnect("gw-slow", doh, target)
    try:
        measured = _udp_exit.context_exit(gw.proxy)
        arrivals, questions = gw.arrivals, echo.questions
    finally:
        echo.shutdown()
        echo.server_close()
        gw.close()
    assert arrivals == 2, "the echo was asked through the gateway %d times, wanted two (a connection and its backup, never a third): %s" % (arrivals, gw.requests)
    assert questions == 1, "the echo was asked %d times: one of the two connections is used and the other is closed" % questions
    assert measured.v4 == EXIT, "the exit measured through the slow connection is %r, the echo said %s: %s" % (measured.v4, EXIT, measured)
