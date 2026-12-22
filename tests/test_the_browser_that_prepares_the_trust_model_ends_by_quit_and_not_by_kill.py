"""The retail browser that makes the trust model of the dual-stack lab ends the way a user's ends, by ``quit``, before its files are copied (``_dualstack_cells.prepare_trust_model``).

THE KNOWN-BAD INPUT. ``prepare_trust_model`` left its ``with CellRetailSession(...)`` without a ``quit``, so ``RetailSession.__exit__`` ended the browser with ``end_session_processes``: ``kill`` of the whole tree and then a wait of
``SESSION_END_DEADLINE_S`` (30 s) for the processes of that tree. Every run that prepares a model (the retail and ours cells that start on a new profile, ``trusting_retail_model`` and ``trusting_profile``) paid those 30 s inside
the launch that ``run_side`` timed then, because ``started`` was read before ``OPENERS[side]`` (today ``launch_starts`` reads it between the profile of the run and its browser): the gate-only run 50780337162 read 34-35 s for the retail launch of by-name-socks5-context, gateway-several-addresses(-context) and
http-525-late on Linux against 7.6-7.8 s on Windows, and a silence of 30.6 s in the DNS log of the double between the first browser (the one of the model) and the second.

What is held, with no browser: the browser of the model is ended by ``quit`` while the session is open, the files are copied after that (the browser writes its databases when it ends), an end with a code other than 0 is
a ``RuntimeError`` with the words, and a browser that wrote no file is a ``RuntimeError`` and not an empty model. That is the model a retail browser makes (``prepare_trust_model_by_retail``), the way on Windows.

ON LINUX NO BROWSER MAKES THE MODEL. A retail Firefox that imported the roots of lab-trust.pem and ended crashed at its end (-11) in about 1 preparation in 100 (runs 50869653072, pair 5, and 50877991670, pair 1): a crash of a
browser that only makes two databases, no finding about ours. On Linux ``prepare_trust_model`` makes ``cert9.db`` and ``key4.db`` with NSS (``certutil -N --empty-password``, then ``certutil -A -t C,,`` for each certificate of the
bundle, the trust ``trust_roots`` gives), with no browser session; the old code started the retail browser there and these tests are red on it. Held with ``run_certutil`` replaced by a recorder that writes what certutil writes:
the commands, a PEM for each certificate, the two files and nothing else (``pkcs11.txt`` names the directory it was made in), the errors with the words, the two ways of making the model by the platform, the package
and the cores in ``.github/workflows/e2e.yml``, and the core limit a Linux runner needs as root (soft 0 and hard 0: the hard one is lifted too, or a crash leaves no core).
"""
from __future__ import annotations

import os
import re
import sqlite3
import sys
import types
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
    cells.prepare_trust_model_by_retail("firefox", "lab-ca.pem", tmp_path / "model")
    steps = [call[0] for call in browser["calls"]]
    assert steps == ["init", "enter", "quit", "exit"], "the browser of the model must end by quit inside the session, so that __exit__ has no tree to kill and wait for 30 s: %s" % steps


def test_the_files_of_the_model_are_the_ones_the_browser_wrote_when_it_ended(browser: Dict[str, Any], tmp_path: Path) -> None:
    model = cells.prepare_trust_model_by_retail("firefox", "lab-ca.pem", tmp_path / "model")
    names: List[str] = sorted(path.name for path in model.iterdir())
    assert names == sorted(cells.TRUST_DATABASE_FILES), names
    assert all((model / name).read_bytes() == b"database of roots" for name in cells.TRUST_DATABASE_FILES)


def test_a_browser_that_ends_with_a_code_other_than_0_is_no_model(browser: Dict[str, Any], tmp_path: Path) -> None:
    browser["code"] = 1
    with pytest.raises(RuntimeError, match="ended with code 1"):
        cells.prepare_trust_model_by_retail("firefox", "lab-ca.pem", tmp_path / "model")


def test_a_browser_that_wrote_no_database_is_no_empty_model(browser: Dict[str, Any], tmp_path: Path) -> None:
    browser["writes"] = False
    with pytest.raises(RuntimeError, match="wrote no"):
        cells.prepare_trust_model_by_retail("firefox", "lab-ca.pem", tmp_path / "model")


def test_the_core_limit_is_lifted_before_the_browser_that_makes_the_model_starts(browser: Dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same collection of cores as every browser of the tests: without it a -11 at the end of this browser left no core (run 50803662350, proxy-http-v6first)."""
    monkeypatch.setattr(cells._crash_cores, "lift_the_core_limit_of_the_session", lambda: browser["calls"].append(("lift",)))
    cells.prepare_trust_model_by_retail("firefox", "lab-ca.pem", tmp_path / "model")
    steps = [call[0] for call in browser["calls"]]
    assert steps == ["lift", "init", "enter", "quit", "exit"], "the core limit must be lifted before the browser starts, so that a crash at its end leaves a core: %s" % steps


def test_a_browser_that_ends_by_a_signal_is_an_error_that_says_the_databases_and_the_core_limit(browser: Dict[str, Any], tmp_path: Path) -> None:
    browser["code"] = -11
    with pytest.raises(RuntimeError) as raised:
        cells.prepare_trust_model_by_retail("firefox", "lab-ca.pem", tmp_path / "model")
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


# ---- Linux: the model is made by NSS, no browser ----

PEM_BUNDLE = "".join("-----BEGIN CERTIFICATE-----\n%s\n-----END CERTIFICATE-----\n" % body for body in ("QUJDREVGR0g=" * 12, "SUtMTU5PUFE="))
BODIES = ["QUJDREVGR0g=" * 12, "SUtMTU5PUFE="]


@pytest.fixture
def certutil(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Dict[str, Any]:
    """``run_certutil`` replaced by a recorder that writes what certutil writes (the two databases when it makes the database, a row of the listing for each root it adds); ``CellRetailSession`` fails if a test starts it."""
    seen: Dict[str, Any] = {"commands": [], "pems": {}, "listed": [], "fail": None, "database_bytes": b"no sqlite here"}

    def run(arguments: List[str]) -> str:
        seen["commands"].append(list(arguments))
        if seen["fail"] and arguments[0] == seen["fail"][0]:
            raise RuntimeError("certutil %s ended with code 255: %s" % (" ".join(arguments), seen["fail"][1]))
        directory = Path(arguments[arguments.index("-d") + 1][len("sql:"):])
        if arguments[0] == "-N":
            connection_files = [directory / name for name in cells.TRUST_DATABASE_FILES]
            for file in connection_files:
                connection = sqlite3.connect(str(file))
                connection.execute("CREATE TABLE t (a)")
                connection.commit()
                connection.close()
            (directory / "pkcs11.txt").write_text("library=\nname=NSS Internal PKCS #11 Module\nparameters=configdir='%s'\n" % directory, encoding="ascii")
            if seen["database_bytes"] is None:
                (directory / cells.TRUST_DATABASE_FILES[0]).write_bytes(b"")
        elif arguments[0] == "-A":
            name, trust, pem = arguments[arguments.index("-n") + 1], arguments[arguments.index("-t") + 1], Path(arguments[arguments.index("-i") + 1])
            seen["pems"][name] = pem.read_text(encoding="ascii")
            seen["listed"].append("%-60s %s" % (name, trust))
        elif arguments[0] == "-L":
            return "\nCertificate Nickname                                         Trust Attributes\n                                                             SSL,S/MIME,JAR/XPI\n\n" + "\n".join(seen["listed"]) + "\n\n"
        return ""

    def no_browser(*args: Any, **kwargs: Any) -> None:
        pytest.fail("no browser starts to make the model of roots on Linux")

    monkeypatch.setattr(cells, "run_certutil", run)
    monkeypatch.setattr(cells, "CellRetailSession", no_browser)
    monkeypatch.setattr(cells, "TRUST_MODEL_BY_CERTUTIL", True)
    bundle = tmp_path / "lab-trust.pem"
    bundle.write_text(PEM_BUNDLE, encoding="ascii")
    seen["bundle"] = bundle
    return seen


def test_on_linux_the_model_of_roots_is_made_by_certutil_and_no_browser_starts(certutil: Dict[str, Any], tmp_path: Path) -> None:
    model = cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")
    assert model == tmp_path / "model"
    assert [command[0] for command in certutil["commands"]] == ["-N", "-A", "-A", "-L"], certutil["commands"]


def test_elsewhere_the_model_is_made_by_the_browser_that_ends_by_quit(browser: Dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cells, "TRUST_MODEL_BY_CERTUTIL", False)
    monkeypatch.setattr(cells, "run_certutil", lambda arguments: pytest.fail("certutil is for Linux"))
    cells.prepare_trust_model("firefox", "lab-ca.pem", tmp_path / "model")
    assert [call[0] for call in browser["calls"]] == ["init", "enter", "quit", "exit"], browser["calls"]


def test_certutil_makes_the_database_with_an_empty_password_and_adds_each_certificate_alone_as_a_trusted_ca(certutil: Dict[str, Any], tmp_path: Path) -> None:
    cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")
    first, add_a, add_b, listing = certutil["commands"]
    assert first[:2] == ["-N", "--empty-password"] and first[2] == "-d" and first[3].startswith("sql:"), first
    for command, name in ((add_a, "lab-root-0"), (add_b, "lab-root-1")):
        assert command[:1] == ["-A"] and command[command.index("-n") + 1] == name, command
        assert command[command.index("-t") + 1] == cells.CERTUTIL_TRUST == "C,,", "the trust of trust_roots (addCertFromBase64 ... C,,): %s" % command
        assert command[command.index("-d") + 1] == first[3], "every command is for the same database: %s" % command
    assert "addCertFromBase64(base64, \"C,,\")" in cells.TRUST_ROOT_JS
    assert listing[0] == "-L" and listing[listing.index("-d") + 1] == first[3], listing
    assert set(certutil["pems"]) == {"lab-root-0", "lab-root-1"}
    for index, text in enumerate(certutil["pems"][name] for name in ("lab-root-0", "lab-root-1")):
        assert cells.pem_bodies(text) == [BODIES[index]], "one certificate in each file, as certutil -A reads the first only: %s" % text
        assert all(len(line) <= 64 for line in text.splitlines()[1:-1]), text


def test_the_model_holds_the_two_databases_and_not_the_file_that_names_the_directory_they_were_made_in(certutil: Dict[str, Any], tmp_path: Path) -> None:
    model = cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")
    assert sorted(path.name for path in model.iterdir()) == sorted(cells.TRUST_DATABASE_FILES), sorted(path.name for path in model.iterdir())
    assert "integrity ok" in cells.trust_databases_after_the_end(model)


def test_a_bundle_with_no_certificate_is_no_model_and_certutil_is_not_run(certutil: Dict[str, Any], tmp_path: Path) -> None:
    certutil["bundle"].write_text("nothing here\n", encoding="ascii")
    with pytest.raises(RuntimeError, match="holds no certificate"):
        cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")
    assert certutil["commands"] == []


def test_a_certutil_that_fails_is_an_error_with_its_words_and_no_model(certutil: Dict[str, Any], tmp_path: Path) -> None:
    certutil["fail"] = ("-A", "SEC_ERROR_BAD_DATABASE")
    with pytest.raises(RuntimeError, match="SEC_ERROR_BAD_DATABASE"):
        cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")
    assert not (tmp_path / "model" / cells.TRUST_DATABASE_FILES[0]).exists()


def test_a_database_that_sqlite_does_not_say_ok_for_is_no_model(certutil: Dict[str, Any], tmp_path: Path) -> None:
    certutil["database_bytes"] = None
    with pytest.raises(RuntimeError, match="not complete"):
        cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")
    assert not (tmp_path / "model" / cells.TRUST_DATABASE_FILES[0]).exists()


def test_a_root_the_listing_shows_with_no_trust_of_a_ca_is_no_model(certutil: Dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = cells.run_certutil

    def untrusted(arguments: List[str]) -> str:
        out = real(arguments)
        if arguments[0] == "-A":
            certutil["listed"][-1] = certutil["listed"][-1].replace("C,,", ",,")
        return out

    monkeypatch.setattr(cells, "run_certutil", untrusted)
    with pytest.raises(RuntimeError, match="no trust C,,"):
        cells.prepare_trust_model("firefox", str(certutil["bundle"]), tmp_path / "model")


def test_a_machine_without_certutil_is_an_error_that_names_the_package_and_no_other_way(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cells.shutil, "which", lambda name: None)
    monkeypatch.setattr(cells, "CellRetailSession", lambda *a, **k: pytest.fail("no retail browser is the way out when certutil is missing"))
    monkeypatch.setattr(cells, "TRUST_MODEL_BY_CERTUTIL", True)
    bundle = tmp_path / "lab-trust.pem"
    bundle.write_text(PEM_BUNDLE, encoding="ascii")
    with pytest.raises(RuntimeError, match="libnss3-tools"):
        cells.prepare_trust_model("firefox", str(bundle), tmp_path / "model")


def test_a_command_of_certutil_that_ends_with_a_code_other_than_0_says_its_code_and_its_error_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cells.shutil, "which", lambda name: "/usr/bin/certutil")
    monkeypatch.setattr(cells.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=255, stdout="", stderr="certutil: could not open the database"))
    with pytest.raises(RuntimeError, match="ended with code 255: certutil: could not open the database"):
        cells.run_certutil(["-L", "-d", "sql:/x"])


E2E_WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "e2e.yml"


def _job(text: str, name: str) -> str:
    start = text.index("\n  %s:\n" % name)
    following = re.search(r"\n  [a-z0-9][a-z0-9-]*:\n", text[start + 1:])
    return text[start:start + 1 + following.start()] if following else text[start:]


def test_the_workflow_installs_certutil_and_the_dualstack_job_collects_the_cores_of_a_browser_that_crashes() -> None:
    text = E2E_WORKFLOW.read_text(encoding="utf-8")
    packages = re.search(r"\n  linux-deps-e2e:\n(?:.*\n)*?      packages: ([^\n]*)\n", text)
    assert packages and "libnss3-tools" in packages.group(1).split(), "the list of linux-deps-e2e must hold libnss3-tools (certutil makes the model of roots on Linux): %s" % (packages and packages.group(1))
    job = _job(text, "e2e-dualstack-linux")
    assert 'sudo sysctl -w kernel.core_pattern="$RUNNER_TEMP/cores/core.%e.%p.%t"' in job, "the dual-stack job must point the kernel's core pattern at a folder of the job"
    assert 'echo "INVPW_CORE_DIR=$RUNNER_TEMP/cores" >> "$GITHUB_ENV"' in job, "the matrix run as root reads INVPW_CORE_DIR (sudo -E)"
    assert "${{ runner.temp }}/invpw-evidence" in job, "the evidence of a crash (the text of gdb for each core) is uploaded with the reports of the parts"


# ---- the core limit a Linux runner needs as root ----


@pytest.fixture
def rlimit(monkeypatch: pytest.MonkeyPatch) -> Dict[str, Any]:
    """A fake ``resource`` module (the runner's limit: soft 0, hard 0) and a Linux platform; what ``setrlimit`` was given is recorded."""
    seen: Dict[str, Any] = {"set": []}
    fake = types.SimpleNamespace(RLIMIT_CORE=4, RLIM_INFINITY=-1, getrlimit=lambda which: (0, 0), setrlimit=lambda which, limits: seen["set"].append((which, limits)))
    monkeypatch.setitem(sys.modules, "resource", fake)
    monkeypatch.setattr(sys, "platform", "linux")
    return seen


def test_run_as_root_the_hard_core_limit_is_lifted_too_so_that_a_crash_leaves_a_core(rlimit: Dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: 0, raising=False)
    cells._crash_cores.lift_the_core_limit_of_the_session()
    assert rlimit["set"] == [(4, (-1, -1))], "root may lift the hard limit, and the hard limit of a runner is 0: raising the soft one to it leaves 0 (the cores of -11 were never written): %s" % rlimit["set"]


def test_as_another_user_the_soft_core_limit_is_raised_to_the_hard_one(rlimit: Dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: 1001, raising=False)
    cells._crash_cores.lift_the_core_limit_of_the_session()
    assert rlimit["set"] == [(4, (0, 0))], rlimit["set"]
