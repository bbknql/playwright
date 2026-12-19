"""E2E: behind a proxy that asks for credentials, our browser sends the proxy no CONNECT without them where retail Firefox 159, behind the same double, sends none.

What a proxy sees. A proxy that asks for credentials (HTTP Basic, ``407``) answers a CONNECT that has no ``Proxy-Authorization`` with the demand, and the lab proxy writes that answer as a record with the outcome ``auth_failed``.
Retail Firefox sends a few such CONNECTs at the start of a session, before the first answer has taught it the credentials, and none after that (a study of the lab measured 3 for a session, all at the start). A client whose driver of
tunnels to the sites sends its CONNECTs with no ``Proxy-Authorization`` gets a ``407`` for every tunnel it drives, in every part of the visit, and not only at the start: a provider that counts the refused requests, or that
throttles a client that sends many, sees a client that retail is not. A client that sends such a CONNECT to a destination that is not a site (the DoH of the user, the question of the exit, a port 80, a service of the background, the
counter) is seen the same way. This test reads it from the proxy's side, and only from there: the page reads nothing of it.

The double. The lab proxy of ``_proxy_lab`` with credentials (``ProxyConfig.user`` and ``password`` of ``_dualstack_proxies``), HTTP and HTTPS (HTTP/1.1 CONNECT inside TLS). Each browser has an instance of its own, with the same
configuration. Every record of it carries ``seq``, from the first one: ``LabProxy.number_records`` is called BEFORE the browser starts (retail: before the launch of the driver; ours: through the ``routes`` of ``ours_tab``, which the
launch calls with the launch proxy before the browser exists), so the records of the birth are numbered too. The visit writes a ``MARK`` before each of its parts (``LabProxy.mark``). A record with no ``seq`` is a red of the lab
(``lab_problem``), never a record that is left out.

The visit. ``SEGMENTS`` parts, the same in both browsers: a ``MARK``, the page of a new top-level site (``Lab.new_top_level_url``, named once for both browsers), then a fetch of a new third-party name of the h2 site (``Lab.new_url``,
named once for both browsers), so that every part opens at least one tunnel to a name the browser has not seen. The test waits for the end of the fetch (an event, with a deadline that only ends a blocked run).

What is counted, in two places, and no CONNECT without credentials of ours escapes both.
  * The port of the h2 site, part by part, with the BIRTH as part 0 (the records before the first ``MARK``: the launch, and everything the browser sends before the visit): the CONNECTs the proxy answered ``auth_failed`` (``r`` for
    retail, ``o`` for ours) and the ones it served (``outcome`` ``ok``: it serves only a CONNECT that has the credentials, so a served one is the proof that they arrived).
  * Every other record the proxy answered ``auth_failed``, of any port, any host and any command (the DoH of the user, the echoes of the question of the exit, port 80, the counter, a service of the background), the birth
    included: the total of the session, and the destinations (``host:port``) that make it.

The verdict. The control first (``BrokenControl`` otherwise, no finding about ours): every record of retail has a ``seq``, every page of retail loaded and every fetch ended, ``r`` of the first part is at least 1 (the proxy did ask retail for
the credentials), and retail had a CONNECT served in every part. Then ours:
  1. at the port of the site, part by part, birth included: ``o[k] <= r[k]`` for ``k`` = 0..``SEGMENTS`` (retail has none after the first part, so ours has none there, and none more than retail at the birth), and a CONNECT served in every
     part 1..``SEGMENTS`` (a client that sends no CONNECT at all would also have no ``auth_failed``);
  2. everywhere else: the total of ours is at most the total of retail on the same records that are not of the site; and for a destination retail never contacts in this cell the limit of ours is 0: the DoH of the lab (its name,
     its bootstrap address and its port) and the echoes of the question of the exit (their names and addresses). Retail of this cell has no DoH (the proxy resolves the names) and is not given the echoes.
The message prints both vectors of the site port, the two totals of the other records, and the destinations of the CONNECTs without credentials. The number of CONNECTs without credentials at the start is not fixed: it depends on how many
connections a browser opens in parallel before the first answer, so ours may have as many as retail at the start and no more.

How retail is given the credentials. A retail user types them in the dialog the proxy's ``407`` opens, and Firefox may save them; the login manager then fills the dialog. This control saves the login of the proxy (origin
``moz-proxy://127.0.0.1:<port>``, the realm the proxy names) in the profile through chrome scope, and gives the profile ``signon.autologin.proxy`` true and ``signon.rememberSignons`` true. DECLARED DIFFERENCE OF THE CONTROL: the
default of ``signon.autologin.proxy`` is false (``modules/libpref/init/all.js:2974``, read from the browser at the run and asserted, ``LOGIN_JS``), and the pref only skips the dialog when a saved login is found
(``toolkit/components/passwordmgr/LoginManagerAuthPrompter.sys.mjs:683-692`` in ``promptAuth``, the branch that sets ``canAutologin``), as a click on its OK button does; the network is the same, a ``407`` and then the request with the
header. ``signon.rememberSignons`` is true, which is the default of retail (``all.js:2970``), and the recommended prefs of Marionette turn it off (``remote/shared/RecommendedPreferences.sys.mjs:429``). The road of retail is the one a
user's proxy settings write: ``network.proxy.*`` for the HTTP proxy, a PAC that names ``HTTPS host:port`` for the HTTPS one (``_dualstack_cells.retail_road_prefs``), no DoH (the proxy resolves the names).
stock-test: tests/test_connects_to_a_proxy_that_asks_for_credentials_are_as_retail_sends_them_e2e.py::test_connects_to_a_proxy_that_asks_for_credentials_carry_them_as_retail_sends_them
(the test that measures it: it reads the default of the pref from retail, ``LOGIN_JS``, and runs retail with the pref).

Every pref retail carries in this control, and which way each one moves the count of CONNECTs without credentials of retail. The profile of retail is ``_proxy_lab._retail_driver`` with ``native`` true and ``marionette_recommended`` true
(``_dualstack_cells.CellRetailSession``): ``_retail_reference.PROFILE_PREFS``, ``_proxy_lab.RETAIL_PREFS``, the prefs of the road and of the login (this module), and the prefs that Marionette applies on the default branch at the start
(``remote.prefs.recommended`` is true by default, ``all.js:3927``; ``RecommendedPreferences.sys.mjs``). Defaults are read in the source of Firefox 159 (``modules/libpref/init/all.js``, ``StaticPrefList.yaml``, ``browser/app/profile/firefox.js``).
  * The login: ``signon.autologin.proxy`` true (default false): the 407 is answered from the saved login with no dialog and no wait for a user, so retail learns the credentials at once and sends FEWER CONNECTs without them than a user
    who types them. ``signon.rememberSignons`` true (default true, ``all.js:2970``; Marionette would set false): no move. ``signon.autofillForms`` is false by Marionette (default true, ``all.js:2971``): it fills forms of pages and is
    not read by a proxy demand: no move.
  * The services of the background, off here and on in a retail user's Firefox: ``network.captive-portal-service.enabled`` false (``firefox.js:1492`` true), ``network.connectivity-service.enabled`` false (``all.js:3261`` true),
    ``security.OCSP.enabled`` 0 (``StaticPrefList.yaml:19089`` 1 on the desktop), ``browser.safebrowsing.downloads.remote.enabled`` false (``all.js:3383`` true), ``browser.region.network.url`` empty (``all.js:3092`` an address of
    Mozilla), ``browser.search.update`` false (``all.js:3459`` true), ``datareporting.policy.dataSubmissionEnabled`` false (``all.js:3741`` true), ``app.normandy.enabled`` false (``firefox.js:3093`` true),
    ``extensions.update.enabled`` false (``firefox.js:233`` true), ``app.update.auto`` false (``firefox.js:153`` true), and ``services.settings.server``, ``toolkit.telemetry.enabled`` and ``app.update.enabled`` off: each is a
    request of the browser to a server of Mozilla or of a certificate authority that goes through the proxy in a retail user's Firefox and is not sent here, so retail sends FEWER requests without credentials than a retail user.
    ``dom.security.https_first`` false (``StaticPrefList.yaml:5148`` true): no attempt of an https upgrade of a page of the lab, FEWER.
  * The first run: the start page and the pages of the first run and of an upgrade are off (``PROFILE_PREFS``: ``browser.startup.homepage`` about:blank, ``startup.homepage_welcome_url`` empty, ``browser.aboutwelcome.enabled``
    false, ``browser.startup.homepage_override.mstone`` ignore, ``toolkit.telemetry.reportingpolicy.firstRun`` false, ``datareporting.policy.dataSubmissionPolicyBypassNotification`` true, ``app.update.checkInstallTime`` false):
    FEWER.
  * What Marionette turns off on the default branch: ``app.normandy.api_url``, the lists of safe browsing, ``geo.provider.network.url``, ``dom.push.connection.enabled``, ``security.remote_settings.intermediates.enabled``,
    ``security.certerrors.mitm.priming.enabled``, ``browser.topsites.contile.enabled``, ``browser.urlbar.merino.*``, ``identity.fxaccounts.auth.uri``, ``toolkit.telemetry.server``, ``general.useragent.updates.enabled``,
    ``browser.discovery.enabled``, the URLs of the extensions: FEWER. The rest of its list (scrolling, timeouts, dialogs, the permission of the tests) does not reach the proxy.
  * No move: ``network.proxy.*`` and the PAC (the road a user's settings write), ``network.lna.enabled`` false (``StaticPrefList.yaml:15918`` true: it asks the page for a permission to reach a local network, no request to the
    proxy), ``layout.css.devPixelsPerPx``, ``marionette.port``, ``browser.shell.checkDefaultBrowser``, ``browser.tabs.warnOnClose``, ``browser.startup.windowsLaunchOnLogin.*``.
So every pref that moves the count moves it down: retail of this control sends fewer CONNECTs without credentials than the retail of a user, never more, and the limit for ours (retail's count) is stricter than a user's, not looser. A red of
ours here is never the pref of the control.

Ours is launched as the product launches it, with ``proxy={"server", "username", "password"}`` and the DoH provider of the lab.

The exit of ours is DISCOVERED through the double, never declared (the rule of the cells behind a proxy; the cell of the fake web does the same): the core asks where it leaves from, through the proxy, with the credentials it was given, and
the echoes of the lab answer (``_lab_echoes``: ``Echoes.served_by`` ends the CONNECTs to port 443 of every echo name and literal at the echoes, ``REQUESTS_CA_BUNDLE`` gives the core the authority of the echoes for the length of the session, both
done by ``ours_tab(echoes=...)`` before the launch). Nothing of the launch is replaced. The verdict of ours has one more part: the question of the exit went through the double and an echo answered it (``_dualstack_matrix.check_exit_asked``: a CONNECT to
port 443 served and a record of the echoes). Retail asks no such question and the control is not given the echoes.

What the questions of the exit do to the count. The core asks them while it launches: the probes are CONNECTs to port 443 (the echoes) and to port 80 (their twin), never to the port of the h2 site, which is chosen by the system at the start of the lab
and is none of those, so the vectors of the site port do not see them. They are in the birth: ``ours_tab`` is called here with ``start`` false (``_ours`` in ``tests/_proxy_lab.py`` takes the browser to the page of the lab only when ``start`` is true), so it returns after
the launch and before any page, and ``_visit`` writes its first ``MARK`` after that. They are numbered (``routes``), and a probe the proxy answered ``auth_failed`` is a record of the other kind: ours has no right to one, because retail of this
cell asks none (the limit of the echoes is 0). The check of the drift of the exit (``_assert_uscita_invariata``) runs when a context or a page is made, and the visit makes none.
"""
from __future__ import annotations

import bisect
import json
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import pytest

import _doh_servers
import _dualstack_cells as cells
import _dualstack_matrix as matrix
from _lab_echoes import _echoes
from _proxy_lab import FETCH_DEADLINE_S, Lab, _retail_driver, _start_proxy, ours_tab
from _stock_twin import BrokenControl
from _waits import wait_until

pytestmark = pytest.mark.e2e

#: The parts of the visit, each between two ``MARK`` records of the proxy. The birth (the records before the first ``MARK``) is part 0 of every vector, so a vector has ``SEGMENTS + 1`` numbers.
SEGMENTS = 4
BIRTH = 0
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


def is_site_connect(record: Mapping[str, Any], port: int) -> bool:
    """A CONNECT to ``port``, the port of the h2 site: the records the vectors of the parts count."""
    return record.get("command") == CONNECT and _port_of(record) == port


def count_with_birth(records: Sequence[Mapping[str, Any]], port: int, outcome: str) -> List[int]:
    """For the birth and each part of the visit (between the ``MARK`` records of the proxy, by ``seq``), how many CONNECTs to ``port`` the proxy answered with ``outcome``: index 0 is the birth (the records before the first
    ``MARK``), index ``k`` the part ``k``, and a record after the last ``MARK`` is in the last part. The list has one number for the birth and one for each ``MARK``. A record with no ``seq`` is counted in the birth here and is a
    red of the lab in the verdict (``lab_problem``): it is never left out."""
    marks = sorted(r["seq"] for r in records if r.get("command") == MARK and isinstance(r.get("seq"), int))
    counts = [0] * (len(marks) + 1)
    for record in records:
        if not is_site_connect(record, port) or record.get("outcome") != outcome:
            continue
        seq = record.get("seq")
        counts[bisect.bisect_left(marks, seq) if isinstance(seq, int) else 0] += 1
    return counts


def count_by_part(records: Sequence[Mapping[str, Any]], port: int, outcome: str) -> List[int]:
    """The parts of the visit alone, with no birth (``count_with_birth`` from index 1): what the verdict counted before the birth was judged."""
    return count_with_birth(records, port, outcome)[1:]


def destination(record: Mapping[str, Any]) -> str:
    """Where a record of the proxy was going: the ``authority`` of an HTTP/2 refusal, else ``host:port`` (``?`` for a host the proxy does not write), else the command (an ``AUTH`` of SOCKS5 has no destination)."""
    authority = record.get("authority")
    if isinstance(authority, str) and authority:
        return authority.lower()
    port = _port_of(record)
    if port is None:
        return str(record.get("command"))
    target = record.get("target")
    return "%s:%d" % (target.lower() if isinstance(target, str) and target else "?", port)


def split_destination(text: str) -> Tuple[str, Optional[int]]:
    """``(host, port)`` of a ``destination`` (the port is None when it has none; the brackets of an IPv6 literal are taken off)."""
    host, _, port = text.rpartition(":")
    if not host or not port.isdigit():
        return text, None
    return host.strip("[]"), int(port)


def other_unsigned(records: Sequence[Mapping[str, Any]], port: int) -> Dict[str, int]:
    """``{destination: n}`` of every record the proxy answered ``auth_failed`` that is not a CONNECT to ``port`` (any port, any host, any command), birth included."""
    found: Dict[str, int] = {}
    for record in records:
        if record.get("outcome") == AUTH_FAILED and not is_site_connect(record, port):
            key = destination(record)
            found[key] = found.get(key, 0) + 1
    return found


def read_arm(records: Sequence[Mapping[str, Any]], port: int, problems: List[str]) -> Dict[str, Any]:
    """What a proxy recorded for one browser: the vectors of the site port (birth first), the other records without credentials, and the records that have no ``seq``."""
    return {"unsigned": count_with_birth(records, port, AUTH_FAILED), "served": count_with_birth(records, port, SERVED), "other": other_unsigned(records, port),
            "unnumbered": sum(1 for r in records if not isinstance(r.get("seq"), int)), "problems": problems}


def lab_problem(arm: Mapping[str, Any]) -> Optional[str]:
    """A red of the lab, with no finding about ours: records of the proxy with no ``seq`` (None: every record is numbered). Without it a record cannot be put in the birth or in a part, and none is left out of the count."""
    unnumbered = arm.get("unnumbered", 0)
    if not unnumbered:
        return None
    return ("LAB RED, no finding about ours: the proxy wrote %d record(s) with no seq, so they belong to no part. Where: tests/_proxy_lab.py LabProxy.number_records, which must be called on the proxy before the browser starts "
            "(ours: the routes of ours_tab; retail: before the launch of the driver). How to fix: number the records before the first one is written" % unnumbered)


def part_name(part: int) -> str:
    return "birth" if part == BIRTH else "part %d" % part


def _destinations(other: Mapping[str, int]) -> str:
    return ", ".join("%s x%d" % (key, other[key]) for key in sorted(other)) or "none"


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
    return ("at the port of the site, without credentials: birth %s, parts %s; served: birth %s, parts %s; elsewhere, without credentials: total %d (%s)"
            % (arm["unsigned"][:1], arm["unsigned"][1:], arm["served"][:1], arm["served"][1:], sum(arm.get("other", {}).values()), _destinations(arm.get("other", {}))))


def control_problems(retail: Mapping[str, Any]) -> List[str]:
    """Why the retail run says nothing about ours (empty: it can be trusted)."""
    problems = list(retail["problems"])
    lab = lab_problem(retail)
    if lab:
        problems.append(lab)
    for name in ("unsigned", "served"):
        if len(retail[name]) != SEGMENTS + 1:
            problems.append("the proxy of retail recorded %d MARK records, %d are needed" % (len(retail[name]) - 1, SEGMENTS))
            return problems
    if retail["unsigned"][1] < 1:
        problems.append("the proxy never asked retail for the credentials in the first part (no CONNECT answered auth_failed): the double is not asking, or retail sent them before the first demand")
    for part, served in enumerate(retail["served"][1:], 1):
        if served < 1:
            problems.append("retail had no CONNECT served in part %d: its credentials did not arrive or its tunnel did not open" % part)
    return problems


def other_problems(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """Where a record of ours without credentials is to a destination that is not the site and retail does not have it: a destination retail never contacts in this cell (``ours["forbidden"]``: ``hosts`` and ``ports``, the limit
    of ours is 0), and the total of the session, which is at most the total of retail."""
    found: List[str] = []
    mine, theirs = ours.get("other", {}), retail.get("other", {})
    forbidden = ours.get("forbidden", {})
    hosts, ports = {h.lower() for h in forbidden.get("hosts", ())}, set(forbidden.get("ports", ()))
    blocked = {key: n for key, n in mine.items() if split_destination(key)[0] in hosts or split_destination(key)[1] in ports}
    if blocked:
        found.append("%d CONNECT(s) without credentials to the DoH of the lab or to the echoes of the exit (%s): retail of this cell contacts none of them, the limit is 0" % (sum(blocked.values()), _destinations(blocked)))
    if sum(mine.values()) > sum(theirs.values()):
        found.append("%d request(s) without credentials to destinations that are not the site (any port, any host, birth included): %s; retail sent %d" % (sum(mine.values()), _destinations(mine), sum(theirs.values())))
    return found


def ours_problems(ours: Mapping[str, Any], retail: Mapping[str, Any]) -> List[str]:
    """Why ours is red against a retail run that can be trusted (empty: it is not)."""
    problems = list(ours["problems"])
    if ours.get("exit"):
        problems.append(ours["exit"])
    lab = lab_problem(ours)
    if lab:
        return problems + [lab]
    if len(ours["unsigned"]) != SEGMENTS + 1 or len(ours["served"]) != SEGMENTS + 1:
        return problems + ["the proxy of ours recorded %d MARK records, %d are needed" % (len(ours["unsigned"]) - 1, SEGMENTS)]
    for part, (o, r, served) in enumerate(zip(ours["unsigned"], retail["unsigned"], ours["served"])):
        if o > r:
            problems.append("%s: %d CONNECT(s) without credentials sent to the proxy, retail sent %d" % (part_name(part), o, r))
        if part != BIRTH and served < 1:
            problems.append("part %d: no CONNECT served to the site (the proxy serves only a CONNECT that has the credentials)" % part)
    return problems + other_problems(ours, retail)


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
    return read_arm(proxy.records, lab.h2_site.port, problems)


def number_the_birth(proxy: Any) -> None:
    """Numbers the records of the launch proxy of ours from the first one: ``ours_tab`` calls it (``routes``) before the browser exists."""
    proxy.number_records()


def forbidden_destinations(lab: Lab, echoes: Any) -> Dict[str, List[Any]]:
    """What ours has no right to contact without credentials, because retail of this cell contacts none of it: the DoH of the lab (its name, its bootstrap address, its port) and the echoes of the question of the exit."""
    hosts = sorted({_doh_servers.DOH_HOST, _doh_servers.DOH_BOOTSTRAP} | set(echoes.hosts) | set(echoes.literals))
    return {"hosts": hosts, "ports": [lab.doh.port]}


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
        with ours_tab(lab, kind, trust_model, directory, credentials=(USER, PASSWORD), echoes=echoes, routes=number_the_birth) as (evaluate, pause, goto, proxy):
            problems = _visit(evaluate, pause, goto, proxy, tops, thirds)
            arm = _read(proxy, lab, problems)
            arm["exit"] = exit_problem(list(proxy.records), list(echoes.records), list(echoes.failures))
            arm["forbidden"] = forbidden_destinations(lab, echoes)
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
    """Behind a ``kind`` proxy that asks for credentials, ours sends no more CONNECTs without credentials than retail does: at the port of the site in the birth and in every part of a visit of several sites (none, after the first part),
    to any other destination in the whole session (the DoH of the lab and the echoes: none), and it has a tunnel served in every part; and the question of its exit went through the proxy and an echo answered it (``exit_problem``).

    The control first (``BrokenControl`` otherwise): retail loads every page, every record of the proxy has a ``seq``, the proxy asked retail for the credentials in the first part, and retail had a tunnel served in every part. On an engine whose
    driver of tunnels sends its CONNECTs with no ``Proxy-Authorization``, ``o[k]`` is above ``r[k] = 0`` in a part after the first; on one that sends the DoH or the question of the exit without them, the record is in the birth and is
    above the limit of the other records."""
    tops, thirds = names
    retail = _retail_arm(lab, kind, tops, thirds)
    broken = control_problems(retail)
    if broken:
        raise BrokenControl("BROKEN CONTROL, no finding about ours: retail Firefox 159 behind the %s proxy that asks for credentials: %s (%s)" % (kind, "; ".join(broken), _vectors(retail)))
    ours = _ours_arm(lab, kind, trust_model, tmp_path, tops, thirds)
    red = ours_problems(ours, retail)
    print("CONNECTs to the sites behind the %s proxy that asks for credentials, by part of the visit:\n  retail: %s\n  ours:   %s" % (kind, _vectors(retail), _vectors(ours)))
    assert not red, "behind the %s proxy that asks for credentials ours is not as retail: %s.\n  retail: %s\n  ours:   %s" % (kind, "; ".join(red), _vectors(retail), _vectors(ours))
