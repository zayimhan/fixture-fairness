"""Smoke tests: every module imports, the pinned solver stack is available."""

import importlib
import pkgutil

import pulp

import fixture_opt


def all_modules() -> list[str]:
    names = [fixture_opt.__name__]
    for info in pkgutil.walk_packages(fixture_opt.__path__, prefix="fixture_opt."):
        names.append(info.name)
    return sorted(names)


def test_every_module_imports():
    modules = all_modules()
    assert len(modules) >= 27
    for name in modules:
        module = importlib.import_module(name)
        assert module.__doc__, f"{name} has no docstring"


def test_pulp_version_is_pinned():
    assert pulp.__version__ == "2.9.0"


def test_cbc_is_available():
    assert "PULP_CBC_CMD" in pulp.listSolvers(onlyAvailable=True)


def test_cbc_solves_a_tiny_ilp():
    prob = pulp.LpProblem("smoke", pulp.LpMaximize)
    x = pulp.LpVariable("x", 0, 3, cat=pulp.LpInteger)
    y = pulp.LpVariable("y", 0, 3, cat=pulp.LpInteger)
    prob += x + 2 * y
    prob += x + y <= 4
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    assert pulp.LpStatus[prob.status] == "Optimal"
    assert pulp.value(prob.objective) == 7
