"""E2E: a browser context behind a proxy finds its DNS-over-HTTPS connection open before its first page, and its first page opens no new one.

The model. A home user's Firefox opens its DNS-over-HTTPS connection when it starts, long before the first page: the connection to the provider is there when the first name has to be looked up, so the first
page waits for no handshake with the provider. A context behind a proxy is that user. When the road of the context (its proxy) is born, the DoH tunnel through that proxy should already be open before the first
navigation of the context, and the first navigation should open no new DoH tunnel through it.

What each outcome means (the tunnels are the CONNECTs the proxy that carries the road recorded for the port of the DoH provider of the lab):

* WARM: at least one DoH tunnel was recorded before the first navigation began, and none from the moment it began until the page loaded. This is the model.
* COLD: no DoH tunnel before the first navigation, at least one from its beginning: the first page opens the DoH connection and waits for it. This is what the engine does when nothing opens it earlier.
* OTHER: anything else (no tunnel at all, or tunnels on both sides of the first navigation). The message lists every DoH record of the proxy: command, target, port, and the time of the record relative to the
  beginning of the navigation.

The cases, each for an HTTP, an HTTPS and a SOCKS5 proxy of the lab (``_proxy_lab``: one lab, loopback only, the names resolve at the FakeDoh and nowhere else):

* ``test_a_context_with_a_proxy_of_its_own_finds_its_doh_connection_open``: ours is launched behind a proxy P1; a context is made with a proxy P2 of its own, of the same kind, that asks a username and a password
  (the context is given them); a page is made in it and the cell waits for a DoH tunnel on P2; then the page navigates. Measured on P2, the proxy that carries the road of the context.
* ``test_a_context_under_the_launch_proxy_finds_its_doh_connection_open``: ours is launched behind P1; a context is made with no proxy of its own, so its road is the launch proxy; the cell waits for a DoH tunnel
  on P1 recorded since the context was made; then the page navigates. Measured on P1, counting the tunnels that came after the context was made.
* ``test_retail_behind_the_same_proxy_finds_its_doh_connection_open``: retail Firefox 159 behind a proxy of the same kind (given as a user's proxy settings write it, ``_dualstack_cells.retail_road_prefs``),
  DoH to the FakeDoh, no navigation until a DoH tunnel is on the proxy; then the page navigates. The reference the model claims.
* ``test_retail_with_the_start_of_a_home_firefox_behind_the_same_proxy_finds_its_doh_connection_open``: the same, with the connectivity check and the captive portal check restored, as a home Firefox starts.

The page is a new name of the lab's zone on the TLS site of the lab (``Lab.new_url``): a name nobody resolved, so the first navigation has to look it up. The proxy is the one that carries the road, so the
CONNECT to the site arrives there too. For ours the cell also asks that the FakeDoh received a question for the host of the page: a navigation that never asked it did not run the path the verdict is about
(a lab failure, never a pass). Retail behind a proxy that takes the name is not asked that: it sends the name to the proxy and need not look it up, and what it did is in the message.

Outcomes are judged, never seconds. The timestamps are the order of events (a record of the proxy against the beginning of the navigation, both read from one clock); no duration is asserted. The only wait is
``GUARD_S``, the deadline of "a DoH tunnel exists on that proxy since the context was made": a deadline on an event, not a pause. When it passes the cell navigates anyway and judges what it finds.

The Firefox log. Only when ``DUALSTACK_MOZLOG`` is on (``_dualstack_mozlog.diagnostic``) every browser of the cell writes ``MOZ_LOG`` (``nsHttp``, ``nsHostResolver``, ``TRR``; never the module of the proxy, which
prints the login) to a folder of the test under ``DOH_WARM_REPORT_DIR`` (the report folder of the job) or the temporary folder of the test. When the browser has ended, every file of that folder is searched for
the proxy login of the cell (the username, the password, and both in Base64 and in URL form); a file that holds one is a failure and the whole folder is deleted. With the option off nothing is logged.
"""
from __future__ import annotations

import base64
import contextlib
import dataclasses
import os
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import pytest

from invisible_core import SessionGeo, decide_session_locale
from invisible_core._exit import ACCEPTED, Forms
from invisible_playwright import InvisiblePlaywright

import _dualstack_cells as cells
import _dualstack_mozlog as mozlog
import _dualstack_proxies as dsp
import _lab_egress
import _proxy_lab as lab_of
from _proxy_lab import KINDS, Lab
from _session_end import EndingPlaywright
from _waits import wait_until

pytestmark = pytest.mark.e2e

#: The login of the proxy of the context of the first case: fake, and searched for in the Firefox log.
USER = "doh-warm-lab-user"
PASSWORD = "doh-warm-lab-pass-7f3a"
#: The deadline, in seconds, of "a DoH tunnel exists on that proxy since the context was made": a guard on an event, never a pause. When it passes the cell navigates anyway and judges what it finds.
GUARD_S = 10
#: The modules of the Firefox log of the diagnostic run: never the module ``proxy``, which prints the login of the proxy.
MOZ_LOG = "timestamp,sync,nsHttp:5,nsHostResolver:5,TRR:5"
WARM, COLD, OTHER = "WARM", "COLD", "OTHER"
#: What a home Firefox has on at its start and the lab's retail has off (``_proxy_lab.RETAIL_PREFS``).
HOME_START_PREFS = {"network.captive-portal-service.enabled": True, "network.connectivity-service.enabled": True}
#: The exit as the core measures it for a proxy that answered the exit echoes and tunnels every form: the common road of production, on which the engine resolves the name with its DoH through the proxy.
GEO = SessionGeo("America/New_York", dataclasses.replace(_lab_egress.an_exit(), forms=Forms(ACCEPTED, ACCEPTED, ACCEPTED)), latitude=40.7128, longitude=-74.0060, locale=decide_session_locale("en-US"))


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    import h2  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

    made = Lab(tmp_path_factory.mktemp("doh-warm"))
    yield made
    made.close()


@pytest.fixture(scope="module")
def trust_model(lab):
    """The files of a profile that trusts the CA of the lab, copied into the profile of every launch of ours."""
    return lab.trust_model()


@pytest.fixture(autouse=True)
def _hermetic_session(monkeypatch):
    """No egress lookup on the internet and no egress drift check through the proxy: this test is about the DoH connection, so the exit is declared."""
    monkeypatch.setattr("invisible_playwright.launcher.prepare_session_geo", lambda tz, proxy, locale, **_kw: GEO)
    monkeypatch.setattr(InvisiblePlaywright, "_assert_uscita_invariata", lambda self: None)
    monkeypatch.setattr("invisible_core._geo._http_get", _lab_egress.echoes_of(GEO.exit.v4))


# ------------------------------------------------------------------------------------------------------- the Firefox log
def _credential_forms() -> List[bytes]:
    """Every form in which the login of the cell can be written in a log: both parts, the Base64 of ``user:password`` (standard and URL-safe, with and without padding) and the URL form of each part."""
    pair = ("%s:%s" % (USER, PASSWORD)).encode("utf-8")
    forms = {USER, PASSWORD, urllib.parse.quote(USER, safe=""), urllib.parse.quote(PASSWORD, safe="")}
    for encoded in (base64.b64encode(pair).decode("ascii"), base64.urlsafe_b64encode(pair).decode("ascii")):
        forms.update((encoded, encoded.rstrip("=")))
    return sorted(form.encode("utf-8") for form in forms)


def _refuse_a_log_that_carries_the_login(directory: Path) -> None:
    """Search every file under ``directory`` for the login of the cell; on a hit delete every file and fail, never printing what was found."""
    files = sorted(path for path in directory.rglob("*") if path.is_file())
    needles = _credential_forms()
    if any(any(needle in path.read_bytes() for needle in needles) for path in files):
        for path in files:
            path.unlink()
        pytest.fail("the Firefox log carried a proxy credential: the log is deleted", pytrace=False)


@contextlib.contextmanager
def _firefox_log(monkeypatch, request, tmp_path: Path) -> Iterator[None]:
    """The Firefox log of the cell, only when the diagnostic option is on; checked for the login of the proxy when the browser inside the block has ended. With the option off there is no ``MOZ_LOG`` at all."""
    if not mozlog.diagnostic():
        monkeypatch.delenv("MOZ_LOG", raising=False)
        monkeypatch.delenv("MOZ_LOG_FILE", raising=False)
        yield
        return
    directory = Path(os.environ.get("DOH_WARM_REPORT_DIR") or tmp_path) / re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)
    directory.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MOZ_LOG", MOZ_LOG)
    monkeypatch.setenv("MOZ_LOG_FILE", str(directory / "firefox-%PID.log"))
    try:
        yield
    finally:
        _refuse_a_log_that_carries_the_login(directory)


# ------------------------------------------------------------------------------------------------------- the two browsers
def _start_proxy(lab: Lab, kind: str, name: str, udp: str, credentials: bool) -> lab_of.LabProxy:
    """A started lab proxy of ``kind`` that records into its own ``records``; with ``credentials`` it asks the login of the cell (``lab_of._start_proxy`` makes one that asks none)."""
    config = dsp.ProxyConfig(name=name, kind=lab_of.PROXY_KINDS[kind], host="127.0.0.1", udp=udp, user=USER if credentials else None, password=PASSWORD if credentials else None,
                             cert=str(lab.proxy_certificate[0]) if kind == "https" else None, key=str(lab.proxy_certificate[1]) if kind == "https" else None)
    proxy = lab_of.LabProxy(config, lab.resolve, lab.proxy_log.append)
    proxy.start()
    return proxy


@contextlib.contextmanager
def _ours_browser(lab: Lab, kind: str, model: Path, directory: Path) -> Iterator[Tuple[Any, lab_of.LabProxy, List[lab_of.LabProxy]]]:
    """Ours launched as the product launches it behind the lab proxy P1 of ``kind`` (the proxy is the core's, the provider is the FakeDoh's), as ``_proxy_lab._ours`` launches it: ``(browser, P1, proxies)``. ``proxies``
    is the list of proxies stopped after the browser ended: a case that starts another proxy appends it."""
    launch_proxy = lab_of._start_proxy(lab, kind, kind)
    proxies = [launch_proxy]
    try:
        profile = cells.copy_trust_model(model, directory / "profile-ours")
        session = EndingPlaywright(42, headless=True, proxy={"server": "%s://127.0.0.1:%d" % (kind, launch_proxy.port)}, humanize=False, show_cursor=False,
                                   extra_prefs=lab.provider_prefs(), binary_path=os.environ.get("INVPW_BINARY_PATH") or None, profile_dir=profile)
        with session as launched:
            root = launched.browser
            session._patch_new_context_defaults(root)
            yield root, launch_proxy, proxies
    finally:
        for proxy in proxies:
            proxy.stop()


# ------------------------------------------------------------------------------------------------------- what a case reads
def _doh_records(lab: Lab, proxy: lab_of.LabProxy) -> List[Dict[str, Any]]:
    """The records of ``proxy`` for the port of the DoH provider of the lab, in the order they were written."""
    return [r for r in list(proxy.records) if r.get("port") == lab.doh.port]


def _wait_for_a_doh_tunnel(lab: Lab, proxy: lab_of.LabProxy, since: float, pump: Callable[[], Any]) -> None:
    """Wait, at most ``GUARD_S``, for a DoH tunnel on ``proxy`` recorded at or after ``since``. When the deadline passes the cell goes on and judges what it finds."""
    wait_until(lambda: any(r["at"] >= since for r in _doh_records(lab, proxy)), GUARD_S, pump)


def _outcome(before: List[Dict[str, Any]], by_navigation: List[Dict[str, Any]]) -> str:
    if before and not by_navigation:
        return WARM
    if not before and by_navigation:
        return COLD
    return OTHER


def _records_text(records: List[Dict[str, Any]], t_nav: float) -> str:
    return "[%s]" % "; ".join("%s %s:%s %s at %+.3f s" % (r.get("command"), r.get("target"), r.get("port"), r.get("outcome"), r["at"] - t_nav) for r in records) if records else "no DoH record"


def _navigate_and_judge(lab: Lab, proxy: lab_of.LabProxy, since: float, goto: Callable[[str], Any], who: str, kind: str, ask_the_lookup: bool) -> None:
    """The first navigation of the context and the verdict. ``before`` are the DoH tunnels of ``proxy`` recorded from ``since`` until the navigation began, ``by_navigation`` those recorded from its beginning, once the page
    loaded. With ``ask_the_lookup`` the FakeDoh must have received a question for the host of the page, else the cell did not run the path it is about and the failure is the lab's."""
    url = lab.new_url()
    host = lab_of.host_of(url)
    error: Optional[str] = None
    t_nav = time.perf_counter()
    try:
        goto(url)
    except Exception as failure:      # the words of a browser that could not load the page are part of what the cell reads
        text = str(failure).strip()
        error = "%s: %s" % (type(failure).__name__, text.splitlines()[0] if text else "")
    records = _doh_records(lab, proxy)
    before = [r for r in records if since <= r["at"] < t_nav]
    by_navigation = [r for r in records if r["at"] >= t_nav]
    outcome = _outcome(before, by_navigation)
    asked = lab.doh.queries_for(host)
    detail = "%s behind the %s proxy that carries its road: %d DoH tunnel(s) before the first navigation, %d from its beginning to the load of the page; the FakeDoh received %d question(s) for %s; " \
             "the navigation said %s; records: %s" % (who, kind, len(before), len(by_navigation), len(asked), host, error or "nothing wrong", _records_text(records, t_nav))
    if ask_the_lookup and not asked:
        pytest.fail("LAB FAILURE, no finding about the DoH connection: the FakeDoh got no question for %s, so the navigation did not run the lookup the cell is about: %s" % (host, detail), pytrace=False)
    assert outcome == WARM, "the outcome is %s, not WARM (WARM: a DoH tunnel before the first navigation and none by it): %s" % (outcome, detail)


# ------------------------------------------------------------------------------------------------------- the cases
@pytest.mark.parametrize("kind", KINDS)
def test_a_context_with_a_proxy_of_its_own_finds_its_doh_connection_open(kind, lab, trust_model, tmp_path, monkeypatch, request):
    """Ours behind P1, a context made with a proxy P2 of its own (of the same kind, asking the login it is given, UDP refused as ``_proxy_lab._ours`` refuses it for the proxy of a context); a page is made and the cell
    waits for a DoH tunnel on P2. Measured on P2: its DoH tunnel is open before the first navigation and the navigation opens none."""
    with _firefox_log(monkeypatch, request, tmp_path), _ours_browser(lab, kind, trust_model, tmp_path) as (root, _launch_proxy, proxies):
        context_proxy = _start_proxy(lab, kind, kind + "-context", dsp.UDP_NONE, credentials=True)
        proxies.append(context_proxy)
        since = time.perf_counter()
        context = root.new_context(proxy={"server": "%s://127.0.0.1:%d" % (kind, context_proxy.port), "username": USER, "password": PASSWORD}, ignore_https_errors=True)
        page = context.new_page()
        _wait_for_a_doh_tunnel(lab, context_proxy, since, lambda: page.wait_for_timeout(50))
        _navigate_and_judge(lab, context_proxy, since, lambda url: page.goto(url, wait_until="load", timeout=45000), "ours, in a context with a proxy of its own", kind, ask_the_lookup=True)


@pytest.mark.parametrize("kind", KINDS)
def test_a_context_under_the_launch_proxy_finds_its_doh_connection_open(kind, lab, trust_model, tmp_path, monkeypatch, request):
    """Ours behind P1, a context made with no proxy of its own: its road is the launch proxy. The tunnels counted are those recorded on P1 since the context was made (the ones of the start of the browser are not the context's)."""
    with _firefox_log(monkeypatch, request, tmp_path), _ours_browser(lab, kind, trust_model, tmp_path) as (root, launch_proxy, _proxies):
        since = time.perf_counter()
        context = root.new_context(ignore_https_errors=True)
        page = context.new_page()
        _wait_for_a_doh_tunnel(lab, launch_proxy, since, lambda: page.wait_for_timeout(50))
        _navigate_and_judge(lab, launch_proxy, since, lambda url: page.goto(url, wait_until="load", timeout=45000), "ours, in a context under the launch proxy", kind, ask_the_lookup=True)


def _retail_behind_a_proxy(kind: str, lab: Lab, monkeypatch, request, tmp_path: Path, who: str, prefs: Dict[str, Any]) -> None:
    proxy = lab_of._start_proxy(lab, kind, kind)
    try:
        given = {**cells.retail_road_prefs({"kind": kind, "host": "127.0.0.1", "port": proxy.port}), **prefs}
        with _firefox_log(monkeypatch, request, tmp_path), lab_of._retail_driver(lab, prefs=given) as (driver, pause):
            _wait_for_a_doh_tunnel(lab, proxy, 0.0, pause)
            _navigate_and_judge(lab, proxy, 0.0, driver.goto, who, kind, ask_the_lookup=False)
    finally:
        proxy.stop()


@pytest.mark.parametrize("kind", KINDS)
def test_retail_behind_the_same_proxy_finds_its_doh_connection_open(kind, lab, tmp_path, monkeypatch, request):
    """Retail Firefox 159 behind a lab proxy of ``kind``, resolving by DoH (TRR mode 3) to the FakeDoh, started with the lab's retail preferences (the checks of the connectivity and of the captive portal off)."""
    _retail_behind_a_proxy(kind, lab, monkeypatch, request, tmp_path, "retail", {})


@pytest.mark.parametrize("kind", KINDS)
def test_retail_with_the_start_of_a_home_firefox_behind_the_same_proxy_finds_its_doh_connection_open(kind, lab, tmp_path, monkeypatch, request):
    """The same retail, with the connectivity check and the captive portal check on, as a home Firefox starts."""
    _retail_behind_a_proxy(kind, lab, monkeypatch, request, tmp_path, "retail with the start of a home Firefox", HOME_START_PREFS)
