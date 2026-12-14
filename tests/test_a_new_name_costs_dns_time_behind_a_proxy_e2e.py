"""E2E: the time a browser spends resolving a name it has never seen is DNS time for the page, behind an HTTP, an HTTPS and a SOCKS5 proxy as on retail.

What a page reads. Resource Timing of a fetch to a new name gives three numbers: ``gap`` (``domainLookupStart - startTime``, what passed before the DNS phase began),
``dns`` (``domainLookupEnd - domainLookupStart``) and ``connect`` (``connectEnd - connectStart``). On retail Firefox 159 connected directly the time of the resolution is
the DNS phase: ``dns`` is the time the answer took and ``gap`` is small. A browser that spends that time before ``domainLookupStart`` instead (the transaction is
held while the name is resolved, and the phase is marked afterwards) shows ``dns`` about 0 and a ``gap`` as long as the resolution: a page reads that as a browser that
never resolved the name.

The stimulus. ``FakeDoh`` holds every answer for the names of the test's zone by ``DELAY_S``, a named delay and not a wait: the resolution of a new name takes that long on
every browser of the test, so the verdict reads where that time falls, and no load of the machine can move it into or out of the DNS phase. The test needs no fixed pause:
what it waits for is the end of a fetch, with a deadline.

The four arms, one lab, loopback only (the lab proxies refuse every address outside it, the names resolve at the FakeDoh and nowhere else, the machine's network and hosts file
are not touched):

* retail Firefox 159 connected directly, DNS over HTTPS (TRR mode 3) to the same FakeDoh: the reference, the model of a user at the exit (``dualstack_known_differences.json``);
* ours behind the lab HTTP proxy, ours behind the lab HTTPS proxy, ours behind the lab SOCKS5 proxy, each launched as the product launches it: the proxy goes to the core, the DoH
  provider and its bootstrap address are the FakeDoh's.

The verdict of an arm is two conditions on the median of its visits: ``dns >= DELAY_MS - 1`` (the browser clamps these timings to one millisecond) and ``gap < DELAY_MS``.
Retail must pass both, or the lab is broken and nothing is said about ours (``BrokenControl``).

Every visit fetches ``https://<a new random label>.<zone>:<port>/`` from a lab server whose certificate the profile trusts through the lab CA, so no name was ever resolved
before by that browser, and the name is a new one in the FakeDoh's zone for every visit.
"""
from __future__ import annotations

import http.server
import json
import os
import secrets
import ssl
import statistics
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pytest

from invisible_core import SessionGeo, decide_session_locale
from _session_end import EndingPlaywright
from _stock_twin import BrokenControl
from _waits import wait_until
from invisible_playwright import InvisiblePlaywright

import _dualstack_cells as cells
import _dualstack_proxies as dsp
import _lab_egress
import _lab_pki
import _retail_reference as retail
from _doh_servers import DOH_HOST, FakeDoh
from _servers import LocalServer

pytestmark = [pytest.mark.e2e, pytest.mark.wall_clock]

#: The zone of the test and the delay every answer of it is held, a stimulus the FakeDoh makes (``delay_names``).
ZONE = "dns-timing.test"
DELAY_MS = 60
DELAY_S = DELAY_MS / 1000.0
#: Visits to a new name in one browser: the verdict reads the median, so one visit that the machine stalled cannot decide it.
VISITS = 3
#: The deadline of a fetch, in seconds: the time a healthy run is allowed, never a measure.
FETCH_DEADLINE_S = 60
KINDS = ("http", "https", "socks5")
PROXY_KINDS = {"http": dsp.HTTP, "https": dsp.HTTPS, "socks5": dsp.SOCKS5}
GEO = SessionGeo("America/New_York", _lab_egress.an_exit(), latitude=40.7128, longitude=-74.0060, locale=decide_session_locale("en-US"))

#: The page of every arm, served over plain HTTP from the lab. ``__visit`` starts the fetch of a URL and ``__read`` answers the three numbers when the entry of that URL
#: is in the page's Resource Timing (and the error when the fetch failed), so the test polls instead of waiting a time.
PAGE = """<!doctype html><meta charset=utf-8><link rel=icon href="data:,"><title>dns timing</title><script>
window.__done = {}; window.__failed = {};
window.__visit = (u) => {
  fetch(u).then((r) => r.text()).then(() => { window.__done[u] = true; }, (e) => { window.__failed[u] = String(e); });
  return true;
};
window.__read = (u) => {
  if (window.__failed[u]) return {error: window.__failed[u]};
  if (!window.__done[u]) return null;
  const e = performance.getEntriesByName(u)[0];
  if (!e) return null;
  return {gap: e.domainLookupStart - e.startTime, dns: e.domainLookupEnd - e.domainLookupStart, connect: e.connectEnd - e.connectStart};
};
</script>"""

#: What the retail browser is given besides the TRR provider: the pages that start the first run, the updater and the background services are off, as in
#: every retail reference of the lab, and nothing of the browser asks the machine's network for what the test does not make it ask.
RETAIL_PREFS = {
    "network.proxy.type": 0, "dom.security.https_first": False, "network.lna.enabled": False,
    "network.captive-portal-service.enabled": False, "network.connectivity-service.enabled": False,
    "services.settings.server": "data:,", "datareporting.policy.dataSubmissionEnabled": False, "datareporting.healthreport.uploadEnabled": False,
    "toolkit.telemetry.enabled": False, "app.normandy.enabled": False, "extensions.update.enabled": False, "app.update.enabled": False,
    "browser.safebrowsing.downloads.remote.enabled": False, "browser.region.network.url": "", "browser.search.update": False,
    "security.OCSP.enabled": 0, "browser.startup.windowsLaunchOnLogin.enabled": False,
    "browser.startup.windowsLaunchOnLogin.disableLaunchOnLoginPrompt": True,
}


# ------------------------------------------------------------------------------------------------------- the lab
class Lab:
    """The FakeDoh, the CA, the page and the site of the test, and what each arm measured."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.ca = _lab_pki.LabCa(directory, "dns timing CA")
        self.doh = FakeDoh({}, h2=True)
        self.doh.use_certificate(*self.ca.leaf("doh", [DOH_HOST], ["127.0.0.1"], None))
        # every answer for the names of the zone waits DELAY_S (the HTTPS-record question of a name is `_<port>._https.<name>`, which ends with the zone too)
        self.doh.delay_names[ZONE] = DELAY_S
        self.site_certificate = self.ca.leaf("site", ["*." + ZONE], ["127.0.0.1"], None)
        self.proxy_certificate = self.ca.leaf("proxy", [], ["127.0.0.1"], None)
        self.proxy_log: List[Dict[str, Any]] = []
        self.arms: Dict[str, Dict[str, Any]] = {}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            tls = False

            def setup(self) -> None:
                if self.tls:
                    self.request = outer.site_context.wrap_socket(self.request, server_side=True)    # the handshake is made in the thread of the connection
                super().setup()

            def do_GET(self) -> None:  # noqa: N802
                body = PAGE.encode() if self.path == "/" else b"x"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8" if self.path == "/" else "text/plain")
                self.send_header("Content-Length", str(len(body)))
                for key, value in (("Access-Control-Allow-Origin", "*"), ("Timing-Allow-Origin", "*"), ("Cache-Control", "no-store")):
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:
                pass

        class TlsHandler(Handler):
            tls = True

        class Server(LocalServer):
            def handle_error(self, request: Any, client_address: Any) -> None:
                pass

        self.site_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.site_context.load_cert_chain(str(self.site_certificate[0]), str(self.site_certificate[1]))
        self._page = Server(("127.0.0.1", 0), Handler)
        self._site = Server(("127.0.0.1", 0), TlsHandler)
        self.page_port, self.site_port = self._page.server_address[1], self._site.server_address[1]
        for server in (self._page, self._site):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def provider_prefs(self) -> Dict[str, Any]:
        """The DoH provider of the test, for the retail browser and for ours: the FakeDoh, found at the loopback with no DNS. Loopback answers are the point of the lab, so they are allowed."""
        return {"network.trr.uri": "https://%s:%d/dns-query" % (DOH_HOST, self.doh.port), "network.trr.bootstrapAddr": "127.0.0.1", "network.trr.allow-rfc1918": True}

    def resolve(self, name: str) -> List[Any]:
        """The names the lab proxies know: the zone and the DoH host, both at the loopback (the proxy of the lab never asks a resolver)."""
        name = name.lower().rstrip(".")
        return [(4, "127.0.0.1")] if name == DOH_HOST or name.endswith("." + ZONE) else []

    def page_url(self) -> str:
        return "http://127.0.0.1:%d/" % self.page_port

    def new_url(self) -> str:
        """The URL of a name nobody has resolved: a new random label in the zone, which the FakeDoh answers (the A, and the HTTPS record the browser also asks for)."""
        name = "n%s.%s" % (secrets.token_hex(6), ZONE)
        for asked in (name, "_%d._https.%s" % (self.site_port, name)):
            self.doh.names[asked] = "127.0.0.1"
        return "https://%s:%d/x" % (name, self.site_port)

    def close(self) -> None:
        for server in (self._page, self._site):
            server.shutdown()
            server.server_close()
        self.doh.close()


class _FineClock:
    """The ``time`` module as ``_doh_servers`` reads it, with a ``monotonic`` of microseconds. On Windows ``time.monotonic`` is ``GetTickCount64`` (steps of 15.625 ms), and the FakeDoh
    holds an answer until ``monotonic() >= arrival + delay``, so a delay of 60 ms is really anywhere from 44 to 60 ms there: the stimulus would be shorter than the one the
    test names, and retail itself would read less than ``DELAY_MS`` in its DNS phase (measured: 53-54 ms for 60). The hold is made exact for the duration of this module."""

    monotonic = staticmethod(time.perf_counter)

    def __getattr__(self, name: str) -> Any:
        return getattr(time, name)


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    import h2  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

    import _doh_servers

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_doh_servers, "time", _FineClock())
        made = Lab(tmp_path_factory.mktemp("dns-timing"))
        yield made
        made.close()


@pytest.fixture(scope="module")
def trust_model(lab, tmp_path_factory):
    """The files of a profile that trusts the CA of the lab, written by the retail browser (``trust_roots``) and copied into the profile of every launch of ours."""
    return cells.prepare_trust_model(retail.retail_executable(), str(lab.ca.ca_pem), tmp_path_factory.mktemp("dns-timing-trust"))


@pytest.fixture(autouse=True)
def _hermetic_session(monkeypatch):
    """No egress lookup on the internet and no egress drift check through the proxy: this test is about the browser's resolution, so the exit is declared."""
    monkeypatch.setattr("invisible_playwright.launcher.prepare_session_geo", lambda tz, proxy, locale, **_kw: GEO)
    monkeypatch.setattr(InvisiblePlaywright, "_assert_uscita_invariata", lambda self: None)
    monkeypatch.setattr("invisible_core._geo._http_get", _lab_egress.echoes_of(GEO.exit.v4))


# ------------------------------------------------------------------------------------------------------- what an arm reads
def _visit(lab: Lab, evaluate: Callable[[str], Any], pause: Callable[[], Any]) -> Dict[str, Any]:
    """One fetch of a new name and the three numbers the page reads for it. ``evaluate`` runs an expression in the page; ``pause`` is the step of the poll between two looks."""
    url = lab.new_url()
    evaluate("window.__visit(%s)" % json.dumps(url))
    seen: List[Any] = []

    def done() -> bool:
        seen[:] = [evaluate("window.__read(%s)" % json.dumps(url))]
        return seen[0] is not None

    if not wait_until(done, FETCH_DEADLINE_S, pause):
        pytest.fail("the fetch of %s did not end within %s s (the proxy saw: %s)" % (url, FETCH_DEADLINE_S, _seen_by_the_proxy(lab, url)), pytrace=False)
    reading = seen[0]
    if "error" in reading:
        pytest.fail("the fetch of %s failed: %s (the proxy saw: %s)" % (url, reading["error"], _seen_by_the_proxy(lab, url)), pytrace=False)
    return reading


def _seen_by_the_proxy(lab: Lab, url: str) -> List[Any]:
    port = int(url.rsplit(":", 1)[1].split("/")[0])
    return [(r.get("command"), r.get("target_kind"), r.get("outcome")) for r in lab.proxy_log if r.get("port") == port]


def _arm(visits: List[Dict[str, Any]], name: str) -> Dict[str, Any]:
    """The median of each number over the visits of an arm, and the verdict on those medians."""
    median = {key: statistics.median(v[key] for v in visits) for key in ("gap", "dns", "connect")}
    why = []
    if median["dns"] < DELAY_MS - 1:
        why.append("dns %.1f ms < %d ms: the time of the resolution is not in the DNS phase" % (median["dns"], DELAY_MS - 1))
    if median["gap"] >= DELAY_MS:
        why.append("gap %.1f ms >= %d ms: the time of the resolution passed before domainLookupStart" % (median["gap"], DELAY_MS))
    return {"name": name, "visits": visits, **median, "ok": not why, "why": why}


def _line(arm: Dict[str, Any]) -> str:
    each = "; ".join("gap %.1f dns %.1f connect %.1f" % (v["gap"], v["dns"], v["connect"]) for v in arm["visits"])
    return "%-7s gap %6.1f ms  dns %6.1f ms  connect %6.1f ms  -> %s  (visits: %s)" % (
        arm["name"], arm["gap"], arm["dns"], arm["connect"], "ok" if arm["ok"] else "RED: " + " and ".join(arm["why"]), each)


def _report(lab: Lab) -> str:
    return "\n  " + "\n  ".join(_line(lab.arms[name]) for name in ("retail",) + KINDS if name in lab.arms)


@pytest.fixture(scope="module")
def retail_arm(lab):
    """Retail Firefox 159, directly connected, resolving by DoH to the FakeDoh: the arm the others are judged by. Its numbers are read once per module."""
    prefs = dict(RETAIL_PREFS, **{"network.trr.mode": 3}, **lab.provider_prefs())
    with cells.CellRetailSession(retail.retail_executable(), prefs, {}, str(lab.ca.ca_pem)) as session:
        driver = retail.RetailDriver(session)
        driver.goto(lab.page_url())

        def pause() -> None:
            driver.wait_for_timeout(50)

        visits = [_visit(lab, driver.eval, pause) for _ in range(VISITS)]
    lab.arms["retail"] = _arm(visits, "retail")
    return lab.arms["retail"]


def _ours(lab: Lab, kind: str, model: Path, directory: Path) -> Dict[str, Any]:
    """Ours behind the lab proxy of ``kind``, launched as the product launches it: the proxy is the core's, the provider is the FakeDoh's."""
    config = dsp.ProxyConfig(name=kind, kind=PROXY_KINDS[kind], host="127.0.0.1",
                             cert=str(lab.proxy_certificate[0]) if kind == "https" else None, key=str(lab.proxy_certificate[1]) if kind == "https" else None)
    proxy = dsp.Proxy(config, lab.resolve, lab.proxy_log.append)
    proxy.start()
    try:
        profile = cells.copy_trust_model(model, directory / ("profile-" + kind))
        session = EndingPlaywright(42, headless=True, proxy={"server": "%s://127.0.0.1:%d" % (kind, proxy.port)}, humanize=False, show_cursor=False,
                                   extra_prefs=lab.provider_prefs(), binary_path=_binary(), profile_dir=profile)
        with session as launched:
            root = launched.browser
            session._patch_new_context_defaults(root)
            page = root.new_page(ignore_https_errors=True)
            page.goto(lab.page_url(), wait_until="load", timeout=45000)

            def pause() -> None:
                page.wait_for_timeout(50)

            visits = [_visit(lab, lambda expression: page.evaluate("() => (%s)" % expression), pause) for _ in range(VISITS)]
    finally:
        proxy.stop()
    return _arm(visits, kind)


def _binary() -> Optional[str]:
    return os.environ.get("INVPW_BINARY_PATH") or None


# ============================================================================================================ tests
@pytest.mark.parametrize("kind", KINDS)
def test_a_new_name_costs_dns_time_behind_a_proxy(kind, lab, retail_arm, trust_model, engine_at_least, tmp_path):
    """The time of resolving a name never seen is in the DNS phase of the fetch behind a ``kind`` proxy, as on retail connected directly.

    The control first: retail must put the delay in the DNS phase and leave the gap small, else the lab says nothing about ours. Then the arm of ours: its ``dns`` is the delay and
    its ``gap`` is under it."""
    engine_at_least("firefox-74")
    if not retail_arm["ok"]:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159, connected directly with DNS over HTTPS to the FakeDoh that holds each answer %d ms, does not put that time in the DNS phase: %s%s"
                            % (DELAY_MS, "; ".join(retail_arm["why"]), _report(lab)))
    lab.arms[kind] = _ours(lab, kind, trust_model, tmp_path)
    print("dns timing, one line per arm (median of %d visits):%s" % (VISITS, _report(lab)))
    assert lab.arms[kind]["ok"], ("a name never seen costs no DNS time behind the %s proxy (the lab holds each answer %d ms; retail puts it in the DNS phase, each arm is judged by dns >= %d ms and gap < %d ms):%s"
                                  % (kind, DELAY_MS, DELAY_MS - 1, DELAY_MS, _report(lab)))
