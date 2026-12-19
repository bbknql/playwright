"""The doubles of two classes whose exit changes: ``exit-changes-every-connection-without-session`` and ``exit-changes-inside-session``.

Both are a proxy whose answers are the plain proxy's: it accepts and tunnels. What changes is the ADDRESS a site sees of the connection the proxy opens, the exit, and only that (``exit_source``).

* ``exit-changes-every-connection-without-session`` (``classes/exit-changes-every-connection-without-session.json``): without the provider's session parameter every connection leaves from another exit (``response.kind``
  "accepts, new exit each time"; ``response.without_session.distinct_exits_per_6_requests`` 6: six exits in six requests). The double gives each connection it opens the next address of a fixed set of six, in a fixed order, and
  starts again at the first after the sixth.
* ``exit-changes-inside-session`` (``classes/exit-changes-inside-session.json``): with the session parameter the exit is one, yet the exit measured twice in one run was not always the same (``seen[].times`` of ``seen[].of``,
  ``seen[].stable``; ``response.kind`` "accepts, exit changes"). The double has one exit for a destination and another after the first connection to it (``SESSION_CHANGES_AFTER``). The core measures the exit
  twice in a run (``seen[].what``, ``seen[].stable``). What really happens in the lab: the core's launch makes all its probes at once, among them three IPv4 probes by name, and the zone of the lab maps every echo
  name to the same address (``_dualstack_services.zone_records``), so several connections go to the same destination WITHIN the measurement of the launch, and the exit already changes there (the launch's own measurement may see
  two exits). Then the wrapper's check of the exit at the first page (``launcher._ultimo_controllo_uscita``, ``_session.egress_ancora_valido``) asks the literal probes again, to the same destinations (the echo
  endpoints are never visited by retail, so the run of retail through the same double does not use the count up). The session parameter is the class itself: a road of this class is a proxy that was given it, a road of the other class is a proxy that was not (``self.config.klass``).

THE EXITS. They are addresses of the plan of the lab, in the /24 of the exit of the proxies (``_dualstack_lab.PROXY_EXITS4``): the namespace of the proxies holds them (``Router.exits4``), the server reaches them, and the lab's
GeoIP database knows the network, so the exit the core measures is a public address of the lab, as the core requires. They are IPv4 only: the catalogue measured an IPv4 exit in every run (``product.exit_measure.<entry>.<core>.<mode>.exit_with_v4``, 8 of 8), and a class road is a road
with the policy ``v4`` (the proxy does not dial IPv6, and ``exit_source`` refuses a family it has no exit for, rather than leave from the system's address: a second truth). The exits are the proxy's own, never read from the
host.

THE RULE. Fixed, never random (how it stands for the "sometimes" of ``exit-changes-inside-session`` is its ``ClassEntry.sometimes`` in ``_proxy_classes``, the one place): the n-th connection the proxy opens, or the n-th to a destination, leaves from the exit that ``n`` names. Nothing sleeps and nothing reads a clock.

THE SYSTEMS. The cells run on Linux only. The exits are addresses of the namespace of the proxies on its link to the sites; the Windows lab has one adapter, and a connection the proxy opens leaves from the adapter's own address
whatever it binds to, so there is no second exit to change to (``lab.WINDOWS_WHY_OS``, "proxies with an exit of their own, reached from a home").
"""
from __future__ import annotations

import dataclasses
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple

import _dualstack_lab as lab
import _dualstack_proxies as proxies

EVERY_CONNECTION = "exit-changes-every-connection-without-session"
INSIDE_SESSION = "exit-changes-inside-session"

#: How many exits the proxy goes round when it has no session. classes/exit-changes-every-connection-without-session.json, response.without_session.distinct_exits_per_6_requests: [6].
EXITS_IN_ROTATION = 6

#: The connections to one destination that leave from the first exit before the proxy goes to the other, inside a session. classes/exit-changes-inside-session.json, response.kind ("accepts, exit changes"),
#: seen[].what (the exit measured twice in one run differs): the first connection to a destination leaves from the first exit, every later one from the other (which connection of the run that is, the core's probes of its
#: launch or its check at the first page, is the paragraph above).
SESSION_CHANGES_AFTER = 1

#: The ingresses of the catalogue of each class (``seen[].ingress``): ``every`` has http, https and socks5, ``inside`` has http and socks5.
INGRESS_EVERY = (("http", proxies.HTTP), ("https", proxies.HTTPS), ("socks5", proxies.SOCKS5))
INGRESS_INSIDE = (("http", proxies.HTTP), ("socks5", proxies.SOCKS5))

#: The field of the record of a connection the proxy opened that says the exit it was assigned (the local address ``exit_source`` gave it), written by ``ExitRotatesProxy._with_exit``.
EXIT_FIELD = "exit"

#: The configuration of the lab that keeps these cells off Windows (``lab.WINDOWS_WHY_OS``).
WHY_NOT_WINDOWS = "proxies with an exit of their own, reached from a home"


class ExitRotatesProxy(proxies.Proxy):
    """A proxy whose exit changes: at every connection (the class without a session) or once, after the first connection to a destination (the class inside a session). The rest is the plain proxy."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if self.config.klass not in (EVERY_CONNECTION, INSIDE_SESSION):
            raise ValueError("the module of the classes whose exit changes has no class %r (it has %s and %s)" % (self.config.klass, EVERY_CONNECTION, INSIDE_SESSION))
        if len(lab.PROXY_EXITS4) < EXITS_IN_ROTATION:
            raise ValueError("the plan of the lab has %d extra exits and the class %s goes round %d" % (len(lab.PROXY_EXITS4), EVERY_CONNECTION, EXITS_IN_ROTATION))
        #: The connections this proxy opened towards the sites (every ``exit_source`` call is one try of one connection), and for each destination (the address and the port) how many it opened. Both under ``self._lock``,
        #: which the plain proxy does not hold while it calls ``exit_source``.
        self._opened = 0
        self._opened_to: Dict[Tuple[str, int], int] = {}
        #: The exit ``exit_source`` gave the connection that this thread is serving, until the record of that connection is written (``_with_exit`` takes it). The proxy serves each connection in one thread, from the dial to
        #: its record, so the record of a connection carries the exit of that connection and no other. A thread of the pool serves many connections: the value is taken (and cleared) by the first record written after it was set.
        self._assigned = threading.local()
        if self.log is not None:
            written_to = self.log
            self.log = lambda record: written_to(self._with_exit(record))

    def _with_exit(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """The record of a connection the proxy opened (a dial: its outcome ``ok`` or ``connect_failed``) with ``EXIT_FIELD``, the exit ``exit_source`` assigned to it; any other record as it is. The value of the thread is cleared by
        whatever record comes first, so a connection that does not dial never carries the exit of an earlier one."""
        assigned = getattr(self._assigned, "exit", None)
        self._assigned.exit = None
        if assigned is not None and record.get("command") not in _NOT_A_CONNECTION and record.get("outcome") in (proxies.OK, proxies.CONNECT_FAILED):
            record[EXIT_FIELD] = assigned
        return record

    def exit_source(self, family: int, address: str, port: int) -> Optional[str]:
        if family != 4:
            raise ValueError("the class %s has IPv4 exits only: a road of this class has the policy v4, and the proxy was asked to leave towards an IPv%d address" % (self.config.klass, family))
        exits = lab.PROXY_EXITS4
        with self._lock:
            self._opened += 1
            opened = self._opened
            self._opened_to[(address, port)] = self._opened_to.get((address, port), 0) + 1
            opened_to = self._opened_to[(address, port)]
        if self.config.klass == EVERY_CONNECTION:
            chosen = exits[(opened - 1) % EXITS_IN_ROTATION]
        else:
            chosen = exits[0] if opened_to <= SESSION_CHANGES_AFTER else exits[1]
        self._assigned.exit = chosen
        return chosen

    def reset_state(self) -> None:
        """The count of the connections opened and the count by destination go back to what a new instance has: the rotation starts again at the first exit, and the first connection to a destination leaves from the first
        exit again (the lab calls this at the birth of every browser run)."""
        with self._lock:
            self._opened = 0
            self._opened_to = {}


PROXY = ExitRotatesProxy

#: The cells where a leg does not send the request on which the rule fires: none. Both legs open connections through the proxy (retail asks for the page and for the services of the browser), so the rule is read in both.
LEGS_WITHOUT_THE_REQUEST: Dict[str, Dict[str, str]] = {}

#: The commands of the records that are not a connection the proxy opened towards a site (``exit_source`` is called for the others, once for each try of the dial).
_NOT_A_CONNECTION = ("UDP_ASSOCIATE", "UDP", "AUTH", "MARK")


def rule_fired(cell: "Cell", leg: str, records: Sequence[Dict[str, Any]]) -> Optional[str]:    # noqa: F821
    """None when the rule of the class of ``cell`` fired in the leg ``leg`` (``ours`` or ``retail``) of the proxy of its road, else the text of what is missing. ``records`` are the records of that proxy for the road of the cell
    (``_dualstack_proxies.Proxy._record``). The rule is read from the connections the proxy opened: a record with the outcome ``ok`` that is not a UDP one (written by ``Proxy._record_dial`` after ``open_upstream`` called
    ``exit_source``), and each of them says the exit it was assigned (``EXIT_FIELD``, written by ``ExitRotatesProxy._with_exit``). ``exit-changes-every-connection-without-session``: at least two such connections that
    name at least TWO DIFFERENT exits (two connections from one exit are not a rotation), so that the exit rotated from the first to the second. ``exit-changes-inside-session``: more than ``SESSION_CHANGES_AFTER`` to the same destination, the same ``target`` at the same ``port`` (a target the record hides, an address outside
    the lab, is no destination here), so that the exit changed after the first one."""
    if leg not in ("ours", "retail"):
        raise ValueError("a leg is ours or retail, got %r" % (leg,))
    opened = [r for r in records if r.get("outcome") == proxies.OK and r.get("command") not in _NOT_A_CONNECTION]
    klass = cell.road.klass
    if klass == EVERY_CONNECTION:
        exits = {r.get(EXIT_FIELD) for r in opened if r.get(EXIT_FIELD) is not None}
        if len(opened) >= 2 and len(exits) >= 2:
            return None
        return "the %s leg has %d connections opened by the proxy, from %d distinct exit(s) named in the field %r of their records, and the rotation of the exit needs two connections from two different exits" % (
            leg, len(opened), len(exits), EXIT_FIELD)
    if klass == INSIDE_SESSION:
        to_destination: Dict[Tuple[Any, Any], int] = {}
        for r in opened:
            if r.get("target") is not None:
                key = (r.get("target"), r.get("port"))
                to_destination[key] = to_destination.get(key, 0) + 1
        if any(count > SESSION_CHANGES_AFTER for count in to_destination.values()):
            return None
        return "the %s leg has no destination connected to more than %d time(s) (%d connections opened, %d destinations), and the exit changes after that" % (leg, SESSION_CHANGES_AFTER, len(opened), len(to_destination))
    raise ValueError("the module of the classes whose exit changes has no class %r" % (klass,))


def cells() -> List["Cell"]:      # noqa: F821
    """Five cells, each the dual name loaded behind the double of an ingress of the catalogue, judged on the outcome against retail run through the same double (``class_cell``): the three ingresses of the class
    without a session and the two of the class inside a session. They run on Linux only (``WHY_NOT_WINDOWS``). Each road is a proxy of its own (the class is part of its name), so its counts are its own."""
    import _dualstack_matrix as m
    from _proxy_classes import class_cell
    out = []
    for klass, prefix, ingresses in ((EVERY_CONNECTION, "exit-rotates", INGRESS_EVERY), (INSIDE_SESSION, "exit-changes-in-session", INGRESS_INSIDE)):
        for name, kind in ingresses:
            # The SOCKS5 entries of the catalogue refused UDP (``product.exit_measure.<entry>.<core>.<mode>.udp``: refused), as the proxy that takes names only does.
            r = m.road(kind, proxies.V4, proxies.UDP_NONE if kind == proxies.SOCKS5 else None, klass=klass)
            out.append(dataclasses.replace(class_cell("%s-%s" % (prefix, name), r, "dual-only"), windows_key=WHY_NOT_WINDOWS))
    return out
