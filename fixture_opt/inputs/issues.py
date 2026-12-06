"""`Issue(path, severity, message, hint)` collected by validation, and `InputError`
carrying a list of issues. Invalid input is reported as issues, never as a stack
trace (docs/ARCHITECTURE.md §2, rule 6).

`path` points at the offending field in the season file, e.g. ``teams[3].name`` or
``europe[12].date`` (empty for problems with the file as a whole), so a UI can show the
message next to the input.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Issue:
    path: str
    severity: Severity
    message: str
    hint: str = ""

    def __str__(self) -> str:
        where = f"{self.path}: " if self.path else ""
        hint = f" (hint: {self.hint})" if self.hint else ""
        return f"{self.severity.upper()} {where}{self.message}{hint}"


def errors(issues: Sequence[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "error"]


def warnings(issues: Sequence[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "warning"]


class InputError(ValueError):
    """Raised by `load_season` / `season_from_dict` when the input has errors."""

    def __init__(self, issues: Sequence[Issue]):
        self.issues = list(issues)
        lines = "\n".join(f"  {i}" for i in self.issues)
        super().__init__(f"invalid season input ({len(errors(self.issues))} errors):\n{lines}")
