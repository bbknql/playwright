"""The verdicts of the twin of what a page reads while the client holds the bodies of its responses see each defect, and only a defect.

``tests/test_the_response_bodies_the_client_holds_are_not_read_by_a_page_e2e.py`` decides in pure functions over two records (retail Firefox 159 first, ours second): ``_own_problems`` (what is wrong
with the record of one browser), ``_compare`` (ours against retail, the limits measured from retail's own spread in the run), ``_verdict`` (the message, or BROKEN CONTROL when the reference itself
gives no reading) and ``_statistics`` (``x``, ``y`` and the mean of the lowest 90% of the durations of the cache hits). Without a browser, with records made here, this file proves what that verdict says:

* ours equal to retail is green;
* each reading that must be the same, or inside its limit, is red when it is not, and the message names the reading: ``estimate()`` that moves in ours, ``usage`` other than retail's, a field
  of a cache hit that differs, the duration of the cache hit, ``x``, ``y``, a LARGE load that has 99 entries, a body that is not 1 MiB;
* the limit of the time of a hit is the one of the module docstring: the mean of the lowest 90% of the 200 durations of ours is less than the same mean of retail plus one tick of the page's clock
  (1 ms), before and after the bodies. Half a tick longer is green, one tick longer is red, and one tick longer is red also when one hit of retail took 9 ms (the longest tenth is left out of the
  mean, so a pause of the reference does not widen the limit); the data of a run of the candidate (ours 2, 2, 2, 1, 2 ms against retail's 1 ms, each repeated up to 200 hits) is green, with the
  difference of the two means recorded;
* the limit of ``x`` and ``y`` is retail's median plus the range of retail's own values (its largest less its smallest). Ours AT the limit is green and a thousandth of a millisecond above it is red;
* a retail that does not give the readings of a reference (``estimate()`` that moved, two requests for the cached resource, a LARGE load of 99 entries, bodies that were not all served) is BROKEN
  CONTROL and no finding about ours.
"""
from __future__ import annotations

import pytest

import test_the_response_bodies_the_client_holds_are_not_read_by_a_page_e2e as twin
from _stock_twin import BrokenControl

pytestmark = pytest.mark.unit

CASE = "1920x1080-dpr1.0"
THOUSANDTH = 0.001
PHASES = ["redirect", "domainLookup", "connect", "requestToResponse"]
#: Retail's own values: the hits of each stage last 1 ms, 5 rounds of ``load_LARGE - load_SMALL`` (median 30, range 40: limit 70), 5 rounds of ``y`` (median 3, range 4: limit 7).
RETAIL_HITS = [1.0] * twin.CACHE_HITS
RETAIL_DIFFS = [10.0, 20.0, 30.0, 40.0, 50.0]
RETAIL_YS = [1.0, 2.0, 3.0, 4.0, 5.0]
LIMIT_X, LIMIT_Y = 70.0, 7.0
STAGES = ["before", "after"]


def _hit(duration):
    return {"transferSize": 0, "encodedBodySize": twin.CACHED_BYTES, "decodedBodySize": twin.CACHED_BYTES, "zero_phases": list(PHASES), "duration": duration}


def _round(diff, y):
    small = {"load": 100.0, "count": twin.BODIES, "sizes": [twin.SMALL_BYTES], "durations": [0.1] * twin.BODIES}
    big = {"load": 100.0 + diff, "count": twin.BODIES, "sizes": [twin.MIB], "durations": [y] * twin.BODIES}
    return {"small": small, "big": big}


def _restat(record):
    """The record's statistics from its rounds and hits, as ``_measure`` makes them."""
    record["statistics"] = twin._statistics(record["rounds"], record["cache_hit"])
    return record


def _record(hits_before=RETAIL_HITS, hits_after=RETAIL_HITS, diffs=RETAIL_DIFFS, ys=RETAIL_YS, usage=4096):
    """One browser's record, as ``_measure`` returns it, from the numbers given."""
    record = {"estimate": {"before": {"usage": usage, "quota": 1 << 30}, "after": {"usage": usage, "quota": 1 << 30}},
              "cache_hit": {"before": [_hit(d) for d in hits_before], "after": [_hit(d) for d in hits_after]},
              "cached_requests": {"before": 1, "after": 1},
              "bodies": {"asked": twin.BODIES, "served": twin.BODIES, "received": twin.BODIES * twin.MIB},
              "rounds": [_round(diff, y) for diff, y in zip(diffs, ys)]}
    return _restat(record)


def _problems(retail, ours):
    return twin._verdict(CASE, retail, ours)


def test_ours_equal_to_retail_is_green():
    assert _problems(_record(), _record()) == ""


def test_an_estimate_that_moves_in_ours_is_red_and_names_the_reading():
    ours = _record()
    ours["estimate"]["after"] = {"usage": 4096 + 1, "quota": 1 << 30}
    message = _problems(_record(), ours)
    assert "ours: storage.estimate() moved while the bodies were held" in message, message


@pytest.mark.parametrize("stage", ["before", "after"])
def test_a_usage_that_differs_from_retail_is_red_and_names_the_reading(stage):
    ours = _record()
    ours["estimate"][stage] = {"usage": 8192, "quota": 1 << 30}
    message = _problems(_record(), ours)
    assert "storage.estimate().usage %s the bodies: ours 8192, retail 4096" % stage in message, message


@pytest.mark.parametrize("field,value", [("transferSize", 64), ("encodedBodySize", 1), ("decodedBodySize", 1), ("zero_phases", ["redirect"])])
def test_a_field_of_the_cache_hit_that_differs_is_red_and_names_the_field(field, value):
    ours = _record()
    ours["cache_hit"]["after"][2][field] = value
    message = _problems(_record(), ours)
    assert "hit 3 of %s after the bodies reads %s %r on ours" % (twin.CACHED, field, value) in message, message


@pytest.mark.parametrize("limit", ["x", "y"])
def test_ours_at_the_limit_is_green(limit):
    assert _problems(_record(), _at(limit, 0.0)) == ""


@pytest.mark.parametrize("limit,reading", [("x", "x, the median of load_LARGE - load_SMALL"),
                                           ("y", "y, the median over the rounds")])
def test_ours_a_thousandth_above_the_limit_is_red_and_names_the_reading(limit, reading):
    message = _problems(_record(), _at(limit, THOUSANDTH))
    assert reading in message, message


def _at(limit, over):
    """Ours with the one reading at its limit (retail's median plus retail's range) plus ``over``, every other reading equal to retail."""
    if limit == "x":
        return _record(diffs=[LIMIT_X + over] * twin.ROUNDS)
    return _record(ys=[LIMIT_Y + over] * twin.ROUNDS)


def _hits_of(stage, durations):
    """Ours with the hits of ONE stage as given, every other reading equal to retail."""
    return _record(**{"hits_" + stage: durations})


def _tick_longer(stage, extra, retail_hits=RETAIL_HITS):
    """``(retail, ours)``: ours has every hit of the stage ``extra`` ms longer than retail's 1 ms, and retail has the hits given."""
    return _record(hits_before=retail_hits, hits_after=retail_hits), _hits_of(stage, [1.0 + extra] * twin.CACHE_HITS)


@pytest.mark.parametrize("stage", STAGES)
def test_a_cache_hit_half_a_tick_longer_than_retails_is_green(stage):
    retail, ours = _tick_longer(stage, 0.5 * twin.TICK_MS)
    assert _problems(retail, ours) == ""


@pytest.mark.parametrize("stage", STAGES)
def test_a_cache_hit_one_tick_longer_than_retails_is_red_and_names_the_reading(stage):
    retail, ours = _tick_longer(stage, twin.TICK_MS)
    message = _problems(retail, ours)
    assert "the duration (responseEnd - startTime) of a cache hit of %s %s the bodies, the mean of the lowest 90%% of 200 hits: ours 2.000 ms, retail 1.000 ms, ours is 1.000 ms longer" % (twin.CACHED, stage) in message, message


@pytest.mark.parametrize("stage", STAGES)
def test_a_cache_hit_one_tick_longer_is_red_though_one_hit_of_retail_took_9_ms(stage):
    """The old limit (retail's median plus the range of its own hits) was 1 + 8 = 9 ms with this one hit and let a hit 1 ms longer pass; the mean of the lowest 90% leaves the 9 ms out."""
    retail, ours = _tick_longer(stage, twin.TICK_MS, retail_hits=[1.0] * (twin.CACHE_HITS - 1) + [9.0])
    assert retail["statistics"]["hit"][stage] == 1.0
    message = _problems(retail, ours)
    assert "the duration (responseEnd - startTime) of a cache hit of %s %s the bodies" % (twin.CACHED, stage) in message, message


@pytest.mark.parametrize("stage", STAGES)
def test_the_hits_of_a_run_of_the_candidate_are_green_and_the_difference_is_recorded(stage):
    """Ours 2, 2, 2, 1, 2 ms against retail's 1 ms, each repeated up to 200 hits: the mean of the lowest 90% is 1.778 ms, 0.8 ms (to a tenth) longer than retail's and under one tick."""
    retail = _record()
    ours = _hits_of(stage, [2.0, 2.0, 2.0, 1.0, 2.0] * (twin.CACHE_HITS // 5))
    assert _problems(retail, ours) == ""
    recorded = twin._hit_difference(retail, ours)
    assert round(recorded[stage]["difference_ms"], 1) == 0.8 and recorded[stage]["retail_ms"] == 1.0, recorded
    other = "after" if stage == "before" else "before"
    assert recorded[other]["difference_ms"] == 0.0, recorded


def test_the_low_mean_leaves_out_the_longest_tenth():
    assert twin._low_mean(list(range(200, 0, -1))) == 90.5          # 1..180
    assert twin._low_mean([1.0] * 180 + [100.0] * 20) == 1.0
    assert twin._low_mean([4.0]) == 4.0


def test_a_large_load_with_99_entries_in_ours_is_red_and_names_the_page():
    ours = _record()
    ours["rounds"][2]["big"]["count"] = twin.BODIES - 1
    message = _problems(_record(), ours)
    assert "ours: round 2, LARGE page: 99 script entries of encodedBodySize" in message, message


def test_a_body_that_is_not_1_mib_in_ours_is_red_and_names_the_size():
    ours = _record()
    ours["rounds"][0]["big"]["sizes"] = [twin.MIB - 1]
    message = _problems(_record(), ours)
    assert "ours: round 0, LARGE page: 100 script entries of encodedBodySize [%d]" % (twin.MIB - 1) in message, message


def _estimate_moved(record):
    record["estimate"]["after"] = {"usage": 5000, "quota": 1 << 30}


def _two_requests(record):
    record["cached_requests"]["after"] = 2


def _large_99(record):
    record["rounds"][1]["big"]["count"] = twin.BODIES - 1


def _bodies_missing(record):
    record["bodies"]["served"] = twin.BODIES - 1


@pytest.mark.parametrize("damage", [_estimate_moved, _two_requests, _large_99, _bodies_missing], ids=lambda f: f.__name__)
def test_a_retail_that_does_not_give_the_readings_is_a_broken_control(damage):
    retail = _record()
    damage(retail)
    with pytest.raises(BrokenControl, match="BROKEN CONTROL, no finding about ours"):
        _problems(retail, _record())


def test_the_statistics_are_the_medians_and_the_low_mean_the_limits_are_made_of():
    before, after = [float(n) for n in range(200, 0, -1)], [1.0] * 180 + [100.0] * 20
    record = _record(hits_before=before, hits_after=after)
    stats = record["statistics"]
    assert stats["x"] == 30.0 and stats["load_diffs"] == RETAIL_DIFFS
    assert stats["y"] == 3.0 and stats["y_by_round"] == RETAIL_YS
    assert stats["hit"] == {"before": 90.5, "after": 1.0}
    assert stats["hit_durations"] == {"before": before, "after": after}
