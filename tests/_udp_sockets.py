"""What a UDP server of the lab does to its socket before it serves: an answer to a client that has left must not end the server that sent it.

On Windows an answer sent to a port nobody listens on any more (a browser that closed, a probe that gave up) comes back as an ICMP "port unreachable", and a later read of the SAME socket
fails with WSAECONNRESET (10054) although nothing is wrong with it. Who reads decides what that does:

* a thread that reads in a loop goes on when it catches ``ConnectionResetError``, and ends in silence when it takes every ``OSError`` for the close of its socket;
* the proactor loop of asyncio hands the error to ``error_received`` and starts no other read (``asyncio/proactor_events.py``, ``_ProactorDatagramTransport._loop_reading``). aioquic's
  server does nothing with that call, so the HTTP/3 server is deaf for every client after, while its socket still takes their datagrams.

Run 50998861816 (e2e, dualstack, windows, part 6): the lab's site had gone deaf over IPv6 once the browser of the pass before had closed, so the next browser tried IPv6, got nothing and
moved to IPv4: "ours=h3/4 retail=h3/6", a difference no browser made.

:func:`ignore_port_unreachable` switches that report off. Python's ``socket`` module has no ``SIO_UDP_CONNRESET`` and ``socket.ioctl`` refuses the code, so ``if hasattr(socket,
"SIO_UDP_CONNRESET"): sock.ioctl(...)`` is a line that never ran: the call goes to Winsock. On Linux an unconnected UDP socket is never told, and there is nothing to do."""
from __future__ import annotations

import asyncio
import socket
import sys
from typing import Any, Callable, Tuple

#: Winsock's control code (``mstcpip.h``, ``_WSAIOW(IOC_VENDOR, 12)``): whether a read of this socket reports the ICMP "port unreachable" of a datagram it sent.
SIO_UDP_CONNRESET = 0x9800000C


def ignore_port_unreachable(sock: socket.socket) -> None:
    """No read of ``sock``, a UDP socket, fails because a datagram it sent found nobody. Raises OSError when Winsock refuses."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    report, returned = wintypes.BOOL(False), wintypes.DWORD()
    refused = ctypes.WinDLL("ws2_32", use_last_error=True).WSAIoctl(
        ctypes.c_size_t(sock.fileno()), wintypes.DWORD(SIO_UDP_CONNRESET), ctypes.byref(report), wintypes.DWORD(ctypes.sizeof(report)), None, wintypes.DWORD(0),
        ctypes.byref(returned), None, None)
    if refused:
        raise ctypes.WinError(ctypes.get_last_error())


async def datagram_endpoint(protocol_factory: Callable[[], asyncio.BaseProtocol], sock: socket.socket) -> Tuple[Any, Any]:
    """``loop.create_datagram_endpoint`` on a socket that already holds its number: the ONE way the lab hands a UDP socket to asyncio (a server made any other way goes deaf, see above;
    ``test_the_udp_servers_of_the_lab_outlive_a_client_that_left.py`` refuses it)."""
    ignore_port_unreachable(sock)
    return await asyncio.get_running_loop().create_datagram_endpoint(protocol_factory, sock=sock)
