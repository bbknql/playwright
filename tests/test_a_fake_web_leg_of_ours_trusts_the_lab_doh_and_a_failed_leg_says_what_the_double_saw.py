"""The leg of ours of the fake web behind a double trusts the FakeDoh of the lab, and a leg that did not reach the site says what the double saw.

Run 50520439567: the cell ``test_the_fake_web_behind_a_proxy_double_ends_as_stock_behind_the_same_double_e2e.py`` failed with "OURS DID NOT GO THROUGH THE DOUBLE" and nothing served on the site's
port. Behind a proxy the engine resolves every name by DoH only, the DoH provider of ours is the FakeDoh of the lab, and its certificate is a leaf of the CA of the lab, which ours does not trust: no
name resolved, and the cell could not tell the product from the lab. Two things are held here, with no browser (``launch_server``, the stock client, the lab and the double are fakes):

* the launch of ours gives the server ``context_options={"ignoreHTTPSErrors": True}`` (the server applies it to every context the stock client creates without saying; the engine implements it per user
  context, as ``test_doh_through_the_proxy_e2e.py`` relies on), with the proxy and the prefs of the lab (``lab.provider_prefs()``) exactly as before, and no pref is added;
* ``_checked``, for a leg that served nothing on the site's port, writes in the failure the number of records, every record of the site's port, every record of the DoH host or of the FakeDoh's port, the TLS
  handshakes the FakeDoh could not complete during the leg, and what the drive returned (cut); and a leg that did reach the site still passes, so no assertion is loosened.

Known-bad inputs: the old launch (no ``context_options``), a failure that prints only the first 12 records, a leg that served the site but is reported as failed.
"""
from __future__ import annotations

import contextlib
import pathlib
from typing import Any, Dict, List

import pytest

import test_the_fake_web_behind_a_proxy_double_ends_as_stock_behind_the_same_double_e2e as cell
from _doh_servers import DOH_HOST

pytestmark = pytest.mark.unit

SITE_PORT = 41234
DOH_PORT = 45678


class _Server:
    ws_endpoint = "ws://127.0.0.1:1/x"

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _Browser:
    def close(self) -> None:
        pass


class _Client:
    """A stock client of the fake sort: ``with sync_playwright() as p: p.firefox.connect(endpoint)``."""

    def __init__(self) -> None:
        self.connected: List[str] = []
        self.firefox = self

    def connect(self, endpoint: str) -> _Browser:
        self.connected.append(endpoint)
        return _Browser()


def _sync_playwright(client: _Client):
    @contextlib.contextmanager
    def made():
        yield client

    return made


class _Lab:
    PREFS = {"network.trr.uri": "https://doh.example.test:1/dns-query", "network.trr.bootstrapAddr": "127.0.0.1"}

    def provider_prefs(self) -> Dict[str, Any]:
        return dict(self.PREFS)


class _Double:
    port = 7777

    def __init__(self) -> None:
        self.marks: List[str] = []

    def mark(self, name: str) -> None:
        self.marks.append(name)


def test_the_launch_of_ours_gives_the_server_the_trust_of_the_lab_and_nothing_else_changes(monkeypatch, tmp_path):
    from invisible_playwright._juggler import remote

    launches: List[Dict[str, Any]] = []
    server = _Server()

    def fake_launch_server(*args: Any, **kwargs: Any) -> _Server:
        launches.append({"args": args, **kwargs})
        return server

    monkeypatch.setattr(remote, "launch_server", fake_launch_server)
    client, double, lab = _Client(), _Double(), _Lab()
    echoes = cell.Echoes(frozenset(), frozenset(), tmp_path / "bundle.pem")
    outcome = cell._ours(_sync_playwright(client), lab, double, "socks5", "/the/binary", lambda browser: "driven", echoes)
    assert outcome == "driven" and server.closed and double.marks == ["birth"] and client.connected == [server.ws_endpoint]
    assert len(launches) == 1
    launch = launches[0]
    assert launch["args"] == ()
    assert launch["context_options"] == {"ignoreHTTPSErrors": True}, ("the launch of ours must give the server ignoreHTTPSErrors, or ours does not trust the FakeDoh of the lab and no name resolves: %r" % launch)
    assert launch["proxy"] == {"server": "socks5://127.0.0.1:%d" % double.port}
    assert launch["extra_prefs"] == _Lab.PREFS
    assert launch["headless"] is True and launch["binary_path"] == "/the/binary"
    assert set(launch) == {"args", "headless", "binary_path", "proxy", "extra_prefs", "context_options"}, "the launch of ours changed more than the trust of the lab: %s" % sorted(launch)


def _record(command: str, kind: str, target: str, port: int, outcome: str) -> Dict[str, Any]:
    return {"command": command, "target_kind": kind, "target": target, "port": port, "outcome": outcome}


def _failure_of(records: List[Dict[str, Any]], leg: str = "ours", **evidence: Any) -> str:
    with pytest.raises(pytest.fail.Exception) as raised:
        cell._checked(leg, "socks5-names-only", SITE_PORT, evidence.pop("outcome", "NOT-DRIVEN"), records, **evidence)
    return str(raised.value)


def test_a_failed_leg_says_the_records_of_the_site_the_doh_host_the_tls_failures_and_the_outcome():
    records = [_record("CONNECT", "name", "noise%d.test" % n, 443, "ok") for n in range(14)]
    records += [_record("CONNECT", "name", "t1.test", SITE_PORT, "refused"),
                _record("CONNECT", "name", DOH_HOST, 443, "ok"),
                _record("CONNECT", "lit4", "127.0.0.1", DOH_PORT, "literal_refused")]
    text = _failure_of(records, doh_port=DOH_PORT, tls_failures=[("direct", "SSLError: CERTIFICATE_UNKNOWN")], outcome={"cells": ["step 3 timed out"]})
    assert text.startswith("OURS DID NOT GO THROUGH THE DOUBLE")
    assert "17 record(s) in all" in text
    assert "('CONNECT', 'name', 't1.test', %d, 'refused')" % SITE_PORT in text
    assert "('CONNECT', 'name', '%s', 443, 'ok')" % DOH_HOST in text
    assert "('CONNECT', 'lit4', '127.0.0.1', %d, 'literal_refused')" % DOH_PORT in text
    assert "SSLError: CERTIFICATE_UNKNOWN" in text
    assert "step 3 timed out" in text
    assert text.count("noise") <= 12, "the first 12 records stay as they were, and the other records are not listed"


def test_the_outcome_of_a_failed_leg_is_cut_and_a_control_that_failed_says_it_too():
    text = _failure_of([], leg="control", outcome="x" * 5000)
    assert text.startswith("BROKEN CONTROL") and "0 record(s) in all" in text
    assert "x" * 1400 in text and "x" * 1500 not in text      # the repr of the outcome is cut at 1500 characters, its quote included


def test_a_leg_that_served_the_site_passes_and_nothing_is_said():
    records = [_record("CONNECT", "name", "t1.test", SITE_PORT, "ok")]
    assert cell._checked("ours", "socks5", SITE_PORT, "the outcome", records) == ("the outcome", records)
    assert cell._checked("control", "socks5", SITE_PORT, "the outcome", records, doh_port=DOH_PORT, tls_failures=[("direct", "x")]) == ("the outcome", records)


def test_the_cell_still_judges_a_leg_by_the_site_port_alone():
    assert pathlib.Path(cell.__file__).read_text(encoding="utf-8").count("if not _served_the_site(records, port):") == 1
