"""A free UDP port for the tests that bind real sockets (``test_the_consecutive_port_tests_run_serially.py``).

The probe tests hold real sockets on ports and read them back through ``tests/_udp_port_probe.py``: the criterion is the one of
``StealthBindPortNotAvailable``, nr_stealth_network.cpp:396-398, a bind that fails with address in use or access denied. Every socket is closed on the
way out.
"""
from __future__ import annotations

import random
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


def _a_free_port(*, room_after=0):
    """A port drawn at random in 49152..(64999 - ``room_after``), bindable in both families, and the ``room_after`` ports after it too.

    The candidates do not come from the system's ephemeral allocator (a bind on port 0). That allocator is sequential on Windows: 20 binds one after the
    other give a port one higher each. In a long job its counter stands above 65000, where the ports with room after them below the turn of 65535 are
    refused, and every attempt was refused (gate-only 50531001205 of the series, six tests "no free port with N free after it in 50 attempts"). A random
    draw does not depend on where the allocator stands. Windows also reserves ranges of the dynamic port range (excluded port ranges): ``_bindable``
    refuses a port in one, and the next draw goes on.
    """
    for _ in range(ATTEMPTS):
        port = random.randrange(49152, 65000 - room_after)
        if all(_bindable(port + n) for n in range(room_after + 1)):
            return port
    raise AssertionError("no free port with %d free after it in %d attempts" % (room_after, ATTEMPTS))
