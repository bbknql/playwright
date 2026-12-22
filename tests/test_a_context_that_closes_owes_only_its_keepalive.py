"""The e2e of a context that closes waits for the keepalive POST its page sends from ``pagehide``, not for the beacon, and lets neither leave by another road.

Firefox can drop the beacon of a page whose context closes (its channel is opened through the process of the page, which goes with it), retail too (run 50978364452: 4 of 6090 on
Windows), and carries out a ``fetch(..., {keepalive: true})`` in the parent process. A test that owes the arrival of the beacon is red by chance on a browser that behaves as retail.

No browser: the e2e test function (tests/test_nothing_of_a_context_leaves_the_windows_and_the_ocsp_e2e.py) is run over a server that is real and a browser that is a fake. The
fake reads the script of the page the server answered and, as the context closes, sends the keepalive POST and drops the beacon; the DoH and the sink are fakes that say what
was asked and by which road.
"""
from __future__ import annotations

import re
import urllib.request
from types import SimpleNamespace

import pytest

import test_nothing_of_a_context_leaves_the_windows_and_the_ocsp_e2e as e2e

pytestmark = pytest.mark.unit

GATEWAY = "gw-context"


class Doh:
    def __init__(self):
        self.names, self.asked = {}, {}

    def vias_of(self, name, qtype):
        return set(self.asked.get(name, set()))


class Sink:
    def __init__(self, *args):
        pass

    def blind_problems(self):
        return []

    def leak_problems(self):
        return []


class Browser:
    """``beacon_road`` / ``keepalive_road``: the road each name is looked up by (None: that request is not sent, so its name is never looked up)."""

    def __init__(self, doh, beacon_road, keepalive_road):
        self.doh, self.roads, self.script = doh, {"beacon": beacon_road, "fetch": keepalive_road}, ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def new_context(self, **kwargs):
        return self

    def new_page(self):
        return self

    def goto(self, url, **kwargs):
        port = url.split(":")[2].split("/")[0]
        with urllib.request.urlopen("http://127.0.0.1:%s/page" % port, timeout=30) as answer:
            self.script = answer.read().decode()

    def close(self):
        for kind, call in (("beacon", r"sendBeacon\('http://([^:']+):(\d+)(/\w+)'"), ("fetch", r"fetch\('http://([^:']+):(\d+)(/\w+)'")):
            found = re.search(call, self.script)
            road = self.roads[kind]
            if found is None or road is None:
                continue
            name, port, path = found.groups()
            self.doh.asked.setdefault(name, set()).add(road)
            urllib.request.urlopen("http://127.0.0.1:%s%s" % (port, path), data=b"x", timeout=30).close()


def run(monkeypatch, beacon_road, keepalive_road):
    doh = Doh()
    proxy = SimpleNamespace(name=GATEWAY, proxy={"server": "socks5://127.0.0.1:1"})
    monkeypatch.setattr(e2e, "_launch", lambda binary: Browser(doh, beacon_road, keepalive_road))
    monkeypatch.setattr(e2e, "declare_context_proxy", lambda proxy: None)
    monkeypatch.setattr(e2e, "EgressSink", Sink)
    monkeypatch.setattr(e2e, "_why", lambda doh, proxy: "")
    monkeypatch.setattr(e2e, "ds", SimpleNamespace(wait_until=lambda condition, seconds: bool(condition())))     # what is not there when looked at never comes
    lab = SimpleNamespace(nonce="abc", witness=None)
    e2e.test_a_beacon_sent_as_a_context_closes_resolves_through_its_proxy(
        "firefox", lambda version: None, lab, doh, lambda name: proxy, None, SimpleNamespace(stop=lambda: None), None)


def test_a_beacon_that_firefox_drops_does_not_make_the_closing_context_red(monkeypatch):
    run(monkeypatch, beacon_road=None, keepalive_road=GATEWAY)


def test_a_beacon_that_arrives_by_the_gateway_of_the_context_is_green(monkeypatch):
    run(monkeypatch, beacon_road=GATEWAY, keepalive_road=GATEWAY)


@pytest.mark.parametrize("beacon_road, keepalive_road", [("resolver-of-the-machine", GATEWAY), (GATEWAY, "resolver-of-the-machine")], ids=["beacon", "keepalive"])
def test_a_name_asked_by_another_road_than_the_gateway_is_red(monkeypatch, beacon_road, keepalive_road):
    with pytest.raises(AssertionError, match="by another road|by the gateway of the context only"):
        run(monkeypatch, beacon_road, keepalive_road)


def test_a_keepalive_that_never_arrives_is_red(monkeypatch):
    with pytest.raises(AssertionError, match="the keepalive POST sent as the context closed never arrived"):
        run(monkeypatch, beacon_road=None, keepalive_road=None)
