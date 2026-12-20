# wrapper-18: a field of a context is its caller's when the caller wrote it, and the rest follows the session

**Rule.** The zone, the language and the position of a context have one owner, decided once, when the context is made, from the options as its caller wrote them.
- A field that is present in the options of a context is its caller's, whatever its value (a zone written equal to the session's is still the caller's). Nothing of the session moves it: not the exit, not a change of the persona file.
- A field that is absent follows the session: the exit it leaves by and, when the profile has a persona file, the file. The values are the ones the session declares at that moment.
- With a persona file the server holds the values (`LiveState`) and gives them to the contexts that follow; the client never writes the zone, the language or the position of its own initiative, the default context of a persistent launch included (`_persistent_context_kwargs` keeps only what the user wrote with `timezone=` and `locale=`). A session whose file is not written (prefs written by hand, a machine the reader refuses) has no `LiveState`: the default context of a persistent launch is given the values the launch declared (`launch_values_of`).
- The language never follows the exit. A zone the person writes in the file is theirs until the next start; `location: null` gives the position back to the exit.
- A change of the exit has one entry in the server (`setSessionGeo` on the browser): it hands the engine the two commands it already had (`Browser.setTimezoneOverride`, `Browser.setGeolocationOverride`) to the contexts that follow, under the one lock of the persona state, and sends neither a language nor `applyPersonaLive`.

**Enforced by.** `tests/test_the_persona_file_follows_the_session.py` (a zone the caller wrote equal to the session's stays the caller's; a zone the person wrote stays when the exit moves; a launch whose file is not written gives the default context the three the launch declared; the owner of a served browser keeps their zone), `tests/test_a_persistent_context_measures_the_exit_once_per_change.py` (the default context of a persistent launch behind the proxy of the launch follows the exit and the file, with the arguments `__enter__` hands to Playwright), `tests/test_launcher_config.py` and `tests/test_the_zone_follows_the_exit.py` (the persistent launch writes only what the user wrote; a served browser with a persona file hears the exit once).

**Why.** Two owners for a field show a page two values (the zone the client wrote at launch against the zone the file says). A rule that compares the zone of a context with the zone of the session makes the owner of the field depend on what the session says at that moment; a rule from who wrote the field depends on the options alone, and the file, the state and the browser say one value per field.

**Files.** `src/invisible_playwright/_juggler/server.py` (`BrowserDispatcher._given_the_session_s_values`, `op_default_context`, `op_set_session_geo`), `src/invisible_playwright/_session.py` (`_persistent_context_kwargs`, `exit_target`), `src/invisible_playwright/_juggler/exit_follow.py`, `invisible_core.persona_file` (`follows`).

**Don't.**
- Decide that a context follows by comparing its zone with the session's.
- Write the zone, the language or the position in the options of a context from the client when the profile has a persona file.
- Send a language, or the persona command, for a change of the exit.
