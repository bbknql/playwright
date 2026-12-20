"""The retail cells of the maximized window, one per (resolution, scale) the capture could set, are what the capture gives and what the formula of the frame reproduces.

``ci/retail-maximized-cells.json`` is written by ``scripts/extract_retail_maximized_cells.py`` from the ``m`` launches of the retail window-geometry capture (Firefox 159.0 on Windows);
``tests/test_the_maximized_window_frames_and_popups_read_retail_e2e.py`` compares every screen of the core's table with the cell of that screen. With no browser and no capture:

1. every committed cell is reproduced EXACTLY by ``tests/_retail_window_formula.py`` applied to the host's own work area (device pixels), the border and the chrome of the cell: the proof that
   the cell is a window of the frame and not a number typed; the work area the page read is that work area rounded to CSS pixels, and the screen it read is the panel over the scale, rounded;
2. the file carries its provenance (round, run, commit of the captures, browser, installer sha256) and the sha256 of every file it was read from, and every cell names its file;
3. the four captured cases the e2e test also has frame tables for (1920x1080 at 1.0, 1.25 and 1.5, 1600x1200 at 2.0) read in the cells what those tables hold for the same window;
4. the extraction, run on a small capture made here, gives the cell of every ``m`` launch with the sha256 of every file read; a window the formula does not reproduce, a file whose sha256 is not the
   one the capture's own meta.json lists, a capture of another run, a page whose work area is not the host's and two browsers are refused, never filled in;
5. a row of the core's table with no cell is red with the reason (one the capture could not set, one not taken yet, a size the captures do not decide): never a skip. A screen no runner can capture has a FORMULA
   cell: the border and the bar are functions of the scale fitted to the captured cells (border = round(5 x scale) + 3; bar = 73 or 85 CSS pixels by the work area's height, times a scale, rounded by a rule),
   which reproduce all 33 captures (30 of round 12 and the 3 of 175% of round 14). The rules the captures keep are two, the display's scale rounded half down and the page's scale (60 over whole app units per
   device pixel) rounded down: equal at every scale whose app units are whole, different at 1.75 (full bar) and 2.25, where the cell is red and says so. LIMIT: above scale 1.5 the full bar is not captured (no runner offers such a screen), so there the cell is the function, not a capture;
6. the e2e test reads its rows from the installed core and types none of the numbers of a cell.

Known-bad: a formula that rebuilds the work area from the page's rounded CSS size (922 x 1.25 is 1153, the host's work area is 1152) is one pixel off in 4 of the 30 cells of round 12. Green: the state of the repository.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import _retail_maximized_cells as cells  # noqa: E402
import _retail_window_formula as formula  # noqa: E402
import extract_retail_maximized_cells as ex  # noqa: E402

pytestmark = pytest.mark.unit

ROUND = "2026-12-01-window-geometry-r12"
RUN = "https://github.com/oss-invisible/core/actions/runs/46545487209"
E2E = ROOT / "tests" / "test_the_maximized_window_frames_and_popups_read_retail_e2e.py"
OFFERED = [[640, 480], [800, 600], [1280, 1024], [1366, 768], [1920, 1080]]


def _committed() -> Dict[str, Any]:
    return cells.load()


def test_every_committed_cell_is_reproduced_by_the_formula_of_the_hosts_work_area():
    data = _committed()
    assert data["cells"], "the file has no cell"
    wrong = []
    for key, cell in data["cells"].items():
        got = formula.expected_window_device(tuple(cell["work_device"]), cell["scale"], cell["border"], cell["ui"])
        for name, want in cell["observed"].items():
            if abs(got[name] - want) > 0.001:
                wrong.append("%s: the formula gives %s %r, the capture reads %r" % (key, name, got[name], want))
    assert wrong == [], "\n".join(wrong)


def test_a_formula_that_rebuilds_the_work_area_from_the_pages_rounded_size_is_not_the_capture():
    """Known-bad: ``expected_window`` takes the page's work area in CSS pixels back to device pixels, and the rounding of the page is lost: 1152 wide at 1.25 reads 922, and 922 x 1.25 is 1153."""
    cell = _committed()["cells"]["1152x864@1.25"]
    bad = formula.expected_window(cell["avail_css"], cell["scale"], cell["border"], cell["ui"])
    assert bad["ow"] != cell["observed"]["ow"]
    exact = formula.expected_window_device(tuple(cell["work_device"]), cell["scale"], cell["border"], cell["ui"])
    assert exact["ow"] == cell["observed"]["ow"]


def test_a_cell_is_keyed_by_its_panel_and_scale_and_the_page_reads_the_screen_and_the_work_area_rounded_to_css_pixels():
    wrong = []
    for key, cell in _committed()["cells"].items():
        width, height = cell["panel"]
        scale = cell["scale"]
        if key != cells.key_of((width, height, scale)) or cell["path"].split("/")[1] != "%dx%d" % (width, height):
            wrong.append("%s: the key is not the panel %rx%r at scale %r, or the path %s is another panel" % (key, width, height, scale, cell["path"]))
        page = cell["dpr"]
        if abs(page - formula.effective_scale(scale)) > 1e-9:
            wrong.append("%s: the page reads devicePixelRatio %r, Firefox's whole app units per device pixel make the scale %r %r" % (key, page, scale, formula.effective_scale(scale)))
        if cell["screen_css"] != [formula.js_round(width / page), formula.js_round(height / page)]:
            wrong.append("%s: the page reads the screen %r, the panel over the page's scale is %r" % (key, cell["screen_css"], [width / page, height / page]))
        work = cell["work_device"]
        if cell["avail_css"] != [formula.js_round(work[0] / page), formula.js_round(work[1] / page)] or work[0] != width:
            wrong.append("%s: the work area %r in device pixels is not %r in CSS pixels" % (key, work, cell["avail_css"]))
        if set(cell["probe"]) != {"mq_width", "mq_height", "mq_aspect_x10000", "mq_resolution_x100", "client_w", "client_h", "vv_w", "vv_h", "vv_scale", "vv_left", "vv_top",
                                  "vv_page_left", "vv_page_top"}:
            wrong.append("%s: the probe names %r" % (key, sorted(cell["probe"])))
    assert wrong == [], "\n".join(wrong)


def test_the_committed_file_has_the_provenance_and_the_sha256_of_every_file_it_was_read_from():
    data = _committed()
    capture = data["capture"]
    assert re.fullmatch(r"20\d\d-\d\d-\d\d-window-geometry-r\d+", capture["round"]) and capture["run"].startswith("https://github.com/")
    assert re.fullmatch(r"[0-9a-f]{40}", capture["retail_captures_commit"])
    assert capture["browser"]["firefox_version"] == "159.0" and re.fullmatch(r"[0-9a-f]{64}", capture["browser"]["installer_sha256"])
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in data["files"])
    paths = [f["path"] for f in data["files"]]
    assert len(set(paths)) == len(paths)
    assert {cell["path"] for cell in data["cells"].values()} == {p for p in paths if not p.endswith("meta.json")}
    assert sorted(p for p in paths if p.endswith("meta.json")) == sorted("%s/meta.json" % d for d, _ in ex.SCALE_DIRS)
    assert sorted(data["skipped"]) == sorted(str(scale) for _, scale in ex.SCALE_DIRS)


def test_the_cells_of_the_captured_cases_read_what_the_frame_tables_of_the_e2e_test_hold_for_the_same_window():
    """The e2e test keeps retail's frame and popup tables of 1920x1080 and 1600x1200 (``RETAIL_FRAMES``, ``RETAIL_TRANSFORMED``): the maximized window in them is the cell's."""
    module = _load_e2e()
    data = _committed()["cells"]
    checked = 0
    for case, states in module.RETAIL_FRAMES.items():
        width, height = (int(n) for n in case.split("-dpr")[0].split("x"))
        scale = float(case.split("-dpr")[1])
        cell = data[cells.key_of((width, height, scale))]
        frame = states["maximized"]["same"]
        for want, key in (("ow", "ow"), ("oh", "oh"), ("sx", "sx"), ("sy", "sy"), ("parent_mx", "mx"), ("parent_my", "my")):
            assert frame[want] == pytest.approx(cell["observed"][key], abs=0.001), "%s: the frame table reads %s %r, the cell %r" % (case, want, frame[want], cell["observed"][key])
        checked += 1
    assert checked == len(module.RETAIL_FRAMES) >= 4


# ---- the extraction, on a capture made here

def _raw(scale: float, panel: str, *, border: int, ui: int, work, avail, screen, launch: str = "m", mutate=None) -> Dict[str, Any]:
    window = formula.expected_window_device(tuple(work), scale, border, ui)
    content = {"devicePixelRatio": formula.effective_scale(scale), "outerWidth": window["ow"], "outerHeight": window["oh"], "innerWidth": window["iw"], "innerHeight": window["ih"], "screenX": window["sx"],
               "screenY": window["sy"], "mozInnerScreenX": 0, "mozInnerScreenY": window["my"],
               "probe": {"screen": {"width": screen[0], "height": screen[1], "availWidth": avail[0], "availHeight": avail[1]},
                         "found": {"width": window["iw"], "height": window["ih"], "aspect-ratio_x10000": 20000, "resolution_x100": int(scale * 100)},
                         "client": {"width": window["iw"], "height": window["ih"]},
                         "visualViewport": {"width": window["iw"], "height": window["ih"], "scale": 1, "offsetLeft": 0, "offsetTop": 0, "pageLeft": 0, "pageTop": 0}}}
    native = {"window_rect": [-border, -border, work[0] + border, work[1] + border], "work_rect": [0, 0, work[0], work[1]]}
    raw = {"dpr_asked": scale, "mode": "display", "launch": launch, "error": None, "display": {"dpi_reached": True}, "firefox_version": "159.0", "build_id": "20261022150525",
           "installer_sha256": "ab" * 32, "steps": {"maximized": {"content": content, "native": native, "settled": True, "sizemode_settled": True}}}
    if mutate:
        mutate(raw)
    return raw


def _capture(tmp_path: Path, *, mutate=None, wrong_sha: bool = False, other_run: bool = False, other_browser: bool = False) -> Path:
    """Five scales, each with the panel 1280x1024 (a taskbar of 48 CSS pixels, the border of each scale, the full bar: its work area is tall) and, to have both bars at scale 1.0, the panel 1280x720 there
    (a work area of 672 CSS pixels: the compact bar), and one more panel at scale 1.25 (a work area of 643 CSS pixels: the compact bar)."""
    captures = tmp_path / "captures"
    root = captures / ex.popup.BROWSER_DIR / ROUND
    border_of = {1.0: 8, 1.25: 9, 1.5: 11, 1.75: 12, 2.0: 13}
    bar_of = {(1.0, "compact"): 73, (1.0, "full"): 85, (1.25, "compact"): 91, (1.25, "full"): 106, (1.5, "compact"): 109, (1.5, "full"): 127, (1.75, "compact"): 128, (1.75, "full"): 149,
              (2.0, "compact"): 146, (2.0, "full"): 170}
    for dpr_dir, scale in ex.SCALE_DIRS:
        files = {}
        panels = ["1280x1024"] + (["1152x864"] if scale == 1.25 else []) + (["1280x720"] if scale == 1.0 else [])
        for panel in panels:
            width, height = (int(n) for n in panel.split("x"))
            work = (width, height - formula.js_round(ex.TASKBAR_CSS * scale))
            border = border_of[scale]
            ui = bar_of[(scale, "compact" if work[1] / scale <= 672 else "full")]
            page = formula.effective_scale(scale)
            avail = [formula.js_round(work[0] / page), formula.js_round(work[1] / page)]
            screen = [formula.js_round(width / page), formula.js_round(height / page)]
            raw = _raw(scale, panel, border=border, ui=ui, work=work, avail=avail, screen=screen, mutate=(mutate if (scale, panel) == (1.25, "1280x1024") else None))
            if other_browser and (scale, panel) == (1.5, "1280x1024"):
                raw["build_id"] = "20990101000000"
            target = root / dpr_dir / panel / "m"
            target.mkdir(parents=True)
            text = json.dumps(raw)
            (target / "raw.json").write_text(text, encoding="utf-8")
            files["%s/m/raw.json" % panel] = {"sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if not (wrong_sha and (scale, panel) == (1.25, "1280x1024")) else "0" * 64}
        meta = {"source_run": RUN if not (other_run and scale == 2.0) else RUN + "0", "files": files, "skipped_resolutions": {"640x480": "%d%% is outside the steps this monitor offers" % int(scale * 100)},
                "display": {"1280x1024": {"offered_resolutions": OFFERED}, "derived": {"x": 1}}}
        (root / dpr_dir).mkdir(parents=True, exist_ok=True)
        (root / dpr_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return captures


def test_the_extraction_gives_the_cell_of_every_m_launch_with_the_sha256_of_every_file_read(tmp_path):
    data = ex.build(_capture(tmp_path), ROUND, RUN, "c" * 40)
    assert sorted(data["cells"]) == ["1152x864@1.25", "1280x1024@1.0", "1280x1024@1.25", "1280x1024@1.5", "1280x1024@1.75", "1280x1024@2.0", "1280x720@1.0"]
    assert len(data["files"]) == 5 + 7 and all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in data["files"])
    cell = data["cells"]["1280x1024@1.25"]
    assert (cell["border"], cell["ui"], cell["work_device"], cell["panel"], cell["scale"]) == (9, 106, [1280, 964], [1280, 1024], 1.25)
    assert data["offered_resolutions"] == OFFERED and data["skipped"]["1.5"] == {"640x480": "150% is outside the steps this monitor offers"}


@pytest.mark.parametrize("what, kwargs, message", [
    ("a window the formula does not give", {"mutate": lambda raw: raw["steps"]["maximized"]["content"].__setitem__("innerHeight", raw["steps"]["maximized"]["content"]["innerHeight"] + 7)},
     "not a formula of the frame"),
    ("a window that is not the work area plus a border", {"mutate": lambda raw: raw["steps"]["maximized"]["native"]["window_rect"].__setitem__(2, 9999)}, "inflated by one border"),
    ("a work area the page does not read", {"mutate": lambda raw: raw["steps"]["maximized"]["content"]["probe"]["screen"].__setitem__("availWidth", 1)}, "is not the work rect"),
    ("a file that is not the one the capture lists", {"wrong_sha": True}, "the capture's meta.json lists"),
    ("a capture of another run", {"other_run": True}, "comes from the run"),
    ("two browsers", {"other_browser": True}, "two browsers"),
])
def test_a_capture_the_formula_does_not_reproduce_is_refused_not_filled_in(tmp_path, what, kwargs, message):
    with pytest.raises(ex.ExtractError, match=message):
        ex.build(_capture(tmp_path, **kwargs), ROUND, RUN, "c" * 40)


# ---- a row of the core's table with no cell

def test_a_row_with_no_cell_is_red_with_the_reason_and_a_row_with_one_is_its_cell():
    data = _committed()
    row = (1366, 768, 1.0)
    assert cells.cell_of(row, data) is data["cells"][cells.key_of(row)] and data["cells"][cells.key_of(row)]["kind"] == "captured"
    with pytest.raises(AssertionError, match=re.escape("the capture could not set it (150% is outside the steps")):
        cells.cell_of((1366, 768, 1.5), data)
    only_offered = copy.deepcopy(data)
    del only_offered["cells"][cells.key_of((1366, 768, 1.0))]
    with pytest.raises(AssertionError, match="not taken yet"):
        cells.cell_of((1366, 768, 1.0), only_offered)
    with pytest.raises(AssertionError, match=re.escape("1366x768 at scale 1.0 of the core's table has no retail cell")):
        cells.cell_of((1366, 768, 1.0), only_offered)


def test_a_screen_no_runner_can_capture_has_a_formula_cell_kept_apart_from_the_captured_ones():
    """1920x1200 and every size above are not offered by the display driver of the runners: their cell is the formula, with the border and the full bar of the same scale."""
    data = _committed()
    out = cells.cell_of((2560, 1440, 1.0), data)
    assert out["kind"] == "formula" and out["probe"] is None and (out["border"], out["ui"], out["work_device"]) == (8, 85, [2560, 1392])
    assert (out["observed"]["ow"], out["observed"]["oh"], out["observed"]["iw"], out["observed"]["ih"], out["observed"]["sx"], out["observed"]["my"]) == (2576, 1408, 2560, 1307, -8, 85)
    assert (out["screen_css"], out["avail_css"]) == ([2560, 1440], [2560, 1392])
    at_125 = cells.cell_of((2560, 1440, 1.25), data)
    assert (at_125["border"], at_125["ui"], at_125["work_device"], at_125["avail_css"]) == (9, 106, [2560, 1380], [2048, 1104])
    assert all(cell["kind"] == "captured" for cell in data["cells"].values())
    # the format of BIG_CASES of the e2e tests
    assert cells.big_cases([(2560, 1440, 1.0), (2560, 1440, 1.25), (1920, 1080, 1.0)], data) == formula.BIG_CASES


def test_the_frame_functions_of_the_file_are_what_the_script_fits_to_the_committed_cells_and_reproduce_every_capture():
    """The border and the two bars as functions of the scale (and of the work area's height for the bar), fitted by the script to the 33 captured cells: the file holds what the fit gives, and the
    functions applied to a panel and a scale (nothing else of the cell) give the captured border, bar, work area, screen and window of EVERY captured cell, the compact bar of the short ones too.
    The scale 1.75 (round 14) is a cell of three captures: its compact bar is 128 device pixels (73 CSS pixels at 1.75 rounded half down, or at the page's 1.7647 rounded down: the captures keep both rules)."""
    data = _committed()
    assert ex.fit_frame_functions(data["cells"]) == data["formula"]["functions"]
    assert len(data["cells"]) == 33
    for key, cell in data["cells"].items():
        got = cells.formula_cell((cell["panel"][0], cell["panel"][1], cell["scale"]), data)
        for name in ("border", "ui", "work_device", "screen_css", "avail_css"):
            assert got[name] == cell[name], "%s: the functions give %s %r, the capture %r" % (key, name, got[name], cell[name])
        for name, want in cell["observed"].items():
            assert got["observed"][name] == pytest.approx(want, abs=0.001), "%s: the functions give %s %r, the capture %r" % (key, name, got["observed"][name], want)


def test_the_rows_no_runner_can_capture_are_formula_cells_where_the_captures_decide_the_frame_and_red_where_they_do_not():
    """2560x1440 at 2.0, 2880x1800 at 2.0, 3840x2160 at 2.0, 2.5 and 3.0 were red for want of a capture of the bar there. By the functions: the border is round(5 x scale) + 3 (13, 14, 16, 18);
    the bar is 85 CSS pixels (full, from a work area of 720 CSS pixels) or 73 (compact, up to 672) times the scale: at these scales the display's scale and the page's are the same (60 / whole app
    units), so every rule the captures keep gives one bar. 2560x1440 at 2.0 and 3840x2160 at 3.0 have a work area of exactly 672 CSS pixels (the compact bar, as 1280x720 at 1.0, 1600x900 at 1.25 and
    1920x1080 at 1.5 captured), the other three a tall one (the full bar). 2880x1800 at 2.25 is NOT decided: the page's scale there is 2.2222 and the three captures of 175% keep two rules (the display's
    scale rounded half down, the page's rounded down), which give a full bar of 191 and of 188 device pixels. LIMIT: above scale 1.5 the full bar is not captured, it is the function."""
    data = _committed()
    want = {(2560, 1440, 2.0): (13, 146, [2560, 1344]), (2880, 1800, 2.0): (13, 170, [2880, 1704]),
            (3840, 2160, 2.0): (13, 170, [3840, 2064]), (3840, 2160, 2.5): (16, 212, [3840, 2040]), (3840, 2160, 3.0): (18, 219, [3840, 2016])}
    for row, (border, ui, work) in want.items():
        cell = cells.cell_of(row, data)
        assert cell["kind"] == "formula" and cell["probe"] is None and (cell["border"], cell["ui"], cell["work_device"]) == (border, ui, work), row
    undecided = (2880, 1800, 2.25)
    with pytest.raises(AssertionError, match=re.escape("the full bar of 85 CSS pixels at scale 2.25 is {'display/half_down': 191, 'page/floor': 188} device pixels by the rules the captures cannot tell apart")):
        cells.cell_of(undecided, data)
    assert set(want) | {undecided} <= set(cells.table_rows()), "the core's table has these six rows (the core of this change)"


def test_a_size_the_captures_do_not_decide_is_red_and_says_why():
    data = _committed()
    # the three captures of 175% (the compact bar, 73 CSS pixels: 127.75 at the display's scale, 128.8 at the page's, read 128) keep two rules: the display's scale rounded half down and the page's
    # rounded down. They give the compact bar at 1.75 alike (128) and the full bar of 85 CSS pixels differently (148.75 -> 149, 149.99 -> 150): that size is red.
    assert data["formula"]["functions"]["bars"]["roundings"] == ["display/half_down", "page/floor"]
    assert formula.device_of_css(73, 1.75, "display/half_down") == formula.device_of_css(73, 1.75, "page/floor") == 128
    with pytest.raises(AssertionError, match=re.escape("{'display/half_down': 149, 'page/floor': 150} device pixels by the rules the captures cannot tell apart")):
        cells.cell_of((3440, 1440, 1.75), data)
    with pytest.raises(AssertionError, match=re.escape("3440x1440 at scale 1.75 of the core's table is larger than any runner")):
        cells.cell_of((3440, 1440, 1.75), data)
    # the rules agree at every scale whose app units per device pixel are whole, so there the bar is decided
    assert {formula.bar_of_scale(data["formula"]["functions"]["bars"], kind, scale) for kind in ("compact", "full") for scale in (1.0, 1.25, 1.5, 2.0, 2.5, 3.0)}
    # a work area of 696 CSS pixels at 1.0: between the tallest captured with the compact bar (672) and the shortest with the full one (720)
    with pytest.raises(AssertionError, match=re.escape("a work area of 696.0 CSS pixels is between the tallest one captured with the compact bar (672.0) and the shortest with the full bar (720.0)")):
        cells.formula_cell((3000, 744, 1.0), data)


def test_at_175_percent_the_page_reads_the_scale_firefox_makes_of_it_in_whole_app_units_per_device_pixel():
    """The runner asks 175% and Windows gives dpi 168 (1.75), but Firefox keeps whole app units per device pixel (``lround(60 / 1.75)`` = 34) and the page reads ``devicePixelRatio`` 60/34 = 1.7647: the
    window, the screen and the work area in CSS pixels are over THAT scale (the three captures of round 14), and the chrome in device pixels is ``mozInnerScreenY`` times it (72.5333 x 1.7647 = 128, not 127
    by 1.75). Known-bad: the same cell read at the scale the runner asked is 127 and a window 9 CSS pixels wider (1111, not 1102)."""
    data = _committed()
    cell = data["cells"]["1920x1080@1.75"]
    assert formula.effective_scale(1.75) == pytest.approx(60 / 34) and cell["dpr"] == pytest.approx(60 / 34, abs=1e-12) and cell["scale"] == 1.75
    assert (cell["border"], cell["ui"], cell["work_device"], cell["screen_css"], cell["avail_css"]) == (12, 128, [1920, 996], [1088, 612], [1088, 564])
    assert formula.js_round(cell["observed"]["my"] * cell["dpr"]) == 128 and formula.js_round(cell["observed"]["my"] * cell["scale"]) == 127
    assert (cell["observed"]["ow"], cell["observed"]["sx"]) == (1102, -7)
    assert formula.expected_window_device(tuple(cell["work_device"]), 1.75, cell["border"], cell["ui"])["ow"] == cell["observed"]["ow"], "the formula is over the scale of the page"
    assert formula.js_round((cell["work_device"][0] + 2 * cell["border"]) / cell["scale"]) == 1111 != cell["observed"]["ow"]
    # the scales whose app units per device pixel are whole are their own: 1.0, 1.25, 1.5, 2.0, 2.5, 3.0
    assert [formula.effective_scale(s) for s in (1.0, 1.25, 1.5, 2.0, 2.5, 3.0)] == [1.0, 1.25, 1.5, 2.0, 2.5, 3.0]
    # every committed cell of every scale reads the dpr the formula gives
    assert all(abs(c["dpr"] - formula.effective_scale(c["scale"])) < 1e-9 for c in data["cells"].values())


def test_a_scale_folder_another_round_took_is_read_against_that_rounds_own_run_and_meta(tmp_path):
    """The main round has the folders it took; ``--also`` gives the rest from another round, each against its own run: a folder of another run is refused, and so is a folder two rounds give."""
    other_round, other_run = "2026-12-20-window-geometry-r14", RUN + "9"
    captures = _capture(tmp_path)
    main = captures / ex.popup.BROWSER_DIR / ROUND
    other = captures / ex.popup.BROWSER_DIR / other_round
    other.mkdir(parents=True)
    main_175 = main / "dpr1.75"
    main_175.rename(other / "dpr1.75")
    meta = json.loads((other / "dpr1.75" / "meta.json").read_text(encoding="utf-8"))
    meta["source_run"] = other_run
    (other / "dpr1.75" / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    data = ex.build(captures, ROUND, RUN, "c" * 40, [(other_round, other_run, "d" * 40, ["dpr1.75"])])
    assert "1280x1024@1.75" in data["cells"] and data["cells"]["1280x1024@1.75"]["path"] == "dpr1.75/1280x1024/m/raw.json"
    assert data["capture"]["also"] == [{"round": other_round, "run": other_run, "retail_captures_commit": "d" * 40, "scales": ["1.75"]}]
    assert data["capture"]["round"] == ROUND and data["capture"]["run"] == RUN
    with pytest.raises(ex.ExtractError, match="comes from the run"):
        ex.build(captures, ROUND, RUN, "c" * 40, [(other_round, RUN, "d" * 40, ["dpr1.75"])])
    with pytest.raises(ex.ExtractError, match="given by two rounds"):
        ex.build(captures, ROUND, RUN, "c" * 40, [(other_round, other_run, "d" * 40, ["dpr1.75"]), (other_round, other_run, "d" * 40, ["dpr1.75"])])
    with pytest.raises(ex.ExtractError, match="is not one of"):
        ex.build(captures, ROUND, RUN, "c" * 40, [(other_round, other_run, "d" * 40, ["dpr9"])])


@pytest.mark.parametrize("what, mutate, message", [
    ("a border that is not a function of the scale", lambda cs: cs["1920x1080@1.25"].__setitem__("border", 10), "not a function of the scale|more than one border"),
    ("a bar that no rounding of the two heights gives", lambda cs: [c.__setitem__("ui", 108) for c in cs.values() if c["scale"] == 1.5 and c["ui"] == 109], "no rounding of the two bars"),
    ("a short window with the full bar", lambda cs: cs["1280x720@1.0"].__setitem__("ui", 85), "the bars captured at scale 1.0|not a function of the work area"),
    ("no capture at scale 2.0", lambda cs: [cs.pop(k) for k in [k for k, c in cs.items() if c["scale"] == 2.0]], "the border function is solved from the scales 1.0 and 2.0"),
])
def test_a_set_of_cells_the_functions_do_not_reproduce_is_refused_not_filled_in(what, mutate, message):
    cs = copy.deepcopy(_committed()["cells"])
    mutate(cs)
    with pytest.raises(ex.ExtractError, match=message):
        ex.fit_frame_functions(cs)


def test_every_row_of_the_installed_cores_table_has_a_cell_or_is_red_by_name():
    """The rows are the core's own, never a list here: each one is a cell or an assertion that names it (the e2e test fails the same way)."""
    rows = cells.table_rows()
    assert rows and rows == sorted(set(rows)) and all(len(r) == 3 and r[0] > 0 and r[1] > 0 and r[2] >= 1.0 for r in rows)
    for row in rows:
        try:
            got = cells.cell_of(row)
        except AssertionError as exc:
            assert "%dx%d at scale %s" % row in str(exc)
        else:
            assert got["panel"] == [row[0], row[1]] and got["scale"] == row[2] and got["kind"] in ("captured", "formula")
            assert (got["kind"] == "formula") == cells.is_big(row, cells.load())


# ---- the e2e test

def _load_e2e():
    spec = importlib.util.spec_from_file_location("retail_maximized_e2e", E2E)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_e2e_test_reads_its_rows_from_the_core_and_types_no_cell():
    source = E2E.read_text(encoding="utf-8")
    assert "ROWS = retail_cells.table_rows()" in source and source.count('@pytest.mark.parametrize("row", ROWS, ids=retail_cells.case_id)') == 3
    assert "retail_cells.cell_of(row)" in source
    assert "CASES" not in source.replace("BIG_CASES", "") and "RETAIL_PROBE" not in source, "a typed table of the cells is back in the e2e test"
    assert '"screen.width": panel[0], "screen.height": panel[1], "screen.dpr": dpr' in source and "seed=42" in source
    # the pin is the scale the row declares and the expected devicePixelRatio is the one the cell holds (what retail reads: 60 / whole app units per device pixel), never the scale the test declares
    assert source.count('"screen.dpr": spec["scale"]') == 2 and '"dpr": cell["dpr"], "scale": row[2]' in source and "the test declared" not in source
    module = _load_e2e()
    assert module.ROWS == cells.table_rows()
