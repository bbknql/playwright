"""The network oracle counts the DoH questions of the browser's own road apart from the ones of its pages.

Every DoH question travels on a connection of the gateway (``FakeDoh.question_connections``: name, type, connection). A road belongs to one context only (engine 74:
netwerk/dns/TRR.cpp:309, netwerk/ipc/StealthTRRContext.cpp:21-38, netwerk/protocol/http/TRRServiceChannel.cpp:413 and :453, netwerk/protocol/http/nsHttpConnectionInfo.cpp:292-294,
netwerk/dns/TRR.cpp:359), so a road that carried a name of the lab is a PAGE's, and every other road is the browser's own (the default context: telemetry, safe browsing, the media
plug-ins, the OHTTP gateway). The services of the browser ask the lab's DoH names outside the zone, which landed in a stage, in the journey and in the idle destinations according to a timer.

What is proved here, with no engine (its steps are faked at the boundary):

* a question for a name outside the zone on the browser's road is not in the DNS of a stage (the openers stay aligned), of the journey, or of the idle destinations; it is in the evidence
  ``browser_dns``, sorted, without the pairs of the check;
* a question for a name outside the zone that a PAGE asked (an ``<img>``, a fetch) stays counted in all three and is not in ``browser_dns``: the negative control; a question with no road stays counted;
* the check of connectivity is by road: its pair on the browser's road is in ``connectivity`` and not in the stage; the same pair on the road of a page stays in its stage;
* a road that carried a pair of the check and a name of the lab is a page on the browser's road: ``page_on_browser_road`` lists its lab questions and the comparison is red with the rule and the correction;
* a persistent launch is refused (``launch_persistent_context`` runs the pages in the default context), and its session is closed;
* ``evidence.browser_dns`` is outside the leaves: two transcripts that differ only there are green; ``run`` writes it, and ``run_idle`` and ``run_main`` fill the leaf and the evidence.

Known-bad input: ci_ab_network.py of a8cdb2f4 (the questions counted by their name, the check taken out wherever its road): the tests that read a stage, the journey, the idle destinations, the comparison and the
launch are red there by their assertions; the controls (a page's outside name, a question with no road, two transcripts that differ only in the evidence, an empty ``page_on_browser_road``, a session
with no profile folder) are green on it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_ab_network as ab  # noqa: E402

pytestmark = pytest.mark.unit

CHECK = (("cloudflare-dns.com", 65), ("example.org", 1), ("example.org", 28))
PAGE, BROWSER, OTHER = 1, 2, 3
OUTSIDE = (("telemetry.example", 1), ("telemetry.example", 28), ("safebrowsing.example", 1))
RULE = "page on the browser's road"


# ------------------------------------------------------------------------------------------------------------------------------------- the roads
def _ask(lab, name: str, qtype: int, connection) -> None:
    from _doh_servers import DohQuery

    lab.doh.queries.append(DohQuery(name, qtype, "lab"))
    lab.doh.question_connections.append((name, qtype, connection))


def _lab(lab) -> None:
    """The names of the journey in the zone of the DoH, as a lab made with ``journey=True`` has them (these labs run no journey site), and the openers of the two roads."""
    lab.doh.names.update({ab.JOURNEY_A: "127.0.0.1", ab.JOURNEY_O: "127.0.0.1"})
    lab.gateway._openers[PAGE], lab.gateway._openers[BROWSER] = "browser:socket", "browser:parent"


def _both_roads(lab) -> None:
    """The road of a page (a name of the lab) and the road of the browser (the services: names outside the zone, and the pairs of the check)."""
    _ask(lab, ab.JOURNEY_A, 1, PAGE)
    for name, qtype in OUTSIDE + CHECK:
        _ask(lab, name, qtype, BROWSER)


def test_a_question_outside_the_zone_on_the_browser_s_road_is_not_in_the_dns_of_a_stage_and_the_openers_stay_aligned():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        _ask(lab, "telemetry.example", 1, BROWSER)
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        _ask(lab, "safebrowsing.example", 1, BROWSER)
        _ask(lab, ab.JOURNEY_O, 1, PAGE)
        assert ab.phase_data(lab, "launch")["dns"] == {"order": [ab.JOURNEY_A, ab.JOURNEY_O], "types": {ab.JOURNEY_A: [1], ab.JOURNEY_O: [1]},
                                                       "openers": {ab.JOURNEY_A: ["browser:socket"], ab.JOURNEY_O: ["browser:socket"]}}, \
            "the questions of the browser's road are not counted in the stage, and each opener is the one of its own question"


def test_a_question_outside_the_zone_on_the_browser_s_road_is_not_in_the_dns_of_the_journey():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        lab.rec.set_phase("journey.04")
        _both_roads(lab)
        assert ab.journey_data(lab)["dns"] == {"order": [ab.JOURNEY_A], "types": {ab.JOURNEY_A: [1]}}, "the journey's names are the page's"


def test_a_question_outside_the_zone_on_the_browser_s_road_is_not_in_the_idle_destinations():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        _ask(lab, ab.PAGE_NAME, 1, PAGE)
        _ask(lab, "_%d._https.%s" % (lab.site.port, ab.PAGE_NAME), 65, PAGE)
        for name, qtype in OUTSIDE + CHECK:
            _ask(lab, name, qtype, BROWSER)
        assert ab.sentinel_signature(lab)["dns"] == [], "the sentinel's two questions are its own and the others travelled on the browser's road: nothing is idle traffic of a page"


def test_a_question_with_no_road_is_counted_everywhere():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        _ask(lab, "unknown.example", 1, None)
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        assert "unknown.example" in ab.phase_data(lab, "launch")["dns"]["types"], "what cannot be attributed to a road is never hidden: the stage"
        lab.rec.set_phase("journey.01")
        _ask(lab, "unknown.example", 1, None)
        assert "unknown.example" in ab.journey_data(lab)["dns"]["types"], "the journey"
        assert "unknown.example" in ab.sentinel_signature(lab)["dns"], "the idle destinations"


def test_the_names_the_browser_s_road_asked_are_recorded_sorted_with_the_pairs_of_the_check_left_out():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        _ask(lab, "telemetry.example", 28, BROWSER)
        _both_roads(lab)
        _ask(lab, "telemetry.example", 1, BROWSER)
        report = ab.road_report(lab)
        assert report["browser_dns"] == [["safebrowsing.example", 1], ["telemetry.example", 1], ["telemetry.example", 28]], \
            "the distinct [name, type] pairs of the browser's road, sorted, the pairs of the check left out: %s" % report["browser_dns"]
        assert report["page_on_browser_road"] == [], "no road carried a pair of the check and a name of the lab"


def test_a_question_outside_the_zone_on_a_road_another_process_opened_stays_counted_with_its_opener_and_is_not_the_browser_s():
    for opener in ("core", "other:python", "unknown"):
        with ab.Lab(host="127.0.0.1") as lab:
            _lab(lab)
            lab.gateway._openers[OTHER] = opener
            _ask(lab, "geo.example", 1, OTHER)
            _ask(lab, ab.JOURNEY_A, 1, PAGE)
            _ask(lab, "telemetry.example", 1, BROWSER)
            assert ab.phase_data(lab, "launch")["dns"] == {"order": ["geo.example", ab.JOURNEY_A], "types": {"geo.example": [1], ab.JOURNEY_A: [1]},
                                                           "openers": {"geo.example": [opener], ab.JOURNEY_A: ["browser:socket"]}}, \
                "a road opened by %s is no page's and no browser's: its question stays in the stage with its opener" % opener
            assert "geo.example" in ab.sentinel_signature(lab)["dns"] and "telemetry.example" not in ab.sentinel_signature(lab)["dns"], "and in the idle destinations"
            assert ab.road_report(lab)["browser_dns"] == [["telemetry.example", 1]], "and it is not in what the browser's road asked"


def test_a_change_of_stage_between_the_two_appends_of_the_doh_does_not_put_the_roads_of_the_stage_one_position_off():
    from _doh_servers import DohQuery

    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        first = DohQuery("telemetry.example", 1, "lab")
        lab.doh.queries.append(first)
        lab.rec.set_phase("journey.01")                                          # the marks fall here: the question is in ``queries`` and its road is not in ``question_connections`` yet
        lab.doh.question_connections.append((first.name, first.qtype, BROWSER))
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        _ask(lab, "safebrowsing.example", 1, BROWSER)
        assert ab.phase_data(lab, "journey")["dns"]["types"] == {ab.JOURNEY_A: [1]}, \
            "each question of the stage has its own road: the page's name is counted and the browser's is not"
        assert ab.journey_data(lab)["dns"]["types"] == {ab.JOURNEY_A: [1]}, "the journey reads the same roads"


# ------------------------------------------------------------------------------------------------------------------------------------- the negative control
def test_an_outside_name_a_page_asked_stays_counted_in_its_stage_the_journey_and_the_idle_destinations():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        lab.rec.set_phase("journey.07")
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        _ask(lab, "outside-negative-control.example", 1, PAGE)            # a fetch of the page
        _ask(lab, "outside-negative-control-img.example", 1, PAGE)        # an <img> of the page
        assert ab.phase_data(lab, "journey.07")["dns"]["types"] == {ab.JOURNEY_A: [1], "outside-negative-control-img.example": [1], "outside-negative-control.example": [1]}, \
            "the page's outside names are in its stage"
        assert sorted(ab.journey_data(lab)["dns"]["types"]) == [ab.JOURNEY_A, "outside-negative-control-img.example", "outside-negative-control.example"], "and in the journey"
        assert ab.sentinel_signature(lab)["dns"] == [ab.JOURNEY_A, "outside-negative-control-img.example", "outside-negative-control.example"], "and in the idle destinations"


def test_an_outside_name_a_page_asked_is_not_in_what_the_browser_s_road_asked():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        _ask(lab, "outside-negative-control.example", 1, PAGE)
        _ask(lab, "telemetry.example", 1, BROWSER)
        recorded = [name for name, _qtype in ab.road_report(lab)["browser_dns"]]
        assert recorded == ["telemetry.example"], "the browser's road asked the services' name and not the page's: %s" % recorded


# ------------------------------------------------------------------------------------------------------------------------------------- the check, by road
def test_the_check_is_by_road_its_pair_on_the_browser_s_road_is_connectivity_and_on_a_page_s_road_it_stays_in_the_stage():
    with ab.Lab(host="127.0.0.1") as browser, ab.Lab(host="127.0.0.1") as page:
        for lab in (browser, page):
            _lab(lab)
            _ask(lab, ab.JOURNEY_A, 1, PAGE)
        for name, qtype in CHECK:
            _ask(browser, name, qtype, BROWSER)
            _ask(page, name, qtype, PAGE)
        assert ab.phase_data(browser, "launch")["dns"]["types"] == {ab.JOURNEY_A: [1]}, "on the browser's road the pairs are the check's and are not in the stage"
        assert ab.phase_data(page, "launch")["dns"]["types"] == {"cloudflare-dns.com": [65], "example.org": [1, 28], ab.JOURNEY_A: [1]}, "on the road of a page they stay counted in their stage"
        assert ab.connectivity_summary(browser) == [["cloudflare-dns.com", 65], ["example.org", 1], ["example.org", 28]], "the pairs of the browser's road are the connectivity of the launch"
        assert ab.connectivity_summary(page) == [], "and those of the road of a page are not"


# ------------------------------------------------------------------------------------------------------------------------------------- guard 1
def test_a_road_that_carried_a_pair_of_the_check_and_a_name_of_the_lab_is_a_page_on_the_browser_s_road():
    with ab.Lab(host="127.0.0.1") as lab:
        _lab(lab)
        _ask(lab, CHECK[0][0], CHECK[0][1], PAGE)
        _ask(lab, ab.JOURNEY_O, 28, PAGE)
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        _ask(lab, ab.JOURNEY_A, 1, PAGE)
        _ask(lab, "telemetry.example", 1, BROWSER)
        assert ab.road_report(lab)["page_on_browser_road"] == [[ab.JOURNEY_A, 1], [ab.JOURNEY_O, 28]], \
            "the lab questions of that road, as distinct sorted pairs (the outside name of the other road and the pair of the check are not)"


def _transcript(main: List[Any], idle: List[Any], browser_dns: Any = None) -> Dict[str, Any]:
    document: Dict[str, Any] = {"format": ab.FORMAT, "platform": "linux", "seeds": {"0": {
        "lab": {"launch": {"dns": {"order": [], "types": {}}}, "connectivity": [["example.org", 1]], "page_on_browser_road": main},
        "idle": {"c1": {"destinations": {"dns": []}, "connectivity": [["example.org", 1]], "page_on_browser_road": idle}, "c2": {"destinations": {"dns": []}, "connectivity": [["example.org", 1]], "page_on_browser_road": idle}}}}}
    if browser_dns is not None:
        document["evidence"] = {"format": ab.EVIDENCE_FORMAT, "seeds": {}, "browser_dns": browser_dns}
    return document


def test_a_page_on_the_browser_s_road_is_red_in_the_main_launch_and_in_an_idle_launch_with_the_rule_and_the_correction():
    both = _transcript([[ab.JOURNEY_A, 1]], [[ab.PAGE_NAME, 1]])
    report = ab.compare_transcripts(both, json.loads(json.dumps(both)), [])
    assert report["verdict"] == "red" and report["differences"] == [], "the two sides agree and the verdict is red: it is the guard, not a difference"
    mine = [p for p in report["problems"] if RULE in p]
    assert len(mine) == 6, "each of the two sides says it for the main launch and for each idle launch: %s" % report["problems"]
    text = " ".join(mine)
    assert ab.JOURNEY_A in text and "(idle c1)" in text and "(idle c2)" in text and "default context" in text and "new_context" in text, \
        "the message says where, which questions, the rule (never the default context) and the correction (a context of its own): %s" % mine[0]


def test_a_transcript_with_no_page_on_the_browser_s_road_has_no_problem_of_that_kind():
    clean = _transcript([], [])
    report = ab.compare_transcripts(clean, json.loads(json.dumps(clean)), [])
    assert not [p for p in report["problems"] if RULE in p], report["problems"]
    assert report["verdict"] == "green", report["problems"]


def test_one_side_with_a_page_on_the_browser_s_road_is_enough_for_a_red_verdict():
    one = _transcript([[ab.JOURNEY_A, 1]], [])
    report = ab.compare_transcripts(_transcript([], []), one, [])
    assert report["verdict"] == "red" and [p for p in report["problems"] if RULE in p], report["problems"]


# ------------------------------------------------------------------------------------------------------------------------------------- guard 2
def _fake_the_session(monkeypatch, persistent: bool) -> List[Any]:
    """The boundaries ``ab.launch`` uses, faked: the xpcshell step that trusts the CA, the wrapper's writer of ``user.js``, the session class (with a profile folder of its own when ``persistent``)
    and the two helpers of ``_udp_line``. What is returned is the sessions made."""
    import _lab_pki
    import _session_end
    import _udp_line
    from invisible_playwright._juggler import server

    sessions: List[Any] = []

    def add_ca_to_profile(binary, profile, ca_b64, work, timeout=120):
        Path(profile).mkdir(parents=True, exist_ok=True)
        (Path(profile) / "cert9.db").write_bytes(b"cert9")
        return ["xpcshell [plain] exit=0 result={\"ok\": true, \"trusted_ssl\": true}"]

    def write_user_js(profile, prefs, *, engine=None, engine_argv=None):
        Path(profile).mkdir(parents=True, exist_ok=True)
        (Path(profile) / "user.js").write_bytes(b"user_pref(\"fake\", true);\n")
        return Path(profile) / "user.js"

    class Session:
        def __init__(self, **options):
            self._profile_dir = Path("a-profile") if persistent else None
            self.exited, self.entered = 0, 0
            self.profile = Path(options["binary_path"]).parent / ("profile-%d" % len(sessions))
            sessions.append(self)

        def __enter__(self):
            self.entered += 1
            server.write_user_js(self.profile, {}, engine=None)
            return self

        def __exit__(self, *exc):
            self.exited += 1

    monkeypatch.setattr(_lab_pki, "add_ca_to_profile", add_ca_to_profile)
    monkeypatch.setattr(server, "write_user_js", write_user_js)
    monkeypatch.setattr(_session_end, "EndingPlaywright", Session)
    monkeypatch.setattr(_udp_line, "egress_by_proxy", lambda gateway, direct=None: (lambda *a, **k: ""))
    monkeypatch.setattr(_udp_line, "measure_servers", lambda gateway: ())
    return sessions


def test_a_persistent_launch_is_refused_and_its_session_is_closed(tmp_path, monkeypatch):
    sessions = _fake_the_session(monkeypatch, persistent=True)
    with ab.Lab(host="127.0.0.1") as lab:
        refused = None
        try:
            with ab.launch(str(tmp_path / "engine" / "firefox.exe"), 7, lab, monkeypatch):
                pass
        except RuntimeError as exc:
            refused = str(exc)
        assert refused is not None, "a session with a profile folder of its own runs its pages in the default context, the browser's own road: it must not launch"
        assert "default context" in refused and "launch_persistent_context" in refused, "the reason is in the message: %s" % refused
        assert len(sessions) == 1 and sessions[0].exited == 1 and not sessions[0].entered, "the session was closed, and the browser never started"


def test_the_real_session_with_a_profile_folder_is_refused_by_the_name_the_guard_reads_and_nothing_starts(tmp_path, monkeypatch):
    import _session_end
    import psutil

    real, made = _session_end.EndingPlaywright, []
    _fake_the_session(monkeypatch, persistent=False)

    class Counting(real):
        exits = 0

        def __exit__(self, *exc):
            Counting.exits += 1
            return super().__exit__(*exc)

    def factory(**options):
        made.append(Counting(seed=0, headless=True, profile_dir=tmp_path / "profile"))      # the real class, built the way the wrapper's constructor builds it, and never entered
        return made[0]

    monkeypatch.setattr(_session_end, "EndingPlaywright", factory)
    children = {p.pid for p in psutil.Process().children(recursive=True)}
    with ab.Lab(host="127.0.0.1") as lab:
        refused = None
        try:
            ab.launch(str(tmp_path / "engine" / "firefox.exe"), 0, lab, monkeypatch)
        except RuntimeError as exc:
            refused = str(exc)
        assert refused is not None and "launch_persistent_context" in refused, "the wrapper's own attribute for the profile folder is what the guard reads; if it is renamed this test is red: %s" % refused
        assert Counting.exits == 1 and made[0]._pw is None and made[0]._browser is None and made[0]._persistent_context is None, "the session was closed and never started a browser"
    assert {p.pid for p in psutil.Process().children(recursive=True)} == children, "building and refusing the session started no process"


def test_a_session_with_no_profile_folder_of_its_own_launches(tmp_path, monkeypatch):
    sessions = _fake_the_session(monkeypatch, persistent=False)
    with ab.Lab(host="127.0.0.1") as lab:
        with ab.launch(str(tmp_path / "engine" / "firefox.exe"), 7, lab, monkeypatch):
            pass
        assert sessions[0].entered == 1 and sessions[0].exited == 1, "a normal launch is as it was"


# ------------------------------------------------------------------------------------------------------------------------------------- the evidence
def test_two_transcripts_that_differ_only_in_the_browser_dns_of_the_evidence_are_green():
    one = _transcript([], [], {"0": {"lab": [["telemetry.example", 1]], "idle": {"c1": [], "c2": []}}})
    other = _transcript([], [], {"0": {"lab": [["safebrowsing.example", 1], ["telemetry.example", 28]], "idle": {"c1": [["gmp.example", 1]], "c2": []}}})
    report = ab.compare_transcripts(one, other, [])
    assert report["verdict"] == "green" and report["differences"] == [] and report["problems"] == [], "what the browser's road asked is recorded and never compared: %s" % report["problems"]
    assert report["leaves"] == ab.compare_transcripts(one, one, [])["leaves"]


def test_a_run_writes_the_browser_dns_of_each_seed_into_the_evidence_and_starts_from_nothing(tmp_path, monkeypatch):
    import _lab_egress
    import ci_crash_evidence as crash

    ab.BROWSER_DNS["99"] = {"lab": [["stale.example", 1]]}

    def walk_seed(binary, seed, with_idle, patch):
        ab.BROWSER_DNS[str(seed)] = {"lab": [["telemetry.example", 1]], "idle": {"c1": [], "c2": [["gmp.example", 1]]}}
        return {"journey": {}}

    monkeypatch.setattr(ab, "walk_seed", walk_seed)
    monkeypatch.setattr(_lab_egress, "install", lambda patch, work: None)
    monkeypatch.setenv(crash.CRASH_DIR_ENV, str(tmp_path / "t.crash"))
    try:
        assert ab.run("/e/firefox", "firefox-68", (11,), tmp_path / "t.json") == 0
    finally:
        crash.stop_probe()
    document = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert document["evidence"]["browser_dns"] == {"11": {"lab": [["telemetry.example", 1]], "idle": {"c1": [], "c2": [["gmp.example", 1]]}}}, document["evidence"]


def test_an_idle_launch_writes_its_leaf_and_its_browser_dns_from_the_roads_of_the_whole_launch(tmp_path, monkeypatch):
    from test_ab_network import _glean_fakes

    _glean_fakes(monkeypatch, tmp_path, lambda p: 1.0)
    monkeypatch.setattr(ab, "road_report", lambda lab: {"browser_dns": [["telemetry.example", 1]], "page_on_browser_road": [[ab.PAGE_NAME, 1]]})
    ab.BROWSER_DNS.clear()
    out = ab.run_idle("/ff/firefox", 11, "c2", object())
    assert out["page_on_browser_road"] == [[ab.PAGE_NAME, 1]], "the leaf of the idle launch"
    assert ab.BROWSER_DNS == {"11": {"idle": {"c2": [["telemetry.example", 1]]}}}, "and the evidence of its condition"
    ab.BROWSER_DNS.clear()


def test_the_main_launch_writes_its_leaf_and_its_browser_dns_from_the_roads_of_the_whole_launch(tmp_path, monkeypatch):
    import _leaks
    from test_ab_network import _glean_fakes

    _glean_fakes(monkeypatch, tmp_path, lambda p: 1.0)

    class Watcher:
        def __init__(self, match=()):
            pass

        def start(self):
            return self

        def stop(self):
            pass

    monkeypatch.setattr(_leaks, "Watcher", Watcher)
    monkeypatch.setattr(ab, "start_trap", lambda: None)
    monkeypatch.setattr(ab, "direct_report", lambda lab, watcher, trap: {})
    monkeypatch.setattr(ab, "wire_evidence", lambda lab: {})
    for walker in ("walk_journey", "walk_h3", "walk_webrtc", "walk_https"):
        monkeypatch.setattr(ab, walker, lambda *a, **k: {})
    monkeypatch.setattr(ab, "road_report", lambda lab: {"browser_dns": [["telemetry.example", 1]], "page_on_browser_road": [[ab.JOURNEY_A, 1]]})
    ab.BROWSER_DNS.clear()
    out = ab.run_main("/ff/firefox", 11, object())
    assert out["lab"]["page_on_browser_road"] == [[ab.JOURNEY_A, 1]], "the leaf of the main launch"
    assert ab.BROWSER_DNS == {"11": {"lab": [["telemetry.example", 1]]}}, "and its evidence"
    ab.BROWSER_DNS.clear()
    ab.EVIDENCE.clear()


def test_the_roads_are_classified_once_over_the_whole_launch_and_by_the_connection_of_the_question():
    questions = [("telemetry.example", 1, 2), (ab.JOURNEY_A, 1, 1), ("_41039._https.%s" % ab.JOURNEY_A, 65, 3), ("example.org", 1, 2), ("late.example", 1, 4), ("unknown.example", 1, None)]
    roads = ab.Roads(questions, {ab.JOURNEY_A: "127.0.0.1"})
    assert roads.page == frozenset({1, 3}), "a road is a page's when it carried a name of the zone, or the HTTPS question of its origin"
    assert [roads.of_the_browser(c) for _n, _t, c in questions] == [True, False, False, True, True, False], "the others are the browser's, and a question with no road is nobody's"
    assert roads.of_the_check("example.org", 1, 2) and not roads.of_the_check("example.org", 1, 1) and not roads.of_the_check("example.org", 1, None) and not roads.of_the_check("example.org", 65, 2)
