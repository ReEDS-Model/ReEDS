"""Backend-neutral termination and validation records for candidate solves."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from sys import float_info


class Termination(str, Enum):
    OPTIMAL = "optimal"
    INFEASIBLE = "infeasible"
    UNBOUNDED = "unbounded"
    INTERRUPTED = "interrupted"
    SOLVER_ERROR = "solver_error"
    MEMORY_ERROR = "memory_error"


class Validation(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    FAILED = "failed"


@dataclass(frozen=True)
class Outcome:
    termination: Termination
    native_status: str
    validation: Validation = Validation.PENDING
    objective_usd: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.termination, Termination):
            raise ValueError("Expected a normalized termination")
        if not isinstance(self.validation, Validation):
            raise ValueError("Expected a normalized validation status")
        if not isinstance(self.native_status, str) or not self.native_status.strip():
            raise ValueError("Expected a native status")
        if self.termination is Termination.OPTIMAL:
            objective = self.objective_usd
            if (
                type(objective) not in (int, float)
                or abs(objective) > float_info.max
                or not isfinite(objective)
            ):
                raise ValueError("Optimal termination requires a finite objective")
        elif self.objective_usd is not None or self.validation is Validation.ACCEPTED:
            raise ValueError("A nonoptimal termination cannot carry an accepted solution")

    @property
    def accepted(self) -> bool:
        return self.validation is Validation.ACCEPTED
