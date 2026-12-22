"""Prove that the cell ``direct-cli4`` runs on Windows in a lab whose adapter has IPv4 only and is read with the same checks as on Linux.
It lives in a file that imports only the lab and the matrix, because the regression registry runs it on the code from before its fix, where the other helpers of this folder are newer than that lab.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_lab as lab  # noqa: E402
import _dualstack_matrix as m  # noqa: E402

pytestmark = pytest.mark.unit

SITE_PORT, HINT_PORT, STUN_PORT, ECHO_PORT, PLAIN_PORT, PLAIN_PAGE_PORT = 40001, 443, 40002, 40003, 40004, 40005
FAKE_HOST = lab.PROXY_LAN4


def fake_ports() -> m.Ports:
    return m.Ports(SITE_PORT, HINT_PORT, STUN_PORT, ECHO_PORT, {r.name: (FAKE_HOST, 41000 + n) for n, r in enumerate(m.all_roads())}, PLAIN_PORT, PLAIN_PAGE_PORT)


def test_direct_cli4_runs_on_windows_in_a_lab_with_ipv4_only_and_reads_all_it_reads_on_linux():
    """The cell has one definition for both systems (the same id, network, reference, expectation and checks); Windows gives it no missing slot and no missing configuration, and names the home its lab is made for."""
    cell = m.cell_by_id("direct-cli4")
    windows, linux = m.perimeter(cell, "windows"), m.perimeter(cell, "linux")
    assert windows.runs and windows.skip_slots == () and windows.why_os == () and windows.lab_home == "cli4", windows
    assert linux == m.Perimeter() and linux.lab_home == lab.DUAL_STACK
    assert (cell.net, cell.ref_family, cell.ref_udp, cell.expect_v6, cell.checks) == ("cli4", m.Reference("cli4", "standard"), None, False, ("declaration", "zone"))
    asks_another_home = {c.id: m.perimeter(c, "windows").lab_home for c in m.cells_catalogue() if m.perimeter(c, "windows").lab_home != lab.DUAL_STACK}
    # The cells of the classes of proxies (``tests/_proxy_class_*.py``) whose road has the exit policy ``v4`` have a home line of cli4 as the cells of the proxy that takes names only do (``road_references``: ``FAMILY_NET``), so they ask the same lab
    # (``class_cell``: ``windows_home``). The ones with the policy ``v4first`` or ``v6first`` (``http-522-late-*``) and ``unanswered-socks5`` have the dual-stack home.
    class_cells_of_the_home_cli4 = dict.fromkeys(["socks5-reply4-late-by-name", "socks5-reply4-late-by-name-names-only", "socks5-reply4-every-name-but-the-document-names-only", "connect-5s-doh", "connect-5s-page-name", "connect-5s-contexts", "no-v6-exit-socks5", "no-v6-exit-socks5-v6-destinations",
                                                  "no-v6-exit-http", "no-v6-exit-http-v6-destinations", "exit-rotates-http", "exit-rotates-https", "exit-rotates-socks5", "exit-changes-in-session-http",
                                                  "exit-changes-in-session-socks5", "gateway-several-addresses", "gateway-several-addresses-context", "http-525-late", "udp-every-port-socks5", "udp-associate-refused-names-only", "udp-associate-silent-names-only",
                                                  "http-522-late-names-only", "fails-sometimes-socks5-names-only", "udp-every-port-socks5-names-only", "by-name-socks5-udp", "by-name-socks5-context", "by-name-http", "by-name-http-contexts-sites", "socks5-takes-addresses-form", "socks5-unreachable-by-address", "socks5-unreachable-by-name"], "cli4")
    assert asks_another_home == {"direct-cli4": "cli4", "socks5-names-only": "cli4", "http-names-only": "cli4", "names-only-literal": "cli4", "preconnect-socks5": "cli4", **class_cells_of_the_home_cli4}, "only direct-cli4, the cells behind a proxy that takes names only (their home line is cli4, the preconnect of the road that sends the name too) and the cells of the classes of proxies whose exit has IPv4 only ask a lab with IPv4 only"
    on_linux, on_windows = m.build_case(cell, fake_ports(), "ca.pem", "geoip.mmdb", platform="linux"), m.build_case(cell, fake_ports(), "ca.pem", "geoip.mmdb", platform="windows")
    assert {k: v for k, v in on_linux.items() if k != "udp_stun"} == on_windows, "the case differs only by the STUN servers the lab of Linux gives every cell"
