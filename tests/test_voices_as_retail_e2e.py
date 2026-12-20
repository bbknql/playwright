"""The voices of the speech synthesis reach a page the way retail Windows Firefox 159 gives them: empty at the first call of a process, then ONE `voiceschanged`.

Source of every expectation: the retail capture ``speech-voices/20261220`` (oss-invisible/RetailCaptures, ``notes/speech-voices.md``: Firefox 159.0.1, BuildID 20261102144711,
3 launches per case, a fresh profile each), and the design of the engine that follows it (the service of the main process puts the voices in Mozilla's registry when the
browser is born, so the main process is always "warm": the cases of a warm parent are the ones a page of ours reads). Nothing is measured here that the capture did not measure;
the numbers of the capture are the expected values below, and the voices are the ones the test DECLARES (``DECLARED``), so no table of a machine is copied.

THE POINT AFTER THE EVENT. "Exactly one event" and "no event" are claims about what does NOT come, and a page cannot wait for something that does not come. The capture used 4 s of
nothing; a fixed time judges the machine, so none is used here. The point that comes AFTER an event that could have come is a round trip on the SAME channel: ``speak()`` of an
utterance at ``volume = 0``. The request goes to the main process on the actor ``PSpeechSynthesis`` (``nsSynthVoiceRegistry::SpeakUtterance`` sends
``PSpeechSynthesisRequest``), the main process answers on it (``end``, or ``error`` when the host has no speech engine), and every message of the main process to the content
process on that channel is delivered in the order it was sent: the voices and the ``voiceschanged`` the main process sent when it built the actor of the page come before the
answer to the request, which the page sends after it. So when the utterance ends, every ``voiceschanged`` that was ever going to come from that actor has come, and the count read then
is the count, not the count so far. The wait for the end of the utterance is the event; the only clock is the deadline of 30 s of ``wait_until``. There is no timer in a page of this
file.

What a round trip cannot do is stand after an event that has no actor to come from: the read that creates the registry is what creates the actor. For the two cases where the page
must create nothing (the listener alone, ``pending`` and ``paused`` alone) the page does not read until the driver says so, and the claim is the order of the records: the count of events
at the moment of the read is 0, and every event the page records afterwards is marked as coming after the read. The wait before the read is the ``load`` of the page and one call to
the browser; a product that created the registry later than that would not be seen by this test (the capture's 4 s is a time and is not reproduced).

The cases (capture row in each docstring): the first read of a content process, the second document of a process, the listener alone, ``speaking`` alone, ``pending`` and ``paused``
alone, a frame of another site in a new process and in a process that has the registry, a worker, the forms of the voices. The live change of the list (the channel
``Browser.applyPersonaLive``) is not here: the wrapper has no client path to it yet. ``speak()`` against the retail is in
``test_speak_of_a_declared_voice_ends_as_retail_on_windows_and_as_error_on_linux_e2e.py``.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from _fission_frames import Sites, new_page, wait_frame  # noqa: E402
from _waits import wait_until  # noqa: E402

pytestmark = pytest.mark.e2e

#: What the session declares: (name, language), in THIS order, which is neither the alphabetical one nor the host's. ``default`` is 0 and ``localService`` is 1 for every voice: what
#: Gecko's SAPI backend gives (``SapiService.cpp:315-316``, capture ``speech-voices/20261220``: every voice ``localService`` true, none ``default``).
DECLARED = [("Zeta Voice", "en-US"), ("Alpha Voice", "en-GB"), ("Mid Voice", "en-US")]
LIST_PREF = "zoom.stealth.voices.list"
EXTRA_PREFS = {LIST_PREF: ",".join("%s|%s|0|1" % voice for voice in DECLARED)}
NAMES = [name for name, _lang in DECLARED]

#: Every document of this file: the record of the page and the four things a test can ask of it. ``REC.read_at`` is the number of events that had come when the page first read the list
#: (null while it has not read); an event with an index under it came BEFORE the read.
COMMON_JS = r"""
const REC = window.__rec = {first: null, read_at: null, events: [], round: null, flags: null};
const syn = window.speechSynthesis;
syn.addEventListener('voiceschanged', () => {
  const list = syn.getVoices();
  REC.events.push({n: list.length, names: list.map(v => v.name)});
});
function readNow() { REC.read_at = REC.events.length; REC.first = syn.getVoices().length; }
function roundTrip() {
  return new Promise(resolve => {
    const u = new SpeechSynthesisUtterance('x');
    u.volume = 0;
    u.onend = () => resolve('end');
    u.onerror = () => resolve('error');
    syn.speak(u);
  }).then(result => { REC.round = result; });
}
"""

#: What each page does by itself when it loads.
ACTIONS = {
    "read": "readNow(); roundTrip();",
    "listen": "",
    "speaking": "REC.flags = {speaking: syn.speaking};",
    "pending-paused": "REC.flags = {pending: syn.pending, paused: syn.paused};",
}


def _document(action: str, frame_url: str = "") -> bytes:
    frame = '<iframe id="other" src="%s" width="320" height="120"></iframe>' % frame_url if frame_url else ""
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>voices</title></head><body>%s<script>%s\n%s</script></body></html>"
            % (frame, COMMON_JS, ACTIONS[action])).encode("utf-8")


def _launch(binary, extra_prefs=None):
    from invisible_playwright import InvisiblePlaywright

    return InvisiblePlaywright(seed=42, binary_path=binary, headless=True, locale="en-US", timezone="America/New_York",
                               extra_prefs=EXTRA_PREFS if extra_prefs is None else extra_prefs)


def _sites() -> Sites:
    sites = Sites()
    for action in ACTIONS:
        sites.route("A", "/" + action, _document(action))
        sites.route("A", "/" + action + "-2", _document(action))
    sites.route("B", "/read", _document("read"))
    return sites


def _pump(page) -> None:
    page.wait_for_timeout(100)    # the events of a sync client are delivered while it calls the browser


def _until(page, frame, condition: str, why: str):
    """Waits for the condition of the document (``frame`` when given), with the deadline of the suite; returns the record."""
    target = frame or page
    if not wait_until(lambda: target.evaluate("() => %s" % condition), 30, lambda: _pump(page)):
        raise AssertionError("%s: never held (%s); the record is %r" % (why, condition, target.evaluate("() => window.__rec")))
    return target.evaluate("() => window.__rec")


def _settled(page, frame=None):
    """The record once the round trip of the document has ended: every event of that actor has been delivered."""
    return _until(page, frame, "window.__rec.round !== null", "the utterance at volume 0 of the round trip never ended nor failed")


def test_the_first_read_of_a_new_content_process_is_empty_and_one_voiceschanged_brings_the_whole_list(firefox_binary):
    """Capture cases 2a and 2b (a tab of a warm parent in a new content process): the first ``getVoices()`` gives 0 voices (3/3 and 3/3), then **1** ``voiceschanged``, never 2 (the two
    events of case 1 are those of a cold parent, which the product does not have), and the list is whole when the event comes. The count is read after the round trip of the page."""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/read"))
        record = _settled(page)
        assert record["first"] == 0, record
        assert len(record["events"]) == 1, record
        assert record["events"][0] == {"n": len(NAMES), "names": NAMES}, record


def test_a_second_document_in_the_same_content_process_has_the_whole_list_at_once_and_no_event(firefox_binary):
    """Capture case 3 (a reload, then a navigation to another page of the same site, in the same tab: 6/6): the second document has the whole list at its first call and gets 0 events.
    The first document of the tab reads as in the case above; the second one is the claim."""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/read"))
        first = _settled(page)
        assert first["first"] == 0 and len(first["events"]) == 1, first

        page.reload()
        reloaded = _settled(page)
        assert reloaded["first"] == len(NAMES), reloaded
        assert reloaded["events"] == [], reloaded

        page.goto(sites.url("A", "/read-2"))
        navigated = _settled(page)
        assert navigated["first"] == len(NAMES), navigated
        assert navigated["events"] == [], navigated


def test_a_listener_alone_creates_nothing_and_a_read_after_it_gives_no_voices_and_then_the_event(firefox_binary):
    """Capture case 5a (only ``addEventListener('voiceschanged')``, nothing read: 0 events in 4 s, 3/3; then ``getVoices()`` returns 0 voices and the events come). The page does not read
    until the driver says so; the events that had come at the read are counted by the page itself (``read_at``), and the events after it are the answer to the read."""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/listen"))
        assert page.evaluate("() => window.__rec.events.length") == 0
        page.evaluate("() => { readNow(); roundTrip(); }")
        record = _settled(page)
        assert record["read_at"] == 0, "an event came before the page read anything: %r" % record
        assert record["first"] == 0, record
        assert len(record["events"]) == 1 and record["events"][0] == {"n": len(NAMES), "names": NAMES}, record


def test_reading_speaking_alone_creates_the_registry_and_the_event_comes_without_a_call_to_getvoices(firefox_binary):
    """Capture case 5b (``speechSynthesis.speaking`` read, ``getVoices()`` never called by the page: the events came 26 to 31 ms after the script started, 3/3, and ``getVoices()`` later gave
    the whole list at once). In the engine's source ``SpeechSynthesis::Speaking`` asks ``nsSynthVoiceRegistry::GetInstance()``, which builds the registry of the content process. The page
    makes the round trip after the read, so the count of events is the count."""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/speaking"))
        _until(page, None, "window.__rec.events.length >= 1", "reading `speaking` brought no voiceschanged")
        page.evaluate("() => roundTrip()")
        record = _settled(page)
        assert record["first"] is None and record["read_at"] is None, "the page was not to call getVoices: %r" % record
        assert record["flags"] == {"speaking": False}, record
        assert len(record["events"]) == 1 and record["events"][0] == {"n": len(NAMES), "names": NAMES}, record


def test_pending_and_paused_alone_create_nothing_and_a_read_after_them_gives_no_voices_and_then_the_event(firefox_binary):
    """The case of the design table (``f``: only the listener, or ``pending`` and ``paused``: nothing is created, 0 events, and a ``getVoices()`` after gives 0 and then the events); the capture
    row 5b read ``speaking`` together with these two and attributes the events to ``speaking``, so this row reads only ``pending`` and ``paused``
    (``SpeechSynthesis::Pending`` and ``::Paused`` never ask the registry while the queue is empty). Same shape as the listener alone."""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/pending-paused"))
        assert page.evaluate("() => window.__rec.flags") == {"pending": False, "paused": False}
        assert page.evaluate("() => window.__rec.events.length") == 0
        page.evaluate("() => { readNow(); roundTrip(); }")
        record = _settled(page)
        assert record["read_at"] == 0, "an event came before the page read anything: %r" % record
        assert record["first"] == 0, record
        assert len(record["events"]) == 1 and record["events"][0] == {"n": len(NAMES), "names": NAMES}, record


def test_a_frame_of_another_site_reads_as_the_top_in_a_new_process_and_has_the_list_at_once_in_a_process_that_has_the_registry(firefox_binary):
    """Capture cases 4 and 4b. Tab 1 holds a page of site A with a frame of site B (each site is a process of its own, told apart by host): the top reads 0 voices and gets 1 event, the frame
    reads 0 voices and gets 1 event (case 4 with a warm parent). Tab 2, in the same context, loads the same page: the top is in a new process (0 voices, 1 event) and the frame, whose
    site already has a process with the registry, has the whole list at its first call and gets 0 events (3/3)."""
    with _sites() as sites, _launch(firefox_binary) as browser:
        sites.route("A", "/top", _document("read", sites.url("B", "/read")))
        context, page1 = new_page(browser)
        page1.goto(sites.url("A", "/top"))
        frame1 = wait_frame(page1, sites.origin["B"])
        top1, inside1 = _settled(page1), _settled(page1, frame1)
        for who, record in (("top of tab 1", top1), ("frame of tab 1", inside1)):
            assert record["first"] == 0 and len(record["events"]) == 1 and record["events"][0] == {"n": len(NAMES), "names": NAMES}, (who, record)

        page2 = context.new_page()
        page2.goto(sites.url("A", "/top"))
        frame2 = wait_frame(page2, sites.origin["B"])
        top2, inside2 = _settled(page2), _settled(page2, frame2)
        assert top2["first"] == 0 and len(top2["events"]) == 1 and top2["events"][0] == {"n": len(NAMES), "names": NAMES}, ("top of tab 2", top2)
        assert inside2["first"] == len(NAMES) and inside2["events"] == [], ("frame of tab 2", inside2)


def test_a_dedicated_worker_has_no_speech_synthesis_at_all(firefox_binary):
    """Capture case 6: in a dedicated worker ``typeof speechSynthesis``, ``typeof SpeechSynthesisUtterance`` and ``typeof SpeechSynthesisVoice`` are all ``undefined`` and
    ``'speechSynthesis' in self`` is false (3/3). The worker answers by message; the page waits for it."""
    script = r"""() => new Promise(resolve => {
      const src = "postMessage({s: typeof speechSynthesis, u: typeof SpeechSynthesisUtterance, v: typeof SpeechSynthesisVoice, has: 'speechSynthesis' in self});";
      const w = new Worker(URL.createObjectURL(new Blob([src])));
      w.onmessage = e => { w.terminate(); resolve(e.data); };
      w.onerror = e => { w.terminate(); resolve({error: String(e.message)}); };
    })"""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/listen"))
        assert page.evaluate(script) == {"s": "undefined", "u": "undefined", "v": "undefined", "has": False}


def test_the_voices_are_the_declared_ones_in_the_declared_order_with_the_retail_uri_no_default_and_all_local(firefox_binary):
    """What a voice is in the registry the SAPI backend fills (``SapiService.cpp:306-310`` for the URI, ``:315-316`` for the flags; capture: every voice ``localService`` true, none
    ``default`` true): ``voiceURI`` is ``urn:moz-tts:sapi:<name>?<language>``, ``default`` is false for every voice, ``localService`` is true for every voice, and the order is the one
    that was declared (``DECLARED`` is not alphabetical, so a sorted list is red). Read when the event has brought the list."""
    script = r"""() => new Promise(resolve => {
      const synth = window.speechSynthesis;
      const read = () => synth.getVoices().map(v => [v.name, v.lang, v.voiceURI, v.default, v.localService]);
      if (synth.getVoices().length) return resolve(read());
      synth.addEventListener('voiceschanged', () => resolve(read()), {once: true});
    })"""
    with _sites() as sites, _launch(firefox_binary) as browser:
        _context, page = new_page(browser)
        page.goto(sites.url("A", "/listen"))
        voices = page.evaluate(script)
        assert voices == [[name, lang, "urn:moz-tts:sapi:%s?%s" % (name, lang), False, True] for name, lang in DECLARED], voices
