"""
This script gathers supply curve data for on/offshore wind, upv, csp, hydro, and
psh into a single inputs_case file, rsc_combined.csv. 

This script contains additional procedures for gathering geothermal supply curve data
and demand response supply curve data, and spurline supply curve data
into various separate inputs_case files.
"""

# %% ===========================================================================
### --- IMPORTS ---
### ===========================================================================

import argparse
import numpy as np
import os
import sys
import h5py
import datetime
import pandas as pd
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))
import reeds
reeds_path = reeds.io.reeds_path

# %%#################
### FIXED INPUTS ###

### Number of bins used for everything other than wind and PV
numbins_other = 5
### Rounding precision
decimals = 7

# %% ===========================================================================
### --- FUNCTIONS ---
### ===========================================================================
def wm(df):
    """Make a function to take the capacity-weighted average in a .groupby() call"""
    def _wm(x):
        weights = df.loc[x.index, 'capacity']
        if (weights < 0).any():
            raise ValueError(
                "Negative capacity encountered during supply curve aggregation. "
                "Check input supply curve data for invalid capacity values."
            )
        # Return 0 if the group has zero total capacity.
        if weights.sum() == 0:
            return 0
        return np.average(x, weights=weights)
    return _wm


def get_exog_outputs(inputs_case, tech, dfsc):
    """Get existing capacity and its average build year by resource class."""
    dfexog = (
        pd.read_csv(os.path.join(inputs_case, f'exog_cap_{tech}.csv'))
        .merge(
            dfsc.explode('sc_point_gid').reset_index()[['sc_point_gid','bin']],
            on='sc_point_gid',
        )
    )

    ## Capacity by resource bin
    dfexog['rscbin'] = dfexog['bin'].map('bin{}'.format)
    capacity = (
        dfexog.groupby(['*tech', 'region', 'rscbin', 'year'])
        .MW.sum()
    )

    ## Average build year
    dfexog['MW_onlineyear'] = dfexog.MW * dfexog.onlineyear
    dfsums = dfexog.groupby(['*tech', 'region', 'year'])[['MW', 'MW_onlineyear']].sum()
    onlineyear = (
        (dfsums.MW_onlineyear / dfsums.MW)
        .dropna()
        .rename('onlineyear')
        .reset_index()
    )
    onlineyear['v'] = 'init-1'
    onlineyear = onlineyear.set_index(['*tech', 'v', 'region', 'year']).onlineyear
    return capacity, onlineyear


def agg_supplycurve(
    scpath: str,
    inputs_case: str,
    numbins_tech: int,
    bin_method: str = 'equal_cap_cut',
    bin_col: str = 'supply_curve_cost_per_mw',
    psh_cutoff: int = 4e6,
    deflate: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Supply curve assembly script:
    - Assembles supply curve (add interconnection costs)
    - Converts and recalculates costs in 2004$
    - (PSH only) Clips costs at specified cutoff cost per MW (in 2004$/MW)
    - Assign and aggregate supply curve bins 

    Parameters
    ----------
        scpath
            Path to supply curve file
        inputs_case
            Path to inputs case
        numbins_tech
            Number of supply curve bins for a given technology
        bin_method
            Binning method used for supply curve bin assignment
        bin_col
            Column for which the bin_method is applied for supply curve bin assignment
        psh_cutoff
            Upper limit cost per MW (in 2004$/MW) retained for PSH supply curves
        deflate
            Multiplier used to deflate supply curve costs from one dollaryear to another

    Returns
    -------
        pd.DataFrame
            Non-aggregated, binned supply curve capacity and cosst
        pd.DataFrame
            Aggregated, binned supply curve capacity and cosst
    
    """
    psh = bool('psh' in os.path.basename(scpath))
    if psh:
        print('Assembling PSH supply curve')
    ### Get inputs
    dfin = reeds.io.assemble_supplycurve(
        scfile=scpath,
        case=os.path.dirname(os.path.normpath(inputs_case)),
        skip_if_complete=True,
    ).reset_index().drop(columns=['FIPS'], errors='ignore')
    ## Convert dollar year and recalculate total cost
    transcost_cols = [c for c in dfin if 'cost' in c]
    dfin.loc[:, transcost_cols] *= deflate['interconnection']
    deflate_scen = os.path.splitext(os.path.basename(scpath))[0]
    dfin['capital_adder_per_mw'] *= deflate[deflate_scen]
    dfin['supply_curve_cost_per_mw'] = dfin[
        ['capital_adder_per_mw', 'cost_total_trans_usd_per_mw']
    ].sum(axis=1)
    
    if psh:
        ### Remove costs above psh_cutoff [in 2004$/MW]
        dfin = dfin.loc[dfin['supply_curve_cost_per_mw']<=psh_cutoff].copy()
    
    ### Define the aggregation settings
    ## Cost and distance are weighted averages, with capacity as the weighting factor
    aggs = {'capacity': 'sum', 'sc_point_gid': list}
    index_cols = ['region', 'bin'] if psh else ['region', 'class', 'bin']
    groupby_cols = ['region'] if psh else ['region', 'class']
    aggs = {
        col: aggs.get(col, wm(dfin)) for col in dfin
        if col not in index_cols
    }

    ### Assign bins
    if dfin.empty:
        dfin['bin'] = []
    else: 
        dfin = (
            dfin
            .groupby(groupby_cols, sort=False, group_keys=True)
            .apply(reeds.inputs.get_bin, numbins_tech, bin_method, bin_col)
            .reset_index(level=groupby_cols)
            .sort_values('sc_point_gid')
        )
    ### Aggregate it
    dfout = dfin.groupby(index_cols).agg(aggs)

    return dfin, dfout


# %% ============================================================================
### --- MAIN FUNCTION ---
### ============================================================================


def main(
    reeds_path, inputs_case, write=True, **kwargs
):

    #%% Inputs from switches
    sw = reeds.io.get_switches(inputs_case)
    ### Overwrite switches with keyword arguments
    for kw, arg in kwargs.items():
        sw[kw] = arg
    geohydrosupplycurve = sw.geohydrosupplycurve
    egssupplycurve = sw.egssupplycurve
    egsnearfieldsupplycurve = sw.egsnearfieldsupplycurve
    pshsupplycurve = sw.pshsupplycurve
    numbins = {
        "upv": int(sw.numbins_upv),
        "wind-ons": int(sw.numbins_windons),
        "wind-ofs": int(sw.numbins_windofs),
        "csp": int(sw.numbins_csp),
        "geohydro": int(sw.numbins_geohydro_allkm),
        "egs": int(sw.numbins_egs_allkm),
        "psh": int(sw.numbins_psh),
    }

    val_r_all = pd.read_csv(
        os.path.join(inputs_case,'val_r_all.csv'), header=None).squeeze(1).tolist()
    # Read in tech-subset-table.csv to determine number of csp configurations
    tech_subset_table = pd.read_csv(os.path.join(inputs_case, "tech-subset-table.csv"))
    csp_configs = tech_subset_table.loc[
        (tech_subset_table.CSP == "YES") & (tech_subset_table.STORAGE == "YES")
    ].shape[0]

    # Read in dollar year conversions for RSC data
    dollaryear = pd.read_csv(
        os.path.join(inputs_case, 'dollaryear_sc.csv'), index_col='Scenario',
    ).squeeze(1)
    ## Interconnection cost dollar year is stored as metadata
    fpath_interconnection = os.path.join(
        reeds_path, 'inputs', 'supply_curve', 'interconnection_land.h5'
    )
    with h5py.File(fpath_interconnection, 'r') as f:
        dollaryear['interconnection'] = f['data'].attrs['dollaryear']
    deflator = pd.read_csv(
        os.path.join(inputs_case, 'deflator.csv'), index_col='*Dollar.Year',
    ).squeeze(1)
    deflate = dollaryear.map(deflator).rename('Deflator')

    #%% Load the existing RSC capacity (PV plants, wind, and CSP)
    rsc_wsc = pd.read_csv(os.path.join(inputs_case, "rsc_wsc.csv")).rename(columns={'*r':'r'})

    # Group CSP tech
    rsc_wsc.loc[rsc_wsc['i']=='csp-ws', 'i'] = 'csp'
    rsc_wsc = rsc_wsc.groupby(["r", "i"]).sum().reset_index()
    rsc_wsc.i = rsc_wsc.i.str.lower()

    if len(rsc_wsc.columns) < 3:
        rsc_wsc["value"] = ""
        rsc_wsc.columns = ["r", "tech", "exist"]

    else:
        rsc_wsc.columns = ["r", "tech", "exist"]

    ### Change the units
    rsc_wsc.exist /= 1000
    tout = rsc_wsc.copy()

    # %% Load supply curve files ---------------------------------------------------------

    alloutcap_list = []
    alloutcost_list = []
    spurout_list = []
    exog_onlineyear_list = []

    # %%#################
    #    -- Wind --    #
    ####################

    windin, wind = {}, {}
    cost_components_wind_list = []
    wind_types = ["ons"]
    if int(sw["GSw_OfsWind"]):
        wind_types.append("ofs")

    for s in wind_types:
        windin[s], wind[s] = agg_supplycurve(
            scpath=Path(inputs_case, f'supplycurve_init_wind-{s}.csv'),
            inputs_case=inputs_case,
            numbins_tech=numbins[f'wind-{s}'],
            deflate=deflate,
        )
        
        cost_components = (
            wind[s][["cost_total_trans_usd_per_mw", "capital_adder_per_mw"]]
            .round(2)
            .reset_index()
            .rename(
                columns={
                    "region": "r",
                    "class": "*i",
                    "bin": "rscbin",
                    "cost_total_trans_usd_per_mw": "cost_trans",
                    "capital_adder_per_mw": "cost_cap",
                }
            )
        )

        cost_components["*i"] = f"wind-{s}_" + cost_components[
            "*i"
        ].astype(str)
        cost_components["rscbin"] = "bin" + cost_components[
            "rscbin"
        ].astype(str)
        cost_components = pd.melt(
            cost_components,
            id_vars=["*i", "r", "rscbin"],
            var_name="sc_cat",
            value_name="value",
        )
        cost_components_wind_list.append(cost_components)

        spurout_list.append(
            wind[s]
            .reset_index()
            .assign(i=f"wind-{s}_" + wind[s].reset_index()["class"].astype(str))
            .assign(rscbin="bin" + wind[s].reset_index()["bin"].astype(str))
            .rename(columns={"region": "r"})
        )

    cost_components_wind = pd.concat(cost_components_wind_list)
    windall = (
        pd.concat(wind, axis=0)
        .reset_index(level=0)
        .rename(columns={"level_0": "tech"})
        .reset_index()
    )
    ### Normalize formatting
    windall["tech"] = "wind-" + windall["tech"]
    windall.supply_curve_cost_per_mw = windall.supply_curve_cost_per_mw.round(2)
    windall["class"] = "class" + windall["class"].astype(str)
    windall["bin"] = "wsc" + windall["bin"].astype(str)
    ### Pivot, with bins in long format
    bins_wind = list(range(1, max(numbins["wind-ons"], numbins["wind-ofs"]) + 1))
    windcost = (
        windall.pivot(
            index=["region", "class", "tech"],
            columns="bin",
            values="supply_curve_cost_per_mw",
        )
        .fillna(0)
        .reset_index()
    )
    windcost.rename(
        columns={"wsc{}".format(i): "bin{}".format(i) for i in bins_wind},
        inplace=True,
    )
    alloutcost_list.append(windcost)

    windcap = (
        windall.pivot(
            index=["region", "class", "tech"], columns="bin", values="capacity"
        )
        .fillna(0)
        .reset_index()
    )
    windcap.rename(
        columns={"wsc{}".format(i): "bin{}".format(i) for i in bins_wind},
        inplace=True,
    )
    alloutcap_list.append(windcap)

    if write:
        ## Exogenous wind capacity and build year. GAMS loads both capacity files
        ## regardless of GSw_OfsWind, so write an empty offshore file when offshore wind is off.
        for s in ["ons", "ofs"]:
            fpath = Path(inputs_case, f'exog_wind_{s}_rsc.csv')
            if s in wind:
                exog_wind_rsc, exog_onlineyear = get_exog_outputs(
                    inputs_case, tech=f'wind-{s}', dfsc=wind[s]
                )
                exog_wind_rsc.round(3).to_csv(fpath)
                exog_onlineyear_list.append(exog_onlineyear)
                windin[s].round(3).to_csv(Path(inputs_case, f'supplycurve_wind-{s}.csv'))
            else:
                exog_wind_rsc = pd.DataFrame(columns=["*tech", "region", "rscbin", "year", "MW"])
                exog_wind_rsc.to_csv(fpath, index=False)

    # %%###############
    #    -- PV --    #
    ##################

    upvin, upv = agg_supplycurve(
        scpath=Path(inputs_case, 'supplycurve_init_upv.csv'),
        inputs_case=inputs_case,
        numbins_tech=numbins['upv'],
        deflate=deflate,
    )

    # Similar to wind, save the trans vs cap components and then concatenate them below just
    # before outputting rsc_combined.csv
    cost_components_upv = (
        upv[["cost_total_trans_usd_per_mw", "capital_adder_per_mw"]].round(2).reset_index()
    )
    cost_components_upv = cost_components_upv.rename(
        columns={
            "region": "r",
            "class": "*i",
            "bin": "rscbin",
            "cost_total_trans_usd_per_mw": "cost_trans",
            "capital_adder_per_mw": "cost_cap",
        }
    )
    cost_components_upv["*i"] = "upv_" + cost_components_upv["*i"].astype(str)
    cost_components_upv["rscbin"] = "bin" + cost_components_upv["rscbin"].astype(str)
    cost_components_upv = pd.melt(
        cost_components_upv,
        id_vars=["*i", "r", "rscbin"],
        var_name="sc_cat",
        value_name="value",
    )

    if write:    
        ## Exogenous UPV capacity
        exog_upv_rsc, exog_onlineyear = get_exog_outputs(
            inputs_case, tech='upv', dfsc=upv
        )
        exog_upv_rsc.round(3).to_csv(os.path.join(inputs_case, "exog_upv_rsc.csv"))
        exog_onlineyear_list.append(exog_onlineyear)
        upvin.round(3).to_csv(Path(inputs_case, 'supplycurve_upv.csv'))

    ### Normalize formatting
    upv = upv.reset_index()
    upv["class"] = "class" + upv["class"].astype(str)
    upv["bin"] = "upvsc" + upv["bin"].astype(str)

    spurout_list.append(
        upv.assign(i="upv_" + upv["class"].astype(str).str.strip("class"))
        .assign(rscbin="bin" + upv["bin"].str.strip("upvsc"))
        .rename(columns={"region": "r"})
    )

    ### Pivot, with bins in long format
    bins_upv = list(range(1, numbins["upv"] + 1))
    upvcost = (
        upv.pivot(
            columns="bin", values="supply_curve_cost_per_mw", index=["region", "class"]
        ).fillna(0)
        ### reV spur line and reinforcement costs are now in per MW-AC terms, so removing the
        ### correction term that was applied.
        .assign(tech="upv")
    ).reset_index()
    upvcost.rename(
        columns={"upvsc{}".format(i): "bin{}".format(i) for i in bins_upv},
        inplace=True,
    )
    alloutcost_list.append(upvcost)

    upvcap = (
        upv.pivot(columns="bin", values="capacity", index=["region", "class"])
        .fillna(0)
        .reset_index()
        .assign(tech="upv")
    )
    upvcap.rename(
        columns={"upvsc{}".format(i): "bin{}".format(i) for i in bins_upv},
        inplace=True,
    )
    alloutcap_list.append(upvcap)

    # %%################
    #    -- CSP --    #
    ###################

    if int(sw["GSw_CSP"]):
        _, csp = agg_supplycurve(
            scpath=Path(inputs_case, 'supplycurve_init_csp.csv'),
            inputs_case=inputs_case,
            numbins_tech=numbins['csp'],
            deflate=deflate,
        )

        ### Normalize formatting
        csp = csp.reset_index()
        csp["class"] = "class" + csp["class"].astype(str)
        csp["bin"] = "cspsc" + csp["bin"].astype(str)

        spurout_list.append(
            csp.assign(i="csp_" + csp["class"].astype(str).str.strip("class"))
            .assign(rscbin="bin" + csp["bin"].str.strip("cspsc"))
            .rename(columns={"region": "r"})
        )

        ### Pivot, with bins in long format
        cspcost = (
            csp.pivot(
                columns="bin", values="supply_curve_cost_per_mw", index=["region", "class"]
            ).fillna(0)
        ).reset_index()
        cspcap = (
            csp.pivot(columns="bin", values="capacity", index=["region", "class"])
            .fillna(0)
            .reset_index()
        )

        ## Duplicate the CSP supply curve for each CSP configuration
        bins_csp = list(range(1, numbins["csp"] + 1))
        cspcap = (
            pd.concat(
                {"csp{}".format(i): cspcap for i in range(1, csp_configs + 1)}, axis=0
            )
            .reset_index(level=0)
            .rename(columns={"level_0": "tech"})
            .reset_index(drop=True)
        )
        cspcap.rename(
            columns={"cspsc{}".format(i): "bin{}".format(i) for i in bins_csp},
            inplace=True,
        )
        alloutcap_list.append(cspcap)
        
        cspcost = (
            pd.concat(
                {"csp{}".format(i): cspcost for i in range(1, csp_configs + 1)}, axis=0
            )
            .reset_index(level=0)
            .rename(columns={"level_0": "tech"})
            .reset_index(drop=True)
        )
        cspcost.rename(
            columns={"cspsc{}".format(i): "bin{}".format(i) for i in bins_csp},
            inplace=True,
        )
        alloutcost_list.append(cspcost)

    # %% Geothermal
    if int(sw["GSw_Geothermal"]):
        use_geohydro_rev_sc = (geohydrosupplycurve == "reV")
        use_egs_rev_sc = (egssupplycurve == "reV")
    else:
        use_geohydro_rev_sc = False
        use_egs_rev_sc = False

    ## reV supply curves
    if use_geohydro_rev_sc or use_egs_rev_sc:
        geoin, geo = {}, {}
        rev_geo_types = []
        if use_geohydro_rev_sc:
            rev_geo_types.append("geohydro")
        if use_egs_rev_sc:
            rev_geo_types.append("egs")
        for s in rev_geo_types:
            geoin[s], geo[s] = agg_supplycurve(
                scpath=os.path.join(
                    inputs_case,
                    f'supplycurve_init_{s}.csv'
                ),
                numbins_tech=numbins[s],
                inputs_case=inputs_case,
                deflate=deflate
            )
            spurout_list.append(
                geo[s]
                .reset_index()
                .assign(i=f"{s}_allkm_" + geo[s].reset_index()["class"].astype(str))
                .assign(rscbin="bin" + geo[s].reset_index()["bin"].astype(str))
                .rename(columns={"region": "r"})
            )
            if write:
                geoin[s].round(3).to_csv(Path(inputs_case, f'supplycurve_{s}.csv'))

        geoall = (
            pd.concat(geo, axis=0)
            .reset_index(level=0)
            .rename(columns={"level_0": "type"})
            .reset_index()
        )
        geoall["type"] = geoall["type"] + "_allkm"
        geoall.supply_curve_cost_per_mw = geoall.supply_curve_cost_per_mw.round(2)
        geoall["class"] = "class" + geoall["class"].astype(str)
        geoall["bin"] = "geosc" + geoall["bin"].astype(str)
        ### Pivot, with bins in long format
        geocost = (
            geoall.pivot(
                index=["region", "class", "type"],
                columns="bin",
                values="supply_curve_cost_per_mw",
            )
            .fillna(0)
            .reset_index()
        )
        geocap = (
            geoall.pivot(
                index=["region", "class", "type"], columns="bin", values="capacity"
            )
            .fillna(0)
            .reset_index()
        )

        ### Geothermal bins (flexible)
        bins_geo = (range(1, max(numbins['geohydro']*use_geohydro_rev_sc, numbins['egs']*use_egs_rev_sc) + 1))
        geocap.rename(
            columns={
                **{
                    "type": "tech",
                    "Unnamed: 0": "region",
                    "Unnamed: 1": "class",
                    "Unnamed 2": "tech",
                },
                **{"geosc{}".format(i): "bin{}".format(i) for i in bins_geo},
            },
            inplace=True,
        )
        alloutcap_list.append(geocap)

        geocost.rename(
            columns={
                **{
                    "type": "tech",
                    "Unnamed: 0": "region",
                    "Unnamed: 1": "class",
                    "Unnamed 2": "tech",
                },
                **{"geosc{}".format(i): "bin{}".format(i) for i in bins_geo},
            },
            inplace=True,
        )
        alloutcost_list.append(geocost)

        if write:
            ## Geothermal discovery rates
            geo_disc_rate = pd.read_csv(os.path.join(inputs_case, "geo_discovery_rate.csv"))
            geo_disc_rate.round(decimals).to_csv(
                os.path.join(inputs_case, "geo_discovery_rate.csv"), index=False
            )
            geo_discovery_factor = pd.read_csv(
                os.path.join(inputs_case, "geo_discovery_factor.csv")
            )
            geo_discovery_factor = geo_discovery_factor.loc[
                geo_discovery_factor.r.isin(val_r_all)].copy()
            geo_discovery_factor.round(decimals).to_csv(
                os.path.join(inputs_case, "geo_discovery_factor.csv"), index=False
            )

            if use_geohydro_rev_sc:
                ## Exogenous geohydro capacity
                exog_geohydro_rsc, exog_onlineyear = get_exog_outputs(
                    inputs_case, tech='geohydro', dfsc=geo['geohydro']
                )
                exog_geohydro_rsc.round(3).to_csv(
                    os.path.join(inputs_case, "exog_geohydro_allkm_rsc.csv")
                )
                exog_onlineyear_list.append(exog_onlineyear)

    if write:
        ## Add resource-class build years and replace less-detailed entries.
        onlineyear_path = os.path.join(inputs_case, "exog_onlineyear.csv")
        exog_onlineyear = pd.concat([
            pd.read_csv(onlineyear_path)
            .set_index(['*i', 'v', 'r', 't']).onlineyear,
            *exog_onlineyear_list,
        ])
        exog_onlineyear.index = exog_onlineyear.index.set_names(
            ['*i', 'v', 'r', 't']
        )
        exog_onlineyear = exog_onlineyear[
            ~exog_onlineyear.index.duplicated(keep='last')
        ].sort_index()
        exog_onlineyear.round(2).to_csv(onlineyear_path)

    # %% Get supply-curve data for postprocessing
    spurcols = [
        'i',
        'r',
        'rscbin',
        'capacity',
        'dist_spur_km',
        'dist_reinforcement_km',
        'supply_curve_cost_per_mw',
    ]
    spurout = pd.concat(spurout_list)[spurcols].round(2)
    if write:
        ## Spurline and reinforcement distances and costs
        spurout.to_csv(os.path.join(inputs_case, "spur_parameters.csv"), index=False)

    ### Get spur-line and reinforcement distances if using in annual trans investment limit
    poi_distance = spurout.copy()
    ## Duplicate CSP entries for each CSP system design
    poi_distance_csp = poi_distance.loc[poi_distance.i.str.startswith("csp")].copy()
    poi_distance_csp_broadcasted = pd.concat(
        [
            poi_distance_csp.assign(
                i=poi_distance_csp.i.str.replace("csp_", f"csp{i}_")
            )
            for i in range(1, csp_configs + 1)
        ],
        axis=0,
    )
    poi_distance_out = (
        pd.concat(
            [
                poi_distance.loc[~poi_distance.i.str.startswith("csp")],
                poi_distance_csp_broadcasted,
            ],
            axis=0,
        )
        ## Reformat to save for GAMS
        .rename(columns={"i": "*i"})
        .set_index(["*i", "r", "rscbin"])
    )
    ## Convert to miles
    distance_spur = (poi_distance_out.dist_spur_km.rename("miles") / 1.609).round(3)
    if write:
        distance_spur.to_csv(os.path.join(inputs_case, "distance_spur.csv"))

    distance_reinforcement = (
        poi_distance_out.dist_reinforcement_km.rename("miles") / 1.609
    ).round(3)
    if write:
        distance_reinforcement.to_csv(
            os.path.join(inputs_case, "distance_reinforcement.csv")
        )

    # %%###################################
    #    -- Supply Curve Data --    #
    ######################################
    # %% Combine the supply curves
    alloutcap = (
        pd.concat(alloutcap_list)
        .rename(columns={"region": "r"})
        .assign(var="cap")
    )
    alloutcap["class"] = alloutcap["class"].map(lambda x: x.lstrip("cspclass"))
    alloutcap["class"] = (
        "class" + alloutcap["class"].map(lambda x: x.lstrip("class")).astype(str)
    )

    t1 = alloutcap.pivot(
        index=["r", "tech", "var"],
        columns="class",
        values=[c for c in alloutcap.columns if c.startswith("bin")],
    ).reset_index()
    ### Concat the multi-level column names to a single level
    t1.columns = ["_".join(i).strip("_") for i in t1.columns.tolist()]

    t2 = t1.merge(tout, on=["r", "tech"], how="outer").fillna(0)

    ### Subset to single-tech curves
    wndonst2 = t2.loc[t2.tech == "wind-ons"].copy()
    wndofst2 = t2.loc[t2.tech == "wind-ofs"].copy()
    cspt2 = t2.loc[t2.tech.isin(["csp{}".format(i) for i in range(1, csp_configs + 1)])]
    upvt2 = t2.loc[t2.tech == "upv"].copy()
    geohydrot2 = t2.loc[t2.tech == "geohydro_allkm"].copy()
    egst2 = t2.loc[t2.tech == "egs_allkm"].copy()

    ### Get the combined outputs
    outcap = pd.concat([wndonst2, wndofst2, upvt2, cspt2, geohydrot2, egst2])

    moutcap = pd.melt(outcap, id_vars=["r", "tech", "var"])
    moutcap = moutcap.loc[~moutcap.variable.isin(["exist", "temp"])].copy()

    moutcap["bin"] = moutcap.variable.map(lambda x: x.split("_")[0])
    moutcap["class"] = moutcap.variable.map(lambda x: x.split("_")[1].lstrip("class"))
    outcols = ["r", "tech", "var", "bin", "class", "value"]
    moutcap = moutcap.loc[moutcap.value != 0, outcols].copy()

    outcapfin = (
        moutcap.pivot(
            index=["r", "tech", "var", "class"], columns="bin", values="value"
        )
        .fillna(0)
        .reset_index()
    )

    alloutcost = (
        pd.concat(alloutcost_list)
        .rename(columns={"region": "r"})
        .set_index(["r", "class", "tech"])
        .reset_index()
        .assign(var="cost")
    )
    alloutcost["class"] = alloutcost["class"].map(lambda x: x.lstrip("cspclass"))
    alloutcost["class"] = alloutcost["class"].map(lambda x: x.lstrip("class"))

    allout = pd.concat([outcapfin, alloutcost])
    allout["tech"] = allout["tech"] + "_" + allout["class"].astype(str)
    alloutm = pd.melt(allout, id_vars=["r", "tech", "var"])
    alloutm.rename(columns={"bin":"variable"}, inplace=True)
    alloutm = alloutm.loc[alloutm.variable != "class"].copy()
    allout_list = [alloutm]

    # %%----------------------------------------------------------------------------------
    ##########################
    #    -- Hydropower --    #
    ##########################
    """
    Adding hydro costs and capacity separate as it does not
    require the calculations to reduce capacity by existing amounts.
    
    Goal here is to acquire a data frame that matches the format
    of alloutm so that we can simply stack the two.
    """
    hydcap = pd.read_csv(os.path.join(inputs_case, "hydcap.csv"))
    hydcost = pd.read_csv(os.path.join(inputs_case, "hydcost.csv"))

    hydcap = (
        pd.melt(hydcap, id_vars=["tech", "class"])
        .set_index(["tech", "class", "variable"])
        .sort_index()
    )
    hydcap = hydcap.reset_index()
    hydcost = pd.melt(hydcost, id_vars=["tech", "class"])

    # Convert dollar year
    hydcost[hydcost.select_dtypes(include=["number"]).columns] *= deflate["hydcost"]

    hydcap["var"] = "cap"
    hydcost["var"] = "cost"

    hyddat = pd.concat([hydcap, hydcost])
    hyddat["bin"] = hyddat["class"].map(lambda x: x.replace("hydclass", "bin"))
    hyddat["class"] = hyddat["class"].map(lambda x: x.replace("hydclass", ""))

    hyddat.rename(columns={"variable": "r", "bin": "variable"}, inplace=True)
    hyddat = hyddat[["tech", "r", "value", "var", "variable"]].fillna(0)
    allout_list.append(hyddat)

    #########################################
    #    -- Pumped Storage Hydropower --    #
    #########################################

    '''
    Similar to wind and PV, we want to read in site-level (lat/long) supply curve data, 
    map these sites to their nearest-distance reV GIDs, then use the reV sites' interconnection
    cost data to construct site-level PSH supply curves.
    '''
    if int(sw["GSw_Storage"]):
        _, psh = agg_supplycurve(
            scpath = os.path.join(inputs_case, 'supplycurve_init_psh.csv'),
            inputs_case=inputs_case,
            numbins_tech=numbins['psh'],
            bin_method='equal_cap_cut',
            bin_col='supply_curve_cost_per_mw',
            psh_cutoff=4e6,
            deflate=deflate,
        )
        # Normalize formatting
        psh = psh.reset_index()
        psh['bin'] = 'bin' + psh['bin'].astype(str)
        # Isolate only supply curve capacity and cost
        dict_capcost_col = {'cap':'capacity','cost':'supply_curve_cost_per_mw'}
        psh_out = pd.concat(
            {
                c: psh.pivot(
                    columns='bin', values=dict_capcost_col[c], index=['region']
                ).fillna(0)
                .assign(tech='pumped-hydro',var=c)
                .reset_index() 
                for c in dict_capcost_col
            }
        )
        # Pivot with bins in long format and append to output dataframe
        psh_out = pd.melt(psh_out, id_vars=['region','tech','var'])
        psh_out.rename(columns={'region':'r','bin':'variable'}, inplace=True)
        allout_list.append(psh_out)

        if write:
            # Select storage duration correponding to the supply curve
            psh_durs = pd.read_csv(
                os.path.join(inputs_case, "psh_supply_curves_duration.csv"), header=0
            )
            psh_dur_out = psh_durs[psh_durs["pshsupplycurve"] == pshsupplycurve]["duration"]
            psh_dur_out.to_csv(
                os.path.join(inputs_case, "psh_sc_duration.csv"), index=False, header=False
            )

            write_storage_duration = int(sw["GSw_HydroPSHDurData"])
            write_storinmaxfrac = sw["GSw_HydroStorInMaxFrac"] == "data"
            if write_storage_duration or write_storinmaxfrac:
                cap_existing_psh = pd.read_csv(
                    os.path.join(inputs_case, 'cap_existing_psh.csv'),
                    index_col=['*i', 'v', 'r']
                )

                if write_storage_duration:
                    # Calculate capacity-weighted storage duration in
                    # hours for each region with an existing psh fleet
                    existing_psh_duration_data = cap_existing_psh.copy()
                    existing_psh_duration_data['hours'] = (
                        existing_psh_duration_data['max_energy_MWh'] /
                        existing_psh_duration_data['operational_capacity_MW']
                    )
                    existing_psh_duration_data[['hours']].round(1).to_csv(
                        os.path.join(inputs_case, 'storage_duration_pshdata.csv')
                    )

                if write_storinmaxfrac:
                    # Calculate max storage_in as a fraction of psh
                    # capacity for each region with an existing psh fleet
                    existing_psh_stor_in_data = cap_existing_psh.copy()
                    existing_psh_stor_in_data['frac'] = (
                        existing_psh_stor_in_data['pump_capacity_MW'] /
                        existing_psh_stor_in_data['operational_capacity_MW']
                    )
                    existing_psh_stor_in_data[['frac']].round(2).to_csv(
                        os.path.join(inputs_case, 'storinmaxfrac.csv')
                    )


    #######################################################
    #    -- Demand Response  --    #
    #######################################################
    
    ##### DR Shed, Shape, and Shift #####
    # Write region-level supply curve capacity and cost data for DR Shed, Shape, and Shift
    # Write region-level supply curve capacity scalars
    if int(sw.GSw_DRShed) == 1 or int(sw.GSw_DRShape) == 1 or int(sw.GSw_DRShift) == 1:
        # State-level DR data processing function
        def process_dr_state_level(dr_type, disagg_data, state2r):
            """
            Process state-level DR data and disaggregate to region-level.
            """
            # Calculate state-to-region aggregation/disaggregation factors
            state_region_factors = (
                disagg_data.groupby(['state', 'r'], as_index=False)
                ['state_frac']
                .sum()
                .pivot(index='state', columns='r', values='state_frac')
                .rename_axis(None, axis=1)
                .fillna(0)
            )
            
            # Read state-level capacity and cost data
            cap_state = pd.read_csv(os.path.join(inputs_case, f'{dr_type}_cap.csv'))
            cost_state = pd.read_csv(os.path.join(inputs_case, f'{dr_type}_cost.csv'))
            
            # Disaggregate capacity from state to region level
            cap_reg = cap_state.copy()
            state_region_factors = state_region_factors.loc[state_region_factors.index.intersection(cap_reg.columns), :]
            cap_reg = cap_reg[state_region_factors.index].dot(state_region_factors)
            cap_reg.insert(0, 'tech', cap_state['tech'])
            if dr_type == 'dr_shift' or dr_type == 'dr_shape':
                # cap_reg.insert(0, 'rscbin', cap_state['rscbin'])
                cap_reg.insert(0, 'class', cap_state['rscbin'])
            # Disaggregate cost from state to region level
            cost_reg = pd.DataFrame()
            for col in [x for x in cost_state.columns if x not in ['tech', 'rscbin']]:
                for r in state2r[col]:
                    cost_reg[r] = cost_state[col]
            cost_reg.insert(0, 'tech', cost_state['tech'])
            if dr_type == 'dr_shift' or dr_type == 'dr_shape':
                # cost_reg.insert(0, 'rscbin', cost_state['rscbin'])      
                cost_reg.insert(0, 'class', cost_state['rscbin'])        

            cap = cap_reg.copy()
            cost = cost_reg.copy()
            # Define rsc class using tech for dr_shed
            if dr_type == 'dr_shed':
                cap['class'] = cap['tech']
                cost['class'] = cost['tech']

            cap = (pd.melt(cap, id_vars=['tech', 'class'])
                .set_index(['tech', 'class', 'variable'])
                .sort_index())
            cap = cap.reset_index()
            cost = pd.melt(cost, id_vars=['tech', 'class'])

            # Convert dollar year
            cost[cost.select_dtypes(include=['number']).columns] *= deflate[dr_type]

            # Assign rsc cat
            cap['var'] = 'cap'
            cost['var'] = 'cost'

            # Combined cost and capacity
            dr_dat = pd.concat([cap, cost])
            dr_dat['bin'] = dr_dat['class'].map(lambda x: x.replace(f'{dr_type}_', 'bin'))
            dr_dat['class'] = dr_dat['class'].map(lambda x: x.replace(f'{dr_type}_', ''))

            dr_dat.rename(columns={'variable': 'r', 'bin': 'variable'}, inplace=True)
            dr_dat = dr_dat[['tech', 'r', 'value','var','variable']].fillna(0)

            # Update supply curve capacity multiplier from state-level to region-level
            dr_capacity_scalar_state = pd.read_csv(os.path.join(inputs_case, f'{dr_type}_capacity_scalar.csv'))
            # Could be empty if regions included in run do not have DR data
            if not dr_capacity_scalar_state.empty:
                dr_capacity_scalar_reg = {}
                for st in dr_capacity_scalar_state['r'].unique():
                    scalar_df = {}
                    for r in state2r[st]:
                        scalar_ba = dr_capacity_scalar_state[dr_capacity_scalar_state['r'] == st].copy()
                        scalar_ba['r'] = r
                        scalar_df[r] = scalar_ba
                    dr_capacity_scalar_reg[st] = pd.concat(scalar_df)
                dr_capacity_scalar_reg = pd.concat(dr_capacity_scalar_reg.values(), ignore_index=True)
            else:
                dr_capacity_scalar_reg = pd.DataFrame(columns=dr_capacity_scalar_state.columns)
            
            return dr_dat,dr_capacity_scalar_reg

        # State-level DR data - use capacity and cost to add DR to rsc_combined
        disagg_data = pd.read_csv(os.path.join(inputs_case, 'disagg_state_lpf.csv'))
        state2r = disagg_data.groupby('state')['r'].unique().apply(list).to_dict()

    # Only process DR types whose switch is turned on;
    # write empty capacity scalar files for DR types that are turned off
    dr_switches = {
        'dr_shed': int(sw.GSw_DRShed),
        'dr_shape': int(sw.GSw_DRShape),
        'dr_shift': int(sw.GSw_DRShift),
    }
    for dr_type, dr_on in dr_switches.items():
        fpath_scalar = os.path.join(inputs_case, f'{dr_type}_capacity_scalar.csv')
        if dr_on == 1:
            dr_dat, dr_capacity_scalar_reg = process_dr_state_level(dr_type, disagg_data, state2r)
            allout_list.append(dr_dat)
        else:
            dr_capacity_scalar_reg = pd.DataFrame(
                columns=pd.read_csv(fpath_scalar, nrows=0).columns)
        if write:
            dr_capacity_scalar_reg.to_csv(fpath_scalar, index=False)


    #######################################################
    #    -- Front-of-the-meter DER --    #
    #######################################################
    # The FTM DER supply curve changes by year: in each year t, cap is the cumulative capacity
    # available in each bin through t and cost is the adder [$/MW] to the utility-scale capital
    # cost (cost_cap) for builds in t (der-ftm-shape has no cost_cap, so its cost is the full
    # capital cost). bin1 holds the prescribed builds, so its capacity in t is
    # the cumulative prescribed capacity through t; the remaining bins are optional.
    # Values are filled forward from the data years; bins are unavailable before the first data year.
    # The time-varying supply curve is written to der_ftm_rsc.csv. rsc_combined.csv gets each
    # bin's largest capacity (to define feasible bins) and no cost.
    der_ftm_rsc_cols = ['r', 'i', 'rscbin', 't', 'sc_cat', 'value']
    if int(sw.GSw_DER_FTM):
        der_ftm_sc = pd.read_csv(os.path.join(inputs_case, 'der_ftm_supplycurve.csv'))
        if der_ftm_sc.loc[der_ftm_sc.rscbin == 'bin1', 'cap'].notna().any():
            raise ValueError(
                'bin1 capacity in der_ftm_supplycurve.csv must be blank: '
                'it is set to the cumulative prescribed capacity in der_ftm_prescribed.csv'
            )
        years = range(int(sw.startyear), int(sw.endyear) + 1)
        der_ftm_sc = (
            der_ftm_sc.set_index(['i', 'r', 'rscbin', 't'])[['cap', 'cost']]
            .unstack(['i', 'r', 'rscbin'])
            .reindex(years).ffill()
            .stack(['i', 'r', 'rscbin'], future_stack=True)
            .reorder_levels(['i', 'r', 'rscbin', 't']).sort_index()
        )
        # A bin with capacity but no cost would be dropped, leaving that capacity unavailable
        missing_cost = der_ftm_sc.loc[(der_ftm_sc.cap > 0) & der_ftm_sc.cost.isna()]
        if len(missing_cost):
            raise ValueError(
                'Missing cost in der_ftm_supplycurve.csv for bins with capacity '
                '(first year without a cost shown for each bin):\n'
                f'{missing_cost.reset_index().groupby(["i", "r", "rscbin"]).t.min()}'
            )
        der_ftm_sc = der_ftm_sc.dropna(subset=['cost'])
        # Bin capacity is cumulative, so it cannot decrease over time
        cap_change = der_ftm_sc['cap'].groupby(['i', 'r', 'rscbin']).diff()
        if (cap_change < 0).any():
            raise ValueError(
                'Bin capacity in der_ftm_supplycurve.csv cannot decrease over time:\n'
                f'{cap_change.loc[cap_change < 0]}'
            )
        # Prescribed builds fill bin1
        der_ftm_prescribed = pd.read_csv(os.path.join(inputs_case, 'der_ftm_prescribed.csv'))
        der_ftm_prescribed = der_ftm_prescribed.loc[
            der_ftm_prescribed.t.between(int(sw.startyear), int(sw.endyear))
            & (der_ftm_prescribed.MW > 0)
        ]
        # (rounded up to 1e-6 MW so it is not below the sum of the prescriptions in GAMS)
        der_ftm_bin1_cap = (
            der_ftm_prescribed.groupby(['i', 'r', 't']).MW.sum()
            .unstack(['i', 'r']).reindex(years).fillna(0).cumsum()
            .stack(['i', 'r'], future_stack=True).rename('cap')
        )
        der_ftm_bin1_cap = np.ceil(der_ftm_bin1_cap.round(9) * 1e6) / 1e6
        der_ftm_bin1_cap = der_ftm_bin1_cap.loc[der_ftm_bin1_cap > 0]
        der_ftm_bin1_cost = der_ftm_sc.xs('bin1', level='rscbin')['cost']
        missing_cost = (
            der_ftm_bin1_cap.reorder_levels(['i', 'r', 't']).index
            .difference(der_ftm_bin1_cost.index)
        )
        if len(missing_cost):
            raise ValueError(
                'Missing bin1 cost in der_ftm_supplycurve.csv for prescribed (i,r,t) '
                '(bin1 needs a cost in or before the first year with prescribed builds): '
                f'{missing_cost.tolist()}'
            )
        is_bin1 = der_ftm_sc.index.get_level_values('rscbin') == 'bin1'
        der_ftm_sc.loc[is_bin1, 'cap'] = (
            der_ftm_bin1_cap.reorder_levels(['i', 'r', 't'])
            .reindex(der_ftm_sc.loc[is_bin1].index.droplevel('rscbin')).fillna(0).values
        )
        # Load shape capacity in a zone with no profile would cost money but not change load
        if int(sw.GSw_DER_FTM) in [1, 3]:
            der_ftm_profile = reeds.io.read_file(
                os.path.join(inputs_case, 'der_ftm_profile_change.h5'))
            is_shape = der_ftm_sc.index.get_level_values('i') == 'der-ftm-shape'
            shape_zones = der_ftm_sc.loc[is_shape & (der_ftm_sc.cap > 0)].index.get_level_values('r')
            no_profile = sorted(
                set(shape_zones)
                - set(der_ftm_profile.columns[der_ftm_profile.notna().any()])
            )
            if no_profile:
                raise ValueError(
                    'Zones with der-ftm-shape capacity (prescribed or in the supply curve) '
                    f'have no der_ftm_profile_change profile: {no_profile}'
                )
        # Optional bins must not be cheaper than bin1, or prescribed builds would not fill bin1;
        # bin1 cost is irrelevant where bin1 has no (prescribed) capacity
        cost_wide = der_ftm_sc['cost'].unstack('rscbin')
        if 'bin1' in cost_wide.columns:
            bin1_cap = (
                der_ftm_sc['cap'].xs('bin1', level='rscbin')
                .reindex(cost_wide.index).fillna(0)
            )
            cost_wide.loc[bin1_cap <= 0, 'bin1'] = np.nan
        bins = sorted(cost_wide.columns, key=lambda b: int(b.replace('bin', '')))
        cost_wide = cost_wide[bins]
        out_of_order = (cost_wide < cost_wide.cummax(axis=1)).any(axis=1)
        if out_of_order.any():
            raise ValueError(
                'Costs in der_ftm_supplycurve.csv must not decrease from one bin to the next '
                '(bin1 is skipped, shown as NaN, where it has no prescribed capacity):\n'
                f'{cost_wide.loc[out_of_order]}'
            )
        der_ftm_sc['cost'] *= deflate[f'der_ftm_{sw.der_ftm_scen}']
        der_ftm_rsc = (
            der_ftm_sc.rename_axis(columns='sc_cat').stack(future_stack=True).dropna().rename('value')
            .reset_index()[der_ftm_rsc_cols]
            .sort_values(der_ftm_rsc_cols[:-1])
            .round(6)
        )
        allout_list.append(
            der_ftm_sc['cap'].groupby(['i', 'r', 'rscbin']).max().to_frame()
            .assign(cost=0.)
            .reset_index()
            .rename(columns={'i': 'tech', 'rscbin': 'variable'})
            .melt(id_vars=['tech', 'r', 'variable'], value_vars=['cap', 'cost'], var_name='var')
            [['tech', 'r', 'value', 'var', 'variable']]
        )
    else:
        der_ftm_rsc = pd.DataFrame(columns=der_ftm_rsc_cols)
    if write:
        der_ftm_rsc.rename(columns={'r': '*r'}).to_csv(
            os.path.join(inputs_case, 'der_ftm_rsc.csv'), index=False)


    # %%----------------------------------------------------------------------------------
    ##################################
    #    -- Combine everything --    #
    ##################################

    ### Combine, then drop the (cap,cost) entries with nan cost
    alloutm = (
        pd.concat(allout_list)
        .pivot(
            index=["r", "tech", "variable"], columns=["var"], values=["value"]
        )
        .dropna()["value"]
        .reset_index()
        .melt(id_vars=["r", "tech", "variable"])[
            ["tech", "r", "var", "variable", "value"]
        ]
        ### Rename the first column so GAMS reads the header as a comment
        .rename(columns={"tech": "*i", "var": "sc_cat", "variable": "rscbin"})
        .astype({"value": float})
        ### Drop 0 values
        .replace({"value": {0.0: np.nan}})
        .dropna()
        .round(5)
    )

    ## Merge geothermal non-reV supply curves if applicable
    if int(sw["GSw_Geothermal"]):
        if not use_geohydro_rev_sc:
            geohydro_rsc = pd.read_csv(os.path.join(inputs_case, "geo_rsc.csv"), header=0)
            geohydro_rsc = geohydro_rsc.loc[
                geohydro_rsc["*i"].str.startswith("geohydro_allkm")
            ]
            # Filter by valid regions
            geohydro_rsc = geohydro_rsc.loc[geohydro_rsc["r"].isin(val_r_all)]
            # Convert dollar year
            geohydro_rsc.sc_cat = geohydro_rsc.sc_cat.str.lower()
            geohydro_rsc.loc[geohydro_rsc.sc_cat == "cost", "value"] *= deflate[
                "geo_rsc_{}".format(geohydrosupplycurve)
            ]
            geohydro_rsc["rscbin"] = "bin1"
            alloutm = pd.concat([alloutm, geohydro_rsc])

        if not use_egs_rev_sc:
            egs_rsc = pd.read_csv(os.path.join(inputs_case, "geo_rsc.csv"), header=0)
            egs_rsc = egs_rsc.loc[egs_rsc["*i"].str.startswith("egs_allkm")]
            # Filter by valid regions
            egs_rsc = egs_rsc.loc[egs_rsc["r"].isin(val_r_all)]
            # Convert dollar year
            egs_rsc.sc_cat = egs_rsc.sc_cat.str.lower()
            egs_rsc.loc[egs_rsc.sc_cat == "cost", "value"] *= deflate[
                "geo_rsc_{}".format(egssupplycurve)
            ]
            egs_rsc["rscbin"] = "bin1"
            alloutm = pd.concat([alloutm, egs_rsc])

        egsnearfield_rsc = pd.read_csv(os.path.join(inputs_case, "geo_rsc.csv"), header=0)
        egsnearfield_rsc = egsnearfield_rsc.loc[
            egsnearfield_rsc["*i"].str.startswith("egs_nearfield")
        ]
        # Filter by valid regions
        egsnearfield_rsc = egsnearfield_rsc.loc[egsnearfield_rsc["r"].isin(val_r_all)]
        # Convert dollar year
        egsnearfield_rsc.sc_cat = egsnearfield_rsc.sc_cat.str.lower()
        egsnearfield_rsc.loc[egsnearfield_rsc.sc_cat == "cost", "value"] *= deflate[
            "geo_rsc_{}".format(egsnearfieldsupplycurve)
        ]
        egsnearfield_rsc["rscbin"] = "bin1"
        alloutm = pd.concat([alloutm, egsnearfield_rsc])

    ### Combine with cost components
    alloutm = pd.concat([alloutm, cost_components_upv, cost_components_wind])
    if write:
        alloutm.to_csv(
            os.path.join(inputs_case, "rsc_combined.csv"), index=False, header=True
        )

    #%%----------------------------------------------------------------------------------
    #######################
    #    -- Biomass --    #
    #######################
    """
    Biomass is currently being handled directly in b_inputs.gms
    """

    # %%----------------------------------------------------------------------------------
    ##########################################
    #    -- Spur lines (disaggregated) --    #
    ##########################################
    ### Get interconnection cost for reV sites within modeled area
    interconnection_cost = reeds.io.assemble_supplycurve()
    sitemap = reeds.io.get_sitemap()
    county2zone = reeds.io.get_county2zone(os.path.dirname(os.path.normpath(inputs_case)))
    interconnection_cost['r'] = interconnection_cost.index.map(sitemap.FIPS).map(county2zone)
    val_r = reeds.io.read_input(inputs_case, 'r').squeeze(1).values
    spursites = interconnection_cost.loc[interconnection_cost.r.isin(val_r)].copy()
    spursites['x'] = 'i' + spursites.index.astype(str)
    if write:
        spursites[["x", "cost_total_trans_usd_per_mw"]].rename(columns={"x": "*x"}).to_csv(
            os.path.join(inputs_case, "spurline_cost.csv"), index=False
        )
        spursites["x"].to_csv(
            os.path.join(inputs_case, "x.csv"), index=False, header=False
        )
        spursites[["x", "r"]].rename(
            columns={"x": "*x"}
        ).drop_duplicates().to_csv(os.path.join(inputs_case, "x_r.csv"), index=False)

    ###### Site maps
    ### UPV
    sitemap_upv = (
        upvin.assign(i="upv_" + upvin["class"].astype(str))
        .assign(rscbin="bin" + upvin["bin"].astype(str))
        .assign(x="i" + upvin["sc_point_gid"].astype(str))
    )
    sitemap_upv = (
        sitemap_upv
        ### Assign rb's based on the no-exclusions transmission table
        .assign(r=sitemap_upv.x.map(spursites.set_index("x").r))[
            ["i", "r", "rscbin", "x"]
        ].rename(columns={"i": "*i"})
    )
    ### wind-ons
    sitemap_windons = (
        windin["ons"]
        .assign(i="wind-ons_" + windin["ons"]["class"].astype(str))
        .assign(rscbin="bin" + windin["ons"]["bin"].astype(str))
        .assign(x="i" + windin["ons"]["sc_point_gid"].astype(str))
    )
    sitemap_windons = (
        sitemap_windons
        ### Assign r's based on the no-exclusions transmission table
        .assign(r=sitemap_windons.x.map(spursites.set_index("x").r))[
            ["i", "r", "rscbin", "x"]
        ].rename(columns={"i": "*i"})
    )

    ### Combine, then only keep sites that show up in both supply curve and spur-line cost tables
    spurline_sitemap_list = [sitemap_upv, sitemap_windons]
    ### geohydro_allkm
    if use_geohydro_rev_sc:
        sitemap_geohydro = (
            geoin["geohydro"]
            .assign(i="geohydro_allkm_" + geoin["geohydro"]["class"].astype(str))
            .assign(rscbin="bin" + geoin["geohydro"]["bin"].astype(str))
            .assign(x="i" + geoin["geohydro"]["sc_point_gid"].astype(str))
        )
        sitemap_geohydro = (
            sitemap_geohydro
            ### Assign rb's based on the no-exclusions transmission table
            .assign(r=sitemap_geohydro.x.map(spursites.set_index("x").r))[
                ["i", "r", "rscbin", "x"]
            ].rename(columns={"i": "*i"})
        )
        spurline_sitemap_list.append(sitemap_geohydro)
    ### egs_allkm
    if use_egs_rev_sc:
        sitemap_egs = (
            geoin["egs"]
            .assign(i="egs_allkm_" + geoin["egs"]["class"].astype(str))
            .assign(rscbin="bin" + geoin["egs"]["bin"].astype(str))
            .assign(x="i" + geoin["egs"]["sc_point_gid"].astype(str))
        )
        sitemap_egs = (
            sitemap_egs
            ### Assign rb's based on the no-exclusions transmission table
            .assign(r=sitemap_egs.x.map(spursites.set_index("x").r))[
                ["i", "r", "rscbin", "x"]
            ].rename(columns={"i": "*i"})
        )
        spurline_sitemap_list.append(sitemap_egs)

    spurline_sitemap = pd.concat(spurline_sitemap_list, ignore_index=True)
    spurline_sitemap = spurline_sitemap.loc[
        spurline_sitemap.x.isin(spursites.x.values)
    ].copy()
    if write:
        spurline_sitemap.to_csv(
            os.path.join(inputs_case, "spurline_sitemap.csv"), index=False
        )

    ### Add mapping from sc_point_gid to bin for reeds_to_rev.py
    site_bin_map_list = [
        upvin.assign(tech="upv")[["tech", "sc_point_gid", "bin"]]
    ]
    for wind_type, dfin in windin.items():
        site_bin_map_list.append(
            dfin.assign(tech=f"wind-{wind_type}")[
                ["tech", "sc_point_gid", "bin"]
            ]
        )
    if use_geohydro_rev_sc:
        site_bin_map_list.append(
            geoin["geohydro"].assign(tech="geohydro_allkm")[
                ["tech", "sc_point_gid", "bin"]
            ]
        )
    if use_egs_rev_sc:
        site_bin_map_list.append(
            geoin["egs"].assign(tech="egs_allkm")[["tech", "sc_point_gid", "bin"]]
        )
    site_bin_map = pd.concat(site_bin_map_list, ignore_index=True)
    if write:
        site_bin_map.to_csv(os.path.join(inputs_case, "site_bin_map.csv"), index=False)

    return alloutm


# %% ===========================================================================
### --- PROCEDURE ---
### ===========================================================================

if __name__ == "__main__":
    ### Time the operation of this script
    tic = datetime.datetime.now()

    ### Parse arguments
    parser = argparse.ArgumentParser(description="Format and supply curves")
    parser.add_argument("reeds_path", help="path to ReEDS directory")
    parser.add_argument("inputs_case", help="path to inputs_case directory")

    args = parser.parse_args()
    reeds_path = args.reeds_path
    inputs_case = args.inputs_case

    # #%% Settings for testing
    #reeds_path = reeds.io.reeds_path
    #inputs_case = os.path.join(reeds_path,'runs','test_CA','inputs_case')
    #write = True
    #kwargs = {}

    #%% Set up logger
    log = reeds.log.makelog(
        scriptname=__file__,
        logpath=os.path.join(inputs_case,'..','gamslog.txt'),
    )

    # %% Run it
    print("Starting writesupplycurves.py")

    main(reeds_path=reeds_path, inputs_case=inputs_case)

    reeds.log.toc(
        tic=tic, year=0, process='input_processing/writesupplycurves.py',
        path=os.path.join(inputs_case,'..'))
    
    print('Finished writesupplycurves.py')
