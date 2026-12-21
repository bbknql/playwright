#!/usr/bin/env python3
"""Rewrites the file of the seconds each browser run of the dual-stack matrix took on the legs of one system in one or more runs of the workflow, from the report artifacts of those runs:
``tests/gates/dualstack_run_seconds.json`` for Linux, ``tests/gates/dualstack_run_seconds_windows.json`` for Windows.

    python scripts/dualstack_run_seconds.py RUN_ID [RUN_ID ...] --zips-dir NEW_EMPTY_FOLDER [--platform linux|windows] [--after COMMIT] [--repo OWNER/NAME] [--output FILE]

The zips of the artifacts ``dualstack-<platform>-*`` of the run (``--platform``, Linux by default) are downloaded (``gh api``, one file each: ``gh run download`` extracts them and loses the times the zip keeps)
into ``--zips-dir``, which must be new or empty. In the zip of a leg each browser run ``runs/<name>`` has the file ``<name>.stderr.txt``, made when the run starts, and ``<name>.out.json``, made when it ends: the
seconds of the run are the difference of the two times as the zip keeps them (a step of 2 s). A part is the folder ``part-<n>`` when the zip has them (the Linux legs run two parts each), and the zip itself when it
has none (a Windows leg runs one part). A run that two legs, or two runs of the workflow, both made keeps the longer of the two. ``--no-download`` reads the zips already in ``--zips-dir``.

The names are those of the report files (``_dualstack_matrix.run_name``). Only the names the matrix runs on the system now (``plan_parts`` of ``cells_catalogue``, in the parts of its rows of ``ci/required-suites.json``:
14 on Linux, 6 on Windows) enter the file: the seconds of a run of a cell that is no longer in the matrix are printed on stderr and left out. The names the matrix runs on the system that the zips give no seconds for are
printed, one by one, on stderr: a run with no measure costs, in the division, the seconds of the longest measured run.

The file says which runs it was made from and the head commit of each (``runs``), and the commit (``after``) that every one of them must contain: a run made before it measured another browser (the commit that
corrected the WebRTC probe of the control changed the seconds of the retail runs behind a SOCKS5 proxy on Windows from about 96 s to about 5 s). Each run is checked before any zip is downloaded, with the API of
GitHub (the comparison of ``--after`` with the head of the run), and a run that does not contain the commit, or whose head cannot be compared, stops the script: nothing is written.

What this script does NOT make: ``tests/gates/dualstack_run_seconds.json`` as it is now. That file is made from the Linux legs of a run of the GATE of the series (run 50691081411), whose report artifacts are named
``dualstack-report-wrapper.e2e.dualstack.linux.<n>``, not ``dualstack-linux-*`` (here: "has no artifact dualstack-linux-*"); in them ``stderr.txt`` is written when the launch of the browser returns, after the 30 s wait of
a new profile behind a proxy, so start-to-end says 4 s for a run of 38 s. The seconds of that file are the time between the end of the run before it in the same part and its own end (``out.json``, a step of 2 s; the
first run of a part is not measured), and the file carries the ``wrapper_ref`` of the run, which ``document`` here does not write. Its ``source`` field says it. This script has not been changed to make that method:
until it is, the file is not regenerable by it, and a regeneration is checked by recomputing the seconds that way from the zips of the run the file names (197 of 197 names equal when it was checked) and not by running this script.
The Windows file (``dualstack_run_seconds_windows.json``), made from legs that run one part and one run per part, is the one this script does make.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = {"linux": ROOT / "tests" / "gates" / "dualstack_run_seconds.json", "windows": ROOT / "tests" / "gates" / "dualstack_run_seconds_windows.json"}
OUTPUT = OUTPUTS["linux"]
PARTS = {"linux": 14, "windows": 6}      # the parts of the division of each system: the rows ``wrapper.e2e.dualstack.<system>.*`` of ci/required-suites.json
REPO = "oss-invisible/playwright"
#: The commit every run the seconds are read from must contain: the one that corrected the WebRTC probe of the control, after which a retail run behind a SOCKS5 proxy on Windows takes about 5 s and not about 96 s.
AFTER = "3afc2ca8c0f4696d2d14a42f83233112884ef948"
PLATFORM = "linux"
STEP_SECONDS = 2
START, END = ".stderr.txt", ".out.json"

SOURCE = ("The %(system)s legs of %(which)s of the dual-stack matrix (%(parts)d %(unit)s): the seconds each browser run took, read from the report artifacts of the legs. The file stderr.txt of a run is made when it "
          "starts and its out.json when it ends, so the seconds are the difference of the two times as the zip of the artifact keeps them (a step of %(step)d s); a run that two legs, or two runs, both made keeps the "
          "longer of the two. The names are those of the report files (``run_name``), those of the cells the matrix has now.")


def artifact_prefix(platform: str) -> str:
    """The start of the name of the report artifacts of a system's legs."""
    return "dualstack-%s-" % platform


def moment(info: zipfile.ZipInfo) -> datetime.datetime:
    return datetime.datetime(*info.date_time)


def read_zip(path: Path) -> Tuple[Dict[str, float], Set[str]]:
    """The seconds of each browser run in one zip (the longer one when the zip holds a name twice, in two parts) and the parts it holds runs of: a part is the folder ``part-<n>`` when the zip has them, and the zip
    itself when it has none (the runs are then in ``<report>/runs``, the one part of a Windows leg)."""
    starts: Dict[Tuple[str, str], datetime.datetime] = {}
    ends: Dict[Tuple[str, str], datetime.datetime] = {}
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            folder, _, file = info.filename.rpartition("/")
            if not folder.endswith("/runs") and folder != "runs":
                continue
            for suffix, into in ((START, starts), (END, ends)):
                if file.endswith(suffix):
                    into[(folder, file[: -len(suffix)])] = moment(info)
    seconds: Dict[str, float] = {}
    parts: Set[str] = set()
    for key in sorted(starts.keys() & ends.keys()):
        folder, name = key
        taken = (ends[key] - starts[key]).total_seconds()
        seconds[name] = max(seconds.get(name, 0.0), taken)
        segments = folder.split("/")
        parent = segments[-2] if len(segments) > 1 else ""
        parts.add(parent if parent.startswith("part-") else path.name)
    return seconds, parts


def read_zips(paths: Iterable[Path]) -> Tuple[Dict[str, float], int]:
    """The seconds of every run in the zips (the longest when more than one made it) and the number of parts they hold runs of."""
    seconds: Dict[str, float] = {}
    parts: Set[str] = set()
    for path in paths:
        got, held = read_zip(path)
        for name, taken in got.items():
            seconds[name] = max(seconds.get(name, 0.0), taken)
        parts |= held
    return seconds, len(parts)


def document(run: str, seconds: Dict[str, float], parts: int, platform: str = PLATFORM, heads: Optional[Dict[str, str]] = None, after: Optional[str] = None) -> str:
    """The text of the file: the keys in the order of the first file (``source``, ``run``, ``platform``, ``step_seconds``, ``seconds``), the seconds by name. ``run`` is the id of the run, or the ids of the runs
    (comma and space between them) the longest seconds of each name were taken from. With ``heads`` (``{run id: head commit}``) and ``after`` the file also says them: ``runs`` (each run and its head) and ``after`` (the commit
    each of them contains), after ``run``."""
    which = ("run %s" if not heads or len(heads) == 1 else "runs %s") % run
    data: Dict[str, object] = {"source": SOURCE % {"system": platform.capitalize(), "which": which, "parts": parts, "unit": "parts" if not heads or len(heads) == 1 else "legs", "step": STEP_SECONDS}, "run": run}
    if heads is not None:
        data["runs"] = [{"run": number, "head": head} for number, head in heads.items()]
        data["after"] = after
    data.update({"platform": platform, "step_seconds": STEP_SECONDS, "seconds": dict(sorted(seconds.items()))})
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def gh(*args: str) -> bytes:
    return subprocess.run(["gh", "api", *args], check=True, stdout=subprocess.PIPE).stdout


def download(repo: str, run: str, folder: Path, platform: str = PLATFORM) -> List[Path]:
    """The zips of the artifacts ``dualstack-<platform>-*`` of the run, each in ``folder`` as ``<name>.zip``."""
    prefix = artifact_prefix(platform)
    found: List[dict] = []
    page = 1
    while True:
        listed = json.loads(gh("repos/%s/actions/runs/%s/artifacts?per_page=100&page=%d" % (repo, run, page)))["artifacts"]
        found += listed
        if len(listed) < 100:
            break
        page += 1
    wanted = [a for a in found if a["name"].startswith(prefix) and not a["expired"]]
    if not wanted:
        raise SystemExit("run %s has no artifact %s* that has not expired" % (run, prefix))
    paths = []
    for artifact in sorted(wanted, key=lambda a: a["name"]):
        path = folder / (artifact["name"] + ".zip")
        path.write_bytes(gh("repos/%s/actions/artifacts/%d/zip" % (repo, artifact["id"])))
        paths.append(path)
    return paths


def catalogue_names(platform: str = PLATFORM) -> List[str]:
    """The names of the browser runs the matrix makes on ``platform`` now (every part of its division: ``PARTS``), in the order of the division."""
    sys.path.insert(0, str(ROOT / "tests"))
    import _dualstack_matrix as matrix
    return list(dict.fromkeys(name for part in matrix.plan_parts(matrix.cells_catalogue(), PARTS[platform], platform) for name, _visits in part.named_runs))


def unmeasured(seconds: Dict[str, float], platform: str = PLATFORM) -> List[str]:
    """The names of the browser runs the matrix makes on ``platform`` that ``seconds`` does not hold."""
    return [name for name in catalogue_names(platform) if name not in seconds]


def head_of(repo: str, run: str) -> str:
    """The commit (40 hexadecimal digits) the run of the workflow was made on."""
    head = json.loads(gh("repos/%s/actions/runs/%s" % (repo, run)))["head_sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise SystemExit("run %s has no head commit of 40 hexadecimal digits: %r" % (run, head))
    return head


def contains(repo: str, after: str, head: str) -> bool:
    """Whether ``head`` has ``after`` among its ancestors or is it (the comparison of GitHub says ``ahead`` or ``identical`` for the head against ``after``); a comparison that GitHub cannot make is an error."""
    status = json.loads(gh("repos/%s/compare/%s...%s" % (repo, after, head)))["status"]
    return status in ("ahead", "identical")


def heads_after(repo: str, runs: Sequence[str], after: str) -> Dict[str, str]:
    """``{run: head}`` of the runs, each of which must contain ``after``: a run made before it is refused, all of them named, and a head that cannot be compared stops the script as well."""
    heads = {run: head_of(repo, run) for run in runs}
    before = [run for run, head in heads.items() if not contains(repo, after, head)]
    if before:
        raise SystemExit("run %s was made before the commit %s (heads %s): its seconds are those of another browser, and nothing is written" % (", ".join(before), after, ", ".join(heads[run][:8] for run in before)))
    return heads


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("runs", nargs="+", metavar="run", help="the id of the run of the workflow (several: the longest seconds of each name)")
    parser.add_argument("--zips-dir", required=True, type=Path, help="a new or empty folder for the zips")
    parser.add_argument("--repo", default=REPO)
    parser.add_argument("--after", default=AFTER, help="the commit every run must contain (default: the one that corrected the WebRTC probe of the control)")
    parser.add_argument("--platform", choices=sorted(PARTS), default=PLATFORM, help="the system whose legs are read (default: linux)")
    parser.add_argument("--output", type=Path, default=None, help="the file to write (default: the file of the system in tests/gates)")
    parser.add_argument("--no-download", action="store_true", help="read the zips already in --zips-dir")
    args = parser.parse_args(argv)
    output = args.output or OUTPUTS[args.platform]
    if not re.fullmatch(r"[0-9a-f]{40}", args.after):
        parser.error("--after is a commit of 40 hexadecimal digits")
    if len(set(args.runs)) != len(args.runs):
        parser.error("a run is named twice")
    if args.no_download:
        zips = sorted(args.zips_dir.glob("*.zip"))
        if not zips:
            parser.error("--no-download: no zip in %s" % args.zips_dir)
        heads = heads_after(args.repo, args.runs, args.after)
    else:
        if args.zips_dir.exists() and any(args.zips_dir.iterdir()):
            parser.error("%s is not empty: the zips go in a new folder" % args.zips_dir)
        heads = heads_after(args.repo, args.runs, args.after)      # before any download: a run made before the commit stops the script with nothing on disk
        args.zips_dir.mkdir(parents=True, exist_ok=True)
        zips = [path for run in args.runs for path in download(args.repo, run, args.zips_dir, args.platform)]
    seconds, parts = read_zips(zips)
    if not seconds:
        raise SystemExit("the zips hold no browser run (no <name>%s with its <name>%s)" % (START, END))
    known = set(catalogue_names(args.platform))
    for name in sorted(name for name in seconds if name not in known):
        print("left out: %s is a run of a cell the matrix no longer has on %s" % (name, args.platform), file=sys.stderr)
    seconds = {name: taken for name, taken in seconds.items() if name in known}
    output.write_text(document(", ".join(args.runs), seconds, parts, args.platform, heads, args.after), encoding="utf-8", newline="\n")
    print("%s: %d runs from %d zips of %d runs, %d parts" % (output, len(seconds), len(zips), len(args.runs), parts))
    missing = unmeasured(seconds, args.platform)
    for name in missing:
        print("no seconds for %s" % name, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
