"""The retail browser that makes the trust model of the dual-stack lab ends the way a user's ends, by ``quit``, before its files are copied (``_dualstack_cells.prepare_trust_model``).

THE KNOWN-BAD INPUT. ``prepare_trust_model`` left its ``with CellRetailSession(...)`` without a ``quit``, so ``RetailSession.__exit__`` ended the browser with ``end_session_processes``: ``kill`` of the whole tree and then a wait of
``SESSION_END_DEADLINE_S`` (30 s) for the processes of that tree. Every run that prepares a model (the retail and ours cells that start on a new profile, ``trusting_retail_model`` and ``trusting_profile``) paid those 30 s inside
the launch that ``run_side`` times, because ``started`` is read before ``OPENERS[side]``: the gate-only run 50780337162 read 34-35 s for the retail launch of by-name-socks5-context, gateway-several-addresses(-context) and
http-525-late on Linux against 7.6-7.8 s on Windows, and a silence of 30.6 s in the DNS log of the double between the first browser (the one of the model) and the second.

What is held, with no browser: the browser of the model is ended by ``quit`` while the session is open, the files are copied after that (the browser writes its databases when it ends), an end with a code other than 0 is
a ``RuntimeError`` with the words, and a browser that wrote no file is a ``RuntimeError`` and not an empty model.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_cells as cells  # noqa: E402

pytestmark = pytest.mark.unit


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Dict[str, Any]:
    """``CellRetailSession`` replaced by a recorder whose browser writes its databases only when it ends by ``quit``, as a browser does; no process anywhere."""
    seen: Dict[str, Any] = {"calls": [], "code": 0, "writes": True}

    class Session:
        def __init__(self, executable: str, prefs: Dict[str, Any], capabilities: Dict[str, Any], trusted_ca: Any = None, **rest: Any) -> None:
            seen["calls"].append(("init", executable, trusted_ca))
            self._profile = tmp_path / "profile"

        def __enter__(self) -> "Session":
            self._profile.mkdir()
            seen["calls"].append(("enter",))
            return self

        def __exit__(self, *exc: Any) -> None:
            seen["calls"].append(("exit",))

        @property
        def profile_directory(self) -> Path:
            return self._profile

        def quit(self) -> int:
            seen["calls"].append(("quit",))
            if seen["writes"]:
                for name in cells.TRUST_DATABASE_FILES:
                    (self._profile / name).write_bytes(b"database of roots")
            return seen["code"]

    monkeypatch.setattr(cells, "CellRetailSession", Session)
    return seen


def test_the_browser_that_makes_the_model_is_ended_by_quit_before_the_session_is_left(browser: Dict[str, Any], tmp_path: Path) -> None:
    cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")
    steps = [call[0] for call in browser["calls"]]
    assert steps == ["init", "enter", "quit", "exit"], "the browser of the model must end by quit inside the session, so that __exit__ has no tree to kill and wait for 30 s: %s" % steps


def test_the_files_of_the_model_are_the_ones_the_browser_wrote_when_it_ended(browser: Dict[str, Any], tmp_path: Path) -> None:
    model = cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")
    names: List[str] = sorted(path.name for path in model.iterdir())
    assert names == sorted(cells.TRUST_DATABASE_FILES), names
    assert all((model / name).read_bytes() == b"database of roots" for name in cells.TRUST_DATABASE_FILES)


def test_a_browser_that_ends_with_a_code_other_than_0_is_no_model(browser: Dict[str, Any], tmp_path: Path) -> None:
    browser["code"] = 1
    with pytest.raises(RuntimeError, match="ended with code 1"):
        cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")


def test_a_browser_that_wrote_no_database_is_no_empty_model(browser: Dict[str, Any], tmp_path: Path) -> None:
    browser["writes"] = False
    with pytest.raises(RuntimeError, match="wrote no"):
        cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")


def test_the_core_limit_is_lifted_before_the_browser_that_makes_the_model_starts(browser: Dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same collection of cores as every browser of the tests: without it a -11 at the end of this browser left no core (run 50803662350, proxy-http-v6first)."""
    monkeypatch.setattr(cells._crash_cores, "lift_the_core_limit_of_the_session", lambda: browser["calls"].append(("lift",)))
    cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")
    steps = [call[0] for call in browser["calls"]]
    assert steps == ["lift", "init", "enter", "quit", "exit"], "the core limit must be lifted before the browser starts, so that a crash at its end leaves a core: %s" % steps


def test_a_browser_that_ends_by_a_signal_is_an_error_that_says_the_databases_and_the_core_limit(browser: Dict[str, Any], tmp_path: Path) -> None:
    browser["code"] = -11
    with pytest.raises(RuntimeError) as raised:
        cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")
    message = str(raised.value)
    assert "ended with code -11" in message, message
    for name in cells.TRUST_DATABASE_FILES:
        assert name in message, "the error does not say what became of %s: %s" % (name, message)
    assert cells.core_limit_words() in message, message
    assert not (tmp_path / "model" / cells.TRUST_DATABASE_FILES[0]).exists(), "a browser that crashed gives no model"


def test_the_databases_after_the_end_are_complete_only_when_sqlite_says_so(tmp_path: Path) -> None:
    names = list(cells.TRUST_DATABASE_FILES)
    good = sqlite3.connect(str(tmp_path / names[0]))
    good.execute("CREATE TABLE t (a)")
    good.commit()
    good.close()
    (tmp_path / names[1]).write_bytes(b"")
    words = cells.trust_databases_after_the_end(tmp_path)
    assert "%s %d bytes integrity ok" % (names[0], (tmp_path / names[0]).stat().st_size) in words, words
    assert "%s empty" % names[1] in words, words
    (tmp_path / names[1]).write_bytes(b"cut short")
    assert "%s 9 bytes integrity not read as a database" % names[1] in cells.trust_databases_after_the_end(tmp_path)
    (tmp_path / names[1]).unlink()
    assert "%s missing" % names[1] in cells.trust_databases_after_the_end(tmp_path)
