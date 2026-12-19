"""The probe of the host-network e2e tests: is a UDP port taken now, and which port between two of a connection was free.

Used by ``tests/test_declared_host_network_e2e.py`` (run in the session's script, while the browser is up) and tested with real sockets in
``tests/test_the_consecutive_port_tests_run_serially.py``.
"""
from __future__ import annotations

import errno
import socket

# The engine draws its host ports in 49152-65535 and, when one is not available, tries the next (nr_stealth_network.h:126-127 ``kFirst``, ``kLast``;
# :137-141 ``Next``: after 65535 comes 49152; :143-155 ``NextAvailable``). "Not available" is what ``StealthBindPortNotAvailable``
# (nr_stealth_network.cpp:396-398) says: address in use, or access denied (Windows reserves ranges of the dynamic range). The same two errors, on the
# same two systems, are what a bind of the test gets from the system.
_FIRST_PORT, _LAST_PORT = 49152, 65535
_PORT_NOT_AVAILABLE = ({errno.EADDRINUSE, errno.EACCES}
                       | {getattr(errno, name) for name in ("WSAEADDRINUSE", "WSAEACCES") if hasattr(errno, name)})


def _next_port(port):
    return _FIRST_PORT if port >= _LAST_PORT else port + 1


def _udp_port_is_taken(port):
    """True when a UDP bind of the wildcard address of either family (IPv4, and IPv6 with ``IPV6_V6ONLY``) on ``port`` fails because another socket holds the
    port or because the system reserves it, the criterion of ``StealthBindPortNotAvailable`` (nr_stealth_network.cpp:396-398). Any other error is raised."""
    for family, wildcard in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        sock = socket.socket(family, socket.SOCK_DGRAM)
        try:
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((wildcard, port))
        except OSError as error:
            if error.errno not in _PORT_NOT_AVAILABLE:
                raise
            return True
        finally:
            sock.close()
    return False


def _free_port_between(ipv4_port, ipv6_port):
    """The first port the engine tried after ``ipv4_port`` (in its order: the next one, 49152 after 65535) and before it reached ``ipv6_port`` that is free
    now, or None when there is no port in between or every one of them is taken. It stops at the first free port, so a wrong order (a pair turned round)
    finds one at once and does not probe the range."""
    port = _next_port(ipv4_port)
    for _ in range(_LAST_PORT - _FIRST_PORT + 1):
        if port == ipv6_port:
            return None
        if not _udp_port_is_taken(port):
            return port
        port = _next_port(port)
    return None
