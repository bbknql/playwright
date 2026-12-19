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
"""
from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Iterable, List, Set, Tuple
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
    named = _hosts_of(value for name, value in build.greprefs + build.browser_prefs if name.startswith(GMP_MANAGER_PREFIX))
    hosts = _need("the string prefs named %s* of %s and of %s*.js" % (GMP_MANAGER_PREFIX, GREPREFS, BROWSER_PREFS), named)
    return sorted(hosts | _gmp_and_settings(build))
