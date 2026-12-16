"""The lab of the network oracle answers the connectivity check of the engine as a real network does, and the questions of that check are the lab's, not the page's.

The engine checks the connectivity in its parent process (``NetworkConnectivityService``, user context 0): the HTTPS record of ``cloudflare-dns.com`` and the A and the AAAA of ``example.org``,
through the DoH of the lab. The DoH certificate was self-signed and only a context with ``ignore_https_errors`` accepted it, so the check failed at the TLS (status 804b001e), ``DNS_HTTPS`` became
NOT_AVAILABLE, and a channel opened after the end of the check no longer asked ``_<port>._https.<name>`` (netwerk/protocol/http/nsHttpChannel.cpp:1025-1066 and :8564-8574) while one opened before
it did: in the A/A run 49664633436 (Windows) ``_O._https.journey-o.test`` was in one launch and not in the other. On a real network the check succeeds.

What is proved here, with no engine and no xpcshell (their steps are faked at the boundary):

* the profile of a launch gets the NSS database of the model that trusts the lab CA, once per profile, and the DoH serves a leaf that CA signed (``ab.launch``, ``ab.Lab``);
* a session that never writes its profile through the wrapper's ``write_user_js`` is refused at its entry, and is closed; a name of the wrapper that is gone is an error;
* the DoH answers the three questions of the check with the rdata of ``CONNECTIVITY_ANSWERS``, over TLS, to a client that verifies the chain against the lab CA;
* those questions, and only those (name, type) pairs, when they travel on the browser's own road (tests/test_the_oracle_counts_the_browser_s_own_road_apart.py), are left out of the DNS of a stage, of the journey and of the idle destinations,
  and are listed per launch (``connectivity_summary``);
* a difference in that list is red in the comparison: the reading is compared, not dropped.

Known-bad input: ab_network.py of a8cdb2f4 (the DoH of the lab self-signed, the questions of the check counted in the stage where they land): every test here is red on it, by its assertion.
"""
from __future__ import annotations

import base64
import collections
import ssl
import struct
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Tuple

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_ab_network as ab  # noqa: E402

pytestmark = pytest.mark.unit

CERT9, KEY4, PKCS11 = b"cert9 of the model", b"key4 of the model", b"pkcs11 of the model: its own directory"
CHECK = (("cloudflare-dns.com", 65), ("example.org", 1), ("example.org", 28))


# ------------------------------------------------------------------------------------------------------------------ fakes at the boundary of the launch
def _fake_the_engine_steps(monkeypatch, profiles: List[Path], writes: bool = True) -> Dict[str, Any]:
    """The boundaries ``ab.launch`` uses, faked: the xpcshell step that trusts the CA in a model profile, the wrapper's writer of ``user.js``, the session class and the two helpers of ``_udp_line``.
    ``seen`` has what each one was given; the sessions made take their profile from ``profiles``, in order, and write it through the wrapper's ``write_user_js`` at their entry when ``writes``."""
    import _lab_pki
    import _session_end
    import _udp_line
    from invisible_playwright._juggler import server

    seen: Dict[str, Any] = {"add_ca": [], "writer": [], "sessions": [], "copies": collections.Counter()}

    def add_ca_to_profile(binary, profile, ca_b64, work, timeout=120):
        seen["add_ca"].append((str(binary), Path(profile), ca_b64, Path(work)))
        Path(profile).mkdir(parents=True, exist_ok=True)
        (Path(profile) / "cert9.db").write_bytes(CERT9)
        (Path(profile) / "key4.db").write_bytes(KEY4)
        (Path(profile) / "pkcs11.txt").write_bytes(PKCS11)
        return ["xpcshell [plain] exit=0 result={\"ok\": true, \"trusted_ssl\": true}"]

    def write_user_js(profile, prefs, *, engine=None, engine_argv=None):
        seen["writer"].append((Path(profile), engine))
        Path(profile).mkdir(parents=True, exist_ok=True)
        (Path(profile) / "user.js").write_bytes(b"user_pref(\"fake\", true);\n")
        return Path(profile) / "user.js"

    class Session:
        def __init__(self, **options):
            self.options, self.exited = options, False
            self.profile = profiles[len(seen["sessions"])]
            seen["sessions"].append(self)

        def __enter__(self):
            if writes:
                server.write_user_js(self.profile, {}, engine=self.options["binary_path"])
            return self

        def __exit__(self, *exc):
            self.exited = True

    real_copy = ab.shutil.copyfile

    def counting_copy(source, destination, *args, **kwargs):
        seen["copies"][str(destination)] += 1
        return real_copy(source, destination, *args, **kwargs)

    monkeypatch.setattr(_lab_pki, "add_ca_to_profile", add_ca_to_profile)
    monkeypatch.setattr(server, "write_user_js", write_user_js)
    monkeypatch.setattr(_session_end, "EndingPlaywright", Session)
    monkeypatch.setattr(_udp_line, "egress_by_proxy", lambda gateway, direct=None: (lambda *a, **k: ""))
    monkeypatch.setattr(_udp_line, "measure_servers", lambda gateway: ())
    monkeypatch.setattr(ab.shutil, "copyfile", counting_copy)
    return seen


def _bytes(path: Path):
    """What the file holds, or None when there is no such file (an assertion reads it, a missing file is not an error of the test)."""
    return path.read_bytes() if path.is_file() else None


def _binary(tmp_path: Path) -> str:
    return str(tmp_path / "engine" / "firefox.exe")


# ------------------------------------------------------------------------------------------------------------------------------------- T1 the profile
def test_the_profile_of_a_launch_gets_the_trust_database_once_and_the_doh_serves_a_leaf_of_that_ca(tmp_path, monkeypatch):
    """The model of the binary is made once; each profile written through the wrapper's writer gets ``cert9.db`` and ``key4.db`` once, never ``pkcs11.txt``; the DoH certificate is signed by the CA."""
    from cryptography import x509
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric import ec

    one, two, binary = tmp_path / "profile-one", tmp_path / "profile-two", _binary(tmp_path)
    seen = _fake_the_engine_steps(monkeypatch, [one, two])
    with ab.Lab(host="127.0.0.1") as lab:
        with ab.launch(binary, 7, lab, monkeypatch):
            assert _bytes(one / "cert9.db") == CERT9, "the profile of the launch has the NSS database of the model that trusts the lab CA"
            assert _bytes(one / "key4.db") == KEY4 and not (one / "pkcs11.txt").exists(), "key4.db goes with it, and pkcs11.txt names the directory it was made in: it stays out"
            assert (one / "user.js").is_file() and seen["writer"] == [(one, binary)], "the wrapper's own writer ran, with the engine of the launch: %s" % seen["writer"]
        with ab.launch(binary, 8, lab, monkeypatch):
            assert _bytes(two / "cert9.db") == CERT9 and _bytes(two / "key4.db") == KEY4, "the second profile has them too"
        assert seen["writer"] == [(one, binary), (two, binary)], "the second launch calls the wrapper's writer, not the first launch's: %s" % seen["writer"]
        assert [seen["copies"][str(p / n)] for p in (one, two) for n in ("cert9.db", "key4.db")] == [1, 1, 1, 1], "each file of each profile is copied once: %s" % dict(seen["copies"])
        assert lab.trusted_profiles == [one, two]
        assert len(seen["add_ca"]) == 1, "the model of one binary is made once, for both launches: %d times" % len(seen["add_ca"])
        _binary_seen, _model, ca_b64, _work = seen["add_ca"][0]
        authority = x509.load_der_x509_certificate(base64.b64decode(ca_b64))
        leaf = x509.load_pem_x509_certificate(Path(lab.doh.certificate_path).read_bytes())
        assert leaf.issuer == authority.subject, "the DoH serves a certificate that the CA put in the model signed: its issuer is %s" % leaf.issuer.rfc4514_string()
        try:
            authority.public_key().verify(leaf.signature, leaf.tbs_certificate_bytes, ec.ECDSA(leaf.signature_hash_algorithm))
            signed = True
        except InvalidSignature:
            signed = False
        assert signed, "the signature of the DoH certificate is the CA's"


def test_a_session_that_never_writes_its_profile_through_the_wrapper_is_refused_at_its_entry_and_closed(tmp_path, monkeypatch):
    seen = _fake_the_engine_steps(monkeypatch, [tmp_path / "profile"], writes=False)
    with ab.Lab(host="127.0.0.1") as lab:
        session, refused = ab.launch(_binary(tmp_path), 7, lab, monkeypatch), None
        try:
            with session:
                pass
        except RuntimeError as exc:
            refused = str(exc)
        assert refused is not None, "a launch whose profile never got the lab CA must not run: the engine would not trust the DoH of the lab"
        assert "write_user_js" in refused and seen["sessions"][0].exited, "the reason names the writer, and the session was closed: %s" % refused


def test_a_writer_the_wrapper_does_not_have_is_an_error_and_not_a_silent_launch(tmp_path, monkeypatch):
    from invisible_playwright._juggler import server

    _fake_the_engine_steps(monkeypatch, [tmp_path / "profile"])
    monkeypatch.delattr(server, "write_user_js")
    with ab.Lab(host="127.0.0.1") as lab:
        failed = None
        try:
            ab.launch(_binary(tmp_path), 7, lab, monkeypatch)
        except AttributeError as exc:
            failed = str(exc)
        assert failed is not None, "the launch must fail when the name the wrapper's server imports is gone, so that no profile is left without the CA"


# ------------------------------------------------------------------------------------------------------------------------------------- T3 the DoH
def _answer(port: int, context: ssl.SSLContext, name: str, qtype: int) -> Tuple[int, List[Tuple[int, bytes]]]:
    """(rcode, [(type, rdata)]) of one DoH question: a POST of HTTP/1.1 to /dns-query over TLS at the port, the name of the certificate being ``DOH_HOST``."""
    import socket

    import _doh_servers as ds

    body = ds.encode_query(name, qtype)
    head = ("POST %s HTTP/1.1\r\nHost: %s\r\nContent-Type: application/dns-message\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % (ds.DOH_PATH, ds.DOH_HOST, len(body))).encode("ascii")
    with socket.create_connection(("127.0.0.1", port), timeout=30) as raw, context.wrap_socket(raw, server_hostname=ds.DOH_HOST) as tls:
        tls.sendall(head + body)
        data = b""
        while True:
            chunk = tls.recv(65536)
            if not chunk:
                break
            data += chunk
    header, _sep, message = data.partition(b"\r\n\r\n")
    assert header.startswith(b"HTTP/1.1 200"), header[:60]
    _ident, flags, _qd, answers = struct.unpack("!4H", message[:8])
    i = 12
    while message[i]:
        i += 1 + message[i]
    i += 5
    found = []
    for _ in range(answers):
        rtype, _rclass, _ttl, length = struct.unpack("!HHIH", message[i + 2:i + 12])
        found.append((rtype, message[i + 12:i + 12 + length]))
        i += 12 + length
    return flags & 0xF, found


def test_the_doh_of_the_lab_answers_the_three_questions_of_the_check_over_a_tls_the_lab_ca_signs():
    import _doh_servers as ds

    with ab.Lab(host="127.0.0.1") as lab:
        anything = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        anything.check_hostname, anything.verify_mode = False, ssl.CERT_NONE
        anything.set_alpn_protocols(["http/1.1"])
        for name, qtype in CHECK:
            assert _answer(lab.doh.port, anything, name, qtype) == (ds.RCODE_OK, [(qtype, ds.CONNECTIVITY_ANSWERS[(name, qtype)])]), \
                "the DoH of the lab answers %s type %d with the record a real network gives, NOERROR" % (name, qtype)
        verifying = ssl.create_default_context(cafile=str(ab.lab_trust().ca.ca_pem))
        verifying.set_alpn_protocols(["http/1.1"])
        for name, qtype in CHECK:
            assert _answer(lab.doh.port, verifying, name, qtype) == (ds.RCODE_OK, [(qtype, ds.CONNECTIVITY_ANSWERS[(name, qtype)])]), \
                "a client that verifies the chain against the lab CA gets the same answer for %s type %d" % (name, qtype)
        assert _answer(lab.doh.port, verifying, "unknown.test", 1)[0] == ds.RCODE_NXDOMAIN, "a name that is not the check's and not the lab's is as it was: NXDOMAIN"


# ------------------------------------------------------------------------------------------------------------------------------------- T4 whose questions they are
def _ask(lab, name: str, qtype: int, connection: int) -> None:
    from _doh_servers import DohQuery

    lab.doh.queries.append(DohQuery(name, qtype, "lab"))
    lab.doh.question_connections.append((name, qtype, connection))


def _zone(lab) -> None:
    """The names of the journey in the zone of the DoH, as a lab made with ``journey=True`` has them (these labs run no journey site)."""
    lab.doh.names.update({ab.JOURNEY_A: "127.0.0.1", ab.JOURNEY_O: "127.0.0.1"})


def _launch_stage(lab) -> None:
    """In the stage ``launch``: the three questions of the check on the road of the browser (the connections 5 and 6, which carried no name of the lab), a name of the lab, and the other types of the two
    names of the check, on the roads of a page (the connections 3 and 4: each also carried a name of the lab, asked in a stage after the launch)."""
    _zone(lab)
    lab.gateway._openers[3], lab.gateway._openers[4] = "browser:socket", "core"
    for name, qtype, connection in (("cloudflare-dns.com", 65, 5), ("example.org", 1, 6), ("example.org", 28, 5), ("journey-a.test", 1, 3), ("cloudflare-dns.com", 1, 4), ("example.org", 65, 3)):
        _ask(lab, name, qtype, connection)
    lab.rec.set_phase("journey.00")
    _ask(lab, "journey-a.test", 28, 4)      # the road 4 is a page's: it carried a name of the lab (in another stage, so the stage ``launch`` is as it was)


def test_the_questions_of_the_check_are_not_in_the_dns_of_a_stage_and_the_openers_stay_aligned():
    with ab.Lab(host="127.0.0.1") as lab:
        _launch_stage(lab)
        assert ab.phase_data(lab, "launch")["dns"] == {
            "order": ["journey-a.test", "cloudflare-dns.com"], "types": {"cloudflare-dns.com": [1], "example.org": [65], "journey-a.test": [1]},
            "openers": {"cloudflare-dns.com": ["core"], "example.org": ["browser:socket"], "journey-a.test": ["browser:socket"]}}, \
            "the three questions of the check are left out, the same names with another type are counted, and each opener is the one of its own question"


def test_the_questions_of_the_check_are_not_in_the_dns_of_the_journey():
    with ab.Lab(host="127.0.0.1") as lab:
        _zone(lab)
        lab.rec.set_phase("journey.03")
        for name, qtype in CHECK:
            _ask(lab, name, qtype, 0)       # the road of the browser
        for name, qtype in (("journey-o.test", 1), ("cloudflare-dns.com", 1), ("example.org", 65)):
            _ask(lab, name, qtype, 1)       # the road of a page: it carried a name of the lab
        assert ab.journey_data(lab)["dns"] == {"order": ["journey-o.test", "cloudflare-dns.com"], "types": {"cloudflare-dns.com": [1], "example.org": [65], "journey-o.test": [1]}}


def test_the_questions_of_the_check_are_not_in_the_idle_destinations_and_every_other_name_is():
    lab = SimpleNamespace(doh=SimpleNamespace(queries=[], question_connections=[], names={ab.PAGE_NAME: "127.0.0.1"}), rec=SimpleNamespace(events=[]), norm=ab.Normalizer({}), site=SimpleNamespace(port=41039))
    for name, qtype, connection in (CHECK[0] + (0,), CHECK[1] + (0,), CHECK[2] + (0,), ("background.test", 1, 1), ("cloudflare-dns.com", 1, 1), (ab.PAGE_NAME, 1, 1)):
        lab.doh.queries.append(SimpleNamespace(name=name, qtype=qtype, via="doh"))
        lab.doh.question_connections.append((name, qtype, connection))      # the road 1 is the page's (the sentinel's name is the lab's), the road 0 the browser's
    assert ab.sentinel_signature(lab)["dns"] == ["background.test", "cloudflare-dns.com"], \
        "the three pairs of the check are left out (example.org is only in them); the same name with another type (cloudflare-dns.com type 1) and any other name are counted"


def test_the_questions_of_the_check_are_moved_to_a_list_of_the_launch_and_not_dropped():
    with ab.Lab(host="127.0.0.1") as lab:
        _launch_stage(lab)
        lab.rec.set_phase("journey.01")
        for name, qtype in CHECK:
            _ask(lab, name, qtype, 0)
        assert "cloudflare-dns.com" not in ab.journey_data(lab)["dns"]["types"] and 65 not in ab.phase_data(lab, "launch")["dns"]["types"].get("cloudflare-dns.com", []), \
            "the questions are not counted in the stage where they landed"
        assert ab.connectivity_summary(lab) == [["cloudflare-dns.com", 65], ["example.org", 1], ["example.org", 28]], "the list of the launch has each pair of the check once, sorted"


# ------------------------------------------------------------------------------------------------------------------------------------- T5 the comparison
def _transcript(lab) -> Dict[str, Any]:
    return {"format": ab.FORMAT, "platform": "linux", "seeds": {"0": {"lab": {"launch": lab.norm.walk(ab.launch_data(lab)), "connectivity": ab.connectivity_summary(lab)}}}}


def test_two_transcripts_that_differ_only_in_the_check_of_the_launch_are_red():
    with ab.Lab(host="127.0.0.1") as one, ab.Lab(host="127.0.0.1") as other:
        for lab in (one, other):
            _zone(lab)
            _ask(lab, "journey-a.test", 1, 1)
        for name, qtype in CHECK:
            _ask(one, name, qtype, 0)
        _ask(other, *CHECK[0], 0)
        assert ab.launch_data(one)["dns"] == ab.launch_data(other)["dns"], "the questions of the check are not in the stage, so the stage of the two launches is the same"
        report = ab.compare_transcripts(_transcript(one), _transcript(other), [])
        assert report["verdict"] == "red", "a check that one launch asked and the other did not is a difference"
        assert [d["path"] for d in report["differences"]] == ["seeds/0/lab/connectivity/1/0", "seeds/0/lab/connectivity/1/1", "seeds/0/lab/connectivity/2/0", "seeds/0/lab/connectivity/2/1"], \
            "and it is the only one: %s" % [d["path"] for d in report["differences"]]
