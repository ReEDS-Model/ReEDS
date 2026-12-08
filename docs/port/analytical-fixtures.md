# First-slice analytical fixtures

M0.3 proposal by GoAppGo QA. Expected results were derived below from the fixture equations. Freeze fixture encodings, thresholds, runtime settings, and status conventions after the first-slice contracts are reviewed. The reference GAMS path and solver adapters have yet to run these fixtures.

## Shared conventions

Use one region, one solve year, and a single operational scenario with probability one. Table columns follow chronological period order. Load and generation are in MW, period weights are in hours, and costs use synthetic USD in one common dollar year. Operating costs have a present-value multiplier of one. Investment and fixed operating cost inputs are already prepared effective costs in USD/MW for the modeled period. Available power is effective availability times capacity. Keep the load equation `LOAD = demand` and the supply-demand equation `sum(GEN) - LOAD = 0` as separate rows. Curtailable generation may be below available power. Bounds and sparse eligibility apply before solving. The fixture scope fixes dropped and excess load at zero and excludes transmission, storage, reserves, and other services and cost terms.

Use nonnegative CAP, INV, and GEN domains with zero lower bounds. Existing capacity is fixed, and eligible new capacity equals current investment when no capacity carries into the year. Model distinct vintage keys even when technology labels agree. A column omitted by sparse eligibility must remain absent. Fixing eligible existing capacity may change exported matrix dimensions through substitution, so compare the canonical named formulation before solver presolve.

Let unscaled objective be fixed offset plus investment, fixed operating, and weighted dispatch costs. Let the scaled solver objective be that value times the positive objective scale. An adapter may normalize its native objective at the boundary. Compare the exposed values with their declared conventions and check offset handling with F-GEN-01.

## F-GEN-01 — Fixed capacity, derating, and investment

Both assets belong to the gas technology and have distinct vintages.

| Input | p1 | p2 | p3 |
|---|---:|---:|---:|
| Period hours | 2 | 3 | 1 |
| Demand MW | 3 | 7 | 0 |
| Existing availability | 0.5 | 1 | 1 |
| New availability | 1 | 1 | 1 |

Existing capacity is 4 MW with no eligible investment column. Existing dispatch costs 5 USD/MWh. The new vintage begins with zero capacity, can invest up to 6 MW at 20 USD/MW, and dispatches at 11 USD/MWh. Both vintages have zero fixed operating cost. Use an objective offset of 13 USD and scale of 0.5.

| Expected quantity | p1 | p2 | p3 |
|---|---:|---:|---:|
| Existing available MW | 2 | 4 | 4 |
| Existing generation MW | 2 | 4 | 0 |
| New generation MW | 1 | 3 | 0 |
| Weighted total MWh | 6 | 21 | 0 |

The p2 balance requires at least 3 MW of new capacity. The strictly cheaper existing vintage dispatches first, and positive investment cost makes 3 MW optimal. Weighted existing and new energy is 16 and 11 MWh respectively. Investment costs 60 USD and operations cost `16 × 5 + 11 × 11 = 201 USD`. Expected unscaled objective is 274 USD, and expected scaled objective is 137. Expected status is optimal.

F-GEN-01-P1 and F-GEN-01-P2 increase demand by 0.25 MW in the named period in separate runs, changing only the `LOAD = demand` RHS. P1 uses spare new capacity and adds `0.25 × 2 × 11 = 5.5 USD`, yielding scaled objective 139.75. P2 adds 0.25 MW of investment and 0.75 MWh of operations, adding `0.25 × 20 + 0.75 × 11 = 13.25 USD`, yielding scaled objective 143.625. The scaled load-row RHS sensitivities are 11 and 26.5. Canonical unscaled sensitivities are 22 and 53 USD/MW. Dividing these by hours gives the expected prices of 11 USD/MWh and 53/3 USD/MWh. Check sign and normalization when evaluating dual capability. The zero-demand period can be degenerate and has no unique dual oracle.

| Expected quantity | F-GEN-01-P1 | F-GEN-01-P2 |
|---|---:|---:|
| New generation by period MW | (1.25, 3, 0) | (1, 3.25, 0) |
| New investment and capacity MW | 3 | 3.25 |
| Weighted total energy by period MWh | (6.5, 21, 0) | (6, 21.75, 0) |
| Investment USD | 60 | 65 |
| Operations USD | 206.5 | 209.25 |
| Unscaled objective USD | 279.5 | 287.25 |
| Status | optimal | optimal |

Existing capacity and generation are the same as in F-GEN-01 for both perturbations.

F-GEN-01-B1 and F-GEN-01-B2 are checker-only perturbations of the canonical supply-demand RHS. Increase that row's RHS to 0.25 MW in p1 or p2 while retaining the original fixed load RHS. Since `sum(GEN) = LOAD + 0.25` in the modified row, dispatch, investment and cost oracles match the corresponding P1 or P2 case. The load primal and its weighted energy remain at the base values, and weighted generation increases by 0.5 MWh or 0.75 MWh in the modified period. The scaled and unscaled balance-row sensitivities equal their corresponding load-row sensitivities with this row orientation. Verify each named row separately.

## F-GEN-02 — Curtailable generation with a zero-profile period

Wind has 4 MW of existing capacity with zero variable cost and 3 USD/MW fixed operating cost. Gas has 5 MW of existing capacity with full availability, 8 USD/MWh variable operating cost and 2 USD/MW fixed operating cost. No vintage can invest. Objective scale is one and fixed offset is zero.

| Quantity | p1 | p2 | p3 |
|---|---:|---:|---:|
| Period hours | 1 | 4 | 2 |
| Demand MW | 5 | 1 | 3 |
| Wind profile | 0.5 | 1 | 0 |
| Wind available MW | 2 | 4 | 0 |
| Expected wind generation MW | 2 | 1 | 0 |
| Expected gas generation MW | 3 | 0 | 3 |
| Expected weighted demand MWh | 5 | 4 | 6 |

Wind displaces strictly more expensive gas up to demand or availability. Thus p2 curtails 3 MW, p3 has zero wind generation, and gas supplies 9 MWh. Investment cost is zero. Dispatch costs 72 USD, and fixed operating cost is `4 × 3 + 5 × 2 = 22 USD`, paid once for the modeled period. Expected operations and scaled/unscaled objective are 94 USD. Expected status is optimal. Check the p3 balance and that zero available wind prevents dispatch, even with a zero wind profile coefficient.

## Negative cases

| ID | One change from F-GEN-01 | Exact expectation |
|---|---|---|
| F-GEN-03 | Reduce the new investment upper bound from 6 to 2.5 MW | Valid model, infeasible. The p2 maximum is 6.5 MW against 7 MW load. No success result with accepted primals or objective. |
| F-GEN-04 | Duplicate the p2 demand key with a different value | Reject duplicate semantic keys before model construction. |
| F-GEN-05 | Omit the p2 demand record | Reject a missing required semantic key before model construction. |
| F-GEN-06 | Supply NaN for p2 demand | Reject a nonfinite input before model construction. |
| F-GEN-07 | Supply an investment bound for the ineligible existing vintage | Reject an out-of-domain key before model construction. |

For every valid solve assert exact expected status, row senses, semantic keys and unit labels after canonicalization. For the optimal cases independently reconstruct both kinds of load and balance row, every capacity and investment linkage, and every bound from the specified input and returned primal values. Recompute investment, fixed operating, and dispatch costs separately, then compose both objective conventions. Check exact statuses and presence/absence of accepted data on infeasibility before any numeric comparison. For validation negatives assert rejection phase and diagnostic category.

## Proposed tolerance table v0.1

This CSV block provides machine-readable threshold proposals. The absolute and relative comparison uses the inequality in plans.md. Residual comparisons use target zero after dividing each row by its fixed scale. For load and balance rows use max(1 MW, absolute fixture demand plus absolute balance RHS). For capacity and investment linkage rows use max(1 MW, largest declared capacity or investment bound in that row). For bounds use max(1 MW, absolute applicable finite bound) and check each side separately. Unit floors keep zero-valued targets verifiable. All scales use fixture inputs and never the returned values.

Proposed precision profile `cpu64_1e-7` is float64 with requested feasibility and optimality settings no looser than 1e-7. Resolve and capture the actual option names, solver method and effective settings at M1.CPU. Proposed GPU settings and thresholds require separate calibration before evaluation. No actual runtime settings have been verified. The fixture uses small exact binary fractions where possible and modest magnitudes, so these initial budgets allow tolerance propagation while remaining much smaller than the deliberate 0.25 MW demand perturbation and the 0.5 MW infeasibility gap.

```csv
version,quantity,unit,atol,rtol,scaling,fixture_ids,precision_profile,rationale
0.1,prepared_numeric_input,declared_unit,0,0,identity,F-GEN-01|F-GEN-02|F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Fixture literals are exact in binary64.
0.1,primal,MW,0.000001,0.0000001,identity,F-GEN-01|F-GEN-02|F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Ten times the proposed feasibility target plus relative allowance.
0.1,weighted_energy,MWh,0.00001,0.0000001,identity,F-GEN-01|F-GEN-02|F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Allows propagation of MW error across the weighted periods.
0.1,normalized_row_and_bound_residual,1,0.000001,0,fixture_row_or_bound_scale,F-GEN-01|F-GEN-02|F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Ten times the proposed feasibility target after dividing by the declared fixture scale.
0.1,unscaled_objective_and_cost_components,USD,0.0001,0.0000001,identity,F-GEN-01|F-GEN-02|F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Allows propagated power error under the largest hour-weighted cost.
0.1,scaled_objective,scaled_USD,0.0001,0.0000001,identity,F-GEN-01|F-GEN-02|F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Accommodates the largest fixture objective at the declared scale.
0.1,scaled_marginal,scaled_USD_per_MW,0.001,0.000001,identity,F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Allows two scaled objective errors divided by 0.25 MW.
0.1,unscaled_marginal,USD_per_MW,0.002,0.000001,identity,F-GEN-01-P1|F-GEN-01-P2|F-GEN-01-B1|F-GEN-01-B2,cpu64_1e-7,Allows scaled marginal error amplified by the reciprocal objective scale.
0.1,energy_marginal,USD_per_MWh,0.001,0.000001,identity,F-GEN-01-P1|F-GEN-01-P2,cpu64_1e-7,Allows unscaled marginal error divided by the smallest tested hour weight.
```

Source anchors for inventory reconciliation are `eq_capacity_limit` and `eq_supply_demand_balance` in `reeds/core/setup/c_model.gms`, and `eq_ObjFn`, `eq_ObjFn_inv`, and the hourly objective terms in `reeds/core/setup/d_objective.gms`. These fixtures use prepared inputs. Separate source-mapping checks must validate how actual ReEDS inputs become those coefficients and which rows apply.
