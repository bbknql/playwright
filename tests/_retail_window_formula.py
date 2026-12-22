"""The maximized window and its popups of a persona larger than any runner (2560x1440, scale 1.0 and 1.25), as ONE formula from the retail frame.

No retail capture exists at 2560x1440 (the runners' display driver offers no such mode). What a retail window reads is a formula of three things: the work area of the screen, the frame
Windows draws around it (the border, in device pixels) and the browser chrome above the page (``ui``, in device pixels). The work area is the persona's, declared and read by the page
(``screen.availWidth``, ``screen.availHeight``); the border and the chrome are retail's, read by ``scripts/extract_retail_window_formula.py`` from the 1920x1080 captures of the same scale (the
captures ``ci/retail-popup-sizes.json`` comes from: ``native.window_rect`` for the border, ``mozInnerScreenY`` for the chrome) and written to ``ci/retail-window-formula.json``. The formula is
proven where there is a capture: applied to the 1920x1080 work area it gives the capture's numbers exactly (the script refuses to write a file otherwise, and
``tests/test_the_retail_window_formula_reproduces_the_1920x1080_captures.py`` repeats it). Both screens go through the same function.

In device pixels (W, H the work area, B the border, ui the chrome, d the scale, ``round`` is JavaScript's ``Math.round``):

    outerWidth  = round((W + 2B) / d)        outerHeight = round((H + 2B) / d)
    innerWidth  = round(W / d)               innerHeight = round((H - ui) / d)
    screenX = screenY = round(-B / d)        mozInnerScreenX = 0, mozInnerScreenY = ui / d

and for the popup that names no size (it takes the window of the main one) the popup's own frame (fw, fh) is the outer minus the inner of the capture's ``width=500,height=400`` popup (a size
asked is the size of the page, so the frame is the difference): ``popup`` inner = (main outer width - fw, main outer height - fh), outer = the main window's, screen = the main window's.
The chrome of 1920x1080 and of 2560x1440 is the same bar: at both scales the work area is tall enough for the full-height bar.

``width=500,height=400`` is NOT the size asked: Mozilla sizes the popup by a difference, from the content size of the window it is born with, measured as a whole number of CSS pixels
(``AppWindow::GetPrimaryRemoteTabSize``, AppWindow.cpp:2086-2088, then ``SizeShellToWithLimit``). Its inner and outer size are ``scripts/retail_popup_formula.py`` with the STORED spec (the main
window is maximized, so the store holds its entry) and the popup frame of the same scale from ``ci/retail-popup-move-resize.json``, the formula the extraction checks against every retail popup
captured. At 2560x1440 and 1.25 the window is born 1250 device pixels tall, its content 1152 (921.6 CSS, read as 922, back as 1153), so the window ends at 597 and the page reads 500x399.
"""
from __future__ import annotations

import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import retail_popup_formula as popup_formula  # noqa: E402

#: case id -> (display scale, panel in device pixels).
BIG_CASES: Dict[str, Tuple[float, Tuple[int, int]]] = {
    "2560x1440-dpr1.0": (1.0, (2560, 1440)),
    "2560x1440-dpr1.25": (1.25, (2560, 1440)),
}

DATA_PATH = Path(__file__).resolve().parent.parent / "ci" / "retail-window-formula.json"
#: The popup frame per scale (border, client top, chrome), read from the retail capture by ``scripts/extract_retail_popup_move_resize.py``.
POPUP_FORMULA_PATH = Path(__file__).resolve().parent.parent / "ci" / "retail-popup-move-resize.json"
#: The popup the frame of a popup is the difference of.
SIZED = "width=500,height=400"


def js_round(value: float) -> int:
    """``Math.round``: halves go up (the way a page reads -6.5 as -6 and 6.5 as 7)."""
    return int(math.floor(value + 0.5))


def load() -> Dict[str, Any]:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


#: AppUnitsPerCSSPixel() (gfx/src/nsDeviceContext.cpp).
AU_PER_CSS = 60


def effective_scale(scale: float) -> float:
    """The scale a page reads as ``devicePixelRatio`` at the display scale ``scale`` (the one Windows gives): Firefox rounds the app units per device pixel to a whole number
    (``nsDeviceContext::ComputeAppUnitsPerDevPixelForWidgetScale``: ``lround(60 / scale)``) and the page's scale is 60 over it. It is ``scale`` at 1.0, 1.25, 1.5, 2.0, 2.5 and 3.0 (60/60, 48, 40, 30, 24, 20)
    and not at 1.75 (60 / 34 = 1.7647: the retail capture of 175% reads it) or 2.25 (60 / 27 = 2.2222). Every conversion between device and CSS pixels of a window is by this scale; the border, the
    taskbar and the bars are device pixels of the display scale."""
    return AU_PER_CSS / max(1, int(math.floor(AU_PER_CSS / scale + 0.5)))


def device(avail_css: Tuple[float, float], scale: float) -> Tuple[int, int]:
    """The work area in device pixels from the one the page reads (CSS pixels)."""
    page = effective_scale(scale)
    return js_round(avail_css[0] * page), js_round(avail_css[1] * page)


def expected_window(avail_css: Tuple[float, float], scale: float, border: int, ui: int) -> Dict[str, Any]:
    """What a page reads in the maximized window of a screen whose work area is ``avail_css``, given the retail border and chrome (device pixels).

    The work area a page reads is already rounded to CSS pixels, so the device size rebuilt from it can be one pixel off the host's own (1152 wide at 1.25 reads 922, and 922 x 1.25 is 1153): where the host's
    work area in device pixels is known, ``expected_window_device`` is the exact one (it is the one that reproduces every retail cell of ``ci/retail-maximized-cells.json``)."""
    w, h = device(avail_css, scale)
    return expected_window_device((w, h), scale, border, ui)


def expected_window_device(work: Tuple[int, int], scale: float, border: int, ui: int) -> Dict[str, Any]:
    """What a page reads in the maximized window whose work area is ``work`` (device pixels, the host's own), given the retail border and chrome (device pixels)."""
    w, h = work
    page = effective_scale(scale)
    return {"ow": js_round((w + 2 * border) / page), "oh": js_round((h + 2 * border) / page), "iw": js_round(w / page), "ih": js_round((h - ui) / page),
            "sx": js_round(-border / page), "sy": js_round(-border / page), "mx": 0, "my": ui / page}


def popup_frame(sized: Dict[str, Any]) -> Tuple[int, int]:
    """The frame of a popup (outer minus inner) from retail's ``width=500,height=400`` reading."""
    return sized["outer"][0] - sized["inner"][0], sized["outer"][1] - sized["inner"][1]


def popup_frame_of_scale(scale: float) -> "popup_formula.Frame":
    """The retail popup frame (device pixels) of the scale, from the extracted capture."""
    cases = json.loads(POPUP_FORMULA_PATH.read_text(encoding="utf-8"))["stored_spec_formula"]["cases"]
    frames = [case["frame"] for case in cases.values() if case["scale"] == scale]
    if len(frames) != 1:
        raise KeyError("%d captured cases at scale %r in %s" % (len(frames), scale, POPUP_FORMULA_PATH))
    return popup_formula.Frame(**frames[0])


def expected_popup(features: str, window: Dict[str, Any], frame: Tuple[int, int], scale: float, avail_css: Tuple[int, int]) -> Dict[str, Any]:
    """The popup ``features`` opens from the maximized main window ``window`` (the dict ``expected_window`` gives) on the work area ``avail_css`` at ``scale``; ``frame`` is ``popup_frame``."""
    if features == SIZED:
        sizes = popup_formula.popup_sizes(scale, (int(avail_css[0]), int(avail_css[1])), popup_frame_of_scale(scale), popup_formula.STORED)
        return {"inner": (sizes["w"]["inner"], sizes["h"]["inner"]), "outer": (sizes["w"]["outer"], sizes["h"]["outer"])}
    if features == "popup":
        outer = (window["ow"], window["oh"])
        return {"inner": (outer[0] - frame[0], outer[1] - frame[1]), "outer": outer, "screen": (window["sx"], window["sy"])}
    raise KeyError(features)


# ---- the frame as a function of the scale, derived from Firefox 159's code and reproduced by every captured cell (``ci/retail-maximized-cells.json``, ``formula.functions``)

#: The parts of the chrome above the page, in CSS pixels, read in the Firefox 159 source: the tab strip 44 (36 compact: ``browser/themes/shared/tabbrowser/tabs.css`` 9, 16, 50, 84, 189 and
#: ``tab.tokens.css`` 145), the toolbar 40 (36 compact: ``browser/themes/shared/urlbar/variables.css`` 14, 31, ``urlbar.tokens.css`` 26, ``urlbar.css`` 197, 220), the bookmarks bar 0 (``browser/app/profile/firefox.js``
#: 3151), the 1 CSS pixel border of the content (``.browserContainer``: ``content-area.css`` 70, ``tokens-shared.css`` 34). The title bar is not here: a maximized window has no caption above the page (``nsWindow.cpp`` 2813,
#: 6060-6063, 4936-4937). The window is COMPACT if and only if ``36 / max(screen.availHeight, innerHeight) > 0.05`` (``browser/base/content/browser.js`` 3226, 3347-3351, 3370-3378, 3434-3439; ``firefox.js`` 264, 282,
#: 2265): the work area is under 720 CSS pixels (720 is the full bar). ``ci/retail-maximized-cells.json`` holds this table (written by the script, which refuses it if a captured cell is not reproduced).
BARS: Dict[str, Any] = {
    "tabstrip_css": {"full": 44, "compact": 36},
    "toolbar_css": {"full": 40, "compact": 36},
    "bookmarks_css": 0,
    "content_border_css": 1,
    "compact_below_available_css": 720,
}


def app_units_per_device_pixel(scale: float) -> int:
    """``max(1, lround(60 / scale))``: the whole app units a device pixel is (``nsDeviceContext.cpp`` 52-55, 94-98; ``nsIWidget.cpp`` 615-623; ``WinUtils.cpp`` 265-276). The scale enters the bar HERE and nowhere else."""
    return max(1, js_round(Fraction(AU_PER_CSS) / Fraction(str(scale))))


def snapped_border_au(apd: int, border_css: int) -> int:
    """The border of the content (``border_css`` CSS pixels, 1) in app units: Servo snaps a border width down to a whole device pixel, with a minimum of one (``servo/components/style/values/specified/border.rs``
    235-246): ``max(apd, floor(60 / apd) * apd)`` for 1 CSS pixel."""
    return max(apd, ((border_css * AU_PER_CSS) // apd) * apd)


def bar_kind(available_height_css: int, bars: Dict[str, Any]) -> str:
    """``compact`` if and only if the work area a page reads (``screen.availHeight``, a whole number of CSS pixels) is under ``compact_below_available_css`` (720, which is the full bar): 36 / H > 0.05."""
    return "compact" if available_height_css < bars["compact_below_available_css"] else "full"


def bar_of_scale(bars: Dict[str, Any], kind: str, scale: float) -> int:
    """``ui``, the chrome above the page in device pixels, of the bar ``kind`` at the display scale ``scale``: the layout parts in app units (no snap) plus the content border snapped to the device pixel, summed, and
    rounded ONCE to the nearest device pixel (``BrowserParent.cpp`` 2752-2758, ``nsLayoutUtils.cpp`` 2542-2553, ``nsIFrame.cpp`` 8287-8311, ``Units.h`` 454-458 and 489-494, ``nsCoord.h`` 334-337, ``nsMathUtils.h`` 31-33):
    ``lround((box_au + border_au) / apd)``."""
    apd = app_units_per_device_pixel(scale)
    box_au = (bars["tabstrip_css"][kind] + bars["toolbar_css"][kind] + bars["bookmarks_css"]) * AU_PER_CSS
    return js_round(Fraction(box_au + snapped_border_au(apd, bars["content_border_css"]), apd))


def border_of_scale(border: Dict[str, Any], scale: float) -> int:
    """The window border in device pixels at a scale: ``round(per_scale_px x scale) + constant_px`` (Windows' frame plus padded border: both scale with the dpi, the 3 pixels do not)."""
    return js_round(border["per_scale_px"] * scale) + border["constant_px"]


def work_area_device(panel: Tuple[int, int], scale: float, taskbar_css: int) -> Tuple[int, int]:
    """The work area of a panel in device pixels: the panel less a taskbar of ``taskbar_css`` CSS pixels (every captured cell has it)."""
    return panel[0], panel[1] - js_round(taskbar_css * scale)


def frame_of_scale(functions: Dict[str, Any], panel: Tuple[int, int], scale: float, taskbar_css: int) -> Dict[str, Any]:
    """The border, the bar and the work area of a maximized window on ``panel`` at ``scale``: the border is the function fitted to the captured cells, the bar the one derived from Firefox's code."""
    work = work_area_device(panel, scale, taskbar_css)
    kind = bar_kind(js_round(Fraction(work[1] * app_units_per_device_pixel(scale), AU_PER_CSS)), functions["bars"])
    return {"border": border_of_scale(functions["border"], scale), "kind": kind, "ui": bar_of_scale(functions["bars"], kind, scale), "work_device": work}


def launch_big(firefox_binary: str, case: str, **extra: Any):
    """The product on one of the cases above: seed 42, the panel and the scale pinned, headless, no humanizing (``_window_origin.launch_case`` for the four runner-sized cases)."""
    from invisible_playwright import InvisiblePlaywright

    dpr, panel = BIG_CASES[case]
    pin = {"screen.width": panel[0], "screen.height": panel[1], "screen.dpr": dpr}
    return InvisiblePlaywright(seed=42, pin=pin, binary_path=firefox_binary, headless=True, humanize=False, **extra)
