"""The retail cell of every screen the core can declare: the maximized window of Firefox 159.0 on Windows at one (resolution, scale).

``ci/retail-maximized-cells.json`` holds one cell per (panel in device pixels, scale) that the retail window-geometry capture could set, written by
``scripts/extract_retail_maximized_cells.py`` from the ``m`` launches (nothing typed). The rows to compare are the core's own: ``invisible_core._fpforge.generate.TABLES["screens"]``
read from the installed core, never a list copied here. A row of the table with no cell is red, never skipped: ``cell_of`` raises an assertion that names the row and says whether
the capture could not set it (``skipped``: a resolution the runners' display driver does not offer, a scale Windows does not offer at it) or has not been taken yet.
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


def cell_of(row: Row, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The retail cell of a row, or an assertion that names the row and why it has none."""
    data = load() if data is None else data
    cell = data["cells"].get(key_of(row))
    if cell is not None:
        return cell
    width, height, scale = row
    why = data["skipped"].get(str(scale), {}).get("%dx%d" % (width, height))
    if [width, height] not in data["offered_resolutions"]:
        reason = "the display driver of the runners offers no such resolution (it offers %s): no capture can set it" % ", ".join("%dx%d" % tuple(mode) for mode in data["offered_resolutions"])
    elif why is not None:
        reason = "the capture could not set it (%s)" % why
    else:
        reason = "the capture has no launch m at this resolution and scale (not taken yet)"
    raise AssertionError("the screen %dx%d at scale %s of the core's table has no retail cell in %s: %s. A row with no retail cell is red; there is no skip."
                         % (width, height, scale, DATA_PATH.name, reason))
