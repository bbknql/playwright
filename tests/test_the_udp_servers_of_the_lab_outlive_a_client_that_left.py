"""A UDP server of the lab answers the next client after an answer of its own found nobody (``_udp_sockets.py`` says what Windows does with such an answer). No browser, loopback only.

Run 50998861816 (e2e, dualstack, windows, part 6) was red with no browser at fault: the lab's HTTP/3 server had gone deaf over IPv6 when the browser of the pass before closed, so the next
browser tried IPv6, heard nothing and moved to IPv4 ("ours=h3/4 retail=h3/6"). The lab had a line against it in four places and none of them ever ran: it asked Python's ``socket`` module
for a constant that module does not have. The DNS of the lab had gone deaf the same way before (run 49061443448) and had been corrected alone.

Held here, for the whole class:

* every server of the lab that runs on asyncio answers a client that comes after one that left before its answers. The loop of the server is held while the first client sends and closes,
  so its answers find nobody by construction, not by luck (red on Windows on the code before; Linux never tells an unconnected socket);
* the resolver trap and the TURN server, which read on a thread of their own, go on after the read that fails (a socket that fails it the way Windows does, so red on every system). A trap
  that ends there hears no query after it, and a test reads that silence as "no leak";
* the three forms do not come back: the constant Python does not have, a UDP socket handed to asyncio around ``_udp_sockets``, a loop that answers datagrams and takes that failed read for the
  end of its socket."""
from __future__ import annotations

import ast
import contextlib
import functools
import socket
import threading
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

import pytest

import _dualstack_services as services
import _turn_chain
from _doh_servers import QTYPE_A, encode_query
from _h3_server import H3Server
from _leaks import ResolverTrap
from _wire_capture import WireServer

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[1]
LOOPBACK = "127.0.0.1"
#: The bound of every wait of this file, in seconds (a wait for something that must happen: it ends the test when a server is deaf, it judges no speed).
DEADLINE = 30
#: A datagram a QUIC server answers at once and keeps no state for: a long header of a version nobody speaks (0x1a2a3a4a, reserved by RFC 9000 section 15 to exercise version negotiation), two
#: connection ids of 8 bytes, no token, 20 bytes of payload.
UNKNOWN_VERSION = b"\xc0\x1a\x2a\x3a\x4a" + b"\x08to-serve" + b"\x08a-client" + b"\x00" + b"\x40\x14" + bytes(20)
#: How many of them the client that leaves sends: an answer that finds nobody while a read is pending is one asyncio survives; the next one fails a read as it starts, and that is the last.
SENT_BY_THE_CLIENT_THAT_LEFT = 8


# ---------------------------------------------------------------------------------------------------------------------------------------------- the servers on asyncio

@contextlib.contextmanager
def _h3(_folder: Path) -> Iterator[Tuple[Any, int]]:
    with H3Server(LOOPBACK) as server:
        yield server._loop, server.port


@contextlib.contextmanager
def _wire(_folder: Path) -> Iterator[Tuple[Any, int]]:
    with WireServer(h3=True) as server:
        yield server._loop, server.port


@contextlib.contextmanager
def _site(folder: Path) -> Iterator[Tuple[Any, int]]:
    failures: List[str] = []
    certificate, key = services.LabAuthority(folder / "ca").issue("site", ["site.test"], [LOOPBACK])
    server = services.SiteServer("site", services.open_sockets((LOOPBACK,), ("tcp", "udp"), 0), certificate, key, lambda record: None,
                                 lambda service, failure: failures.append("%s: %r" % (service, failure)))
    server.start()
    try:
        yield server._loop, server.port
    finally:
        assert server.stop() == [] and failures == []


def _answer(port: int) -> bytes:
    """What the server answers to a client that waits for it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(DEADLINE)
        client.sendto(UNKNOWN_VERSION, (LOOPBACK, port))
        try:
            return client.recvfrom(2048)[0]
        except socket.timeout:
            return b""


@pytest.mark.parametrize("running", [_h3, _wire, _site], ids=["h3", "wire", "site"])
def test_a_server_on_asyncio_answers_a_client_after_one_that_left_before_its_answers(running, tmp_path):
    with running(tmp_path) as (loop, port):
        assert _answer(port)[1:5] == bytes(4), "the server must answer an unknown version with a version negotiation (version 0): the datagram of this test is wrong, or the server does not run"
        held, go_on = threading.Event(), threading.Event()
        loop.call_soon_threadsafe(lambda: (held.set(), go_on.wait(DEADLINE)))
        assert held.wait(DEADLINE), "the loop of the server never ran"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            for _ in range(SENT_BY_THE_CLIENT_THAT_LEFT):
                client.sendto(UNKNOWN_VERSION, (LOOPBACK, port))
        go_on.set()      # the client is gone: every answer to it goes to a port nobody listens on
        assert _answer(port)[1:5] == bytes(4), "the server is deaf: it read nothing after the answers to a client that had left (_udp_sockets.datagram_endpoint is what prevents it)"
        assert _answer(port), "and it answers the next one too"


# ---------------------------------------------------------------------------------------------------------------------------------------------- the servers on a thread

@contextlib.contextmanager
def _the_first_read_fails(monkeypatch) -> Iterator[None]:
    """Under it, every socket that is made fails its first ``recvfrom`` with what Windows raises after an answer that found nobody."""
    class Told(socket.socket):
        told = False

        def recvfrom(self, *args):
            if not self.told:
                self.told = True
                raise ConnectionResetError(10054, "an existing connection was forcibly closed")
            return super().recvfrom(*args)

    with monkeypatch.context() as patch:
        patch.setattr(socket, "socket", Told)
        yield


def _ask(address: Tuple[str, int], question: bytes) -> bytes:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(DEADLINE)
        client.sendto(question, address)
        try:
            return client.recvfrom(4096)[0]
        except socket.timeout:
            return b""


def test_the_resolver_trap_hears_a_question_after_a_read_that_failed(monkeypatch):
    trap = ResolverTrap({"page.test": LOOPBACK}, port=0, rewrite_resolv_conf=False, owner_of=lambda protocol, peer: None)
    with _the_first_read_fails(monkeypatch):
        trap.__enter__()
    try:
        assert _ask((trap.address, trap.port), encode_query("page.test", QTYPE_A)), "the trap ended its thread at the failed read: it hears no question any more, and a test would read that as no leak"
        assert [q.name for q in trap.queries] == ["page.test"]
    finally:
        trap.__exit__(None, None, None)


def test_the_turn_server_answers_after_a_read_that_failed(monkeypatch):
    with _the_first_read_fails(monkeypatch):
        server = _turn_chain.TurnServer()
    try:
        allocate = b"\x00\x03\x00\x00" + b"\x21\x12\xa4\x42" + b"0123456789ab"
        assert _ask(server.address, allocate)[:2] == b"\x01\x13", "the TURN server ended its thread at the failed read: an Allocate with no credentials must be answered 401 (0x0113)"
    finally:
        server.close()


# ---------------------------------------------------------------------------------------------------------------------------------------------- the forms that do not come back

def _names_the_constant(tree: ast.AST) -> List[int]:
    """Where ``SIO_UDP_CONNRESET`` is read from a module or looked for by name."""
    return [n.lineno for n in ast.walk(tree) if (isinstance(n, ast.Attribute) and n.attr == "SIO_UDP_CONNRESET") or (isinstance(n, ast.Constant) and n.value == "SIO_UDP_CONNRESET")]


def _hands_a_socket_to_asyncio(tree: ast.AST) -> List[int]:
    """Where a UDP socket is given to asyncio, or aioquic is left to make its own (``aioquic.asyncio.serve``)."""
    found = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "create_datagram_endpoint"
             and any(k.arg == "sock" for k in n.keywords)]
    return found + [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("aioquic.asyncio") and any(a.name == "serve" for a in n.names)]


def _names(handler: ast.ExceptHandler) -> List[str]:
    if handler.type is None:
        return ["BaseException"]
    return [ast.unparse(t) for t in (handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type])]


def _leaves(body: List[ast.stmt]) -> bool:
    return any(isinstance(n, (ast.Return, ast.Break, ast.Raise)) for statement in body for n in ast.walk(statement))


def _ends_at_a_failed_read(tree: ast.AST) -> List[int]:
    """Where a loop of a file that sends datagrams reads them and leaves at any OSError, with no ``except ConnectionResetError`` before it that goes on."""
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    if "sendto" not in calls:      # a socket that never sends is told nothing
        return []
    found = set()
    for loop in [n for n in ast.walk(tree) if isinstance(n, (ast.While, ast.For))]:
        for reading in [n for n in ast.walk(loop) if isinstance(n, ast.Try)]:
            if not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "recvfrom" for statement in reading.body for n in ast.walk(statement)):
                continue
            for handler in reading.handlers:
                if "ConnectionResetError" in _names(handler) and not _leaves(handler.body):
                    break
                if set(_names(handler)) & {"OSError", "Exception", "BaseException"} and _leaves(handler.body):
                    found.add(handler.lineno)
    return sorted(found)


@functools.lru_cache(maxsize=None)
def _found() -> Dict[Any, List[str]]:
    """Where each of the three readings finds its form in the sources of the lab (every file is parsed once): all but the module that holds them on purpose, and this file."""
    paths = [p for folder in ("tests", "scripts") for p in sorted((ROOT / folder).rglob("*.py")) if p.name not in ("_udp_sockets.py", Path(__file__).name)]
    assert len(paths) > 500, "the sources of the lab were not found under %s: %d files" % (ROOT, len(paths))
    found: Dict[Any, List[str]] = {_names_the_constant: [], _hands_a_socket_to_asyncio: [], _ends_at_a_failed_read: []}
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for find, places in found.items():
            places += ["%s:%d" % (path.relative_to(ROOT).as_posix(), line) for line in find(tree)]
    return found


def test_no_file_asks_python_for_the_winsock_constant_it_does_not_have():
    assert not hasattr(socket, "SIO_UDP_CONNRESET"), "this Python has the constant now: say so in _udp_sockets.py and use it there"
    assert _found()[_names_the_constant] == [], "Python's socket module has no SIO_UDP_CONNRESET, so a line guarded by hasattr never runs: call _udp_sockets.ignore_port_unreachable(sock)"


def test_asyncio_is_given_a_udp_socket_only_by_the_module_that_keeps_it_reading():
    assert _found()[_hands_a_socket_to_asyncio] == [], "on Windows such a server goes deaf at the first answers that find nobody: use _udp_sockets.datagram_endpoint(factory, sock)"


def test_no_server_of_the_lab_takes_a_failed_read_for_the_end_of_its_socket():
    assert _found()[_ends_at_a_failed_read] == [], "on Windows an answer that found nobody fails a later read of the same socket: `except ConnectionResetError: continue` before the OSError"


@pytest.mark.parametrize("find, bad, good", [
    (_names_the_constant, 'if hasattr(socket, "SIO_UDP_CONNRESET"):\n    sock.ioctl(socket.SIO_UDP_CONNRESET, False)\n', "ignore_port_unreachable(sock)\n"),
    (_hands_a_socket_to_asyncio, "loop.create_datagram_endpoint(lambda: Server(), sock=udp)\n", "datagram_endpoint(lambda: Server(), udp)\n"),
    (_hands_a_socket_to_asyncio, "from aioquic.asyncio import serve\n", "from aioquic.asyncio.server import QuicServer\n"),
    (_ends_at_a_failed_read, "while True:\n    try:\n        data, peer = sock.recvfrom(9)\n    except OSError:\n        break\n    sock.sendto(data, peer)\n",
     "while True:\n    try:\n        data, peer = sock.recvfrom(9)\n    except ConnectionResetError:\n        continue\n    except OSError:\n        break\n    sock.sendto(data, peer)\n"),
], ids=["the constant", "the socket", "serve", "the loop"])
def test_each_form_is_found_where_it_is_and_not_where_it_was_corrected(find, bad, good):
    assert find(ast.parse(bad)) and find(ast.parse(good)) == []
