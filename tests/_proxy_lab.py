"""The lab of the e2e tests that fetch a name nobody resolved through a proxy of the lab, on retail Firefox 159 and on ours (no pytest in here, no fixture).

One lab, loopback only: a FakeDoh (the DoH provider of both browsers), the CA of the lab and its leaves, a plain page and a TLS site whose names are a zone of the FakeDoh, and the lab proxies
of ``_dualstack_proxies`` (HTTP, HTTPS, SOCKS5). The proxies refuse every address outside the lab, the names resolve at the FakeDoh and nowhere else, and nothing of the machine's network or hosts
file is touched.

A visit is one fetch, from the page, of ``https://<a new random label>.<zone>:<port>/x``; the page answers what Resource Timing says of it (``gap``, ``dns``, ``connect``) or why it failed.
Retail is driven by Marionette (``_dualstack_cells.CellRetailSession``), connected directly with DoH (TRR mode 3) to the FakeDoh; ours is launched as the product launches it, with the proxy given
to the core and the provider of the FakeDoh in ``extra_prefs``, on a profile whose database of roots trusts the CA of the lab.
"""
from __future__ import annotations

import contextlib
import http.server
import json
import os
import secrets
import ssl
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

import pytest

import _dualstack_cells as cells
import _dualstack_proxies as dsp
import _lab_pki
import _retail_reference as retail
from _doh_servers import DOH_HOST, FakeDoh
from _servers import LocalServer
from _session_end import EndingPlaywright
from _waits import wait_until

ZONE = "dns-timing.test"
#: The deadline of a fetch, in seconds: the time a healthy run is allowed, never a measure.
FETCH_DEADLINE_S = 60
KINDS = ("http", "https", "socks5")
PROXY_KINDS = {"http": dsp.HTTP, "https": dsp.HTTPS, "socks5": dsp.SOCKS5}
#: The outcome the lab proxy records (and answers, 502 or SOCKS5 reply 1) for the connection it was told to refuse.
REFUSED = "refused_by_the_lab"

#: The page of every arm, served over plain HTTP from the lab. ``__visit`` starts the fetch of a URL; ``__read`` answers null while it runs, ``{timing}`` when it ended and the entry of that URL is
#: in the page's Resource Timing, ``{error, timing}`` when it failed (``timing`` null when the page has no entry for it), so the test polls instead of waiting a time.
PAGE = """<!doctype html><meta charset=utf-8><link rel=icon href="data:,"><title>dns timing</title><script>
window.__done = {}; window.__failed = {};
window.__visit = (u) => {
  fetch(u).then((r) => r.text()).then(() => { window.__done[u] = true; }, (e) => { window.__failed[u] = String(e); });
  return true;
};
window.__read = (u) => {
  const e = performance.getEntriesByName(u)[0];
  const timing = e ? {gap: e.domainLookupStart - e.startTime, dns: e.domainLookupEnd - e.domainLookupStart, connect: e.connectEnd - e.connectStart} : null;
  if (window.__failed[u]) return {error: window.__failed[u], timing};
  if (!window.__done[u] || !e) return null;
  return {timing};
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


class LabProxy(dsp.Proxy):
    """A proxy of the lab that counts the connections it accepted and can be told to refuse the next connections to one port (``arm``): HTTP 502 for the HTTP and HTTPS proxies, SOCKS5 reply 1
    (general failure) for the SOCKS5 one. Every other connection is served as the lab proxy serves it; the refusal is in the record (``outcome`` :data:`REFUSED`). Every record carries ``at``,
    the ``time.perf_counter()`` of the moment it was written, and is kept in ``records`` as well (besides the log the proxy was given), so that the records of two proxies of one lab are read
    apart. Every tunnel that dialed its target gets an id; ``open_ids`` says which tunnels to a port have not ended."""

    _REPLY = {**dsp.Proxy._REPLY, REFUSED: 0x01}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        #: The records of this proxy only, in the order they were written (``proxy.records[n:]`` is what it recorded after the ``n``-th).
        self.records: List[Dict[str, Any]] = []
        shared = self.log

        def both(record: Dict[str, Any]) -> None:
            self.records.append(record)
            if shared is not None:
                shared(record)

        self.log = both
        self.accepted = 0
        self._guard = threading.Lock()
        self._refuse_port: Optional[int] = None
        self._refuse_left = 0
        self._local = threading.local()
        self._next_id = 0
        self._open: Dict[int, Set[int]] = {}

    def arm(self, port: int, times: int = 1) -> None:
        """From now on the next ``times`` CONNECTs to ``port`` are refused, and every later one is served."""
        with self._guard:
            self._refuse_port = port
            self._refuse_left = times

    def open_ids(self, port: int) -> Set[int]:
        """A copy of the ids of the tunnels to ``port`` this proxy opened (a dial that worked) whose connection has not ended yet. A tunnel ends with the connection that carried it, once both ends closed, so an id that left the set after the DoH
        server closed its side means the browser closed its side too."""
        with self._guard:
            return set(self._open.get(port, ()))

    def _record(self, command: str, outcome: str, **kwargs: Any) -> None:
        super()._record(command, outcome, at=time.perf_counter(), **kwargs)

    def _serve(self, conn: Any) -> None:
        with self._guard:
            self.accepted += 1
        self._local.tunnels = []
        try:
            super()._serve(conn)
        finally:
            with self._guard:
                for port, tunnel in self._local.tunnels:
                    self._open[port].discard(tunnel)

    def _dial(self, host: str, port: int, declared_name: bool = False) -> dsp.Dial:
        with self._guard:
            refuse = self._refuse_port is not None and port == self._refuse_port and self._refuse_left > 0
            if refuse:
                self._refuse_left -= 1
                if self._refuse_left == 0:
                    self._refuse_port = None
        if refuse:
            return dsp.Dial(dsp.KIND_LIT4 if dsp.address_of(host) else dsp.KIND_NAME, host, REFUSED)
        dial = super()._dial(host, port, declared_name)
        if dial.outcome == dsp.OK:
            with self._guard:
                self._next_id += 1
                self._open.setdefault(port, set()).add(self._next_id)
                self._local.tunnels.append((port, self._next_id))
        return dial


class Lab:
    """The FakeDoh, the CA, the page and the site of a test. ``delay_s`` is the time the FakeDoh holds every answer for the names of the zone (0: none)."""

    def __init__(self, directory: Path, delay_s: float = 0.0) -> None:
        self.directory = directory
        self.ca = _lab_pki.LabCa(directory, "dns timing CA")
        self.doh = FakeDoh({}, h2=True)
        self.doh.use_certificate(*self.ca.leaf("doh", [DOH_HOST], ["127.0.0.1"], None))
        if delay_s:
            # every answer for the names of the zone waits delay_s (the HTTPS-record question of a name is `_<port>._https.<name>`, which ends with the zone too)
            self.doh.delay_names[ZONE] = delay_s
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

    def site_connects(self) -> int:
        """How many CONNECTs to the site the lab proxies served so far (the tunnels of the fetches)."""
        return len([r for r in self.proxy_log if r.get("command") == "CONNECT" and r.get("port") == self.site_port and r.get("outcome") == dsp.OK])

    def doh_records(self) -> List[Dict[str, Any]]:
        """What the lab proxies recorded for the DoH server's port: the connections of the browser's lookups, with the answer the proxy gave each."""
        return [r for r in self.proxy_log if r.get("port") == self.doh.port]

    def close(self) -> None:
        for server in (self._page, self._site):
            server.shutdown()
            server.server_close()
        self.doh.close()


# ------------------------------------------------------------------------------------------------------- a visit
def visit(lab: Lab, evaluate: Callable[[str], Any], pause: Callable[[], Any], before: Optional[Callable[[], Any]] = None, proxy: Optional[LabProxy] = None) -> Dict[str, Any]:
    """One fetch of a new name. ``evaluate`` runs an expression in the page; ``pause`` is the step of the poll between two looks; ``before`` runs just before the fetch starts.

    Returns what the page read: ``{"timing": {gap, dns, connect}}`` or ``{"error": <the page's error>, "timing": <or None>}``, with ``url``, ``tunnels`` (the CONNECTs to the site this
    fetch made) and ``connections`` (the connections ``proxy`` accepted during it, None with no proxy) added. Fails the test when the fetch neither ends nor fails
    within the deadline."""
    url = lab.new_url()
    if before is not None:
        before()
    connects = lab.site_connects()
    accepted = proxy.accepted if proxy is not None else None
    evaluate("window.__visit(%s)" % json.dumps(url))
    seen: List[Any] = []

    def done() -> bool:
        seen[:] = [evaluate("window.__read(%s)" % json.dumps(url))]
        return seen[0] is not None

    if not wait_until(done, FETCH_DEADLINE_S, pause):
        pytest.fail("the fetch of %s did not end within %s s (the proxy recorded: %s)" % (url, FETCH_DEADLINE_S, seen_by_the_proxy(lab, url)), pytrace=False)
    return dict(seen[0], url=url, tunnels=lab.site_connects() - connects, connections=None if proxy is None else proxy.accepted - accepted)


def seen_by_the_proxy(lab: Lab, url: str) -> List[Any]:
    port = int(url.rsplit(":", 1)[1].split("/")[0])
    return [(r.get("command"), r.get("target_kind"), r.get("form"), r.get("outcome")) for r in lab.proxy_log if r.get("port") == port]


# ------------------------------------------------------------------------------------------------------- the two browsers
@contextlib.contextmanager
def retail_page(lab: Lab) -> Iterator[Tuple[Callable[[str], Any], Callable[[], Any]]]:
    """Retail Firefox 159, directly connected, resolving by DoH to the FakeDoh, on the page of the lab: ``(evaluate, pause)``."""
    prefs = dict(RETAIL_PREFS, **{"network.trr.mode": 3}, **lab.provider_prefs())
    with cells.CellRetailSession(retail.retail_executable(), prefs, {}, str(lab.ca.ca_pem)) as session:
        driver = retail.RetailDriver(session)
        driver.goto(lab.page_url())

        def pause() -> None:
            driver.wait_for_timeout(50)

        yield driver.eval, pause


def _start_proxy(lab: Lab, kind: str, name: str, udp: str = dsp.UDP_BOTH) -> LabProxy:
    """A started lab proxy of ``kind``, which records into the log of the lab and into its own ``records``."""
    config = dsp.ProxyConfig(name=name, kind=PROXY_KINDS[kind], host="127.0.0.1", udp=udp,
                             cert=str(lab.proxy_certificate[0]) if kind == "https" else None, key=str(lab.proxy_certificate[1]) if kind == "https" else None)
    proxy = LabProxy(config, lab.resolve, lab.proxy_log.append)
    proxy.start()
    return proxy


@contextlib.contextmanager
def _ours(lab: Lab, kind: str, model: Path, directory: Path, own_context: bool) -> Iterator[Tuple[Callable[[str], Any], Callable[[], Any], LabProxy, LabProxy]]:
    """Ours launched as the product launches it behind the lab proxy of ``kind`` (the proxy is the core's, the provider is the FakeDoh's), with the page of the lab open in the default context
    (``own_context`` false) or in a new context made through the product with a proxy of its own, of the same kind (true): ``(evaluate, pause, launch proxy, proxy of the page)``; both are
    the launch proxy when the page is in the default context. Every proxy is stopped after the browser ended."""
    launch_proxy = _start_proxy(lab, kind, kind)
    proxies = [launch_proxy]
    try:
        profile = cells.copy_trust_model(model, directory / ("profile-" + kind))
        session = EndingPlaywright(42, headless=True, proxy={"server": "%s://127.0.0.1:%d" % (kind, launch_proxy.port)}, humanize=False, show_cursor=False,
                                   extra_prefs=lab.provider_prefs(), binary_path=os.environ.get("INVPW_BINARY_PATH") or None, profile_dir=profile)
        with session as launched:
            root = launched.browser
            session._patch_new_context_defaults(root)
            if own_context:
                # The proxy of the page's context refuses UDP at once (the core measures the UDP exit of a SOCKS5 proxy of a context when it is made, and a relay that never answers would make the
                # test wait for that measurement); the page of the test makes TCP only.
                page_proxy = _start_proxy(lab, kind, kind + "-context", dsp.UDP_NONE)
                proxies.append(page_proxy)
                context = root.new_context(proxy={"server": "%s://127.0.0.1:%d" % (kind, page_proxy.port)}, ignore_https_errors=True)
                page = context.new_page()
            else:
                page_proxy = launch_proxy
                page = root.new_page(ignore_https_errors=True)
            page.goto(lab.page_url(), wait_until="load", timeout=45000)

            def pause() -> None:
                page.wait_for_timeout(50)

            yield (lambda expression: page.evaluate("() => (%s)" % expression)), pause, launch_proxy, page_proxy
    finally:
        for proxy in proxies:
            proxy.stop()


@contextlib.contextmanager
def ours_page(lab: Lab, kind: str, model: Path, directory: Path) -> Iterator[Tuple[Callable[[str], Any], Callable[[], Any], LabProxy]]:
    """Ours behind the lab proxy of ``kind``, launched as the product launches it (the proxy is the core's, the provider is the FakeDoh's), on the page of the lab: ``(evaluate, pause, proxy)``."""
    with _ours(lab, kind, model, directory, own_context=False) as (evaluate, pause, proxy, _page_proxy):
        yield evaluate, pause, proxy


@contextlib.contextmanager
def ours_page_in_a_context_of_its_own(lab: Lab, kind: str, model: Path, directory: Path) -> Iterator[Tuple[Callable[[str], Any], Callable[[], Any], LabProxy, LabProxy]]:
    """Ours launched behind the lab proxy of ``kind`` (the launch proxy, P1: the browser and its background keep it), with the page of the lab in a NEW context made through the product with a lab
    proxy of the same kind of its own (P2): ``(evaluate, pause, P2, P1)``. A lookup of the page's context resolves by DoH through the proxy of that context, so P2 carries the DoH of the page's
    context and of nothing else, and what P1 carries is the browser's own."""
    with _ours(lab, kind, model, directory, own_context=True) as (evaluate, pause, launch_proxy, page_proxy):
        yield evaluate, pause, page_proxy, launch_proxy
