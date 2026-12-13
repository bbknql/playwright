"""The JSON files of the repository are in English, as its code is.

The language gate (``python -m invisible_core.english``) reads the extensions of ``english.EXTENSIONS``, and ``.json`` is none of them, so the prose of a JSON file, such as the ``why`` and the ``closes`` of
``tests/gates/dualstack_known_differences.json``, is never seen by it. This test reads every JSON file git tracks with the gate's own words, exclusions and threshold (two different words in one file), and each
``why`` and ``closes`` under ``tests/gates/`` and ``ci/`` more closely: one word in one text is enough. It knows the words the gate knows, so a short line with none of them is not seen.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, List, Tuple

import pytest

from invisible_core import english

ROOT = Path(__file__).resolve().parents[1]
#: The keys whose values are prose.
PROSE = ("why", "closes")


def prose_of(value: Any, at: str = "") -> List[Tuple[str, str]]:
    """Every text under a key of ``PROSE`` anywhere in ``value``, with its place."""
    if isinstance(value, list):
        return [found for i, item in enumerate(value) for found in prose_of(item, "%s[%d]" % (at, i))]
    if isinstance(value, dict):
        return [("%s.%s" % (at, k), v) for k, v in value.items() if k in PROSE and isinstance(v, str)] + [found for k, v in value.items() for found in prose_of(v, "%s.%s" % (at, k))]
    return []


def italian_prose(value: Any) -> List[str]:
    return ["%s: %s in %r" % (at, ", ".join(sorted(english.italian_words(text))), text) for at, text in prose_of(value) if english.italian_words(text)]


def json_files() -> List[str]:
    return [str(p).replace("\\", "/") for p in english.tracked(ROOT) if str(p).endswith(".json")]


def test_every_json_file_git_tracks_is_in_english():
    own = english.config_for(ROOT)
    files = json_files()
    assert "tests/gates/dualstack_known_differences.json" in files, "the scan reads the file this test was written for"
    found = english.scan(ROOT, files, english.Config(excluded=own.excluded, marker=own.marker, extensions=(".json",)))
    assert found == [], "JSON files that are not in English (the repository is public and English-only): translate them. %s" % found


def test_every_why_and_closes_of_the_gates_is_in_english():
    files = [f for f in json_files() if f.startswith("tests/gates/") or f.startswith("ci/")]
    problems = ["%s%s" % (f, line) for f in files for line in italian_prose(json.loads((ROOT / f).read_text(encoding="utf-8")))]
    assert problems == [], "\n".join(problems)


@pytest.mark.parametrize("closes, found", [("74: il browser risolve anche con HTTP", ["[0].closes: anche in '74: il browser risolve anche con HTTP'"]), ("74: the browser resolves the names", [])])
def test_one_italian_word_in_one_text_is_found_and_named_with_its_place(closes, found):
    assert italian_prose([{"cell": "anche", "closes": closes, "why": "a reason"}]) == found, "only the prose is read, not the name of a cell"
