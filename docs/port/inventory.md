# M0 first-slice source inventory

This draft maps the single-region, one-year generation, capacity, load and objective slice to ReEDS source. The proposed slice starts from prepared analytical inputs with one operating scenario and a small set of representative time blocks. It covers existing non-retirable capacity and eligible new non-resource-supply-curve investment. Curtailable generation may use existing non-spur capacity when its resource accounting rows are inapplicable. This slice has no routes, reserve rows, stress hours or pre-market slack. It does not qualify either real-input case below for execution. Test IDs are proposed mappings for the independent fixtures, not implemented tests or gate verdicts.

## Source-to-test map

Line numbers refer to source baseline `34b7a3e8`. Model rows belong to the first model slice, prepared-input transformations to the data slice, and expected values and comparisons to QA.

| ID | ReEDS source | Slice behavior and intended check |
| --- | --- | --- |
| GEN-DOMAIN | `b_inputs.gms:1949–2215`, `4951–4956`, `5546–5557` | Use `valcap`, `valinv`, and `valgen` as separate sparse domains. Existing stock, technology and regional bans, vintage-year membership, first year, prescriptions, consumption status and forced retirement can mask different keys. Check an existing key that can generate but cannot invest, an ineligible vintage, a zero-availability active key, and an absent key. Ordered conditional writes preserve prior values when the guard is false. |
| GEN-EXISTING | `b_inputs.gms:1652–1654`, `1786–1823`; `e_solveprep.gms:88`; `c_model.gms:593–620` | Existing non-retirable capacity equals rounded exogenous MW times vintage degradation after the other active term masks are accounted for. Verify both factors and the initial-vintage row mask. An explicit zero active capacity is distinct from an absent domain key. |
| GEN-INVEST | `b_inputs.gms:2129–2150`, `2205–2215`; `c_model.gms:701–736`; `5_varfix.gms:27–48` | Eligible new non-retirable capacity accumulates vintage-matched investment weighted by origin-to-current-year degradation. Verify the same-year eligible investment coefficient and exclusion of ineligible vintage keys in the first slice. Test prior-year fixed decisions separately with the sequential state slice. Exclude active prescriptions, refurbishment and upgrade terms from this first fixture. |
| GEN-AVAIL | `2_temporal_params.gms:378–411`, `911–927`; `c_model.gms:1195–1241` | Dispatchable non-hydro MW limit is availability times vintage derating times the seasonal adjustment times capacity. Availability uses the product of forced and scheduled survival fractions. Keep zero availability as a valid coefficient on an active row. Check the generation bound, 3-decimal prepared availability and seasonal adjustment, and row sense. |
| GEN-CF | `b_inputs.gms:3784–3793`; `2_temporal_params.gms:510–526`; `c_model.gms:1195–1241`, `1265–1277` | Aggregate adjusted capacity factors across mapped resource classes `i_c`. Apply vintage feasibility and the strict `<0.01` cutoff before 3-decimal rounding. Check the cutoff edge and preserve the distinction between a curtailable inequality and an equality for `nondispatch(i)`. The temporal routine zeroes existing CF technology stock if all modeled CFs vanish. |
| GEN-LOAD | `2_temporal_params.gms:751–801`, `917–919`; `c_model.gms:350–408`, `1408–1439` | The static busbar demand parameter is a rounded MW value assembled from temporal `load_allyear.csv` data, with additional terms gated in both demand and balance. Under the slice masks the `LOAD` fixing and generation-balance rows reduce to `LOAD = load_exog_static` and `sum(GEN) = LOAD`. Check each time block and a capacity shortage that is infeasible with the `DROPPED` and `EXCESS` terms disabled. Preserve row identity for future dual validation. |
| GEN-COST | `b_inputs.gms:3486–3692`; `e_solveprep.gms:55–88`, `127–128`, `223–226`; `2_financials.gms:140–148`; `d_objective.gms:26–56`, `163–189`, `233–265` | Spread capex using `cost_cap_fin_mult` and `pvf_capital`. Multiply dispatch MW by `hours` for MWh and apply VOM and fuel per MWh, then apply `pvf_onm`. FOM applies to CAP without hourly weighting. For `GSw_GasCurve=2` the gas term also uses `gasprice_adj_r`. The top-level `cost_scale` and scenario weights apply at the objective aggregation, with investment outside scenario weighting. Check an independent weighted objective with non-unit hours, scales, and fixed-capacity costs. |
| GEN-MATRIX | `c_model.gms:13–42`; `e_solveprep.gms:7–16`, `91–93`; `5_varfix.gms:27–48` | CAP, INV and GEN use nonnegative domains. Prior-year `.fx` variables are substituted under `holdfixed=1`. If a backend eliminates fixed values, move their row contributions to the RHS and carry their objective contribution as an offset. Resource-supply-curve capacity is rounded **up** to 0.001 MW, unlike ordinary rounding of exogenous MW. That ceiling rule belongs to the later supply-curve slice. |

## Scope rejection cases

Early rejection can use resolved switches, domain membership and active term masks together. A switch value alone cannot prove whether every related term or row is present. Any unclassified active item blocks the analytical slice from being used on a real case.

| Proposed test ID | Excluded active behavior |
| --- | --- |
| GEN-REJECT-STATE | Multiple years or scenarios, PCM, intertemporal or window solve, prior-year investment, endogenous retirement, refurbishment, upgrades, prescriptions or upsizing. |
| GEN-REJECT-NETWORK | Active AC or DC routes, cross-boundary trade, offshore nodes, storage, hybrids, spur sites or resource-bin-linked investment. |
| GEN-REJECT-LOAD | Demand flexibility or siting, production or compressor loads, EV modes, FINITO, stress periods or pre-market/PCM dropped and excess load. |
| GEN-REJECT-DISPATCH | Hydro energy or dispatch restrictions, reserves, minimum loading or CF, startup costs, flexible CCS or standalone supply constraints such as a binding PRM row. |
| GEN-REJECT-COST | Gas curve modes other than static pricing, other market feedback, active emission or policy constraints, premiums, tax credits or cost terms beyond the frozen cost subset. |

## Existing real-input candidates

CSV inspection resolved `cases_test.csv` case cells, then its `Default Value`, then `cases.csv` defaults. This matches the fallback in `reeds/inputs.py:137–211` and launcher entry in `runreeds.py:522`. This static resolution precedes intermediate switches, region mapping, temporal preprocessing and technology availability checks.

| Item | Simple | ND_small |
| --- | --- | --- |
| Geography and zone set | `st/KS`, `z134` | `st/ND`, `z90` |
| Sequential years | `2010_2015_2020..2050..3`, ends 2035 | `2010..2050..5`, ends 2030 |
| Vintage configuration | `ivt_suffix=default`, `numhintage=6` | `ivt_suffix=small`, `numhintage=1` |
| Temporal aggregation | `day`, 33 clusters, 6-hour representative and stress chunks | `day`, 33 clusters, 3-hour representative and stress chunks |
| Shared controls | H2 `2`, Canada `1`, GasCurve `2`, AnnualCap `0`, PRM_CapCredit `0`, OpRes `0`, StartMarkets `2027` | Same resolved values |
| Feature differences | Storage, upgrades, refurbishment, battery mandate, minimum CF and state RPS enabled. Retirement `5`, startup cost `0` | Those features disabled. Retirement `0`, startup cost `3`, SkipRAyear `2030` |

ND_small is a candidate for narrower technology coverage. Simple can exercise more generation and storage behavior. A final choice requires the exact solve year, selected region and route boundary, active technology/vintage and temporal keys, and local availability and hashes of the selected input files. Count generated sparse keys, rows and coefficients before choosing based on expected size. State boundaries, Canadian transfers, H2 network activity, resource adequacy behavior and RSC activity cannot be determined from the case names. The analytical first slice leaves these as separate inventory work.

## Evidence and next check

Read-only evidence consists of source inspection with `rg -n`, line-range reads with `Get-Content`, and a Python standard-library `csv.DictReader` overlay calculation. No reference exports or prepared temporal inputs were generated. Before a scoped M0.1 verdict, freeze the scenario and input hashes, reconcile the proposed IDs with actual fixture/check IDs and enumerate every active domain, row, bound and cost term from the frozen selections. Independent review is pending.
