r"""The only module that calls PuLP/CBC (docs/ARCHITECTURE.md §2, rule 4).

solve(problem, time_limit, msg, threads, gap_abs, warm_start) -> SolveInfo with status,
proven_optimal, objective (incumbent), best bound, gap, nodes, warm-start facts, seconds
and the CBC log text.

`gap_abs` is CBC's absolute gap (incumbent − best bound) at which it stops. For an
objective that is integer at every integer solution, gap_abs < 1 still proves optimality
(no integer value lies strictly between bound and incumbent); docs/DECISIONS.md #27.
CBC then reports "Optimal solution found", so status "optimal" means "optimal within
gap_abs"; callers pass gap_abs < 1 only for integer-valued objectives.

CBC is run here, not through `problem.solve`, to handle the known pitfalls:

* PuLP reports "Optimal" even when CBC stops on the time limit → the true result is
  read from the CBC log ("Result - ..." line), with bound, gap and nodes;
* PuLP passes absolute file names; the bundled CBC 2.10.3 on Windows prefixes ".\" to the
  MIP-start file name (`opening mipstart file .\C:\...`) and silently ignores the warm
  start → CBC runs with its temp dir as working directory and relative file names
  (`subprocess(cwd=...)`, no global `os.chdir`);
* `-threads 1` hung CBC 2.10.3 → threads are passed only when > 1.

PuLP's own helpers write the MPS / MIP-start files and read the solution (values, duals,
reduced costs), so variable values and `constraint.pi` are set exactly as with
`problem.solve`. Solver files live in a temp dir managed here (no files left behind).
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass

import pulp

STATUSES = ("optimal", "infeasible", "unbounded", "time_limit", "not_solved")


@dataclass(frozen=True)
class SolveInfo:
    """Result of one solver call. `status` is one of STATUSES (true status from the log).

    `objective` is the incumbent (None without a solution), `bound` the best bound of a
    MIP (= objective when proven optimal; the LP value for an LP), `gap` = |incumbent −
    bound| / max(1, |incumbent|) (0 when proven optimal; same convention for every
    solve, CBC's own "Gap:" line is kept in the log). `warm_start_used`: CBC read the MIP
    start and accepted it as a solution of cost `warm_start_objective`;
    `first_incumbent` is the first integer solution CBC reports. `size` = (variables,
    integer variables, constraints) of the model as solved.
    """

    status: str
    objective: float | None
    seconds: float
    log: str = ""
    bound: float | None = None
    nodes: int | None = None
    warm_start_used: bool = False
    warm_start_objective: float | None = None
    first_incumbent: float | None = None
    size: tuple[int, int, int] | None = None

    @property
    def proven_optimal(self) -> bool:
        return self.status == "optimal"

    @property
    def feasible(self) -> bool:
        """True if a solution is available (optimal, or a time-limit stop with incumbent)."""
        return self.objective is not None

    @property
    def gap(self) -> float | None:
        if self.objective is None or self.bound is None:
            return None
        return abs(self.objective - self.bound) / max(1.0, abs(self.objective))

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "proven_optimal": self.proven_optimal,
            "objective": self.objective,
            "bound": self.bound,
            "gap": None if self.gap is None else round(self.gap, 6),
            "nodes": self.nodes,
            "warm_start_used": self.warm_start_used,
            "seconds": round(self.seconds, 3),
        }


_CRASH_NOTE = (
    "CBC 2.10.3 (bundled with PuLP 2.9.0) can crash with an access violation when the time "
    "limit runs out while it completes a MIP start ('Reduced search'); the moment depends on "
    "the machine's load, so the crash is intermittent. A second run with twice the limit "
    "passes that moment."
)


class CbcCrashed(pulp.PulpSolverError):
    """CBC ended without a solution file (crash or error exit)."""

    def __init__(self, code: int, log: str) -> None:
        super().__init__(f"CBC failed (exit code {code}):\n{log[-2000:]}")
        self.code = code


def solve(
    problem: pulp.LpProblem,
    time_limit: float | None = None,
    msg: bool = False,
    threads: int | None = None,
    gap_abs: float | None = None,
    warm_start: bool = False,
) -> SolveInfo:
    """Solve `problem` with the bundled CBC and return its true status.

    `warm_start=True` passes the current variable values (`setInitialValue`) as a MIP
    start. `msg=True` also prints the CBC log. If CBC crashes in a warm-started run with a
    time limit, the solve is run once more with twice the limit (`_CRASH_NOTE`); the log
    then starts with a line saying so, and `seconds` includes both runs.
    """
    start = time.perf_counter()
    limits = [time_limit]
    if warm_start and time_limit is not None:
        limits.append(2 * time_limit)  # see _CRASH_NOTE
    for k, limit in enumerate(limits):
        with tempfile.TemporaryDirectory(prefix="fixture_opt_cbc_") as tmp:
            try:
                pulp_status, log = _run_cbc(problem, tmp, limit, threads, gap_abs, warm_start)
                break
            except CbcCrashed as crash:
                if k == len(limits) - 1:
                    raise
                note = f"[fixture_opt] CBC crashed (exit code {crash.code}); {_CRASH_NOTE}"
    if k > 0:
        log = f"{note} Retried with a time limit of {limits[k]:g} s.\n{log}"
    seconds = time.perf_counter() - start
    if msg:
        print(log)

    status = _status_from_log(log) or _status_from_pulp(pulp_status)
    objective = None
    if status == "optimal" or (status == "time_limit" and _has_values(problem)):
        objective = pulp.value(problem.objective)
        objective = 0.0 if objective is None else float(objective)
    facts = parse_log(log)
    bound = facts.get("bound")
    if status == "optimal" and (bound is None or not problem.isMIP()):
        bound = objective
    return SolveInfo(
        status=status,
        objective=objective,
        seconds=seconds,
        log=log,
        bound=bound,
        nodes=facts.get("nodes"),
        warm_start_used=facts.get("warm_start_objective") is not None,
        warm_start_objective=facts.get("warm_start_objective"),
        first_incumbent=facts.get("first_incumbent"),
        size=model_size(problem),
    )


def model_size(problem: pulp.LpProblem) -> tuple[int, int, int]:
    """(variables, integer variables, constraints) of `problem`; binaries count as
    integer variables."""
    variables = problem.variables()
    integers = sum(1 for v in variables if v.cat == pulp.LpInteger)
    return len(variables), integers, len(problem.constraints)


def _run_cbc(
    problem: pulp.LpProblem,
    tmp: str,
    time_limit: float | None,
    threads: int | None,
    gap_abs: float | None,
    warm_start: bool,
) -> tuple[int, str]:
    """Write model (and MIP start), run CBC in `tmp` with relative names, read the result
    back into `problem` with PuLP's reader. Returns (PuLP status, log text)."""
    options: dict = {"msg": False}
    if gap_abs is not None:
        options["gapAbs"] = gap_abs
    if threads is not None and threads > 1:  # `-threads 1` hangs CBC 2.10.3
        options["threads"] = threads
    cbc = pulp.PULP_CBC_CMD(**options)

    vs, var_names, con_names, _ = problem.writeMPS(os.path.join(tmp, "model.mps"), rename=1)
    args = [cbc.path, "model.mps"]
    if problem.sense == pulp.LpMaximize:
        args.append("-max")
    if warm_start:
        cbc.writesol(os.path.join(tmp, "start.mst"), problem, vs, var_names, con_names)
        args += ["-mips", "start.mst"]
    if time_limit is not None:
        args += ["-sec", str(time_limit)]
    for option in cbc.getOptions():
        args += ("-" + option).split()
    args += ["-branch" if problem.isMIP() else "-initialSolve"]
    args += ["-printingOptions", "all", "-solution", "solution.txt"]

    log_path = os.path.join(tmp, "cbc.log")
    with open(log_path, "w") as out:
        kwargs = {}
        if os.name == "nt":  # no console window when called from a GUI
            info = subprocess.STARTUPINFO()
            info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            kwargs["startupinfo"] = info
        code = subprocess.call(
            args, cwd=tmp, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kwargs
        )
    log = _read(log_path)
    sol_path = os.path.join(tmp, "solution.txt")
    if code != 0 or not os.path.exists(sol_path):
        raise CbcCrashed(code, log)
    status, values, reduced, duals, slacks, sol_status = cbc.readsol_MPS(
        sol_path, problem, vs, var_names, con_names
    )
    problem.assignVarsVals(values)
    problem.assignVarsDj(reduced)
    problem.assignConsPi(duals)
    problem.assignConsSlack(slacks, activity=True)
    problem.assignStatus(status, sol_status)
    return status, log


# ---- log parsing --------------------------------------------------------------------------

_NUMBER = r"(-?[0-9.]+(?:e[-+]?[0-9]+)?)"


def parse_log(log: str) -> dict:
    """Best bound ("Lower bound" when minimising, "Upper bound" with -max), nodes,
    warm-start cost and first incumbent from a CBC log (missing keys when CBC did not
    print them, e.g. no bound line after a proven optimum). The incumbent lines of a
    maximisation are printed with CBC's internal (negated) sign; callers here minimise."""
    facts: dict = {}
    patterns = {
        "bound": rf"^(?:Lower|Upper) bound:\s+{_NUMBER}",
        "nodes": r"^Enumerated nodes:\s+(\d+)",
        "warm_start_objective": rf"MIPStart provided solution with cost {_NUMBER}",
        "first_incumbent": rf"Integer solution of {_NUMBER} found",
    }
    for key, pattern in patterns.items():
        m = re.search(pattern, log, flags=re.MULTILINE | re.IGNORECASE)
        if m:
            facts[key] = int(m.group(1)) if key == "nodes" else float(m.group(1))
    if "warm_start_objective" in facts:
        # the accepted MIP start is the first incumbent
        facts["first_incumbent"] = facts["warm_start_objective"]
    return facts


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
