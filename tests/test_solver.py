"""Basic solver wrapper (docs/ARCHITECTURE.md §2 rule 4): true status from the CBC log."""

import pulp

from fixture_opt.solver import solve


def small_problem() -> tuple[pulp.LpProblem, pulp.LpVariable, pulp.LpVariable]:
    x = pulp.LpVariable("x", cat="Binary")
    y = pulp.LpVariable("y", cat="Binary")
    prob = pulp.LpProblem("t", pulp.LpMaximize)
    prob += 2 * x + 3 * y
    prob += x + y <= 1
    return prob, x, y


def test_optimal():
    prob, x, y = small_problem()
    info = solve(prob)
    assert info.status == "optimal" and info.proven_optimal and info.feasible
    assert info.objective == 3 and (x.varValue, y.varValue) == (0, 1)
    assert "Result - Optimal solution found" in info.log or "Optimal" in info.log
    assert info.to_dict()["status"] == "optimal"


def test_infeasible():
    prob, x, y = small_problem()
    prob += x + y >= 2
    info = solve(prob)
    assert info.status == "infeasible" and not info.feasible and info.objective is None


def test_threads_one_is_not_passed():
    """CBC 2.10.3 hung with `-threads 1`; the wrapper must not pass it (this returns)."""
    prob, _, _ = small_problem()
    assert solve(prob, threads=1, time_limit=10).status == "optimal"


def test_absolute_gap_is_passed_and_still_optimal():
    """gap_abs < 1 on an integer objective: CBC stops with a proven optimum."""
    prob, _, _ = small_problem()
    info = solve(prob, gap_abs=0.99)
    assert info.status == "optimal" and info.objective == 3
    assert "allowableGap was changed from 1e-10 to 0.99" in info.log
