"""A change of the persona file reaches the workers of a page as it reaches the page: one ``languagechange`` per new list, and a GPU that is never half of two.

The file is ``persona.json`` of the profile of the session (`invisible_core.persona_file`); the browser looks at it every second and applies a change of the
values a person may change while it runs. These two tests read the change from the pages' side only, in the places a site reads it.

1. ``languagechange`` in a service worker. Retail Firefox tells every worker of every process when ``intl.accept_languages`` changes
   (``RuntimeService::UpdateAllWorkerLanguages``), service workers included: the worker's ``navigator.languages`` has the new list and its
   ``languagechange`` fires ONCE, and the page's ``window`` hears ONE too. A change that moves no language (the zone) fires none. A second new list is a
   second event, never more. The page reads the worker's list and its count of events through a ``MessageChannel`` it opens for each question; the marker
   that a zone change is applied is the zone the page itself reads, and only then is the count read.
2. The GPU a dedicated worker reads across a change. A worker draws on an ``OffscreenCanvas('webgl')`` made BEFORE the change and reads, over and over,
   the unmasked renderer, the unmasked vendor, ten integer limits and the renderer once more; each read is one JS turn and the next is a task of a
   ``MessageChannel`` (no clock). The change of the file gives the GPU of ANOTHER machine of the pool, whole. The reads that a change does not cut (the
   renderer at their start and at their end is the same) are exactly the old GPU's or exactly the new one's, never a name with the limits of the other;
   a read that began on one GPU and ended on the other is cut by the change, and every one of its values still belongs to one of the two, the old ones
   first. No whole read of the old GPU comes after a whole read of the new one. A worker born after the change reads the new GPU whole, and it is the one
   the first worker settled on.
"""
from __future__ import annotations

import json

import pytest

from _persona_live import DEADLINE_S, LIMITS, another_gpu, edit, launched_values, serving
from _waits import wait_until

pytestmark = pytest.mark.e2e

SEED = 43

FIRST = ("it-IT", "it", "en-US", "en")
SECOND = ("fr-FR", "fr", "en-US", "en")
ZONES = ("Asia/Tokyo", "Pacific/Auckland")

SERVICE_WORKER_PAGE = b"""<!doctype html><title>service worker</title>
<script>
window.__changes = 0;
window.addEventListener('languagechange', () => { window.__changes++; });
window.__ready = navigator.serviceWorker.register('/sw.js')
  .then(() => navigator.serviceWorker.ready)
  .then(registration => { window.__registration = registration; return true; });
function askTheServiceWorker() {
  return new Promise(resolve => {
    const channel = new MessageChannel();
    channel.port1.onmessage = event => resolve(event.data);
    window.__registration.active.postMessage({cmd: 'report'}, [channel.port2]);
  });
}
</script>"""

SERVICE_WORKER = b"""
const instance = Math.random().toString(36).slice(2);
let changes = 0;
self.addEventListener('install', event => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(clients.claim()));
self.addEventListener('languagechange', () => { changes++; });
self.addEventListener('message', event => {
  event.ports[0].postMessage({instance, languages: Array.from(navigator.languages), language: navigator.language, changes});
});
"""

PAGE_STATE = "() => ({languages: Array.from(navigator.languages), changes: window.__changes})"
ZONE = "() => Intl.DateTimeFormat().resolvedOptions().timeZone"


def _persona(launch_dir, firefox_binary):
    from invisible_playwright import InvisiblePlaywright
    return InvisiblePlaywright(seed=SEED, binary_path=firefox_binary, headless=True, humanize=False, locale="en-US", timezone="Europe/Rome",
                               profile_dir=launch_dir)


def test_a_service_worker_hears_one_languagechange_for_each_new_list_and_none_for_a_zone(firefox_binary, tmp_path):
    profile = tmp_path / "profile"
    routes = {"/": ("text/html", SERVICE_WORKER_PAGE), "/sw.js": ("application/javascript", SERVICE_WORKER)}
    with serving(routes) as base, _persona(profile, firefox_binary) as context:
        page = context.new_page()
        page.goto(base + "/", timeout=30_000)
        page.wait_for_function("() => window.__ready", timeout=DEADLINE_S * 1000)
        def pump():
            page.wait_for_timeout(50)       # lets the events of the client be read; the deadline is the only clock

        seen = {}

        def look():
            seen["page"] = page.evaluate(PAGE_STATE)
            seen["worker"] = page.evaluate("() => askTheServiceWorker()")
            return seen

        def same_worker():
            assert seen["worker"]["instance"] == first_instance, (
                "the service worker was stopped and started again between two reads (its count of events begins again): %r" % (seen,))

        def has_the_list(languages, events):
            """The page and the worker read this list, and each has heard the events a retail Firefox gives them by now."""
            look()
            return all(seen[who]["languages"] == list(languages) and seen[who]["changes"] >= events for who in ("page", "worker"))

        def has_the_zone(zone):
            return page.evaluate(ZONE) == zone

        before = launched_values(profile)
        look()
        first_instance = seen["worker"]["instance"]
        assert seen["page"] == {"languages": list(before.languages), "changes": 0}, seen
        assert (seen["worker"]["languages"], seen["worker"]["changes"]) == (list(before.languages), 0), seen

        edit(profile, languages=FIRST)
        assert wait_until(lambda: has_the_list(FIRST, 1), DEADLINE_S, pump), (
            "the page and its service worker did not both read the new list and hear a languagechange: last read %r" % (seen,))
        same_worker()
        assert (seen["page"]["changes"], seen["worker"]["changes"]) == (1, 1), "a new list is ONE languagechange in the page and ONE in the worker: %r" % (seen,)
        assert seen["worker"]["language"] == FIRST[0], seen

        edit(profile, timezone=ZONES[0])           # no language moves: no event, in the page or in the worker
        assert wait_until(lambda: has_the_zone(ZONES[0]), DEADLINE_S, pump), "the page did not read the zone of the file: %s" % page.evaluate(ZONE)
        look()
        same_worker()
        assert (seen["page"]["languages"], seen["worker"]["languages"]) == (list(FIRST), list(FIRST)), seen
        assert (seen["page"]["changes"], seen["worker"]["changes"]) == (1, 1), "a change of the zone is no languagechange: %r" % (seen,)

        edit(profile, languages=SECOND)
        assert wait_until(lambda: has_the_list(SECOND, 2), DEADLINE_S, pump), (
            "the page and its service worker did not both read the second list and hear a second languagechange: last read %r" % (seen,))
        same_worker()
        assert (seen["page"]["changes"], seen["worker"]["changes"]) == (2, 2), "a second list is a SECOND languagechange, never more: %r" % (seen,)

        edit(profile, timezone=ZONES[1])           # the last change of the file: what was sent before it has been heard by now
        assert wait_until(lambda: has_the_zone(ZONES[1]), DEADLINE_S, pump), "the page did not read the second zone of the file: %s" % page.evaluate(ZONE)
        look()
        same_worker()
        assert (seen["page"]["changes"], seen["worker"]["changes"]) == (2, 2), "an event came after the lists were settled: %r" % (seen,)


# --- 2. the GPU a worker reads ---------------------------------------------------------------------------------------------------------------------------
GPU_PAGE = b"""<!doctype html><title>gpu</title>
<script>
function ask(worker, message) {
  return new Promise((resolve, reject) => {
    const hear = event => {
      if (event.data.reply !== message.cmd) return;
      worker.removeEventListener('message', hear);
      resolve(event.data);
    };
    worker.addEventListener('message', hear);
    worker.addEventListener('error', event => reject(new Error('worker error: ' + event.message)));
    worker.postMessage(message);
  });
}
window.looping = new Worker('/gpu-worker.js');
window.born = async function () {
  const worker = new Worker('/gpu-worker.js');
  try { return await ask(worker, {cmd: 'once'}); } finally { worker.terminate(); }
};
</script>"""

GPU_WORKER = """
const LIMITS = %s;
function open() {
  const gl = new OffscreenCanvas(32, 32).getContext('webgl');
  if (!gl) throw new Error('no webgl context');
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  if (!ext) throw new Error('no WEBGL_debug_renderer_info');
  return {gl, ext};
}
// one read: the renderer, the vendor, the limits, and the renderer once more (a read that a change cut says so by its two renderers)
function read(c) {
  const out = [String(c.gl.getParameter(c.ext.UNMASKED_RENDERER_WEBGL)), String(c.gl.getParameter(c.ext.UNMASKED_VENDOR_WEBGL))];
  for (const limit of LIMITS) out.push(c.gl.getParameter(limit));
  out.push(String(c.gl.getParameter(c.ext.UNMASKED_RENDERER_WEBGL)));
  return out;
}
let running = false, total = 0, failure = null;
const seen = new Map();
async function loop() {
  let c;
  try { c = open(); } catch (error) { failure = String(error); running = false; return; }
  const channel = new MessageChannel();
  const next = () => new Promise(resolve => { channel.port1.onmessage = () => resolve(); channel.port2.postMessage(0); });
  while (running) {
    const values = read(c);
    const key = JSON.stringify(values);
    const known = seen.get(key);
    if (known) { known.count++; known.last = total; } else seen.set(key, {values, count: 1, first: total, last: total});
    total++;
    await next();
  }
}
function summary(cmd) { return {reply: cmd, total, failure, seen: Array.from(seen.values())}; }
onmessage = event => {
  const cmd = event.data.cmd;
  if (cmd === 'once') {
    try { postMessage({reply: cmd, failure: null, values: read(open())}); } catch (error) { postMessage({reply: cmd, failure: String(error), values: null}); }
  } else if (cmd === 'loop') {
    running = true;
    loop();
    postMessage({reply: cmd, failure});
  } else if (cmd === 'report') {
    postMessage(summary(cmd));
  } else if (cmd === 'stop') {
    running = false;
    postMessage(summary(cmd));
  }
};
""" % json.dumps(list(LIMITS))


def _whole(values):
    return values[0] == values[-1]


def _problems(entries, old, new):
    """What is wrong with the reads of a worker that lived across the change from ``old`` to ``new`` (each a list: the renderer, the vendor, the limits,
    the renderer again). A read that was not cut is exactly one of the two; a read that was cut has each value from one of the two, the old ones first."""
    problems = []
    for entry in entries:
        values = entry["values"]
        if _whole(values):
            if values not in (old, new):
                problems.append("a whole read that is neither GPU (renderer, vendor, limits, renderer): %r, read %d times" % (values, entry["count"]))
            continue
        classes = []
        for index, value in enumerate(values):
            if old[index] == new[index]:
                continue
            if value == old[index]:
                classes.append("old")
            elif value == new[index]:
                classes.append("new")
            else:
                problems.append("a read cut by the change has a value of neither GPU at place %d: %r" % (index, values))
        if "new" in classes and "old" in classes[classes.index("new"):]:
            problems.append("a read cut by the change has an old value after a new one: %r" % (values,))
    olds = [e for e in entries if e["values"] == old]
    news = [e for e in entries if e["values"] == new]
    if not olds or not news:
        problems.append("the loop did not read both GPUs whole: old %d new %d" % (len(olds), len(news)))
    elif max(e["last"] for e in olds) > min(e["first"] for e in news):
        problems.append("the old GPU was read whole again after the new one (last old read %d, first new read %d)" % (
            max(e["last"] for e in olds), min(e["first"] for e in news)))
    return problems


def test_the_gpu_a_dedicated_worker_reads_is_never_half_of_two_across_a_change_of_the_file(firefox_binary, tmp_path):
    profile = tmp_path / "profile"
    routes = {"/": ("text/html", GPU_PAGE), "/gpu-worker.js": ("application/javascript", GPU_WORKER.encode("utf-8"))}
    with serving(routes) as base, _persona(profile, firefox_binary) as context:
        page = context.new_page()
        page.goto(base + "/", timeout=30_000)
        def pump():
            page.wait_for_timeout(50)

        started = page.evaluate("() => ask(window.looping, {cmd: 'loop'})")
        assert not started["failure"], "the worker could not make its WebGL context: %s" % started["failure"]
        report = lambda: page.evaluate("() => ask(window.looping, {cmd: 'report'})")

        assert wait_until(lambda: report()["total"] >= 20, DEADLINE_S, pump), "the worker made no reads: %r" % (report(),)
        before = report()
        assert not before["failure"] and len(before["seen"]) == 1 and _whole(before["seen"][0]["values"]), (
            "before the change the worker reads ONE GPU, whole: %r" % (before["seen"],))
        old = before["seen"][0]["values"]

        gpu = another_gpu(launched_values(profile))
        edit(profile, gpu=gpu)

        def settled():
            return any(_whole(e["values"]) and e["values"][0] != old[0] for e in report()["seen"])

        assert wait_until(settled, DEADLINE_S, pump), "the worker never read another renderer after the file named %r: %r" % (gpu.renderer, report()["seen"])
        born = page.evaluate("() => born()")
        assert not born["failure"], "a worker born after the change could not make its WebGL context: %s" % born["failure"]
        new = born["values"]
        assert _whole(new), "a worker born after the change read two renderers in one read: %r" % (new,)
        assert new[0] != old[0] and new[1] != old[1] and new[2:-1] != old[2:-1], (
            "the file names a GPU that a page can tell from the first, and the worker born after the change reads %r where the first read %r" % (new, old))
        final = page.evaluate("() => ask(window.looping, {cmd: 'stop'})")
        page.evaluate("() => window.looping.terminate()")
        assert not final["failure"], final["failure"]
        problems = _problems(final["seen"], old, new)
        assert not problems, "%s (reads: %d, distinct: %r)" % ("; ".join(problems), final["total"], [e["values"] for e in final["seen"]])
