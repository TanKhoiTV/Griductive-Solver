"""Structural checks for the layer boundaries in docs/role-split-and-boundaries.md."""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Source"
PACKAGE = SOURCE / "griductive"
ENTRY_POINT = SOURCE / "main.py"
CONTRACT = PACKAGE / "core" / "contracts.py"

FROZEN_CLASSES = {
    "CellInfo", "Clue", "RevealedCard", "PublicState", "VerdictResult", "VarMap",
    "EncodedKB", "SatStats", "SATResult", "SatQuery", "KbCounts", "DeductionStep",
    "RunCounts", "RunResult",
}
FROZEN_ALIASES = {"Cell", "Status", "Verdict", "SATStatus", "RunStatus", "ClueKind"}
FROZEN_NAMES = FROZEN_CLASSES | FROZEN_ALIASES

LAYERS = ("core", "logic", "bench", "gui")
DPLL = PACKAGE / "logic" / "dpll.py"
PATH_MUTATORS = {
    "append", "clear", "extend", "insert", "pop", "remove", "reverse", "sort",
}
HIDDEN_MEMBERS = {
    "puzzle", "cards", "solution", "hidden_solution", "hidden_status", "hidden_statuses",
    "hidden_clue", "hidden_clues", "unrevealed_clue", "unrevealed_clues",
}


@pytest.fixture(scope="module")
def modules():
    assert ENTRY_POINT.is_file(), "Submission §5: missing Source/main.py"
    for layer in LAYERS:
        assert (PACKAGE / layer).is_dir(), f"Layering: missing griductive/{layer}"
    paths = set(ROOT.glob("*.py"))
    for folder in (SOURCE, ROOT / "tests", ROOT / "tools"):
        paths.update(folder.rglob("*.py"))
    return {
        path: ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for path in sorted(paths)
    }


def imports(path, tree):
    """Yield canonical imported names and their local bindings, including relative imports."""
    import_root = SOURCE if path.is_relative_to(SOURCE) else ROOT
    package = ".".join(path.relative_to(import_root).parent.parts)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                local = alias.asname or root
                bound = alias.name if alias.asname else root
                yield node, alias.name, local, bound
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                module = resolve_name("." * node.level + module, package)
            for alias in node.names:
                name = f"{module}.{alias.name}"
                yield node, name, alias.asname or alias.name, name


def layer_of(module):
    parts = module.split(".")
    if len(parts) > 1 and parts[0] == "griductive" and parts[1] in LAYERS:
        return parts[1]
    return None


def location(path, node):
    return f"{path.relative_to(ROOT)}:{node.lineno}"


def contract_module(modules):
    assert CONTRACT in modules, "Boundary 1: missing core/contracts.py; land issue #1 first"
    return modules[CONTRACT]


def declared_types(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name in FROZEN_NAMES:
            yield node.name, node
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = (node.target,)
        elif isinstance(node, getattr(ast, "TypeAlias", ())):
            targets = (node.name,)
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id in FROZEN_NAMES:
                yield target.id, node


def test_shared_types_defined_once_in_contract(modules):
    contract = contract_module(modules)
    declarations = list(declared_types(contract))
    assert sorted(name for name, _ in declarations) == sorted(FROZEN_NAMES), (
        "Issue #1: every shared type must be defined exactly once in core/contracts.py"
    )
    duplicates = [
        f"{location(path, node)} redefines {name}"
        for path, tree in modules.items()
        if path != CONTRACT
        for name, node in declared_types(tree)
    ]
    assert not duplicates, "\n".join(duplicates)


def test_imports_follow_layer_order(modules):
    violations = []
    for path, tree in modules.items():
        if not path.is_relative_to(SOURCE):
            continue
        owner = layer_of(".".join(path.relative_to(SOURCE).parts))
        if owner is None:
            continue
        for node, module, _, _ in imports(path, tree):
            dependency = layer_of(module)
            if dependency is not None and LAYERS.index(dependency) > LAYERS.index(owner):
                violations.append(f"{location(path, node)}: {owner} imports {module}")
    assert not violations, "Layering: imports must point inward\n" + "\n".join(violations)


def attribute_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{attribute_name(node.value)}.{node.attr}"
    return ""


def test_only_entry_point_can_modify_sys_path(modules):
    violations = []
    for path, tree in modules.items():
        if path == ENTRY_POINT:
            continue
        path_names = {"sys.path"}
        for _, _, local, bound in imports(path, tree):
            if bound == "sys":
                path_names.add(f"{local}.path")
            elif bound == "sys.path":
                path_names.add(local)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if (
                    node.func.attr in PATH_MUTATORS
                    and attribute_name(node.func.value) in path_names
                ):
                    violations.append(location(path, node))
            elif isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(
                node.ctx, (ast.Store, ast.Del)
            ):
                target = node.value if isinstance(node, ast.Subscript) else node
                if attribute_name(target) in path_names:
                    violations.append(location(path, node))
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                if node.target.id in path_names:
                    violations.append(location(path, node))
    assert not violations, "Only Source/main.py may change sys.path\n" + "\n".join(violations)


def test_clock_and_allocator_imports_stay_with_their_owners(modules):
    violations = []
    for path, tree in modules.items():
        if path.is_relative_to(PACKAGE / "bench"):
            continue
        for node, module, _, _ in imports(path, tree):
            library = module.split(".")[0]
            if library == "tracemalloc" or (library == "time" and path != DPLL):
                violations.append(f"{location(path, node)}: {module}")
    assert not violations, "Clock/allocator ownership\n" + "\n".join(violations)


def test_public_state_hides_unrevealed_card_fields(modules):
    contract = contract_module(modules)
    public_fields = {
        "PublicState": {"n", "cells", "revealed", "proved", "unsolved"},
        "CellInfo": {"id", "name", "profession"},
    }
    records = {node.name: node for node in contract.body if isinstance(node, ast.ClassDef)}
    for name, expected in public_fields.items():
        assert name in records, f"Boundary 1: missing {name} in core/contracts.py"
        fields = {
            node.target.id
            for node in records[name].body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        assert fields == expected, (
            f"Boundary 1: {name} fields changed: {sorted(fields ^ expected)}"
        )


def test_logic_does_not_read_private_puzzle_members(modules):
    violations = []
    for path, tree in modules.items():
        if not path.is_relative_to(PACKAGE / "logic"):
            continue
        for node in ast.walk(tree):
            member = None
            if isinstance(node, ast.Attribute):
                member = node.attr
            elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
                member = node.slice.value
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"getattr", "hasattr"}
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
            ):
                member = node.args[1].value
            if isinstance(member, str) and member.lstrip("_") in HIDDEN_MEMBERS:
                violations.append(f"{location(path, node)}: {member}")
    assert not violations, "Boundary 1: private puzzle member access\n" + "\n".join(violations)


@pytest.mark.parametrize(
    ("check", "relative_path", "source", "message"),
    [
        (
            test_shared_types_defined_once_in_contract,
            "Source/griductive/logic/probe.py",
            "class SATResult: pass",
            "redefines SATResult",
        ),
        (
            test_shared_types_defined_once_in_contract,
            "Source/griductive/core/probe.py",
            "Status = str",
            "redefines Status",
        ),
        (
            test_imports_follow_layer_order,
            "Source/griductive/core/probe.py",
            "from ..logic import agent",
            "core imports griductive.logic.agent",
        ),
        (
            test_imports_follow_layer_order,
            "Source/griductive/logic/probe.py",
            "import griductive.gui.app as view",
            "logic imports griductive.gui.app",
        ),
        (
            test_only_entry_point_can_modify_sys_path,
            "tests/probe.py",
            "import sys as system\nsystem.path.insert(0, 'Source')",
            "Only Source/main.py",
        ),
        (
            test_only_entry_point_can_modify_sys_path,
            "conftest.py",
            "from sys import path as search_path\nsearch_path[:] = []",
            "Only Source/main.py",
        ),
        (
            test_only_entry_point_can_modify_sys_path,
            "tools/probe.py",
            "from sys import path as search_path\nsearch_path += ['Source']",
            "Only Source/main.py",
        ),
        (
            test_clock_and_allocator_imports_stay_with_their_owners,
            "Source/griductive/logic/agent.py",
            "from time import perf_counter as clock",
            "Clock/allocator ownership",
        ),
        (
            test_clock_and_allocator_imports_stay_with_their_owners,
            "Source/griductive/logic/dpll.py",
            "import tracemalloc as memory",
            "Clock/allocator ownership",
        ),
        (
            test_logic_does_not_read_private_puzzle_members,
            "Source/griductive/logic/agent.py",
            "value = engine._puzzle",
            "private puzzle member access",
        ),
        (
            test_logic_does_not_read_private_puzzle_members,
            "Source/griductive/logic/agent.py",
            "value = getattr(engine, 'hidden_clues')",
            "private puzzle member access",
        ),
        (
            test_logic_does_not_read_private_puzzle_members,
            "Source/griductive/logic/agent.py",
            "value = puzzle['hidden_statuses']",
            "private puzzle member access",
        ),
    ],
)
def test_contract_rules_reject_violations(modules, check, relative_path, source, message):
    candidate = {**modules, ROOT / relative_path: ast.parse(source)}
    with pytest.raises(AssertionError, match=message):
        check(candidate)


def test_missing_contract_reports_the_dependency(modules):
    candidate = {path: tree for path, tree in modules.items() if path != CONTRACT}
    with pytest.raises(AssertionError, match="missing core/contracts.py"):
        test_public_state_hides_unrevealed_card_fields(candidate)


def test_hidden_fields_in_public_identity_are_rejected(modules):
    tree = ast.parse(CONTRACT.read_text(encoding="utf-8"))
    cell_info = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    cell_info.body.extend(ast.parse("hidden_status: str").body)
    with pytest.raises(AssertionError, match="CellInfo fields changed"):
        test_public_state_hides_unrevealed_card_fields({**modules, CONTRACT: tree})


def test_allowed_paths_and_public_status_access(modules):
    candidate = {
        **modules,
        DPLL: ast.parse("import time"),
        PACKAGE / "bench" / "probe.py": ast.parse("import time\nimport tracemalloc"),
        PACKAGE / "logic" / "probe.py": ast.parse("value = card.status\nclue = card.clue"),
        ENTRY_POINT: ast.parse("import sys\nsys.path.append('Source')"),
        ROOT / "tests" / "probe.py": ast.parse("from sys import path\npath = []"),
    }
    test_clock_and_allocator_imports_stay_with_their_owners(candidate)
    test_only_entry_point_can_modify_sys_path(candidate)
    test_logic_does_not_read_private_puzzle_members(candidate)
