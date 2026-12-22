# wrapper-19: the first number of the version is the number of the engine

**Rule.** The version of this package is `<engine>.<package number>.<correction>`. The first number is the N of the `firefox-N` that the installed core is sealed to, and every requirement on `invisible-core` takes a core of that same N: an exact `==`, or `>=N.x` together with `<N+1`. The second number is the package's own: it grows by one with each published version and never starts again from zero, not even when the engine changes. The third is a small correction of the same version. *Question:* does the version start with the number of the engine of the core's seal, can no requirement resolve to a core of another number, and did the second number grow?

**Enforced by.** `tests/test_the_version_number_is_the_number_of_the_engine.py`, run by the unit job of the gates and by the step "the suite" of the job `gate` in `.github/workflows/publish.yml`, which the upload to PyPI needs.

**Why.** One number says which engine a person has, in this package and in every other `invisible-*` package: two parts of one install cannot be on two engines. A number of its own for each package said nothing about the engine (0.64.1 drives `firefox-74`, and its number says nothing about that).

**Files.** `pyproject.toml` (`version`, the pin of `invisible_core`), `tests/test_the_version_number_is_the_number_of_the_engine.py`.

**Don't.**
- Write the number of the engine in the test: it is read from the seal of the installed core.
- Widen the pin of the core to a range that reaches the next engine.
- Start the second number again from zero at a new engine.
