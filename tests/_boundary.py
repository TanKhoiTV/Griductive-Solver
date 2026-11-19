"""Boundary 4 probe: what does importing a GUI module actually pull in?

The four GUI boundary tests used to import a GUI module and then assert
``"griductive.logic" not in sys.modules``. That assertion asks the wrong question. ``sys.modules``
in the pytest process holds whatever every collected test module imported, and pytest imports all
test modules before it runs any test. So the assertion really asks "has anything in this run
imported the solver?" --- and the day the first ``logic/`` test landed (PR #56, #68) all four went
red while the GUI was perfectly innocent. A guard that fails for someone else's reason teaches the
team to ignore it.

This helper asks the question Boundary 4 actually asks: **starting from a clean interpreter, does
importing this GUI module drag the encoder or the solver in?** It runs the import in a fresh
``python -c`` process, so nothing else in the session can contaminate the answer.

A subprocess rather than an AST scan because an AST scan sees only direct imports; the failure the
boundary cares about is transitive (``gui/x.py`` imports something that imports ``logic``).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: ``Source/`` is the import root, so the probe runs with it as its working directory and the
#: ``python -c`` search path (``''``) resolves ``griductive`` without touching ``sys.path``.
SOURCE = Path(__file__).resolve().parents[1] / "Source"

#: Modules that must never appear in a GUI-only interpreter (§4.1, Boundary 4).
FORBIDDEN = (
    "griductive.logic",
    "griductive.logic.dpll",
    "griductive.logic.encoder",
)


def imported_modules(*gui_modules: str) -> set[str]:
    """Import ``gui_modules`` in a clean interpreter and return the ``griductive`` modules loaded.

    Raises an ``AssertionError`` carrying the child's stderr if the import itself fails, so a
    broken GUI module is reported as broken rather than as a boundary violation.
    """
    probe = "import sys\n"
    probe += "".join(f"import {module}\n" for module in gui_modules)
    probe += (
        "names = sorted(n for n in sys.modules "
        "if n == 'griductive' or n.startswith('griductive.'))\n"
    )
    probe += "print('\\n'.join(names))\n"
    # The child gets an explicit headless video driver. It must not depend on whether some other
    # test module happened to set one first -- that is the same session-state trap this helper
    # exists to remove.
    environment = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    completed = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=SOURCE,
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )
    assert completed.returncode == 0, (
        f"importing {', '.join(gui_modules)} failed in a clean interpreter:\n{completed.stderr}"
    )
    # pygame prints its greeting to stdout on import; the filter below drops it.
    return {
        line.strip()
        for line in completed.stdout.splitlines()
        if line.strip().startswith("griductive")
    }


def assert_gui_is_solver_free(module: str, *extra: str) -> None:
    """Fail if importing the GUI modules pulls in anything in ``FORBIDDEN``."""
    loaded = imported_modules(module, *extra)
    violations = sorted(loaded.intersection(FORBIDDEN))
    assert not violations, (
        f"Boundary 4: importing {module} pulled in {', '.join(violations)}; "
        "the GUI links against the public state, not the solver"
    )
