"""Linopy construction for the prepared deterministic generation slice."""

from dataclasses import dataclass
from math import inf
from types import MappingProxyType
from typing import Mapping

import linopy
import pandas as pd
import xarray as xr

from ..contracts import BalanceKey, CapacityKey, GenerationKey
from ..prepared import PreparedInput

SemanticKey = CapacityKey | BalanceKey | GenerationKey


@dataclass(frozen=True)
class BuiltGeneration:
    """Native LP and semantic keys in each family's coordinate order.

    Linopy rejects objective constants. The native objective includes scaled
    coefficients, and callers add the scaled offset when normalizing results.
    """

    model: linopy.Model
    variable_keys: Mapping[str, tuple[SemanticKey, ...]]
    row_keys: Mapping[str, tuple[SemanticKey, ...]]
    objective_scale: float
    objective_offset_usd: float


def build_generation_model(prepared: PreparedInput) -> BuiltGeneration:
    """Build the sparse LP without invoking a solver."""
    prepared.validate()
    domains = prepared.domains
    cap_keys = domains.existing_capacity + domains.new_capacity
    cap_positions = {key: index for index, key in enumerate(cap_keys)}
    inv_positions = {key: index for index, key in enumerate(domains.investment)}

    demand = dict(prepared.demand)
    initial_mw = dict(prepared.initial_mw)
    fixed_cost = dict(prepared.fixed_usd_per_mw_year)
    investment = dict(prepared.investment)
    generation = dict(prepared.generation)

    generation_by_balance = {key: [] for key in domains.balance}
    generation_capacity_positions = []
    variable_cost = []
    for position, key in enumerate(domains.generation):
        scenario, technology, vintage, region, period, year = key
        balance_key = (scenario, region, period, year)
        generation_by_balance[balance_key].append(position)
        generation_capacity_positions.append(cap_positions[technology, vintage, region, year])
        variable_cost.append(demand[balance_key].hours * generation[key].variable_usd_per_mwh)

    model = linopy.Model()
    variable_keys = {
        "CAP": cap_keys,
        "INV": domains.investment,
        "GEN": domains.generation,
        "LOAD": domains.balance,
    }
    variables = {}
    for name, keys in variable_keys.items():
        if not keys:
            continue
        coordinates = pd.RangeIndex(len(keys), name=f"{name}_index")
        upper = inf
        if name == "INV":
            limits = [investment[key].upper_mw for key in keys]
            upper = xr.DataArray(
                [inf if limit is None else limit for limit in limits],
                coords=[coordinates],
            )
        variables[name] = model.add_variables(lower=0, upper=upper, coords=[coordinates], name=name)

    cap = variables.get("CAP")
    inv = variables.get("INV")
    gen = variables.get("GEN")
    load = variables["LOAD"]

    def existing_row(_, position):
        key = domains.existing_capacity[position]
        return cap.at[cap_positions[key]] == initial_mw[key]

    def new_row(_, position):
        key = domains.new_capacity[position]
        new_capacity = cap.at[cap_positions[key]]
        built_capacity = investment[key].capacity_factor * inv.at[inv_positions[key]]
        return new_capacity - built_capacity == 0

    def limit_row(_, position):
        key = domains.generation[position]
        capacity = cap.at[generation_capacity_positions[position]]
        return generation[key].available_fraction * capacity - gen.at[position] >= 0

    def load_row(_, position):
        return load.at[position] == demand[domains.balance[position]].mw

    def balance_row(_, position):
        expression = -load.at[position]
        for gen_position in generation_by_balance[domains.balance[position]]:
            expression += gen.at[gen_position]
        return expression == 0

    rows = {
        "eq_cap_init_noret": (domains.existing_capacity, existing_row),
        "eq_cap_new_noret": (domains.new_capacity, new_row),
        "eq_capacity_limit": (domains.generation, limit_row),
        "eq_loadcon": (domains.balance, load_row),
        "eq_supply_demand_balance": (domains.balance, balance_row),
    }
    for name, (keys, rule) in rows.items():
        if keys:
            coordinates = pd.RangeIndex(len(keys), name=f"{name}_index")
            model.add_constraints(rule, coords=[coordinates], name=name)

    objective = prepared.objective
    costs = {
        "CAP": [objective.operating_pv * fixed_cost[key] for key in cap_keys],
        "INV": [objective.capital_pv * investment[key].usd_per_mw for key in domains.investment],
        "GEN": [objective.operating_pv * cost for cost in variable_cost],
    }
    terms = []
    for name, coefficients in costs.items():
        if coefficients:
            variable = variables[name]
            coefficient_data = xr.DataArray(coefficients, coords=variable.coords)
            terms.append((coefficient_data * variable).sum())
    # LOAD is always present, including when no capacity or generation keys exist.
    expression = sum(terms) if terms else (0 * load).sum()
    model.add_objective(objective.scale * expression)

    return BuiltGeneration(
        model=model,
        variable_keys=MappingProxyType(variable_keys),
        row_keys=MappingProxyType({name: keys for name, (keys, _) in rows.items()}),
        objective_scale=objective.scale,
        objective_offset_usd=objective.offset_usd,
    )
