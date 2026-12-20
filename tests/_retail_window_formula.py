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


# ---- the frame as a function of the scale, from the captured cells (``ci/retail-maximized-cells.json``, ``formula.functions``)

#: How a size in CSS pixels becomes device pixels is a RULE: the scale it is multiplied by and the rounding that follows. The two scales are the display's (what Windows gives: 1.75) and the page's (what
#: ``effective_scale`` gives: 60 / 34 = 1.7647); a rule stays in ``formula.functions`` only if it reproduces EVERY captured bar. The three captures of 175% (the compact bar, 128) keep two rules and
#: no more: the display scale rounded half down (73 x 1.75 = 127.75) and the page's scale rounded down (73 x 1.7647 = 128.8). They give the same bar at 1.0, 1.25, 1.5, 2.0, 2.5 and 3.0, and
#: differ at 1.75 (the full bar: 149 and 150) and at 2.25 (the compact bar 164 and 162, the full bar 191 and 188): no capture decides there.
ROUNDINGS = {
    "floor": lambda x: math.floor(x),
    "half_down": lambda x: math.ceil(x - Fraction(1, 2)),
    "half_up": lambda x: math.floor(x + Fraction(1, 2)),
    "ceil": lambda x: math.ceil(x),
}
SCALES = {
    "display": lambda scale: Fraction(str(scale)),
    "page": lambda scale: Fraction(AU_PER_CSS, max(1, int(math.floor(AU_PER_CSS / scale + 0.5)))),
}
RULES = ["%s/%s" % (scale, rounding) for scale in SCALES for rounding in ROUNDINGS]


def device_of_css(css: int, scale: float, rule: str) -> int:
    """``css`` CSS pixels at the display scale ``scale`` in device pixels by the named rule, ``<scale>/<rounding>`` (``display/half_down``, ``page/floor``); exact fractions."""
    which, rounding = rule.split("/")
    return int(ROUNDINGS[rounding](css * SCALES[which](scale)))


def border_of_scale(border: Dict[str, Any], scale: float) -> int:
    """The window border in device pixels at a scale: ``round(per_scale_px x scale) + constant_px`` (Windows' frame plus padded border: both scale with the dpi, the 3 pixels do not)."""
    return js_round(border["per_scale_px"] * scale) + border["constant_px"]


def work_area_device(panel: Tuple[int, int], scale: float, taskbar_css: int) -> Tuple[int, int]:
    """The work area of a panel in device pixels: the panel less a taskbar of ``taskbar_css`` CSS pixels (every captured cell has it)."""
    return panel[0], panel[1] - js_round(taskbar_css * scale)


def bar_kind(work_height_css: Fraction, bars: Dict[str, Any]) -> str:
    """``compact`` or ``full`` by the work area's height in CSS pixels (the bar is a function of it, the same at every captured scale), or an assertion where the captures do not decide."""
    if work_height_css <= Fraction(str(bars["compact_up_to_css"])):
        return "compact"
    if work_height_css >= Fraction(str(bars["full_from_css"])):
        return "full"
    raise AssertionError("a work area of %s CSS pixels is between the tallest one captured with the compact bar (%s) and the shortest with the full bar (%s): the captures do not say which bar it has"
                         % (float(work_height_css), bars["compact_up_to_css"], bars["full_from_css"]))


def bar_of_scale(bars: Dict[str, Any], kind: str, scale: float) -> int:
    """The bar above the page in device pixels: its height in CSS pixels at the scale. Every rule that reproduces the captures must agree, or an assertion says the captures do not tell them apart."""
    sizes = {rule: device_of_css(bars["%s_css" % kind], scale, rule) for rule in bars["roundings"]}
    if len(set(sizes.values())) != 1:
        raise AssertionError("the %s bar of %s CSS pixels at scale %s is %s device pixels by the rules the captures cannot tell apart: no capture decides" % (kind, bars["%s_css" % kind], scale, sizes))
    return next(iter(sizes.values()))


def frame_of_scale(functions: Dict[str, Any], panel: Tuple[int, int], scale: float, taskbar_css: int) -> Dict[str, Any]:
    """The border, the bar and the work area of a maximized window on ``panel`` at ``scale``, from the functions read from the captured cells."""
    work = work_area_device(panel, scale, taskbar_css)
    kind = bar_kind(Fraction(work[1]) / Fraction(effective_scale(scale)).limit_denominator(1000), functions["bars"])
    return {"border": border_of_scale(functions["border"], scale), "kind": kind, "ui": bar_of_scale(functions["bars"], kind, scale), "work_device": work}


def launch_big(firefox_binary: str, case: str, **extra: Any):
    """The product on one of the cases above: seed 42, the panel and the scale pinned, headless, no humanizing (``_window_origin.launch_case`` for the four runner-sized cases)."""
    from invisible_playwright import InvisiblePlaywright

    dpr, panel = BIG_CASES[case]
    pin = {"screen.width": panel[0], "screen.height": panel[1], "screen.dpr": dpr}
    return InvisiblePlaywright(seed=42, pin=pin, binary_path=firefox_binary, headless=True, humanize=False, **extra)
