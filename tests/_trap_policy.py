"""When the resolver trap is mandatory (the gate's Linux leg of the DoH and realness suites) a trap that cannot run is a failure.

`INVPW_REQUIRE_TRAP=1` is set by the gate on the leg where the trap can run (Linux, root). With it, an unavailable
trap, a port 53 that cannot be bound, or a leg that ran with no trap at all fails the test with the reason, where it
happened and how to correct it, instead of letting the assertions on the machine's resolver be skipped in silence.
Without it (a developer's machine, Windows, which has no trap) the old behaviour stays.
"""
from __future__ import annotations

import os

ENV = "INVPW_REQUIRE_TRAP"

#: Where the variable is set, how a red of this kind is corrected, and the rule: the three things a failure says (a message that
#: names only the reason leaves the reader to find the leg, and the rule, by himself).
WHERE = ("the Linux root leg of the DoH and realness suites (rows wrapper.e2e.doh and wrapper.e2e.realness of ci/required-suites.json, "
         "run as root; the gate sets %s=1 there)" % ENV)
HOW = ("run that leg as root on Linux, with a writable /etc/resolv.conf and port 53 free; do not set %s on a leg where no trap can exist "
       "(Windows has none), and do not remove the trap from a leg that needs it" % ENV)
RULE = "a resolver trap that must run is never skipped: a name asked of the machine's resolver would pass unseen"


def required(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(ENV) == "1"


def _say(what: str) -> str:
    return "%s=1 but %s. Where: %s. How to correct: %s. Rule: %s." % (ENV, what, WHERE, HOW, RULE)


def failure(environ, available: bool, reason: str = "", bind_error=None):
    """-> the message to fail with, or None when the test may go on (with or without a trap)."""
    if not required(environ):
        return None
    if not available:
        return _say("the resolver trap cannot run here: %s" % (reason or "no reason given"))
    if bind_error is not None:
        return _say("the resolver trap could not bind its port: %s" % (bind_error,))
    return None


def missing(ran: bool, environ=None):
    """-> the message to fail with when the gate requires the trap and the leg ran with none (``ran`` false), else None.

    The fixture and ``failure`` fail BEFORE the launch; this is the same decision taken on what the leg has in hand, so a leg whose trap went missing
    between the fixture and its assertions (a fixture that yielded None, a helper that was handed ``trap=None``) is red too."""
    if ran or not required(environ):
        return None
    return _say("this leg ran with no resolver trap, so no question to the machine's resolver was counted")
