"""Prepared cases and hand-solved expectations from analytical-fixtures.md."""

from dataclasses import dataclass, replace

from reeds_optimization.contracts import BalanceKey, CapacityKey, GenerationKey, PreparedDomains
from reeds_optimization.prepared import Demand, Generation, Investment, Objective, PreparedInput


@dataclass(frozen=True)
class GenerationFixture:
    fixture_id: str
    prepared: PreparedInput
    load_mw: tuple[tuple[BalanceKey, float], ...]
    capacity_mw: tuple[tuple[CapacityKey, float], ...]
    investment_mw: tuple[tuple[CapacityKey, float], ...]
    generation_mw: tuple[tuple[GenerationKey, float], ...]
    investment_usd: float
    dispatch_usd: float
    fixed_operating_usd: float
    unscaled_objective_usd: float
    scaled_objective: float


_YEAR = 2030
_DOLLAR_YEAR = 2004
_PERIODS = ("p1", "p2", "p3")
_BALANCES = tuple(("base", "r1", period, _YEAR) for period in _PERIODS)
_GAS_EXISTING = ("gas", "initial", "r1", _YEAR)
_GAS_NEW = ("gas", "new", "r1", _YEAR)
_WIND_EXISTING = ("wind", "initial", "r1", _YEAR)


def _generation_keys(capacity: CapacityKey) -> tuple[GenerationKey, ...]:
    technology, vintage, region, year = capacity
    return tuple(("base", technology, vintage, region, period, year) for period in _PERIODS)


_GAS_EXISTING_GEN = _generation_keys(_GAS_EXISTING)
_GAS_NEW_GEN = _generation_keys(_GAS_NEW)
_WIND_EXISTING_GEN = _generation_keys(_WIND_EXISTING)

F_GEN_01 = GenerationFixture(
    fixture_id="F-GEN-01",
    prepared=PreparedInput(
        year=_YEAR,
        dollar_year=_DOLLAR_YEAR,
        domains=PreparedDomains(
            existing_capacity=(_GAS_EXISTING,),
            new_capacity=(_GAS_NEW,),
            investment=(_GAS_NEW,),
            generation=_GAS_EXISTING_GEN + _GAS_NEW_GEN,
            balance=_BALANCES,
        ),
        demand=tuple(zip(_BALANCES, (Demand(3, 2), Demand(7, 3), Demand(0, 1)), strict=True)),
        generation=tuple(
            zip(
                _GAS_EXISTING_GEN + _GAS_NEW_GEN,
                (
                    Generation("dispatchable", 0.5, 5),
                    Generation("dispatchable", 1, 5),
                    Generation("dispatchable", 1, 5),
                    Generation("dispatchable", 1, 11),
                    Generation("dispatchable", 1, 11),
                    Generation("dispatchable", 1, 11),
                ),
                strict=True,
            )
        ),
        initial_mw=((_GAS_EXISTING, 4),),
        fixed_usd_per_mw_year=((_GAS_EXISTING, 0), (_GAS_NEW, 0)),
        investment=((_GAS_NEW, Investment(usd_per_mw=20, capacity_factor=1, upper_mw=6)),),
        objective=Objective(scale=0.5, offset_usd=13),
    ),
    load_mw=tuple(zip(_BALANCES, (3, 7, 0), strict=True)),
    capacity_mw=((_GAS_EXISTING, 4), (_GAS_NEW, 3)),
    investment_mw=((_GAS_NEW, 3),),
    generation_mw=tuple(zip(_GAS_EXISTING_GEN + _GAS_NEW_GEN, (2, 4, 0, 1, 3, 0), strict=True)),
    investment_usd=60,
    dispatch_usd=201,
    fixed_operating_usd=0,
    unscaled_objective_usd=274,
    scaled_objective=137,
)

F_GEN_01_P1 = replace(
    F_GEN_01,
    fixture_id="F-GEN-01-P1",
    prepared=replace(
        F_GEN_01.prepared,
        demand=tuple(zip(_BALANCES, (Demand(3.25, 2), Demand(7, 3), Demand(0, 1)), strict=True)),
    ),
    load_mw=tuple(zip(_BALANCES, (3.25, 7, 0), strict=True)),
    generation_mw=tuple(
        zip(_GAS_EXISTING_GEN + _GAS_NEW_GEN, (2, 4, 0, 1.25, 3, 0), strict=True)
    ),
    dispatch_usd=206.5,
    unscaled_objective_usd=279.5,
    scaled_objective=139.75,
)

F_GEN_01_P2 = replace(
    F_GEN_01,
    fixture_id="F-GEN-01-P2",
    prepared=replace(
        F_GEN_01.prepared,
        demand=tuple(zip(_BALANCES, (Demand(3, 2), Demand(7.25, 3), Demand(0, 1)), strict=True)),
    ),
    load_mw=tuple(zip(_BALANCES, (3, 7.25, 0), strict=True)),
    capacity_mw=((_GAS_EXISTING, 4), (_GAS_NEW, 3.25)),
    investment_mw=((_GAS_NEW, 3.25),),
    generation_mw=tuple(
        zip(_GAS_EXISTING_GEN + _GAS_NEW_GEN, (2, 4, 0, 1, 3.25, 0), strict=True)
    ),
    investment_usd=65,
    dispatch_usd=209.25,
    unscaled_objective_usd=287.25,
    scaled_objective=143.625,
)

F_GEN_02 = GenerationFixture(
    fixture_id="F-GEN-02",
    prepared=PreparedInput(
        year=_YEAR,
        dollar_year=_DOLLAR_YEAR,
        domains=PreparedDomains(
            existing_capacity=(_WIND_EXISTING, _GAS_EXISTING),
            new_capacity=(),
            investment=(),
            generation=_WIND_EXISTING_GEN + _GAS_EXISTING_GEN,
            balance=_BALANCES,
        ),
        demand=tuple(zip(_BALANCES, (Demand(5, 1), Demand(1, 4), Demand(3, 2)), strict=True)),
        generation=tuple(
            zip(
                _WIND_EXISTING_GEN + _GAS_EXISTING_GEN,
                (
                    Generation("curtailable", 0.5, 0),
                    Generation("curtailable", 1, 0),
                    Generation("curtailable", 0, 0),
                    Generation("dispatchable", 1, 8),
                    Generation("dispatchable", 1, 8),
                    Generation("dispatchable", 1, 8),
                ),
                strict=True,
            )
        ),
        initial_mw=((_WIND_EXISTING, 4), (_GAS_EXISTING, 5)),
        fixed_usd_per_mw_year=((_WIND_EXISTING, 3), (_GAS_EXISTING, 2)),
        investment=(),
    ),
    load_mw=tuple(zip(_BALANCES, (5, 1, 3), strict=True)),
    capacity_mw=((_WIND_EXISTING, 4), (_GAS_EXISTING, 5)),
    investment_mw=(),
    generation_mw=tuple(
        zip(_WIND_EXISTING_GEN + _GAS_EXISTING_GEN, (2, 1, 0, 3, 0, 3), strict=True)
    ),
    investment_usd=0,
    dispatch_usd=72,
    fixed_operating_usd=22,
    unscaled_objective_usd=94,
    scaled_objective=94,
)

# Schema-valid, but the 2.5 MW investment bound makes p2 infeasible.
F_GEN_03 = replace(
    F_GEN_01.prepared,
    investment=((_GAS_NEW, Investment(usd_per_mw=20, capacity_factor=1, upper_mw=2.5)),),
)
