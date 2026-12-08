from pathlib import Path
from types import SimpleNamespace

import pytest

from reeds_optimization.outcomes import Termination, Validation
from reeds_optimization.solvers.cuopt import CUOPT, solve_cuopt, validate_cuopt_options


class FakeModel:
    def __init__(self, status=("ok", "optimal"), objective=80.0, error=None):
        self.status = status
        self.objective = SimpleNamespace(value=objective)
        self.error = error
        self.calls = []

    def solve(self, **options):
        self.calls.append(options)
        if self.error is not None:
            raise self.error
        return self.status


def test_direct_solver_and_scaled_objective():
    model = FakeModel()
    options = {"time_limit": 2.5, "iteration_limit": 50}
    log_path = Path("cuopt.log")
    outcome = solve_cuopt(
        model,
        options=options,
        objective_scale=4.0,
        objective_offset_usd=5.0,
        log_path=log_path,
    )

    assert CUOPT.name == "cuopt"
    assert CUOPT.problem_types == {"lp"}
    assert model.calls == [
        {
            "solver_name": "cuopt",
            "io_api": "direct",
            "log_fn": log_path,
            "method": 3,
            "time_limit": 2.5,
            "iteration_limit": 50,
        }
    ]
    assert options == {"time_limit": 2.5, "iteration_limit": 50}
    assert outcome.termination is Termination.OPTIMAL
    assert outcome.native_status == "ok/optimal"
    assert outcome.objective_usd == 25.0
    assert outcome.validation is Validation.PENDING


def test_explicit_pdlp_method():
    model = FakeModel()
    solve_cuopt(model, options={"method": 1}, objective_scale=1.0, objective_offset_usd=0.0)
    assert model.calls[0]["method"] == 1


@pytest.mark.parametrize(
    "options,match",
    [
        ({"solver_name": "highs"}, "Unknown cuOpt options"),
        ({"method": 0}, "method"),
        ({"method": True}, "method"),
        ({"method": 3.0}, "method"),
        ({"time_limit": float("nan")}, "time_limit"),
        ({"time_limit": float("inf")}, "time_limit"),
        ({"time_limit": -1}, "time_limit"),
        ({"iteration_limit": True}, "iteration_limit"),
        ({"iteration_limit": 5.5}, "iteration_limit"),
        ({"iteration_limit": 2**31}, "iteration_limit"),
    ],
)
def test_rejects_unsupported_options_before_native_calls(options, match):
    model = FakeModel()
    with pytest.raises(ValueError, match=match):
        validate_cuopt_options(options)
    with pytest.raises(ValueError, match=match):
        solve_cuopt(model, options=options, objective_scale=1.0, objective_offset_usd=0.0)
    assert model.calls == []


@pytest.mark.parametrize(
    "status,condition,expected",
    [
        ("warning", "infeasible", Termination.INFEASIBLE),
        ("warning", "unbounded", Termination.UNBOUNDED),
        ("warning", "infeasible_or_unbounded", Termination.SOLVER_ERROR),
        ("ok", "time_limit", Termination.INTERRUPTED),
        ("ok", "iteration_limit", Termination.INTERRUPTED),
        ("aborted", "user_interrupt", Termination.INTERRUPTED),
        ("ok", "suboptimal", Termination.SOLVER_ERROR),
        ("error", "internal_solver_error", Termination.SOLVER_ERROR),
        ("error", "optimal", Termination.SOLVER_ERROR),
    ],
)
def test_nonoptimal_outcomes_do_not_carry_objectives(status, condition, expected):
    model = FakeModel(status=(status, condition))
    outcome = solve_cuopt(model, options={}, objective_scale=1.0, objective_offset_usd=0.0)
    assert outcome.termination is expected
    assert outcome.native_status == f"{status}/{condition}"
    assert outcome.objective_usd is None


@pytest.mark.parametrize("value", [None, float("nan"), float("inf")])
def test_missing_or_nonfinite_native_objective_is_solver_error(value):
    outcome = solve_cuopt(
        FakeModel(objective=value), options={}, objective_scale=1.0, objective_offset_usd=0.0
    )
    assert outcome.termination is Termination.SOLVER_ERROR
    assert outcome.objective_usd is None


def test_memory_error_is_reported_without_retry():
    model = FakeModel(error=MemoryError("allocation failed"))
    outcome = solve_cuopt(model, options={}, objective_scale=1.0, objective_offset_usd=0.0)
    assert outcome.termination is Termination.MEMORY_ERROR
    assert "allocation failed" in outcome.native_status
    assert len(model.calls) == 1


def test_solver_import_failure_is_reported_without_fallback():
    model = FakeModel(error=ImportError("cuOpt unavailable"))
    with pytest.raises(ImportError, match="cuOpt unavailable"):
        solve_cuopt(model, options={}, objective_scale=1.0, objective_offset_usd=0.0)
    assert len(model.calls) == 1


@pytest.mark.parametrize("scale,offset", [(0.0, 0.0), (float("inf"), 0.0), (1.0, float("nan"))])
def test_invalid_objective_controls_fail_before_solving(scale, offset):
    model = FakeModel()
    with pytest.raises(ValueError, match="objective"):
        solve_cuopt(model, options={}, objective_scale=scale, objective_offset_usd=offset)
    assert model.calls == []
