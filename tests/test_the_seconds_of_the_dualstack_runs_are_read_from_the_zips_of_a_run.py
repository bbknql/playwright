"""The seconds of the file ``tests/gates/dualstack_run_seconds.json`` (and of its Windows twin) are made by ``scripts/dualstack_run_seconds.py`` from the zips of the report artifacts of one or more runs, never by
hand: a run takes the time of its ``out.json`` minus the time of its ``stderr.txt`` as the zip keeps them, and a run that two legs, or two runs, both made keeps the longer of the two. The file names its runs and
their heads and the commit each of them contains; the names of a cell the matrix no longer has are left out."""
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


def test_a_windows_leg_has_its_runs_in_the_report_folder_with_no_part_folders_and_is_one_part(tmp_path):
    """The zip of a Windows leg holds ``dualstack-report/runs/<name>.*`` (one part a job), the zip of a Linux leg ``<report>/part-<n>/runs/<name>.*`` (two parts a job): a part is the folder ``part-<n>`` when the zip has
    them and the zip itself when it has none."""
    one = make_zip(tmp_path / "dualstack-windows-1-7-1.zip", {
        "dualstack-report/runs/ours-a.stderr.txt": (9, 0, 0), "dualstack-report/runs/ours-a.out.json": (9, 0, 12),
        "dualstack-report/runs/retail-clipx_socks5-x_standard.stderr.txt": (9, 1, 0), "dualstack-report/runs/retail-clipx_socks5-x_standard.out.json": (9, 2, 36),
    })
    other = make_zip(tmp_path / "dualstack-windows-2-7-1.zip", {
        "dualstack-report/runs/ours-b.stderr.txt": (9, 0, 0), "dualstack-report/runs/ours-b.out.json": (9, 0, 4),
        "dualstack-report/runs/ours-a.stderr.txt": (9, 5, 0), "dualstack-report/runs/ours-a.out.json": (9, 5, 20),
    })
    got, held = seconds.read_zip(one)
    assert got == {"ours-a": 12.0, "retail-clipx_socks5-x_standard": 96.0} and held == {one.name}, "the runs of a zip with no part folder are one part, the zip"
    got, parts = seconds.read_zips([one, other])
    assert got == {"ours-a": 20.0, "retail-clipx_socks5-x_standard": 96.0, "ours-b": 4.0}, "a run that two legs made keeps the longer"
    assert parts == 2, "two zips with no part folder are two parts"


def test_a_zip_with_part_folders_counts_the_folders_and_not_the_zip(tmp_path):
    path = make_zip(tmp_path / "leg.zip", {
        "dualstack-report/part-1/runs/ours-a.stderr.txt": (9, 0, 0), "dualstack-report/part-1/runs/ours-a.out.json": (9, 0, 2),
        "dualstack-report/part-2/runs/ours-b.stderr.txt": (9, 0, 0), "dualstack-report/part-2/runs/ours-b.out.json": (9, 0, 2),
    })
    assert seconds.read_zip(path)[1] == {"part-1", "part-2"}
    assert seconds.read_zips([path])[1] == 2


def test_the_file_of_windows_says_windows_and_its_parts():
    data = json.loads(seconds.document("456", {"ours-a": 2.0}, 4, "windows"))
    assert list(data) == ["source", "run", "platform", "step_seconds", "seconds"]
    assert data["platform"] == "windows" and data["run"] == "456" and "The Windows legs of run 456" in data["source"] and "(4 parts)" in data["source"] and "Linux" not in data["source"]
    assert json.loads(seconds.document("456", {"ours-a": 2.0}, 8))["platform"] == "linux", "the system is Linux when none is said"
    assert "The Linux legs of run 456" in json.loads(seconds.document("456", {}, 8))["source"]


def test_each_system_has_its_artifacts_its_parts_and_its_file():
    assert seconds.artifact_prefix("linux") == "dualstack-linux-" and seconds.artifact_prefix("windows") == "dualstack-windows-"
    assert seconds.PARTS == {"linux": 14, "windows": 6}
    assert seconds.OUTPUTS["linux"] == seconds.OUTPUT == seconds.ROOT / "tests" / "gates" / "dualstack_run_seconds.json"
    assert seconds.OUTPUTS["windows"] == seconds.ROOT / "tests" / "gates" / "dualstack_run_seconds_windows.json"


def test_the_artifacts_downloaded_are_those_of_the_system_asked(tmp_path, monkeypatch):
    listed = [{"name": name, "id": n, "expired": expired} for n, (name, expired) in enumerate([
        ("dualstack-linux-1-9-1", False), ("dualstack-windows-1-9-1", False), ("dualstack-windows-2-9-1", False), ("dualstack-windows-3-9-1", True), ("dualstack-run-seconds-9-1", False)])]
    asked = []

    def fake_gh(*args):
        asked.append(args[0])
        return json.dumps({"artifacts": listed}).encode() if "/artifacts?" in args[0] else b"zip"

    monkeypatch.setattr(seconds, "gh", fake_gh)
    got = seconds.download("o/r", "9", tmp_path, "windows")
    assert [p.name for p in got] == ["dualstack-windows-1-9-1.zip", "dualstack-windows-2-9-1.zip"], "Windows: its artifacts that have not expired, and no other"
    other = tmp_path / "linux"
    other.mkdir()
    assert [p.name for p in seconds.download("o/r", "9", other)] == ["dualstack-linux-1-9-1.zip"], "Linux is the system when none is said"


def test_the_file_of_a_system_is_written_where_that_system_keeps_it_and_the_other_is_left_alone(tmp_path, monkeypatch):
    zips = tmp_path / "zips"
    zips.mkdir()
    make_zip(zips / "dualstack-windows-1-3-1.zip", {"dualstack-report/runs/ours-a.stderr.txt": (9, 0, 0), "dualstack-report/runs/ours-a.out.json": (9, 0, 6)})
    windows, linux = tmp_path / "windows.json", tmp_path / "linux.json"
    monkeypatch.setitem(seconds.OUTPUTS, "windows", windows)
    monkeypatch.setitem(seconds.OUTPUTS, "linux", linux)
    asked = []
    monkeypatch.setattr(seconds, "unmeasured", lambda got, platform="linux": asked.append(platform) or [])
    monkeypatch.setattr(seconds, "catalogue_names", lambda platform="linux": ["ours-a"])
    monkeypatch.setattr(seconds, "heads_after", lambda repo, runs, after: {run: "b" * 40 for run in runs})
    assert seconds.main(["3", "--platform", "windows", "--zips-dir", str(zips), "--no-download"]) == 0
    assert asked == ["windows"], "the runs the matrix makes are listed for the system asked"
    assert json.loads(windows.read_text(encoding="utf-8"))["platform"] == "windows" and json.loads(windows.read_text(encoding="utf-8"))["seconds"] == {"ours-a": 6.0}
    assert not linux.exists(), "the file of the other system is not written"


@pytest.mark.parametrize("platform", ["linux", "windows"])
def test_the_runs_with_no_seconds_are_those_of_the_division_of_the_system_asked(platform):
    names = seconds.unmeasured({}, platform)
    assert names and len(names) == len(set(names))
    assert seconds.unmeasured({name: 2.0 for name in names}, platform) == []
    assert seconds.unmeasured({name: 2.0 for name in names[1:]}, platform) == names[:1]


FIX = "a" * 40
AFTER_FIX, BEFORE_FIX = "c" * 40, "d" * 40


def fake_github(monkeypatch, heads, statuses):
    """The runs of the workflow (``heads``: run id -> head commit) and the comparison of FIX with each head (``statuses``: head -> status of GitHub); every call is kept in the list it returns."""
    asked = []

    def fake_gh(*args):
        asked.append(args[0])
        if "/compare/" in args[0]:
            head = args[0].rpartition("...")[2]
            return json.dumps({"status": statuses[head]}).encode()
        return json.dumps({"head_sha": heads[args[0].rpartition("/")[2]]}).encode()

    monkeypatch.setattr(seconds, "gh", fake_gh)
    return asked


def test_a_run_made_before_the_commit_of_the_correction_stops_the_script_and_nothing_is_written_or_downloaded(tmp_path, monkeypatch):
    asked = fake_github(monkeypatch, {"1": AFTER_FIX, "2": BEFORE_FIX}, {AFTER_FIX: "ahead", BEFORE_FIX: "diverged"})
    out = tmp_path / "out.json"
    with pytest.raises(SystemExit) as stopped:
        seconds.main(["1", "2", "--platform", "windows", "--after", FIX, "--zips-dir", str(tmp_path / "zips"), "--output", str(out)])
    assert "run 2 was made before the commit " + FIX in str(stopped.value) and "run 1" not in str(stopped.value)
    assert not out.exists() and not (tmp_path / "zips").exists() and not any("/artifacts" in call for call in asked), "no zip was asked for and nothing was written"
    for status, contained in (("ahead", True), ("identical", True), ("behind", False), ("diverged", False)):
        fake_github(monkeypatch, {}, {AFTER_FIX: status})
        assert seconds.contains("o/r", FIX, AFTER_FIX) is contained


def test_the_file_of_several_runs_names_them_with_their_heads_and_the_commit_they_contain_and_keeps_the_longest_second_of_each_name(tmp_path, monkeypatch):
    fake_github(monkeypatch, {"1": AFTER_FIX, "2": "e" * 40}, {AFTER_FIX: "ahead", "e" * 40: "identical"})
    zips = tmp_path / "zips"
    made = {}

    def fake_download(repo, run, folder, platform="linux"):
        made[run] = make_zip(folder / ("dualstack-windows-1-%s-1.zip" % run), {"r/runs/ours-a.stderr.txt": (9, 0, 0), "r/runs/ours-a.out.json": (9, 0, 6 if run == "1" else 20), "r/runs/ours-b.stderr.txt": (9, 0, 0), "r/runs/ours-b.out.json": (9, 0, 4)})
        return [made[run]]

    monkeypatch.setattr(seconds, "download", fake_download)
    monkeypatch.setattr(seconds, "catalogue_names", lambda platform="linux": ["ours-a", "ours-b"])
    out = tmp_path / "out.json"
    assert seconds.main(["1", "2", "--platform", "windows", "--after", FIX, "--zips-dir", str(zips), "--output", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert list(data) == ["source", "run", "runs", "after", "platform", "step_seconds", "seconds"]
    assert data["run"] == "1, 2" and data["runs"] == [{"run": "1", "head": AFTER_FIX}, {"run": "2", "head": "e" * 40}] and data["after"] == FIX
    assert data["seconds"] == {"ours-a": 20.0, "ours-b": 4.0}, "the longest of each name across the runs"
    assert "runs 1, 2" in data["source"] and "(2 legs)" in data["source"]


def test_the_names_of_a_cell_the_matrix_no_longer_has_are_left_out_and_said(tmp_path, monkeypatch, capsys):
    fake_github(monkeypatch, {"1": AFTER_FIX}, {AFTER_FIX: "ahead"})
    zips = tmp_path / "zips"
    zips.mkdir()
    make_zip(zips / "dualstack-windows-1-1-1.zip", {"r/runs/ours-a.stderr.txt": (9, 0, 0), "r/runs/ours-a.out.json": (9, 0, 6), "r/runs/ours-gone.stderr.txt": (9, 0, 0), "r/runs/ours-gone.out.json": (9, 1, 0)})
    monkeypatch.setattr(seconds, "catalogue_names", lambda platform="linux": ["ours-a", "ours-new"])
    out = tmp_path / "out.json"
    assert seconds.main(["1", "--platform", "windows", "--after", FIX, "--zips-dir", str(zips), "--no-download", "--output", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["seconds"] == {"ours-a": 6.0}, "the run of the cell that left the matrix does not enter the file"
    err = capsys.readouterr().err
    assert "left out: ours-gone" in err and "no seconds for ours-new" in err


def test_the_catalogue_names_are_the_runs_of_the_division_of_the_system_and_the_file_of_windows_has_only_them():
    for platform in ("linux", "windows"):
        names = seconds.catalogue_names(platform)
        assert names and len(names) == len(set(names))
    held = json.loads(seconds.OUTPUTS["windows"].read_text(encoding="utf-8"))
    assert set(held["seconds"]) <= set(seconds.catalogue_names("windows")), "a name in the file of Windows that the matrix does not run on Windows"
