"""The Firefox log (``MOZ_LOG``) of the few runs of the dual-stack matrix that a diagnosis reads. Diagnosis only: a run with no log file is never red, and nothing here judges.

The log of the selected runs is written ONLY when the option ``DUALSTACK_MOZLOG`` is on (``diagnostic``; the ``dualstack_mozlog`` input of the e2e workflow sets it). A normal run has no log of ``nsHostResolver``
or ``TRR``: the names it asked are in the lab's DNS and its trap (``_dualstack_names.outside_the_zone``), and a browser that writes a log at level 5 is slower than one that does not. The runs observed by the
control of Happy Eyeballs (``nsHttp`` only, cut to the lines of the control) are not diagnostic and keep their log.

Why these runs: two hypotheses of the report of run 48691380194 are open and the verdict cannot tell them apart, because it sees what the page reads and not what the browser did with the names (the first two runs below), and one fact of the retail browser is open for the same reason (the last).

* A/B, the HTTPS record behind SOCKS5 (``proxy-socks5-both-v4``): whether the browser asks for the HTTPS record at all when the proxy resolves the name (A) or asks and does not use the answer (B);
  ``nsHostResolver`` and ``TRR`` show the questions and ``nsHttp`` shows what the channel did with them.
* The race of the first visit to the HTTP/3 hint site (``direct-cli46``, ``remote-cli46`` and the retail reference they share, ``cli46/standard``): what the connection manager had when the first request was made
  (``nsHttp``), and when the answers of the resolver arrived (``nsHostResolver``).
* The retail browser of ``proxy-socks4-v6`` (``retail-clipx_socks4-v6_standard``): on Windows it does not start the ICE gathering in that cell (state ``new``, no candidate, the lab's STUN never asked), on Linux it does
  (``complete``). ``signaling:5`` (the PeerConnection and its ICE state) and ``mtransport:5`` (the transport and its gathering) of that run, on both systems, say where the gathering stops. The other four runs keep ``MOZ_LOG``.

The log reaches the browser through the environment: the core keeps ``MOZ_LOG`` and ``MOZ_LOG_FILE`` out of the variables it removes (``invisible_core.environment.MOZ_DIAGNOSTICS``, kept by
``_engine_env.without_the_hosts``, called by ``launch.build_launch_env``), and the retail session starts the browser with the environment of its process. Firefox writes one file for each of its processes
(``%PID`` in the name of ``MOZ_LOG_FILE``); each is compressed with gzip when the run ends. No ``rotate``: the lines from the start are the point.
"""
from __future__ import annotations

import gzip
import os
import shutil
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Mapping, Optional

import _dualstack_heorder as heorder

#: The modules of the log and its two options (``sync``: written as they happen, ``timestamp``: a time on each line).
MOZ_LOG = "timestamp,sync,nsHttp:5,nsHostResolver:5,TRR:5"
#: The modules of the log of the retail browser of ``proxy-socks4-v6`` (see the docstring of the module).
SOCKS4_V6_MOZ_LOG = "timestamp,sync,signaling:5,mtransport:5"
#: The runs that are logged, by the name of the run (``ours-<cell>``, ``retail-<reference>`` with ``/`` as ``_``), and the modules of each (see the docstring of the module).
RUN_MODULES: Dict[str, str] = {
    "ours-proxy-socks5-both-v4": MOZ_LOG,
    "ours-direct-cli46": MOZ_LOG,
    "ours-remote-cli46": MOZ_LOG,
    "retail-cli46_standard": MOZ_LOG,
    "retail-clipx_socks4-v6_standard": SOCKS4_V6_MOZ_LOG,
}
#: The runs that are logged: the keys of ``RUN_MODULES``, its one source.
SELECTED_RUNS: FrozenSet[str] = frozenset(RUN_MODULES)
LOG_PREFIX = "mozlog-"
LOG_SUFFIX = ".moz.log"
NO_FILE = "no file"


#: The variable that turns the diagnostic logs on, and the values that mean on.
OPTION = "DUALSTACK_MOZLOG"
_ON = ("1", "true", "yes", "on")


def diagnostic(environ: Optional[Mapping[str, str]] = None) -> bool:
    """Whether the diagnostic logs are on: ``DUALSTACK_MOZLOG`` is ``1``, ``true``, ``yes`` or ``on`` (the environment of the process when ``environ`` is None). Anything else, or nothing, is off."""
    return (os.environ if environ is None else environ).get(OPTION, "").strip().lower() in _ON


def selected(run_id: str, environ: Optional[Mapping[str, str]] = None) -> bool:
    """Whether ``run_id`` is logged for the diagnosis: it is one of ``SELECTED_RUNS`` and the option is on."""
    return run_id in SELECTED_RUNS and diagnostic(environ)


def logs_names(run_id: str) -> bool:
    """Whether the modules of ``run_id`` include the resolver's (``nsHostResolver``): its log is the one that says which names the browser resolved."""
    return "nsHostResolver" in RUN_MODULES.get(run_id, "")


def required_logs(made: Iterable[str], environ: Optional[Mapping[str, str]] = None) -> Dict[str, bool]:
    """The runs of ``made`` (the names of the runs a part made) that a diagnostic run requires a Firefox log from: for each one that ``selected`` says is logged, whether that log must also hold the lines of the resolver
    (``logs_names``). Empty when the option is off: a normal run has no such requirement."""
    return {run_id: logs_names(run_id) for run_id in sorted(made) if selected(run_id, environ)}


def file_stem(run_id: str) -> str:
    """The name of the files of a run: the side and the cell or reference are in ``run_id``; the process id (``%PID``) is put in by the browser."""
    return LOG_PREFIX + run_id + "."


def environment(run_id: str, folder: Path, observed: bool = False, environ: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """The variables that give a run its log: its own modules (``RUN_MODULES``) for a run that is selected (with the option on, see ``selected``), those of the control (``heorder.MOZ_LOG``) for an observed run that is not (``observed``: the browser
    resolves the names itself, see ``_dualstack_matrix.observed_by_the_control``), nothing for any other."""
    chosen = selected(run_id, environ)
    if not chosen and not observed:
        return {}
    modules = RUN_MODULES[run_id] if chosen else heorder.MOZ_LOG
    return {"MOZ_LOG": modules, "MOZ_LOG_FILE": str(Path(folder) / (file_stem(run_id) + "%PID" + LOG_SUFFIX))}


def compress(run_id: str, folder: Path, only: str = "") -> List[Path]:
    """Each file the browser wrote for ``run_id`` in ``folder`` compressed to ``<file>.gz`` (the original removed); the compressed files, sorted. An empty list is a run with no file. With ``only``, the
    compressed file keeps the lines that hold that text and no other (the log of an observed run is cut to the lines of Happy Eyeballs: the control reads those, and the artifact stays small)."""
    out: List[Path] = []
    for path in sorted(Path(folder).glob(file_stem(run_id) + "*")):
        if path.suffix == ".gz" or not path.is_file():
            continue
        target = path.with_name(path.name + ".gz")
        with open(path, "rb") as source, gzip.open(target, "wb") as sink:
            if only:
                needle = only.encode("utf-8")
                sink.writelines(line for line in source if needle in line)
            else:
                shutil.copyfileobj(source, sink)
        path.unlink()
        out.append(target)
    return out
