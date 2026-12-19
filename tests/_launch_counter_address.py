"""The address the engine's launch counter fetches, read from the binary under test: the ONE reader of that constant.

The counter module of the engine (`StealthLaunchCounter.sys.mjs`, in `browser/omni.ja` beside the executable) carries one constant, the same in every binary, and the core declares none.
A test that needs the address follows the constant in the binary under test and never copies it: the e2e that counts the GET (`test_the_launch_counter_is_one_plain_get_before_any_page_e2e.py`)
and the judge of the requests ours sends a proxy beyond retail (`_proxy_requests_beyond_stock.lab_tokens`) both read it here.
"""
from __future__ import annotations

import re
from pathlib import Path

from invisible_core.jar import open_jar


def counter_address(firefox_binary):
    """The address the engine's launch counter fetches, read from the module the browser runs (the one constant of
    `StealthLaunchCounter.sys.mjs`, inside `browser/omni.ja` beside the executable), with the core's jar reader."""
    omni = Path(firefox_binary).resolve().parent / "browser" / "omni.ja"
    # The core's own reader (`invisible_core.jar`): the omni.ja of a PGO build is Mozilla's optimized jar, which zipfile refuses.
    source = open_jar(omni).read("modules/StealthLaunchCounter.sys.mjs").decode("utf-8")
    found = re.findall(r'USAGE_PING_URL\s*=\s*"([^"]+)"', source)
    assert len(found) == 1, "the counter module of %s declares %d addresses: %s" % (omni, len(found), found)
    return found[0]
