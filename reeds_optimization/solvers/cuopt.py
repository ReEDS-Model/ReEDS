"""Run the initial continuous LP through Linopy's native cuOpt interface."""

from math import isfinite
from numbers import Real
from pathlib import Path
from sys import float_info
from typing import Mapping, Protocol

from ..outcomes import Outcome, Termination
from ..selection import SolverBackend


CUOPT = SolverBackend(
    name="cuopt",
    problem_types=frozenset({"lp"}),
    option_names=frozenset({"method", "time_limit", "iteration_limit"}),
)

_TERMINATIONS = {
    "infeasible": Termination.INFEASIBLE,
    "unbounded": Termination.UNBOUNDED,
    "iteration_limit": Termination.INTERRUPTED,
    "time_limit": Termination.INTERRUPTED,
    "terminated_by_limit": Termination.INTERRUPTED,
    "user_interrupt": Termination.INTERRUPTED,
    "resource_interrupt": Termination.INTERRUPTED,
}


class _NativeObjective(Protocol):
    @property
    def value(self) -> float | None: ...


class _NativeModel(Protocol):
    @property
    def objective(self) -> _NativeObjective: ...

    def solve(self, **options) -> tuple[str, str]: ...


def _finite(value: object) -> bool:
    return type(value) in (int, float) and abs(value) <= float_info.max and isfinite(value)


def validate_cuopt_options(options: Mapping[str, object]) -> None:
    """Validate the GPU LP methods and the two supported solve limits."""
    unknown = options.keys() - CUOPT.option_names
    if unknown:
        raise ValueError(f"Unknown cuOpt options: {', '.join(sorted(unknown))}")
    if "method" in options:
        method = options["method"]
        if type(method) is not int or method not in (1, 3):
            raise ValueError("cuOpt method must be 1 (PDLP) or 3 (barrier)")
    if "time_limit" in options:
        seconds = options["time_limit"]
        if not _finite(seconds) or seconds <= 0:
            raise ValueError("cuOpt time_limit must be a positive finite number of seconds")
    if "iteration_limit" in options:
        iterations = options["iteration_limit"]
        if type(iterations) is not int or not 0 < iterations <= 2**31 - 1:
            raise ValueError("cuOpt iteration_limit must be a positive 32-bit integer")


def solve_cuopt(
    model: _NativeModel,
    *,
    options: Mapping[str, object],
    objective_scale: float,
    objective_offset_usd: float,
    log_path: Path | None = None,
) -> Outcome:
    """Solve the scaled variable costs and return an unscaled USD objective."""
    validate_cuopt_options(options)
    if not _finite(objective_scale) or objective_scale <= 0:
        raise ValueError("Expected a positive finite objective scale")
    if not _finite(objective_offset_usd):
        raise ValueError("Expected a finite USD objective offset")

    native_options = {"method": 3, **options}
    try:
        status, condition = model.solve(
            solver_name="cuopt", io_api="direct", log_fn=log_path, **native_options
        )
    except MemoryError as error:
        return Outcome(Termination.MEMORY_ERROR, f"MemoryError: {error}")

    native_status = f"{status}/{condition}"
    if (status, condition) != ("ok", "optimal"):
        termination = _TERMINATIONS.get(condition, Termination.SOLVER_ERROR)
        return Outcome(termination, native_status)

    scaled_cost = model.objective.value
    if scaled_cost is None or not isinstance(scaled_cost, Real) or not isfinite(scaled_cost):
        return Outcome(
            Termination.SOLVER_ERROR, f"{native_status}: invalid objective"
        )
    # Linopy's cuOpt adapter sends variable coefficients without a constant term.
    objective_usd = float(scaled_cost) / objective_scale + objective_offset_usd
    if not isfinite(objective_usd):
        return Outcome(Termination.SOLVER_ERROR, f"{native_status}: invalid USD objective")
    return Outcome(Termination.OPTIMAL, native_status, objective_usd=objective_usd)
