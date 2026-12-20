"""The wrapper's side of the persona file (`invisible_core.persona_file`): the launch declares what the file records, the server writes it
into the profile it makes and watches it, and a change of the five values a person may change reaches the browser, the contexts and the
pages' keyboards.

The core holds the file, the rules of a change and the message (`invisible_core/tests/test_persona_file.py`); here, with the engine's
process replaced by a stand-in that records what it is sent, what the wrapper wires is read back. Nothing starts a browser.

Known-bad: `persona.json` absent from the profile of a launch; its key in `user.js`; a change of the file that sends nothing to the engine,
or that reaches a context whose caller wrote its own zone; a keyboard that changes only for the pages made afterwards; a context made after
a change that is given the zone the session had at its launch.
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import threading

import pytest
from invisible_core import decide_session_locale
from invisible_core.juggler.connection import EventListeners
from invisible_core.juggler.keyboard import Keyboard
from invisible_core.process import SessionToken
from invisible_core.persona_file import (APPLY_PERSONA_LIVE, PERSONA_PREF, SET_GEOLOCATION, LiveState, parse_persona, state_for,
                                         values_of_launch)

from _browser_census import closes_with_the_test
from _lab_egress import an_exit
from invisible_playwright import _session
from invisible_playwright._juggler import server as module
from invisible_playwright._juggler.server import BrowserTypeDispatcher, JugglerServer, take_session_motion

pytestmark = pytest.mark.unit

SEED = 7
POSITION = {"latitude": 40.7, "longitude": -74.0, "accuracy": 3000.0}


class _Engine(EventListeners):
    def __init__(self):
        EventListeners.__init__(self)
        closes_with_the_test(self)
        self.sent = []
        self._n = 0

    def send(self, method, params=None, session=None, timeout=30.0):
        self.sent.append((method, params))
        if method == "Browser.createBrowserContext":
            self._n += 1
            return {"browserContextId": "ctx-%d" % self._n}
        return {"browserContextId": "ctx-1", "targetId": "t-1"}

    def startup_send(self, method, params=None):
        return self.send(method, params)

    def close(self, timeout=5.0):
        pass


def _held_files(root):
    """The files of the profile the core writes (the session's lock, held open, is not one of them)."""
    return {name: (root / name).read_bytes() for name in ("user.js", "persona.json") if (root / name).is_file()}


class _Launched:
    """A launch through `op_launch`, with the engine's process replaced: the browser dispatcher, the engine, and what the profile held when the
    engine was started."""

    def __init__(self, monkeypatch, *, pin=None, position=POSITION, seed=SEED):
        monkeypatch.setattr(_session, "resolve_executable", lambda path: pathlib.Path("firefox"))
        from invisible_playwright.launcher import InvisiblePlaywright

        session = InvisiblePlaywright(seed=seed, binary_path="firefox", pin=pin)
        session._timezone, session._locale, session._exit = "America/New_York", decide_session_locale("en-US"), an_exit()
        session._geolocation = dict(position) if position else None
        session._session_token = SessionToken.mint()
        self.prefs = session._build_prefs()
        env = session._build_env(self.prefs)
        self.engine = _Engine()
        self.profile_held = {}
        server = self.server = JugglerServer()
        server.attach(type("R", (), {"emit_message": lambda self, m: None})())
        launched = self

        def fake_launch(executable, profile_dir, **kwargs):
            root = pathlib.Path(profile_dir)
            launched.profile = root
            launched.profile_held = _held_files(root)
            return launched.engine

        monkeypatch.setattr(module.juggler, "launch", fake_launch)
        result = BrowserTypeDispatcher(server).op_launch(
            {"executablePath": "x", "firefoxUserPrefs": self.prefs, "env": [{"name": k, "value": v} for k, v in env.items()]})
        self.browser = server.object(result["browser"]["guid"])

    def close(self):
        self.server.shutdown()


@pytest.fixture
def launched(monkeypatch):
    run = _Launched(monkeypatch, pin={"dark_theme": True})
    yield run
    run.close()


def _file(run):
    return json.loads(run.profile_held["persona.json"])


def test_a_launch_writes_the_persona_file_with_what_it_declares_and_its_key_never_reaches_user_js(launched):
    doc = _file(launched)
    assert doc["seed"] == SEED and doc["pin"] == {"dark_theme": True}
    assert doc["timezone"] == "America/New_York" and doc["languages"] == ["en-US", "en"] and doc["location"] == POSITION
    assert doc["keyboard"] == launched.prefs[module.KEYBOARD_LAYOUT_PREF]
    assert PERSONA_PREF not in launched.profile_held["user.js"].decode("utf-8")
    assert "invisible.server" not in launched.profile_held["user.js"].decode("utf-8")
    assert launched.browser._persona_watcher is not None and launched.browser.live is not None


def test_the_launcher_declares_the_seed_the_pin_and_the_position_and_never_takes_a_callers_own(monkeypatch):
    run = _Launched(monkeypatch, pin={"dark_theme": True})
    try:
        declared = json.loads(run.prefs[PERSONA_PREF])
        assert declared == {"seed": SEED, "pin": {"dark_theme": True}, "location": POSITION}
        assert PERSONA_PREF not in take_session_motion(run.prefs)[0]
    finally:
        run.close()
    from invisible_core import generate_profile
    prefs = _session.build_prefs(profile=generate_profile(seed=SEED), locale=decide_session_locale("en-US"), timezone="Europe/Rome",
                                 extra_prefs={PERSONA_PREF: "mine"}, virtual_display=False, cursor_engine="python", humanize=False,
                                 session_seed=None)
    assert PERSONA_PREF not in prefs or prefs[PERSONA_PREF] == "mine"       # no seed: nothing declared by the launcher


def _watch(run):
    run.browser._persona_watcher.stop()          # the test looks by hand: no look of the thread between two lines
    run.engine.sent.clear()


def _edit(run, **changes):
    path = run.profile / "persona.json"
    path.write_bytes((json.dumps(dataclasses.replace(parse_persona(path.read_bytes()), **changes).to_json()) + "\n").encode("utf-8"))
    return run.browser._persona_watcher.poll()


def test_a_change_of_the_file_reaches_the_default_context_and_a_context_with_its_own_zone_keeps_it(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        own = browser.op_new_context({"timezoneId": "Asia/Tokyo", "locale": "en-US"})
        default = browser.op_default_context({"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION})
        contexts = {c.context_id: c for c in browser.contexts}
        assert contexts[None].follows == {"timezone", "languages", "location"}
        assert [c.follows for c in browser.contexts if c.context_id][0] == {"languages", "location"}
        _watch(run)
        assert _edit(run, timezone="Europe/Rome", languages=("it-IT", "it", "en-US", "en")) is not None
        names = [name for name, _ in run.engine.sent]
        assert names == [APPLY_PERSONA_LIVE]
        applied = run.engine.sent[0][1]
        own_id = [c.context_id for c in browser.contexts if c.context_id][0]
        assert applied["contexts"] == [{"browserContextId": own_id, "locale": "it-IT, it, en-US, en"},
                                       {"timezoneId": "Europe/Rome", "locale": "it-IT, it, en-US, en"}]
        assert applied["prefs"] == {"intl.accept_languages": "it-IT, it, en-US, en", "juggler.locale.override": "it-IT, it, en-US, en",
                                    "juggler.timezone.override": "Europe/Rome"}
        assert default is not None and own is not None
    finally:
        run.close()


@pytest.mark.parametrize("make", ["op_new_context", "op_default_context"])
def test_a_change_that_comes_while_a_context_is_made_waits_for_it_and_then_reaches_it(monkeypatch, make):
    """The fixed interleaving: the change is looked at (its own thread) after the context's options went to the engine and before the context is
    in the list a change is sent to. The change is applied after the context is made and the context has the new zone: with no lock the change
    went over the contexts of the list, the new one was not in it, and it kept the zone of its options for good."""
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        _watch(run)
        options_sent, threads, over_inside = browser._apply_context_options, [], []
        path = run.profile / "persona.json"

        def options_then_the_change(context_id, params):
            options_sent(context_id, params)
            path.write_bytes((json.dumps(dataclasses.replace(parse_persona(path.read_bytes()), timezone="Europe/Rome").to_json()) + "\n").encode())
            thread = threading.Thread(target=browser._persona_watcher.poll)
            thread.start()
            threads.append(thread)
            thread.join(0.3)                      # long enough for a change that nothing holds back to be over
            over_inside.append(not thread.is_alive())

        monkeypatch.setattr(browser, "_apply_context_options", options_then_the_change)
        reply = getattr(browser, make)({"timezoneId": "America/New_York", "locale": "en-US"})
        threads[0].join(10)
        assert not threads[0].is_alive() and over_inside == [False], "the change was applied while the context was being made"
        made = browser.contexts[-1]
        assert reply["context"]["guid"] == made.guid and "timezone" in made.follows
        applied = [params for name, params in run.engine.sent if name == APPLY_PERSONA_LIVE]
        assert len(applied) == 1
        assert [e for e in applied[0]["contexts"] if e.get("browserContextId") == made.context_id and e.get("timezoneId") == "Europe/Rome"]
        assert browser.live.values.timezone == "Europe/Rome"
    finally:
        run.close()


def test_a_context_a_remote_client_makes_after_a_change_is_given_what_the_session_declares_now(monkeypatch):
    """`launch_server` + `connect`: the client process has no `state_for` (the state is in the server's process) and the server fills what a
    standard client leaves out from the defaults it took ONCE at launch (`RemoteEndpoint._prepared`). A context made after a change must have
    the zone, the language and the position of the session now, and follow the session in them, as a context of the in-process client does."""
    from invisible_core.persona_file import Location
    from invisible_playwright._juggler.remote import RemoteEndpoint
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        browser.op_default_context({"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION})
        _watch(run)
        assert _edit(run, timezone="Europe/Rome", languages=("it-IT", "it", "en-US", "en"), location=Location(41.9, 12.5, 4000.0)) is not None
        endpoint = RemoteEndpoint.__new__(RemoteEndpoint)
        endpoint.browser, endpoint.context_options_override = browser, False
        endpoint.context_defaults = {"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION}      # taken once, at the launch
        message = endpoint._prepared({"guid": browser.guid, "method": "newContext", "params": {}})
        run.engine.sent.clear()
        browser.op_new_context(message["params"])
        sent = dict((name, params) for name, params in run.engine.sent if name in ("Browser.setTimezoneOverride", "Browser.setGeolocationOverride"))
        assert sent["Browser.setTimezoneOverride"]["timezoneId"] == "Europe/Rome", "a remote client's context got the zone the session had at its launch"
        assert sent["Browser.setGeolocationOverride"]["geolocation"]["latitude"] == 41.9
        assert browser.contexts[-1].follows == {"timezone", "languages", "location"}
    finally:
        run.close()


def test_a_new_position_goes_to_each_context_that_follows_by_the_command_that_exists(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        run.browser.op_default_context({"geolocation": POSITION})
        _watch(run)
        from invisible_core.persona_file import Location
        assert _edit(run, location=Location(35.0, 139.0, 2000.0)) is not None
        assert run.engine.sent == [(SET_GEOLOCATION, {"geolocation": {"latitude": 35.0, "longitude": 139.0, "accuracy": 2000.0}})]
    finally:
        run.close()


def test_a_fixed_value_edited_in_the_file_sends_nothing(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        run.browser.op_default_context({})
        _watch(run)
        assert _edit(run, seed=11) is None
        assert run.engine.sent == []
    finally:
        run.close()


def test_a_new_keyboard_reaches_the_pages_that_exist_and_the_ones_made_later_and_sends_nothing(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        page = type("P", (), {})()
        page.actions = type("A", (), {})()
        page.actions.keyboard = Keyboard(object(), "s", None, acts=None, layout=run.browser.layout)
        context = run.browser.op_default_context({})
        run.browser.contexts[-1].pages.append(page)
        _watch(run)
        assert _edit(run, keyboard="0419:00000419;0409:00000409") is not None
        assert page.actions.keyboard.layouts == ["00000419", "00000409"]
        assert run.browser.layout == "0419:00000419;0409:00000409" and run.engine.sent == []
        seen = {}

        class _Actions:
            def __init__(self, conn, session, lifecycle, injected, **kw):
                seen.update(kw)

        monkeypatch.setattr(module, "Actions", _Actions)
        run.browser.actions_for_page("S", lifecycle=None, injected=None, number=2)
        assert seen["layout"] == "0419:00000419;0409:00000409" and context is not None
    finally:
        run.close()


def test_a_context_made_after_a_change_is_given_what_the_session_declares_now(monkeypatch):
    """The in-process client does not write the zone, the language and the position of a context while the session has a persona file: the server
    gives the session's values at that moment, so a context made after a change has the new ones."""
    run = _Launched(monkeypatch)
    try:
        token = run.browser._persona_token
        state = state_for(token)
        assert state is run.browser.live and not state.changed()
        launcher = _Defaults()
        launcher._session_token = type("T", (), {"value": token})()
        before = {"timezone_id": "America/New_York", "locale": "en-US", "geolocation": POSITION, "viewport": {"width": 1}}
        assert launcher._defaults_this_side_gives(before) == {"viewport": {"width": 1}}       # the persona file decides these three, not the launch's copy
        assert before["timezone_id"] == "America/New_York"
        _watch(run)
        _edit(run, timezone="Europe/Rome", languages=("it-IT", "it"))
        run.engine.sent.clear()
        made = _session.merged_context_kwargs(launcher._defaults_this_side_gives(before), {})
        assert made.pop("viewport") == {"width": 1}                                           # the rest of the defaults goes on as it was
        run.browser.op_new_context(_protocol_options(made))
        sent = _sent_about_a_context(run)
        assert sent["Browser.setTimezoneOverride"]["timezoneId"] == "Europe/Rome"
        assert sent["Browser.setLocaleOverride"]["locale"] == "it-IT, it"
        assert sent["Browser.setGeolocationOverride"]["geolocation"] == POSITION
    finally:
        run.close()
    assert state_for(token) is None                            # the end of the session takes its state out
    assert launcher._defaults_this_side_gives(before) is before    # no state, no persona file: the launch's defaults stay


def _protocol_options(kwargs):
    """The options a client puts in `newContext` for these keywords (the zone is the only one spelled differently)."""
    return {("timezoneId" if key == "timezone_id" else key): value for key, value in kwargs.items()}


def _sent_about_a_context(run):
    return dict((name, params) for name, params in run.engine.sent
                if name in ("Browser.setTimezoneOverride", "Browser.setLocaleOverride", "Browser.setGeolocationOverride"))


def _remote_endpoint(browser, defaults, override=False):
    from invisible_playwright._juggler.remote import RemoteEndpoint
    endpoint = RemoteEndpoint.__new__(RemoteEndpoint)
    endpoint.browser, endpoint.context_options_override, endpoint.context_defaults = browser, override, dict(defaults)
    return endpoint


def test_with_no_change_a_remote_client_and_an_in_process_one_make_the_context_the_launch_declared(monkeypatch):
    """The first context, before any change of the file, is given what the launch declared whoever makes it: the same three commands and the same
    values as a context that carries the launch's defaults itself, and it follows the session in all three."""
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        declared = {"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION}
        run.engine.sent.clear()
        browser.op_new_context(dict(declared))                                                  # the launch's own copy, written by the caller
        reference = _sent_about_a_context(run)
        assert set(reference) == {"Browser.setTimezoneOverride", "Browser.setLocaleOverride", "Browser.setGeolocationOverride"}
        run.engine.sent.clear()
        message = _remote_endpoint(browser, declared)._prepared({"guid": browser.guid, "method": "newContext", "params": {}})
        assert not set(message["params"]) & {"timezoneId", "locale", "geolocation"}             # this side writes none of them: the server gives them
        browser.op_new_context(message["params"])
        remote = _sent_about_a_context(run)
        run.engine.sent.clear()
        launcher = _Defaults()
        launcher._session_token = type("T", (), {"value": browser._persona_token})()
        in_process = {"timezone_id": "America/New_York", "locale": "en-US", "geolocation": POSITION}
        browser.op_new_context(_protocol_options(_session.merged_context_kwargs(launcher._defaults_this_side_gives(in_process), {})))
        local = _sent_about_a_context(run)
        for sent in (remote, local):
            assert {name: {k: v for k, v in params.items() if k != "browserContextId"} for name, params in sent.items()} == {
                name: {k: v for k, v in params.items() if k != "browserContextId"} for name, params in reference.items()}
        assert [c.follows for c in browser.contexts[-3:]] == [frozenset({"timezone", "languages", "location"})] * 3
    finally:
        run.close()


def test_a_remote_client_with_the_override_gets_the_session_s_values_over_what_it_wrote(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        endpoint = _remote_endpoint(browser, {"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION}, override=True)
        written = {"timezoneId": "Asia/Tokyo", "locale": "ja-JP", "geolocation": {"latitude": 1.0, "longitude": 2.0, "accuracy": 3.0}, "colorScheme": "dark"}
        params = endpoint._prepared({"guid": browser.guid, "method": "newContext", "params": dict(written)})["params"]
        assert params == {"colorScheme": "dark"}                                                # the three are the session's to give; the rest is the client's
        _watch(run)
        assert _edit(run, timezone="Europe/Rome") is not None
        run.engine.sent.clear()
        browser.op_new_context(params)
        assert _sent_about_a_context(run)["Browser.setTimezoneOverride"]["timezoneId"] == "Europe/Rome"
        assert browser.contexts[-1].follows == {"timezone", "languages", "location"}
    finally:
        run.close()


def test_a_context_with_a_proxy_of_its_own_is_given_no_value_of_the_session_and_follows_nothing(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        seen = []
        monkeypatch.setattr(module, "own_proxy_context", lambda params, *rest: (seen.append(params) or None, params))     # the exit of that proxy decides them
        declared = {"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION}
        endpoint = _remote_endpoint(browser, declared)
        message = endpoint._prepared({"guid": browser.guid, "method": "newContext", "params": {"proxy": {"server": "http://p:1"}}})
        assert set(message["params"]) == {"proxy"}
        run.engine.sent.clear()
        browser.op_new_context(message["params"])
        assert _sent_about_a_context(run) == {} and browser.contexts[-1].follows == frozenset()
        assert seen == [{"proxy": {"server": "http://p:1"}}]
    finally:
        run.close()


def test_a_context_that_writes_its_own_zone_keeps_it_and_the_session_gives_it_the_rest(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        browser = run.browser
        message = _remote_endpoint(browser, {"timezoneId": "America/New_York", "locale": "en-US", "geolocation": POSITION})._prepared(
            {"guid": browser.guid, "method": "newContext", "params": {"timezoneId": "Asia/Tokyo"}})
        assert message["params"] == {"timezoneId": "Asia/Tokyo"}
        run.engine.sent.clear()
        browser.op_new_context(message["params"])
        sent = _sent_about_a_context(run)
        assert sent["Browser.setTimezoneOverride"]["timezoneId"] == "Asia/Tokyo" and sent["Browser.setLocaleOverride"]["locale"] == "en-US, en"
        assert sent["Browser.setGeolocationOverride"]["geolocation"] == POSITION
        own = browser.contexts[-1]
        assert own.follows == {"languages", "location"}
        _watch(run)
        assert _edit(run, timezone="Europe/Rome") is not None
        applied = run.engine.sent[0][1]
        assert [e for e in applied["contexts"] if e.get("browserContextId") == own.context_id] == []     # its zone is its own: a change does not reach it
    finally:
        run.close()


class _Defaults(_session.CommonLaunch):
    def __init__(self):
        pass


def test_closing_the_browser_ends_the_watcher_and_takes_the_state_out(monkeypatch):
    run = _Launched(monkeypatch)
    thread = run.browser._persona_watcher._thread
    token = run.browser._persona_token
    assert thread.is_alive() and state_for(token) is not None
    run.browser.op_close({})
    assert not thread.is_alive() and state_for(token) is None
    run.close()


def test_a_launch_that_names_no_session_is_given_one_and_its_profile_gets_the_file_of_that_session(monkeypatch):
    """`session_for_launch` composes a session for a launch that names none, so its profile has a machine to describe too."""
    run = _Launched.__new__(_Launched)
    monkeypatch.setattr(module.juggler, "launch", lambda executable, profile_dir, **kw: _held(run, profile_dir))
    run.engine = _Engine()
    server = JugglerServer()
    server.attach(type("R", (), {"emit_message": lambda self, m: None})())
    try:
        BrowserTypeDispatcher(server).op_launch({"executablePath": "x"})
    finally:
        server.shutdown()
    doc = json.loads(run.profile_held["persona.json"])
    assert 0 <= doc["seed"] < 2 ** 31 and doc["pin"] == {} and PERSONA_PREF not in run.profile_held["user.js"].decode("utf-8")


def _held(run, profile_dir):
    run.profile_held = _held_files(pathlib.Path(profile_dir))
    return run.engine


def test_a_machine_value_changed_in_the_file_reaches_the_browser_as_one_typed_pref(monkeypatch):
    run = _Launched(monkeypatch)
    try:
        run.browser.op_default_context({})
        _watch(run)
        from invisible_core import generate_profile
        from invisible_core._invariants import _family_threads
        machine = generate_profile(SEED)
        other = next(n for n in sorted(_family_threads(machine.hardware.cpu_family)) if n != machine.hardware.concurrency)
        assert _edit(run, processors=other) is not None
        assert run.engine.sent == [(APPLY_PERSONA_LIVE, {"contexts": [], "prefs": {"zoom.stealth.hw_concurrency": other}})]
        assert type(run.engine.sent[0][1]["prefs"]["zoom.stealth.hw_concurrency"]) is int
    finally:
        run.close()


def test_the_next_start_of_a_profile_makes_the_machine_its_persona_file_describes(tmp_path, monkeypatch):
    """The constructor reads the profile's file: a person's edit of a value of the machine while the browser was closed is the pin of this start,
    the caller's own pin wins (the two media features of the file are among them)."""
    from invisible_core import generate_profile
    from invisible_core._invariants import _family_threads
    from invisible_core.persona_file import PERSONA_FILE, write_persona, values_of_launch
    from invisible_core import translate_profile_to_prefs, SessionLocale
    from invisible_playwright.launcher import InvisiblePlaywright
    machine = generate_profile(SEED)
    prefs = translate_profile_to_prefs(machine, locale=SessionLocale.of("en-US"), timezone="America/New_York")
    write_persona(tmp_path, values_of_launch(prefs, seed=SEED))
    path = tmp_path / PERSONA_FILE
    other = next(n for n in sorted(_family_threads(machine.hardware.cpu_family)) if n != machine.hardware.concurrency)
    path.write_bytes(json.dumps(dict(json.loads(path.read_bytes()), processors=other, storage_quota_mb=5000, reduced_motion=True)).encode())
    session = InvisiblePlaywright(profile_dir=tmp_path, binary_path="firefox")
    assert session.seed == SEED
    assert session._profile.hardware.concurrency == other and session._profile.hardware.storage_quota_mb == 5000
    assert session._profile.hardware.reduced_motion is True and session._profile.hardware.reduced_transparency is False
    assert session._extra_prefs is None                   # nothing is written over the profile's prefs: each pref follows its own field
    session._timezone, session._locale, session._exit = "America/New_York", decide_session_locale("en-US"), an_exit()
    assert session._build_prefs()["ui.prefersReducedMotion"] == 1
    again = InvisiblePlaywright(profile_dir=tmp_path, binary_path="firefox", pin={"hardware.storage_quota_mb": 4000})
    assert again._profile.hardware.storage_quota_mb == 4000 and again._profile.hardware.concurrency == other
    assert InvisiblePlaywright(seed=SEED, binary_path="firefox")._extra_prefs is None      # a session with no profile reads nothing
