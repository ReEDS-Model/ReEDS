"""Versioned prepared inputs for the first deterministic ReEDS LP."""

from dataclasses import dataclass
from math import isfinite
from sys import float_info

from .contracts import BalanceKey, CapacityKey, GenerationKey, PreparedDomains, _unique_keys


@dataclass(frozen=True)
class Demand:
    mw: float
    hours: float


@dataclass(frozen=True)
class Generation:
    mode: str
    available_fraction: float
    variable_usd_per_mwh: float


@dataclass(frozen=True)
class Investment:
    usd_per_mw: float
    capacity_factor: float
    upper_mw: float | None = None


@dataclass(frozen=True)
class Objective:
    capital_pv: float = 1.0
    operating_pv: float = 1.0
    scale: float = 1.0
    offset_usd: float = 0.0


def _check_rows(name, rows):
    if not isinstance(rows, tuple) or any(
        not isinstance(row, tuple) or len(row) != 2 for row in rows
    ):
        raise ValueError(f"{name} must be an immutable tuple of key-value rows")


def _values(name, rows, keys, arity, record_type=None):
    _check_rows(name, rows)
    if record_type is not None and any(type(value) is not record_type for _, value in rows):
        raise ValueError(f"{name} contains an invalid record")
    actual_keys = _unique_keys(name, tuple(key for key, _ in rows), arity)
    if actual_keys != set(keys):
        raise ValueError(f"{name} keys must match the active domain")
    return (value for _, value in rows)


def _number(name, value, minimum=None, *, strict=False):
    if type(value) not in (int, float) or abs(value) > float_info.max:
        raise ValueError(f"{name} must be finite")
    if not isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and (value < minimum or (strict and value == minimum)):
        raise ValueError(f"{name} is outside its permitted range")


@dataclass(frozen=True)
class PreparedInput:
    """Immutable coefficients and authoritative domains, with values in MW and USD."""

    year: int
    dollar_year: int
    domains: PreparedDomains
    demand: tuple[tuple[BalanceKey, Demand], ...]
    generation: tuple[tuple[GenerationKey, Generation], ...]
    initial_mw: tuple[tuple[CapacityKey, float], ...]
    fixed_usd_per_mw_year: tuple[tuple[CapacityKey, float], ...]
    investment: tuple[tuple[CapacityKey, Investment], ...]
    objective: Objective = Objective()
    schema_version: int = 1

    def validate(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("Unsupported prepared-input schema version")
        if type(self.dollar_year) is not int or self.dollar_year <= 0:
            raise ValueError("Dollar year must be a positive integer")

        if type(self.domains) is not PreparedDomains or type(self.objective) is not Objective:
            raise ValueError("Expected prepared domains and objective controls")
        _check_rows("Demand", self.demand)
        self.domains.validate(self.year, tuple(key for key, _ in self.demand))
        for demand in _values("Demand", self.demand, self.domains.balance, 4, Demand):
            _number("Demand MW", demand.mw, 0)
            _number("Represented hours", demand.hours, 0, strict=True)

        for generation in _values(
            "Generation", self.generation, self.domains.generation, 6, Generation
        ):
            if generation.mode not in ("dispatchable", "curtailable"):
                raise ValueError("Unsupported generation mode")
            _number("Available fraction", generation.available_fraction, 0)
            _number("Variable cost", generation.variable_usd_per_mwh)

        for capacity in _values(
            "Initial capacity", self.initial_mw, self.domains.existing_capacity, 4
        ):
            _number("Initial MW", capacity, 0)

        capacity_keys = self.domains.existing_capacity + self.domains.new_capacity
        for cost in _values("Fixed operating cost", self.fixed_usd_per_mw_year, capacity_keys, 4):
            _number("Fixed operating cost", cost)

        for investment in _values(
            "Investment", self.investment, self.domains.investment, 4, Investment
        ):
            _number("Investment cost", investment.usd_per_mw)
            _number("Investment capacity factor", investment.capacity_factor, 0)
            if investment.upper_mw is not None:
                _number("Investment upper MW", investment.upper_mw, 0)

        _number("Capital PV factor", self.objective.capital_pv, 0, strict=True)
        _number("Operating PV factor", self.objective.operating_pv, 0, strict=True)
        _number("Objective scale", self.objective.scale, 0, strict=True)
        _number("Objective offset", self.objective.offset_usd)
