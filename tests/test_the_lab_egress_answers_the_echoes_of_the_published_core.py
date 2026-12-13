"""The helpers of the lab that ``scripts/ci_ab_network.py`` runs on the PUBLISHED side (a Python with ``invisible-core`` 73.87.0) read only names that core has.

``launch()`` of the script replaces ``_geo._http_get`` with ``_udp_line.egress_by_proxy(lab.gateway, direct=LAB_EGRESS_IP)`` for every launch of the published
engine, and ``tests/_lab_egress.py`` answers each echo from the tables of the installed core. The core 74 keeps them in ``_geo._NAME_ECHOES`` and
``_geo._LITERAL_ECHOES``; the core 73.87.0 has neither: it asks by name only, ``_geo._IP_ECHO_ENDPOINTS`` (IPv4) and ``_geo._IPV6_ECHO_ENDPOINTS`` (IPv6), and
reads the text of the answer as an address. A helper that read the names of the core 74 there answered every echo with
``AttributeError: module 'invisible_core._geo' has no attribute '_NAME_ECHOES'``, and the launch was told ``could not discover the egress IP through the proxy``.

No browser and no network: the tables of the core the test names are put on the module ``invisible_core._geo`` with ``monkeypatch``, then the helpers are asked.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, Tuple

import pytest

import _lab_egress
import _socks_servers
import _udp_line

pytestmark = pytest.mark.unit

# The echoes of the core 73.87.0, copied from src/invisible_core/_geo.py of the tag v73.87.0 (``_IP_ECHO_ENDPOINTS`` and ``_IPV6_ECHO_ENDPOINTS``).
CORE_73_87_0_IPV4_ECHOES = (
    "https://api.ipify.org",
    "https://icanhazip.com",
    "https://checkip.amazonaws.com",
)
CORE_73_87_0_IPV6_ECHOES = (
    "https://api6.ipify.org",
    "https://ipv6.icanhazip.com",
)
GATEWAY_EXIT = "203.0.113.7"
GATEWAY_SERVER = "socks5://127.0.0.1:1080"


@pytest.fixture()
def geo_of_the_published_core(monkeypatch: pytest.MonkeyPatch) -> Any:
    """``invisible_core._geo`` as the core 73.87.0 has it: the tables of the core 74 gone, the two of the core 73.87.0 put."""
    from invisible_core import _geo

    monkeypatch.delattr(_geo, "_NAME_ECHOES", raising=False)
    monkeypatch.delattr(_geo, "_LITERAL_ECHOES", raising=False)
    monkeypatch.setattr(_geo, "_IP_ECHO_ENDPOINTS", CORE_73_87_0_IPV4_ECHOES, raising=False)
    monkeypatch.setattr(_geo, "_IPV6_ECHO_ENDPOINTS", CORE_73_87_0_IPV6_ECHOES, raising=False)
    return _geo


def test_every_echo_of_the_published_core_is_a_question_by_name(geo_of_the_published_core: Any) -> None:
    seen: Dict[str, Tuple[Any, bool]] = {}
    for url in CORE_73_87_0_IPV4_ECHOES + CORE_73_87_0_IPV6_ECHOES:
        seen[url] = _lab_egress.question_of(url)
    wanted = {url: ("v4", False) for url in CORE_73_87_0_IPV4_ECHOES}
    wanted.update({url: ("v6", False) for url in CORE_73_87_0_IPV6_ECHOES})
    assert seen == wanted, "question_of of the echoes of the core 73.87.0 gave %r, wanted %r (a question and by_literal False for each)" % (seen, wanted)
    assert _lab_egress.question_of("https://example.org/") == (None, False), "a URL that is no echo must be (None, False)"


def test_an_echo_of_ipv4_of_the_published_core_answers_the_address_as_the_text(geo_of_the_published_core: Any) -> None:
    for url in CORE_73_87_0_IPV4_ECHOES:
        text = _lab_egress.answer(url, "8.8.8.8").text
        assert text == "8.8.8.8", "the echo %s answered %r as the exit 8.8.8.8, wanted the bare address (the core 73.87.0 reads the text as an address)" % (url, text)


def test_an_echo_of_ipv6_of_the_published_core_has_no_route_from_an_exit_with_only_ipv4(geo_of_the_published_core: Any) -> None:
    for url in CORE_73_87_0_IPV6_ECHOES:
        with pytest.raises(ConnectionError):
            _lab_egress.answer(url, "8.8.8.8")


def test_the_exit_of_the_gateway_answers_every_echo_asked_through_its_proxy(geo_of_the_published_core: Any) -> None:
    gateway = SimpleNamespace(server=GATEWAY_SERVER, tcp_exit=GATEWAY_EXIT)
    echo = _udp_line.egress_by_proxy(gateway, direct=_lab_egress.LAB_EGRESS_IP)
    for url in CORE_73_87_0_IPV4_ECHOES:
        text = echo(url, {"https": GATEWAY_SERVER, "http": GATEWAY_SERVER}).text
        assert text == GATEWAY_EXIT, "the echo %s through the proxy of the gateway answered %r, wanted the exit of the gateway %s" % (url, text, GATEWAY_EXIT)
        direct = echo(url, None).text
        assert direct == _lab_egress.LAB_EGRESS_IP, "the echo %s with no proxy answered %r, wanted %s" % (url, direct, _lab_egress.LAB_EGRESS_IP)


def test_the_declared_exit_counts_the_first_echo_of_ipv4_of_the_published_core(geo_of_the_published_core: Any) -> None:
    declared = _lab_egress.DeclaredExit(original=lambda *args, **kwargs: pytest.fail("a question with no proxy must not be passed on"))
    for url in CORE_73_87_0_IPV4_ECHOES + CORE_73_87_0_IPV6_ECHOES:
        try:
            declared(url, None)
        except ConnectionError:
            pass
    assert declared.direct_questions == 1, "the questions with no proxy counted %d, wanted 1 (only the first echo of IPv4 %s counts)" % (
        declared.direct_questions, CORE_73_87_0_IPV4_ECHOES[0])


def test_the_hosts_the_proxies_of_the_lab_refuse_are_read_from_the_published_core_without_a_table_by_address(geo_of_the_published_core: Any) -> None:
    hosts = _socks_servers.exit_services()
    assert hosts == _socks_servers.EXIT_SERVICE_NAMES, "exit_services() gave %r, wanted the names alone %r (the core 73.87.0 asks by name only)" % (
        hosts, _socks_servers.EXIT_SERVICE_NAMES)


def test_the_answers_for_the_core_74_are_one_url_by_name_and_one_by_address() -> None:
    """The tables of the installed core, not touched (the candidate pins the core 74): by name the bare address, by address the ``ip=`` line of a trace."""
    from invisible_core import _geo

    assert hasattr(_geo, "_NAME_ECHOES") and hasattr(_geo, "_LITERAL_ECHOES"), "the installed core has no _NAME_ECHOES and _LITERAL_ECHOES: it is not the core 74"
    by_name, by_literal = _lab_egress.echo_tables()
    assert by_name is _geo._NAME_ECHOES and by_literal is _geo._LITERAL_ECHOES, "echo_tables() did not give the tables of the core 74 as they are"
    for question, urls in _geo._NAME_ECHOES.items():
        for url in urls:
            assert _lab_egress.question_of(url) == (question, False), "question_of(%s) gave %r, wanted (%r, False)" % (url, _lab_egress.question_of(url), question)
    for question, urls in _geo._LITERAL_ECHOES.items():
        for url in urls:
            assert _lab_egress.question_of(url) == (question, True), "question_of(%s) gave %r, wanted (%r, True)" % (url, _lab_egress.question_of(url), question)
    v4_by_name = _geo._NAME_ECHOES["v4"][0]
    v4_by_literal = _geo._LITERAL_ECHOES["v4"][0]
    assert _lab_egress.answer(v4_by_name, "8.8.8.8").text == "8.8.8.8", "the echo by name %s did not answer the bare address" % v4_by_name
    assert _lab_egress.answer(v4_by_literal, "8.8.8.8").text == "fl=1\nip=8.8.8.8\nts=0\n", "the echo by address %s did not answer the ip= line" % v4_by_literal
    assert _socks_servers.exit_services()[-1] in {url.split("/")[2].strip("[]") for urls in _geo._LITERAL_ECHOES.values() for url in urls}, (
        "exit_services() does not end with the hosts of the echoes by address of the core 74")
    declared = _lab_egress.DeclaredExit(original=lambda *args, **kwargs: None)
    declared(_geo._NAME_ECHOES["v4"][0], None)
    declared(_geo._NAME_ECHOES["v4"][1], None)
    assert declared.direct_questions == 1, "DeclaredExit counted %d direct questions of the core 74, wanted 1 (the first echo of IPv4 only)" % declared.direct_questions
