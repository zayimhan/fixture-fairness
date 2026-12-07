"""Import-direction test (docs/ARCHITECTURE.md §1).

Every module of `fixture_opt` belongs to a layer; a module may import only from its own
or a lower layer, and the module import graph must have no cycles:

    domain, params  <-  inputs, template, classes, calendar  <-  fairness, solver
                    <-  draw/*, days/*, reference, certify, synth  <-  api  <-  cli

and the UI (`app/`, step 11) imports nothing of `fixture_opt` but `fixture_opt.api`.
"""

import ast
from pathlib import Path

import pytest

PACKAGE = "fixture_opt"
ROOT = Path(__file__).resolve().parents[1] / PACKAGE

LAYERS: dict[str, int] = {
    "domain": 0,
    "params": 0,
    "inputs": 1,
    "template": 1,
    "classes": 1,
    "calendar": 1,
    "fairness": 2,
    "solver": 2,
    "draw": 3,
    "days": 3,
    "reference": 3,
    "certify": 3,
    "synth": 3,
    "api": 4,
    "cli": 5,
}
ROOT_INIT_LAYER = 4  # fixture_opt/__init__.py may at most re-export the public API


def module_name(path: Path) -> str:
    parts = path.relative_to(ROOT.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def layer_of(module: str) -> int:
    parts = module.split(".")
    if parts == [PACKAGE]:
        return ROOT_INIT_LAYER
    return LAYERS[parts[1]]


def internal_imports(module: str, source: str, is_package: bool) -> set[str]:
    """Absolute names of fixture_opt modules imported by `source` (relative imports resolved)."""
    out: set[str] = set()
    base = module.split(".") if is_package else module.split(".")[:-1]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names if a.name.split(".")[0] == PACKAGE}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                anchor = base[: len(base) - node.level + 1]
                target = ".".join(anchor + ([node.module] if node.module else []))
            else:
                target = node.module or ""
            if target.split(".")[0] != PACKAGE:
                continue
            # "from fixture_opt.draw import lottery" imports the module `lottery`;
            # "from fixture_opt.fairness import penalties" imports the module `fairness`
            submodules = {
                f"{target}.{a.name}" for a in node.names if is_module(f"{target}.{a.name}")
            }
            out |= submodules or {target}
    return out


def is_module(name: str) -> bool:
    path = ROOT.parent / Path(*name.split("."))
    return path.with_suffix(".py").exists() or (path / "__init__.py").exists()


def import_graph() -> dict[str, set[str]]:
    graph = {}
    for path in sorted(ROOT.rglob("*.py")):
        name = module_name(path)
        source = path.read_text(encoding="utf-8")
        graph[name] = internal_imports(name, source, is_package=path.name == "__init__.py")
    return graph


def layer_violations(graph: dict[str, set[str]]) -> list[str]:
    return [
        f"{m} (layer {layer_of(m)}) imports {t} (layer {layer_of(t)})"
        for m, targets in graph.items()
        for t in sorted(targets)
        if layer_of(t) > layer_of(m)
    ]


def find_cycle(graph: dict[str, set[str]]) -> list[str] | None:
    state: dict[str, int] = {}  # 1 = on stack, 2 = done

    def visit(node: str, stack: list[str]) -> list[str] | None:
        state[node] = 1
        for nxt in sorted(graph.get(node, ())):
            if nxt == node or nxt not in graph:
                continue
            if state.get(nxt) == 1:
                return stack[stack.index(nxt) :] + [nxt] if nxt in stack else [node, nxt]
            if state.get(nxt) is None:
                found = visit(nxt, stack + [nxt])
                if found:
                    return found
        state[node] = 2
        return None

    for start in sorted(graph):
        if state.get(start) is None:
            found = visit(start, [start])
            if found:
                return found
    return None


def test_every_module_has_a_layer():
    for name in import_graph():
        layer_of(name)  # KeyError if a new top-level module was added without a layer


def test_import_direction():
    assert layer_violations(import_graph()) == []


def test_no_import_cycles():
    assert find_cycle(import_graph()) is None


# --- the checker itself ------------------------------------------------------------


def test_checker_detects_upward_import():
    src = "from fixture_opt import api\nfrom ..fairness import penalties\n"
    found = internal_imports("fixture_opt.draw.lottery", src, is_package=False)
    assert {"fixture_opt.api", "fixture_opt.fairness"} <= found
    assert layer_violations({"fixture_opt.draw.lottery": found}) == [
        "fixture_opt.draw.lottery (layer 3) imports fixture_opt.api (layer 4)"
    ]


@pytest.mark.parametrize(
    "graph, has_cycle",
    [
        ({"a": {"b"}, "b": {"c"}, "c": {"a"}}, True),
        ({"a": {"b"}, "b": {"c"}, "c": set()}, False),
    ],
)
def test_checker_detects_cycles(graph, has_cycle):
    assert (find_cycle(graph) is not None) == has_cycle


APP = ROOT.parent / "app"


def _absolute_imports(path: Path) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out |= {f"{node.module}.{a.name}" for a in node.names}
    return out


@pytest.mark.parametrize(
    "path", sorted(APP.rglob("*.py")), ids=lambda p: p.relative_to(APP).as_posix()
)
def test_app_imports_only_the_public_api(path):
    """`app/` (server) uses the library through `fixture_opt.api` only."""
    library = {m for m in _absolute_imports(path) if m.split(".")[0] == PACKAGE}
    assert library <= {f"{PACKAGE}.api"}, library


def test_app_import_check_catches_internal_imports(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("from fixture_opt.fairness import penalties\nfrom fixture_opt import api\n")
    assert _absolute_imports(bad) - {f"{PACKAGE}.api"} == {"fixture_opt.fairness.penalties"}
