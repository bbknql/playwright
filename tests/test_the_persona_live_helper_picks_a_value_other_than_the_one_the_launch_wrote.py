"""`other_than_born` (tests/_persona_live.py): the helper by which the e2e tests of the persona file choose the zone and the languages they change to.

A launch with no `timezone=` takes its zone from the exit it measures, so a test cannot know in advance which value is the born one; the helper
takes the first candidate that is neither the born value nor one of the values the test names beside it, and refuses when none is left.

Known-bad: a helper that returns the born value; one that returns a value of `apart`; one that returns None or a default when no candidate is left;
the old tests, which wrote a fixed zone that the launch could already hold (no change, and a green test that proved nothing).
"""
from __future__ import annotations

import pytest

from _persona_live import other_than_born

pytestmark = pytest.mark.unit

ZONES = ("Asia/Tokyo", "Pacific/Auckland", "America/Chicago")


def test_the_first_candidate_is_chosen_when_it_is_not_the_one_the_launch_wrote():
    assert other_than_born("zone", "Europe/Rome", ZONES) == "Asia/Tokyo"


def test_the_next_candidate_is_chosen_when_the_first_is_the_born_one():
    assert other_than_born("zone", "Asia/Tokyo", ZONES) == "Pacific/Auckland"


def test_a_candidate_named_apart_is_skipped_with_the_born_one_and_the_third_is_chosen():
    assert other_than_born("zone", "Asia/Tokyo", ZONES, apart=("Pacific/Auckland",)) == "America/Chicago"


def test_no_candidate_left_is_a_refusal_that_names_the_born_value_and_the_values_apart():
    with pytest.raises(AssertionError, match=r"no zone among .* differs from the one the launch wrote \('Asia/Tokyo'\) and from \('Pacific/Auckland', 'America/Chicago'\)"):
        other_than_born("zone", "Asia/Tokyo", ZONES, apart=("Pacific/Auckland", "America/Chicago"))
