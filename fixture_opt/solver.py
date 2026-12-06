"""The only module that calls PuLP/CBC (docs/ARCHITECTURE.md §2, rule 4).

solve(problem, time_limit, warm_start, msg) -> SolveInfo with status, proven_optimal,
objective, best_bound, gap, seconds, nodes, log_path. Handles the known CBC pitfalls:
true status/bound/gap read from the CBC log, warm start that is really used on
Windows, no `-threads 1`. Solver logs live in a temp dir managed here.
"""
