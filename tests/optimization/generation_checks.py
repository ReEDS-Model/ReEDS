"""Independent first-slice acceptance predicates for the CPU fixture proposal."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from sys import float_info

from generation_fixture_data import GenerationFixture


def _finite(value: object) -> bool:
    return type(value) in (float, int) and abs(value) <= float_info.max and isfinite(value)


@dataclass(frozen=True)
class GenerationThresholds:
    profile_id: str
    primal_mw: tuple[float, float]
    energy_mwh: tuple[float, float]
    objective_usd: tuple[float, float]
    normalized_residual: tuple[float, float]

    def __post_init__(self) -> None:
        for limit in (self.primal_mw, self.energy_mwh, self.objective_usd, self.normalized_residual):
            if (
                not isinstance(limit, tuple)
                or len(limit) != 2
                or any(not _finite(value) or value < 0 for value in limit)
            ):
                raise ValueError("Expected finite nonnegative absolute and relative tolerances")


CPU_THRESHOLDS = GenerationThresholds(
    "cpu64_1e-7_v0.1", (1e-6, 1e-7), (1e-5, 1e-7), (1e-4, 1e-7), (1e-6, 0.0)
)
# Proposed cuOpt 26.10 method 3 (barrier) profile. The documented default
# relative solver tolerance is 1e-8. The acceptance budgets are independent
# limits on the returned data and use the documented 1e-4 default PDLP
# relative tolerance as a conservative numerical reference, not a method
# choice or an effective tolerance for this run. The 0.002 normalized row cap
# is stricter than allowing a material deviation from a 0.25 MW perturbation.
# About 0.004 MW per quantity allows for primal error propagation through
# active rows. Up to four represented hours and the fixture cost coefficients
# give the MWh and USD budgets below. These thresholds cover primal/objective
# checks for these fixtures only. No GPU dual/price acceptance is implied.
# https://docs.nvidia.com/cuopt/user-guide/latest/convex-settings.html
GPU_THRESHOLDS = GenerationThresholds(
    "cuopt_26.10_barrier_v0.1", (0.004, 1e-4), (0.02, 1e-4), (0.6, 1e-4), (0.002, 0.0)
)


def _compare(errors, label, actual, expected, tolerance) -> None:
    atol, rtol = tolerance
    if not _finite(actual) or not _finite(expected):
        errors.append(f"{label}: nonfinite comparison {actual!r} vs {expected!r}")
    elif abs(actual - expected) > atol + rtol * max(abs(actual), abs(expected)):
        errors.append(f"{label}: observed {actual!r}, expected {expected!r}")


def _check_primal(errors, label, actual, expected_rows, tolerance) -> bool:
    expected = dict(expected_rows)
    missing = expected.keys() - actual.keys()
    extra = actual.keys() - expected.keys()
    for key in sorted(missing, key=repr):
        errors.append(f"{label} {key!r}: missing key")
    for key in sorted(extra, key=repr):
        errors.append(f"{label} {key!r}: extra key")
    all_finite = True
    for key, value in actual.items():
        if not _finite(value):
            errors.append(f"{label} {key!r}: expected finite numeric value")
            all_finite = False
    for key, value in expected.items():
        if key in actual and _finite(actual[key]):
            _compare(errors, f"{label} oracle {key!r}", actual[key], value, tolerance)
    return not (missing or extra) and all_finite


def check_generation(
    fixture: GenerationFixture,
    *,
    load_mw: Mapping,
    capacity_mw: Mapping,
    investment_mw: Mapping,
    generation_mw: Mapping,
    scaled_objective: float,
    unscaled_objective_usd: float,
    thresholds: GenerationThresholds = CPU_THRESHOLDS,
) -> tuple[str, ...]:
    """Check an optimal result against fixture v0.1; return failed predicates."""
    errors = []
    primal_checks = (
        _check_primal(errors, "LOAD", load_mw, fixture.load_mw, thresholds.primal_mw),
        _check_primal(errors, "CAP", capacity_mw, fixture.capacity_mw, thresholds.primal_mw),
        _check_primal(errors, "INV", investment_mw, fixture.investment_mw, thresholds.primal_mw),
        _check_primal(errors, "GEN", generation_mw, fixture.generation_mw, thresholds.primal_mw),
    )
    _compare(
        errors, "Scaled objective oracle", scaled_objective,
        fixture.scaled_objective, thresholds.objective_usd,
    )
    _compare(
        errors, "Unscaled objective oracle", unscaled_objective_usd,
        fixture.unscaled_objective_usd, thresholds.objective_usd,
    )
    # With invalid structure or nonfinite primals, residual and cost checks have
    # no meaningful inputs. Numeric oracle mismatches can still be diagnosed.
    if not all(primal_checks):
        return tuple(errors)

    def check_residual(label, mismatch, scale):
        _compare(errors, label, mismatch / scale, 0.0, thresholds.normalized_residual)

    prepared = fixture.prepared
    expected_generation = dict(fixture.generation_mw)
    expected_load = dict(fixture.load_mw)
    demand = dict(prepared.demand)
    supply = dict.fromkeys(demand, 0.0)
    expected_supply = dict.fromkeys(demand, 0.0)
    capacity_scales = {}
    for key, initial in prepared.initial_mw:
        scale = max(1, abs(initial))
        capacity_scales[key] = scale
        check_residual(f"Existing capacity {key!r}", capacity_mw[key] - initial, scale)

    investment_cost = 0.0
    for key, coefficient in prepared.investment:
        investment = investment_mw[key]
        upper = coefficient.upper_mw
        check_residual(f"Investment lower bound {key!r}", max(-investment, 0), 1)
        if upper is not None:
            check_residual(
                f"Investment upper bound {key!r}", max(investment - upper, 0), max(1, upper)
            )
        installed = investment * coefficient.capacity_factor
        declared_max = 0 if upper is None else max(upper, upper * coefficient.capacity_factor)
        scale = max(1, declared_max)
        capacity_scales[key] = scale
        check_residual(f"Investment linkage {key!r}", capacity_mw[key] - installed, scale)
        investment_cost += coefficient.usd_per_mw * investment

    for key, value in capacity_mw.items():
        check_residual(f"Capacity lower bound {key!r}", max(-value, 0), 1)

    dispatch_cost = 0.0
    for key, coefficient in prepared.generation:
        scenario, technology, vintage, region, period, year = key
        capacity_key = (technology, vintage, region, year)
        balance_key = (scenario, region, period, year)
        generated = generation_mw[key]
        available = coefficient.available_fraction * capacity_mw[capacity_key]
        check_residual(f"Generation lower bound {key!r}", max(-generated, 0), 1)
        check_residual(
            f"Generation availability {key!r}", max(generated - available, 0),
            capacity_scales[capacity_key],
        )
        supply[balance_key] += generated
        expected_supply[balance_key] += expected_generation[key]
        dispatch_cost += coefficient.variable_usd_per_mwh * generated * demand[balance_key].hours

    for key, period in prepared.demand:
        load = load_mw[key]
        scale = max(1, abs(period.mw))
        check_residual(f"Fixed load {key!r}", load - period.mw, scale)
        check_residual(f"Load lower bound {key!r}", max(-load, 0), 1)
        check_residual(f"Supply-demand balance {key!r}", supply[key] - load, scale)
        _compare(
            errors, f"Weighted supply {key!r}", supply[key] * period.hours,
            expected_supply[key] * period.hours, thresholds.energy_mwh,
        )
        _compare(
            errors, f"Weighted load {key!r}", load * period.hours,
            expected_load[key] * period.hours, thresholds.energy_mwh,
        )

    fixed_cost = sum(rate * capacity_mw[key] for key, rate in prepared.fixed_usd_per_mw_year)
    objective = prepared.objective
    unscaled = (
        objective.capital_pv * investment_cost
        + objective.operating_pv * (fixed_cost + dispatch_cost)
        + objective.offset_usd
    )
    _compare(errors, "Investment cost", investment_cost, fixture.investment_usd, thresholds.objective_usd)
    _compare(errors, "Dispatch cost", dispatch_cost, fixture.dispatch_usd, thresholds.objective_usd)
    _compare(errors, "Fixed operating cost", fixed_cost, fixture.fixed_operating_usd, thresholds.objective_usd)
    _compare(
        errors, "Recomputed scaled objective", scaled_objective,
        objective.scale * unscaled, thresholds.objective_usd,
    )
    _compare(
        errors, "Recomputed unscaled objective", unscaled_objective_usd,
        unscaled, thresholds.objective_usd,
    )
    return tuple(errors)
