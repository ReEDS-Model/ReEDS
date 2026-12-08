"""Build-only checks for sparse Linopy generation structure."""

from math import inf

import pytest

pytest.importorskip("linopy")

from reeds_optimization.backends.linopy_generation import build_generation_model
from reeds_optimization.contracts import PreparedDomains
from reeds_optimization.prepared import Demand, Generation, Investment, Objective, PreparedInput


def test_sparse_rows_and_scaled_objective():
    existing = ("gas", "initial", "r1", 2030)
    new = ("gas", "new", "r1", 2030)
    generate = ("base", "gas", "new", "r1", "h2", 2030)
    h1 = ("base", "r1", "h1", 2030)
    h2 = ("base", "r1", "h2", 2030)
    prepared = PreparedInput(
        year=2030,
        dollar_year=2004,
        domains=PreparedDomains((existing,), (new,), (new,), (generate,), (h1, h2)),
        demand=((h2, Demand(1, 3)), (h1, Demand(0, 1))),
        generation=((generate, Generation("dispatchable", 0.75, 4)),),
        initial_mw=((existing, 4),),
        fixed_usd_per_mw_year=((new, 2), (existing, 1)),
        investment=((new, Investment(10, 0.5, 6)),),
        objective=Objective(capital_pv=2, operating_pv=3, scale=0.5, offset_usd=7),
    )
    built = build_generation_model(prepared)
    model = built.model

    assert built.variable_keys == {"CAP": (existing, new), "INV": (new,), "GEN": (generate,), "LOAD": (h1, h2)}
    assert model.variables["INV"].upper.values.tolist() == [6]
    assert model.variables["GEN"].upper.values.tolist() == [inf]
    assert model.variables["GEN"].lower.values.tolist() == [0]
    assert model.constraints["eq_loadcon"].rhs.values.tolist() == [0, 1]
    assert model.constraints["eq_cap_init_noret"].rhs.values.tolist() == [4]
    assert model.constraints["eq_cap_new_noret"].coeffs.values.tolist() == [[1, -0.5]]
    assert model.constraints["eq_capacity_limit"].coeffs.values.tolist() == [[0.75, -1]]
    assert model.constraints["eq_capacity_limit"].sign.values.tolist() == [">="]

    balance = model.constraints["eq_supply_demand_balance"]
    load_labels = model.variables["LOAD"].labels.values.tolist()
    gen_label = model.variables["GEN"].labels.values.item()
    assert built.row_keys["eq_supply_demand_balance"] == (h1, h2)
    assert balance.rhs.values.tolist() == [0, 0]
    assert balance.vars.values.tolist() == [[load_labels[0], -1], [load_labels[1], gen_label]]
    assert balance.coeffs.values[1, :].tolist() == [-1, 1]
    assert model.objective.expression.coeffs.values.tolist() == [1.5, 3, 10, 18]
    assert model.objective.expression.const.values.item() == 0
    assert built.objective_scale == 0.5
    assert built.objective_offset_usd == 7


def test_build_with_demand_and_no_generation():
    balance = ("base", "r1", "h1", 2030)
    prepared = PreparedInput(
        year=2030,
        dollar_year=2004,
        domains=PreparedDomains((), (), (), (), (balance,)),
        demand=((balance, Demand(1, 1)),),
        generation=(),
        initial_mw=(),
        fixed_usd_per_mw_year=(),
        investment=(),
    )
    model = build_generation_model(prepared).model
    assert list(model.variables) == ["LOAD"]
    assert model.constraints["eq_supply_demand_balance"].coeffs.values.tolist() == [[-1]]
