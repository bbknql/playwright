"""What the e2e tests of the persona file share: a server of pages, the edit of the file as an editor makes it, and the choice of a GPU the watcher accepts.

The browser looks at ``persona.json`` of its profile once a second (`invisible_core.persona_file.PersonaWatcher`). A test changes the file and then waits
for the READING the change moves (a page, a worker, a context made afterwards); it never waits a number of seconds for the watcher.
"""
from __future__ import annotations

import contextlib
import dataclasses
import importlib
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler

import pytest

from _servers import LocalServer
from _waits import wait_until

#: How long a change of the file may take to be read in a page: far beyond the look of the watcher (1 s) and the message to the engine.
DEADLINE_S = 60

#: The integer limits (WebGL 1 ``getParameter`` names) a test reads beside the renderer and the vendor: MAX_TEXTURE_SIZE, MAX_CUBE_MAP_TEXTURE_SIZE,
#: MAX_RENDERBUFFER_SIZE, MAX_VERTEX_ATTRIBS, MAX_VERTEX_UNIFORM_VECTORS, MAX_VARYING_VECTORS, MAX_FRAGMENT_UNIFORM_VECTORS, MAX_TEXTURE_IMAGE_UNITS,
#: MAX_VERTEX_TEXTURE_IMAGE_UNITS, MAX_COMBINED_TEXTURE_IMAGE_UNITS.
LIMITS = (3379, 34076, 34024, 34921, 36347, 36348, 36349, 34930, 35660, 35661)


@contextlib.contextmanager
def serving(routes):
    """A server on loopback for ``{path: (content type, bytes)}``; yields its base URL (``http://127.0.0.1:<port>``). A page that registers a service
    worker needs a real http origin, and loopback is a secure one."""
    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def do_GET(self):
            route = routes.get(self.path.split("?", 1)[0])
            if route is None:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            kind, body = route
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Service-Worker-Allowed", "/")
            self.end_headers()
            self.wfile.write(body)

    server = LocalServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:%d" % server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def stock_playwright():
    """The stock client (a pinned dev dependency), imported by name: the fork's guard forbids a static import."""
    try:
        return importlib.import_module("playwright.sync_api").sync_playwright
    except ImportError as exc:
        pytest.fail("the stock Playwright client is missing (%s): install the wrapper with its dev extra" % exc, pytrace=False)


def launched_values(profile_dir):
    """The values the launch wrote in the file of this profile."""
    from invisible_core.persona_file import parse_persona, persona_path
    return parse_persona(persona_path(profile_dir).read_bytes())


def other_than_born(what, born, candidates, *, apart=()):
    """The first of ``candidates`` that is neither ``born`` (the value the launch wrote in the file) nor one of ``apart`` (the other values this test names).

    A launch with no ``timezone=`` takes its zone from the exit it measures (``invisible_core._geo.prepare_session_geo``), and its language lists from the
    session: neither is known before the launch, so a test cannot name the value it changes to in advance. The check is made before the change, with the
    two values in the message: a value the file would name that the launch already holds would be no change."""
    chosen = next((c for c in candidates if c != born and c not in apart), None)
    assert chosen is not None, "no %s among %r differs from the one the launch wrote (%r) and from %r" % (what, tuple(candidates), born, tuple(apart))
    assert chosen != born, "the %s the file is about to name (%r) is the one the launch wrote (%r): there would be no change" % (what, chosen, born)
    return chosen


def edit(profile_dir, **changes):
    """Rewrite the file of the profile with these values changed, as an editor saves it: the whole file to a neighbour, then renamed over it, so the
    watcher never reads half of it. Returns the values before and after.

    A rename onto a file that the watcher has open at that instant can be refused by Windows; that is retried until it goes through, within the
    deadline (an editor's save does the same)."""
    from invisible_core.persona_file import parse_persona, persona_path
    path = persona_path(profile_dir)
    before = parse_persona(path.read_bytes())
    after = dataclasses.replace(before, **changes)
    _save(path, (json.dumps(after.to_json(), indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return before, after


def _save(path, data):
    """The bytes to a neighbour of ``path`` and renamed over it, retried while Windows refuses the rename (the watcher has the file open)."""
    tmp = path.with_name(path.name + ".edit")
    tmp.write_bytes(data)
    failures = []

    def renamed():
        try:
            os.replace(tmp, path)
            return True
        except PermissionError as exc:
            failures.append(exc)
            return False

    assert wait_until(renamed, DEADLINE_S, lambda: time.sleep(0.01)), "the file could not be saved over: %s" % (failures[-1:],)


def resave_with_other_bytes(profile_dir):
    """Save the file again with the SAME values and other bytes (four-space indentation, sorted keys): its digest changes and no value does."""
    from invisible_core.persona_file import parse_persona, persona_path
    path = persona_path(profile_dir)
    current = path.read_bytes()
    parse_persona(current)
    data = (json.dumps(json.loads(current.decode("utf-8")), indent=4, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    assert data != current, "the file written again has the same bytes: nothing would change its digest"
    _save(path, data)


def another_gpu(values, *, not_these=()):
    """A GPU of the pool that the watcher accepts for the machine of ``values`` (``diff``: the whole machine is checked, the processors of the
    machine must belong to the GPU's family) and that a page can tell from the machine's own: another renderer, another vendor and at least one of
    ``LIMITS`` with another value. Returns it as the file writes it."""
    from invisible_core import _webgl_personas
    from invisible_core.persona_file import Gpu, PersonaFileError, diff, parse_persona

    def limits(gpu):
        declared = dict(item.split("|") for item in gpu.int_params.split(","))
        return tuple(declared.get(str(name)) for name in LIMITS)

    for persona in _webgl_personas._gpu_pool():
        gpu = Gpu(persona["renderer"], persona["vendor"], persona["prefs"][_webgl_personas.PERSONA_RECORD_KEYS[2]])
        if gpu.renderer == values.gpu.renderer or gpu.vendor == values.gpu.vendor or limits(gpu) == limits(values.gpu) or gpu in not_these:
            continue
        candidate = dataclasses.replace(values, gpu=gpu)
        try:
            parse_persona(json.dumps(candidate.to_json()).encode("utf-8"))
            diff(values, candidate)
        except PersonaFileError:
            continue
        return gpu
    pytest.fail("no GPU of the core's pool differs from %r in renderer, vendor and a limit and is accepted for this machine" % (values.gpu.renderer,), pytrace=False)
