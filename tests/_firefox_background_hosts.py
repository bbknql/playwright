"""The hosts of the codec chain and of the remote settings of Firefox, read from the binary under test: the ONE reader of them.

A retail Firefox that has a proxy sends the services of the codec chain (the update service of the codecs and the sources of the codecs) and the remote settings through that proxy, by the NAME of the host (a capture of retail
Firefox 159 behind a SOCKS5 proxy shows it). Which hosts they are is written in the browser itself, in three places, and a test that needs the list reads them from the binary under test and never copies them (a table by hand is a copy
that goes old with the next version):

* the string values of the ``pref(...)`` lines whose NAME starts with ``media.gmp-manager.`` (``media.gmp-manager.url``, ``media.gmp-manager.chromium-update-url``) of ``greprefs.js`` in ``<dir>/omni.ja``
  (``modules/libpref/init/all.js`` of Mozilla's tree) and of ``defaults/preferences/*.js`` in ``<dir>/browser/omni.ja`` (``browser/app/profile/firefox.js``);
* the files ``chrome/toolkit/content/global/gmp-sources/*.json`` in ``<dir>/omni.ja`` (``toolkit/content/gmp-sources/``, where the codecs come from);
* the constant ``REMOTE_SETTINGS_SERVER_URL`` (the build writes it as ``REMOTE_SETTINGS_SERVER_URLS``, a list) of ``modules/AppConstants.sys.mjs`` in ``<dir>/omni.ja`` (``toolkit/modules/AppConstants.sys.mjs``).

The host of every http or https address found there is a host of the set, in lower case; an address with a placeholder in its host (``%LOCALE%``) or an IP literal is not a name and is left out. A place that is not in the binary, or that gives no
address (the prefs named ``media.gmp-manager.*`` included), is an error that says which: the build changed and this reader must be updated, never a smaller set in silence. The jars are read with the core's reader
(``invisible_core.jar.open_jar``), because ``zipfile`` refuses the optimized omni.ja of a PGO build, as ``_launch_counter_address`` does.

Two more readers give the hosts of the other background services that a capture of retail Firefox 159.0.1 (a long session with the default prefs of the browser, behind a proxy; study capture of 2026-12-19) shows retail sends through the
proxy by name: ``measured_background_hosts`` (the hosts of the values of the prefs named in ``MEASURED_PREFS``: the location, the ads, the push, the telemetry, the OHTTP gateway, normandy, safe browsing and the add-ons services) and
``portal_detection_hosts`` (the host of ``captivedetect.canonicalURL``). The prefs are named, each with its service in a comment, and the host is read from the value in the binary under test, ``http``, ``https``, ``ws`` and ``wss`` addresses
alike; a pref that is not in the binary, or whose value gives no host, is an error that names it.
"""
from __future__ import annotations

import ipaddress
import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple
from urllib.parse import urlsplit

from invisible_core.jar import open_jar

#: A pref line of Mozilla's prefs files with a string value: ``pref("name", "value")`` (and ``sticky_pref``), the value in double or single quotes.
_PREF_STRING = re.compile(r"""(?:sticky_)?pref\(\s*(?:"([^"\n]*)"|'([^'\n]*)')\s*,\s*(?:"([^"\n]*)"|'([^'\n]*)')\s*\)""")
#: An http or https address in a text, up to the first quote, space, bracket or backslash.
_ADDRESS = re.compile(r"""https?://[^\s"'<>\\)\]]+""", re.IGNORECASE)
#: The constant of the remote settings server, as the source of the module writes it (a name, a colon, the value), up to the next constant.
_REMOTE_SETTINGS = re.compile(r"^\s*REMOTE_SETTINGS_SERVER_URL\w*\s*:(.*?)(?=^\s*[A-Z][A-Z0-9_]*\s*:)", re.MULTILINE | re.DOTALL)

GREPREFS = "greprefs.js"
BROWSER_PREFS = "defaults/preferences/"
GMP_SOURCES = "chrome/toolkit/content/global/gmp-sources/"
APP_CONSTANTS = "modules/AppConstants.sys.mjs"
#: The name the prefs of the update service of the codecs start with (``media.gmp-manager.url``, ``media.gmp-manager.chromium-update-url``).
GMP_MANAGER_PREFIX = "media.gmp-manager."


def _is_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _hosts_of(addresses: Iterable[str]) -> Set[str]:
    hosts: Set[str] = set()
    for address in addresses:
        try:
            host = urlsplit(address).hostname
        except ValueError:
            continue
        if host and "%" not in host and "." in host and not _is_address(host):
            hosts.add(host.lower())
    return hosts


def _members(jar: object, prefix: str, suffix: str, where: Path) -> List[str]:
    found = sorted(name for name in jar.names() if name.startswith(prefix) and name.endswith(suffix))      # type: ignore[attr-defined]
    if not found:
        raise AssertionError("%s has no member %s*%s: the build changed, update tests/_firefox_background_hosts.py" % (where, prefix, suffix))
    return found


def _string_prefs(text: str) -> List[Tuple[str, str]]:
    """``(name, value)`` of every pref line with a string value."""
    return [(first or second, third or fourth) for first, second, third, fourth in _PREF_STRING.findall(text)]


class _Build:
    """What the jars of the binary under test say: the string prefs of ``greprefs.js`` and of ``browser/defaults/preferences/*.js`` (``(name, value)``), the hosts of the sources of the codecs and of the remote settings server, and the paths for the messages."""

    def __init__(self, firefox_binary: object) -> None:
        directory = Path(str(firefox_binary)).resolve().parent
        self.omni, self.browser_omni = directory / "omni.ja", directory / "browser" / "omni.ja"
        for jar_path in (self.omni, self.browser_omni):
            if not jar_path.is_file():
                raise AssertionError("%s does not exist: the codec and remote settings hosts are read from the omni.ja of the binary under test" % jar_path)
        toolkit, browser = open_jar(self.omni), open_jar(self.browser_omni)
        if GREPREFS not in toolkit:
            raise AssertionError("%s has no member %s: the build changed, update tests/_firefox_background_hosts.py" % (self.omni, GREPREFS))
        self.greprefs = _string_prefs(toolkit.read(GREPREFS).decode("utf-8", "replace"))
        self.browser_prefs = [pair for name in _members(browser, BROWSER_PREFS, ".js", self.browser_omni) for pair in _string_prefs(browser.read(name).decode("utf-8", "replace"))]
        self.gmp = _hosts_of(address for name in _members(toolkit, GMP_SOURCES, ".json", self.omni) for address in _ADDRESS.findall(toolkit.read(name).decode("utf-8", "replace")))
        if APP_CONSTANTS not in toolkit:
            raise AssertionError("%s has no member %s: the build changed, update tests/_firefox_background_hosts.py" % (self.omni, APP_CONSTANTS))
        constant = _REMOTE_SETTINGS.search(toolkit.read(APP_CONSTANTS).decode("utf-8", "replace"))
        self.settings = _hosts_of(_ADDRESS.findall(constant.group(1))) if constant else set()


def _need(source: str, found: Set[str]) -> Set[str]:
    if not found:
        raise AssertionError("%s give no address of http or https: the build changed, update tests/_firefox_background_hosts.py" % source)
    return found


def _gmp_and_settings(build: _Build) -> Set[str]:
    return (_need("the files of %s in %s" % (GMP_SOURCES, build.omni), build.gmp)
            | _need("the constant REMOTE_SETTINGS_SERVER_URL of %s in %s" % (APP_CONSTANTS, build.omni), build.settings))


def codec_and_settings_hosts(firefox_binary: object) -> List[str]:
    """The hosts of the codec chain and of the remote settings of the binary under test, sorted: the string prefs whose name starts with ``media.gmp-manager.`` (``greprefs.js`` and ``browser/defaults/preferences/*.js``: the update service of
    the codecs and its second source), the sources of the codecs (``gmp-sources/*.json``) and the remote settings server. A source that gives no address is an error that names it, and so is the absence of any ``media.gmp-manager.*`` pref with an address."""
    build = _Build(firefox_binary)
    values = _values_by_name(build)
    named = set().union(*[_pref_hosts(name, found) for name, found in values.items() if name.startswith(GMP_MANAGER_PREFIX)])
    hosts = _need("the string prefs named %s* of %s and of %s*.js" % (GMP_MANAGER_PREFIX, GREPREFS, BROWSER_PREFS), named)
    return sorted(hosts | _gmp_and_settings(build))


#: The prefs whose value is the address of a background service that a capture of retail Firefox 159.0.1 shows retail sends through the proxy by name (a long session with the default prefs of the browser, behind an HTTP proxy; study capture of
#: 2026-12-19). Each name is a pref of ``greprefs.js`` or of ``browser/defaults/preferences/*.js``; the host is read from its value in the binary under test.
MEASURED_PREFS = (
    "browser.region.network.url",                                              # the location service
    "browser.newtabpage.activity-stream.unifiedAds.endpoint",                  # the ads of the new tab page
    "dom.push.serverURL",                                                      # the push service (the value is a wss:// address)
    "toolkit.telemetry.server",                                                # the telemetry
    "browser.newtabpage.activity-stream.discoverystream.ohttp.configURL",      # the OHTTP gateway of the new tab page
    "app.normandy.api_url",                                                    # normandy
    "browser.safebrowsing.provider.google5.updateURL",                         # safe browsing v5 (hashLists:batchGet)
    "extensions.getAddons.get.url",                                            # the add-ons service (services.addons): the capture gives the host only
)
#: The pref whose value is the address of the captive portal detection: retail sends it as a GET over HTTP on port 80 (286 GETs in the capture).
PORTAL_DETECTION_PREF = "captivedetect.canonicalURL"
#: The schemes of the addresses of these prefs: the push service is a WebSocket address.
_SCHEMES = ("http", "https", "ws", "wss")
#: An address of one of ``_SCHEMES`` in a text: a value that has more than one is a list of addresses, and a list is not one host.
_ADDRESS_START = re.compile(r"(?:https?|wss?)://", re.IGNORECASE)


def _values_by_name(build: _Build) -> Dict[str, List[str]]:
    """The string values each pref has in the binary under test, in the order the prefs files give them (``greprefs.js`` first, then ``browser/defaults/preferences/*.js``)."""
    values: Dict[str, List[str]] = {}
    for name, value in build.greprefs + build.browser_prefs:
        values.setdefault(name, []).append(value)
    return values


def _pref_hosts(name: str, values: List[str]) -> Set[str]:
    """The host of the address a pref carries: the values of ``values`` that are an http, https, ws or wss address (the others are no address and are left out), and the host of the one address they give.
    An error naming the pref when it is defined with DIFFERENT address values (the same value defined again is one definition), or when a value is more than one address (more than one scheme, a space, or a comma
    between hosts), because the host of such a value is not one host. No address at all gives the empty set."""
    addresses = sorted({value for value in values if urlsplit(value.strip()).scheme.lower() in _SCHEMES})
    if len(addresses) > 1:
        raise AssertionError("the pref %s of the binary under test has more than one address as a value: %s: the build changed, update tests/_firefox_background_hosts.py" % (name, addresses))
    for value in addresses:
        authority = value.strip().split("://", 1)[1].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if len(_ADDRESS_START.findall(value)) > 1 or re.search(r"\s", value.strip()) or "," in authority:
            raise AssertionError("the pref %s of the binary under test has a value that is more than one address (%r), not one host: the build changed, update tests/_firefox_background_hosts.py" % (name, value))
    return _hosts_of(addresses)


def _hosts_of_prefs(firefox_binary: object, names: Iterable[str]) -> List[str]:
    """The sorted hosts of the values of the prefs ``names`` in the binary under test (``greprefs.js`` and ``browser/defaults/preferences/*.js``), http, https, ws and wss addresses. A pref that is not in the binary, whose value gives no host,
    that has different address values or whose value is more than one address is an error that names it."""
    build = _Build(firefox_binary)
    values = _values_by_name(build)
    hosts: Set[str] = set()
    for name in names:
        if name not in values:
            raise AssertionError("%s of %s and %s*.js of %s have no pref %s: the build changed, update tests/_firefox_background_hosts.py" % (GREPREFS, build.omni, BROWSER_PREFS, build.browser_omni, name))
        found = _pref_hosts(name, values[name])
        if not found:
            raise AssertionError("the pref %s of the binary under test gives no host (its values: %s): the build changed, update tests/_firefox_background_hosts.py" % (name, values[name]))
        hosts |= found
    return sorted(hosts)


def measured_background_hosts(firefox_binary: object) -> List[str]:
    """The hosts of the background services that retail sends through a proxy by name, as the capture of 2026-12-19 shows: the hosts of the values of ``MEASURED_PREFS``, read from the binary under test."""
    return _hosts_of_prefs(firefox_binary, MEASURED_PREFS)


def portal_detection_hosts(firefox_binary: object) -> List[str]:
    """The host of the captive portal detection of the binary under test: the host of the value of ``captivedetect.canonicalURL``."""
    return _hosts_of_prefs(firefox_binary, (PORTAL_DETECTION_PREF,))


#: The prefs of retail 159 whose value is the ADDRESS of a service that Firefox asks the resolver of the machine for in the background, besides ``MEASURED_PREFS`` and ``PORTAL_DETECTION_PREF``: the connectivity service (the two addresses), the base of the support pages and the endpoint of the
#: suggestions of the address bar. Each is a pref of ``greprefs.js`` or of ``browser/defaults/preferences/*.js``.
SERVICE_ADDRESS_PREFS = (
    "network.connectivity-service.IPv4.url",       # the connectivity service of Firefox, over IPv4
    "network.connectivity-service.IPv6.url",       # the same, over IPv6
    "app.support.baseURL",                         # the support pages
    "browser.urlbar.merino.endpointURL",           # the suggestions of the address bar
)
#: The prefs whose value is a HOST NAME and no address: the domains the connectivity service resolves to see whether DNS works (the A, the AAAA and the HTTPS record).
SERVICE_HOST_PREFS = (
    "network.connectivity-service.DNSv4.domain",
    "network.connectivity-service.DNSv6.domain",
    "network.connectivity-service.DNS_HTTPS.domain",
)
#: The sites of the new tab page (the default sites by geography): the addresses in the string literals of this member of ``<dir>/browser/omni.ja``.
DEFAULT_SITES = "chrome/browser/builtin-addons/newtab/lib/DefaultSites.sys.mjs"
#: The fallback domains of the essential services (the first-party domain each is asked for and the mirror it falls back to): the ``from`` and ``to`` of every record of this member of ``<dir>/browser/omni.ja``.
ESSENTIAL_FALLBACKS = "defaults/settings/main/moz-essential-domain-fallbacks.json"
_STRING_LITERAL = re.compile(r'"([^"\n]*)"')
#: An http or https address in a list of addresses separated by commas (the default sites are one string): up to the first comma too.
_LISTED_ADDRESS = re.compile(r"""https?://[^\s"'<>\\,)\]]+""", re.IGNORECASE)


def _bare_hosts(name: str, values: List[str]) -> Set[str]:
    """The host a pref whose value is a host name (no scheme) carries: an error naming the pref when it is not in the binary with a value, or has different values."""
    found = {value.strip().lower() for value in values if value.strip()}
    if len(found) != 1:
        raise AssertionError("the pref %s of the binary under test has %d different values (%s), not one host name: the build changed, update tests/_firefox_background_hosts.py" % (name, len(found), sorted(found)))
    hosts = _hosts_of(["http://" + next(iter(found))])
    if not hosts:
        raise AssertionError("the pref %s of the binary under test gives no host (its value: %s): the build changed, update tests/_firefox_background_hosts.py" % (name, sorted(found)))
    return hosts


def _add(found: Dict[str, Set[str]], hosts: Iterable[str], source: str) -> None:
    for host in hosts:
        found.setdefault(host, set()).add(source)


def service_background_hosts(firefox_binary: object) -> Dict[str, List[str]]:
    """The hosts that the services of Firefox ask the resolver of the machine for in the background, each with the places of the binary under test that make it ask: ``{host: [source, ...]}``, the sources sorted. Read from the binary, never typed:

    * the hosts of the values of ``MEASURED_PREFS``, ``PORTAL_DETECTION_PREF`` and ``SERVICE_ADDRESS_PREFS`` (the address of each pref), and of ``SERVICE_HOST_PREFS`` (the host name each carries);
    * the remote settings server of ``AppConstants.sys.mjs`` (the constant ``REMOTE_SETTINGS_SERVER_URL``);
    * the sites of ``DEFAULT_SITES`` and the domains of ``ESSENTIAL_FALLBACKS`` (``from`` and ``to``).
    A pref or a place that is not in the binary, or that gives no host, is an error that names it (the build changed and this reader must be updated), never a smaller set in silence; the jars are read as the rest of this module reads them."""
    build = _Build(firefox_binary)
    values = _values_by_name(build)
    found: Dict[str, Set[str]] = {}
    for name in MEASURED_PREFS + (PORTAL_DETECTION_PREF,) + SERVICE_ADDRESS_PREFS + SERVICE_HOST_PREFS:
        if name not in values:
            raise AssertionError("%s of %s and %s*.js of %s have no pref %s: the build changed, update tests/_firefox_background_hosts.py" % (GREPREFS, build.omni, BROWSER_PREFS, build.browser_omni, name))
        hosts = _bare_hosts(name, values[name]) if name in SERVICE_HOST_PREFS else _pref_hosts(name, values[name])
        if not hosts:
            raise AssertionError("the pref %s of the binary under test gives no host (its values: %s): the build changed, update tests/_firefox_background_hosts.py" % (name, values[name]))
        _add(found, hosts, "pref " + name)
    _add(found, _need("the constant REMOTE_SETTINGS_SERVER_URL of %s in %s" % (APP_CONSTANTS, build.omni), build.settings), "constant REMOTE_SETTINGS_SERVER_URL of " + APP_CONSTANTS)
    browser = open_jar(build.browser_omni)
    for member in (DEFAULT_SITES, ESSENTIAL_FALLBACKS):
        if member not in browser:
            raise AssertionError("%s has no member %s: the build changed, update tests/_firefox_background_hosts.py" % (build.browser_omni, member))
    sites = browser.read(DEFAULT_SITES).decode("utf-8", "replace")
    _add(found, _need("the string literals of %s in %s" % (DEFAULT_SITES, build.browser_omni), _hosts_of(a for literal in _STRING_LITERAL.findall(sites) for a in _LISTED_ADDRESS.findall(literal))), DEFAULT_SITES)
    try:
        records = json.loads(browser.read(ESSENTIAL_FALLBACKS).decode("utf-8", "replace"))["data"]
        names = [str(record[field]) for record in records for field in ("from", "to")]
    except (ValueError, KeyError, TypeError) as failure:
        raise AssertionError("%s in %s is not a list of records with from and to (%s): the build changed, update tests/_firefox_background_hosts.py" % (ESSENTIAL_FALLBACKS, build.browser_omni, failure)) from failure
    _add(found, _need("the from and to of %s in %s" % (ESSENTIAL_FALLBACKS, build.browser_omni), _hosts_of("http://" + name for name in names)), ESSENTIAL_FALLBACKS)
    return {host: sorted(sources) for host, sources in sorted(found.items())}
