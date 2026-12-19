"""The seconds of the file ``tests/gates/dualstack_run_seconds.json`` are made by ``scripts/dualstack_run_seconds.py`` from the zips of the report artifacts of a run, never by hand: a run takes the time of its
``out.json`` minus the time of its ``stderr.txt`` as the zip keeps them, and a run that two legs both made keeps the longer of the two."""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from typing import Dict, Tuple

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import dualstack_run_seconds as seconds  # noqa: E402

pytestmark = pytest.mark.unit


def make_zip(path: Path, entries: Dict[str, Tuple[int, int, int]]) -> Path:
    """A zip with the entries ``name -> (hour, minute, second)`` (the date is the same for all)."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, (hour, minute, second) in entries.items():
            archive.writestr(zipfile.ZipInfo(name, date_time=(2026, 12, 16, hour, minute, second)), b"x")
    return path


def test_a_run_takes_the_time_of_its_out_json_minus_the_time_of_its_stderr(tmp_path):
    path = make_zip(tmp_path / "leg.zip", {
        "dualstack-report/part-1/runs/ours-a.stderr.txt": (9, 26, 10),
        "dualstack-report/part-1/runs/ours-a.out.json": (9, 26, 52),
        "dualstack-report/part-1/runs/retail-cli46_x_network.a.b.stderr.txt": (9, 59, 58),
        "dualstack-report/part-1/runs/retail-cli46_x_network.a.b.out.json": (10, 0, 4),
        "dualstack-report/part-1/dualstack-matrix-linux-1of8.json": (9, 0, 0),
        "dualstack-report/part-1/runs/ours-without-an-end.stderr.txt": (9, 0, 0),
    })
    got, parts = seconds.read_zip(path)
    assert got == {"ours-a": 42.0, "retail-cli46_x_network.a.b": 6.0}, "the name is the file without its suffix; a run with no end has no seconds"
    assert parts == {"part-1"}


def test_a_run_that_two_legs_made_keeps_the_longer(tmp_path):
    one = make_zip(tmp_path / "one.zip", {
        "r/part-1/runs/retail-cli6_standard.stderr.txt": (9, 0, 0), "r/part-1/runs/retail-cli6_standard.out.json": (9, 0, 38),
        "r/part-2/runs/retail-cli6_standard.stderr.txt": (9, 1, 0), "r/part-2/runs/retail-cli6_standard.out.json": (9, 1, 10),
    })
    other = make_zip(tmp_path / "other.zip", {
        "r/part-3/runs/retail-cli6_standard.stderr.txt": (9, 2, 0), "r/part-3/runs/retail-cli6_standard.out.json": (9, 2, 12),
        "r/part-3/runs/ours-b.stderr.txt": (9, 2, 0), "r/part-3/runs/ours-b.out.json": (9, 2, 2),
    })
    got, parts = seconds.read_zips([one, other])
    assert got == {"retail-cli6_standard": 38.0, "ours-b": 2.0}
    assert parts == 3


def test_the_file_has_the_run_the_parts_and_the_names_in_order(tmp_path):
    text = seconds.document("123", {"retail-b": 4.0, "ours-a": 2.0}, 8)
    data = json.loads(text)
    assert list(data) == ["source", "run", "platform", "step_seconds", "seconds"]
    assert data["run"] == "123" and data["run"] in data["source"] and "(8 parts)" in data["source"]
    assert data["platform"] == "linux" and data["step_seconds"] == 2
    assert list(data["seconds"].items()) == [("ours-a", 2.0), ("retail-b", 4.0)]
    assert text.endswith("\n") and "\r" not in text


def test_the_zips_go_in_a_new_folder(tmp_path):
    (tmp_path / "taken").mkdir()
    (tmp_path / "taken" / "a.zip").write_bytes(b"")
    with pytest.raises(SystemExit):
        seconds.main(["1", "--zips-dir", str(tmp_path / "taken"), "--output", str(tmp_path / "out.json")])


def test_the_file_of_a_system_is_made_from_the_zips_of_its_legs_in_one_or_more_runs(tmp_path):
    make_zip(tmp_path / "dualstack-windows-1-111-1.zip", {
        "dualstack-report/runs/ours-a.stderr.txt": (9, 0, 0), "dualstack-report/runs/ours-a.out.json": (9, 0, 4),
        "dualstack-report/runs/retail-clipx_b_standard.stderr.txt": (9, 1, 0), "dualstack-report/runs/retail-clipx_b_standard.out.json": (9, 2, 36),
    })
    make_zip(tmp_path / "dualstack-windows-1-222-1.zip", {
        "dualstack-report/runs/ours-a.stderr.txt": (9, 0, 0), "dualstack-report/runs/ours-a.out.json": (9, 0, 10),
    })
    output = tmp_path / "windows.json"
    assert seconds.main(["111", "222", "--platform", "windows", "--no-download", "--zips-dir", str(tmp_path), "--output", str(output)]) == 0
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["platform"] == "windows" and data["run"] == "111, 222" and "111, 222" in data["source"] and "(2 legs)" in data["source"]
    assert data["seconds"] == {"ours-a": 10.0, "retail-clipx_b_standard": 96.0}, "a run that two runs of the workflow made keeps the longer of the two"


def test_each_system_has_its_own_file_and_its_own_artifacts():
    assert seconds.OUTPUTS == {"linux": seconds.OUTPUT, "windows": seconds.OUTPUT_WINDOWS} and seconds.OUTPUT.name == "dualstack_run_seconds.json"
    assert seconds.OUTPUT_WINDOWS.name == "dualstack_run_seconds_windows.json" and seconds.OUTPUT_WINDOWS.parent == seconds.OUTPUT.parent
    assert json.loads(seconds.document("1", {"ours-a": 2.0}, 8, "linux"))["platform"] == "linux" and "(8 parts)" in json.loads(seconds.document("1", {"ours-a": 2.0}, 8))["source"]
