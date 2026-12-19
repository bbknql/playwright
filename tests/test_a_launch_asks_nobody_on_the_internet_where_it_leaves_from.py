"""A launch of an e2e test is told where it leaves from; no service of the internet is asked (no browser).

The core's ``prepare_session_geo`` measures the exit of a session (``measure_exit``), and with no proxy that is HTTP requests to "what is my
address" services (the IPv4 and IPv6 exits). ``tests/_lab_egress.py`` and the session fixture ``_the_lab_declares_the_exit`` of ``tests/conftest.py`` declare the exit of the lab
instead, so that the 222 launches that name neither ``timezone=`` nor ``proxy=`` depend on nothing outside the machine. This file is the proof, on the
real composition of a session and with every way out of the process closed:

* a session composed with the declared exit asks the core's measurement once, gets the zone and the language of the lab database, and opens no
  connection and resolves no name (the socket and the resolver raise, and ``requests`` is not called);
* the same with a zone named by the caller: the question is still asked, and still answered here;
* a question behind a proxy is not answered here: it is the real request, THROUGH the proxy (a proxy of the tests that declared its exit carries it to the echo of the lab,
  ``tests/_lab_echo.py``, from a source address of its own, and the echo answers the exit it declared);
* the test that must prove the measurement itself gets the real function against an echo service on loopback, and the services of the core are not asked;
* the conftest holds the declaration for the whole session, and a module-scoped browser is launched after it.
"""
from __future__ import annotations

import ast
import socket
from pathlib import Path

import pytest

import _lab_egress
from _ipv6_documentation import V6_EXIT

pytestmark = pytest.mark.unit

TESTS = Path(__file__).resolve().parent


class _Closed(AssertionError):
    pass


@pytest.fixture
def no_way_out(monkeypatch):
    """Every way out of the process raises: the connect, the name lookup, the request. What an offline runner does, said loudly."""
    tried = []

    def closed(what):
        def refuse(*args, **kwargs):
            tried.append(what)
            raise _Closed("%s was asked: a launch of an e2e test must not leave the machine" % what)
        return refuse

    monkeypatch.setattr(socket.socket, "connect", closed("socket.connect"))
    monkeypatch.setattr(socket, "create_connection", closed("socket.create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", closed("socket.getaddrinfo"))
    import requests

    monkeypatch.setattr(requests.sessions.Session, "request", closed("requests"))
    return tried


@pytest.fixture
def declared(monkeypatch, tmp_path):
    """What the session fixture of the conftest installs, installed for one test (the same function, with the patch of the test)."""
    monkeypatch.delenv("STEALTHFOX_GEOIP_MMDB", raising=False)
    exit_ = _lab_egress.install(monkeypatch, tmp_path)
    assert exit_ is not None
    return exit_


def test_a_session_composed_with_the_declared_exit_opens_no_connection_and_gets_the_zone_of_the_lab(declared, no_way_out):
    from invisible_core import prepare_session_geo

    geo = prepare_session_geo("", None, "auto", seed=7)
    assert no_way_out == [], "the composition left the machine: %s" % no_way_out
    assert declared.direct_questions == 1 and declared.proxied_questions == []
    assert geo.exit.seen == _lab_egress.LAB_EGRESS_IP and geo.exit.v4 == _lab_egress.LAB_EGRESS_IP and geo.exit.v6 is None
    assert geo.timezone == "America/New_York" and geo.locale.primary == "en-US", (geo.timezone, geo.locale)


def test_a_zone_named_by_the_caller_does_not_make_the_launch_ask_the_internet(declared, no_way_out):
    from invisible_core import prepare_session_geo

    geo = prepare_session_geo("Europe/Rome", None, "auto", seed=7)
    assert no_way_out == []
    assert declared.direct_questions == 1, "the core asks for the exit even when the zone is named: the question must be answered here"
    assert geo.timezone == "Europe/Rome" and geo.exit.seen == _lab_egress.LAB_EGRESS_IP


def test_the_lab_exit_is_a_public_address_the_lab_database_answers_as_new_york(tmp_path):
    import ipaddress

    import maxminddb

    assert ipaddress.ip_address(_lab_egress.LAB_EGRESS_IP).is_global, "a reserved address is refused by the core as not routable"
    path = tmp_path / "lab.mmdb"
    path.write_bytes(_lab_egress.lab_database_bytes())
    with maxminddb.open_database(str(path)) as reader:
        record = reader.get(_lab_egress.LAB_EGRESS_IP)
    assert record["country"]["iso_code"] == "US" and record["location"]["time_zone"] == "America/New_York", record


def _direct_url():
    """The echo a session with no proxy asks first of all (the one of IPv4): the question each direct measurement makes once."""
    from invisible_core import _geo

    return _geo._NAME_ECHOES["v4"][0]


def test_a_question_behind_a_proxy_goes_to_what_answered_it_before(monkeypatch):
    asked = []
    url = _direct_url()

    def before(url, proxies=None, *args, **kwargs):
        asked.append(proxies)
        return _lab_egress.Reply("203.0.113.9")

    exit_ = _lab_egress.DeclaredExit(before)
    proxies = {"http": "socks5://127.0.0.1:9", "https": "socks5://127.0.0.1:9"}
    assert exit_(url).text == _lab_egress.LAB_EGRESS_IP and asked == []
    assert exit_(url, {}).text == _lab_egress.LAB_EGRESS_IP and asked == []
    assert exit_(url, proxies=proxies, timeout=3).text == "203.0.113.9" and asked == [proxies]
    assert exit_.direct_questions == 2 and exit_.proxied_questions == ["socks5://127.0.0.1:9"]


def test_the_lab_exit_has_no_ipv6_and_an_echo_of_one_family_finds_no_route_to_the_other():
    """The lab exit is an IPv4 address: the echo of IPv4 answers it, the echo of IPv6 has no route (as on a network with no IPv6)."""
    from invisible_core import _geo

    exit_ = _lab_egress.DeclaredExit(None)
    assert exit_(_geo._NAME_ECHOES["v4"][0]).text == _lab_egress.LAB_EGRESS_IP
    with pytest.raises(ConnectionError):
        exit_(_geo._NAME_ECHOES["v6"][0])
    assert exit_.direct_questions == 1, (
        "two echoes were asked with no proxy (IPv4, IPv6) and %d counted as the question each measurement makes once; "
        "only the first echo of IPv4 is it" % exit_.direct_questions)
    assert _lab_egress.answer(_geo._LITERAL_ECHOES["v4"][0], "203.0.113.7").text == "fl=1\nip=203.0.113.7\nts=0\n"


def test_a_test_that_replaces_the_question_goes_back_to_the_declared_exit_not_to_the_network(monkeypatch, tmp_path):
    """The order a session makes: the fixture of the session installs first, the test's own ``monkeypatch`` replaces and then undoes."""
    from invisible_core import _geo

    url = _direct_url()
    with pytest.MonkeyPatch.context() as session:
        session.setenv("STEALTHFOX_GEOIP_MMDB", str(tmp_path / "set-by-a-leg"))
        declared = _lab_egress.install(session, tmp_path)
        with pytest.MonkeyPatch.context() as test:
            test.setattr(_geo, "_http_get", lambda *a, **k: _lab_egress.Reply("203.0.113.5"))
            assert _geo._http_get(url).text == "203.0.113.5"
        assert _geo._http_get(url).text == _lab_egress.LAB_EGRESS_IP and declared.direct_questions == 1


def test_a_database_set_by_a_leg_is_left_alone_and_none_is_made_when_not_set(monkeypatch, tmp_path):
    monkeypatch.setenv("STEALTHFOX_GEOIP_MMDB", str(tmp_path / "pinned.mmdb"))
    assert _lab_egress.use_the_lab_database(monkeypatch, tmp_path / "made") is None and not (tmp_path / "made").exists()
    monkeypatch.delenv("STEALTHFOX_GEOIP_MMDB")
    made = _lab_egress.use_the_lab_database(monkeypatch, tmp_path / "made")
    import os

    assert made is not None and made.read_bytes() == _lab_egress.lab_database_bytes() and os.environ["STEALTHFOX_GEOIP_MMDB"] == str(made)


def test_the_real_measurement_is_proved_against_an_echo_service_on_loopback(local_egress_echo):
    from invisible_core import _geo, _udp_exit

    found = _geo.measure_exit(None, _udp_exit.stun_servers(None))
    assert found.seen == _lab_egress.LAB_EGRESS_IP
    assert local_egress_echo.questions == 1, "the real function asked %d time(s) and only the echo of the test may be asked" % local_egress_echo.questions
    assert all(url.startswith("http://127.0.0.1:") for urls in _geo._NAME_ECHOES.values() for url in urls)
    assert len(_geo._NAME_ECHOES["v4"]) == 1 and not _geo._NAME_ECHOES["v6"], (
        "the lab exit has IPv4 only, and a session with no proxy asks the echo of IPv4: %r" % (_geo._NAME_ECHOES,))


def test_the_conftest_declares_the_exit_for_the_whole_session_and_before_any_module_browser():
    tree = ast.parse((TESTS / "conftest.py").read_text(encoding="utf-8"))
    fixtures = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and getattr(decorator.func, "attr", "") == "fixture":
                    fixtures[node.name] = {kw.arg: getattr(kw.value, "value", None) for kw in decorator.keywords}
    declaration = fixtures.get("_the_lab_declares_the_exit")
    assert declaration == {"scope": "session", "autouse": True}, (
        "the exit of the lab is declared by an autouse fixture of SESSION scope (a module-scoped browser is launched before any function-scoped one): %r"
        % (declaration,))
    assert fixtures["browser"].get("scope") == "module", "the conftest's module browser is the reason for the scope above"


# ---------------------------------------------------------------------------------------------------------------------------------------
#  The question WITH a proxy. The product asks it HTTPS (api.ipify.org:443 THROUGH the proxy), which no gateway of the tests can answer as the
#  service; a proxy of the tests that forwards for real carried it to the internet and the launch was told the address of the machine that runs
#  the test (a GitHub runner whose NAT changed in the middle of a session: a drift of the exit: the address seen at launch and the one seen later differed). A proxy that forwards
#  for real DECLARES its exit and the lab answers with it; the proxies of the tests are the only roads out of the test process in these tests, so
#  a question that reached one of them without being declared is refused there and fails the test.
# ---------------------------------------------------------------------------------------------------------------------------------------
LEFT = "left the machine"


@pytest.fixture
def what_would_leave(monkeypatch):
    """The CONNECTs a proxy of the tests would have made past loopback, with the internet closed: ``socket.create_connection`` is what every
    forwarding proxy of the tests uses to open its upstream. The list is what a runner would have sent to a service of the internet."""
    left = []
    real = socket.create_connection

    def spy(address, *args, **kwargs):
        host, port = address[0], address[1]
        if host in ("127.0.0.1", "localhost"):
            return real(address, *args, **kwargs)
        left.append("%s:%d" % (host, port))
        raise OSError("%s %s:%d: the internet is closed in this test" % (LEFT, host, port))

    monkeypatch.setattr(socket, "create_connection", spy)
    return left


def _socks5_tcp_only():
    from _socks_servers import Socks5TcpOnly

    proxy = Socks5TcpOnly()
    return proxy, {"server": "socks5://127.0.0.1:%d" % proxy.port}, _lab_egress.LAB_EGRESS_IP


def _socks5_with_credentials():
    # the proxy of tests/test_proxy_socks_auth_e2e.py (a file of the e2e: the class is the one that e2e test launches behind)
    from test_proxy_socks_auth_e2e import _PASS, _USER, _Socks5AuthRecorder

    proxy = _Socks5AuthRecorder()
    return proxy, {"server": "socks5://127.0.0.1:%d" % proxy.port, "username": _USER, "password": _PASS}, _lab_egress.LAB_EGRESS_IP


def _gateway_that_forwards():
    from _socks_servers import EXIT, coherent

    gateway = coherent()
    return gateway, gateway.proxy, EXIT


FORWARDING_PROXIES = [
    pytest.param(_socks5_tcp_only, id="Socks5TcpOnly"),
    pytest.param(_socks5_with_credentials, id="Socks5AuthRecorder"),
    pytest.param(_gateway_that_forwards, id="Gateway"),
]


def _proxies_of(endpoint, scheme=None):
    """The ``proxies`` mapping the core hands ``requests`` for a proxy (``_geo._proxies_for``): the same URL for both schemes, credentials in it. ``scheme`` replaces the
    one of the endpoint (``socks5h`` is what the core uses for a destination that is a name: the proxy resolves it, this process does not)."""
    server = endpoint["server"]
    if scheme is not None:
        server = scheme + "://" + server.split("://", 1)[1]
    if endpoint.get("username"):
        scheme, rest = server.split("://", 1)
        server = "%s://%s:%s@%s" % (scheme, endpoint["username"], endpoint["password"], rest)
    return {"http": server, "https": server}


def _stun_of(proxy):
    """The STUN servers the measurement asks through ``proxy``: the one its relay answers when it has one, else the defaults (a proxy that
    refuses UDP never sends a datagram)."""
    from _udp_line import measure_servers
    from invisible_core import _udp_exit

    return _udp_exit.stun_servers(measure_servers(proxy) if hasattr(proxy, "measure_servers") else None)


ECHO_CARRIERS = [pytest.param(_socks5_tcp_only, id="Socks5TcpOnly"), pytest.param(_socks5_with_credentials, id="Socks5AuthRecorder"),
                 pytest.param(_gateway_that_forwards, id="Gateway")]


@pytest.mark.parametrize("make", ECHO_CARRIERS)
def test_the_question_behind_a_proxy_that_declared_its_exit_reaches_the_echo_of_the_lab_from_the_source_of_the_proxy(make, what_would_leave, monkeypatch):
    """The question goes THROUGH the proxy, the real request (``DeclaredExit`` hands it to the real function), to the one echo of the lab, over TLS verified against the CA of the
    lab; the echo reads the source of the connection (the address the proxy bound before it connected) and answers the exit the proxy declared. Nothing leaves the machine."""
    import _lab_echo
    import _socks_servers
    from invisible_core import _geo

    proxy, endpoint, exit_ip = make()
    try:
        _lab_echo.trust_the_echo(monkeypatch)
        declared = _lab_egress.DeclaredExit(_geo._http_get)
        answer = declared(_direct_url(), _proxies_of(endpoint, "socks5h"), timeout=5).text
        source = _socks_servers.echo_source_of(proxy.server)
        arrived = _lab_echo.current().requests_from(source)
    finally:
        proxy.close()
    assert what_would_leave == [], "the question of the exit was carried to the internet through %s: %s" % (endpoint["server"], what_would_leave)
    assert answer == exit_ip, "the echo answers the exit the proxy declared: %r" % (answer,)
    assert source is not None and source.startswith("127.0.0.") and arrived, "the echo saw no request from the source of the proxy (%r): %r" % (source, arrived)
    assert [(r.host, r.tls) for r in arrived] == [(_geo._NAME_ECHOES["v4"][0].split("://", 1)[1], True)], arrived


@pytest.mark.parametrize("make", FORWARDING_PROXIES)
def test_a_forwarding_proxy_refuses_the_question_it_was_not_declared_for_and_the_test_fails(make, what_would_leave):
    """The backstop: the REAL measurement through a proxy that declared no exit (it forgot, or a test took the declaration away).
    The proxy refuses to forward the question, names it, and ``nobody_asked_the_world`` (which the autouse fixture of the conftest reads after every
    test) hands it over once. The measurement does not raise for it: no address is seen, and the error says why."""
    from urllib.parse import urlsplit

    import _socks_servers
    from invisible_core import _geo

    _socks_servers.nobody_asked_the_world()
    proxy, endpoint, _exit = make()
    _socks_servers.forget_exit(proxy.server)         # a proxy that forgot to declare its exit (or a test that took the declaration away)
    try:
        measured = _geo.measure_exit(endpoint, _stun_of(proxy), timeout=3, budget=6)
    finally:
        proxy.close()
    asked = _socks_servers.nobody_asked_the_world()
    assert measured.seen is None and measured.seen_error is not None, "a proxy that refuses the question gives no address: %r" % (measured,)
    assert what_would_leave == [], "a proxy of the tests forwarded the question of the exit: %s" % what_would_leave
    # The core asks a proxy every form of destination, each on port 443 and on its twin on port 80 (``_geo._probe_the_road``): the destinations it asks are
    # the echoes of both tables, read from the core.
    urls = [url for table in (_geo._LITERAL_ECHOES, _geo._NAME_ECHOES) for group in table.values() for url in group]
    destinations = {"%s:%d" % (urlsplit(url).hostname, port) for url in urls for port in (443, 80)}
    assert asked and all(endpoint["server"].split("://", 1)[1] in line and line.split(" was asked ", 1)[1].split(": the question", 1)[0] in destinations
                         for line in asked), asked
    assert _socks_servers.nobody_asked_the_world() == [], "the questions are handed over once"


def test_a_proxy_that_refuses_the_world_keeps_its_question_for_what_answered_it_before():
    """A gateway that refuses everything past loopback (the DoH family, the HTTP proxy) cannot carry the question anywhere: it is not declared, and the
    lab leaves the question to the measurement, which the proxy refuses, as before."""
    from _doh_servers import DohGateway, FakeDoh

    asked = []

    def before(url, proxies=None, *args, **kwargs):
        asked.append(proxies["https"])
        return _lab_egress.Reply("203.0.113.9")

    with FakeDoh({}) as doh, DohGateway("closed", doh) as gateway:
        assert _lab_egress.DeclaredExit(before)(_direct_url(), {"https": gateway.server}).text == "203.0.113.9" and asked == [gateway.server]


def test_a_declared_exit_is_a_row_of_the_nat_with_a_source_of_its_own_and_nothing_answers_for_the_proxy():
    """``declare_exit`` writes the row (source ``127.0.0.N`` -> the exit) and answers nothing: the question behind the proxy is the real request, declared or not, whatever the
    scheme and the credentials of the URL (they are not the identity of a proxy); ``forget_exit`` takes the row and gives the source back."""
    import _lab_echo
    import _socks_servers

    asked = []

    def before(url, proxies=None, *args, **kwargs):
        asked.append(proxies)
        return _lab_egress.Reply("203.0.113.9")

    exit_ = _lab_egress.DeclaredExit(before)
    url = _direct_url()
    server = "socks5://127.0.0.1:61999"
    _socks_servers.declare_exit(server, _socks_servers.SECOND_EXIT, V6_EXIT)
    source = _socks_servers.echo_source_of("http://user:pw@127.0.0.1:61999")
    try:
        assert source is not None and source.startswith("127.0.0.") and _lab_echo.exit_of(source) == (_socks_servers.SECOND_EXIT, V6_EXIT)
        assert _socks_servers.declared_exit_of(server) == _socks_servers.SECOND_EXIT and _socks_servers.declared_exit6_of(server) == V6_EXIT
        assert exit_(url, {"https": server}).text == "203.0.113.9" and exit_(url, {"https": "http://user:pw@127.0.0.1:61999"}).text == "203.0.113.9"
        assert len(asked) == 2 and len(exit_.proxied_questions) == 2, "both went to the request itself"
        other = _lab_echo.allocate()
        try:
            assert other != source, "a source belongs to one proxy at a time"
        finally:
            _lab_echo.release(other)
    finally:
        _socks_servers.forget_exit(server)
    assert _socks_servers.echo_source_of(server) is None and _lab_echo.exit_of(source) is None and _socks_servers.declared_exit_of(server) is None
    assert exit_(url, {"https": server}).text == "203.0.113.9" and len(asked) == 3


def test_the_services_a_proxy_refuses_are_the_services_of_the_core():
    """The list the proxies refuse (``_socks_servers.exit_services()``) covers every host the core asks: a name added to the core without it is red here (the
    addresses of the echoes by literal are read from the core into the list, so they are covered by construction)."""
    from urllib.parse import urlsplit

    import _socks_servers
    from invisible_core import _geo

    urls = [url for table in (_geo._NAME_ECHOES, _geo._LITERAL_ECHOES) for group in table.values() for url in group]
    hosts = {urlsplit(url).hostname for url in urls}
    covered = set(_socks_servers.exit_services())
    assert hosts <= covered, sorted(hosts - covered)


def test_the_conftest_fails_every_test_after_which_the_world_was_asked():
    tree = ast.parse((TESTS / "conftest.py").read_text(encoding="utf-8"))
    found = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and getattr(decorator.func, "attr", "") == "fixture":
                    found[node.name] = ({kw.arg: getattr(kw.value, "value", None) for kw in decorator.keywords}, ast.unparse(node))
    guard = found.get("_no_test_asks_the_world_where_it_leaves_from")
    assert guard is not None and guard[0] == {"autouse": True}, "an autouse fixture reads the questions of the world after every test: %r" % (guard and guard[0],)
    assert "nobody_asked_the_world" in guard[1] and "pytest.fail" in guard[1], "and fails the test when there are any"


# ---------------------------------------------------------------------------------------------------------------------------------------
#  The measurement of the core, itself, through a proxy of the tests: the question crosses the proxy, with the rules of its class.
# ---------------------------------------------------------------------------------------------------------------------------------------
def _measure_through(gateway, monkeypatch):
    """``measure_exit`` of the core (no browser, no STUN server), as ``prepare_session_geo`` makes it, behind ``gateway``, trusting the CA of the echo of the lab."""
    import _lab_echo
    from invisible_core import _geo

    _lab_echo.trust_the_echo(monkeypatch)
    return _geo.measure_exit(gateway.proxy, (), timeout=5, budget=10)


def test_the_measurement_behind_a_gateway_crosses_it_and_the_echo_sees_the_source_of_the_gateway(monkeypatch):
    """RED ON THE OLD LAB: ``DeclaredExit`` answered the question of a proxy that declared its exit with no request, so the echo of the lab saw nothing and the proxy no
    CONNECT to an echo. Now the CONNECTs of the probes (by name and by address, on 443, and their twins on 80) go through the gateway to the echo, which reads their source
    (``127.0.0.N`` of the gateway) in the NAT table and answers the exit the gateway declared."""
    import _lab_echo
    import _socks_servers

    with _socks_servers.tcp_only(exit_ip=_socks_servers.SECOND_EXIT) as gateway:
        found = _measure_through(gateway, monkeypatch)
        source = _socks_servers.echo_source_of(gateway.server)
        arrived = _lab_echo.current().requests_from(source)
        asked = list(gateway.connects)
    assert arrived, "the echo of the lab saw no request from %s: the question did not cross the gateway (the gateway was asked %s)" % (source, asked)
    assert found.v4 == _socks_servers.SECOND_EXIT and found.seen == _socks_servers.SECOND_EXIT and found.v6 is None, found
    assert {r.answered for r in arrived if r.tls} == {_socks_servers.SECOND_EXIT} | {"fl=1\nip=%s\nts=0\n" % _socks_servers.SECOND_EXIT}
    assert {r.host for r in arrived if r.tls} >= {"api.ipify.org", "1.1.1.1"}, "both forms of destination reached the echo: %s" % sorted({r.host for r in arrived})
    assert not [r for r in arrived if r.host in ("api6.ipify.org", "ipv6.icanhazip.com") or ":" in r.host], (
        "an exit with no IPv6 has no route to an echo of IPv6: %s" % [r.host for r in arrived])


def test_the_family_of_the_answer_is_the_family_of_the_question_behind_a_dual_stack_gateway(monkeypatch):
    import _socks_servers

    with _socks_servers.coherent(exit_ip=_socks_servers.SECOND_EXIT, exit_ip6=V6_EXIT) as gateway:
        found = _measure_through(gateway, monkeypatch)
    assert (found.v4, found.v6) == (_socks_servers.SECOND_EXIT, V6_EXIT) and found.seen == V6_EXIT, found


def test_a_name_the_gateway_refuses_stays_refused_and_never_reaches_the_echo(monkeypatch):
    """The CONNECT to an echo is judged by the rules the gateway applies to any destination, here the narrowing of a subclass: what it refuses never arrives."""
    import _lab_echo
    import _socks_servers

    refused = "ipv4.icanhazip.com"

    class Narrow(_socks_servers.Gateway):
        def _admits(self, host, port, atyp, protocol, target=None):
            if host == refused:
                self.guard.refuse(host, port, atyp, protocol, reason="a name this gateway does not carry")
                return False
            return super()._admits(host, port, atyp, protocol, target)

    with Narrow(udp="refuse", tcp_exit=_socks_servers.SECOND_EXIT, udp_exit=_socks_servers.SECOND_EXIT) as gateway:
        found = _measure_through(gateway, monkeypatch)
        arrived = _lab_echo.current().requests_from(_socks_servers.echo_source_of(gateway.server))
        recorded = [(host, port) for host, port in gateway.guard.refused("tcp")]
    assert arrived and found.v4 == _socks_servers.SECOND_EXIT, found
    assert (refused, 443) in recorded and (refused, 80) in recorded, recorded
    assert refused not in {r.host for r in arrived}, "the echo was reached by a name the gateway refused: %s" % [r for r in arrived if r.host == refused]


def test_a_proxy_that_declared_no_exit_has_no_route_to_the_echo(monkeypatch):
    """A double with no row in the NAT (the DoH family, a proxy that forgot) keeps refusing the question: the echo sees nothing of it and the backstop records it."""
    import _lab_echo
    import _socks_servers
    from invisible_core import _geo

    _socks_servers.nobody_asked_the_world()
    with _socks_servers.tcp_only() as gateway:
        _socks_servers.forget_exit(gateway.server)
        before = len(_lab_echo.current().requests)
        found = _measure_through(gateway, monkeypatch)
        assert len(_lab_echo.current().requests) == before and found.seen is None, found
    assert _socks_servers.nobody_asked_the_world(), "the refusal of the question is recorded for the autouse fixture"
    assert _geo is not None
