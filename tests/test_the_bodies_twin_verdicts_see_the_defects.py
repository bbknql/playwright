"""The verdicts of the twin of what a page reads while the client holds the bodies of its responses see each defect, and only a defect.

``tests/test_the_response_bodies_the_client_holds_are_not_read_by_a_page_e2e.py`` decides in pure functions over two records (retail Firefox 159 first, ours second): ``_own_problems`` (what is wrong
with the record of one browser), ``_compare`` (ours against retail, the limits measured from retail's own spread in the run), ``_verdict`` (the message, or BROKEN CONTROL when the reference itself
gives no reading) and ``_statistics`` (``x``, ``y`` and the mean of the lowest 90% of the durations of the cache hits). Without a browser, with records made here, this file proves what that verdict says:

* ours with ``x`` and ``y`` longer than retail's, as the declaration of the engine has them, and every other reading as retail's is green;
* each reading that must be the same, or inside its limit, is red when it is not, and the message names the reading: ``estimate()`` that moves in ours, ``usage`` other than retail's, a field
  of a cache hit that differs, the duration of the cache hit, a LARGE load that has 99 entries, a body that is not 1 MiB;
* the limit of the time of a hit is the one of the module docstring: the mean of the lowest 90% of the 200 durations of ours is less than the same mean of retail plus one tick of the page's clock
  (1 ms), before and after the bodies. Half a tick longer is green, one tick longer is red, and one tick longer is red also when one hit of retail took 9 ms (the longest tenth is left out of the
  mean, so a pause of the reference does not widen the limit); the data of a run of the candidate (ours 2, 2, 2, 1, 2 ms against retail's 1 ms, each repeated up to 200 hits) is green, with the
  difference of the two means recorded;
* the difference of the engine is declared (``KNOWN_LOAD_DIFFERENCE``) and it is one, read in two ways: ``x`` of ours longer than retail's, or ``y`` of ours longer than retail's (the medians). Either
  one longer, by a thousandth of a millisecond or more, is green, whatever the other reads; both equal to retail's or shorter is red, the message names both readings and says "the difference is closed,
  take its declaration out of this test"; a red for another cause prints both readings and does not say it;
* the record of a run keeps the medians of ``x`` and ``y`` of both browsers and what ours is longer by, next to the means of the hits (``known_difference``);
* the server has every body it sends before the first load and a request makes none (a counter on the two generators), and the bytes it serves are the bytes of the generators that made them on each
  request before (sha256 of the bodies, fixed here);
* a retail that does not give the readings of a reference (``estimate()`` that moved, two requests for the cached resource, a LARGE load of 99 entries, bodies that were not all served) is BROKEN
  CONTROL and no finding about ours.
"""
from __future__ import annotations

import hashlib

import pytest

import test_the_response_bodies_the_client_holds_are_not_read_by_a_page_e2e as twin
from _stock_twin import BrokenControl

pytestmark = pytest.mark.unit

CASE = "1920x1080-dpr1.0"
THOUSANDTH = 0.001
PHASES = ["redirect", "domainLookup", "connect", "requestToResponse"]
#: Retail's own values: the hits of each stage last 1 ms, 5 rounds of ``load_LARGE - load_SMALL`` (median 30), 5 rounds of ``y`` (median 3). Ours is longer than
#: retail's on ``x`` and on ``y`` by ``DECLARED`` (1 ms).
RETAIL_HITS = [1.0] * twin.CACHE_HITS
RETAIL_DIFFS = [10.0, 20.0, 30.0, 40.0, 50.0]
RETAIL_YS = [1.0, 2.0, 3.0, 4.0, 5.0]
MEDIAN_X, MEDIAN_Y = 30.0, 3.0
DECLARED = 1.0
CLOSED = "the difference is closed, take its declaration out of this test"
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


def _ours(**readings):
    """Ours as the declaration of the engine has it: ``x`` and ``y`` longer by ``DECLARED`` ms in every round, the other readings as ``_record`` gives them."""
    readings.setdefault("diffs", [diff + DECLARED for diff in RETAIL_DIFFS])
    readings.setdefault("ys", [y + DECLARED for y in RETAIL_YS])
    return _record(**readings)


def _problems(retail, ours):
    return twin._verdict(CASE, retail, ours)


def test_ours_with_the_declared_difference_is_green():
    assert _problems(_record(), _ours()) == ""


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


READINGS = [("x", "x, the median of load_LARGE - load_SMALL"), ("y", "y, the median over the rounds")]


def _at(x_over, y_over):
    """Ours with ``x`` and ``y`` ``x_over`` and ``y_over`` ms longer than retail's medians (a negative one: shorter), every other reading equal to retail."""
    return _record(diffs=[MEDIAN_X + x_over] * twin.ROUNDS, ys=[MEDIAN_Y + y_over] * twin.ROUNDS)


@pytest.mark.parametrize("x_over,y_over", [(THOUSANDTH, 0.0), (THOUSANDTH, -DECLARED), (0.0, THOUSANDTH), (-DECLARED, THOUSANDTH), (THOUSANDTH, THOUSANDTH), (DECLARED, DECLARED)],
                         ids=["only-x-longer-y-equal", "only-x-longer-y-shorter", "only-y-longer-x-equal", "only-y-longer-x-shorter", "both-a-thousandth-longer", "both-longer"])
def test_ours_longer_than_retail_on_x_or_on_y_or_on_both_is_green(x_over, y_over):
    assert _problems(_record(), _at(x_over, y_over)) == ""


@pytest.mark.parametrize("x_over,y_over", [(0.0, 0.0), (-THOUSANDTH, -THOUSANDTH), (-DECLARED, -DECLARED), (0.0, -DECLARED), (-DECLARED, 0.0)],
                         ids=["both-equal", "both-a-thousandth-shorter", "both-shorter", "x-equal-y-shorter", "x-shorter-y-equal"])
def test_ours_not_longer_than_retail_on_x_and_on_y_is_red_names_both_and_says_the_difference_is_closed(x_over, y_over):
    message = _problems(_record(), _at(x_over, y_over))
    assert all(reading in message for _, reading in READINGS) and message.count(CLOSED) == 1, message


def test_a_red_for_another_cause_prints_both_readings_and_is_not_closed():
    ours = _at(THOUSANDTH, 0.0)         # the difference is there on x only
    ours["estimate"]["after"] = {"usage": 4096 + 1, "quota": 1 << 30}
    message = _problems(_record(), ours)
    assert "ours: storage.estimate() moved while the bodies were held" in message and CLOSED not in message, message
    assert all(reading in message for _, reading in READINGS), message


def _hits_of(stage, durations):
    """Ours with the hits of ONE stage as given, ``x`` and ``y`` longer as declared, every other reading equal to retail."""
    return _ours(**{"hits_" + stage: durations})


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


def test_the_record_keeps_the_medians_of_x_and_y_and_the_difference():
    known = twin._known_difference(_record(), _ours())
    assert known["text"] == twin.KNOWN_DIFFERENCE and known["load_text"] == twin.KNOWN_LOAD_DIFFERENCE
    assert known["load_median"] == {"x": {"retail_ms": MEDIAN_X, "ours_ms": MEDIAN_X + DECLARED, "difference_ms": DECLARED},
                                    "y": {"retail_ms": MEDIAN_Y, "ours_ms": MEDIAN_Y + DECLARED, "difference_ms": DECLARED}}
    assert known["cache_hit_mean"] == {stage: {"retail_ms": 1.0, "ours_ms": 1.0, "difference_ms": 0.0} for stage in STAGES}


def test_the_record_keeps_both_differences_when_only_one_reading_shows_it():
    known = twin._known_difference(_record(), _at(THOUSANDTH, 0.0))
    assert known["load_median"]["x"]["difference_ms"] == pytest.approx(THOUSANDTH) and known["load_median"]["y"] == {"retail_ms": MEDIAN_Y, "ours_ms": MEDIAN_Y, "difference_ms": 0.0}, known


class _Generators:
    """What the two generators of the bodies are asked: a counter on ``_noise`` and on ``_comment`` of the module under test."""

    def __init__(self, monkeypatch):
        self.calls = []
        for name in ("_noise", "_comment"):
            monkeypatch.setattr(twin, name, self._counting(name, getattr(twin, name)))

    def _counting(self, name, original):
        def counted(*args):
            self.calls.append(name)
            return original(*args)
        return counted


def test_the_site_has_every_body_before_the_first_load_and_a_request_makes_none(monkeypatch):
    generators = _Generators(monkeypatch)
    site = twin._Site()         # not entered: no server, no browser, no load yet
    assert sorted(set(generators.calls)) == ["_comment", "_noise"], generators.calls
    assert generators.calls.count("_noise") == twin.BODIES and generators.calls.count("_comment") == 2 * twin.BODIES, "the site made %d bodies of the 300" % len(generators.calls)
    made = len(generators.calls)
    for path in ["/body/0.bin", "/body/%d.bin" % (twin.BODIES - 1), "/script-big/5.js", "/script-big/5.js", "/script-small/5.js", twin.CACHED, "/page-a", "/page-big", "/page-small",
                 "/script-big/%d.js" % twin.BODIES]:
        site._answer(path)
    assert len(generators.calls) == made, "a request called a generator: %s" % generators.calls[made:]


#: The bytes the server sent when it made each body as it was asked for (sha256, from the generators of the commit before the bodies were made once), for the first, a middle and the last of each
#: kind, and for the noise and the cached resource.
SHA256 = {
    "/script-big/0.js": "2fd7a599accfecd0f61ceacf8704ddb273b49fef8e849ce33bd558019841e347",
    "/script-big/7.js": "80f0bbd2dc41be7d29ccde7a14e07c99067ca5063e22f2da5f8cac41e1bbd95c",
    "/script-big/99.js": "27783c86b2ee2dd7b4c652dcc290d2078d0cb2f824a81a19a620f3b3f8477ba4",
    "/script-small/0.js": "55d0282734d79fe0b71287e61752eabcaf3512d59e27f54c062a75bf327ba5e1",
    "/script-small/7.js": "ec98902d3d538fd6ca189b480bfefbf5139d3a6c3cff2c414bd8b9b09f7e7cd6",
    "/script-small/99.js": "0e8dd677cb4de6765d62134c2796dd64588b16fe618d0674a7c1ce4590fb8445",
    "/body/7.bin": "7fec2cf901ba99c7efba2d994bdf70be81bc5fe645dca13ae8e66960518f3301",
    "/cached.bin": "b95c08a0573bd8ed1ed881662c61e4e9ef7c23d117975881033c266793eadd34",
}
SIZES = {"/script-big": twin.MIB, "/script-small": twin.SMALL_BYTES, "/body": twin.MIB, "/cached.bin": twin.CACHED_BYTES}


@pytest.fixture(scope="module")
def site():
    return twin._Site()


@pytest.mark.parametrize("path", sorted(SHA256))
def test_the_bytes_the_server_sends_are_the_bytes_of_before(site, path):
    status, ctype, cache, body = site._answer(path)
    assert status == 200 and len(body) == SIZES[path.rsplit("/", 1)[0] or path], (path, status, len(body))
    assert hashlib.sha256(body).hexdigest() == SHA256[path], path
