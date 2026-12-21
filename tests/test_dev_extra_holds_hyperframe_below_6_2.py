"""The `dev` extra holds hyperframe below 6.2, because h2 4.4.1 cannot take the frame hyperframe 6.2 now parses.

The unit legs install `.[dev]` without a lock. With only `h2>=4,<5` there, a new hyperframe release reaches the legs on its own day: 6.2.0 parses PRIORITY_UPDATE
(RFC 9218; Firefox sends it) as PriorityUpdateFrame, h2 4.4.1 has no handler for it, and tests/_wire_capture.py gets a KeyError from h2/connection.py in
receive_data, so the server closes and the client of test_wire_capture sees a ConnectionResetError. The extra must carry an upper bound below 6.2 on hyperframe
until h2 handles that frame. Reads pyproject.toml only; the known-bad inputs are the extra as it was (no bound on hyperframe) and bounds that still let 6.2 in.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.version import Version

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent


def hyperframe_bound_problem(pyproject_text: str) -> str | None:
    """None when the dev extra keeps hyperframe below 6.2, else the reason it does not."""
    extra = tomllib.loads(pyproject_text)["project"]["optional-dependencies"]["dev"]
    found = [Requirement(line) for line in extra if Requirement(line).name == "hyperframe"]
    if not found:
        return "the dev extra has no requirement on hyperframe"
    for req in found:
        if req.specifier.contains(Version("6.2.0"), prereleases=True):
            return f"{req} still lets hyperframe 6.2.0 in"
    return None


def _with_dev(dev: list[str]) -> str:
    quoted = ", ".join(f'"{d}"' for d in dev)
    return f'[project]\nname = "x"\nversion = "1"\n\n[project.optional-dependencies]\ndev = [{quoted}]\n'


def test_the_dev_extra_keeps_hyperframe_below_6_2():
    assert hyperframe_bound_problem((ROOT / "pyproject.toml").read_text(encoding="utf-8")) is None


@pytest.mark.parametrize("dev", [
    ["h2>=4,<5"],
    ["h2>=4,<5", "hyperframe>=6.1"],
    ["h2>=4,<5", "hyperframe>=6.1,<7"],
    ["h2>=4,<5", "hyperframe>=6.1,<=6.2.0"],
])
def test_a_dev_extra_that_lets_hyperframe_6_2_in_is_red(dev):
    assert hyperframe_bound_problem(_with_dev(dev)) is not None


@pytest.mark.parametrize("dev", [["hyperframe>=6.1,<6.2"], ["hyperframe==6.1.0"], ["h2>=4,<5", "hyperframe<6.2"]])
def test_a_dev_extra_that_holds_hyperframe_below_6_2_is_green(dev):
    assert hyperframe_bound_problem(_with_dev(dev)) is None
