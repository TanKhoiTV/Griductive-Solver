"""Metatest for the Boundary 4 probe: it has to be able to fail.

``tests/_boundary.py`` replaced four ``sys.modules`` assertions that went red for a reason that had
nothing to do with the GUI (see its docstring). Swapping one guard for another is only an
improvement if the new one still catches what it claims to, so this file feeds the probe a module
that *does* import the solver and asserts it is reported. The repo's own precedent is #70's
parametrized probes: a green check that cannot fail is not a check.
"""

from __future__ import annotations

import pytest
from _boundary import FORBIDDEN, assert_gui_is_solver_free, imported_modules


def test_the_probe_reports_a_solver_import_when_one_happens():
    # ``griductive.logic`` is the module the boundary forbids; importing it must be visible.
    loaded = imported_modules("griductive.logic")

    assert "griductive.logic" in loaded
    assert loaded.intersection(FORBIDDEN) == {"griductive.logic"}


def test_the_assertion_fails_when_the_solver_is_pulled_in():
    with pytest.raises(AssertionError, match="Boundary 4"):
        assert_gui_is_solver_free("griductive.logic")


@pytest.mark.parametrize("module", ["griductive.gui.app", "griductive.gui.board"])
def test_importing_a_gui_module_alone_loads_no_solver(module: str):
    # The positive direction, asserted once per module rather than only via the four call sites.
    assert imported_modules(module).intersection(FORBIDDEN) == set()
