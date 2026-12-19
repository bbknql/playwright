"""A free UDP port for the tests that bind real sockets (``test_the_consecutive_port_tests_run_serially.py``).

The probe tests hold real sockets on ports and read them back through ``tests/_udp_port_probe.py``: the criterion is the one of
``StealthBindPortNotAvailable``, nr_stealth_network.cpp:396-398, a bind that fails with address in use or access denied. Every socket is closed on the
way out.
"""
from __future__ import annotations

import socket


ATTEMPTS = 50


def _bind(family, port):
    sock = socket.socket(family, socket.SOCK_DGRAM)
    try:
        if family == socket.AF_INET6:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        sock.bind(("0.0.0.0" if family == socket.AF_INET else "::", port))
    except BaseException:
        sock.close()
        raise
    return sock


def _bindable(port):
    """True when the port can be bound now in both families (and is closed again at once)."""
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            _bind(family, port).close()
        except OSError:
            return False
    return True


def _ephemeral_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", 0))
        return sock.getsockname()[1]


def _a_free_port(*, room_after=0):
    """A port from an ephemeral bind that was closed at once, bindable in both families, and the ``room_after`` ports after it too, below the turn of 65535."""
    for _ in range(ATTEMPTS):
        port = _ephemeral_port()
        if port + room_after < 65000 and all(_bindable(port + n) for n in range(room_after + 1)):
            return port
    raise AssertionError("no free port with %d free after it in %d attempts" % (room_after, ATTEMPTS))
