"""The double of the class ``http-522-after-three-seconds-to-connect-by-name``: an HTTP proxy that answers a CONNECT by name with the status 522 after a wait, for one fixed name, and tunnels the others.

The class (``classes/http-522-after-three-seconds-to-connect-by-name.json`` of the catalogue): a real HTTP proxy that tunnels the page itself answers some of the CONNECTs by name with 522 after about three seconds
(the resources of the page and two hosts of Firefox's own services); retail loads the page all the same, because what failed is not the page. The double reproduces that and nothing else: the SOCKS5 greeting, the
credentials, the exit, the UDP and the headers are those of ``Proxy``. It overrides ``decide_connect`` only.

WHAT THE LAB'S NAME IS. The real names that failed were asked in the background by the browser (its settings and content-signature hosts) and by the page (its resources). The lab has the equivalent of the first: the
two production names that Remote Settings needs (``_dualstack_mozilla``: the server of the collections and the host of the chain that signs them), which the browser asks through the proxy by name, once it has started, whatever
the page is. The rule takes the HOST OF THE CHAIN (``_nimbus_record.x5u_host``, the counterpart of the content-signature host of the catalogue): it is a name that the workload of the cell really asks (the browser fetches the
record Nimbus needs, ``_dualstack_mozilla``), it is not the page, and it is on the path of the product's start. The name of the page (``dual.test``) and every other name are tunnelled at once. How this fixed name stands for the "sometimes" of the real proxy is ``ClassEntry.sometimes`` of ``_proxy_classes``, the one place.

THE ANSWER. The status is ``REPLY_STATUS`` and the wait ``REPLY_AFTER_MS`` (see the two constants). The catalogue records the status and the delay of the answer, and no status line or header; the double writes the minimal
form of the proxy (``Proxy._status``: ``HTTP/1.1 522 Connection Timed Out``, ``Content-Length``, ``Connection: close`` and a short body, then the close). Nothing of this module waits or reads a clock: the wait is the one of
``ConnectDecision.delay_ms``, carried out by the proxy in the thread of the connection and ended when the proxy closes.

THE CELLS (``cells``): the dual-name page loaded through the double, in the two orders of the family of a name that has both (``V4FIRST``, ``V6FIRST``), as the cells of the plain proxy. The outcome is judged against retail through THE SAME double.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dualstack_proxies as proxies  # noqa: E402

KLASS = "http-522-after-three-seconds-to-connect-by-name"

#: The status of the answer: classes/http-522-after-three-seconds-to-connect-by-name.json, response.refuses.reply (522, in 11 of 11 answers).
REPLY_STATUS = 522
#: The wait before the answer, in milliseconds: classes/http-522-after-three-seconds-to-connect-by-name.json, response.refuses.after_ms.median (also double.parameters.after_ms.median; min 3045, max 3057).
REPLY_AFTER_MS = 3051


@lru_cache(maxsize=1)
def failing_name() -> str:
    """The one name that is answered with ``REPLY_STATUS``: the host of the chain that signs the Remote Settings collections, from the pinned record of the lab (never typed here). Read the first time a CONNECT needs it,
    so the process of the doubles does not load the record to start."""
    import _nimbus_record as record
    name = record.x5u_host().strip().rstrip(".").lower()
    if not name:
        raise ValueError("the pinned record of the lab names no host for its chain: the double of %s has no name to answer with %d" % (KLASS, REPLY_STATUS))
    return name


class Proxy522Late(proxies.Proxy):
    """A proxy that answers 522 after ``REPLY_AFTER_MS`` to a CONNECT by the name ``failing_name()`` and serves every other CONNECT as the plain proxy does."""

    def decide_connect(self, host: str, port: int, family: Optional[int], order: int) -> proxies.ConnectDecision:
        if family is None and host.strip().rstrip(".").lower() == failing_name():
            return proxies.reply_after(REPLY_STATUS, REPLY_AFTER_MS)
        return super().decide_connect(host, port, family, order)


PROXY = Proxy522Late


def cells() -> List["Cell"]:    # noqa: F821
    """The cells of the class: the HTTP road of the class with each order of the family (the proxy of the class tunnels the page as the plain one does), the workload ``dual-only`` and the outcome judged against retail through the same double.

    The class answers 522 to a CONNECT by NAME. Ours, on a road that takes addresses, sends the address the core's DoH resolved (``_dualstack_matrix.resolver_log``: behind an HTTP proxy the CONNECT names the address), so the
    rule meets retail's CONNECTs by name and not those of ours. The cell judges the outcome of ours against retail through the same double, which is what the class asks."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    return [class_cell("http-522-late-" + policy, m.road(proxies.HTTP, policy, klass=KLASS), "dual-only") for policy in (proxies.V4FIRST, proxies.V6FIRST)]
