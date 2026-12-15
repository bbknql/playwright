"""The idle window of the network A/B leaves out the two DoH questions of the sentinel: its name and the HTTPS record of its own origin.

The sentinel of the idle launches is a page of the lab's page server (``page.lab.test``). The engine asks, for the channel of that page, the name (type 1) and, when it may use
the HTTPS record of the network, the HTTPS record of the origin (type 65, ``_<port of the page server>._https.page.lab.test``): netwerk/protocol/http/nsHttpChannel.cpp:8564-8574
(MaybeStartDNSPrefetch -> FetchHTTPSSVC) and :1133-1152 (MaybeUseHTTPSRRForUpgrade). Both are the sentinel's traffic, not idle traffic. ``sentinel_signature`` left out only the name,
so a launch whose channel asked the HTTPS record before the connectivity check ended was red: run 49603772095 (ab_network-linux), seed 0, idle/c1/destinations/dns
``['_page._https.page.lab.test']`` against ``[]``. The same name under another port, and any other name, is not the sentinel's and stays counted.

Known-bad input: ``sentinel_signature`` of 5c49e886, which leaves out only ``PAGE_NAME`` (red here, in the first two tests).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_ab_network as ab  # noqa: E402

pytestmark = pytest.mark.unit

PORT, OTHER = 41039, 41040


def _lab(*questions):
    """A lab with no browser and no socket: the questions the DoH server saw, no event, the page server on PORT."""
    queries = [SimpleNamespace(name=name, qtype=qtype, via="doh") for name, qtype in questions]
    return SimpleNamespace(doh=SimpleNamespace(queries=queries), rec=SimpleNamespace(events=[]), norm=ab.Normalizer({PORT: "page"}), site=SimpleNamespace(port=PORT))


def test_the_name_and_the_https_record_of_the_sentinel_are_left_out_of_the_idle_names():
    lab = _lab((ab.PAGE_NAME, 1), ("_%d._https.%s" % (PORT, ab.PAGE_NAME), 65))
    seen = ab.sentinel_signature(lab)["dns"]
    assert seen == [], "the sentinel's name and the HTTPS record of its origin are its own traffic, and the idle names were %s" % seen
    walked = lab.norm.walk(ab.sentinel_signature(lab))["dns"]
    assert walked == [], "after the normalisation the idle names were %s" % walked


def test_another_name_is_counted_with_the_two_questions_of_the_sentinel():
    other_https = "_%d._https.other.lab.test" % PORT
    lab = _lab((ab.PAGE_NAME, 1), ("_%d._https.%s" % (PORT, ab.PAGE_NAME), 65), ("background.test", 1), (other_https, 65))
    seen = ab.sentinel_signature(lab)["dns"]
    assert seen == [other_https, "background.test"], "the names that are not the sentinel's stay, sorted, and the idle names were %s" % seen


def test_the_same_name_under_another_port_is_counted():
    elsewhere = "_%d._https.%s" % (OTHER, ab.PAGE_NAME)
    lab = _lab((ab.PAGE_NAME, 1), (elsewhere, 65))
    seen = ab.sentinel_signature(lab)["dns"]
    assert seen == [elsewhere], "the HTTPS record of the page name under the port %d is not the sentinel's origin, and the idle names were %s" % (OTHER, seen)
