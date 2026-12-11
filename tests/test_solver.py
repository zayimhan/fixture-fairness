"""Solver wrapper (docs/ARCHITECTURE.md §2 rule 4): true status, bound, gap, nodes and
warm start from the CBC log; LP duals."""

import re

import pulp
import pytest

from fixture_opt import solver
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


# ---- step 8: bound, gap, nodes, warm start ------------------------------------------------


def covering(seed: int = 3, n: int = 300, m: int = 40) -> tuple[pulp.LpProblem, list]:
    """Random 0-1 set covering: min Σ c_i x_i s.t. Σ a_ji x_i ≥ b_j (hard enough for CBC
    to stop on a 1 s time limit with a gap)."""
    import random

    r = random.Random(seed)
    x = [pulp.LpVariable(f"x{i}", cat="Binary") for i in range(n)]
    prob = pulp.LpProblem("cover", pulp.LpMinimize)
    prob += pulp.lpSum(r.randint(10, 99) * v for v in x)
    for j in range(m):
        a = [r.randint(5, 60) for _ in x]
        prob += pulp.lpSum(c * v for c, v in zip(a, x, strict=True)) >= sum(a) // 3, f"c{j}"
    return prob, x


def test_time_limit_reports_bound_and_gap():
    """Stopped on the time limit with an incumbent: not proven, bound < incumbent, the
    gap is (incumbent − bound) / incumbent and agrees with CBC's own "Gap:" line."""
    prob, _ = covering()
    info = solve(prob, time_limit=1)
    assert info.status == "time_limit" and not info.proven_optimal and info.feasible
    assert info.bound is not None and info.bound < info.objective
    assert info.gap == pytest.approx((info.objective - info.bound) / info.objective)
    cbc_gap = float(re.search(r"^Gap:\s+([0-9.]+)", info.log, re.MULTILINE).group(1))
    assert info.gap == pytest.approx(cbc_gap, abs=0.006)  # CBC prints 2 decimals
    assert info.nodes is not None and info.nodes > 0
    assert info.to_dict()["proven_optimal"] is False


def test_optimal_has_zero_gap():
    prob, _, _ = small_problem()
    info = solve(prob)
    assert (info.bound, info.gap) == (3, 0) and info.nodes == 0


def test_warm_start_is_used():
    """A feasible start (every x_i = 1 covers everything) is read by CBC from a relative
    file name, accepted, and is the first incumbent."""
    prob, x = covering()
    for v in x:
        v.setInitialValue(1)
    start_cost = pulp.value(prob.objective)
    info = solve(prob, time_limit=1, warm_start=True)
    assert (
        r"opening mipstart file .\start.mst" in info.log
        or "opening mipstart file ./start.mst" in info.log
    )
    assert "MIPStart values read for 300 variables" in info.log
    assert info.warm_start_used and info.warm_start_objective == start_cost
    assert info.first_incumbent == start_cost
    assert info.objective <= start_cost
    cold = solve(covering()[0], time_limit=1)
    assert not cold.warm_start_used


def test_lp_duals_are_read():
    """LP relaxation: duals of the constraints are set (`constraint.pi`)."""
    x = pulp.LpVariable("x", 0)
    y = pulp.LpVariable("y", 0)
    prob = pulp.LpProblem("lp", pulp.LpMinimize)
    prob += 2 * x + 3 * y
    prob += x + y >= 4, "demand"
    info = solve(prob)
    assert info.status == "optimal" and info.objective == 8
    assert prob.constraints["demand"].pi == pytest.approx(2)


def crash_first_call(monkeypatch, crashes: int = 1) -> list[list[str]]:
    """Let the first `crashes` CBC runs fail like the access violation of CBC 2.10.3
    (exit code 0xC0000005, no solution file); returns the argument lists of all runs."""
    calls: list[list[str]] = []
    real_call = solver.subprocess.call

    def call(args, **kwargs):
        calls.append(list(args))
        if len(calls) <= crashes:
            return 3221225477
        return real_call(args, **kwargs)

    monkeypatch.setattr(solver.subprocess, "call", call)
    return calls


def test_crash_in_warm_started_run_is_retried_with_twice_the_limit(monkeypatch):
    calls = crash_first_call(monkeypatch)
    prob, x = covering()
    for v in x:
        v.setInitialValue(1)
    info = solve(prob, time_limit=1, warm_start=True)
    assert len(calls) == 2 and info.feasible
    assert calls[0][calls[0].index("-sec") + 1] == "1"
    assert calls[1][calls[1].index("-sec") + 1] == "2"
    assert info.log.startswith("[fixture_opt] CBC crashed (exit code 3221225477)")


def test_second_crash_and_crash_without_warm_start_are_raised(monkeypatch):
    crash_first_call(monkeypatch, crashes=2)
    prob, x = covering()
    for v in x:
        v.setInitialValue(1)
    with pytest.raises(solver.CbcCrashed):
        solve(prob, time_limit=1, warm_start=True)
    calls = crash_first_call(monkeypatch)
    with pytest.raises(solver.CbcCrashed):
        solve(small_problem()[0], time_limit=1)
    assert len(calls) == 1
