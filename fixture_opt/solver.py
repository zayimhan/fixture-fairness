"""The only module that calls PuLP/CBC (docs/ARCHITECTURE.md §2, rule 4).

solve(problem, time_limit, msg, threads, gap_abs) -> SolveInfo with status,
proven_optimal, objective, seconds and the CBC log text.

`gap_abs` is CBC's absolute gap (incumbent − best bound) at which it stops. For an
objective that is integer at every integer solution, gap_abs < 1 still proves optimality
(no integer value lies strictly between bound and incumbent); docs/DECISIONS.md #27.
CBC then reports "Optimal solution found", so status "optimal" means "optimal within
gap_abs"; callers pass gap_abs < 1 only for integer-valued objectives.

Handles the known CBC pitfalls:

* PuLP reports "Optimal" even when CBC stops on the time limit → the true result is
  read from the CBC log ("Result - ..." line);
* the bundled CBC 2.10.3 hung with `-threads 1` → threads are passed only when > 1;
* solver files and the log live in a temp dir managed here (no files left behind).

Step 8 completes this wrapper (best bound, gap, nodes, warm start that is really used on
Windows); the signature only gains keyword arguments.
"""

from __future__ import annotations

import os
import tempfile
import time
from dataclasses import dataclass

import pulp

STATUSES = ("optimal", "infeasible", "unbounded", "time_limit", "not_solved")


@dataclass(frozen=True)
class SolveInfo:
    """Result of one solver call. `status` is one of STATUSES (true status from the log)."""

    status: str
    objective: float | None
    seconds: float
    log: str = ""

    @property
    def proven_optimal(self) -> bool:
        return self.status == "optimal"

    @property
    def feasible(self) -> bool:
        """True if a solution is available (optimal, or a time-limit stop with incumbent)."""
        return self.objective is not None

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "proven_optimal": self.proven_optimal,
            "objective": self.objective,
            "seconds": round(self.seconds, 3),
        }


def solve(
    problem: pulp.LpProblem,
    time_limit: float | None = None,
    msg: bool = False,
    threads: int | None = None,
    gap_abs: float | None = None,
) -> SolveInfo:
    """Solve `problem` with the bundled CBC and return its true status."""
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="fixture_opt_cbc_") as tmp:
        log_path = os.path.join(tmp, "cbc.log")
        options = {"msg": msg, "logPath": log_path}
        if time_limit is not None:
            options["timeLimit"] = time_limit
        if gap_abs is not None:
            options["gapAbs"] = gap_abs
        if threads is not None and threads > 1:  # `-threads 1` hangs CBC 2.10.3
            options["threads"] = threads
        solver = pulp.PULP_CBC_CMD(**options)
        solver.tmpDir = tmp
        pulp_status = problem.solve(solver)
        log = _read(log_path)
    seconds = time.perf_counter() - start

    status = _status_from_log(log) or _status_from_pulp(pulp_status)
    objective = None
    if status == "optimal" or (status == "time_limit" and _has_values(problem)):
        objective = pulp.value(problem.objective)
        objective = 0.0 if objective is None else float(objective)
    return SolveInfo(status=status, objective=objective, seconds=seconds, log=log)


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _status_from_log(log: str) -> str | None:
    """True status from the CBC log ("Result - ..." line), None if not found."""
    for line in log.splitlines():
        if line.startswith("Result - "):
            text = line.lower()
            if "optimal solution found" in text:
                return "optimal"
            if "infeasible" in text:
                return "infeasible"
            if "unbounded" in text:
                return "unbounded"
            if "stopped on time" in text:
                return "time_limit"
            return "not_solved"
    if "problem is infeasible" in log.lower():
        return "infeasible"
    return None


def _status_from_pulp(status: int) -> str:
    return {
        pulp.LpStatusOptimal: "optimal",
        pulp.LpStatusInfeasible: "infeasible",
        pulp.LpStatusUnbounded: "unbounded",
    }.get(status, "not_solved")


def _has_values(problem: pulp.LpProblem) -> bool:
    return all(v.varValue is not None for v in problem.variables())
