"""Entry point for prepared, single-year ReEDS generation experiments."""

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from .contracts import BalanceKey, CapacityKey, GenerationKey
from .outcomes import Outcome, Termination
from .prepared import PreparedInput
from .selection import ModelBackend, Selection, validate_selection
from .solvers.cuopt import CUOPT, solve_cuopt, validate_cuopt_options

_LINOPY = ModelBackend("linopy", frozenset({"cuopt"}))


@dataclass(frozen=True)
class GenerationRun:
    outcome: Outcome
    native_scaled_objective: float | None = None
    load_mw: tuple[tuple[BalanceKey, float], ...] = ()
    capacity_mw: tuple[tuple[CapacityKey, float], ...] = ()
    investment_mw: tuple[tuple[CapacityKey, float], ...] = ()
    generation_mw: tuple[tuple[GenerationKey, float], ...] = ()


def run_generation(
    prepared: PreparedInput,
    selection: Selection,
    *,
    model_options: Mapping[str, object],
    solver_options: Mapping[str, object],
    log_path: Path | None = None,
) -> GenerationRun:
    """Run the scoped LP and detach its primals for independent validation."""
    validate_selection(
        selection,
        {"linopy": _LINOPY},
        {"cuopt": CUOPT},
        model_options=model_options,
        solver_options=solver_options,
        problem_type="lp",
    )
    validate_cuopt_options(solver_options)

    from .backends.linopy_generation import build_generation_model

    built = build_generation_model(prepared)
    outcome = solve_cuopt(
        built.model,
        options=solver_options,
        objective_scale=built.objective_scale,
        objective_offset_usd=built.objective_offset_usd,
        log_path=log_path,
    )
    if outcome.termination is not Termination.OPTIMAL:
        return GenerationRun(outcome)

    def extract(family):
        keys = built.variable_keys[family]
        if not keys:
            return ()
        values = built.model.variables[family].solution.values
        return tuple((key, float(value)) for key, value in zip(keys, values, strict=True))

    return GenerationRun(
        outcome,
        native_scaled_objective=float(built.model.objective.value),
        load_mw=extract("LOAD"),
        capacity_mw=extract("CAP"),
        investment_mw=extract("INV"),
        generation_mw=extract("GEN"),
    )
