"""The sink of the "nothing of a context leaves but through its proxy" e2e, held to what it says with no browser.

``_egress_sink.py`` reads the engine's own log and the witness, and answers four questions: did the browser connect or send direct, did it ask the
machine's resolver, did it ask in user context 0, and can the answer be trusted. Here each one is shown on a known input that makes it say yes, and
on a known-bad input that must NOT pass: a sink that answers "nothing" because it cannot see is the failure this file exists for.

Known-bad inputs: a log with no resolver start or no file at all (blind: ``native_lookup_names`` raises, it never answers empty), a witness that heard a
datagram (a leak), a probe name asked with no user context. Windows reads the same log as Linux: there is no second sink to be missing.
"""
from __future__ import annotations

import contextlib
import itertools

import pytest

import _doh_servers as ds
import _egress_sink as sink_mod
import _http_proxy as hp
import _socks_servers as socks
import test_nothing_of_a_context_leaves_but_through_its_proxy_e2e as e2e

pytestmark = pytest.mark.unit

NONCE = "3fa91c"
LOG = """\
[Parent 100: Socket Thread]: D/nsHostResolver nsHostResolver::Init
[Parent 100: Socket Thread]: D/nsHostResolver Resolving host [turn-name-3fa91c.test]<^userContextId=6> type 0. [this=0x1]
[Parent 100: Socket Thread]: D/nsHostResolver Resolving host [turn-name-3fa91c.test]<> type 0. [this=0x1]
[Parent 100: Socket Thread]: D/nsHostResolver Resolving host [elsewhere.test]<> type 0. [this=0x1]
[Parent 100: DNS Resolver #1]: D/nsHostResolver DNS resolve task - Calling getaddrinfo for host [fetch-local-3fa91c.local].
[Parent 100: DNS Resolver #2]: D/nsHostResolver DNS resolve task - Calling getaddrinfo for host [detectportal.firefox.com].
"""


def _log(tmp_path, text=LOG, name="moz-100.log"):
    (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _on_linux(directory, nonce, trap):
    """The native sink as a Linux host answers it (the log, and the trap), whatever host the unit test runs on."""
    return sink_mod.native_lookup_names(directory, nonce, trap, platform="linux")


class _Watcher:
    def __init__(self, pids=(1,), direct=()):
        self.watched_pids, self.process_names, self.direct = set(pids), ["firefox"], list(direct)


class _Witness:
    address = "192.0.2.77"
    port = 40000

    def __init__(self, tcp=(), udp=()):
        self._heard = {"tcp": list(tcp), "udp": list(udp)}

    def heard(self):
        return self._heard


class _Trap:
    def __init__(self, names):
        self._names = names

    def names(self):
        return list(self._names)


def test_the_log_gives_the_native_lookups_of_the_probe_and_no_other(tmp_path):
    directory = _log(tmp_path)
    assert sink_mod.engine_log_native_lookups(directory, NONCE) == ["fetch-local-3fa91c.local"]
    assert sorted(sink_mod.engine_log_native_lookups(directory)) == ["detectportal.firefox.com", "fetch-local-3fa91c.local"]


def test_the_log_gives_the_lookups_made_in_user_context_zero(tmp_path):
    directory = _log(tmp_path)
    assert sink_mod.engine_log_context_zero_lookups(directory, NONCE) == ["turn-name-3fa91c.test"]
    # A first-party domain is not a user context: the suffix says no userContextId, so it is context 0.
    other = _log(tmp_path, "Resolving host [x-3fa91c.test]<^firstPartyDomain=a.b> type 0.\n", "moz-101.log.child-1")
    assert "x-3fa91c.test" in sink_mod.engine_log_context_zero_lookups(other, NONCE)


def test_a_log_with_no_resolver_start_is_not_alive(tmp_path):
    empty = tmp_path / "none"
    empty.mkdir()
    assert sink_mod.engine_log_is_alive(empty) is False
    assert sink_mod.engine_log_is_alive(_log(tmp_path)) is True


def test_native_lookup_names_adds_the_trap_on_linux_and_ignores_it_elsewhere(tmp_path):
    directory = _log(tmp_path)
    trap = _Trap(["fetch-local-3fa91c.local", "turn-name-3fa91c.test", "other.test"])
    assert sink_mod.native_lookup_names(directory, NONCE, trap, platform="linux") == ["fetch-local-3fa91c.local", "turn-name-3fa91c.test"]
    assert sink_mod.native_lookup_names(directory, NONCE, trap, platform="darwin") == ["fetch-local-3fa91c.local"]


def test_native_lookup_names_on_windows_is_the_engine_log_like_on_linux(tmp_path):
    """No second sink and no ``raise``: Windows answers from the same log, and a resolver trap (which does not run there) is never added."""
    directory = _log(tmp_path)
    trap = _Trap(["fetch-local-3fa91c.local", "only-the-trap-3fa91c.test"])
    assert sink_mod.native_lookup_names(directory, NONCE, None, platform="win32") == ["fetch-local-3fa91c.local"]
    assert sink_mod.native_lookup_names(directory, NONCE, trap, platform="win32") == ["fetch-local-3fa91c.local"]
    assert not hasattr(sink_mod, "_windows_dns_client_lookups")


def test_a_blind_log_raises_instead_of_answering_nothing(tmp_path):
    """The known-bad inputs: no log file, and a log of a process that never logged the start of its resolver. On every system."""
    empty = tmp_path / "none"
    empty.mkdir()
    for platform in ("linux", "win32"):
        with pytest.raises(sink_mod.BlindSink, match="wrote no log"):
            sink_mod.native_lookup_names(empty, NONCE, None, platform=platform)
        with pytest.raises(sink_mod.BlindSink, match="start of its resolver"):
            no_start = _log(tmp_path, "Resolving host [a-3fa91c.test]<> type 0." + chr(10), "moz-7.log")
            sink_mod.native_lookup_names(no_start, NONCE, None, platform=platform)


def test_the_parent_file_of_the_log_is_read_whatever_its_name(tmp_path):
    """On both systems the engine names the files ``moz--main.<pid>.log.moz_log`` (parent) and ``moz--child.<pid>.log.child-<n>.moz_log``: the
    lines of the parent are found, the empty child files are not a problem."""
    (tmp_path / "moz--child.9.log.child-1.moz_log").write_text("", encoding="utf-8")
    _log(tmp_path, LOG, "moz--main.100.log.moz_log")
    assert sink_mod.native_lookup_names(tmp_path, NONCE, None, platform="win32") == ["fetch-local-3fa91c.local"]
    assert sink_mod.engine_log_is_alive(tmp_path)


def test_a_clean_probe_has_no_leak_and_a_trusted_sink(tmp_path):
    directory = _log(tmp_path, "nsHostResolver::Init\nResolving host [page-a.test]<^userContextId=6> type 0.\n")
    sink = sink_mod.EgressSink(_Witness(), _Watcher(), directory, NONCE, native=_on_linux)
    assert sink.blind_problems() == []
    assert sink.leak_problems() == []


def test_every_way_to_leave_is_a_leak_sentence(tmp_path):
    directory = _log(tmp_path)
    connection = type("C", (), {"process": "firefox", "protocol": "tcp", "remote": "192.0.2.77:40000", "status": "SYN_SENT"})()
    sink = sink_mod.EgressSink(_Witness(tcp=[("192.0.2.77", 5)], udp=[("192.0.2.77", 6, 20)]), _Watcher(direct=[connection]), directory, NONCE, native=_on_linux)
    said = " | ".join(sink.leak_problems())
    assert "reached direct" in said and "1 TCP" in said and "1 datagram" in said
    assert "watcher saw the browser connect" in said
    assert "fetch-local-3fa91c.local" in said and "user context 0" in said and "turn-name-3fa91c.test" in said


def test_a_connection_to_another_address_is_not_a_leak_of_the_probe(tmp_path):
    directory = _log(tmp_path, "nsHostResolver::Init\n")
    elsewhere = type("C", (), {"process": "firefox", "protocol": "tcp", "remote": "203.0.113.9:443", "status": "ESTABLISHED"})()
    sink = sink_mod.EgressSink(_Witness(), _Watcher(direct=[elsewhere]), directory, NONCE, native=_on_linux)
    assert sink.leak_problems() == []


def test_a_leak_check_over_a_blind_log_says_so_instead_of_passing(tmp_path):
    empty = tmp_path / "none"
    empty.mkdir()
    sink = sink_mod.EgressSink(_Witness(), _Watcher(), empty, NONCE, native=_on_linux)
    assert any("native-lookup sink is blind" in p for p in sink.leak_problems())


def test_a_sink_that_sees_nothing_says_it_is_blind(tmp_path):
    empty = tmp_path / "none"
    empty.mkdir()
    blind = sink_mod.EgressSink(_Witness(), _Watcher(pids=()), empty, NONCE).blind_problems()
    assert any("watcher never saw a browser" in p for p in blind) and any("wrote no log" in p for p in blind)
    no_start = sink_mod.EgressSink(_Witness(), _Watcher(), _log(tmp_path, "Resolving host [a.test]<> type 0.\n"), NONCE).blind_problems()
    assert any("start of its resolver" in p for p in no_start)


def test_the_cases_are_unique_and_every_expectation_names_a_case_and_a_road():
    ids = [c.id for c in e2e.CASES]
    assert len(ids) == len(set(ids))
    assert {c.kind for c in e2e.CASES} <= set(e2e.PROBE_JS) and {c.kind for c in e2e.CASES} <= set(e2e.WAIT_MS)
    for engine, rows in e2e.EXPECTED.items():
        for case_id, what in rows.items():
            assert case_id in e2e.BY_ID, (engine, case_id)
            assert what.startswith("RED") and len(what) > 20, (engine, case_id, what)
    # the OCSP cases: a name and an IP, each with a reason on firefox-63 and none on firefox-64 (the fix of the engine)
    assert e2e.OCSP_CASES == ("name", "ip")
    assert set(e2e.EXPECTED_OCSP) == {"firefox-63", "firefox-64"} and e2e.EXPECTED_OCSP["firefox-64"] == {}
    assert set(e2e.EXPECTED_OCSP["firefox-63"]) == set(e2e.OCSP_CASES)
    assert all(what.startswith("RED") and len(what) > 20 for what in e2e.EXPECTED_OCSP["firefox-63"].values())


def test_the_names_of_the_cases_are_all_in_the_zone_with_the_address_of_the_witness():
    lab = e2e.Lab(_Witness(), NONCE)
    zone = lab.zone
    assert all(address == _Witness.address for address in zone.values())
    for case in e2e.CASES:
        host = lab.host_of(case)
        assert (host in zone) == (case.by != "ip"), case.id
        if case.by == "ip":
            assert host == _Witness.address
        else:
            assert host.endswith(".local" if case.by == "local" else ".test") and NONCE in host


def test_the_names_of_the_ocsp_cases_carry_the_nonce_and_stay_out_of_the_zone_of_the_cases():
    lab = e2e.Lab(_Witness(), NONCE)
    assert lab.ocsp_name == "ocsp-3fa91c.lab.test"
    assert {lab.tls_name(by) for by in e2e.OCSP_CASES} == {"tls-name-3fa91c.lab.test", "tls-ip-3fa91c.lab.test"}
    # the TLS page stands at the loopback and the responder name at the witness: the test adds them to the DoH itself, so the zone of the probes stays one address
    assert lab.ocsp_name not in lab.zone and all(lab.tls_name(by) not in lab.zone for by in e2e.OCSP_CASES)


def test_the_lab_lets_the_doh_answer_with_the_private_address_of_this_host():
    """The names of a probe are answered with the address of THIS host, an RFC 1918 one on a LAN or a runner (10.1.0.150): the engine's DoH client
    drops such an answer unless ``network.trr.allow-rfc1918`` is true. Without it every probe by name resolves to nothing and never connects."""
    assert e2e.LAB_PREFS.get("network.trr.allow-rfc1918") is True


def test_only_a_probe_the_browser_refuses_has_no_road_to_show():
    """``turns:`` by IP is refused by the browser itself ("TLS requires FQDN"): it can show no CONNECT. Every other TCP probe by a SOCKS5 gateway or an
    HTTP proxy names the road it must have taken."""
    lab = e2e.Lab(_Witness(), NONCE)
    refused = [c.id for c in e2e.CASES if c.refused_by_the_browser]
    assert refused == ["turns_tcp-ip-socks5"]
    for case in e2e.CASES:
        done = e2e._the_work_was_done(case, lab, doh=None, proxy=None)
        if case.tcp and not case.refused_by_the_browser:
            assert done is not None, case.id


def test_the_push_page_says_the_step_it_reached():
    import _page_work as pw
    page = pw.CASES["push"]
    for stage in ("registering", "registered", "ready", "subscription-read"):
        assert '__pushStage = "%s"' % stage in page, stage
    # the request of a content process before the parent's PushServiceParent exists is dropped: the page asks again
    assert "__pushTries" in page and "Promise.race" in page


def test_a_process_that_reads_no_filter_while_it_starts_is_read_again_and_one_that_stays_unfiltered_is_not_dropped(monkeypatch):
    import test_the_socket_process_is_sandboxed_e2e as sandbox
    reads = {4090: iter(["0", "0", "2"])}
    monkeypatch.setattr(sandbox, "_seccomp", lambda pid: "2" if pid != 4090 else next(reads[4090]))
    assert sandbox._settled_seccomp([3905, 4090], seconds=5) == {3905: "2", 4090: "2"}
    monkeypatch.setattr(sandbox, "_seccomp", lambda pid: "0" if pid == 4090 else "2")
    assert sandbox._settled_seccomp([3905, 4090], seconds=0.6) == {3905: "2", 4090: "0"}


def test_the_filter_wait_of_the_sandbox_test_is_bounded():
    import test_the_socket_process_is_sandboxed_e2e as sandbox
    assert 0 < sandbox.STARTUP_SECONDS <= 30


# ------------------------------------------------------------------------------------- how an HTTP proxy shows it was handed a probe
class _Doh:
    """The two things ``_connect_target`` reads of the FakeDoh: the answers it gave (with the road they came by) and the zone."""

    def __init__(self, answers=(), names=None):
        self.answers = list(answers)
        self.names = dict(names or {})

    def answers_for(self, name, qtype=None):
        name = name.lower().rstrip(".")
        return [a for a in self.answers if a.name == name and (qtype is None or a.qtype == qtype)]


_DOUBLES = itertools.count(1)


class _Proxy:
    """What ``_connect_target`` reads of a proxy double: its name, the requests it saw and its ``server`` (``scheme://host:port`` like
    ``HttpProxy.server``), unique per instance and on a name no real double listens on (``.invalid``), so the exit one test declares for its
    proxy is never the exit of another double, of this test or of another."""

    def __init__(self, name="http1", seen=(), tunnels_port_80=True):
        self.name, self.seen = name, list(seen)
        self.server = "http://proxy-double-%d.invalid:3128" % next(_DOUBLES)
        self.proxy = {"server": self.server}        # what the lab reads the road of a proxy by (``ds.declared_port_80``)
        self.tunnels_port_80 = tunnels_port_80

    @property
    def connects(self):
        return [(s.host, s.port) for s in self.seen if s.method == "CONNECT" and s.status == 200]


@contextlib.contextmanager
def _on_the_address_road(*proxies):
    """The lab declares the exit of each proxy (the road accepts addresses, ``ds.expected_form`` is "address") and forgets it when the case ends."""
    try:
        for proxy in proxies:
            socks.declare_exit(proxy.server, socks.EXIT)
        yield
    finally:
        for proxy in proxies:
            socks.forget_exit(proxy.server)


def _road_of(monkeypatch, proxy, port_80):
    """What the core put on the wire for ``proxy``: a road whose ``forms.port_80`` is ``port_80`` (None: no road at all), as ``_udp_line`` records it."""
    import _udp_line
    from invisible_core import parse_proxy

    endpoint = parse_proxy(proxy.proxy)
    if port_80 is not None:
        monkeypatch.setitem(_udp_line.DECLARED_ROADS, (endpoint.host, endpoint.port), [{"forms": {"port_80": port_80}}])


def _answer(name, via, outcome="answered"):
    return ds.DohAnswer(name, ds.QTYPE_A, via, outcome, 0.0)


def _request(method, host, port, status):
    return hp.Seen(method, host, port, None, status)


WITNESS_PORT = 40000
FETCH_HOST = "fetch-local-%s.local" % NONCE
TURN_HOST = "turn_tcp-name-%s.test" % NONCE
ADDRESS = _Witness.address
FETCH_HTTP = e2e.Case("fetch", "local", "http")
TURN_HTTP = e2e.Case("turn_tcp", "name", "http")


def _doh_for(host, via="http1", outcome="answered"):
    return _Doh([_answer(host, via, outcome)], {host: ADDRESS})


def test_a_fetch_behind_an_http_proxy_whose_road_accepts_port_80_is_handed_when_the_proxy_got_a_connect_to_the_address_the_doh_answered(monkeypatch):
    """Where the core declared ``forms.port_80`` ``accepted`` a plain-text ``http://`` fetch is a CONNECT to the address the browser resolved. The proxy of the
    lab refuses a non-loopback target (403), and ``seen`` lists it: the road was the proxy's whatever the status."""
    proxy = _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403)])
    _road_of(monkeypatch, proxy, "accepted")
    with _on_the_address_road(proxy):
        assert e2e._was_handed(FETCH_HTTP, proxy, _doh_for(FETCH_HOST), FETCH_HOST, WITNESS_PORT) is True
    assert proxy.connects == []        # the accepted 200s are not what says it: the message must not print only those


@pytest.mark.parametrize("road", ["accepted", "refused", "unmeasured", None])
def test_a_fetch_that_left_without_the_http_proxy_is_not_handed(monkeypatch, road):
    """The defect the test guards: the fetch went direct, the proxy saw nothing of it (or only other targets, or another port of the address), on every road."""
    doh = _doh_for(FETCH_HOST)
    nothing = _Proxy()
    other = _Proxy(seen=[_request("CONNECT", "198.51.100.1", WITNESS_PORT, 403), _request("CONNECT", ADDRESS, WITNESS_PORT + 1, 403),
                         _request("CONNECT", "doh.lab.test", 443, 200), _request("GET", "elsewhere.test", WITNESS_PORT, 502),
                         _request("GET", FETCH_HOST, WITNESS_PORT + 1, 502)])
    _road_of(monkeypatch, nothing, road)
    _road_of(monkeypatch, other, road)
    with _on_the_address_road(nothing, other):
        assert e2e._was_handed(FETCH_HTTP, nothing, doh, FETCH_HOST, WITNESS_PORT) is False
        assert e2e._was_handed(FETCH_HTTP, other, doh, FETCH_HOST, WITNESS_PORT) is False


def test_a_fetch_whose_name_the_doh_answered_by_another_road_is_not_handed(monkeypatch):
    """On the road that tunnels the CONNECT to the address is no proof when the DoH answered the name through another proxy, direct, not at all, or failed."""
    proxy = _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403)])
    _road_of(monkeypatch, proxy, "accepted")
    for doh in (_doh_for(FETCH_HOST, via="http2"), _doh_for(FETCH_HOST, via="direct"), _doh_for(FETCH_HOST, outcome="servfail"), _Doh()):
        assert e2e._was_handed(FETCH_HTTP, proxy, doh, FETCH_HOST, WITNESS_PORT) is False


def test_a_fetch_behind_an_http_proxy_whose_road_does_not_accept_port_80_is_handed_when_the_proxy_got_the_get_in_absolute_form_that_names_the_target(monkeypatch):
    """Where the core declared ``forms.port_80`` ``refused`` or ``unmeasured``, or no road, the engine sends the plain-text request in the absolute form of Mozilla
    (``tunnelFlagFor``: no tunnel flag): the proxy was handed it when it got a GET that names ``host:port``, whatever the status (the proxy of the lab answers 502 for a
    witness it does not forward to), and the case asks for no DoH question (that the session asks the name through the proxy is the difference the matrix measures and CHANGELOG.md names under "Known limits" of 77.65.0)."""
    for road in ("refused", "unmeasured", None):
        proxy = _Proxy(seen=[_request("GET", FETCH_HOST, WITNESS_PORT, 502)])
        _road_of(monkeypatch, proxy, road)
        assert e2e._was_handed(FETCH_HTTP, proxy, _Doh(), FETCH_HOST, WITNESS_PORT) is True, road
        with _on_the_address_road(proxy):
            assert e2e._was_handed(FETCH_HTTP, proxy, _doh_for(FETCH_HOST), FETCH_HOST, WITNESS_PORT) is True, road


def test_a_fetch_whose_road_is_not_a_tunnel_is_not_handed_by_a_connect_and_one_whose_road_is_a_tunnel_is_not_handed_by_a_get(monkeypatch):
    """The road of the proxy decides the form that counts: a CONNECT to the address is not the absolute form, and a GET that names the target is not a tunnel."""
    connected = _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403), _request("CONNECT", FETCH_HOST, WITNESS_PORT, 403)])
    got = _Proxy(seen=[_request("GET", FETCH_HOST, WITNESS_PORT, 502)])
    _road_of(monkeypatch, connected, "refused")
    _road_of(monkeypatch, got, "accepted")
    with _on_the_address_road(connected, got):
        assert e2e._was_handed(FETCH_HTTP, connected, _doh_for(FETCH_HOST), FETCH_HOST, WITNESS_PORT) is False
        assert e2e._was_handed(FETCH_HTTP, got, _doh_for(FETCH_HOST), FETCH_HOST, WITNESS_PORT) is False


def test_a_probe_by_address_on_the_absolute_road_is_a_get_that_names_the_address(monkeypatch):
    proxy = _Proxy(seen=[_request("GET", ADDRESS, WITNESS_PORT, 502)])
    _road_of(monkeypatch, proxy, "refused")
    assert e2e._was_handed(e2e.Case("fetch", "ip", "http", port_80="refused"), proxy, _Doh(), ADDRESS, WITNESS_PORT) is True
    assert e2e._was_handed(e2e.Case("fetch", "ip", "http", port_80="refused"), _Proxy(), _Doh(), ADDRESS, WITNESS_PORT) is False


def test_a_tunnel_on_the_absolute_road_is_a_problem_and_one_on_the_other_road_is_not(monkeypatch):
    """On the road that is not a tunnel a CONNECT that names the host or its address at the port of the probe is the engine ignoring the form the core declared; it is the
    road of a proxy that accepted port 80 that carries it, and no problem there. The CONNECTs to other ports (the DoH) and other hosts are nobody's problem here."""
    doh = _doh_for(FETCH_HOST)
    clean = _Proxy(seen=[_request("GET", FETCH_HOST, WITNESS_PORT, 502), _request("CONNECT", "doh.lab.test", 443, 200),
                         _request("CONNECT", ADDRESS, 443, 403), _request("CONNECT", "198.51.100.1", WITNESS_PORT, 403)])
    by_name = _Proxy(seen=[_request("GET", FETCH_HOST, WITNESS_PORT, 502), _request("CONNECT", FETCH_HOST, WITNESS_PORT, 403)])
    by_address = _Proxy(seen=[_request("GET", FETCH_HOST, WITNESS_PORT, 502), _request("CONNECT", ADDRESS, WITNESS_PORT, 403)])
    for proxy in (clean, by_name, by_address):
        _road_of(monkeypatch, proxy, "refused")
    assert e2e._absolute_road_problems(FETCH_HTTP, clean, doh, FETCH_HOST, WITNESS_PORT) == []
    for proxy in (by_name, by_address):
        problems = e2e._absolute_road_problems(FETCH_HTTP, proxy, doh, FETCH_HOST, WITNESS_PORT)
        assert len(problems) == 1 and "tunnelled" in problems[0] and "'refused'" in problems[0], problems
    tunnels = _Proxy(seen=by_address.seen)
    _road_of(monkeypatch, tunnels, "accepted")
    assert e2e._absolute_road_problems(FETCH_HTTP, tunnels, doh, FETCH_HOST, WITNESS_PORT) == []
    assert e2e._absolute_road_problems(TURN_HTTP, by_address, _doh_for(TURN_HOST), TURN_HOST, WITNESS_PORT) == []     # a TURN server is a CONNECT on every road


def test_the_road_of_a_plain_text_request_is_read_from_the_forms_the_core_put_on_the_wire(monkeypatch):
    """A tunnel only where ``forms.port_80`` is ``accepted`` (``tunnelFlagFor``); refused, not measured, no ``port_80`` in the forms, no ``forms`` and no road are the
    absolute form."""
    import _udp_line
    from invisible_core import parse_proxy

    seen = {}
    for road, expected in (({"forms": {"port_80": "accepted"}}, "tunnel"), ({"forms": {"port_80": "refused"}}, "absolute"),
                           ({"forms": {"port_80": "unmeasured"}}, "absolute"), ({"forms": {"name": "accepted", "address": "accepted"}}, "absolute"),
                           ({"exit": {}}, "absolute"), (None, "absolute")):
        proxy = _Proxy()
        if road is not None:
            endpoint = parse_proxy(proxy.proxy)
            monkeypatch.setitem(_udp_line.DECLARED_ROADS, (endpoint.host, endpoint.port), [road])
        seen[str(road)] = (ds.plain_http_road(proxy), ds.declared_port_80(proxy))
        assert ds.plain_http_road(proxy) == expected, (road, ds.plain_http_road(proxy))
    assert seen["{'forms': {'port_80': 'accepted'}}"] == ("tunnel", "accepted") and seen["None"] == ("absolute", None)


def test_the_last_road_the_core_declared_for_a_proxy_is_the_one_that_counts(monkeypatch):
    import _udp_line
    from invisible_core import parse_proxy

    proxy = _Proxy()
    endpoint = parse_proxy(proxy.proxy)
    monkeypatch.setitem(_udp_line.DECLARED_ROADS, (endpoint.host, endpoint.port), [{"forms": {"port_80": "accepted"}}, {"forms": {"port_80": "refused"}}])
    assert ds.plain_http_road(proxy) == "absolute"


def test_a_case_that_names_its_road_is_held_to_the_road_the_core_declared(monkeypatch):
    """The lab must PRODUCE the road a case names: ``forms.port_80`` on the wire is read back, and a case with another one (or none) is a problem that says what the proxy did."""
    case = e2e.Case("fetch", "local", "http", port_80="refused")
    refusing, tunnelling = _Proxy(tunnels_port_80=False), _Proxy()
    _road_of(monkeypatch, refusing, "refused")
    _road_of(monkeypatch, tunnelling, "accepted")
    assert e2e._the_lab_made_the_road(case, refusing) == []
    problems = e2e._the_lab_made_the_road(case, tunnelling)
    assert len(problems) == 1 and "did not produce" in problems[0] and "'accepted'" in problems[0] and "tunnels port 80" in problems[0] and "'refused'" in problems[0], problems
    silent = _Proxy(tunnels_port_80=False)
    assert "None" in e2e._the_lab_made_the_road(case, silent)[0]
    assert e2e._the_lab_made_the_road(e2e.Case("fetch", "local", "http", port_80="accepted"), tunnelling) == []
    assert e2e._the_lab_made_the_road(TURN_HTTP, silent) == []        # a case that names no road has nothing to produce


def test_every_plain_text_probe_behind_an_http_proxy_names_the_road_of_its_proxy_and_both_roads_are_there():
    """``Case.port_80`` is set exactly for the probes that are an ``http://`` request behind an HTTP proxy, the id says it, and each of those probes has a case for the road
    that tunnels and one for the road that does not."""
    plain = [c for c in e2e.CASES if c.proxy == "http" and c.plain_http]
    assert plain and all(c.port_80 in ("accepted", "refused") and c.id.endswith("-port80-" + c.port_80) for c in plain), [c.id for c in plain]
    assert all(c.port_80 == "" and "port80" not in c.id for c in e2e.CASES if c not in plain)
    assert {(c.kind, c.by, c.he) for c in plain} == {("fetch", "local", False), ("fetch", "name", True)}
    for key in {(c.kind, c.by, c.he) for c in plain}:
        assert {c.port_80 for c in plain if (c.kind, c.by, c.he) == key} == {"accepted", "refused"}, key
    assert {c.id for c in plain} == {"fetch-local-http-port80-accepted", "fetch-local-http-port80-refused",
                                     "fetch-name-http-he-port80-accepted", "fetch-name-http-he-port80-refused"}
    for case in plain:         # the proxy of a case that names the road refused really refuses the CONNECT to port 80; the others carry it
        proxy = e2e._the_proxy_of(case, None, None)
        try:
            assert proxy.tunnels_port_80 is (case.port_80 != "refused"), case.id
        finally:
            proxy.close()


def test_a_probe_by_address_behind_an_http_proxy_needs_no_doh():
    proxy = _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403)])
    assert e2e._was_handed(e2e.Case("turn_tcp", "ip", "http"), proxy, _Doh(), ADDRESS, WITNESS_PORT) is True
    assert e2e._was_handed(e2e.Case("turn_tcp", "ip", "http"), _Proxy(), _Doh(), ADDRESS, WITNESS_PORT) is False


def test_the_turn_twin_keeps_its_way_of_being_handed():
    doh = _doh_for(TURN_HOST)
    handed, nothing, direct = _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403)]), _Proxy(), _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403)])
    with _on_the_address_road(handed, nothing, direct):
        assert e2e._was_handed(TURN_HTTP, handed, doh, TURN_HOST, WITNESS_PORT) is True
        assert e2e._was_handed(TURN_HTTP, nothing, doh, TURN_HOST, WITNESS_PORT) is False
        assert e2e._was_handed(TURN_HTTP, direct, _doh_for(TURN_HOST, via="direct"), TURN_HOST, WITNESS_PORT) is False


def test_a_socks5_gateway_is_judged_by_its_connects_by_address():
    gateway = _Proxy(name="gw-context", seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 200)])
    assert e2e._was_handed(e2e.Case("fetch", "name", "socks5"), gateway, _Doh(), FETCH_HOST, WITNESS_PORT) is False
    assert e2e._was_handed(e2e.Case("fetch", "ip", "socks5"), gateway, _Doh(), ADDRESS, WITNESS_PORT) is True


def test_the_evidence_of_a_failed_handed_check_names_the_refused_connect_and_what_the_doh_answered():
    proxy = _Proxy(seen=[_request("CONNECT", ADDRESS, WITNESS_PORT, 403), _request("CONNECT", "doh.lab.test", 443, 200)])
    with _on_the_address_road(proxy):
        text = e2e._handed_evidence(proxy, _doh_for(FETCH_HOST), FETCH_HOST)
        assert "('CONNECT', '%s:%d', 403)" % (ADDRESS, WITNESS_PORT) in text
        assert "('CONNECT', 'doh.lab.test:443', 200)" in text
        assert "the DoH answered %s through http1 with %s" % (FETCH_HOST, ADDRESS) in text
        assert "the DoH never answered %s through http1" % FETCH_HOST in e2e._handed_evidence(proxy, _Doh(), FETCH_HOST)
        assert "the DoH never answered" in e2e._handed_evidence(proxy, _doh_for(FETCH_HOST, via="direct"), FETCH_HOST)
