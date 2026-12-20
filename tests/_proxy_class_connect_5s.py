"""The double of the class ``accepts-connect-after-about-five-seconds``: an HTTP proxy that accepts SOME CONNECTs only after about five seconds and tunnels the rest at once.

The class (``classes/accepts-connect-after-about-five-seconds.json`` of the catalogue): a real HTTP proxy accepts a CONNECT, but only after about five seconds, on some probes (a name, a name on port 80, the DoH
by name and the DoH by address); the others of the same entry are accepted in under a second. Retail waits for the late accept and the page loads; the core of the product asks the proxy its own questions (the exit
it leaves from, the DoH) with a timeout of about three seconds, which is the path of a crawler. The double reproduces that wait and nothing else: the greeting, the credentials, the exit, the UDP and the headers
are those of ``Proxy``. It overrides ``decide_connect`` only, and keeps the first CONNECT of each form it names (``_waited``).

WHICH CONNECTs WAIT (the rule is FIXED and declared, never random, and how it stands for the "sometimes" of the real proxy is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place; the catalogue says that WHICH CONNECTs wait is not worked out: 5 of 12 accepted probes of the census, 2 of 13 CONNECTs of one page load). The first
CONNECT to each of these forms waits ``ACCEPT_AFTER_MS``, and every later CONNECT to the same form, and every CONNECT to any other destination, is served at once:

* the DoH of the lab by name (``DOH_HOST``) and by address (``DOH_BOOTSTRAP``), each on the port the client wrote: the forms ``doh_name`` and ``doh_literal`` of the catalogue;
* the name of the page (``dual.test``), on the port the client wrote: the forms ``name`` and ``name_80``;
* the first CONNECT to any OTHER name (the echo host the core asks first to measure its exit): the core's own question that waits, as the first of its endpoints does in the real data; the endpoints that follow are served
  at once, so the core still has an answer inside its timeout and the cell shows what the product does with one question that came late.

An address that is not the DoH is never delayed: the page is reached by name only where the proxy takes names (see THE CELLS).

THE WAIT. ``ACCEPT_AFTER_MS`` is a datum of the class. Nothing of this module waits or reads a clock: the wait is the one of ``ConnectDecision.delay_ms``, carried out by the proxy in the thread of the connection and
ended when the proxy closes.

THE CELLS (``cells``): the dual-name page loaded through the double, on two roads that differ in what the browser sends the proxy, so the same rule meets the two paths of the product. On the plain road the page is
asked by address (the browser resolves it by the DoH of the core and the CONNECT names the address), so what waits is the DoH, by name, and the first echo name of the core. On the road that takes names only the page is asked
by name too, so the name of the page waits as well. The outcome is judged against retail through THE SAME double.

A third cell, ``connect-5s-contexts`` (``CELL_CONTEXTS``), is on the plain road too, with two more contexts of the same browser (``SECOND_CONTEXT`` and ``THIRD_CONTEXT``) loading the same page on the same road: it reads what the
page of each context reads of the phase of its lookup (``_dualstack_page_lookup.verify_dns_phase``), with retail through the same double as the one reference. The double does NOT change for it: its rule is the one above, the first CONNECT
of each form waits once for the whole proxy (``_waited``) and the CONNECTs of the contexts that follow are served at once. That is the rule of the catalogue, not a guess about the contexts: the entry says that WHICH CONNECTs wait is not
worked out (5 of 12 accepted probes of the census, 2 of 13 CONNECTs of one page load) and counts the forms that waited in its ``which_probes`` (``doh_literal`` 1, ``doh_name`` 1), so a rule that makes every CONNECT of a later
context wait would be a rule the catalogue does not have.
"""
from __future__ import annotations

import dataclasses
import sys
import threading
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "accepts-connect-after-about-five-seconds"

#: The cell of the plain road with two more contexts of the same browser (see THE CELLS).
CELL_CONTEXTS = "connect-5s-contexts"

#: The wait before the accept, in milliseconds: classes/accepts-connect-after-about-five-seconds.json, response.slow_accept_ms.median (n 5, min 5296, max 5483; also double.parameters.accept_delay_ms.median): the median of the
#: field of the entry that says how long the entry takes to accept, as every module takes it. A whole number of milliseconds: the median as the entry has it, and a median that ends in .5 is rounded UP (the same rule in every module).
ACCEPT_AFTER_MS = 5391

#: The form of a CONNECT that is not one of the named ones but is a name: the first of these waits, once for the whole proxy.
OTHER_NAME = "other-name"


@lru_cache(maxsize=1)
def _doh_forms() -> Tuple[str, str]:
    """``(the name of the DoH of the lab, its address of bootstrap)``, from ``_doh_servers`` (never typed here). Read the first time a CONNECT needs them, so the process of the doubles does not load the DoH to start."""
    import _doh_servers as doh
    return doh.DOH_HOST.strip().rstrip(".").lower(), doh.DOH_BOOTSTRAP.strip().lower()


def form_of(host: str, port: int, family: Optional[int]) -> Optional[Tuple[str, ...]]:
    """The form of a CONNECT whose first one waits: ``(form, port)`` for the DoH by name, the DoH by address and the name of the page, ``(OTHER_NAME,)`` for any other name, None for an address that is not the DoH."""
    text = host.strip().strip("[]").rstrip(".").lower()
    doh_name, doh_address = _doh_forms()
    if text == doh_name:
        return ("doh-name", str(port))
    if text == doh_address:
        return ("doh-address", str(port))
    if text == proxies.lab.NAMES["dual"]:
        return ("page-name", str(port))
    if family is None:
        return (OTHER_NAME,)
    return None


_LOCK = threading.Lock()


class ConnectAfter5s(proxies.Proxy):
    """A proxy that accepts the first CONNECT of each form of ``form_of`` after ``ACCEPT_AFTER_MS`` and serves every other CONNECT as the plain proxy does."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        form = form_of(host, port, family)
        if form is None:
            return super().decide_connect(host, port, family, order)
        with _LOCK:      # the connections are served on their own threads: the first of a form is taken once
            waited = self.__dict__.setdefault("_waited", set())
            first = form not in waited
            waited.add(form)
        return proxies.serve_after(ACCEPT_AFTER_MS) if first else super().decide_connect(host, port, family, order)

    def reset_state(self) -> None:
        """The forms that have waited are forgotten: the proxy is the one a new instance is, whose first CONNECT of each form waits again (the lab calls this at the birth of every browser run)."""
        with _LOCK:
            self.__dict__.pop("_waited", None)


PROXY = ConnectAfter5s


def rule_fired(cell: "Cell", leg: str, records: List[dict]) -> Optional[str]:    # noqa: F821
    """``None`` when the rule of the class fired in this leg of the cell (``leg`` ``ours`` or ``retail``; ``records`` are the records of the double of the road of the cell in that leg, as ``Proxy._record`` wrote them):
    at least one CONNECT was accepted after the wait of the class (the record has ``delay_ms`` equal to ``ACCEPT_AFTER_MS``) or the client went away during that wait (``client_gone``: the only waits this double makes are its
    own). Otherwise the text of what is missing. Both legs of both cells are due: retail asks the name of the page and ours asks the DoH of the core and the name of the page through the same double."""
    connects = [r for r in records if r.get("command") == "CONNECT"]
    if any(r.get("delay_ms") == ACCEPT_AFTER_MS or r.get("outcome") == proxies.CLIENT_GONE for r in connects):
        return None
    return ("the %s leg of the cell %s sent %d CONNECTs to the double of %s and none waited: no record accepted after %d ms (delay_ms) and none client_gone (the client leaving during the wait)"
            % (leg, cell.id, len(connects), KLASS, ACCEPT_AFTER_MS))


def cells() -> List["Cell"]:    # noqa: F821
    """The cells of the class: the dual-name page through the HTTP road of the class with an exit that has IPv4 only (the entry of the census does, ``ingress.by_entry``), on the plain road (the page by address, the DoH and the
    first echo name waiting) and on the road that takes names only (the name of the page waits too), and the plain road again with two more contexts of the browser (``CELL_CONTEXTS``); the workload ``dual-only`` and the outcome judged against retail through the same double."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    plain = m.road(proxies.HTTP, proxies.V4, klass=KLASS)
    more = tuple(m.Context(name, plain, tuple(m.reads_of("dual-only"))) for name in (m.SECOND_CONTEXT, m.THIRD_CONTEXT))
    return [class_cell("connect-5s-doh", plain, "dual-only"),
            class_cell("connect-5s-page-name", m.road(proxies.HTTP, proxies.V4, names_only=True, klass=KLASS), "dual-only"),
            dataclasses.replace(class_cell(CELL_CONTEXTS, plain, "dual-only"), contexts=more)]
