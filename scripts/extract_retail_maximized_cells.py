#!/usr/bin/env python3
"""Extracts the maximized window of every captured (resolution, scale) cell of retail Firefox 159.0 on Windows, into ci/retail-maximized-cells.json.

The retail window-geometry capture has, for every resolution Windows offers at a scale, one launch ``m``: the window maximized, nothing else (the launches ``a``, ``b``, ``f`` and ``p`` that read frames, popups and
fullscreen exist only at 1920x1080 and 1600x1200). This file is what the e2e test ``tests/test_the_maximized_window_frames_and_popups_read_retail_e2e.py`` compares a screen of the core's table with: one cell
per (panel in device pixels, scale), read from the raw.json of its ``m`` launch:

  * ``steps.maximized.native.window_rect`` -> the border in device pixels (the window starts at -border); ``steps.maximized.content.mozInnerScreenY`` times the ``devicePixelRatio`` the page reads (the scale, or at 1.75 and 2.25 the scale Firefox makes of it in whole app units per device pixel: 60/34) -> the chrome (``ui``; the bar is the
    full one or the compact one, and that is the cell's own, not the scale's);
  * ``steps.maximized.content`` -> ``outerWidth``, ``outerHeight``, ``innerWidth``, ``innerHeight``, ``screenX``, ``screenY``, ``mozInnerScreenX/Y``; its ``probe`` -> the screen and the work area a page reads
    (``screen.width``, ``screen.height``, ``availWidth``, ``availHeight``), the media queries found by binary search, the root's client size and the visual viewport.

``tests/_retail_window_formula.py`` is APPLIED to the work area the host gave (``native.work_rect``, device pixels; the page's own ``availWidth`` and ``availHeight`` must be that rounded to CSS pixels) and must give the capture's own window exactly (``ow``, ``oh``, ``iw``, ``ih``, ``sx``, ``sy``, ``mx``, ``my``), or the
extraction fails: a cell the formula does not reproduce is not a cell of the frame, and nothing is filled in. Every raw.json is checked against the sha256 the capture's own ``meta.json`` lists, and every launch
must come from the one retail build. The resolutions the capture could not set, and the scales Windows did not offer at a resolution, are copied from the ``meta.json`` of each scale (``skipped``), so a
row of the core's table with no cell says why. One command writes the file; without ``--write`` it compares:

    python scripts/extract_retail_maximized_cells.py --captures <captures>/captures --round 2026-12-01-window-geometry-r12 --run-url <url> --commit <captures commit> \\
        --also 2026-12-20-window-geometry-r14 <url of round 14> <captures commit of round 14> dpr1.75 --write

A scale folder the main round did not take comes from another round given with ``--also`` (round 14 took 1.75; round 12 has no folder of it), each read against its own run and its own meta.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import _retail_window_formula as formula  # noqa: E402
import extract_retail_popup_sizes as popup  # noqa: E402

DATA_PATH = ROOT / "ci" / "retail-maximized-cells.json"
#: The folders of the scales the capture has, and the scale each one asks.
SCALE_DIRS = (("dpr1", 1.0), ("dpr1.25", 1.25), ("dpr1.5", 1.5), ("dpr1.75", 1.75), ("dpr2", 2.0))
#: The taskbar of the runners' desktop, in CSS pixels: every captured cell's work area is its panel less this times the scale, rounded.
TASKBAR_CSS = 48
#: The one launch that is a cell: the window maximized and nothing else.
LAUNCH = "m"
PANEL = re.compile(r"^(\d+)x(\d+)$")
ExtractError = popup.ExtractError


def key_of(width: int, height: int, scale: float) -> str:
    """The key of a cell: the panel in device pixels and the scale (``1366x768@1.25``), the same text the e2e test builds from a row of the core's table."""
    return "%dx%d@%s" % (width, height, scale)


def _probe_of(content: Dict[str, Any], where: str) -> Dict[str, Any]:
    """What the page's probe read, in the names the e2e test's ``_probe`` gives."""
    try:
        probe = content["probe"]
        found, client, vv, screen = probe["found"], probe["client"], probe["visualViewport"], probe["screen"]
        return {
            "screen_css": [screen["width"], screen["height"]],
            "avail_css": [screen["availWidth"], screen["availHeight"]],
            "values": {"mq_width": found["width"], "mq_height": found["height"], "mq_aspect_x10000": found["aspect-ratio_x10000"],
                       "mq_resolution_x100": found["resolution_x100"], "client_w": client["width"], "client_h": client["height"],
                       "vv_w": vv["width"], "vv_h": vv["height"], "vv_scale": vv["scale"], "vv_left": vv["offsetLeft"], "vv_top": vv["offsetTop"],
                       "vv_page_left": vv["pageLeft"], "vv_page_top": vv["pageTop"]},
        }
    except (KeyError, TypeError) as exc:
        raise ExtractError("%s: the probe of the step maximized lacks %s" % (where, exc))


def read_cell(path: Path, scale: float, panel: str, listed_sha256: Optional[str]) -> Dict[str, Any]:
    """The cell of one ``m`` launch; ``listed_sha256`` is the sha256 the capture's meta.json lists for the file."""
    where = str(path)
    digest = popup.sha256_of(path)
    if listed_sha256 != digest:
        raise ExtractError("%s: sha256 %s, the capture's meta.json lists %s" % (where, digest, listed_sha256))
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("dpr_asked") != scale or raw.get("mode") != "display" or raw.get("launch") != LAUNCH:
        raise ExtractError("%s: dpr_asked %r, mode %r, launch %r: not the %s launch of scale %r" % (where, raw.get("dpr_asked"), raw.get("mode"), raw.get("launch"), LAUNCH, scale))
    if raw.get("error") is not None or raw.get("display", {}).get("dpi_reached") is not True:
        raise ExtractError("%s: the launch carries an error %r or did not reach the scale (dpi_reached %r)" % (where, raw.get("error"), raw.get("display", {}).get("dpi_reached")))
    try:
        maximized = raw["steps"]["maximized"]
        content, native = maximized["content"], maximized["native"]
        window_rect, work_rect = native["window_rect"], native["work_rect"]
        border = -window_rect[0]
        if window_rect[0] != window_rect[1] or window_rect[2] - work_rect[2] != border or window_rect[3] - work_rect[3] != border:
            raise ExtractError("%s: the maximized window rect %r is not the work area %r inflated by one border" % (where, window_rect, work_rect))
        page_dpr = content["devicePixelRatio"]
        ui = formula.js_round(content["mozInnerScreenY"] * page_dpr)
        names = (("ow", "outerWidth"), ("oh", "outerHeight"), ("iw", "innerWidth"), ("ih", "innerHeight"), ("sx", "screenX"), ("sy", "screenY"),
                 ("mx", "mozInnerScreenX"), ("my", "mozInnerScreenY"))
        observed = {key: content[name] for key, name in names}
        if abs(page_dpr - formula.effective_scale(scale)) > 1e-9:
            raise ExtractError("%s: the page reads devicePixelRatio %r, the launch asks %r and Firefox's app units per device pixel make it %r" % (where, page_dpr, scale, formula.effective_scale(scale)))
        settled = {"settled": maximized["settled"], "sizemode_settled": maximized["sizemode_settled"]}
    except (KeyError, TypeError, IndexError) as exc:
        raise ExtractError("%s: the step maximized lacks %s" % (where, exc))
    seen = _probe_of(content, where)
    match = PANEL.match(panel)
    device = (int(match.group(1)), int(match.group(2)))
    work = [work_rect[2], work_rect[3]]
    if work_rect[:2] != [0, 0] or [formula.js_round(work[0] / page_dpr), formula.js_round(work[1] / page_dpr)] != seen["avail_css"]:
        raise ExtractError("%s: the work area of the page %r at scale %r is not the work rect %r the host gave" % (where, seen["avail_css"], scale, work_rect))
    taskbar = formula.js_round(TASKBAR_CSS * scale)
    if device[1] - work[1] != taskbar or work[0] != device[0]:
        raise ExtractError("%s: the work area %r is not the panel %r less a taskbar of %d CSS pixels (%d device pixels)" % (where, work, device, TASKBAR_CSS, taskbar))
    cell = {"kind": "captured", "panel": list(device), "scale": scale, "dpr": page_dpr, "border": border, "ui": ui, "work_device": work, "screen_css": seen["screen_css"], "avail_css": seen["avail_css"],
            "observed": observed, "probe": seen["values"], "capture": settled}
    prove(cell, where)
    return cell


def prove(cell: Dict[str, Any], where: str) -> None:
    """The formula applied to the work area the host gave (device pixels) gives the capture's window, exactly (the one of ``tests/_retail_window_formula.py``)."""
    got = formula.expected_window_device(tuple(cell["work_device"]), cell["scale"], cell["border"], cell["ui"])
    for key, want in cell["observed"].items():
        if abs(got[key] - want) > 0.001:
            raise ExtractError("%s: the formula gives %s %r, the capture reads %r: not a formula of the frame" % (where, key, got[key], want))


def fit_frame_functions(cells: Dict[str, Any]) -> Dict[str, Any]:
    """The frame as a function of the scale, read from the captured cells: the border, and the two bars above the page. The functions must reproduce EVERY captured cell, or the extraction fails.

    * Border: ``round(P x scale) + C`` device pixels, with P and C solved from the captures at scale 1.0 and 2.0 (``P + C`` and ``2P + C``); the captures at the other scales (1.25, 1.5) are the proof.
    * Bars: the two bars captured at scale 1.0 (a device pixel is a CSS pixel there) are the heights in CSS pixels, the compact one and the full one; at any scale the bar is that height times the scale,
      rounded by a rule (``_retail_window_formula.RULES``: the display's scale or the page's, then a rounding); the rules that reproduce every captured bar stay in the file (more than one may: the captures do not tell them apart, and
      ``bar_of_scale`` refuses a size where they differ). Which bar a window has is a function of the work area's height in CSS pixels: the compact one up to the tallest captured with it, the full one from the
      shortest captured with it; the sizes between are not decided (``bar_kind`` refuses them). Above scale 1.5 the full bar is not captured: no runner offers a screen that large (BACKLOG: capture it on a real Windows with a large screen)."""
    for need in (1.0, 2.0):
        if not any(cell["scale"] == need for cell in cells.values()):
            raise ExtractError("no cell at scale %r: the border function is solved from the scales 1.0 and 2.0" % need)
    borders: Dict[float, int] = {}
    for cell in cells.values():
        if borders.setdefault(cell["scale"], cell["border"]) != cell["border"]:
            raise ExtractError("scale %r: the cells read more than one border" % cell["scale"])
    per_scale, constant = borders[2.0] - borders[1.0], 2 * borders[1.0] - borders[2.0]
    border = {"per_scale_px": per_scale, "constant_px": constant, "rounding": "half_up", "solved_on": [1.0, 2.0], "proved_on": sorted(s for s in borders if s not in (1.0, 2.0))}
    for scale, seen in sorted(borders.items()):
        if formula.border_of_scale(border, scale) != seen:
            raise ExtractError("the border is %d device pixels at scale %r, the function round(%d x scale) + %d gives %d: not a function of the scale"
                               % (seen, scale, per_scale, constant, formula.border_of_scale(border, scale)))
    at_one = sorted({cell["ui"] for cell in cells.values() if cell["scale"] == 1.0})
    if len(at_one) != 2:
        raise ExtractError("the bars captured at scale 1.0 are %r: the compact and the full bar are two" % at_one)
    bars: Dict[str, Any] = {"compact_css": at_one[0], "full_css": at_one[1]}
    rules = [rule for rule in formula.RULES if all(cell["ui"] in (formula.device_of_css(bars["compact_css"], cell["scale"], rule), formula.device_of_css(bars["full_css"], cell["scale"], rule))
                                                       for cell in cells.values())]
    if not rules:
        raise ExtractError("no rounding of the two bars (%r CSS pixels) reproduces the bars the cells read: not a function of the scale" % at_one)
    bars["roundings"] = rules
    compact, full = [], []
    for key, cell in cells.items():
        work_css = Fraction(cell["work_device"][1]) / Fraction(cell["dpr"]).limit_denominator(1000)
        kinds = {("compact" if cell["ui"] == formula.device_of_css(bars["compact_css"], cell["scale"], rule) else "full") for rule in rules}
        if len(kinds) != 1:
            raise ExtractError("%s: the bar %d is the compact one by one rounding and the full one by another" % (key, cell["ui"]))
        (compact if kinds.pop() == "compact" else full).append(work_css)
    if not compact or not full or max(compact) >= min(full):
        raise ExtractError("the bar is not a function of the work area's height in CSS pixels: the compact ones reach %s, the full ones start at %s" % (max(compact, default=None), min(full, default=None)))
    bars["compact_up_to_css"], bars["full_from_css"] = float(max(compact)), float(min(full))
    return {"border": border, "bars": bars}


def build(captures: Path, round_name: str, run_url: str, commit: str, also: Sequence[Tuple[str, str, str, Sequence[str]]] = ()) -> Dict[str, Any]:
    """``also`` is the other rounds the scales a round did not take come from, each ``(round, run url, captures commit, [scale folders])``: those folders are read from that round (and its run), every other
    scale folder from the main one. A folder in two rounds, or in none, is refused."""
    source_of: Dict[str, Tuple[str, str, str]] = {}
    for other_round, other_run, other_commit, dirs in also:
        for dpr_dir in dirs:
            if dpr_dir not in dict(SCALE_DIRS) or dpr_dir in source_of:
                raise ExtractError("the scale folder %s is not one of %s, or is given by two rounds" % (dpr_dir, [d for d, _ in SCALE_DIRS]))
            source_of[dpr_dir] = (other_round, other_run, other_commit)
    cells: Dict[str, Any] = {}
    files: List[Dict[str, str]] = []
    skipped: Dict[str, Any] = {}
    offered: Optional[List[List[int]]] = None
    browser: Optional[Dict[str, Any]] = None
    for dpr_dir, scale in SCALE_DIRS:
        this_round, this_run, _ = source_of.get(dpr_dir, (round_name, run_url, commit))
        capture = captures / popup.BROWSER_DIR / this_round
        meta_path = capture / dpr_dir / "meta.json"
        if not meta_path.is_file():
            raise ExtractError("missing %s" % meta_path)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("source_run") != this_run:
            raise ExtractError("%s: the capture comes from the run %r, not %r" % (meta_path, meta.get("source_run"), this_run))
        files.append({"path": "%s/meta.json" % dpr_dir, "sha256": popup.sha256_of(meta_path)})
        skipped[str(scale)] = dict(sorted(meta.get("skipped_resolutions", {}).items()))
        modes = [entry["offered_resolutions"] for entry in meta["display"].values() if isinstance(entry, dict) and "offered_resolutions" in entry]
        if not modes or any(mode != modes[0] for mode in modes) or (offered is not None and modes[0] != offered):
            raise ExtractError("%s: the resolutions the display offers are not the same in every entry and every scale" % meta_path)
        offered = modes[0]
        listed = {name: entry["sha256"] for name, entry in meta["files"].items()}
        for name in sorted(listed):
            panel, launch = name.split("/")[0], name.split("/")[1]
            if launch != LAUNCH or not PANEL.match(panel):
                continue
            path = capture / dpr_dir / name
            if not path.is_file():
                raise ExtractError("missing %s" % path)
            cell = read_cell(path, scale, panel, listed[name])
            raw = json.loads(path.read_text(encoding="utf-8"))
            this = {"firefox_version": raw["firefox_version"], "build_id": raw["build_id"], "installer_sha256": raw["installer_sha256"]}
            if browser not in (None, this):
                raise ExtractError("%s: the cells come from two browsers: %r and %r" % (path, browser, this))
            browser = this
            cell["path"] = "%s/%s" % (dpr_dir, name)
            key = key_of(cell["panel"][0], cell["panel"][1], scale)
            if key in cells:
                raise ExtractError("%s: the cell %s is read twice" % (path, key))
            cells[key] = cell
            files.append({"path": cell["path"], "sha256": popup.sha256_of(path)})
    if not cells:
        raise ExtractError("%s has no %s launch" % (captures / popup.BROWSER_DIR / round_name, LAUNCH))
    functions = fit_frame_functions(cells)
    return {
        "about": "The maximized window of retail Firefox 159.0 on Windows at every (resolution, scale) the window-geometry capture could set, read from the launches `m` by "
                 "scripts/extract_retail_maximized_cells.py; the formula of tests/_retail_window_formula.py reproduces each of them exactly. `offered_resolutions` are the modes the runners' display driver offers and `skipped` what the capture could not set. Never edited by hand.",
        "capture": {"round": round_name, "run": run_url, "retail_captures_commit": commit, "browser": browser,
                    **({"also": [{"round": r, "run": u, "retail_captures_commit": c, "scales": [str(dict(SCALE_DIRS)[d]) for d in dirs]} for r, u, c, dirs in also]} if also else {})},
        "files": files,
        "formula": {"taskbar_css": TASKBAR_CSS, "functions": functions,
                    "about": "The cells of a screen no runner can capture (a resolution the display driver does not offer) are `formula` cells: tests/_retail_window_formula.py applied to the work area "
                             "(the panel less the taskbar) with the border and the bar of the scale given by the functions of the scale fitted to the captured cells here (scripts/extract_retail_maximized_cells.py "
                             "fit_frame_functions), which reproduce every captured cell. LIMIT: above scale 1.5 the full bar is not captured (no runner offers such a screen), so there it is the function, not a capture."},
        "offered_resolutions": offered,
        "skipped": skipped,
        "cells": dict(sorted(cells.items(), key=lambda item: (item[1]["scale"], item[1]["panel"][0], item[1]["panel"][1]))),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--captures", required=True, type=Path)
    parser.add_argument("--round", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--also", action="append", nargs="+", default=[], metavar=("ROUND", "RUN_URL, COMMIT, SCALE_FOLDER..."),
                        help="another round that gives the listed scale folders (for example dpr1.75): ROUND RUN_URL COMMIT dpr1.75")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    try:
        also = []
        for entry in args.also:
            if len(entry) < 4:
                raise ExtractError("--also wants ROUND RUN_URL COMMIT and at least one scale folder, got %r" % (entry,))
            also.append((entry[0], entry[1], entry[2], entry[3:]))
        text = popup.dumps(build(args.captures, args.round, args.run_url, args.commit, also))
    except ExtractError as exc:
        print("EXTRACTION FAILED: %s" % exc, file=sys.stderr)
        return 2
    if args.write:
        DATA_PATH.write_text(text, encoding="utf-8", newline="\n")
        print("wrote %s" % DATA_PATH)
        return 0
    if not DATA_PATH.is_file() or DATA_PATH.read_text(encoding="utf-8") != text:
        print("%s is not what the capture gives" % DATA_PATH, file=sys.stderr)
        return 1
    print("%s is what the capture gives" % DATA_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
