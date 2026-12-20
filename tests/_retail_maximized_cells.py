"""The retail cell of every screen the core can declare: the maximized window of Firefox 159.0 on Windows at one (resolution, scale).

``ci/retail-maximized-cells.json`` holds one cell per (panel in device pixels, scale) that the retail window-geometry capture could set, written by
``scripts/extract_retail_maximized_cells.py`` from the ``m`` launches (nothing typed). The rows to compare are the core's own: ``invisible_core._fpforge.generate.TABLES["screens"]``
read from the installed core, never a list copied here. A row of the table with no cell is red, never skipped: ``cell_of`` raises an assertion that names the row and says whether
the capture could not set it (``skipped``: a scale Windows does not offer at it) or has not been taken yet. A screen no runner can capture (its resolution is not offered by the display driver of the runners) has a FORMULA cell (``kind`` ``formula``), kept apart from the captured ones (``kind`` ``captured``):
the formula of the window on the work area, with the border and the bar that FUNCTIONS of the scale give, fitted by the extraction to every captured cell (``formula.functions``). LIMIT: above scale 1.5 the full bar
is not captured (no runner offers such a screen), so there the cell is the function, not a capture; BACKLOG: capture it on a real Windows with a large screen.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "ci" / "retail-maximized-cells.json"

Row = Tuple[int, int, float]


def load() -> Dict[str, Any]:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def key_of(row: Row) -> str:
    """The key of a cell in the file: the panel in device pixels and the scale (``1366x768@1.25``)."""
    return "%dx%d@%s" % (row[0], row[1], row[2])


def case_id(row: Row) -> str:
    """The id of a row in a test (the one the retail frame, popup and transform tables of the e2e test are keyed by: ``1920x1080-dpr1.25``)."""
    return "%dx%d-dpr%s" % (row[0], row[1], row[2])


def table_rows() -> List[Row]:
    """Every (width, height, dpr) the core's table of screens can declare, sorted. Read from the installed core: a row it gains or loses is a case gained or lost here."""
    from invisible_core._fpforge.generate import TABLES

    rows = {(int(o.value["width"]), int(o.value["height"]), float(o.value["dpr"])) for options in TABLES["screens"].options.values() for o in options}
    return sorted(rows)


def is_big(row: Row, data: Dict[str, Any]) -> bool:
    """A screen no runner can capture: its resolution is not one the runners' display driver offers (``BIG_CASES`` of the e2e tests: the formula cells)."""
    return [row[0], row[1]] not in data["offered_resolutions"]


def big_cases(rows: List[Row], data: Optional[Dict[str, Any]] = None) -> Dict[str, Tuple[float, Tuple[int, int]]]:
    """``{case id: (scale, panel)}`` of the rows no runner can capture, in the format of ``_retail_window_formula.BIG_CASES``."""
    data = load() if data is None else data
    return {case_id(row): (row[2], (row[0], row[1])) for row in rows if is_big(row, data)}


def formula_cell(row: Row, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The cell of a row by the formula: ``_retail_window_formula.expected_window_device`` on the work area of the panel (less the taskbar), with the border and the bar that the FUNCTIONS of the scale give
    (``formula.functions``, fitted by the extraction to every captured cell: the border from the scales 1.0 and 2.0, the two bars from scale 1.0, the bar of a window by its work area's height in CSS pixels).
    LIMIT: above scale 1.5 the full bar is not captured (no runner offers such a screen), so there the cell is the function, not a capture. A size the captures do not decide (a work area between the
    tallest captured with the compact bar and the shortest with the full one, or a size two rounding rules that fit the captures give differently) is an assertion that says so, never a guess.
    ``kind`` is ``formula``, ``probe`` is None (the formula gives the window, not the media queries or the visual viewport)."""
    import _retail_window_formula as window_formula

    data = load() if data is None else data
    width, height, scale = row
    try:
        frame = window_formula.frame_of_scale(data["formula"]["functions"], (width, height), scale, data["formula"]["taskbar_css"])
    except AssertionError as exc:
        raise AssertionError("the screen %dx%d at scale %s of the core's table is larger than any runner and the retail captures do not decide its frame: %s. A row with no retail cell is red; there is no skip."
                             % (width, height, scale, exc)) from None
    work = frame["work_device"]
    page = window_formula.effective_scale(scale)
    return {"kind": "formula", "panel": [width, height], "scale": scale, "dpr": page, "border": frame["border"], "ui": frame["ui"], "work_device": list(work),
            "screen_css": [window_formula.js_round(width / page), window_formula.js_round(height / page)],
            "avail_css": [window_formula.js_round(work[0] / page), window_formula.js_round(work[1] / page)],
            "observed": window_formula.expected_window_device(work, scale, frame["border"], frame["ui"]), "probe": None}


def cell_of(row: Row, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The retail cell of a row: a captured one, or by the formula for a screen no runner can capture; else an assertion that names the row and why it has none."""
    data = load() if data is None else data
    cell = data["cells"].get(key_of(row))
    if cell is not None:
        return cell
    width, height, scale = row
    if is_big(row, data):
        return formula_cell(row, data)
    why = data["skipped"].get(str(scale), {}).get("%dx%d" % (width, height))
    if why is not None:
        reason = "the capture could not set it (%s)" % why
    else:
        reason = "the capture has no launch m at this resolution and scale (not taken yet)"
    raise AssertionError("the screen %dx%d at scale %s of the core's table has no retail cell in %s: %s. A row with no retail cell is red; there is no skip."
                         % (width, height, scale, DATA_PATH.name, reason))
