"""THE penalty function (docs/MODEL.md §2): penalties(season, schedule) ->
FairnessReport with P_i = P_i^EU + P_i^L + P_i^BR per team, max_i P_i, Σ_i P_i and the
hard-rule checks.

Every model objective must reproduce these numbers exactly; tests check this.
"""
