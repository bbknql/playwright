"""E2E: behind a proxy that asks for credentials, our browser sends the proxy no CONNECT without them where retail Firefox 159, behind the same double, sends none.

What a proxy sees. A proxy that asks for credentials (HTTP Basic, ``407``) answers a CONNECT that has no ``Proxy-Authorization`` with the demand, and the lab proxy writes that answer as a record with the outcome ``auth_failed``.
Retail Firefox sends a few such CONNECTs at the start of a session, before the first answer has taught it the credentials, and none after that (a study of the lab measured 3 for a session, all at the start). A client whose driver of
tunnels to the sites sends its CONNECTs with no ``Proxy-Authorization`` gets a ``407`` for every tunnel it drives, in every part of the visit, and not only at the start: a provider that counts the refused requests, or that
throttles a client that sends many, sees a client that retail is not. This test reads it from the proxy's side, and only from there: the page reads nothing of it.

The double. The lab proxy of ``_proxy_lab`` with credentials (``ProxyConfig.user`` and ``password`` of ``_dualstack_proxies``), HTTP and HTTPS (HTTP/1.1 CONNECT inside TLS). Each browser has an instance of its own, with the same
configuration; every record of it carries ``seq`` and the visit writes a ``MARK`` before each of its parts (``LabProxy.number_records`` and ``mark``).

The visit. ``SEGMENTS`` parts, the same in both browsers: a ``MARK``, the page of a new top-level site (``Lab.new_top_level_url``, named once for both browsers), then a fetch of a new third-party name of the h2 site (``Lab.new_url``,
named once for both browsers), so that every part opens at least one tunnel to a name the browser has not seen. The test waits for the end of the fetch (an event, with a deadline that only ends a blocked run).

What is counted. For each part, the CONNECTs to the port of the h2 site that the proxy answered ``auth_failed`` (``r`` for retail, ``o`` for ours) and the CONNECTs it served (``outcome`` ``ok``: it serves only a CONNECT that has the
credentials, so a served one is the proof that they arrived). The tunnels to the lab's DoH server and the probes of the exit are on other ports and are not counted (retail has no DoH in this test, and the exit is declared).

The verdict. The control first (``BrokenControl`` otherwise, no finding about ours): every page of retail loaded and every fetch ended, ``r`` of the first part is at least 1 (the proxy did ask retail for the credentials), and retail
had a CONNECT served in every part. Then ours, part by part: ``o[k] <= r[k]`` for every part (retail has none after the first, so ours has none there), and a CONNECT served in every part (a client that sends no CONNECT
at all would also have no ``auth_failed``). The message prints both vectors. The number of CONNECTs without credentials at the start is not fixed: it depends on how many connections a browser opens in parallel before the
first answer, so ours may have as many as retail at the start and no more.

How retail is given the credentials. A retail user types them in the dialog the proxy's ``407`` opens, and Firefox may save them; the login manager then fills the dialog. This control saves the login of the proxy (origin
``moz-proxy://127.0.0.1:<port>``, the realm the proxy names) in the profile through chrome scope, and gives the profile ``signon.autologin.proxy`` true and ``signon.rememberSignons`` true. DECLARED DIFFERENCE OF THE CONTROL: the
default of ``signon.autologin.proxy`` is false (read from the browser at the run and asserted, ``LOGIN_JS``), and the pref only skips the dialog when a saved login is found (``LoginManagerAuthPrompter.sys.mjs`` ``promptAuth``,
the branch that sets ``canAutologin``), as a click on its OK button does; the network is the same, a ``407`` and then the request with the header. ``signon.rememberSignons`` is true, which is the default of retail, and the
recommended prefs of Marionette turn it off. The road of retail is the one a user's proxy settings write: ``network.proxy.*`` for the HTTP proxy, a PAC that names ``HTTPS host:port`` for the HTTPS one
(``_dualstack_cells.retail_road_prefs``), no DoH (the proxy resolves the names). stock-test: tests/test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e.py::test_connects_to_a_proxy_that_asks_for_credentials_carry_them_as_retail_sends_them
(the test that measures it: it reads the default of the pref from retail, ``LOGIN_JS``, and runs retail with the pref).

Ours is launched as the product launches it, with ``proxy={"server", "username", "password"}`` and the DoH provider of the lab.

The exit of ours is DISCOVERED through the double, never declared (the rule of the cells behind a proxy; the cell of the fake web does the same): the core asks where it leaves from, through the proxy, with the credentials it was given, and
the echoes of the lab answer (``_lab_echoes``: ``Echoes.served_by`` ends the CONNECTs to port 443 of every echo name and literal at the echoes, ``REQUESTS_CA_BUNDLE`` gives the core the authority of the echoes for the length of the session, both
done by ``ours_tab(echoes=...)`` before the launch). Nothing of the launch is replaced. The verdict of ours has one more part: the question of the exit went through the double and an echo answered it (``_dualstack_matrix.check_exit_asked``: a CONNECT to
port 443 served and a record of the echoes). Retail asks no such question and the control is not given the echoes.

What the questions of the exit do to the count. The core asks them while it launches: the probes are CONNECTs to port 443 (the echoes) and to port 80 (their twin), never to the port of the h2 site, which is chosen by the system at the start of the lab
and is none of those, and ``count_by_part`` reads only that port. They come before the first ``MARK`` too: ``ours_tab`` returns after the launch and the first page of the session, ``_visit`` writes its first ``MARK`` after that, and the
records written before ``number_records`` have no ``seq`` and belong to no part. The check of the drift of the exit (``_assert_uscita_invariata``) runs when a context or a page is made, and the visit makes none. So the CONNECTs without
credentials and the CONNECTs served that the parts count are the same as with the exit declared.
"""
from __future__ import annotations

import bisect
import json
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import pytest

import _dualstack_cells as cells
import _dualstack_matrix as matrix
from _lab_echoes import _echoes
from _proxy_lab import FETCH_DEADLINE_S, Lab, _retail_driver, _start_proxy, ours_tab
from _stock_twin import BrokenControl
from _waits import wait_until

pytestmark = pytest.mark.e2e

#: The parts of the visit, each between two ``MARK`` records of the proxy.
SEGMENTS = 4
#: The credentials of the double, made up for the lab and the same in every run.
USER = "lab_proxy_user"
PASSWORD = "lab_proxy_pw_42"
#: The realm the lab proxy names in its demand (``_dualstack_proxies``, the ``Proxy-Authenticate`` header of the 407).
REALM = "lab"
CONNECT = "CONNECT"
#: The port the lab answers the echoes of the core on (``_dualstack_services.HTTPS_PORT``): the question of the exit is a CONNECT to it.
ECHO_PORT = 443
AUTH_FAILED = "auth_failed"
SERVED = "ok"
MARK = "MARK"

#: Saves the login of the proxy in the profile, as a user who let Firefox remember it, and reads the default of the pref that skips the dialog.
LOGIN_JS = """
const [origin, realm, user, password] = arguments;
const info = Cc["@mozilla.org/login-manager/loginInfo;1"].createInstance(Ci.nsILoginInfo);
info.init(origin, null, realm, user, password, "", "");
Services.logins.addLogin(info);
return JSON.stringify({
  autologinDefault: Services.prefs.getDefaultBranch("").getBoolPref("signon.autologin.proxy"),
  autologin: Services.prefs.getBoolPref("signon.autologin.proxy"),
  remember: Services.prefs.getBoolPref("signon.rememberSignons"),
});
"""


# ------------------------------------------------------------------------------------------------------- what the proxy recorded
def mark_name(part: int) -> str:
    return "visit-%d" % part


def _port_of(record: Mapping[str, Any]) -> Optional[int]:
    """The port a record names: its ``port``, or the one of its ``authority`` (the HTTP/2 refusal of the lab proxy has only that)."""
    port = record.get("port")
    if isinstance(port, int) and not isinstance(port, bool):
        return port
    authority = record.get("authority")
    if isinstance(authority, str) and ":" in authority:
        text = authority.rsplit(":", 1)[1]
        return int(text) if text.isdigit() else None
    return None


def count_by_part(records: Sequence[Mapping[str, Any]], port: int, outcome: str) -> List[int]:
    """For each part of the visit (between the ``MARK`` records of the proxy, by ``seq``), how many CONNECTs to ``port`` the proxy answered with ``outcome``. A record before the first ``MARK`` (the birth) belongs to no part, and a
    record after the last one is in the last part. The list has one number for each ``MARK``."""
    marks = sorted(r["seq"] for r in records if r.get("command") == MARK and isinstance(r.get("seq"), int))
    counts = [0] * (len(marks) + 1)
    for record in records:
        if record.get("command") != CONNECT or record.get("outcome") != outcome or _port_of(record) != port:
            continue
        seq = record.get("seq")
        counts[bisect.bisect_left(marks, seq) if isinstance(seq, int) else 0] += 1
    return counts[1:]


def exit_problem(proxy_records: Sequence[Mapping[str, Any]], echo_records: Sequence[Mapping[str, Any]], echo_failures: Sequence[str]) -> Optional[str]:
    """Why the question of the exit of ours did not go through the double and was not answered by an echo (None: it did). Where, what, how to correct."""
    unasked = matrix.check_exit_asked(list(proxy_records), list(echo_records))
    if unasked is None:
        return None
    return ("ours did not discover its exit through the proxy that asks for credentials. Where: the records of the proxy of the leg of ours (the CONNECTs to port 443) and the records of the echoes of the lab "
            "(tests/_dualstack_matrix.py check_exit_asked; the echoes could not serve: %s). What: %s (the proxy recorded %d CONNECT(s) to port 443 and the echoes %d question(s)). How to fix: read what the proxy did with the CONNECTs "
            "to port 443 of the echo names and literals (it serves one that carries the credentials) and correct the part of ours that asks; the question of the exit is never declared in this cell"
            % (list(echo_failures) or "none", unasked.signature, sum(1 for r in proxy_records if r.get("command") == CONNECT and r.get("port") == ECHO_PORT), len(echo_records)))


def _vectors(arm: Mapping[str, Any]) -> str:
    return "without credentials by part %s, served by part %s" % (arm["unsigned"], arm["served"])


def control_problems(retail: Mapping[str, Any]) -> List[str]:
    """Why the retail run says nothing about ours (empty: it can be trusted)."""
    problems = list(retail["problems"])
    for name in ("unsigned", "served"):
        if len(retail[name]) != SEGMENTS:
            problems.append("the proxy of retail recorded %d MARK records, %d are needed" % (len(retail[name]), SEGMENTS))
            return problems
    if retail["unsigned"][0] < 1:
        problems.append("the proxy never asked retail for the credentials in the first part (no CONNECT answered auth_failed): the double is not asking, or retail sent them before the first demand")
    for part, served in enumerate(retail["served"], 1):
        if served < 1:
            problems.append("retail had no CONNECT served in part %d: its credentials did not arrive or its tunnel did not open" % part)
    return problems


def ours_problems(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """Why ours is red against a retail run that can be trusted (empty: it is not)."""
    problems = list(ours["problems"])
    if ours.get("exit"):
        problems.append(ours["exit"])
    if len(ours["unsigned"]) != SEGMENTS or len(ours["served"]) != SEGMENTS:
        return problems + ["the proxy of ours recorded %d MARK records, %d are needed" % (len(ours["unsigned"]), SEGMENTS)]
    for part, (o, r, served) in enumerate(zip(ours["unsigned"], retail["unsigned"], ours["served"]), 1):
        if o > r:
            problems.append("part %d: %d CONNECT(s) without credentials sent to the proxy, retail sent %d" % (part, o, r))
        if served < 1:
            problems.append("part %d: no CONNECT served to the site (the proxy serves only a CONNECT that has the credentials)" % part)
    return problems


# ------------------------------------------------------------------------------------------------------- the visit
def _visit(evaluate: Any, pause: Any, goto: Any, proxy: Any, tops: Sequence[str], thirds: Sequence[str]) -> List[str]:
    """The parts of the visit in one browser; returns what went wrong (a page that did not load, a fetch that failed). Fails the test when a fetch does not end within the deadline."""
    problems: List[str] = []
    for part, (top, third) in enumerate(zip(tops, thirds), 1):
        proxy.mark(mark_name(part))
        goto(top)
        if evaluate("typeof window.__visit") != "function":
            problems.append("part %d: the page %s did not load" % (part, top))
            continue
        evaluate("window.__visit(%s)" % json.dumps(third))
        seen: List[Any] = []

        def done(third: str = third, seen: List[Any] = seen) -> bool:
            seen[:] = [evaluate("window.__read(%s)" % json.dumps(third))]
            return seen[0] is not None

        if not wait_until(done, FETCH_DEADLINE_S, pause):
            pytest.fail("the fetch of %s from the page %s did not end within %s s" % (third, top, FETCH_DEADLINE_S), pytrace=False)
        if "error" in seen[0]:
            problems.append("part %d: the fetch of %s failed: %s" % (part, third, seen[0]["error"]))
    return problems


def _read(proxy: Any, lab: Lab, problems: List[str]) -> Dict[str, Any]:
    port = lab.h2_site.port
    return {"unsigned": count_by_part(proxy.records, port, AUTH_FAILED), "served": count_by_part(proxy.records, port, SERVED), "problems": problems}


def _retail_arm(lab: Lab, kind: str, tops: Sequence[str], thirds: Sequence[str]) -> Dict[str, Any]:
    proxy = _start_proxy(lab, kind, "retail-" + kind, credentials=(USER, PASSWORD))
    try:
        proxy.number_records()
        prefs = dict(cells.retail_road_prefs({"kind": kind, "host": "127.0.0.1", "port": proxy.port}), **{"signon.autologin.proxy": True, "signon.rememberSignons": True})
        with _retail_driver(lab, native=True, prefs=prefs) as (driver, pause):
            premise = driver.chrome.script(LOGIN_JS, ("moz-proxy://127.0.0.1:%d" % proxy.port, REALM, USER, PASSWORD))
            if premise["autologinDefault"] is not False:
                raise BrokenControl("BROKEN CONTROL, no finding about ours: the default of signon.autologin.proxy of retail Firefox 159 is %r, the control declares it false" % (premise["autologinDefault"],))
            if premise["autologin"] is not True or premise["remember"] is not True:
                raise BrokenControl("BROKEN CONTROL, no finding about ours: the profile of retail was not given the login prefs of the control (read %r)" % (premise,))
            problems = _visit(driver.eval, pause, driver.goto, proxy, tops, thirds)
            return _read(proxy, lab, problems)
    finally:
        proxy.stop()


def _ours_arm(lab: Lab, kind: str, trust_model: Any, directory: Any, tops: Sequence[str], thirds: Sequence[str]) -> Dict[str, Any]:
    with _echoes(lab) as echoes:
        with ours_tab(lab, kind, trust_model, directory, credentials=(USER, PASSWORD), echoes=echoes) as (evaluate, pause, goto, proxy):
            proxy.number_records()
            problems = _visit(evaluate, pause, goto, proxy, tops, thirds)
            arm = _read(proxy, lab, problems)
            arm["exit"] = exit_problem(list(proxy.records), list(echoes.records), list(echoes.failures))
            return arm


# ------------------------------------------------------------------------------------------------------- fixtures
@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    import h2  # noqa: F401 - the dev extra installs it: a missing one is a failure, never a skip

    made = Lab(tmp_path_factory.mktemp("proxy-credentials"))
    yield made
    made.close()


@pytest.fixture(scope="module")
def trust_model(lab):
    """The files of a profile that trusts the CA of the lab (``Lab.trust_model``) and copied into the profile of every launch of ours."""
    return lab.trust_model()


@pytest.fixture(scope="module")
def names(lab) -> Tuple[List[str], List[str]]:
    """The pages and the third-party names of the visit, made once: both browsers visit the same ones."""
    return [lab.new_top_level_url() for _ in range(SEGMENTS)], [lab.new_url(lab.h2_site.port) for _ in range(SEGMENTS)]


# ============================================================================================================ tests
@pytest.mark.parametrize("kind", ("http", "https"))
def test_connects_to_a_proxy_that_asks_for_credentials_carry_them_as_retail_sends_them(kind, lab, trust_model, names, tmp_path):
    """Behind a ``kind`` proxy that asks for credentials, in every part of a visit of several sites ours sends no more CONNECTs without credentials than retail does (none, after the first part), and has a tunnel served in every part; and the question of its exit went through the proxy and an echo answered it (``exit_problem``).

    The control first (``BrokenControl`` otherwise): retail loads every page, the proxy asked it for the credentials in the first part, and retail had a tunnel served in every part. On an engine whose driver of tunnels sends its
    CONNECTs with no ``Proxy-Authorization``, ``o[k]`` is above ``r[k] = 0`` in a part after the first."""
    tops, thirds = names
    retail = _retail_arm(lab, kind, tops, thirds)
    broken = control_problems(retail)
    if broken:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159 behind the %s proxy that asks for credentials: %s (%s)" % (kind, "; ".join(broken), _vectors(retail)))
    ours = _ours_arm(lab, kind, trust_model, tmp_path, tops, thirds)
    red = ours_problems(ours, retail)
    print("CONNECTs to the sites behind the %s proxy that asks for credentials, by part of the visit:\n  retail: %s\n  ours:   %s" % (kind, _vectors(retail), _vectors(ours)))
    assert not red, "behind the %s proxy that asks for credentials ours is not as retail: %s.\n  retail: %s\n  ours:   %s" % (kind, "; ".join(red), _vectors(retail), _vectors(ours))
