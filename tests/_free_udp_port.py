"""A free UDP port for the tests that bind real sockets (``test_the_consecutive_port_tests_run_serially.py``).

The probe tests hold real sockets on ports and read them back through ``tests/_udp_port_probe.py``: the criterion is the one of
``StealthBindPortNotAvailable``, nr_stealth_network.cpp:396-398, a bind that fails with address in use or access denied. Every socket is closed on the
way out.
"""
from __future__ import annotations

import random
import socket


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
    """A port in 49152..(64999 - ``room_after``), bindable in both families, and the ``room_after`` ports after it too.

    The walk starts at a random point of that range and goes through all of it in order, back to 49152 after the last candidate, and returns the first
    port whose ``room_after`` ports after it are bindable too. It fails only when no port of the range is free, never by chance.

    The candidates do not come from the system's ephemeral allocator (a bind on port 0). That allocator is sequential on Windows: 20 binds one after the
    other give a port one higher each. In a long job its counter stands above 65000, where the ports with room after them below the turn of 65535 are
    refused, and every attempt was refused (gate-only 50531001205 of the series, six tests "no free port with N free after it in 50 attempts"). A random
    start does not depend on where the allocator stands, and the walk through the whole range does not depend on the draw: tests that run together
    do not all start at the same port, and a port taken meanwhile only moves the walk on. Windows also reserves ranges of the dynamic port range
    (excluded port ranges): ``_bindable`` refuses a port in one, and the walk goes on.
    """
    first, last = 49152, 64999 - room_after
    count = last - first + 1
    start = random.randrange(first, last + 1)
    for step in range(count):
        port = first + (start - first + step) % count
        if all(_bindable(port + n) for n in range(room_after + 1)):
            return port
    raise AssertionError("no free port with %d free after it in %d..%d (%d candidates tried)" % (room_after, first, last, count))
