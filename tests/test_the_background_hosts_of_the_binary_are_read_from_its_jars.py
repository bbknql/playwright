"""The hosts of the codec chain and of the remote settings are read from the jars of the binary under test (``tests/_firefox_background_hosts.py``), never typed.

The judge of the requests ours sends a proxy beyond the control (``_proxy_requests_beyond_stock``) declares the codec chain and the remote settings that a capture of retail behind a proxy shows retail sends by name as a class
(``$FIREFOX_CODEC_AND_SETTINGS_HOSTS``), and the class is a formula from the binary: the string prefs whose NAME starts with ``media.gmp-manager.`` of ``greprefs.js`` and of ``browser/defaults/preferences/*.js``, the sources of
the codecs, and the remote settings server of ``AppConstants.sys.mjs``. With no browser: the jars are written here, as plain zip files (the reader is the core's, ``invisible_core.jar.open_jar``, which reads them as it reads the
optimized jar of a build), in the layout of a build (``<dir>/omni.ja`` and ``<dir>/browser/omni.ja``).

Known-bad inputs: a reader that reads one source only, one that reads every string pref and not only the ones named ``media.gmp-manager.*``, one that reads the address of a comment or of a number pref, one that keeps a placeholder or
an IP literal as a host, one that reads the preferences of the toolkit jar for the browser, one that gives a smaller set when a place of the build is gone or gives no address.
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Dict

import pytest

import _firefox_background_hosts as background

pytestmark = pytest.mark.unit

GREPREFS = '''//@line 2 "$SRCDIR/modules/libpref/greprefs.js"
// a comment with an address that is no pref: https://comment.example/path
pref("app.update.url", "https://UPDATE.greprefs.example/update/6/%PRODUCT%/");
pref("media.gmp-manager.in-greprefs", "https://In-Greprefs.example/gmp");
pref("media.gmp-manager.number", 443);
pref("media.gmp-manager.text", "not an address");
pref("media.gmp-manager.locale", "https://%LOCALE%.locale.example/");
pref("media.gmp-manager.literal", "http://192.0.2.7/ping");
pref("media.gmp-manager.chrome", "chrome://global/content/a.html");
sticky_pref("media.gmp-manager.sticky", "https://sticky.example:8443/x");
pref('media.gmp-manager.single', 'http://single.example/x');
'''
BROWSER_PREFS = '''pref("browser.a.url", "https://browser-prefs.example/a");
pref("media.gmp-manager.url", "https://gmp-manager.example/update/%VERSION%");
pref("media.gmp-manager.chromium-update-url", "https://chromium-update.example/service/update2/crx");
pref("media.gmp-managerx.url", "https://prefix-without-dot.example/");
pref("app.media.gmp-manager.url", "https://prefix-not-at-the-start.example/");
pref("media.gmp-manager.updateEnabled", true);
'''
GMP = '{"vendors": {"gmp": {"platforms": {"p": {"fileUrl": "https://codec.example/a.zip", "mirrorUrls": ["https://mirror.example/a.zip"]}}}}}'
CONSTANTS = '''  ENABLE_WEBDRIVER: true,

  REMOTE_SETTINGS_SERVER_URLS:
//@line 217 "$SRCDIR/toolkit/modules/AppConstants.sys.mjs"
    [ "https://settings.example/v2" ],
//@line 219 "$SRCDIR/toolkit/modules/AppConstants.sys.mjs"

  MOZ_SOMETHING_ELSE:
    "https://not-the-settings.example/",
'''
GMP_MEMBER = "chrome/toolkit/content/global/gmp-sources/openh264.json"


def _jar(path: Path, members: Dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in members.items():
            archive.writestr(name, text)


def _toolkit(**changes: str) -> Dict[str, str]:
    members = {"greprefs.js": GREPREFS, GMP_MEMBER: GMP, "modules/AppConstants.sys.mjs": CONSTANTS}
    members.update(changes)
    return members


def _build(tmp_path: Path, toolkit: Dict[str, str] = None, browser: Dict[str, str] = None) -> str:
    """A build of the fake sort: the members of the toolkit jar and of the browser jar as given (the defaults are a full build); the path of its ``firefox.exe`` (the file need not exist)."""
    _jar(tmp_path / "omni.ja", _toolkit() if toolkit is None else toolkit)
    _jar(tmp_path / "browser" / "omni.ja", {"defaults/preferences/firefox.js": BROWSER_PREFS} if browser is None else browser)
    return str(tmp_path / "firefox.exe")


def test_the_hosts_are_the_media_gmp_manager_prefs_the_codec_sources_and_the_remote_settings_server_sorted_and_in_lower_case(tmp_path):
    assert background.codec_and_settings_hosts(_build(tmp_path)) == [
        "chromium-update.example", "codec.example", "gmp-manager.example", "in-greprefs.example", "mirror.example", "settings.example", "single.example", "sticky.example"]


def test_only_the_prefs_named_media_gmp_manager_are_read(tmp_path):
    hosts = background.codec_and_settings_hosts(_build(tmp_path))
    for other in ("update.greprefs.example", "browser-prefs.example", "prefix-without-dot.example", "prefix-not-at-the-start.example"):
        assert other not in hosts, "a pref whose name does not start with media.gmp-manager. is not read: %s" % other


def test_what_is_not_the_address_of_a_string_pref_is_not_read(tmp_path):
    hosts = background.codec_and_settings_hosts(_build(tmp_path))
    assert "comment.example" not in hosts, "an address in a comment is no pref"
    assert not [h for h in hosts if "locale" in h or h.startswith("192.") or "%" in h], "a placeholder or an IP literal is no name: %s" % hosts
    assert "not-the-settings.example" not in hosts, "only the remote settings constant is read in AppConstants.sys.mjs"


def test_the_remote_settings_constant_is_read_under_its_name_with_or_without_the_plural(tmp_path):
    for name in ("REMOTE_SETTINGS_SERVER_URL", "REMOTE_SETTINGS_SERVER_URLS"):
        toolkit = _toolkit(**{"modules/AppConstants.sys.mjs": CONSTANTS.replace("REMOTE_SETTINGS_SERVER_URLS", name)})
        assert "settings.example" in background.codec_and_settings_hosts(_build(tmp_path, toolkit=toolkit))


def test_the_preferences_of_the_browser_are_read_from_the_browser_jar_and_not_from_the_toolkit_jar(tmp_path):
    toolkit = _toolkit(**{"defaults/preferences/toolkit-only.js": 'pref("media.gmp-manager.x", "https://toolkit-defaults.example/");'})
    assert "toolkit-defaults.example" not in background.codec_and_settings_hosts(_build(tmp_path, toolkit=toolkit))
    browser = {"defaults/preferences/firefox.js": BROWSER_PREFS, "defaults/preferences/other.js": 'pref("media.gmp-manager.y", "https://second-file.example/");',
               "defaults/other/x.js": 'pref("media.gmp-manager.z", "https://not-a-pref-file.example/");'}
    hosts = background.codec_and_settings_hosts(_build(tmp_path, browser=browser))
    assert "second-file.example" in hosts and "not-a-pref-file.example" not in hosts


@pytest.mark.parametrize("gone", ["greprefs.js", GMP_MEMBER, "modules/AppConstants.sys.mjs"])
def test_a_place_of_the_toolkit_jar_that_is_gone_is_an_error_that_names_it(tmp_path, gone):
    toolkit = {name: text for name, text in _toolkit().items() if name != gone}
    with pytest.raises(AssertionError) as raised:
        background.codec_and_settings_hosts(_build(tmp_path, toolkit=toolkit))
    assert gone.rsplit("/", 1)[0] in str(raised.value) or gone in str(raised.value)
    assert "_firefox_background_hosts.py" in str(raised.value), "the message says where the reader is to be updated"


def test_the_preferences_of_the_browser_that_are_gone_are_an_error_that_names_them(tmp_path):
    with pytest.raises(AssertionError, match="defaults/preferences/"):
        background.codec_and_settings_hosts(_build(tmp_path, browser={"other.js": "x"}))


@pytest.mark.parametrize("which", ["prefs", "codec sources", "remote settings"])
def test_a_place_that_gives_no_address_is_an_error_that_names_it_and_not_a_smaller_set(tmp_path, which):
    toolkit = _toolkit(**{"greprefs.js": "pref(\"media.gmp-manager.n\", 4);\n"} if which == "prefs" else {GMP_MEMBER: "{}"} if which == "codec sources"
                       else {"modules/AppConstants.sys.mjs": "REMOTE_SETTINGS_SERVER_URLS:\n    [],\n  NEXT_ONE: 1,\n"})
    browser = {"defaults/preferences/firefox.js": 'pref("media.gmp-manager.url", 4);\npref("media.gmp-manager.x", "not an address");\n' if which == "prefs" else BROWSER_PREFS}
    with pytest.raises(AssertionError, match="give no address") as raised:
        background.codec_and_settings_hosts(_build(tmp_path, toolkit=toolkit, browser=browser))
    named = {"prefs": "media.gmp-manager.*", "codec sources": "gmp-sources", "remote settings": "REMOTE_SETTINGS_SERVER_URL"}[which]
    assert named in str(raised.value) and "_firefox_background_hosts.py" in str(raised.value)


def test_a_build_without_its_jars_is_an_error_that_names_the_jar(tmp_path):
    with pytest.raises(AssertionError, match="omni.ja"):
        background.codec_and_settings_hosts(str(tmp_path / "firefox.exe"))


#: The eight prefs of the capture of 2026-12-19 and the host each gets in a fake build (the push service is a wss:// address, the add-ons address carries placeholders).
MEASURED = {
    "browser.region.network.url": ("https://location.fake.example/v1/country?key=%MOZILLA_API_KEY%", "location.fake.example"),
    "browser.newtabpage.activity-stream.unifiedAds.endpoint": ("https://ads.fake.example/", "ads.fake.example"),
    "dom.push.serverURL": ("wss://push.fake.example/", "push.fake.example"),
    "toolkit.telemetry.server": ("https://telemetry.fake.example", "telemetry.fake.example"),
    "browser.newtabpage.activity-stream.discoverystream.ohttp.configURL": ("https://ohttp.fake.example/ohttp-configs", "ohttp.fake.example"),
    "app.normandy.api_url": ("https://normandy.fake.example/api/v1", "normandy.fake.example"),
    "browser.safebrowsing.provider.google5.updateURL": ("https://safebrowsing.fake.example/v5/hashLists:batchGet?key=%GOOGLE_SAFEBROWSING_API_KEY%", "safebrowsing.fake.example"),
    "extensions.getAddons.get.url": ("https://addons.fake.example/api/v4/addons/search/?guid=%IDS%&lang=%LOCALE%", "addons.fake.example"),
}
PORTAL = 'pref("captivedetect.canonicalURL", "http://portal.fake.example/generate_204");\n'


def _prefs(names, skip=()) -> str:
    return "".join('pref("%s", "%s");\n' % (name, MEASURED[name][0]) for name in names if name not in skip)


def _measured_build(tmp_path: Path, skip=(), browser_extra: str = PORTAL, greprefs_extra: str = "") -> str:
    """A build whose greprefs.js carries the first four measured prefs and whose browser prefs carry the other four and the portal pref (the prefs of the capture live in both places)."""
    names = list(MEASURED)
    toolkit = _toolkit(**{"greprefs.js": GREPREFS + _prefs(names[:4], skip) + greprefs_extra})
    return _build(tmp_path, toolkit=toolkit, browser={"defaults/preferences/firefox.js": BROWSER_PREFS + _prefs(names[4:], skip) + browser_extra})


def _declared_source(entry_id: str) -> str:
    import _proxy_requests_beyond_stock as judge

    return next(e["source"] for e in judge.load_declared() if e["id"] == entry_id)


def test_the_measured_prefs_are_the_eight_of_the_capture():
    assert set(background.MEASURED_PREFS) == set(MEASURED) and len(background.MEASURED_PREFS) == 8
    assert background.PORTAL_DETECTION_PREF == "captivedetect.canonicalURL"


def test_the_prefs_the_declared_entries_name_in_their_source_are_the_prefs_the_code_reads():
    """The names of the prefs are written in the code (``MEASURED_PREFS``, ``PORTAL_DETECTION_PREF``, ``GMP_MANAGER_PREFIX``) and in the ``source`` of the entries of the declared file: the text names every pref of the code and no other."""
    import re

    source = _declared_source("firefox-background-services-retail-sends-through-a-proxy")
    listed = re.search(r"the prefs (.*?) \(modules/", source)
    assert listed, source
    names = [name for name in re.split(r", | and ", listed.group(1)) if name]
    assert sorted(names) == sorted(background.MEASURED_PREFS) == sorted(MEASURED), "the source of the entry names %s, the code reads %s" % (sorted(names), sorted(background.MEASURED_PREFS))
    assert len(names) == len(set(names)), "no pref named twice"
    portal = re.search(r"the pref (\S+) \(modules/", _declared_source("firefox-captive-portal-detection-retail-sends-through-a-proxy"))
    assert portal and portal.group(1) == background.PORTAL_DETECTION_PREF
    codec = _declared_source("firefox-codec-and-remote-settings-services-retail-sends")
    assert ("the prefs %s*" % background.GMP_MANAGER_PREFIX) in codec


def test_the_measured_hosts_are_the_hosts_of_the_values_of_the_eight_prefs_wss_included(tmp_path):
    hosts = background.measured_background_hosts(_measured_build(tmp_path))
    assert hosts == sorted(host for _value, host in MEASURED.values())
    assert "push.fake.example" in hosts, "the value of the push pref is a wss:// address and the host is read"
    assert not [h for h in hosts if "%" in h or "gmp-manager" in h or "greprefs" in h], "only the named prefs are read"


@pytest.mark.parametrize("name", list(MEASURED))
def test_a_measured_pref_that_is_not_in_the_binary_is_an_error_that_names_it(tmp_path, name):
    with pytest.raises(AssertionError) as raised:
        background.measured_background_hosts(_measured_build(tmp_path, skip=(name,)))
    assert name in str(raised.value) and "_firefox_background_hosts.py" in str(raised.value)


def test_a_measured_pref_whose_value_gives_no_host_is_an_error_that_names_it(tmp_path):
    for value in ("not an address", "chrome://global/content/a.html", "ftp://ftp.fake.example/x", "http://192.0.2.9/x", "https://%LOCALE%.fake.example/"):
        build = _measured_build(tmp_path, skip=("dom.push.serverURL",), greprefs_extra='pref("dom.push.serverURL", "%s");\n' % value)
        with pytest.raises(AssertionError, match="dom.push.serverURL") as raised:
            background.measured_background_hosts(build)
        assert "gives no host" in str(raised.value), value


def test_the_portal_detection_host_is_the_host_of_the_value_of_the_pref(tmp_path):
    assert background.portal_detection_hosts(_measured_build(tmp_path)) == ["portal.fake.example"]
    assert "portal.fake.example" not in background.measured_background_hosts(_measured_build(tmp_path)), "the portal is not one of the measured prefs"


def test_a_portal_pref_that_is_not_in_the_binary_or_gives_no_host_is_an_error_that_names_it(tmp_path):
    with pytest.raises(AssertionError, match=r"captivedetect\.canonicalURL"):
        background.portal_detection_hosts(_measured_build(tmp_path, browser_extra=""))
    with pytest.raises(AssertionError, match=r"captivedetect\.canonicalURL") as raised:
        background.portal_detection_hosts(_measured_build(tmp_path, browser_extra='pref("captivedetect.canonicalURL", "");\n'))
    assert "gives no host" in str(raised.value)


def test_a_pref_defined_twice_with_the_same_value_is_one_host(tmp_path):
    again = 'pref("dom.push.serverURL", "%s");\n' % MEASURED["dom.push.serverURL"][0]
    assert background.measured_background_hosts(_measured_build(tmp_path, greprefs_extra=again)) == sorted(host for _value, host in MEASURED.values())
    twice = 'pref("media.gmp-manager.url", "https://gmp-manager.example/update/%VERSION%");\n'
    assert background.codec_and_settings_hosts(_build(tmp_path, toolkit=_toolkit(**{"greprefs.js": GREPREFS + twice}))).count("gmp-manager.example") == 1


def test_a_pref_defined_twice_with_different_values_is_an_error_that_names_the_pref_and_the_values(tmp_path):
    other = 'pref("dom.push.serverURL", "wss://other-push.fake.example/");\n'
    with pytest.raises(AssertionError, match=r"dom\.push\.serverURL") as raised:
        background.measured_background_hosts(_measured_build(tmp_path, greprefs_extra=other))
    assert "wss://other-push.fake.example/" in str(raised.value) and "wss://push.fake.example/" in str(raised.value)
    different = 'pref("media.gmp-manager.url", "https://other-gmp-manager.example/");\n'
    with pytest.raises(AssertionError, match=r"media\.gmp-manager\.url") as raised:
        background.codec_and_settings_hosts(_build(tmp_path, toolkit=_toolkit(**{"greprefs.js": GREPREFS + different})))
    assert "https://other-gmp-manager.example/" in str(raised.value) and "https://gmp-manager.example/update/%VERSION%" in str(raised.value)
    with pytest.raises(AssertionError, match=r"captivedetect\.canonicalURL"):
        background.portal_detection_hosts(_measured_build(tmp_path, greprefs_extra='pref("captivedetect.canonicalURL", "http://other-portal.fake.example/x");\n'))


@pytest.mark.parametrize("value", ["https://a.fake.example/ https://b.fake.example/", "https://a.fake.example/,https://b.fake.example/", "https://a.fake.example,b.fake.example/x",
                                   "https://a.fake.example b.fake.example", "https://a.fake.example/x wss://b.fake.example/"], ids=["two-with-space", "two-with-comma", "comma-in-the-host", "space-then-a-name", "two-schemes"])
def test_a_value_that_is_more_than_one_address_is_an_error_that_names_the_pref(tmp_path, value):
    with pytest.raises(AssertionError, match=r"dom\.push\.serverURL") as raised:
        background.measured_background_hosts(_measured_build(tmp_path, skip=("dom.push.serverURL",), greprefs_extra='pref("dom.push.serverURL", "%s");\n' % value))
    assert "more than one address" in str(raised.value)
    with pytest.raises(AssertionError, match=r"media\.gmp-manager\.list") as raised:
        background.codec_and_settings_hosts(_build(tmp_path, toolkit=_toolkit(**{"greprefs.js": GREPREFS + 'pref("media.gmp-manager.list", "%s");\n' % value})))
    assert "more than one address" in str(raised.value)


def test_a_comma_in_the_query_of_an_address_is_not_a_second_host(tmp_path):
    value = "https://addons.fake.example/api/v4/addons/search/?guid=a,b&lang=en"
    assert "addons.fake.example" in background.measured_background_hosts(_measured_build(tmp_path, skip=("extensions.getAddons.get.url",),
                                                                                           greprefs_extra='pref("extensions.getAddons.get.url", "%s");\n' % value))
