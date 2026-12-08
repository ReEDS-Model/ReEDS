# First real-input candidate

## Baseline inspection

Both `Simple` and `ND_small` first solve in **2010**, with 2015 next. `reeds/inputs.py:101–110` derives `startyear` from the first `yearset` entry, `reeds/checks.py:15–19` requires 2010, and `copy_files.py:943–955` clips the modeled years to the start and end years. Setting `endyear=2030` would still start in 2010. A standalone post-market 2030 case would need explicitly reconstructed opening state and a distinct case definition before it could represent a sequential ReEDS solve. The 2010 solve requires the pre-market `DROPPED` and `EXCESS` balance terms and their penalties (`c_model.gms:1408–1439`, `d_objective.gms:325–326`), since both baseline cases set `GSw_StartMarkets=2027`.

| Item | Simple | ND_small |
| --- | --- | --- |
| First years | 2010, 2015, 2020, 2023 | 2010, 2015, 2020, 2025, 2030 |
| Geography resolved from zone hierarchy | `p52`, `p53` (z134 Kansas) | `ND_MISO`, `ND_SPP` (z90 North Dakota) |
| Candidate internal interface | `p52~~p53` | `ND_MISO~~ND_SPP` |
| Candidate crossing interface count | Nine | Four (`MN_N~~ND_MISO`, `MT_E~~ND_SPP`, `ND_MISO~~SD`, `ND_SPP~~SD`) |
| Representative blocks before special/seed handling | Up to 132 (33 days × 4 blocks) | Up to 264 (33 days × 8 blocks) |
| First-year scope to verify | Dispatch, RSC, hydro, transmission, storage and other default active terms | Dispatch, RSC, hydro, transmission and active default terms. `GSw_hydED=0` and `GSw_Storage=0` affect scope but raw stock is checked before classification. `GSw_StartCost=3` needs explicit handling. |

The counts come from `inputs/zones/{z90,z134}/interfaces_r.csv` and CSV switch overlays. Interface presence does not establish a positive flow bound. Both inherited cases select Canada mode `1`, hydrogen mode `2` and stress-period mode. `GSw_SkipRAyear` controls feedback invocation in `solve.py:81`, while the initial seeded stress periods come from temporal preprocessing and `2_temporal_params.gms:6–74`. Skipping feedback does not itself remove initial stress hours or their terms. Classify these switches and their resolved domains before fixing scope.

The raw EIA-NEMS generator database joined through z90 `county2zone.csv` shows active-date 2010 North Dakota stock before ReEDS masks. `ND_SPP` includes 510 MW of `hydED`, 3,206.2 MW across the two coal classes, 377.6 MW of onshore wind and several gas classes. `ND_MISO` includes 910.5 MW of onshore wind and 63.2 MW of `o-g-s`. These are raw summer-capacity sums for `StartYear < 2010 < RetireYear`. They do not include case-specific prescriptions, vintaging, reclassification, bans or retirement overrides. Dropping non-gas stock would materially change the starting fleet and needs explicit scope.

## Available sources and missing profiles

The workspace contains no `runs/` directory. Local sources include the z90 and z134 hierarchies/county mappings, national EIA-NEMS unit stock, plant and outage data, local fuel and financial tables, regional transmission metadata, and wind/PV supply-curve tables. The default dollar year is USD2004. `inputs/remote_files.csv` identifies the following remote profiles required by the original case selection. Both the profile path and its record-ID cache file under `inputs/remote/` were absent at inspection. The recorded Zenodo IDs identify expected sources, while upstream accessibility remains unverified.

| Filename | Registry record | Required by original selection |
| --- | --- | --- |
| `temperature_state.h5` | 19390491 | Both |
| `cf_upv_reference.h5` | 18826700 | Both |
| `cf_wind-ons_reference.h5` | 18827074 | Both |
| `cf_distpv_county.h5` | 18636038 | Both |
| `demand_EER2025_IRAlow.h5` | 18435264 | Both |
| `demand_historic.h5` | 18462671 | Both |
| `cf_wind-ofs_reference.h5` | 22771083 | Simple |

Use the registry MD5 values to verify the profile source and record SHA-256 of the consumed files and derived tables in the case manifest. Real load uses the selected model year and weather year, locally allocated to model zones and converted to busbar MW. `hourly_load.py` uses historic profiles and annual totals for early solve years and calibrates EER trajectories. Avoid substituting fabricated demand, resource traces, or capacity statistics for missing profiles. The original representative-period MILP uses PuLP with CBC (`timeseries.py:334–386`). If a case chooses the documented `bestfirst` mapper to avoid the MILP path, record the changed switch and validate the resulting period assignments, hours and residuals with the identical setting in any reference.

## Inputs and formulation needed for the first restricted run

| Work item | Minimum data and active source inventory |
| --- | --- |
| Case materialization | Freeze source, resolved switches, exact 2010 modeled year and 2012 weather profiles, geography and boundary ledger. Run only the necessary GAMS-free preprocessing stages once their imports and subprocesses are audited. `runreeds.py:949–962` orders financials, capacity, hourly load, transmission, representative periods and later `h5_to_gdx`. Consume neutral HDF5/CSV artifacts before GDX conversion. Audit `forecast.py` and `check_inputs.py` as separate GDX import paths. |
| Load and chronology | `set_h`, `set_szn`, `numhours`, `h_szn`, `load_allyear`, `cf_vre`, outage tables and `nexth` where needed. Preserve represented hours, sector/sector-load exclusions, scenario aggregation and stress seed policy. Extend the builder for pre-market slack sign and penalty, export slack MW and weighted MWh, independently recompute its cost, and freeze an acceptance ceiling before solving. |
| Existing and new capacity | Reuse `writecapdat.py` outputs for vintage eligibility, exogenous non-RSC/RSC capacities, prescriptions, heat rates, degradation and applicable lifetime assumptions. Determine `valcap`, `valinv`, `valgen`, `rsc_i`, `m_rscfeas`, `prescribed_build` and `retiretech` masks before constructing rows. If retaining renewable investments, port `INV_RSC`, `eq_rsc_inv_account`, `eq_rsc_INVlim` and `eq_cap_rsc` where active, including existing bin occupancy and rounded bin limits. |
| Operations and costs | Calibrate availability and CF from preprocessed profiles. Inventory `eq_dhyd_dispatch`, `eq_mingen_*`, `eq_ramping`, fuel and emissions, policy or credits where active. Compute fuel, fixed O&M, capex, financing, PV and temporal weights in USD2004. Verify whether intra-zone reinforcement decision/cost terms remain active. Removing RSC builds must preserve stock/class/CF mapping for operating renewables. |
| Geography and flows | For any retained internal interface, inventory routes, `trancap_init`, line type, directional losses, fixed versus investment capacities, `eq_CAPTRAN_ENERGY`, `eq_transmission_limit` and applicable grouped/interface-limit rows. Keep inbound delivered power and outbound sent power distinct. Declare removed cross-boundary links and exogenous Canadian transfer effects before solving. GIS adjacency is insufficient for deriving modeled interface MW. |
| Feedback and reports | Freeze whether stress seeds are omitted in the restricted case and verify the prepared hour inventory; make sure no stress/PRM rows survive an exclusion. Keep PRAS, subsequent-year feedback, and licensed exports separate. Require at least capacity, generation, load and slack by key, modeled hours and annual energy, objective decomposition, and flow and associated losses if relevant. |

## Two candidate choices

1. **Single-zone ND_SPP 2010 diagnostic.** Use the local vintaged 2010 stock, historical busbar load and matched renewable/VRE and outage profiles, with an explicitly islanded boundary, recorded external and Canadian exchanges excluded, and representative hours only. Retain wind and eligible non-RSC builds initially. Constrain or disable RSC builds in this scope while retaining existing renewable stock and its bins. Validate exactly how hydro, minimum generation, startup, policies and stress are supported or switched off. This is the quickest real-data transformation check and has a smaller row set when compared under identical temporal settings. Islanding a coal/wind-heavy zone can distort dispatch and slack, and evidence from this run cannot establish multizone or network behavior.
2. **Two-zone ND_small 2010 derivative with fixed internal transmission (recommended first representative case).** Use both z90 North Dakota zones, one audited internal AC interface if present in the 2010 source, no new transmission, no external routes, and an explicit representative-only case manifest. Keep historic stock, load, onshore wind and native pre-market slack. Start with verified restricted technology, policy and stress masks. Retain the internal transfer loss and independently verify both balances and flow bounds. The second zone exposes transfer/congestion and domain mapping errors and avoids diagnosing a boundary artifact solely through one island. It requires one extra formulation slice plus verification that removing the four external routes and Canada terms yields a case with acceptable slack. Leave standalone real-case success blocked if the eligible source interface, real profiles or acceptance evidence is missing.

Option 1 is useful as a data diagnostic on the way to Option 2. Both options are explicit restricted scenarios. Neither republishes or claims equivalence to the original `ND_small` case. `Simple` remains a later Kansas cross-check with more feature coverage and additional input needs.

## Gates and evidence

- Freeze the selected candidate before building it. Add exact active/excluded symbol-to-check mappings and provenance for every source table and generated file under M0.1, and expand the versioned data, balance, slack and flow contracts under M0.2. Record unit-aware M0.3 tolerances and numerical ceilings for slack, solve/build time and memory.
- Prove each added active component with M3 checks before M4. Verify both case materialization and candidate processes are GAMS-free, with no GDX dependency. Compute and store actual sparse row, column and nonzero counts rather than estimating size from the number of regions.
- Run independent M4.EXEC.CPU and M4.EXEC.GPU acceptance on the same immutable inputs and check cost, feasibility, results and resources. M4.PARITY requires matching reference artifacts or stays blocked. M5 and M6 still require multiyear/no-GAMS evidence and independent GPU reproduction for the required report.

Inspection used `rg`, `Get-Content` and Python standard-library CSV/file-existence checks on static case, zone, interface, stock and remote metadata. No remote data was fetched and no run or preprocessing stage was executed. Raw inventory and proposed restrictions require reconciliation with materialized prepared rows before a gate can pass.
