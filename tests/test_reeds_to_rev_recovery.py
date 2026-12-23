"""Regression tests for raw supply curves and retained ReEDS outputs."""

import pandas as pd
import pytest

import reeds
from hourlize import reeds_to_rev as rtr


@pytest.fixture
def raw_supply_curve():
    return pd.DataFrame(
        {
            "sc_gid": [1],
            "sc_point_gid": [101],
            "latitude": [31.0],
            "longitude": [-100.0],
            "region": ["TX_W"],
            "class": [5],
            "bin": [2],
            "capacity": [20.0],
            "capacity_ac_mw": [15.0],
            "ilr": [4 / 3],
            "existing_capacity": [4.0],
            "online_year": [2005],
            "retire_year": [2035],
            "capital_adder_per_mw": [100.0],
        }
    )


@pytest.mark.parametrize(
    "transmission_column",
    [
        "cost_total_trans_usd_per_mw",
        "cost_total_trans_usd_per_mw_ac",
    ],
)
def test_derive_supply_curve_cost(raw_supply_curve, transmission_column):
    raw_supply_curve[transmission_column] = 250.0
    result = rtr.subset_supply_curve_columns(
        raw_supply_curve, "wind-ons", ["supply_curve_cost_per_mw"]
    )
    assert result.supply_curve_cost_per_mw.tolist() == [350.0]


def test_existing_cost_and_solar_ac_conversion(raw_supply_curve):
    raw_supply_curve["supply_curve_cost_per_mw"] = 999.0
    result = rtr.subset_supply_curve_columns(
        raw_supply_curve, "upv", ["supply_curve_cost_per_mw"]
    )
    assert result.supply_curve_cost_per_mw.tolist() == [999.0]
    assert result.cap_avail.tolist() == [15.0]
    assert result.existing_capacity.tolist() == [3.0]


def test_missing_cost_components_raise(raw_supply_curve):
    with pytest.raises(KeyError, match="supply_curve_cost_per_mw"):
        rtr.subset_supply_curve_columns(
            raw_supply_curve, "wind-ons", ["supply_curve_cost_per_mw"]
        )


def test_fractional_capacity_accounting(raw_supply_curve):
    raw_supply_curve["cap_avail"] = 20.0
    result = rtr.add_accounting_columns(raw_supply_curve)
    for column in ("cap", "inv_rsc", "ret", "refurb"):
        assert pd.api.types.is_float_dtype(result[column])
        result.loc[0, column] += 0.125
        assert result.loc[0, column] == 0.125


@pytest.fixture(params=["csv", "h5"])
def output_case(tmp_path, request):
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    tables = {
        "systemcost": pd.DataFrame(
            {"sys_costs": ["cost"], "t": [2025], "Value": [1.0]}
        ),
        "cap": pd.DataFrame(
            {"i": ["wind-ons_5"], "r": ["TX_W"], "t": [2025], "Value": [0.125]}
        ),
        "cap_exog": pd.DataFrame(
            {
                "i": ["wind-ons_5"],
                "v": ["init-1"],
                "r": ["TX_W"],
                "t": [2025],
                "Value": [0.125],
            }
        ),
        "cap_new_bin_out": pd.DataFrame(
            {
                "i": ["wind-ons_5"],
                "v": ["new1"],
                "r": ["TX_W"],
                "t": [2025],
                "rscbin": ["bin2"],
                "Value": [0.125],
            }
        ),
        "cap_new_ivrt_refurb": pd.DataFrame(
            {
                "i": ["wind-ons_5"],
                "v": ["init-1"],
                "r": ["TX_W"],
                "t": [2025],
                "Value": [0.125],
            }
        ),
    }
    for key, frame in tables.items():
        if request.param == "csv":
            frame.to_csv(outputs / f"{key}.csv", index=False)
        else:
            reeds.io.write_output_to_h5(frame, key, outputs / "outputs.h5")
    return tmp_path


def test_capacity_inputs_from_csv_or_h5(output_case):
    assert rtr.get_reeds_years(output_case) == [2009, 2025]
    assert rtr.check_tech(output_case, "wind-ons")
    assert not rtr.check_tech(output_case, "wind-ofs")
    check = rtr.get_capacity_check_data(output_case, "wind-ons")
    assert check.to_dict("records") == [
        {"year": 2025, "region": "TX_W", "class": 5, "MW": 0.125}
    ]
    for reader in (
        rtr.get_new_investments,
        rtr.get_input_refurbishments,
        rtr.get_exogenous_capacity,
    ):
        frame = reader(output_case, "wind-ons")
        assert frame.tech.tolist() == ["wind-ons_5"]
        assert frame.region.tolist() == ["TX_W"]
        assert frame.year.tolist() == [2025]
        assert frame.MW.tolist() == [0.125]


def test_missing_site_bins_raise(tmp_path, raw_supply_curve):
    inputs = tmp_path / "inputs_case"
    inputs.mkdir()
    raw_supply_curve.drop(columns="bin").to_csv(tmp_path / "raw.csv", index=False)
    pd.DataFrame({"tech": ["upv"], "sc_point_gid": [101], "bin": [2]}).to_csv(
        inputs / "site_bin_map.csv", index=False
    )
    with pytest.raises(ValueError, match="site_bin_map"):
        rtr.get_reeds_formatted_rev_supply_curve(
            tmp_path / "raw.csv", "wind-ons", tmp_path
        )


def test_model_resource_class_is_authoritative(tmp_path, raw_supply_curve):
    inputs = tmp_path / "inputs_case"
    inputs.mkdir()
    raw_supply_curve.drop(columns="bin").to_csv(tmp_path / "raw.csv", index=False)
    pd.DataFrame({"tech": ["upv"], "sc_point_gid": [101], "bin": [2]}).to_csv(
        inputs / "site_bin_map.csv", index=False
    )
    pd.DataFrame({"sc_point_gid": [101], "class": [3]}).to_csv(
        inputs / "supplycurve_upv.csv", index=False
    )
    result = rtr.get_reeds_formatted_rev_supply_curve(
        tmp_path / "raw.csv", "upv", tmp_path
    )
    assert result["class"].tolist() == [3]
    assert result["bin"].tolist() == [2]


def test_simultaneous_fill_rejects_unmapped_investment(raw_supply_curve):
    supply = raw_supply_curve.rename(columns={"capacity": "cap_avail"})
    empty = pd.DataFrame(columns=["year", "region", "class", "MW"])
    investments = pd.DataFrame(
        {"year": [2025], "region": ["TX_N"], "class": [5], "bin": [2], "MW": [1.25]}
    )
    with pytest.raises(ValueError, match="TX_N"):
        rtr.simultaneous_fill(supply, empty, empty, investments, None, [2025])


def test_simultaneous_fill_preserves_fractional_investments(raw_supply_curve):
    supply = raw_supply_curve.rename(columns={"capacity": "cap_avail"})
    empty = pd.DataFrame(columns=["year", "region", "class", "MW"])
    investments = pd.DataFrame(
        {"year": [2025], "region": ["TX_W"], "class": [5], "bin": [2], "MW": [1.25]}
    )
    result = rtr.simultaneous_fill(supply, empty, empty, investments, None, [2025])
    assert result["cap"].sum() == 1.25
    assert result["inv_rsc"].sum() == 1.25


def test_priority_fill_uses_model_site_exogenous_capacity(raw_supply_curve):
    supply = raw_supply_curve.rename(columns={"capacity": "cap_avail"})
    supply["existing_capacity"] = 999.0
    empty_refurbishments = pd.DataFrame(columns=["year", "region", "class", "MW"])
    empty_investments = pd.DataFrame(columns=["tech", "region", "year", "bin", "MW"])
    schedule = pd.DataFrame(
        {"sc_point_gid": [101, 101], "year": [2010, 2015], "MW": [25.25, 0.75]}
    )
    result = rtr.disaggregate_reeds_to_rev(
        supply,
        empty_refurbishments,
        empty_investments,
        None,
        {"capital_adder_per_mw": "ascending"},
        [2009, 2010, 2015],
        pd.DataFrame({"tech": ["wind-ons_5"], "lifetime": [30]}),
        "wind-ons",
        df_site_exog=schedule,
    )
    assert result.loc[result.year == 2010, "cap"].sum() == 25.25
    assert result.loc[result.year == 2015, "cap"].sum() == 0.75


def test_simultaneous_fill_uses_model_site_exogenous_capacity(raw_supply_curve):
    supply = raw_supply_curve.rename(columns={"capacity": "cap_avail"})
    empty = pd.DataFrame(columns=["year", "region", "class", "MW"])
    investments = pd.DataFrame(columns=["year", "region", "class", "bin", "MW"])
    schedule = pd.DataFrame(
        {"sc_point_gid": [101, 101], "year": [2010, 2015], "MW": [25.25, 0.75]}
    )
    result = rtr.simultaneous_fill(
        supply,
        empty,
        empty,
        investments,
        None,
        [2009, 2010, 2015],
        df_site_exog=schedule,
    )
    assert result.loc[result.year == 2010, "cap"].sum() == 25.25
    assert result.loc[result.year == 2015, "cap"].sum() == 0.75
