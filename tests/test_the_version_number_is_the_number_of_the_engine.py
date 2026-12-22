"""The first number of this package's version is the number of the engine it drives (decision wrapper-19).

``<engine>.<package number>.<correction>``. A package that says 77 drives ``firefox-77``, and nothing it pulls in can be of another engine.
The number of the engine is read from the seal of the installed core (``invisible_core.seal.active_seal().tag``), never written here.
``problems`` is a pure function of three facts, so the cases below can show it a wrong number, a wrong pin and a seal of another engine.
The publish gate runs this file: the step "the suite" of the job ``gate`` in ``.github/workflows/publish.yml``, which the upload needs.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from invisible_core.seal import active_seal
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

from _engine_tag import engine_number_of_tag

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent
WHY = "The first number of the version is the number of the engine, the same for every part (docs/decisions/wrapper-19)."


def _declared() -> tuple[str, list[str]]:
    """The version of pyproject.toml and every requirement it declares, the extras included."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = [line for group in project.get("optional-dependencies", {}).values() for line in group]
    return project["version"], list(project["dependencies"]) + extras


def problems(version: str, requirements: list[str], seal_tag: str) -> list[str]:
    """What is wrong with the number, one sentence each; empty when nothing is."""
    engine = engine_number_of_tag(seal_tag)
    if engine is None:
        return ["the seal of the installed core has the tag %r, which names no engine: it must be firefox-N. %s" % (seal_tag, WHY)]
    out = []
    first = Version(version).release[0]
    if first != engine:
        out.append("the version %s of this package starts with %d, and must start with %d: the core it installs is sealed to %s. %s"
                   % (version, first, engine, seal_tag, WHY))
    core = [r for r in map(Requirement, requirements) if canonicalize_name(r.name) == "invisible-core"]
    if not core:
        out.append("no requirement names invisible-core, so the engine of an install is not held to %d. %s" % (engine, WHY))
    for requirement in core:
        exact = [s for s in requirement.specifier if s.operator == "=="]
        lower = [s for s in requirement.specifier if s.operator == ">="]
        for spec in exact or lower:
            number = Version(spec.version.removesuffix(".*")).release[0]
            if number != first or number != engine:
                out.append("the requirement %r takes the engine from a core %d, and must take it from a core %d, the number of this version "
                           "(%s) and of the seal (%s). %s" % (str(requirement), number, engine, version, seal_tag, WHY))
        bounded = any(s.operator == "<" and Version(s.version) <= Version(str(first + 1)) for s in requirement.specifier)
        if not exact and not (lower and bounded):
            out.append("the requirement %r can resolve to a core of another first number: write ==%d.x.y, or >=%d.x together with <%d. %s"
                       % (str(requirement), first, first, first + 1, WHY))
    return out


def test_the_number_of_this_package_is_the_number_of_the_engine_of_the_core_it_installs():
    version, requirements = _declared()
    found = problems(version, requirements, active_seal().tag)
    assert not found, "\n".join(found)


@pytest.mark.parametrize("version, requirements, seal_tag", [
    ("77.65.0", ["invisible_core==77.91.0"], "firefox-77"),
    ("77.66.1", ["invisible-core>=77.91,<78"], "firefox-77"),
    ("77.65.0", ["invisible_core==77.91.0"], "firefox-77-candidate"),
])
def test_a_number_that_is_the_engine_s_has_no_problem(version, requirements, seal_tag):
    assert problems(version, requirements, seal_tag) == []


@pytest.mark.parametrize("version, requirements, seal_tag, says", [
    # The number this package had before the rule.
    ("0.65.0", ["invisible_core==77.91.0"], "firefox-77", "starts with 0, and must start with 77"),
    # A pin on the core of another engine.
    ("77.65.0", ["invisible_core==78.92.0"], "firefox-77", "from a core 78, and must take it from a core 77"),
    # A requirement that lets an install take another engine: no upper limit, a wide one, no limit at all.
    ("77.65.0", ["invisible_core>=77.91"], "firefox-77", "another first number"),
    ("77.65.0", ["invisible_core>=77.91,<79"], "firefox-77", "another first number"),
    ("77.65.0", ["invisible_core"], "firefox-77", "another first number"),
    ("77.65.0", ["invisible_core<78"], "firefox-77", "another first number"),
    ("77.65.0", ["psutil>=5.9"], "firefox-77", "no requirement names invisible-core"),
    # The installed core is sealed to another engine.
    ("77.65.0", ["invisible_core==77.91.0"], "firefox-78", "starts with 77, and must start with 78"),
    ("77.65.0", ["invisible_core==77.91.0"], "local", "names no engine"),
])
def test_a_wrong_number_a_wrong_pin_or_a_seal_of_another_engine_is_found(version, requirements, seal_tag, says):
    found = problems(version, requirements, seal_tag)
    assert any(says in p for p in found), found
