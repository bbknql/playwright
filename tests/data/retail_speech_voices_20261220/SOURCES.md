# retail_speech_voices_20261220

Three files copied byte for byte from `oss-invisible/RetailCaptures`, `captures/speech-voices/20261220/` (main, last commit of that folder `0675065f8aa84125a012fab1eb2136536b8380ce`): the `speak()` cases (L7) of retail Firefox 159.0.1, BuildID 20261102144711, on Windows 11 (build 26300.10251), 3 launches, a fresh profile each, every utterance at `volume = 0`. Method and result: `notes/speech-voices.md` of that repository, section "speak()".

| file | sha256 (as in the SOURCES.md of the capture) |
|---|---|
| `L7-1.json` | `112db631cd8eec78e5930fd6a2b9c8be2fd3852f61783f9106e3046b293bc7d0` |
| `L7-2.json` | `45596a0a3efd675e34a3faff3370d562d84d6c865fe23e8dcea57dac0ae19abd` |
| `L7-3.json` | `34a0e4d864cd1666bcfae18f4ab661b54dda3189b26fe088908e45325f41aced` |

Used by `tests/test_speak_of_a_declared_voice_ends_as_retail_on_windows_and_as_error_on_linux_e2e.py`, which checks these hashes before it reads the order of the events of `reports[0].speak.default_voice.events`.
