"""The hosts of the background services of Firefox are read from the jars of the binary under test (``tests/_firefox_background_hosts.py``), never typed.

The judge of the requests ours sends a proxy beyond the control (``_proxy_requests_beyond_stock``) declares the background services of Mozilla as a class (``$FIREFOX_BACKGROUND_HOSTS``), and the class is a formula from the binary:
the string prefs of ``greprefs.js`` and of ``browser/defaults/preferences/*.js``, the sources of the codecs, and the remote settings server of ``AppConstants.sys.mjs``. With no browser: the jars are written here, as plain zip files
(the reader is the core's, ``invisible_core.jar.open_jar``, which reads them as it reads the optimized jar of a build), in the layout of a build (``<dir>/omni.ja`` and ``<dir>/browser/omni.ja``).

Known-bad inputs: a reader that reads one source only, one that reads the address of a comment or of a number pref, one that keeps a placeholder or an IP literal as a host, one that reads the preferences of the toolkit jar for the
browser, one that gives a smaller set when a place of the build is gone.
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
pref("a.number.pref", 443);
pref("a.name.pref", "not an address");
pref("a.locale.pref", "https://%LOCALE%.locale.example/");
pref("a.literal.pref", "http://192.0.2.7/ping");
pref("a.chrome.pref", "chrome://global/content/a.html");
sticky_pref("a.sticky.pref", "https://sticky.example:8443/x");
pref('a.single.pref', 'http://single.example/x');
'''
BROWSER_PREFS = '''pref("browser.a.url", "https://browser-prefs.example/a");
pref("browser.b.url", "https://second.browser-prefs.example");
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


def _jar(path: Path, members: Dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in members.items():
            archive.writestr(name, text)


def _build(tmp_path: Path, toolkit: Dict[str, str] = None, browser: Dict[str, str] = None) -> str:
    """A build of the fake sort: the members of the toolkit jar and of the browser jar as given (the defaults are a full build); the path of its ``firefox.exe`` (the file need not exist)."""
    members = {"greprefs.js": GREPREFS, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP, "modules/AppConstants.sys.mjs": CONSTANTS}
    _jar(tmp_path / "omni.ja", members if toolkit is None else toolkit)
    _jar(tmp_path / "browser" / "omni.ja", {"defaults/preferences/firefox.js": BROWSER_PREFS} if browser is None else browser)
    return str(tmp_path / "firefox.exe")


def test_the_hosts_are_the_hosts_of_the_four_places_of_the_build_sorted_and_in_lower_case(tmp_path):
    assert background.background_hosts(_build(tmp_path)) == [
        "browser-prefs.example", "codec.example", "mirror.example", "second.browser-prefs.example", "settings.example", "single.example", "sticky.example", "update.greprefs.example"]


def test_what_is_not_the_address_of_a_string_pref_is_not_read(tmp_path):
    hosts = background.background_hosts(_build(tmp_path))
    assert "comment.example" not in hosts, "an address in a comment is no pref"
    assert not [h for h in hosts if "locale" in h or h.startswith("192.") or "%" in h], "a placeholder or an IP literal is no name: %s" % hosts
    assert "not-the-settings.example" not in hosts, "only the remote settings constant is read in AppConstants.sys.mjs"


def test_the_remote_settings_constant_is_read_under_its_name_with_or_without_the_plural(tmp_path):
    for name in ("REMOTE_SETTINGS_SERVER_URL", "REMOTE_SETTINGS_SERVER_URLS"):
        toolkit = {"greprefs.js": GREPREFS, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP,
                   "modules/AppConstants.sys.mjs": CONSTANTS.replace("REMOTE_SETTINGS_SERVER_URLS", name)}
        assert "settings.example" in background.background_hosts(_build(tmp_path, toolkit=toolkit))


def test_the_preferences_of_the_browser_are_read_from_the_browser_jar_and_not_from_the_toolkit_jar(tmp_path):
    toolkit = {"greprefs.js": GREPREFS, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP, "modules/AppConstants.sys.mjs": CONSTANTS,
               "defaults/preferences/toolkit-only.js": 'pref("x", "https://toolkit-defaults.example/");'}
    assert "toolkit-defaults.example" not in background.background_hosts(_build(tmp_path, toolkit=toolkit))
    browser = {"defaults/preferences/firefox.js": BROWSER_PREFS, "defaults/preferences/other.js": 'pref("y", "https://second-file.example/");', "defaults/other/x.js": 'pref("z", "https://not-a-pref-file.example/");'}
    hosts = background.background_hosts(_build(tmp_path, browser=browser))
    assert "second-file.example" in hosts and "not-a-pref-file.example" not in hosts


@pytest.mark.parametrize("gone", ["greprefs.js", "chrome/toolkit/content/global/gmp-sources/openh264.json", "modules/AppConstants.sys.mjs"])
def test_a_place_of_the_toolkit_jar_that_is_gone_is_an_error_that_names_it(tmp_path, gone):
    toolkit = {name: text for name, text in {"greprefs.js": GREPREFS, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP, "modules/AppConstants.sys.mjs": CONSTANTS}.items() if name != gone}
    with pytest.raises(AssertionError) as raised:
        background.background_hosts(_build(tmp_path, toolkit=toolkit))
    assert gone.rsplit("/", 1)[0] in str(raised.value) or gone in str(raised.value)
    assert "_firefox_background_hosts.py" in str(raised.value), "the message says where the reader is to be updated"


def test_the_preferences_of_the_browser_that_are_gone_are_an_error_that_names_them(tmp_path):
    with pytest.raises(AssertionError, match="defaults/preferences/"):
        background.background_hosts(_build(tmp_path, browser={"other.js": "x"}))


@pytest.mark.parametrize("which", ["greprefs", "browser", "gmp", "constant"])
def test_a_place_that_gives_no_address_is_an_error_and_not_a_smaller_set(tmp_path, which):
    toolkit = {"greprefs.js": "" if which == "greprefs" else GREPREFS, "chrome/toolkit/content/global/gmp-sources/openh264.json": "{}" if which == "gmp" else GMP,
               "modules/AppConstants.sys.mjs": "REMOTE_SETTINGS_SERVER_URLS:\n    [],\n  NEXT_ONE: 1,\n" if which == "constant" else CONSTANTS}
    browser = {"defaults/preferences/firefox.js": "" if which == "browser" else BROWSER_PREFS}
    with pytest.raises(AssertionError, match="give no address"):
        background.background_hosts(_build(tmp_path, toolkit=toolkit, browser=browser))


def test_a_build_without_its_jars_is_an_error_that_names_the_jar(tmp_path):
    with pytest.raises(AssertionError, match="omni.ja"):
        background.background_hosts(str(tmp_path / "firefox.exe"))


GMP_MANAGER_BROWSER = BROWSER_PREFS + '''pref("media.gmp-manager.url", "https://gmp-manager.example/update/%VERSION%");
pref("media.gmp-manager.chromium-update-url", "https://chromium-update.example/service/update2/crx");
pref("media.gmp-managerx.url", "https://prefix-without-dot.example/");
pref("app.media.gmp-manager.url", "https://prefix-not-at-the-start.example/");
pref("media.gmp-manager.updateEnabled", true);
'''


def _with_gmp_manager(tmp_path: Path, greprefs: str = GREPREFS) -> str:
    toolkit = {"greprefs.js": greprefs, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP, "modules/AppConstants.sys.mjs": CONSTANTS}
    return _build(tmp_path, toolkit=toolkit, browser={"defaults/preferences/firefox.js": GMP_MANAGER_BROWSER})


def test_the_codec_and_settings_hosts_are_the_media_gmp_manager_prefs_the_codec_sources_and_the_remote_settings_server(tmp_path):
    hosts = background.codec_and_settings_hosts(_with_gmp_manager(tmp_path))
    assert hosts == ["chromium-update.example", "codec.example", "gmp-manager.example", "mirror.example", "settings.example"]
    for other in ("browser-prefs.example", "update.greprefs.example", "sticky.example", "single.example", "prefix-without-dot.example", "prefix-not-at-the-start.example"):
        assert other not in hosts, "a pref whose name does not start with media.gmp-manager. is not read: %s" % other


def test_a_media_gmp_manager_pref_of_greprefs_is_read_too(tmp_path):
    hosts = background.codec_and_settings_hosts(_with_gmp_manager(tmp_path, GREPREFS + 'pref("media.gmp-manager.in-greprefs", "https://in-greprefs.example/");\n'))
    assert "in-greprefs.example" in hosts and "update.greprefs.example" not in hosts


def test_no_media_gmp_manager_pref_with_an_address_is_an_error_that_names_the_prefs(tmp_path):
    with pytest.raises(AssertionError, match=r"media\.gmp-manager\.\*") as raised:
        background.codec_and_settings_hosts(_build(tmp_path))          # the default build has prefs, codec sources and remote settings, and no media.gmp-manager.* pref
    assert "give no address" in str(raised.value) and "_firefox_background_hosts.py" in str(raised.value)
    only_numbers = _build(tmp_path, browser={"defaults/preferences/firefox.js": 'pref("media.gmp-manager.url", 4);\npref("media.gmp-manager.x", "not an address");\n'})
    with pytest.raises(AssertionError, match=r"media\.gmp-manager\.\*"):
        background.codec_and_settings_hosts(only_numbers)


@pytest.mark.parametrize("which,member", [("codec sources", "chrome/toolkit/content/global/gmp-sources/openh264.json"), ("remote settings", "modules/AppConstants.sys.mjs")])
def test_a_codec_or_settings_source_that_gives_nothing_or_is_gone_is_an_error_that_names_it(tmp_path, which, member):
    toolkit = {"greprefs.js": GREPREFS, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP, "modules/AppConstants.sys.mjs": CONSTANTS}
    del toolkit[member]
    with pytest.raises(AssertionError, match="no member"):
        background.codec_and_settings_hosts(_build(tmp_path, toolkit=toolkit, browser={"defaults/preferences/firefox.js": GMP_MANAGER_BROWSER}))
    toolkit[member] = "{}" if member.endswith(".json") else "REMOTE_SETTINGS_SERVER_URLS:\n    [],\n  NEXT_ONE: 1,\n"
    with pytest.raises(AssertionError, match="give no address") as raised:
        background.codec_and_settings_hosts(_build(tmp_path, toolkit=toolkit, browser={"defaults/preferences/firefox.js": GMP_MANAGER_BROWSER}))
    assert member.split("/")[-1].split(".")[0] in str(raised.value) or "gmp-sources" in str(raised.value) or "REMOTE_SETTINGS" in str(raised.value)


def test_the_other_background_hosts_are_the_hosts_of_the_build_without_the_codec_and_settings_hosts_and_the_two_sets_share_none(tmp_path):
    binary = _with_gmp_manager(tmp_path)
    everything, codec, other = set(background.background_hosts(binary)), set(background.codec_and_settings_hosts(binary)), set(background.other_background_hosts(binary))
    assert codec and other and not (codec & other), "the two sets are not empty and share no host"
    assert codec | other == everything, "the two sets together are every host the build carries"
    assert background.other_background_hosts(binary) == sorted(other) and "browser-prefs.example" in other and "gmp-manager.example" not in other
    assert "gmp-manager.example" in everything, "background_hosts stays the hosts of every place"


def test_a_build_whose_hosts_are_all_codec_or_settings_hosts_has_no_other_background_hosts_and_it_is_an_error(tmp_path):
    only = 'pref("media.gmp-manager.url", "https://gmp-manager.example/");\n'
    toolkit = {"greprefs.js": only, "chrome/toolkit/content/global/gmp-sources/openh264.json": GMP, "modules/AppConstants.sys.mjs": CONSTANTS}
    binary = _build(tmp_path, toolkit=toolkit, browser={"defaults/preferences/firefox.js": only})
    assert background.codec_and_settings_hosts(binary)
    with pytest.raises(AssertionError, match="no background host beyond"):
        background.other_background_hosts(binary)
