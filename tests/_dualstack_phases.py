"""Where a dual-stack run is: one flushed line in a small file, written BEFORE each phase starts, so a run that is cut (or whose job is cancelled while it runs) says where it was.

The executor of a run (``_dualstack_cells.py run``) calls :func:`start` with its ``--out`` file and :func:`phase` before each phase (``launching``, ``browser``, ``session``, ``visit <context>/<dest>/<n>``, ``webrtc``,
``closing``, ``closed``). The file is next to the record of the run in the report folder (``<run>.out.json`` -> ``<run>.phase.txt``): the folder the workflows upload with ``if: always()``, and the parent
(``test_dualstack_matrix_e2e.execute``) derives the same path from the same ``--out``, so no key is added to the case (``parse_case`` refuses an unknown one). Each line is ``<seconds since start> <phase>``.
Standard library only: the child and the tests import it without the rest of the lab. A phase that cannot be written is never a failure of the run: it is a diagnosis.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, List, Optional

SUFFIX = ".out.json"
PHASE_SUFFIX = ".phase.txt"

_path: Optional[Path] = None
_began = 0.0
_clock: Callable[[], float] = time.monotonic


def phase_path(out: Path) -> Path:
    """The phase file of the run whose record is ``out``: ``<run>.out.json`` -> ``<run>.phase.txt`` (any other name: its own suffix replaced)."""
    out = Path(out)
    if out.name.endswith(SUFFIX):
        return out.with_name(out.name[:-len(SUFFIX)] + PHASE_SUFFIX)
    return out.with_suffix(PHASE_SUFFIX)


def start(out: Path, clock: Callable[[], float] = time.monotonic) -> Path:
    """Begins the phases of the run whose record is ``out``: an empty phase file, and the clock the seconds are counted from."""
    global _path, _began, _clock
    _path, _clock = phase_path(out), clock
    _began = clock()
    try:
        _path.parent.mkdir(parents=True, exist_ok=True)
        _path.write_text("", encoding="utf-8")
    except OSError:
        pass
    return _path


def stop() -> None:
    """No run is being followed (the default: ``phase`` writes nothing)."""
    global _path
    _path = None


def phase(name: str) -> None:
    """One line, flushed, before the phase ``name`` starts. Nothing when no run was started."""
    if _path is None:
        return
    try:
        with open(_path, "a", encoding="utf-8") as handle:
            handle.write("%.1f %s\n" % (_clock() - _began, name))
            handle.flush()
    except OSError:
        pass


def lines(path: Path) -> List[str]:
    """The lines of a phase file (no file: none)."""
    try:
        return [line for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    except OSError:
        return []


def last(path: Path) -> Optional[str]:
    """The last phase written, as ``<seconds> <phase>``; None when the run wrote none."""
    seen = lines(path)
    return seen[-1] if seen else None
