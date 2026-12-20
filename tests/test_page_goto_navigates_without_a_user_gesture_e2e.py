"""`page.goto` navigates with no user gesture: the document request carries `Sec-Fetch-Site: none`, `-Mode: navigate`, `-Dest: document` and NO `Sec-Fetch-User`,
with the header names in the order of retail's first page (a real browser, e2e, the local server of the test).

WHAT A SITE SEES. The request of the document that a client's `goto` makes. Retail Firefox 159 sends `Sec-Fetch-User: ?1` when the navigation is activated by the user
(a URL typed in the address bar, a reload, a click on a link) and does not send it for the page it opens on its own (the homepage at startup, the restore of a session).
A `goto` is not a gesture of a user, and a request that claims one is a signal: the client navigates with no gesture, always.

THE SOURCE. The three launches of the capture of the startup homepage (`4-homepage-*`) and the three of the URL typed in the address bar (`1-typed-reload-*`) in retail
Firefox 159.0.1 (BuildID 20261102144711, Windows 11), kept in `tests/data/retail_navigation_sec_fetch/` as the keys of each capture the test reads (`document_requests`, `firefox`, `format`, `launch`, `path`, `path_id`), verbatim, without the
keys that name the capture host (`sources.json`: repository, path, commit, sha256 of the whole capture and of the kept keys). The test reads the expected header names and `Sec-Fetch-*` values from
those files, not from a table typed here, and asserts that the three launches of each path agree (the names, in order, and the `Sec-Fetch-*` lines). The server of the capture wrote
the request as it arrived, in a raw socket; this test's server does the same, so the order of the names is the order on the wire. Values of the other headers
(`User-Agent`, `Accept-Language`, `Host`) are not compared: only their names.

THE CASES.
 1. one `goto` to a page of the local server: `Sec-Fetch-Site` none, `-Mode` navigate, `-Dest` document, `Sec-Fetch-User` absent, the header names equal to retail's, in order.
 2. two `goto` in the same tab, one after the other: the second request too has no `Sec-Fetch-User`, `Sec-Fetch-Mode` navigate and `Sec-Fetch-Dest` document, and
    `Sec-Fetch-Site` none. A user who types the second URL in the address bar sends `?1` and `Sec-Fetch-Site: none` (capture `1-typed-reload-*`, RetailCaptures
    `notes/navigation-sec-fetch.md`, path 1): this case is the declared expectation of that gap. The request of the client is the one of the capture of the typed URL in everything
    but `Sec-Fetch-User` (which the capture has, `?1`, and the client never sends: its navigation is never a gesture).

RED BY CONSTRUCTION ON THE ENGINE OF firefox-76. Juggler's navigation passes a valid gesture (`hasValidUserGestureActivation: true`), so the engine sends `Sec-Fetch-User: ?1`
and both cases are red there. The change is in the engine (Juggler, series final 6); the cases turn green with it, and are read at the first round that runs the engine that has it.

Only the local server of the test: no real site, no proxy.
"""
from __future__ import annotations

import hashlib
import json
import socket
import threading
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

DATA = Path(__file__).resolve().parent / "data" / "retail_navigation_sec_fetch"
PAGE = b"<!doctype html><meta charset=utf-8><title>doc</title><body>doc</body>"
USER = "sec-fetch-user"


def _sec_fetch(header_lines):
    """`{name: value}` of the `Sec-Fetch-*` lines of a request, in the case the browser wrote them."""
    found = {}
    for line in header_lines:
        name, _, value = line.partition(":")
        if name.lower().startswith("sec-fetch-"):
            found[name] = value.strip()
    return found


def _retail(path, label):
    """The header names, in order, and the `Sec-Fetch-*` of the document request `label` of the capture `path` of retail (`homepage`: the page it opens on its own; `typed-reload`:
    the URL typed in the address bar): the three launches of the capture, which must agree."""
    sources = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
    assert sorted(sources) == sorted(p.name for p in DATA.iterdir() if p.name != "sources.json"), "the folder holds files that sources.json does not list"
    launches = []
    for name in sorted(sources):
        raw = (DATA / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == sources[name]["sha256"], "%s is not the copy of its source" % name
        capture = json.loads(raw)
        assert capture["firefox"]["Version"] == "159.0.1", name
        if capture["path"] != path:
            continue
        requests = [r for r in capture["document_requests"] if r["label"] == label]
        assert len(requests) == 1, "%s holds %d document requests labelled %s" % (name, len(requests), label)
        launches.append((name, requests[0]["header_names"], _sec_fetch(requests[0]["header_lines"])))
    assert len(launches) == 3, "the capture %s has %d launches, not 3" % (path, len(launches))
    first = launches[0]
    for name, names, sec in launches[1:]:
        assert names == first[1], "the launches of retail do not agree on the header names: %s %r, %s %r" % (first[0], first[1], name, names)
        assert sec == first[2], "the launches of retail do not agree on Sec-Fetch-*: %s %r, %s %r" % (first[0], first[2], name, sec)
    return first[1], first[2]


def _retail_homepage():
    names, sec = _retail("homepage", "homepage")
    assert sec == {"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none"}, "the capture of retail says %r" % (sec,)
    return names, sec


def _retail_typed():
    """What retail sends for a URL typed in the address bar: the same request as the page it opens on its own, plus `Sec-Fetch-User: ?1`."""
    names, sec = _retail("typed-reload", "typed")
    assert sec == {"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none", "Sec-Fetch-User": "?1"}, "the capture of retail says %r" % (sec,)
    return names, sec


class _Site:
    """A raw-socket server that keeps every request as the browser sent it: the request line and each header line, in the order of arrival (no `http.server`, which
    gives no order). One page, `/doc`; every answer is `Cache-Control: no-store` and closes the connection."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []
        self._stop = False
        self._socket = socket.socket()
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen(128)
        self.port = self._socket.getsockname()[1]
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._stop = True
        self._socket.close()

    def url(self, path):
        return "http://127.0.0.1:%d%s" % (self.port, path)

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self._socket.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        conn.settimeout(15)
        try:
            buf = b""
            while b"\r\n\r\n" not in buf:
                chunk = conn.recv(65536)
                if not chunk:
                    return
                buf += chunk
            lines = buf.split(b"\r\n\r\n", 1)[0].decode("latin-1").split("\r\n")
            target = lines[0].split(" ")[1]
            headers = lines[1:]
            with self.lock:
                self.requests.append({"line": lines[0], "path": target.split("?", 1)[0], "query": target.partition("?")[2],
                                      "lines": headers, "names": [h.split(":", 1)[0] for h in headers]})
            body, status = (PAGE, "200 OK") if target.split("?", 1)[0] == "/doc" else (b"no", "404 Not Found")
            conn.sendall(("HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n"
                          % (status, len(body))).encode() + body)
        except (OSError, IndexError):
            pass
        finally:
            conn.close()

    def documents(self, case):
        """The requests of the pages of `case`, in the order they arrived (the favicon and anything else the browser asks for are not of the case)."""
        with self.lock:
            return [r for r in self.requests if r["path"] == "/doc" and ("case=%s" % case) in r["query"].split("&")]


def _read(request):
    sec = _sec_fetch(request["lines"])
    return {name.lower(): value for name, value in sec.items()}


def test_a_goto_sends_the_request_of_the_first_page_of_retail_with_no_sec_fetch_user(firefox_binary):
    """One `goto` to a page of the local server: the document request is the one retail sends for the page it opens on its own, header names and `Sec-Fetch-*`."""
    from invisible_playwright import InvisiblePlaywright

    names, retail_sec = _retail_homepage()
    with _Site() as site:
        with InvisiblePlaywright(seed=7651, binary_path=firefox_binary, headless=True) as browser:
            page = browser.new_context().new_page()
            response = page.goto(site.url("/doc?case=1"), timeout=30_000)
            assert response is not None and response.status == 200
        seen = site.documents("1")
    assert len(seen) == 1, "one goto made %d document requests: %r" % (len(seen), [r["line"] for r in seen])
    request = seen[0]
    got = _read(request)
    expected = {name.lower(): value for name, value in retail_sec.items()}
    assert USER not in got, "the document request of a goto carries Sec-Fetch-User: %r (the header lines received, in order: %r)" % (got[USER], request["lines"])
    assert got == expected, "Sec-Fetch-* of the document request of a goto: %r, retail's first page sends %r (received, in order: %r)" % (got, expected, request["lines"])
    assert request["names"] == names, "the header names of the document request of a goto, in the order received: %r; retail's first page: %r" % (request["names"], names)


def test_a_second_goto_in_the_same_tab_sends_no_sec_fetch_user_either(firefox_binary):
    """Two `goto` in one tab: the second request is a navigation too (mode navigate, dest document) and carries no `Sec-Fetch-User`, as the first. The client's navigation is
    never a gesture of a user; a user who types the second URL would send `?1`. The expectation of that declared gap, stated in `docs/client-hints-sec-fetch.md`."""
    from invisible_playwright import InvisiblePlaywright

    _, typed = _retail_typed()  # the source of the expectation is the capture of the typed URL: it must be intact before the case reads anything
    # What retail sends for a typed URL, less the header of the gesture the client never makes: the declared gap is this header and no other.
    expected = {name.lower(): value for name, value in typed.items() if name.lower() != USER}
    with _Site() as site:
        with InvisiblePlaywright(seed=7652, binary_path=firefox_binary, headless=True) as browser:
            page = browser.new_context().new_page()
            for n in (1, 2):
                response = page.goto(site.url("/doc?case=2&n=%d" % n), timeout=30_000)
                assert response is not None and response.status == 200
        seen = site.documents("2")
    assert [r["query"] for r in seen] == ["case=2&n=1", "case=2&n=2"], "the document requests of two goto, in the order received: %r" % [r["line"] for r in seen]
    for n, request in enumerate(seen, 1):
        got = _read(request)
        assert USER not in got, "the document request %d of a tab carries Sec-Fetch-User: %r (received, in order: %r)" % (n, got[USER], request["lines"])
        assert got == expected, ("the document request %d of a tab: Sec-Fetch-* %r, the URL typed in retail sends %r less Sec-Fetch-User (received, in order: %r)"
                                 % (n, got, expected, request["lines"]))
