"""Select compatible model and solver plugins without importing native libraries."""

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ModelBackend:
    name: str
    solvers: frozenset[str]
    option_names: frozenset[str] = frozenset()


@dataclass(frozen=True)
class SolverBackend:
    name: str
    problem_types: frozenset[str]
    option_names: frozenset[str] = frozenset()
    supports_duals: bool = False


@dataclass(frozen=True)
class Selection:
    model: str
    solver: str


def validate_selection(
    selection: Selection,
    models: Mapping[str, ModelBackend],
    solvers: Mapping[str, SolverBackend],
    *,
    model_options: Mapping[str, object],
    solver_options: Mapping[str, object],
    problem_type: str,
    require_duals: bool = False,
) -> None:
    """Reject unsupported selections before constructing any model."""
    if selection.model not in models:
        raise ValueError(f"Unknown modeling backend: {selection.model}")
    if selection.solver not in solvers:
        raise ValueError(f"Unknown solver backend: {selection.solver}")

    model = models[selection.model]
    solver = solvers[selection.solver]
    if selection.solver not in model.solvers:
        raise ValueError(f"Modeling backend {model.name} does not support solver {solver.name}")
    if problem_type not in solver.problem_types:
        raise ValueError(f"Solver {solver.name} does not support {problem_type}")
    if require_duals and not solver.supports_duals:
        raise ValueError(f"Solver {solver.name} does not support required duals")

    for name, options, supported in (
        ("modeling", model_options, model.option_names),
        ("solver", solver_options, solver.option_names),
    ):
        unknown = options.keys() - supported
        if unknown:
            raise ValueError(f"Unknown {name} options: {', '.join(sorted(unknown))}")
