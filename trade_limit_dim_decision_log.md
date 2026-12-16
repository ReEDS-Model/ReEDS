# Decision log: ReEDS trade limit and ReEDS-DIM interchange

Branch `mv/trade-limit`. Nothing is committed. Entries are in the order they were made.
"User" marks a decision Max made. "Claude" marks a choice made without asking, during the
overnight run of 2026-12-07 to 2026-12-08, which Max should review.

## Decisions made by the user before the overnight run

| # | Decision | Source |
|---|---|---|
| U1 | Historical trade comes from the online EIA-930 files and EIA SEDS. | User |
| U2 | Two layers: a regional pair layer first, a state SEDS layer later as a second switch. | User |
| U3 | AC flows only. DC is handled elsewhere in the methods. | User |
| U4 | The limit is at transreg level, kept as a switch. | User |
| U5 | BA-to-transreg mapping approved as drafted, with rows marked `test_later` for future testing. | User |
| U6 | Where the two BAs disagree, average both reports. | User |
| U7 | For pairs involving PJM, use only the neighbour's report. | User |
| U8 | In hours where only one BA reported, use that single report. | User |
| U9 | Keep 2016 for the CAISO boundaries although 40-45% of the flow rests on one report. | User |
| U10 | Build the transreg trade file from all 13 boundaries for 2016-2025 with no pair-years failed. | User |
| U11 | Band is an absolute amount in MWh, not a percentage. | User |
| U12 | Reference for a solve year is the rolling mean of history over the solve step (2016-2020, 2017-2021, ...). | User |
| U13 | Band is the largest change between consecutive rolling means, with no scaling by step length. | User |
| U14 | After the historical years, the reference is the previous solve year's modeled trade. | User |
| U15 | A boundary in the run with no history gets no trade limit; only the existing ITL limits apply. | User |
| U16 | The state layer waits until the regional layer is tested. | User |
| U17 | Default penalty is 34.6 2004$/MWh. It prices divergence from agreed flows and sits on top of hurdle rates. | User |
| U18 | Archiving of workflow files: git only. | User |
| U19 | ReEDS run transmission outputs (tran_out, tran_cap_energy) are not CEII. | User |
| U20 | DIM builds are fixed per zone in the next ReEDS solve. | User |
| U21 | Order inside an iteration: DIM first, then PRAS on the ReEDS fleet with DIM decisions fixed; one shared iteration counter. | User |
| U22 | The driver lives inside ReEDS. DIM-v2 does the solve. DIM-Make prepares nodal cases. | User |
| U23 | Use the `reeds` conda environment for test runs. | User |

## Choices made by Claude during the overnight run

| # | Choice | Why | Reversible by |
|---|---|---|---|
| C1 | Trade-limit quantities are in GWh inside ReEDS (inputs, equations, slack, reports). | `write_to_inputs_h5` stores float32, which loses precision on values near 4e7 MWh. | Changing the `/ 1000` factors and units strings. |
| C2 | The trade regions are a new set `tradereg` with map `r_tradereg`, written by input processing from the hierarchy column named in `GSw_TradeLimitLevel`. | Keeps the GAMS equations independent of the level. | n/a |
| C3 | `trade_hist_transreg.csv` is read straight from `inputs/transmission/`, not registered in `runfiles.csv`. | Same pattern as `get_hurdle_rates`. | Adding a runfiles row. |
| C4 | Boundaries with history but no AC route in the run are not limited (ERCOT-SPP, NorthernGrid-SPP, SPP-WestConnect are DC ties). | Follows U3. | n/a |
| C5 | A solve year whose rolling window starts before the first historical year gets no limit. | No reference exists under U12. | n/a |
| C6 | A solve step that leaves fewer than two rolling means raises an error. | The band is undefined under U13. | n/a |
| C7 | The lower limit is floored at zero. | Flow cannot be negative. | n/a |
| C8 | Test case file `cases_tradelimit.csv` added at the repo root; `cases_test.csv` not touched. | `cases_test.csv` has uncommitted edits of Max's. | Delete the file. |
| C9 | I will not run DIM or open DIM case, system or run folders tonight. | Running DIM reads the nodal network files, which the CEII rule gates. | Max running it. |
| C10 | DIM capacity is fixed in ReEDS by tech group and zone (`tg`, `r`), not by individual technology. | DIM tech names do not identify a ReEDS resource class or vintage; `reeds_tech_names.csv` gives a ReEDS tech group (`queue_tg`) for each DIM tech. Gas-CC and Gas-CT therefore share one total. | A finer map from DIM tech to ReEDS `i`. |
| C11 | The fixed quantity is cumulative new capacity from `GSw_DIM_StartYear` through the solve year. | DIM solves one year from the existing fleet and nothing reads its `for_next_year/`, so its builds for year t are everything added since the existing fleet, not the increment since the last ReEDS solve year. NOT CONFIRMED with Max. If DIM builds less in a later year than ReEDS already fixed, the equality is infeasible. | Changing `eq_dim_cap_fix` to in-year investment. |
| C12 | Every tech group in the tech names file (except `none`) is fixed in every zone listed in `reeds_zones`, at zero when DIM built none. | U20: fix each zone. | Narrowing `dim_fix.csv`. |
| C13 | DIM transmission builds are not yet fixed in ReEDS. | A nodal line rating is not a ReEDS interface transfer capacity; summing ratings across a zone border would overstate it. Needs Max's method. | n/a |
| C14 | Battery energy capacity (MWh) from DIM is not passed back, only MW. | ReEDS battery techs carry duration differently; not resolved. | n/a |
| C15 | Iteration order inside one solve year: ReEDS solve n, then DIM, then PRAS, then ReEDS solve n+1 with DIM capacity fixed and any new stress periods. Iteration 0 of each year is not fixed. | U21. | n/a |
| C16 | When DIM has not converged but PRAS adds no stress periods, the stress folder is copied to the next iteration unchanged. | GAMS needs `stress{t}i{n+1}` to exist for the next solve. | n/a |
| C17 | Convergence needs both: largest change in DIM capacity for any tech group and zone <= `GSw_DIM_ConvergeMW` (default 50), and largest change in ReEDS annual net flow on any interface <= `GSw_DIM_ConvergeGWh` (default 100). | The defaults are placeholders of mine with no basis in data. | Two cells in `cases.csv`. |
| C18 | `GSw_DIM_IterateMax` default 3, `GSw_DIM_StartYear` default 2030. | Placeholders. | `cases.csv`. |
| C19 | All DIM installation details come from a YAML link file named by `GSw_DIM_LinkFile` (repo path, conda env, runner and its arguments, config template, run-folder pattern, trade script and its arguments, ReEDS zones, tech names file). Every key is required; none has a default. | Keeps machine paths and DIM runner choices out of ReEDS code. | n/a |
| C20 | ReEDS writes its flows and capacities for the solve year as `handoff/dim/{t}i{n}/outputs/tran_flow_rep_ann.csv` and `tran_out.csv`, in the same layout as the end-of-run ReEDS outputs. | DIM's existing `reeds_neighbour_trade.py` reads exactly those two files from a `--reeds-run` folder, so no DIM change is needed for trade quantities. | n/a |
| C21 | The driver writes one config per iteration into `DIM-v2/configs/reeds_link/`, copied from the template with `model_year` and `scope.neighbour_trade` replaced. | DIM requires the config path to be inside its repo. This is the only thing written into DIM-v2. | n/a |
| C22 | Prices are exported (hourly and annual mean energy price by zone, hurdle rates, trade-limit marginals) but DIM does not read them yet. | DIM takes one scalar departure price from `core_settings.csv`; per-neighbour prices need a DIM-v2 change, which I did not make because DIM-v2 has uncommitted work of Max's. | DIM-v2 change. |
| C23 | Nothing was changed in DIM-v2 or DIM-Make. | Both have large uncommitted changes. | n/a |

## Test results (2026-12-07, `reeds` conda environment)

Cases: seven Northeast states (ISONE, NYISO, PJM), z134, solve years 2010, 2015, 2020, 2025, 2030,
no stress iteration. Run folders `runs/v20261207_tl2_*`. The first batch (`runs/v20261207_tl_*`) failed
at compile because `trade_flow_ann` was read before being assigned; fixed by initialising it in `b_inputs.gms`.

**Trade limit, off against on**

- 2010 and 2015 are identical in both cases (no limit applies; objective equal to 7 digits).
- 2020, 2025 (historical reference) and 2030 (previous-year reference) are limited on all four directed pairs.
- No slack was used in any year. Marginals ranged from 0.1 to 22.7 2004$/MWh, under the 34.6 penalty.
- The 2030 reference equals the 2025 modeled trade exactly for all four pairs, so the roll-forward works.
- Objective rose by 0.26% (2020), 0.31% (2025) and 0.43% (2030).
- The objective reconstruction check in the report (`error_check z`) is -0.0005 with the limit on, 0.0001 off.

Modeled annual AC trade, GWh (limit off -> limit on, with the band in brackets):

| Direction | 2020 | 2025 | 2030 |
|---|---|---|---|
| ISONE to NYISO | 530 -> 476 [476-856] | 848 -> 1147 [1147-1527] | 13837 -> 1337 [957-1337] |
| NYISO to ISONE | 21387 -> 5263 [4558-5263] | 20597 -> 4681 [3976-4681] | 14110 -> 5034 [4328-5034] |
| NYISO to PJM | 189 -> 63 [30-63] | 0 -> 23 [0-23] | 10994 -> 39 [6-39] |
| PJM to NYISO | 17774 -> 8921 [8921-13041] | 26692 -> 17253 [15877-19997] | 9249 -> 15193 [15193-19313] |

The limit is a large change for this footprint: unconstrained ReEDS trades roughly two to four times the
historical volume on NYISO-ISONE, and in 2030 sends 11 TWh from NYISO to PJM against a history of under 0.1 TWh.

**Definition mismatch, measured (open item from the plan)**

The equation counts every zone-to-zone flow in its own direction. EIA-930 is hourly net per BA pair.
For ISONE-NYISO in the unconstrained 2030 solve, ISONE to NYISO is 13837 GWh as the equation counts it,
10008 GWh after netting each line, and 7182 GWh after netting the whole boundary each hour. With the
limit on, the three measures nearly agree (1337, 1337, 1120). So the limit also suppresses two-way flow
that EIA-930 would not have counted. An hourly-net upper limit can be written as an LP; an hourly-net
lower limit cannot. Not changed; this needs Max's decision.

**DIM exchange**

- Solve loop with `GSw_DIM=1`: years before `GSw_DIM_StartYear` ran through `solve.py` with one iteration each.
  In 2030 ReEDS solved, wrote `handoff/dim/reeds_to_dim_2030i0.gdx`, and stopped at the missing link file, as expected.
- Export (`reeds/dim/export.py`) ran on that file and wrote all outputs. Trade-limit values in the export match the report.
- Return path, tested without DIM: ReEDS's own 2030 new capacity by tech group and zone was written to
  `inputs_case/dim2030i1/` in the DIM file layout (154 fixed pairs, 52 non-zero), the stress folder was copied,
  and 2030 was re-solved as iteration 1. Result: optimal, 94 `eq_dim_cap_fix` rows, objective 268668132996.6993
  against 268668132996.6992 for the free solve.
- NOT tested: `reeds/dim/launch.py` (calls DIM), `reeds/dim/ingest.py` reading real DIM output, convergence
  over more than one DIM iteration, and PRAS after a DIM step.

## Independent review and fixes (2026-12-07, evening)

A separate reviewer (Patrick-style lens) read the whole diff. Blocking findings, all fixed in code:

| # | Finding | Fix | Verified by a run? |
|---|---|---|---|
| B1 | `dim_fix_year` / `dim_cap_new_year` are declared again when a second DIM year loads, which GAMS rejects on restart. | The load block in `3_solve_oneyear.gms` is wrapped in `$onMultiR` ... `$offMulti`. | See "Verification batch tl3" below. |
| B2 | `eq_dim_cap_fix` would also bind in PCM mode. | Added `$(not Sw_PCM)` to the equation condition. | Compiles; PCM not run. |
| B3 | Copying the stress folder to the next iteration failed if the target existed. | `shutil.copytree(..., dirs_exist_ok=True)`. | Yes (self-fix test). |
| B4 | Before `GSw_DIM_StartYear` the hand-off unload ran into a folder that did not exist, and GAMS only printed a warning. | `runreeds.py` creates `handoff/dim` at setup; the unload is gated on `%cur_year% >= Sw_DIM_StartYear`. | See tl3. |
| B5 | A bad DIM setup was only found after hours of solving. | `check_compatibility` in `runreeds.py` now stops at launch if: timetype is not `seq` with DIM or the trade limit on; the history file is missing; `GSw_DIM_LinkFile` is not an absolute existing file with all keys; MGA or ValStr is combined with DIM. | Dry run only. |
| B6 | With a sub-national run, a planning region that is only partly modeled was limited against its full historical trade. | `get_trade_limit` raises unless the new switch `GSw_TradeLimitPartialRegions=1` (default 0). It also raises if the limit is on but no boundary is inside the run. | Raise path not run; switch=1 path run. |

Other fixes from the review: convergence returned NaN on an empty frame (now 0.0 with the row count logged);
a warning is printed when the loop ends without convergence; an unused set was removed from the unload.

New choices made while fixing:

| # | Choice | Why | Needs |
|---|---|---|---|
| C24 | New switch `GSw_TradeLimitPartialRegions` (default 0). 1 means "apply the full-region historical band even though only part of the region is in the run". | The test region (7 north-east states) cuts PJM. Raising by default is the fail-loud choice; the switch lets the test run. | Max: confirm, or choose to scale / drop partial regions instead. |
| C25 | Penalty default `GSw_TradeLimitPenalty = 34.6` (2004$/MWh), from E3's $40 in 2010$. | User: hurdle rates already exist, the penalty prices departure from agreed flows, so use the high end. Confirmed ("34.6 is fine"). | n/a |
| C26 | The DIM loop test uses a link file whose `trade_script` does not exist, so the run stops at the first DIM launch before any DIM data is opened. | Keeps the CEII gate: no DIM system or case folder is read tonight. | n/a |
| C27 | `GSw_DIM` with `GSw_PRM_StressIterateMax=0` still goes through `solve.py`, with at least one iteration per year. | Otherwise the DIM step is never reached. | n/a |

| C28 | The ingest step raises if DIM capacity for a fixed (tech group, zone) is below what ReEDS built in earlier solve years since `GSw_DIM_StartYear`. ReEDS writes that earlier total as `dim_inv_cumulative_prev` in the hand-off file (exported as `reeds_inv_cumulative_previous.csv`). | Earlier years are frozen and investment cannot be negative, so the equality in `eq_dim_cap_fix` would be infeasible. A clear message before the solve is better than an infeasible LP after it. No tolerance is applied. | Max: is a stop right, or should the fix become "at least" in that case? |

Bugs found by the tl3 / st1 test batches and fixed:

- B6 fix was wrong as first written. It took "zones in the run" from `hierarchy_original.csv`, which is the
  full national list, so no region was ever seen as partly modeled and the stop could not fire. It now reads
  the original zones from the run's `inputs_case/county2zone.csv` (helper `get_zones_in_run`). Checked on the
  run folders: with the 7-state region the regional check now reports ISONE and PJM as partly modeled, and
  the state check stops with switch 0.
- `reeds/dim/launch.py` started DIM with the bare command `conda`, which Windows could not find from inside
  the ReEDS solve process (`FileNotFoundError`). It now uses the `CONDA_EXE` environment variable, which is
  set in any activated conda environment, and fails with `KeyError` if it is absent.
- B4 confirmed: in tl3 the years 2010-2020 wrote no hand-off file and no GDX warning; 2025 (start year) wrote
  `reeds_to_dim_2025i0.gdx` and the export ran inside the real solve loop.
- The `BoundsError ... hydund` lines from the resource adequacy step are also in the limit-off case and in
  the earlier batch, so they are not from this work.

Two-year capacity-fix test (run `v20261207_tl3_TradeLimitOnDIMexport`, DIM start year 2025, no DIM data opened;
"DIM capacity" is ReEDS's own cumulative new capacity written in the DIM return layout):

| Solve | Fixed pairs (non-zero) | Status | Objective |
|---|---|---|---|
| 2025 i0, free | - | optimal | 387546102987.5021 |
| 2025 i1, fixed | 154 (34) | optimal | 387546102987.5021 |
| 2030 i0, free | - | optimal | 268668132996.6992 |
| 2030 i1, fixed (second DIM year) | 154 (57) | optimal | 268668132996.6978 |

This verifies B1 (the second DIM year loads), the cumulative form of `eq_dim_cap_fix` over two years, the
resource adequacy step after a fixed solve (2025 i1), and C28 (passes on consistent data, raises when DIM
capacity is set to zero). The 2025 i0 solve and export ran inside the real `solve.py` loop; the later steps were
called by hand in the same order the loop uses, because the loop stops at the DIM launch.

State layer (second switch, built overnight, default off):

| # | Choice | Why | Needs |
|---|---|---|---|
| C29 | New switch `GSw_TradeLimitState`. It limits each state's annual **net imports** (all line types, imports after losses minus exports) to reference ± band, with priced slack both ways. | SEDS gives one net number per state, so a net limit is the only form the data supports. A net limit is linear in both directions, so both sides are real constraints (no `max{0, ...}` floor; the lower bound can be negative). | Max: confirm. |
| C30 | Input `inputs/transmission/trade_hist_st.csv` (st, t, net_import_mwh), built by `preprocessing/trade_limit/build_trade_hist_st.py` from the SEDS table. DC is added to MD; AK and HI are dropped. The script raises if the result does not match the ReEDS state list exactly or a state lacks a year. | In the ReEDS zone data the DC county (FIPS 11001) is in zone p123, whose state is MD. AK and HI are not ReEDS states. | Max: confirm the DC treatment. |
| C31 | Reference and band use the same code as the regional layer (rolling mean at the solve step; band = largest change between consecutive rolling means × `GSw_TradeLimitBandMult`; then previous solve year). SEDS ends in 2024, so with 5-year steps 2020 is the only historical year and 2025 already rolls forward from modeled 2020. | One rule for both layers. The shared code was moved into `get_trade_reference_and_band` and `check_every_year`. | n/a |
| C32 | The state layer shares `GSw_TradeLimitPenalty` and `GSw_TradeLimitBandMult` with the regional layer. | Fewer switches. | Max: separate switches wanted? |
| C33 | A state is limited only if every zone of every interconnection it touches is inside the run. Other states are listed in the log and not limited. If no state qualifies the run stops. `GSw_TradeLimitPartialRegions=1` limits all states in the run anyway. | A state at the edge of a sub-national run trades with zones that are not modeled, so its SEDS number does not describe the modeled quantity. I did not use zone adjacency because that would mean opening the `interfaces_*.csv` files, which I am treating as gated. Whole-interconnection is stricter than needed (RI and CT only touch modeled states in the test region) but needs no network data. | Max: fine, or use adjacency? |
| C34 | Canada/Mexico trade is not part of the state number on either side: SEDS net interstate flow excludes international trade, and ReEDS models Canadian imports outside `FLOW`. | Consistent definitions. | n/a |

Caveats for the state layer, not resolved: SEDS net interstate flow is a residual (sales + losses − generation
− international), so it carries every accounting error in those terms; the TX and WA series show jumps that
look like accounting artefacts rather than trade (WA: −24.0 TWh in 2022, +1.2 TWh in 2023); with aggregated zone sets whose zones span states,
`r_st` assigns the whole zone to one state. The regional and state limits can both be on; they are separate
constraints with separate slacks.

Verification batch tl3 (final regional code, same cases as tl2): limit-off and limit-on each reproduce tl2
exactly. `cap.csv` and `systemcost.csv` are byte-identical, the seven `trade_limit_*` outputs are identical,
and the cost check `error_check z` is unchanged (0.000108 off, -0.000549 on).

State layer test (batch st1, 7 north-east states, z134, `GSw_TradeLimitPartialRegions` effectively 1 in both
cases because they were launched before the zones-in-run fix; so every state is limited against its full
SEDS number even though MA, NY, NJ, PA and OH trade with states that are not modeled. This tests the
mechanics, not the realism):

- State only: all 35 state-years optimal; every limited state-year sits inside its band, most on an edge;
  no slack; marginals 0.2-3.1 $/MWh. The reference rolls forward correctly (2025 reference = modeled 2020
  net import, 2030 reference = modeled 2025). Objective +0.09 / +0.06 / +0.24 % against limit-off in
  2020 / 2025 / 2030. `error_check z` = 0.000109.
- Regional + state together: in 2020 the two historical references cannot both be met. Slack is used at
  exactly the penalty (34.6 $/MWh): CT 5,365 GWh below its lower limit, MA 2,066 GWh below, and
  NYISO→ISONE 2,653 GWh above its upper limit. From 2025 on, references roll forward and no slack is used.
  Objective +1.48 / +0.48 / +0.56 %. `error_check z` = -0.000547, so the state penalty is in the cost check.
- Reading: the EIA-930 boundary history and the SEDS state history disagree for this cut-out region in 2020.
  Part of that is the missing neighbours (NH, VT, ME for MA), so it is not yet evidence that the two data
  sets conflict nationally. A national test (batch `v20261207_nat1`, z54) was started to check that.

End-to-end loop test with the DIM stand-in (batch `v20261207_stub1`, see C35): the case ran from launch to
the final report with no manual step.

| Year | Iteration | Largest capacity change (MW) | Largest flow change (GWh) | Converged | Objective |
|---|---|---|---|---|---|
| 2025 | 0 | - | - | no (first pass) | 387546102987.5021 |
| 2025 | 1 | 0.0 | 0.0 | yes | 387546102987.5021 |
| 2030 | 0 | - | - | no (first pass) | 268668132996.6992 |
| 2030 | 1 | 0.0 | 3.2 | yes | 268668132996.6978 |

What this exercised for the first time: `launch.py` (conda start through `CONDA_EXE`, per-iteration config
written under the DIM repo path, run-folder discovery), `ingest.py` reading files in DIM's output layout,
the convergence file `handoff/dim/convergence.csv`, the copy of the stress folder to the next iteration,
resource adequacy after each DIM step, the stop on convergence, and the hand-over to the next solve year.
It also shows Q5 in practice: after the converged iteration the stand-in still ran once more and wrote
`dim2030i2`, which nothing uses. Still NOT tested: the real DIM runner and trade script, real bus and tech
names, a DIM result that differs from ReEDS, and non-convergence up to `GSw_DIM_IterateMax`.

National test, first attempt (batch `v20261207_nat1`, z54, end year 2030): both cases, including limit-off,
failed in `h5_to_gdx.py` before any solve. Cause is not from this work: `get_trancap_fut` moves a planned
line to "the next model year after its online year", and TransWest Express (2032) has none when the run
ends in 2030, so its year becomes empty. I did not change that code. The test was relaunched as
`v20261207_nat2` with end year 2035. Worth a separate fix or issue in ReEDS.

What I found in DIM-v2 code about Q1 (code only, no data opened): `dimv2/next_year.py` writes `mw_built` as the
capacity built in that one DIM solve, and nothing in DIM-v2 reads `for_next_year/`. So each DIM year starts
again from the published system, and `mw_built` for year t is "everything added on top of the published
system to serve year t". That matches the cumulative form of `eq_dim_cap_fix` only if the published DIM
system's fleet is the ReEDS fleet just before `GSw_DIM_StartYear`. Because DIM years are independent,
DIM can also build less in a later year than in an earlier one, which is the case C28 stops on.

| C35 | End-to-end loop test with a stand-in for DIM (batch `v20261207_stub1`). The stand-in lives only in the scratchpad (`stub_dim/`): a runner with DIM's command line (`--config`, `--name`) that reads ReEDS's own cumulative new capacity from the export and writes it back in DIM's output layout (one made-up bus name per zone, `for_next_year/built_units.csv`, `inputs_case/system/buses.csv` and `hierarchy.csv`). | It lets `solve.py` run the whole loop unattended: export, conda launch, config writing, run-folder discovery, ingest, convergence check, resource adequacy, next iteration, next year. No number is invented: the "DIM result" is ReEDS's own result, so the expected outcome is known (same objective, capacity change 0). It is not a test of DIM and says nothing about real DIM outputs. | n/a |

Open questions raised by the review, not decided:

- Q1 (most important). What does `mw_built` in DIM's `built_units.csv` mean across DIM model years: new in that
  year, or cumulative? `eq_dim_cap_fix` assumes the DIM number for year t is the total built from
  `GSw_DIM_StartYear` through t. If DIM reports per-year additions, the ingest must accumulate them. A hard
  equality can also be infeasible if DIM builds less than ReEDS already fixed in an earlier year.
- Q2. Re-running a case leaves old `dim{t}i{n}` folders; they must be removed by hand.
- Q4. The trade limit stays active in PCM mode. Intended?
- Q5. DIM also runs after the last ReEDS iteration of a year, and its result is then unused.
- Q6. The DIM run folder is found by name pattern; two cases run in parallel could pick each other's folder.
- Q8. EIA-930 interchange includes DC ties inside a boundary (Neptune, Hudson, Linden VFT for NYISO-PJM),
  the model constraint is AC only. Coverage of AC routes per boundary is not checked when the file is built.
- Q10. No entry in `cases_test.csv` exercises `GSw_TradeLimit` or `GSw_DIM` yet.

## National test (batch `v20261207_nat2`, z54 zones, 2010-2035, checked 2026-12-08 05:00)

Cases in `cases_tradelimit_nat.csv`: `NatOff` (both switches 0) and `NatBoth` (regional and state limit on).

- `NatOff` finished (303 outputs, `error_check z` = 0.000027). With the switches off the limit parameters
  are empty and only the two flow outputs are filled, as intended.
- `NatBoth` solved 2010, 2015 and 2020, then stopped at 00:24 in the 2020 resource adequacy step:
  `run_pras.jl` raised `OutOfMemoryError()`. Both national cases were running PRAS at the same moment.
  This is a memory problem from running the two cases side by side, not a trade-limit error.
  The mistake was mine: the two cases should have been launched one after the other.
- 05:03: `NatBoth` restarted from the failed step with `resume_from_ra2020.bat` (lines 248-353 of the
  case's own call script, written into the run folder). Based on `NatOff` it needs about 4.5 hours,
  so it is not expected to finish before 6:00. Later years are therefore NOT yet verified nationally.
- 2020 results below were read straight from the restart file `v20261207_nat2_NatBoth_2020i0.g00`
  (scratch job, nothing in the run folder changed).

Objective per solve year (model units):

| Year | NatOff | NatBoth | Change |
|---|---|---|---|
| 2010 | 5469318386492.31 | 5469318386492.31 | identical (no limit before 2016) |
| 2015 | 5982154780739.25 | 5982154780739.25 | identical |
| 2020 | 2549322019002.12 | 2693903153478.13 | +5.67 % |

2020, regional layer: 20 directed pairs limited (all 13 boundaries; CAISO->WestConnect and
CAISO->NorthernGrid have zero model flow). Slack used on 7 pairs, all at exactly 34.6 $/MWh:

| Pair | Reference GWh | Band GWh | Model flow GWh | Over GWh | Under GWh |
|---|---|---|---|---|---|
| MISO -> SERTP | 15636 | 1807 | 17773 | 331 | |
| MISO -> PJM | 119 | 82 | 1813 | 1613 | |
| WestConnect -> CAISO | 36076 | 2598 | 16637 | | 16841 |
| WestConnect -> NorthernGrid | 3704 | 1504 | 29384 | 24176 | |
| CAISO -> WestConnect | 524 | 170 | 0 | | 354 |
| CAISO -> NorthernGrid | 6977 | 1330 | 0 | | 5646 |
| NorthernGrid -> CAISO | 38901 | 3778 | 73372 | 30693 | |

The other 13 pairs sit inside the band with prices between 0 and 33.6 $/MWh.
Regional slack total: 79,655 GWh.

2020, state layer: all 48 states limited. Slack used by 11 states (all at 34.6 $/MWh):
over CA 52,580, OR 9,640, VT 4,099 GWh; under WA 26,399, NV 12,318, TN 11,998, DE 5,300, FL 4,879,
UT 2,560, CT 607 GWh. State slack total: 130,381 GWh. The other 37 states are inside the band,
most of them with a binding price between 20 and 32 $/MWh.

Total slack 210,036 GWh, about 7.3 billion 2004$ of penalty in 2020 (undiscounted).

What this shows, and what it does not:

- The code works at national scale: all boundaries and states are picked up, nothing is infeasible,
  2010/2015 are untouched.
- The slack is concentrated in the West. With z54 zones the zone-to-transreg membership is approximate
  (zones are close to states, the planning regions are not), so the model's WestConnect/NorthernGrid/CAISO
  boundaries are not the EIA-930 ones. The West numbers should not be read as a result until the
  case is run with the default zones. Not done tonight (run time).
- At 34.6 $/MWh the state layer binds almost everywhere in 2020 (37 of 48 states have a non-zero
  price). That is a much tighter picture than the 7-state test and is worth a look before the state
  layer is used: either the band from 2016-2024 year-on-year changes is too narrow for a 5-year
  solve step, or the model's unconstrained trade is far from SEDS.
- Q11 (new). Delaware has zero representative-period flow on all three of its lines in 2015 and 2020,
  in `NatOff` as well (rows missing in `tran_flow_rep_ann.csv` for those years only; stress-period
  flows exist). In `NatBoth` Delaware pays the penalty on 5,300 GWh rather than import. Cause not
  found; it predates the trade limit. Needs a look before trusting the state layer for DE.
  Checked in the 2020 restart file: the six DE routes exist, `CAPTRAN_ENERGY` is 462-2902 MW and
  `FLOW.up` is not fixed to zero in representative hours, yet every representative-hour `FLOW.l`
  is zero. So another equation is holding these flows at zero, not a missing route or a bound.

### National run completed (checked 2026-12-08 08:50)

The restarted `NatBoth` finished at 08:48: all six years solved, report written (302 outputs),
`error_check z` = 0.000046. No infeasibility in any year.

| Year | NatOff objective | NatBoth objective | Change |
|---|---|---|---|
| 2025 | 1678764383477.11 | 1785866809145.25 | +6.38 % |
| 2030 | 1581896717154.96 | 1609895171901.24 | +1.77 % |
| 2035 | 1672196046064.51 | 1689228897914.79 | +1.02 % |

| Year | Regional slack over / under GWh | Regional max price | State slack over / under GWh | State max price |
|---|---|---|---|---|
| 2020 | 56,813 / 22,842 | 34.6 | 66,319 / 64,063 | 34.6 |
| 2025 | 10,935 / 7,452 | 34.6 | 12,003 / 10,845 | 34.6 |
| 2030 | 0 / 0 | 25.2 | 0 / 0 | 16.3 |
| 2035 | 0 / 0 | 21.5 | 0 / 0 | 18.5 |

- Slack appears only in the years with a historical reference (2020, 2025). From 2030 the reference
  is the previous solve year's modelled trade and no slack is used, but the limits still bind:
  17 of 20 regional pairs and about 40 of 48 states carry a non-zero price in 2030 and 2035.
- 2025 slack above 1,000 GWh: NorthernGrid->CAISO 7,565 over, CAISO->NorthernGrid 6,491 under,
  SERTP->FRCC 1,584 over, WestConnect->CAISO 1,269 over; states CA 10,254 under, DE 8,107 over, OR 3,896 over.
  California flips from 52,580 over in 2020 to 10,254 under in 2025.
- The reference output has 19 regional rows in 2030 and 47 state rows in 2025 (20 and 48 in other years).
  Probably a reference of exactly zero dropped when the CSV is written; not checked.
- The z54 caveat for the West still applies to all of the above.

### Q11 resolved: Delaware zero flows come from its state carbon cap (2026-12-08)

Checked in the limit-off run `v20261207_nat2_NatOff`.

- `GSw_StateCap` is 1 by default and `state_cap.csv` (stock ReEDS input) holds caps for CA, DE and NJ,
  active from 2014. `eq_state_cap` counts a state's own CO2 plus its imports times the sending
  region's previous-solve-year emissions rate.
- Delaware's process CO2 is exactly at its cap: 5.12 Mt in 2015 and 4.48 Mt in 2020.
  Cap price: 21,892 / 21,920 / 29,079 $/t in 2015 / 2020 / 2025, then 5 $/t in 2030.
- Delaware drops load in those years (183, 174 and 43 representative hours); its load price is
  about 10,000 $/MWh against 18-28 $/MWh in MD, NJ and PA. Dropped load is allowed before
  `Sw_StartMarkets` (2027) at `cost_dropped_load`.
- The import reduced cost implies an import emissions rate of about 0.45 t/MWh, the same for all
  three neighbours (the rate is a regional average, `GSw_StateCO2ImportLevel`). Delaware's own
  gas combined cycle emits less per MWh than that, so the model fills the cap with its own gas,
  imports nothing, and drops the remaining load.
- So nothing is wrong with the routes or the trade limit. It is a stock ReEDS behaviour in
  historical years, where the model cannot build its way under the cap.
- Consequence for the state layer: Delaware's SEDS reference in 2020 is +6,186 GWh of net imports,
  which the cap makes worth about 10,000 $/MWh to avoid, so the 34.6 $/MWh penalty is always paid.
  California also has a cap with a five-figure price in 2015 and dropped load in CA_N and CA_S,
  so part of the West result may have the same origin; not separated out.
- Not checked: whether the same happens with the default zones.
- U25 (user, 2026-12-08): leave as is. States with a binding carbon cap stay in the state trade limit; no exemption.

## State band against unconstrained trade (2026-12-08, national z54, 2020 only)

Compared the 2020 state reference and band with the limit-off run's 2020 net imports (47 states; DE has no flow row).

| Measure | Median GWh |
|---|---|
| Band as built (largest change between consecutive rolling means) | 1,494 |
| Largest single year-on-year change, 2016-2024 | 5,593 |
| Full 2016-2024 range | 10,789 |
| Gap between unconstrained model trade and reference | 8,511 |

States whose unconstrained trade is inside: 1x band 4; 2x 6; 3x 10; 5x 21; largest year-on-year change 12; full range 27.
In 20 of 47 states the gap is larger than the whole 2016-2024 range, so for those the issue is the level
of model trade against SEDS, not the width of the band. No change made.

U24 (user, 2026-12-08): the bounds are meant to bind. That many states' unconstrained trade falls
outside the band is the reason the band is needed, not a reason to widen it or to anchor the
reference to model trade. The state layer keeps the SEDS reference and the band as built.

## DIM capacity exchange: user answers and code findings (2026-12-08)

User answers to the eight `mw_built` questions (U26-U33):

- U26 (Q1). Unsure what `mw_built` is measured against; read both repositories and make ReEDS ingest DIM's
  investment so that total capacity matches, with retirements adjusted as needed.
- U27 (Q2). The 2030 DIM system takes the prescribed builds and builds from there; a 2035 system then uses that built system.
- U28 (Q3). Coordinate the two baselines based on the ReEDS method.
- U29 (Q4). DIM years are linked: each year feeds the following year.
- U30 (Q5). DIM builds become existing once the previous iteration is ingested, so "DIM below earlier ReEDS builds" should not arise.
- U31 (Q6). Add retirements to the exchange.
- U32 (Q7). Keep the fix as an equality.
- U33 (Q8). Add storage energy so the two models match and are harmonised.

What the code says (code files only; no system, case or run data opened):

- DIM-Make builds the existing fleet from the ReEDS generator database (EIA-NEMS) plus EIA-860M, and
  writes prescribed projects as ReEDS database units starting between the base year and the model year
  (`build_reeds_projects.py::planned_units`). So both models start from the same unit database.
- DIM-v2, for one model year: existing fleet = published `generators.csv` minus exogenous retirements
  (`retire_year <= model_year`, ReEDS forced retirements, `unit_retirements.csv`; written to `retired_units.csv`).
  Eligible units can also retire endogenously (`RETIRE`, written to `retirements.csv` as `retired_mw`).
- Builds are in `generation_builds.csv` (`mw_built`, `mwh_built`): prescribed projects due by the model year are
  forced as a lower bound and so are part of `mw_built`, together with economic builds, refurbishments of
  retired units and upgrades (an upgrade removes its parent unit). Distributed PV and distributed batteries
  are written separately (`dpv_builds.csv`, `dbatt_builds.csv`).
- So `mw_built` in year t = everything added on top of the base-year published fleet, prescribed included.
- Nothing links DIM years: `for_next_year/` is written and never read, and `prepare_case` always starts from
  the published system. Answers U27/U29 therefore need a change in DIM-v2.
- ReEDS: storage (batteries, pumped hydro) is `noretire`, and which other techs can retire depends on
  `GSw_Retire` and `GSw_RetireYear`. A total-capacity equality can be infeasible where DIM retires
  something ReEDS is not allowed to retire.

Design proposed to the user; nothing implemented yet.

## DIM capacity exchange rebuilt around total capacity (2026-12-08)

User decisions on the proposed design (U34-U38):

- U34. Retirements: ReEDS retires storage on its scheduled lifetime and DIM should do the same. Where the two
  differ, DIM overrides the ReEDS constraint, but the systems and retirement rules should be harmonised so
  that this does not arise.
- U35. DIM carry-forward: previous builds become actual existing units of the next year's system ("make the system cleaner").
- U36. Reading of U28 confirmed: prescribed builds forced by planned year and counted as builds.
- U37. Reading of U33 confirmed: exchange storage MWh and fix it in ReEDS.
- U38. Distributed PV stays exogenous in ReEDS; DIM may adjust it. It is left out of the fix.

Built (ReEDS, uncommitted):

| ID | Change | Where |
|---|---|---|
| C36 | `eq_dim_cap_fix` now fixes total capacity: sum of `CAP` over the technologies of a tech group in a zone equals DIM's in-service capacity (kept existing plus built). Still an equality (U32). | `c_model.gms`, `b_inputs.gms` (`dim_cap_total`) |
| C37 | New `eq_dim_energy_fix`: sum of battery `CAP_ENERGY` in a zone equals DIM's in-service battery MWh. Pumped hydro energy is not in `CAP_ENERGY`, so it is not fixed. | `c_model.gms`, `b_inputs.gms` (`dim_energy_fix`, `dim_energy_total`) |
| C38 | Retirement override (U34): every technology of a fixed tech group in a fixed zone and year is made retirable (`retiretech = yes`), whatever `GSw_Retire` and `GSw_RetireYear` say, upgrade technologies excepted. Battery energy has no endogenous retirement in ReEDS, so it is not overridden. | `3_solve_oneyear.gms` |
| C39 | Hand-off file now carries ReEDS total capacity and battery energy by tech group and zone, the same without the current year's additions, and whether the group can be added to at all. `dim_inv_cumulative_prev` and the "DIM below earlier ReEDS builds" stop (C28) are removed (U30). | `7_dim_handoff.gms`, `dim/export.py` |
| C40 | Ingest reads DIM's `for_next_year/fleet_summary.csv` (tech, bus, status, mw, mwh), sums the in-service rows (`kept`, `built`) by tech group and zone, and writes `dim_fix.csv`, `dim_cap_total.csv`, `dim_energy_fix.csv`, `dim_energy_total.csv`. | `dim/ingest.py` |
| C41 | Ingest stops before the solve in three cases: DIM capacity above ReEDS capacity where ReEDS cannot add that group; DIM battery MWh below what ReEDS holds before this year's additions; DIM battery MWh above ReEDS where ReEDS cannot add batteries. | `dim/ingest.py` |
| C42 | Existing DIM units whose tech has no ReEDS tech group (`queue_tg` = none) are printed with their MW and not fixed. A built unit with no tech group still stops the run. NOT CONFIRMED with Max. | `dim/ingest.py` |

Built (DIM-v2, uncommitted, repository `C:/Users/MVANATTA/GitHub/DIM-v2`):

| ID | Change | Where |
|---|---|---|
| C43 | Each solve writes `existing_units.csv` (unit, tech, bus, treatment, MW, MWh, start and retire year). | `input_processing/run_core.py` |
| C44 | `for_next_year/fleet_summary.csv`: MW and MWh by tech, bus and status. Statuses: `kept`, `built`, `retired_scheduled`, `retired_endogenous`, `upgraded_away`. In service = `kept` + `built`. Written by both runners (`run_whole.py`, `run_county_steps.py`). | `dimv2/next_year.py`, `run_county_steps.py` |
| C45 | The county-steps path now also reports `mwh_built` (MW times duration, or the free energy decision where there is one), as the whole-system path already did. | `dimv2/next_year.py` |
| C46 | Unit test for the fleet summary; the existing county-plan test gained a duration column. DIM-v2 test suite: 117 passed. | `tests/test_dimv2.py` |

Not built: U35 (previous builds as real existing units in the next DIM year) and the scheduled-lifetime
retirement of DIM's own new builds, which only matters once builds carry forward. See the design note
given to the user; it needs access to a DIM system to build and test.

## DIM-v2 year-to-year carry-forward and full tech mapping (2026-12-08, afternoon)

User decisions:

- U39: "Yes, use Utah". The DIM-Make Utah system (`ut_years_v4`) and DIM-v2 runs on it are cleared to open and run. Other regions stay gated.
- U40: "all technologies should map between the two models". No DIM technology may be left out of the capacity exchange.
- U41: "o-g-s is oil gas steam which is mostly gas steam" and "gas is a larger superset of o-g-s". Oil-gas-steam belongs in the gas group on both sides.

What was found:

- ReEDS `tg_i('gas',i)` uses `gas(i)`, which does not contain `o-g-s`; `o-g-s` and `lfill-gas` are in no `tg` group at all. DIM mapped its o-g-s units to `gas`, so the equality compared DIM gas + o-g-s against ReEDS gas without o-g-s. This was a real mismatch in the fix as built this morning.
- DIM-v2 already follows the ReEDS retirement rules: endogenous retirement only for COAL, GAS, NUCLEAR, OGS, H2 techs (GSw_Retire 5), and existing units get RetireYear = start year + ReEDS lifetime. Storage therefore retires only on schedule in DIM, as in ReEDS (U34).

Choices made by Claude:

- C47: new ReEDS set `dimtg` = all of `tg` plus `lfill-gas`, with `dimtg_i` = `tg_i` plus `ogs(i)` in `gas` plus `lfill(i)` in `lfill-gas`. All DIM fix and hand-off symbols use `dimtg`. The stock `tg` set is untouched, so growth limits and interconnection queues are unaffected.
- C48: DIM-v2 `reeds_tech_names.csv` gets a column `reeds_group`. It equals `queue_tg` except `lfill-gas` -> `lfill-gas` and `others` -> `gas`. `ingest.py` reads `reeds_group` and raises if any tech has none. Replaces C42. **Needs confirmation:** DIM tech `others` (1 Utah unit) is sent to `gas` because DIM gives it o-g-s costs.
- C49: ReEDS groups that DIM has no technology for (csp, H2, dr_shed) are still not fixed in DIM zones. Open question below.
- C50: carry-forward is driven by one optional DIM-v2 config key, `previous_run` (absolute path of the earlier year's run folder). Each run writes three cumulative tables in `for_next_year/`: `carried_units.csv` (every unit DIM has built so far and still holds), `carried_removals.csv` (published units DIM retired or upgraded, with the share kept) and `carried_transmission.csv`. A 2040 run therefore reads only the 2035 run.
- C51: the next run applies them to its own copy of the system right after the case is prepared, before anything is read: built units are appended to `generators.csv` and `generator_limits.csv` as ordinary existing units (StartYear = build year, RetireYear = build year + ReEDS `maxage.csv` lifetime), get fuel price rows and a VRE profile column; removed units are dropped or scaled; reconductored lines get the rating uplift; new lines are added to `lines.csv`; built transmission candidates leave the candidate list; VRE site limits fall by the MW already built; built projects are disabled.
- C52: a carried unit keeps the candidate's own numbers. Winter rating = summer rating (the candidate had no seasonal derate). Fuel price next year follows the rule DIM used for the candidate (mean of existing units of that fuel in the zone, then island, then national). A thermal candidate with no fuel group gets zero-price rows, the convention the published fuel table already uses.
- C53: a new line takes the susceptance the model used for the candidate (the parent's), the candidate's rating, and the parent line's other columns.
- C54: not built, fail loudly: carrying refurbished or upgraded units, partly retired hydro, new lines parallel to an interface branch, transformer parents, joined (multi-region) cases.
- C55: not carried, and nothing warns: DIM's distributed PV and distributed battery builds (the next year takes dGen's exogenous DPV for that year), the per-bus build limit of generic candidates (a bus can receive the full limit again each year), and the production tax credit of a carried unit (existing units carry none in DIM).

- C56: ReEDS `launch.py` finds the DIM run of the latest earlier solve year (highest iteration of `inputs_case/dim{year}i{n}/dim_run.txt`) and writes it into the DIM config as `previous_run`. The first DIM year gets none. A config template that already sets `previous_run` is refused.

Tests so far:

- DIM-v2 test suite: 119 passed (two new tests: cumulative carried tables, lifetime ranges).
- Utah 2030 (`runs/UT/2030/whole/ut_2030_link1`, 227 s): 177.9 MW wind at one site, 3 new lines, 10 reconductored lines, 22 MW retired on schedule.
- Utah 2035 started from it (`runs/UT/2035/whole/ut_2035_link1`): the case reads cleanly and the base (existing system) solve runs with the 2030 wind unit as an existing unit (StartYear 2030, RetireYear 2060, dispatched, mean 56.5 MW), 898 lines (3 new), 13 fewer transmission candidates and the full wind site removed from the candidates. The 2035 investment solve was still running when this was written (21 % gap after 17 min; 2035 base has 3,615 MW of stress-day unserved peak against 978 MW in 2030, so it is a much larger build problem than 2030 with or without the link).
- Not yet tested: the ReEDS loop with `dimtg` and with a real DIM run; a carried thermal or storage unit (Utah 2030 built only wind); endogenous retirement carried forward (off in the Utah settings).

User answers (2026-12-08, afternoon):

- U42 (groups DIM has no technology for: csp, H2, dr_shed): "Add them if the base ReEDS run has them".
- U43 (DIM tech `others` -> `gas`): "sounds good".
- U44 (carry DIM's distributed PV and battery builds): "yes".
- U45 (per-bus limit of generic candidates): "yes for upper bound (for example if there is a maximum RE cap at a bus, then it is an absolute cap) Lower limit build is always the unit scale".

Choices made by Claude on those answers:

- C57 (U42): `ingest.py` now stops with an error when ReEDS holds capacity in a DIM zone in a group that no DIM technology maps to, and names the groups. It does not add units to DIM: that needs bus locations and unit data that neither model's hand-off carries, and inventing them is not allowed. **Open:** how such units should be sited in DIM when the check fires.
- C58 (U44): each run adds its distributed PV builds to a cumulative `carried_dpv.csv`; the next year adds them, bus by bus, to the dGen existing distributed PV of that year, so they run as fixed output and come off the rooftop room. Assumption: DIM's builds are on top of the dGen trajectory, not part of it. No retirement of carried distributed PV. Needs `dpv_existing 1`, otherwise an error.
- C59 (U44): distributed batteries are recorded in `carried_dbatt.csv`, but the next year stops with an error if any were built, because DIM has no existing-distributed-battery construct yet. `dbatt_invest` is 0 in the Utah settings.
- C60 (U45): MW that earlier years built from a generic candidate at a bus comes off that candidate's upper limit at that bus (continuous: `max_continuous_mw_per_bus`; discrete: `unit_size_mw x max_units`). The minimum build stays the catalogue value. A candidate with no room left for one minimum build is removed. The cap is per catalogue candidate and bus, as the catalogue defines it; there is no cap across technologies at a bus in the data.

Test results (2026-12-08, about 14:00):

- Utah three linked years, each from the previous run (`ut_2030_link2`, `ut_2035_link2`, `ut_2040_link2`; 2035 and 2040 at a 25 % MIP gap so they finish, about 200 s each):
  - 2030: 177.9 MW wind, 13 transmission builds.
  - 2035 from 2030: 16 gas-cc units (9,952 MW) and 6 solar sites (3,064 MW) on top; the 2030 wind unit is "kept".
  - 2040 from 2035: the 16 gas units run as existing units (mean 272 MW each in the base solve, fuel price "mean of 83 existing gas units in zone UT"), the per-bus limits of 16 generic candidates fall by 9,952 MW, 9 more solar sites (4,589 MW) are built, and 1,431 MW retires on schedule. Cumulative hand-off: 32 units, 17,783 MW, 43 transmission builds.
  - Utah 2035 at the normal 1 % gap did not close (21 % after 20 min) and was stopped. Not checked whether an unlinked 2035 is as slow.
- ReEDS loop test `v20261208_tot1` (code before `dimtg`):
  - `DIMtotalPerturb` stopped at the reachability check: the stub asked for 10 % more batteries in three zones where ReEDS cannot add batteries in 2025. Intended behaviour; the perturbation now scales gas only.
  - `DIMtotal` (stub returns ReEDS's own totals) went **infeasible** on the first re-solve, `eq_dim_cap_fix(pv,p126,2025)`, short by 0.4 MW.

- C61: cause and fix of that infeasibility. PV degrades linearly from its build year in `eq_cap_new_noret` (0.7 %/yr of the original size), but `eq_cap_new_retmo` degrades the previous solve year's capacity again, which compounds. For a vintage built over two solve periods the `retmo` ceiling is therefore slightly below the capacity ReEDS itself reports (173.16 against 173.30 MW for upv_1 new1 in p126). Stock ReEDS never meets this because PV is not retirable. Fix: new set `dim_retire(i,v,r,t)` marks capacity that is retirable only because of the DIM fix; `eq_cap_new_retmo` and `eq_cap_init_retmo` skip it, so it is bounded by `retub` alone. Consequence: for those technologies ReEDS may bring back capacity that an earlier DIM year removed, if a later DIM total is higher. **Needs review.**
- Side effect not yet examined: `retiretech` also appears in the FOM terms of `d_objective.gms` and `report.gms` (retire penalty, and whether FOM is charged on capacity or on investment), so switching it on for DIM-fixed technologies changes how their FOM is accounted.
- Rerun as `v20261208_tot2` with `dimtg`, `dim_retire` and the previous-run hand-off; results below when finished.

## Open items for the user

- The download script accepts a file when the server reports no size (22 of 23 files). Not yet approved.
- Hours are assigned to years by UTC.
- International BA pairs are left out of the trade limit.
- Whether AK, HI and DC stay in the SEDS table.
- Archiving of the literature review and its notes (outside git).
- Docstring and comment text: none has been written into any file. Proposals are collected at the end of this log.
- ReEDS sums flow per zone-to-zone line, EIA-930 is hourly net per BA pair, so ReEDS gross trade can exceed the EIA-930 definition for the same physical flows. Size not yet measured.
- The slack penalty is not yet included in the reported system cost breakdown in `report.gms`.

## Proposed docstrings and comments (not written into files)

- `eia930_transreg_stats.py::transreg_year_stats`: "Sum BA pair-year flows onto transreg boundaries, dropping pairs that are internal to a transreg or involve a foreign BA."
- `seds_state_net_trade.py::read_net_interstate_flow`: "Return SEDS net interstate electricity flow by state and year in MWh, positive for net flow into the state."
- `build_trade_hist_transreg.py::select_years`: "Keep the rows in the requested year range and raise if any boundary lacks a year in it."
- `transmission.py::get_trade_limit`: "Build the trade-limit sets, historical rolling-mean reference and band for each solve year."

Added 2026-12-08 (all still proposals, nothing written into files):

- `transmission.py::get_zones_in_run`: "Return the original zones present in this run, read from county2zone.csv, and raise if any is not in the national hierarchy."
- `transmission.py::get_trade_reference_and_band`: "Return the historical and roll-forward solve years, the rolling-mean reference per solve year and the band (largest change between consecutive rolling means times band_mult)."
- `transmission.py::check_every_year`: "Raise if any series in the history file is missing a year between its first and last year."
- `transmission.py::get_trade_limit_state`: "Build the state net-import limit inputs. A state is limited only if every zone of every interconnect it touches is in the run, unless GSw_TradeLimitPartialRegions is 1."
- `build_trade_hist_st.py::to_reeds_states`: "Map SEDS states onto ReEDS states: add DC to MD, drop AK and HI, and raise if the result does not match the ReEDS state list."
- `dim/export.py::read_handoff`: "Read the hand-off GDX symbols into tables and raise if a symbol is missing."
- `dim/export.py::net_flow_forward`: "Combine the two directions of each zone pair into one net flow in the alphabetical direction."
- `dim/export.py::mean_capacity_forward`: "Average the two directed capacities of each zone pair."
- `dim/export.py::annual_mean_price`: "Hour-weighted annual mean energy price per zone."
- `dim/export.py::trade_limit_table`: "One row per limited boundary with reference, band, flow and slack for the hand-off year."
- `dim/export.py::main`: "Write the ReEDS-to-DIM export folder for one year and iteration and return its path."
- `dim/ingest.py::new_capacity_by_group_and_zone`: "Sum DIM's built MW by ReEDS technology group and ReEDS zone, raising on any bus or technology that cannot be mapped."
- `dim/ingest.py::fixed_pairs`: "All technology group and zone pairs that ReEDS will fix, including pairs where DIM built nothing."
- `dim/ingest.py::check_not_below_earlier_years`: "Raise if DIM's cumulative capacity for a fixed pair is below what ReEDS already built in earlier solve years, since the fix would then be infeasible."
- `dim/ingest.py::largest_capacity_change` / `largest_flow_change`: "Largest absolute difference from the previous iteration, used for the convergence test."
- `dim/launch.py::run_in_dim_env`: "Run a command in the DIM conda environment using the conda executable named in CONDA_EXE."
- `dim/launch.py::main`: "Write the neighbour-trade file and config, run DIM for one year and return the new run folder."
- `dim/link.py::main`: "Export, run DIM, ingest and record convergence for one year and iteration; return True when both the capacity and flow changes are within tolerance."
- `dim/link.py::reuse_stress_periods`: "Copy the previous iteration's stress periods forward when a DIM iteration is not followed by PRAS."

Places where a comment seems warranted (text proposed, not written):

- `c_model.gms`, `eq_trade_st_limit_lower`: "No max{0, .} here: net imports can be negative, unlike the gross regional flows."
- `c_model.gms`, `eq_dim_cap_fix`: "Cumulative from Sw_DIM_StartYear so that the fix in a later year does not undo earlier DIM builds."
- `3_solve_oneyear.gms`, roll-forward block: "After the last historical year the reference is the previous solve year's modelled trade."
- `7_dim_handoff.gms`, `dim_inv_cumulative_prev`: "What ReEDS has already built since the DIM start year, used by ingest.py to stop before an infeasible fix."
- `transmission.py`, partial-region check: "hierarchy_original.csv is national, so run membership comes from county2zone.csv."
- `dim/launch.py`, `os.environ['CONDA_EXE']`: "Bare 'conda' is not on PATH from the solve process on Windows."

Wording written by convention that should be reviewed: the GAMS declaration strings for the new
parameters, variables and equations, and the `cases.csv` descriptions of the new switches.

### Results of `v20261208_tot2` (2026-12-08)

- `DIMtotal`: ran to the end. 2025 and 2030 each converged on iteration 1 (capacity change ~1e-11 MW, flow change ~1e-9 GWh), so the `dimtg` fix with `dim_retire` is feasible when DIM returns ReEDS's own totals. The 2030 DIM launches received the 2025i1 DIM run as `previous_run`; the 2025 launches received none.
- `DIMtotalPerturb` (stub gas x0.9): 2025 did not converge in 3 iterations (capacity change 2193, 1973, 1776 MW). This is expected from the stub, which scales whatever ReEDS reports by 0.9 every iteration. The case then stopped after the first 2030 solve at `check_reeds_groups_in_dim`: ReEDS holds 10.6 GW in group `h2` across 10 DIM zones and no DIM tech maps to `h2`. The main case holds no `h2` capacity in 2030. Cause of the h2 capacity not yet traced (in p122 it is 10% of gas + h2, which suggests gas units upgraded to hydrogen).
- Open: U42 says to add such technologies to DIM when the base ReEDS run has them; here they appear only once the fix has removed gas. How DIM should site them is still undecided.

### Hydrogen in DIM (2026-12-08, evening)

Traced the `h2` capacity in `v20261208_tot2_DIMtotalPerturb` 2030: 6,824 MW new `H2-CT`, plus 553 MW `Gas-CT_H2-CT` and 3,213 MW `Gas-CC_H2-CC` (gas units upgraded to hydrogen).

- U46: "add H2 to DIM as its own tech".
- U47: DIM's hydrogen fuel price comes from ReEDS's own marginal hydrogen price, passed in the hand-off.
- U48: gas-to-hydrogen conversions are added to DIM too (not only new h2-ct).
- U49: new h2-ct is sited and sized like gas-ct (gas-eligible buses, gas-ct-frame unit size), with ReEDS H2-CT cost rows, zero stack CO2, 55-year life, own group `h2`.

Plan proposed in chat; not implemented until confirmed.
- U50: hydrogen price passed as one annual average per zone, used for all 12 months.
- U51: a converted unit "start[s] new clock": start year = conversion year, retirement = conversion year + lifetime of the converted tech.
- U52: DIM's upgrade switch is turned on as is in linked runs (also offers CCS and scrubber retrofits; needs integer unit sizing).

#### Implemented (uncommitted in both repos)

DIM-v2:
- C62: techs `h2-ct` and `h2-cc` added to `reeds_tech_names.csv` (group `h2`), `atb_files.csv` (h2-combustion_ATB_2024), `maxage.csv` (55), `policy_eligibility.csv`, `cooling_map.csv`, `reeds_tech_colors.csv`. RPS and CES eligibility set to 1 because ReEDS puts H2-CT in the `RE` subset.
- C63: `upgrades.csv` gains column `to_fuel_group` and rows gas-ct -> h2-ct, gas-cc -> h2-cc. Conversion capex follows ReEDS: gas new-build capex x `cost_upgrade_gasct2h2ct` (0.33) or `cost_upgrade_gascc2h2cc` (0.28) from scalars.csv (new `scalar_x_atb:` cost source in `upgrade_capex`). This is not the "x 1.01" rule.
- C64: new `dim/hydrogen.py` reads `pcm/hydrogen_price.csv` (columns `r`, `usd2004_per_mmbtu`) and moves it to the run's dollar year. New config key `hydrogen_price` (absolute path) copies the file into the run before the previous year is applied.
- C65: no price file and any hydrogen candidate -> error. Price file present but no row for a zone -> that zone's hydrogen candidates and conversions are dropped with a flag (ReEDS has no hydrogen market in that year). A carried hydrogen unit without a price -> error.
- C66: conversion candidates now carry a fuel group (hydrogen, or the parent's). Side effect: a CCS retrofit's fuel use now counts under DIM's fuel caps, which it did not before.
- C67: new `h2-ct` candidates are limited to gas-eligible buses, like gas.
- C68: built conversions are carried to the next year (`upgrade` removed from the unsupported origins). The converted unit starts in the conversion year and retires after the converted tech's maxage (U51). Carried hydrogen units are priced at the next year's ReEDS hydrogen price.

ReEDS:
- C69: `7_dim_handoff.gms` exports `dim_h2_price(r)` in 2004$/MMBtu: hour-weighted annual mean of the `eq_h2_demand_regional` marginal (Sw_H2=2) or the national `eq_h2_demand` marginal (Sw_H2=1), times `h2_combustion_intensity`. `export.py` writes `hydrogen_price.csv`; `launch.py` sets `hydrogen_price` in the DIM config.

Not done / open:
- The new-build `h2-ct` candidate itself: DIM's candidate catalogue is built by DIM-Make (`tables/generation_candidate_catalog.csv`, per-state settings) and published with each system. Not touched; needs a decision.
- A zone whose hydrogen marginal is exactly zero has no row in the gdx, so DIM reads it as "no price" and drops hydrogen there.
- Carried CCS retrofits: capture rate of the carried unit not checked.
- No real DIM run with conversions on (Utah has no hydrogen price to use).

Tests: DIM-v2 full suite 119 passed after the code edits; `tests/test_dimv2.py` 26 passed with 4 new tests. ReEDS loop rerun as `v20261208_tot3`; results below when finished.

#### DIM-Make hydrogen candidate (2026-12-08)

- U53: "Yes, add it" (new-build h2-ct in DIM-Make's candidate catalogue).
- C70: row `h2-ct` added to `tables/generation_candidate_catalog.csv` (ReEDS H2-CT 2024 costs and heat rate in 2022 dollars; 419 MW unit and cycling class of gas-ct-frame; no start cost in the source, so the R2X h2-ct default applies), `tables/unit_limit_tech_map.csv` and `tables/candidate_cost_trajectory.csv`. Uncommitted.
- C71: the row is `enabled = 0`. The catalogue is shared by every state and a hydrogen candidate makes a DIM run stop without a hydrogen price file (U47), so enabling it would break every standalone run of a system published afterwards. Open: how to enable it per system.
- Utah was not republished; DIM-Make's gas-pipeline rule was not extended to fuel group h2 (DIM-v2 applies the gas-eligible flag to h2 itself).
- U54: "On for all states". Catalogue row `h2-ct` set to `enabled = 1` (replaces C71). Consequence accepted: a DIM run of any system published after this needs a hydrogen price file, or the state must list `h2-ct` in `exclude_candidates`.
- U55: "Yes, rebuild Utah" (clears a DIM-Make rebuild of the Utah system).
- C72: rebuild launched as `ut_years_v6` with new config `DIM-Make/configs/ut_years_v6_h2.yaml` (copy of `ut_years_v5_ipp.yaml` with only generation_candidates, years, validate, manifest and publish switched on; every earlier stage reuses the `ut_years_v5` builds). The candidates stage finished and its `generation_candidates.csv` has the `h2-ct` row. Note: `build_years.py` has uncommitted edits dated after `ut_years_v5` was built, so v6 also picks those up. Earlier DIM-v2 link tests in this log used `ut_years_v4`, not v5.
- Rebuild result (2026-12-08 19:19): `ut_years_v6` published to `DIM-Make/inputs/UT/ut_years_v6` in 61 min (years stage 60 min). `h2-ct` is in `system/generation_candidates.csv` and in every year's file (2025-2050), with capex following the ReEDS H2-CT trajectory (1,257 $/kW in 2025 to 1,002 $/kW in 2050, 2024 dollars). Validation: 0 blocking, 0 for review; open build questions unchanged at 175. Not checked: a DIM-v2 run on v6 (it has no hydrogen price for Utah, so a run that keeps `h2-ct` is expected to stop with the missing-price error).

#### Loop rerun `v20261208_tot3` results (2026-12-08)

- `DIMtotal`: ran to the end (outputs written). 2025 and 2030 both converged on iteration 1 (capacity change ~0 MW). `hydrogen_price.csv` was exported for every iteration and passed to the stub.
- `DIMtotalPerturb`: 2025 not converged after 3 iterations (expected, stub cuts gas by 10% each time). 2030 iteration 0 solved and group `h2` passed the group check. 2030 iteration 1 was infeasible ("Model did not solve to optimality"). Conflict set: load and supply-demand balance in p111-p115 on rep day `sy2009d016` hours 6 and 9, `eq_dim_cap_fix` for every group (gas at 0.9x, `h2` at 0), `eq_dim_energy_fix`, and the fixed import paths from p122. Reading (Claude): in `tot2` ReEDS made up the gas cut by building 10.6 GW of hydrogen turbines because `h2` was not a fixed group; now every group is fixed, so a returned fleet that cannot meet ReEDS load in its own hours leaves the model nothing to build. Stub artifact here, but the same stop would occur with a real DIM fleet that is short in ReEDS's hours. Open: user decision on what ReEDS should do in that case (stop as now, or something else).
- Hydrogen price finding: in 2025 the file has no rows (no hydrogen balance marginal). In 2030 iteration 0 prices are 3.5-9.5 2004$/MMBtu; in 2030 iteration 1 (`DIMtotal`, fleet fixed) they are negative in every zone (-1.3 to -52.7). Checked from the g00 files: in 2030 there is no hydrogen production, use, exogenous demand or electrolyzer capacity in either iteration, so the value is a shadow price on a balance with zero volume; with the fleet fixed it is not a usable price. Not yet reached DIM (the only launches after a fixed solve were in 2025, with empty files), but a non-converged year from 2030 on would hand DIM a negative hydrogen price. Open: user decision (Claude recommends handing DIM the iteration-0 price of the year for every DIM launch in that year).
- U56: "Yes, first solve". DIM gets the hydrogen price from iteration 0 of the year (fleet not yet fixed for that year) on every DIM launch in that year. `reeds/dim/launch.py` `main` now reads `handoff/dim/{t}i0/hydrogen_price.csv` instead of the current iteration's export. The per-iteration files are still written. Not rerun in the loop; path resolution checked against `v20261208_tot3_DIMtotal`.

#### DIM area inside a wider ReEDS region (2026-12-09)

- U57: "ReEDS should be able to resolve the rest of the country (or total bound outside of the DIM focus area) with the DIM region fixed." Already how the fix is scoped (only `reeds_zones` in the link file are fixed); the `tot3` infeasibility arose because the stub link listed all 14 modelled zones, leaving none free.
- U58: "Use Utah inside a wider western ReEDS region" as the test shape.
- C73: new stub test cases `DIMutah`, `DIMutahPerturb` in `cases_tradelimit_dimstub.csv`: `GSw_Region = st/UT.NV.ID.WY.CO.AZ` (17 zones; Claude's choice of Utah plus neighbours, New Mexico left out because its zone p47 is in the eastern interconnection), DIM zones p25 and p26 (Utah in z134). Stub runners gained a `--zones` filter so they return a fleet only for the DIM zones; new link files `dim_link_stub_ut.yaml`, `dim_link_stub_perturb_ut.yaml` in the scratchpad. Launched as batch `v20261209_ut1`.

#### Periods, requirements and load from ReEDS to DIM (2026-12-09)

- U59: "Since ReEDS may add stress periods through iteration, the hand-off should give DIM the rep and stress period data each time iteration".
- U60 (hourly data coverage): "DIM-Make should have the data required to supply this, otherwise the build should flag".
- U61 (stress-period requirements): "DIM should take the requirements from ReEDS unless otherwise specified (if a specific policy was highlighted for example)".
- U62: iteration cap must cover both the stress and DIM loops ("correct"); rep periods passed every time with ReEDS as the single source ("correct").
- U63 (load): "match the ReEDS zonal load (if needed scale the load in DIM to match)".
- Findings before planning (Claude, 2026-12-09): (a) `ut_years_v6` hourly load and VRE data cover weather years 2007-2013 and 2016-2023 (plus 2014 and 2024), i.e. every ReEDS weather year. (b) DIM-v2 already reads `period_szn.csv` and `stress_period_szn.csv` in the ReEDS column layout, but from the published system's year folder (DIM-Make's own selection: 4 rep periods, 3 stress periods for 2030), not from the hand-off. (c) DIM's adequacy treatment is the ReEDS one in form: load in stress hours times `1 + stress_prm`, with `stress_prm` a config setting (0.12 in existing configs), not taken from ReEDS. (d) DIM load = state hourly non-industrial load split by bus shares plus flat industrial/direct-use load by bus and month; a config-level load scale exists. (e) Utah published zone is `UT`; ReEDS has p25 and p26.
- Batch `v20261209_ut1` failed in input processing, before any solve: `h5_to_gdx.py` "Categorical categories cannot be null". Cause is in unmodified ReEDS code: `get_trancap_fut` in `reeds/input_processing/transmission.py` moves a planned line whose online year is not a model year to the next model year, and the planned 3,000 MW VSC line p24-p25 (online 2032) has no later model year when the run ends in 2030, so its year becomes NaN. Not fixed (outside this work; reported to the user).
- C74: to avoid it without touching that code, `DIMutah` and `DIMutahPerturb` now run to 2035 (`endyear 2035`, yearset with 2035). Relaunched as batch `v20261209_ut2`.
- U64: "please make sure that ReEDS is using the z90 or z54 resolution"; "z54 is best for this". Also "All good" to the period / reserve-margin / load hand-off plan.
- C75: `DIMutah` and `DIMutahPerturb` switched to `GSw_ZoneSet z54` (state zones; six zones UT, NV, ID, WY, CO, AZ; DIM zone `UT`, which is also the zone name in the published Utah system, so no bus-to-zone reassignment is needed). Batch `v20261209_ut2` (z134) stopped; relaunched as `v20261209_ut3`. The two Northeast stub cases stay on z134 (their link files list p-zones) and are not being rerun.
- C76 (ReEDS, uncommitted): `reeds/dim/export.py` writes two more files per iteration: `zone_load_h.csv` (r, h, MW for the solve year, from `inputs_case/rep/load_allyear.csv` and `stress{t}i{n}/load_allyear.csv`; this is the load ReEDS assigns to `load_exog` before the stress-period margin) and `prm.csv` (r, fraction, from `stress{t}i{n}/prm.csv`). `reeds/dim/launch.py` puts `reeds_handoff: {periods, zone_load, prm}` in the DIM config from the current iteration's export folder and refuses a template that sets it.
- C77 (DIM-v2, uncommitted): new optional config block `reeds_handoff`. `dimv2/reeds_handoff.py` (new): period files are taken from the hand-off instead of the published system; `stress_prm` is set from ReEDS's prm unless the config's `settings.stress_prm` is given (then the config wins, recorded in the run info); zones of one system must share one margin (NotImplementedError otherwise); needs `credit_hours: rep_stress`; not built for joined cases. `dim/reeds_load.py` (new) and `dim/core_inputs.py`: when the hand-off load is present, each zone's bus loads are scaled model step by model step so the zone total equals ReEDS's value for the matching timeslice (`<period>h<last hour of step>`), keeping the bus split; factors written to `pcm/reeds_load_scale.csv`; stops if ReEDS lacks a zone or step, or if a zone has ReEDS load but no DIM load. Scaling is at step level because DIM aggregates load like ReEDS (mean over rep steps, max over stress steps). Tests: 6 new in `tests/test_dimv2.py`; full suite 129 passed.
- C78 (DIM-Make, uncommitted): `dimmake/validate_build.py` new check `weather_year_coverage`: blocking finding if the build lacks hourly data for any year in ReEDS's `resource_adequacy_years` default; review finding if the build has no weather-year data at all. Utah `pcm_inputs` build 20261130T054800Z passes (no finding).
- C79 (ReEDS, uncommitted): iteration cap with DIM active is now `GSw_PRM_StressIterateMax + GSw_DIM_IterateMax + 1` (was the larger of the two), in `reeds/core/solve/solve.py`.
- C80: stub test case `DIMutahStress` added (as `DIMutah` with `GSw_PRM_StressIterateMax = 2`); stubs print the hand-off block and stress periods they receive. To be launched after batch `v20261209_ut3`.
- Not done yet: no real DIM run with the hand-off (needs a ReEDS hand-off that contains zone UT; first available from batch `v20261209_ut3`).
- C81: batch `v20261209_ut3` stopped while still in input processing, because the stubs now read the `reeds_handoff` block that only the new launcher writes. Relaunched all three Utah cases (`DIMutah`, `DIMutahPerturb`, `DIMutahStress`) with the new code as batch `v20261209_ut4`.

#### Results of `v20261209_ut4` (2026-12-09, checked ~11:15)

- `DIMutahPerturb` (Utah fixed, five other state zones free, stub cuts Utah gas 10% per iteration): ran to the end with outputs. All 15 solves optimal (2010-2020 once each, 2025/2030/2035 four each); no infeasibility, unlike `tot3` where every zone was fixed. Not converged in any year (expected for this stub): capacity change 324/291/262 MW in 2025, 503/452/407 in 2030, 713/642/578 in 2035, i.e. exactly 0.9x per iteration, which shows ReEDS took the stub's Utah fleet each time. `trade_limit_over.csv` and `trade_limit_under.csv` are empty (bands held). Each iteration folder has `zone_load_h.csv` (152 timeslices per zone, six zones incl. `UT`) and `prm.csv` (0.12 in every zone). The stub requires the `reeds_handoff` block and ran every time; its printout goes to the case console, not `gamslog.txt`, so it was not read back.
- `DIMutah` and `DIMutahStress` both stopped at 2025 iteration 0 in `reeds/dim/launch.py`: "Expected one new DIM run folder ... found [..._DIMutah_2025i0, ..._DIMutahStress_2025i0]". Cause: the launcher identifies the DIM run as the one new folder under `run_folder_glob` after the runner returns; the two cases ran at the same time against the same DIM checkout and year, so each saw the other's folder. Not a stub artifact: two ReEDS cases run in parallel against one DIM-v2 checkout, region and year would collide the same way (real DIM run folders are timestamps). Open: user decision on the fix (see open items).
- C82: reran the two cases one at a time (`-r 1`) as batch `v20261209_ut5`.
- Seen in all three gamslogs, not looked into: repeated Julia log lines "WY,hydund,BoundsError(Float64[], (1,))" during input processing; the runs continue.

#### Hand-off tried on the real Utah system (2026-12-09, preparation only, no solve)

- Set-up: `ut_years_v6`, model year 2030, config `configs/ut_2030.yaml` with `settings.stress_prm` removed and `reeds_handoff` pointing at `v20261209_ut4_DIMutahPerturb/handoff/dim/2030i1` (hydrogen price from `2030i0`). Ran `prepare_case`, `copy_hydrogen_price`, `copy_reeds_handoff`, `read_core_inputs` from a scratchpad script; output in the scratchpad, not in `DIM-v2/runs`.
- Result: DIM took ReEDS's 19 periods (13 representative, 6 stress; 152 model steps of 3 h; 17,520 represented hours over weather years 2012-2013) and the stress days outside those years (e.g. 2019 day 324) were found in the build's hourly data. `stress_prm` 0.12, source recorded as "ReEDS prm file". Load scaling report: 152 rows, zone UT; factor (ReEDS / DIM) mean 0.970, range 0.859-1.102; representative steps mean 0.971, stress steps mean 0.969. So DIM-Make's Utah 2030 load is on average 3% above ReEDS's z54 UT load, up to 14% above and 10% below on single steps.
- Found and fixed (C83, DIM-v2 `dim/core_exports.py` `read_exports`, uncommitted): the export budget required `export_series_mw.csv` to hold exactly the represented hours, but `prepare_case` writes that file over model hours plus represented hours, so any stress day outside the representative weather years (normal for ReEDS stress periods) stopped the run. Now the budget and season range use the represented hours of the series (error if any is missing) and the stress steps still read their own hours. DIM-v2 suite: 129 passed.
- Not done: no DIM solve on this case (so the investment result with ReEDS periods/load is unseen); `stress_import_mode` other than `fixed` would compare a stress step against the season range of the represented years only.
- U65: "Yes, match config" (launcher finds its DIM run by the config copy inside the run folder).
- C84 (ReEDS, uncommitted): `reeds/dim/launch.py` `main` now takes, among the run folders that are new after the runner returns, the one that holds a copy of the config it wrote (`{run_name}.yaml`); error if not exactly one. Relies on `run_whole.py` / `run_county_steps.py` copying the config into the run folder (both do). Both stub runners now copy their config the same way. Checked with a mocked launch (two new folders, own one picked; no folder with the config raises). Not yet rerun with parallel cases; batch `v20261209_ut5` (serial) was already running on the old launcher copy.

#### Utah inside the western interconnection (2026-12-09)

- U66: "Run a Utah test case with western interconnect at z54 with 2030 and 2035" (sent in place of an interrupted "Run a real DIM solve on the Utah hand-off case").
- C85: new case `DIMutahWest` in `cases_tradelimit_dimstub.csv`: as `DIMutah` but `GSw_Region = interconnect/western` (z54) and `GSw_DIM_StartYear = 2030`, so DIM is launched in 2030 and 2035 only; ReEDS still solves 2010-2025 first. Launched with the unchanged-fleet stub as batch `v20261209_utw1` (first run on the config-matching launcher). Claude's reading: the stub run goes first because no real DIM runner has yet been driven from the ReEDS loop; whether U66 meant real DIM is asked of the user.
- `v20261209_ut5` `DIMutah` (serial rerun): converged on iteration 1 in 2025, 2030 and 2035 (capacity change 0 MW).
- U67: "Yes, real DIM" (wire real DIM-v2 into the western Utah case in place of the stub).
- Finding (Claude, 2026-12-09): the launcher's single-runner design cannot drive real DIM as it stands. DIM-v2 applies ReEDS neighbour trade only in `run_county_steps.py`, and only on top of a boundary run (`scope.boundary_run`: a `run_whole.py` run on the same pcm build with identical model hours; `read_boundary_injection` raises otherwise). Because the hand-off gives DIM ReEDS's periods, and those can change every iteration, each DIM launch needs its own boundary run with that iteration's periods before the county-steps run. `run_whole.py` itself refuses `scope.neighbour_trade`. Inputs for the Utah link exist: `DIM-Make/raw/UT/cb_2023_us_county_500k.zip`, ReEDS `inputs/zones/z54/county2zone.csv`, `ut_years_v6` (export mode seasonal, stress imports fixed). Plan put to the user; nothing implemented yet.
- U68: asked "For a ReEDS region run, why is a boundary flow needed?"; answer: for a whole-system scope it is only a code requirement (it supplies the stress-step border flows). U69: "Option 2, use ReEDS stress-period flows".
- C86 (ReEDS, uncommitted): `7_dim_handoff.gms` new parameter `dim_flow_stress(r,rr,allh,trtype)` (MW, `FLOW.l` on stress timeslices); `reeds/dim/export.py` writes `outputs/tran_flow_stress.csv` (r, rr, trtype, h, t, Value; net in the r<rr direction; one row per route with capacity and stress timeslice, 0 where GAMS stored no value, since GAMS does not store zeros; raises on a flow for an unknown timeslice or a route without capacity).
- C87 (DIM-v2, uncommitted): `reeds_neighbour_trade.py --stress-flows reeds` writes `neighbour_stress_import.csv` (neighbour, reeds_h, net_import_mw). `read_core_inputs`: neighbour trade without a boundary run is now allowed; it then needs that file, uses no export series, and raises if any model step is neither a weighted representative step nor a stress step. `NeighbourTrade.stress_import_mw` (stress step x neighbour); in `add_neighbour_trade` each neighbour's summed import on a stress step is fixed to it (equality; Claude's choice, the user asked to "use" the flows). With a boundary run the behaviour is as before. Tests: 2 new; suite 131 passed.
- C88: real Utah link file and config template written to the scratchpad (`real_link/dim_link_ut_real.yaml`, `real_link/ut_reeds_link_template.yaml`): `run_county_steps.py` with the step arguments of the Utah run of 2026-11-30, `ut_years_v6`, scope zone UT, no `stress_prm`, `dc_terminals: tied_to_plants`, `queue_limit: zone`. `v20261209_utw1` stopped (its code copy predates C86); stub case relaunched as `v20261209_utw2` to get a western hand-off with stress flows for the dry run.
- `v20261209_ut5` `DIMutahStress`: ran to the end, converged on iteration 1 each year; ReEDS found no new stress periods in any year ("No new stress periods and no PRM update"), so a change of stress periods between iterations is still not exercised. Stress periods did differ between 2025 and 2030.
- U70: "Zero fill is fine, keep the equality, and also for the DC line, this should be added into the DIM framework as there is already the DC terminal modeled as load".
- C89 (DIM-v2, uncommitted): ReEDS trade with a neighbour can enter at a DC terminal bus. `reeds_neighbour_trade.py --dc-neighbours <dc_line>=<zone>[,...]` adds the terminal bus of that line (from the system's `dc_lines.csv`) to `neighbour_buses.csv` with kind `dc_terminal`; it stops if the same neighbour also has AC border buses (splitting ReEDS trade between AC and DC is not built). `read_neighbour_trade` accepts the kind (limit = the neighbour's ReEDS capacity). `read_core_inputs` then drops that terminal's fixed historical series (flag written) and raises if the config also sets `dc_terminals: tied_to_plants` for it. Consequence (Claude's reading): in a linked run the Intermountain units are ordinary Utah units and the line's flow is ReEDS's Utah-California trade, as in ReEDS; the plant tie is not used. Compiles; not yet run or tested (waits on the western hand-off to see which ReEDS neighbour and line type the route has).

#### Real DIM dry run on the western hand-off (2026-12-09, from ~12:55)

- U71: "Run the real DIM dry run when the hand-off is ready". Set-up: copy of `v20261209_utw2_DIMutahWest/handoff/dim/2030i0` (stub's `neighbour_trade` folder removed) in the scratchpad as a stand-in case folder; `reeds.dim.launch.main` called once with `real_link/dim_link_ut_real.yaml`.
- Hand-off facts (2030i0, z54 west): Utah routes AZ, CO, ID, NM, NV, WY (AC) and CA_S (LCC, 2,400 MW). Annual net import into Utah -1.7 TWh; the DC line exports 18.7 TWh to CA_S. Link file now has `dc-neighbours: dc0=CA_S`.
- Problems found on the way, in order:
  1. Trade script: all 17 border buses "in no county". Cause: in the `dim` (and `reeds`) conda environment PROJ network access is on (`PROJ_NETWORK=ON`, set by the conda package's activation), PROJ picks a grid-based WGS84-to-NAD83 operation, the grid download fails (TLS revocation check), and the transform returns infinity without an error. C90 (DIM-v2): `reeds_neighbour_trade.py` calls `pyproj.network.set_network_enabled(False)` so the transform uses the operations available offline. Not changed: the conda environments themselves; other geospatial code in either repo may be hit by the same silent infinities (not checked).
  2. DIM stopped on Claude's own check that a stress-step import must fit the neighbour's capacity: ReEDS stress flows use the PRM transmission capacity and one direction's capacity, while the hand-off capacity is the mean of both directions' energy capacity (NM 435 MW vs 408; NV 725 vs 549; ID 1,881 vs 1,754; WY 654 vs 602; CO 1,622 vs 1,598; AZ 111 vs 108). C91 (DIM-v2): the check is now a flag, and on a stress step each border link of a neighbour may carry up to that step's value.
  3. Link template still had `dc_terminals: tied_to_plants`; removed (C89 forbids it together with DC-terminal trade).
  4. `reeds_tech_names.csv` (Claude's hydrogen rows of 2026-12-08) gave `h2-ct`/`h2-cc` the ban name `H2-CT`/`H2-CC`, which ReEDS's `techs_banned.yaml` does not list, so every investing run on a system with `h2-ct` candidates stopped. C92: ban name left blank for both (ReEDS has no ban entry for them).
- After these the case prepares (26 periods, 624 model hours, 17,520 represented hours) and the county-steps solve started 13:07.
- `v20261209_utw2` `DIMutahWest` (stub, 12 western z54 zones, DIM in 2030 and 2035): ran to the end; converged on iteration 1 in both years (2035 flow change 40.5 GWh, under the 100 GWh tolerance). Trade-limit slack only in 2020 (five boundaries), none in 2030 or 2035. First full run on the config-matching launcher (C84) and the stress-flow export (C86).
- Real DIM dry run result (`DIM-v2/runs/UT/2030/county_steps_tx_on/2026-12-09_130653`, 1,593 s): relaxed whole-system solve 575 s; start plan 4 new lines and 24 reconductored lines, no generation built; 5 county steps, none kept; total cost 976.9 M$, 0.47 % above the lower bound. Load scaling factor (ReEDS / DIM) mean 0.972, range 0.857-1.107 over 208 steps. `reeds.dim.ingest.main` on the run works and writes `dim_fix.csv` etc. DIM Utah fleet vs ReEDS 2030i0 totals (MW): pv 3,894 vs 5,043; gas 3,686 vs 3,411; battery 1,268 vs 1,269; coal 4,581 vs 4,581; wind-ons 388 vs 371; hydro 242 vs 257; geothermal 161 vs 173; lfill-gas 7.6 vs 7.6; biomass absent in DIM vs 3. Not checked in this dry run: DIM's realised trade per neighbour against the ReEDS values (the county-steps run folder has no trade result table), unserved energy.
- Three failed run folders from the dry-run attempts are left in `DIM-v2/runs/UT/2030/county_steps_tx_on/` (`2026-12-09_125831`, `_130018`, `_130333`), plus configs `configs/reeds_link/dryrun_utw2_2030i0.yaml`; not deleted.
- C93: case `DIMutahWestReal` added (as `DIMutahWest` with the real link file) and launched as batch `v20261209_utw3`.
- U72: "Check DIM's realised trade per neighbour against ReEDS". Done by pricing the dry run's final plan (`figures_county_run.py`, 137 s; results in the run's `priced/` folder, figures in `figures/`). Annual net import per neighbour equals the ReEDS value for all seven (AZ, CA_S, CO, ID, NM, NV, WY): total -1,708,253 MWh against -1,708,253 scheduled, no shortfall or excess anywhere. Unserved energy: 0 MWh on representative days; on stress days a peak of 21 MW, all inside the stress reserve margin (0 MW beyond it), 5.7 MWh at the stress weight. Priced cost 976,898,739 $ (county-steps run: 976,898,348).
- Stress steps: DIM's net import equals the ReEDS stress-timeslice value on all 56 stress steps for every neighbour (largest difference 0 MW). Representative steps: DIM stays within each neighbour's capacity; it uses the DC line in both directions (up to 2,120 MW import, 2,400 MW export).

#### First real DIM launch inside the ReEDS loop (`v20261209_utw3` `DIMutahWestReal`, 2026-12-09 14:03-14:40)

- 2030 iteration 0: ReEDS solved; the launcher ran the real trade script and `run_county_steps.py` (31 min; `DIM-v2/runs/UT/2030/county_steps_tx_on/2026-12-09_140340`); ingest wrote `inputs_case/dim2030i1`. The whole chain worked unattended.
- 2030 iteration 1 (Utah fixed to DIM's fleet): infeasible. Conflict set: `eq_dim_energy_fix(UT,2030)` = 3,687.44 MWh, `eq_forceprescription_energy(battery_li,new1,UT,2030)` = 2,887.44 MWh, `eq_cap_energy_new_noret(battery_li,new1,UT,2030)`. ReEDS's Utah battery energy cannot go below existing 801 MWh + prescribed 2,887.44 MWh = 3,688.44 MWh; DIM's total is 3,687.44 MWh (1 MWh and 1 MW less: DIM 1,268 MW vs ReEDS 201 existing + 1,068 prescribed = 1,269 MW).
- Cause in the model (Claude): for power, `dim_retire` lets ReEDS retire capacity it normally cannot, so a DIM total below ReEDS's floor is feasible. Battery energy has no retirement path (`eq_cap_energy_new_noret` applies to every battery, there is no retirable variant), so any DIM battery energy below ReEDS's existing-plus-prescribed energy is infeasible, however small. The stub never showed it because it returned ReEDS's own numbers. The 1 MW / 1 MWh itself is a difference between the two models' existing or planned Utah battery fleets (not traced).
- Open: user decision on how ReEDS should treat a DIM battery energy total below its floor. Run stopped here; 2035 not reached.
- U73: "why is there a mismatch if they are built from the same datasets?" Traced (2026-12-09): both use the same ReEDS unit database, and the nine Utah battery units in the run's `inputs_case/unitdata.csv` sum to 1,269 MW / 3,688.44 MWh. DIM's fleet has eight of them (1,268 MW / 3,687.44 MWh). The missing unit is plant 59817 unit BATT1, "Tooele Army Depot(CSG)", 1 MW / 1 MWh, EIA-860M status "(OS) Out of service and NOT expected to return to service in next calendar year". ReEDS keeps it (prescribed in 2020, retiring 2050; it does not filter on status). DIM-Make drops out-of-service units: its EIA-860M step marks an "(OS)" unit as not kept (`tests/test_native_generators.py::test_eia860m_attributes_prefer_operating_and_mark_kept_units`). So the datasets are the same and the difference is one filtering rule. Other groups where the two differ in the 2030 comparison (hydro, geothermal, biomass) were not traced.
- U74: "Leave both, fix ReEDS" (DIM-Make keeps dropping out-of-service units; ReEDS must be able to follow DIM down on battery energy).
- C94 (ReEDS, uncommitted): `c_model.gms`: `eq_cap_energy_new_noret` no longer applies to `dim_retire` units; new `eq_cap_energy_dim_retub(i,v,r,t)` for batteries with `dim_retire` has the same left-hand side with `=g=` (energy capacity at most investments minus prescribed retirements plus exogenous energy), so with `eq_dim_energy_fix` the zone total can settle at DIM's value below ReEDS's floor. Units outside DIM-fixed zones and years are unchanged. Declaration string for wording review. Relaunched `DIMutahWestReal` as batch `v20261209_utw4`.
- U75: "For the ReEDS adjustments, this one case seems like a harbinger. The constraints on the capacities for the region of interest should be disabled for the subsequent solves." Claude's survey of `c_model.gms` and plan put to the user (nothing implemented): zone-level capacity constraints to switch off in DIM-fixed zones and years (`eq_forceprescription_power`, `eq_forceprescription_energy`, `eq_interconnection_queues`, `eq_battery_minduration`, `eq_rsc_INVlim`); retirement limits already lifted by `dim_retire` and C94; state-level ones (`eq_growthlimit_relative`, `eq_growthbin_limit`, `eq_BatteryMandate`, `eq_RPS_OFSWind`) to skip for states lying wholly inside the DIM area; national `eq_growthlimit_absolute` and adequacy/operation constraints left on. Open questions to the user: supply-curve limit, state mandates, partly covered states.
- U76: "Yes, as planned" (switch off capacity constraints in DIM-fixed zones; supply-curve limit off with a warning; state mandates dropped for states wholly inside the DIM area; partly covered states keep their state-level constraints).
- C95 (ReEDS, uncommitted): new sets `dim_fix_i(i,r,t)`, `dim_fix_r(r,t)`, `dim_fix_st(st,t)` (declared in `b_inputs.gms`, filled in `3_solve_oneyear.gms` next to `dim_retire`). `c_model.gms`: `$(not dim_fix_i(i,r,t))` on `eq_forceprescription_power`, `eq_forceprescription_energy`, `eq_rsc_INVlim`, `eq_battery_minduration`; `eq_interconnection_queues` skipped when any technology of the `tg` is DIM-fixed in the zone; `$(not dim_fix_st(st,t))` on `eq_growthlimit_relative`, `eq_growthbin_limit`, `eq_RPS_OFSWind`, `eq_batterymandate`. Not changed: `INV_RSC` stays fixed to zero in bins flagged by `flag_eq_rsc_INVlim`; national `eq_growthlimit_absolute`; adequacy, operation and emissions constraints.
- C96 (ReEDS, uncommitted): `7_dim_handoff.gms` computes `dim_rsc_excess(i,r,rscbin)` (cumulative investment above the supply-curve bin, DIM-fixed technologies only, values under 0.001 MW dropped); `export.py` writes it to `reeds_rsc_excess.csv` in the hand-off folder and prints a warning when it is not empty.
- Test in progress: `v20261209_uta1` `DIMutahAwkward` (six-state region, stub returning Utah with battery power x0.9 and energy x0.45, hydro +600 MW, pv x0.7; scratchpad `stub_dim_awkward`, `dim_link_stub_awkward_ut.yaml`). `v20261209_utw4` (real DIM) was launched before C95/C96 and carries only C94.
- Result `v20261209_uta1` `DIMutahAwkward` (2026-12-09 16:14): the 2025 fixed solve was optimal and ReEDS's Utah totals equal the stub's awkward fleet in every group (battery 180.9 MW / 360.45 MWh against ReEDS's own 201 MW / 801 MWh; hydro 857.3 MW; pv 2,778.7 MW). The supply-curve warning fired: 597.1 MW of `hydUND` above `bin1`. Run stopped by Claude after that (the stub rescales on every iteration, so it cannot converge). `v20261209_utw4` stopped by Claude during its first DIM solve because it predates C95/C96; relaunched as `v20261209_utw5` on the full change set.
- Result `v20261209_utw5` `DIMutahWestReal`, 2030 iteration 1 (2026-12-09 17:14): the ReEDS solve with Utah fixed to the real DIM fleet was optimal; Utah totals equal DIM's in every group (battery 1,268 MW / 3,687.44 MWh, pv 3,894, gas 3,686.3, wind 388.2, hydro 242.3, geothermal 160.7, coal 4,581, lfill-gas 7.6; biomass 0). No supply-curve excess. Run continuing.
- Result `v20261209_utw5` `DIMutahWestReal` (2026-12-09 18:10): 2030 converged at iteration 2 (capacity change 0.0 MW at iterations 1 and 2; flow change 307.7 GWh then 0.0). 2035 iteration 0 ReEDS solve optimal. The 2035 DIM launch then stopped in DIM-v2's year linking: `carry_forward.apply_transmission` raises `NotImplementedError: carried transmission builds of kinds ['new_transformer'] are not supported`. The 2030 DIM run (`2026-12-09_174116`) built 24 reconductors, 3 new lines and 2 new transformers; only the first two kinds can be carried into the next year. Open: user approval to add new-transformer carry-forward to DIM-v2.
- U77: "Yes, add it" (new-transformer carry-forward in DIM-v2).
- C97 (DIM-v2, uncommitted): `dimv2/carry_forward.py`: `TRANSMISSION_KINDS` gains `new_transformer`; new `transformer_of_branch` and `carried_transformer_row` (copies the parent row of `transformers.csv`, sets name, reactance from the built candidate, rating, `param_source`; raises if the parent is missing, is an interface branch, or the build does not connect the parent's buses); `apply_transmission` appends the rows to `transformers.csv`. Test `tests/test_dimv2.py::test_a_carried_new_transformer_is_added_beside_its_parent`; suite 132 passed.
- C98 (ReEDS, uncommitted, Claude's choice, for review): `reeds/dim/launch.py`: new `reeds_queue_years(casepath)`; `write_config` takes `casepath` and, when the template has `invest.queue_limit: zone` and the solve year is not among the years of `inputs_case/interconnection_queues.csv` (2026-2030), writes `queue_limit: none` and prints a line. Reason: DIM-v2 raises for 2035 ("ReEDS applies no queue limit outside those years"); this follows ReEDS's own behaviour.
- Finding (2026-12-09 20:50): with C97 and C98 the 2035 DIM start is infeasible at its first whole-system solve. In 2035 ReEDS has a 3,000 MW VSC line UT-WY (absent in 2030), with stress-timeslice flows of -2,394 to +2,550 MW. The trade script adds it to Wyoming's net import, which DIM must meet as an equality at the Wyoming AC border buses (AC capacity 602 MW). Diagnostic by Claude: with the VSC rows removed from a copy of the hand-off, the same DIM start ran past that solve with no infeasibility (stopped after about 3 minutes). Not confirmed whether the line is a planned input or a ReEDS build. Open: user decision on how DIM represents a ReEDS DC line with no nodal counterpart. Western run not relaunched.
- Leftovers from today's checks, not deleted: `DIM-v2/runs/UT/2035/county_steps_tx_on/2026-12-09_181017`, `_181041`, `_203842`, `_204148`, `_204556`; `DIM-v2/configs/reeds_link/carrycheck_2035.yaml`, `carrycheck_2035b.yaml`.
- U78: "Terminal bus in Utah" for the ReEDS UT-WY DC line; landing point: "Existing DC terminal bus (Recommended)" (the bus of DC line `dc0`, Intermountain). Not confirmed that the ReEDS line is TransWest Express; size and endpoints match.
- C99 (DIM-v2, uncommitted): `input_processing/reeds_neighbour_trade.py`: `--dc-neighbours` now takes `dc_line=zone:line_type`; ReEDS rows are labelled per neighbour, AC by zone and each named DC line as `zone_linetype` (`dc_neighbour_name`), in annual flow, capacity and stress flow alike; a non-AC line touching the zone that is not named raises; a named DC line with no ReEDS capacity in the year is skipped with a printed line; the refusal of a neighbour with both AC border buses and a DC terminal is gone. No DIM core change (neighbour names are opaque keys; two neighbours may share a bus). Test `tests/test_dimv2.py::test_reeds_trade_is_split_between_ac_border_and_named_dc_lines`. Link file now `dc-neighbours: dc0=CA_S:LCC,dc0=WY:VSC`; the California neighbour is renamed `CA_S_LCC` in DIM outputs.
- Check (2026-12-09 21:45): trade script on the `utw5` hand-offs: 2030 skips `WY_VSC`; 2035 gives `WY` AC 2,681,150 MWh / 601.5 MW and `WY_VSC` 13,781,970 MWh / 3,000 MW. The 2035 DIM start with that trade ran 200 s past the solve that was infeasible, with no infeasibility (stopped by Claude). Relaunched the western case as `v20261209_utw6`.
- U79: "Delete the leftover run folders and check configs". Done (2026-12-09): the six partial folders under `DIM-v2/runs/UT/2035/county_steps_tx_on` (`2026-12-09_181017`, `_181041`, `_203842`, `_204148`, `_204556`, `_214118`) and `DIM-v2/configs/reeds_link/carrycheck_2035.yaml`, `carrycheck_2035b.yaml`, `carrycheck_2035c.yaml`.

#### Western case with real DIM through 2035 (`v20261209_utw6` `DIMutahWestReal`, 2026-12-09 21:50 to 2026-12-10 01:52)

- First run to converge both years with real DIM (changes C94-C99 in place). Convergence: 2030 i0 free, i1 capacity change 0.0 MW / flow change 307.7 GWh, i2 0.0 / 0.0 converged. 2035 i0 free, i1 419.0 MW / 2,399.6 GWh, i2 0.0 MW / 1,166.1 GWh, i3 0.0 / 0.0 converged. Seven DIM launches (19-41 min each); every fixed ReEDS solve Optimal. The run continued into resource adequacy after 2035 and was still going when checked.
- Utah fleet, ReEDS equal to DIM in every tech group in both years (MW): 2030 battery 1,268 (3,687.44 MWh), coal 4,581, gas 3,686.3, geothermal 160.7, hydro 242.3, lfill-gas 7.6, pv 3,894, wind-ons 388.2. 2035 the same except gas 3,654.5 and pv 4,427.7. `reeds_rsc_excess.csv` empty in both years.
- ReEDS's free 2035 solve (i0) for Utah, for comparison: coal 2,271, gas 7,016, pv 3,761, geothermal 288.8, hydro 257.3, wind-ons 383.0, battery 1,268, biomass 3. DIM keeps all 4,581 MW of coal and builds no gas in its final plan (its first 2035 run built 419 MW of gas, the later ones none).
- DIM builds: 2030 (`DIM-v2/runs/UT/2030/county_steps_tx_on/2026-12-09_225823`) 24 reconductors, 3 new lines, 2 new transformers, no generation. 2035 (`.../2035/county_steps_tx_on/2026-12-10_012604`) carried all 29, added 7 reconductors and 533.7 MW of utility PV; cost 1,075.2 M$, 0.14 % above the lower bound; no county step kept.
- Trade limit (planning regions, GWh, 2035 against the 2030 flows as reference): all six directed pairs inside their bands; five sit on a band edge (CAISO to NorthernGrid lower, CAISO to WestConnect upper, NorthernGrid to CAISO upper, NorthernGrid to WestConnect upper, WestConnect to NorthernGrid lower); WestConnect to CAISO is inside. In 2030 all six are inside and four carry a price.
- DIM's realised trade (both final plans priced with `figures_county_run.py`; results in each run's `priced/` folder): annual net import per neighbour equals the ReEDS value for every neighbour, no shortfall or excess. 2030 seven neighbours, total -1,189,411 MWh. 2035 eight neighbours including `WY_VSC` (13,327,241 MWh at 3,000 MW) and `CA_S_LCC` (-18,772,533 MWh; ReEDS capacity now 2,477 MW), total 8,905,907 MWh. Unserved energy: 0 on representative steps in both years; stress-step peak 20.5 MW (2030) and 14.2 MW (2035).
- Not checked: DIM's net import on each stress step against the ReEDS stress value for this run; whether the stress-step unserved energy is inside the stress reserve margin; the ReEDS reporting step (still running at 01:57). Resource adequacy after 2035 found no new stress periods.
- U80: "please make a waterfall figure which has the investment and retirement waterfalls for the process (and the DIM changes)". U81: "please use ReEDS colors, then move this into the reeds/dim".
- C100 (uncommitted): new `reeds/dim/plot_capacity_waterfall.py` (`--run`, `--zone`, `--out`). Per solve year in `handoff/dim/convergence.csv`: ReEDS free solve (iteration 0) retirements and other changes against the previous linked fleet, additions, free total; DIM changes split into more and less than ReEDS; linked total (converged iteration, checked equal to the DIM fleet). Colours from `postprocessing/bokehpivot/in/reeds2/tech_style.csv`. Writes `<zone>_capacity_waterfall.png` and `.csv`. The first year has no retirement step: the hand-off tables start in the DIM start year. Output for `utw6`: `runs/v20261209_utw6_DIMutahWestReal/outputs/dim_figures/`.
- Finding from the figure data: in the linked 2035 solve ReEDS meets DIM's 4,581 MW coal group total with 3,621 MW of CCS retrofits and 552 MW of new coal-CCS (408 MW left unretrofitted); DIM's plan keeps the existing coal units.
- U82: "Great, now please make a full region waterfall as well". U83: "Use GW with one decimal".
- C101 (uncommitted): `reeds/dim/plot_capacity_waterfall.py` gains `--scope zone|region` (`--zone` now takes one or more zones, the ones fixed to DIM). Region scope sums every zone in the hand-off tables and replaces the two DIM steps by "Zones fixed to DIM: change" and "Other zones: change" (linked minus free), repeated in a lower panel at their own scale. Both figures are in GW with one decimal; the csv stays in MW. Tech groups extended to nuclear, h2, wind-ofs, pumped-hydro; groups that are zero everywhere are left out. Output `region_capacity_waterfall.png/.csv` beside the Utah one.
- Region result (`utw6`): 2030 free 377.9 GW, linked 377.1 GW; other zones change by +0.1 GW. 2035 free 434.1 GW, linked 432.6 GW; Utah +3.0 / -3.5 GW; other zones +1.7 / -2.7 GW (gas +1.6 GW, PV -2.6 GW, coal -0.1 GW, onshore wind +0.1 GW).
- U84: "please make a generation one as well".
- C102 (uncommitted): hand-off gains `dim_gen_reeds(dimtg,r)` (MWh, GEN.l over representative hours of the solve year) in `7_dim_handoff.gms`, written by `export.py` as `reeds_gen_total.csv`. `plot_capacity_waterfall.py` gains `--quantity capacity|generation` (TWh, one decimal; storage groups left out; steps: free total, linked more / less than free, linked total, and for later years the change from the previous linked year). Capacity csv is now in GW.
- For `utw6`, which ran before C102, the four `reeds_gen_total.csv` files (2030i0, 2030i2, 2035i0, 2035i3) were produced after the run by restarting GAMS from each iteration's `g00files` restart file with the same expression (scratch script, not in the repo) and written into the run's hand-off folders. Check: 2035i3 Utah coal 28.69 TWh and gas 10.40 TWh equal the sums from `outputs/gen_ann.csv`. The pv group has no distributed PV (6.36 TWh vs 7.32 with distpv), which also explains why `cap.csv` pv did not match the group capacity earlier.
- Generation result, Utah (TWh): 2030 free 49.5, linked 48.9 (coal +1.4, gas +0.4, PV -2.3). 2035 free 47.1, linked 47.9 (coal 15.5 to 28.7, gas 22.8 to 10.4, PV +0.9, geothermal -0.9). Region: 2030 920.8 both; 2035 1,076.6 free, 1,076.5 linked; other zones in 2035 +5.5 / -6.4 (gas +4.8, PV -5.8, coal -0.6).
- U85: "what about stroage?" / "please add the net storage".
- C103 (uncommitted): hand-off gains `dim_stor_in_reeds(dimtg,r)` (MWh, STORAGE_IN.l of standalone storage over representative hours), written by `export.py` as `reeds_storage_in_total.csv`. In the generation waterfall the storage groups are now net (discharge minus charging), drawn below zero as their own small waterfall; bar labels are totals net of storage. For `utw6` the four charging tables were produced from the `g00files` restart files as in C102. Check: Utah battery 2035i3 net -0.12 TWh (0.72 discharge, 0.84 charging) against -0.13 in `outputs/gen_ann.csv`.
- Net storage (TWh): Utah battery -0.14 (2030 free), -0.10 (2030 linked), -0.12 (2035 free), -0.13 (2035 linked). Region battery -4.9, -4.9, -5.8, -5.8; pumped hydro -0.8, -0.8, -1.4, -1.4.

#### New York case (forked session, 2026-12-10)

- U86: "please look at the DIM repo for NY build and then build a full NY case using the DIM-Make repo. Then set up a NY run through 2035 the same way. This should use the ranked steps at 2.5%, then a county sweep."
- U87 (question dialog): NY network data "Yes, cleared like Utah" (logs, counts, run outputs only; no coordinates or electrical parameters). Raw data: "Copy from DIM repo". ReEDS region: "Seven Northeast states, z54". Sweep stop: "5 steps without gain".
- U88 (question dialog): zone set "Rebuild NY at z54"; Canada: "Add the Canada DC imports to the terminal where it actually lands"; Vermont: "Add VT to the region"; several zones: "Yes, per-zone fix" (plan the trade script change first).
- Findings: the DIM repo built NY on 2026-11-06/09 (`DIM/raw/NY`, `DIM/inputs/NY`, settings in `DIM/input_processing/NY`). DIM-Make had `states/NY` (same settings apart from file paths) and `configs/ny_build.yaml` but no raw data, no `years_settings.csv`, and no years/publish stages. NY seam, DC line and interface settings are header-only. z54 has NY_UP (60 counties) and NY_NYCLI (2); z90 has NY_W, NY_E, NY_NYC, NY_LI. ReEDS Canadian imports are county inputs: Niagara p36063 (7.1 TWh in 2030), Queens p36081 (6.3), St. Lawrence p36089 (12.6); exports from the same counties (1.6 TWh total).
- C104 (DIM-Make, uncommitted): `DIM/raw/NY` copied to `DIM-Make/raw/NY` (6.7 GB); `states/NY/years_settings.csv` added (the WV file with NY paths); `states/NY/region.csv` `reeds_zoneset` z90 to z54; new `configs/ny_years_z54_v1.yaml` (the WV full-build config for NY, zone set z54). A first build at z90 (`ny_years_v1`) was started and stopped by me after U88; its partial stage folders are in `work/NY`. Build `ny_years_z54_v1` started 09:25.
- A read of the NY network tables in the DIM repo (`DIM/inputs/NY`) was blocked by the auto-mode safety check; not retried.
- U89: plan approved ("Yes, as planned"), then "since there are multiple NY zones, it will run multiple DIM cases between iterations."
- U90 (question dialog): hydrogen in the DIM-Make fuel receipts: "Skip h2 in receipts"; the two DIM cases run "One after another".
- C105 (DIM-Make, uncommitted): the first z54 build stopped in `pcm_inputs`: the candidate catalogue has an `h2-ct` row (added 2026-12-08, not by this session) and the stage required a 2023 EIA-923 receipt price for every catalogue fuel group. New `pcm_settings.csv` key `fuel_groups_without_receipts` (value `h2`, added to every region's file and the native template); `build_pcm_inputs.py` leaves those groups out of `fuel_price_national.csv` and stops if the key names a group that is not in the catalogue. Build restarted with `--overwrite` (replaces only this session's failed make folder).
- C106 (per-zone DIM cases, U89): `reeds/dim/launch.py` runs the trade script and one DIM case for each zone of `reeds_zones`, one after another; run name `<case>_<year>i<iteration>_<zone>`; trade folder `neighbour_trade_<zone>`. The link sets `scope.members` to the zone (a template that sets it is refused) and passes `--zone`; `trade_script_args` may no longer hold `zone`; new required link key `zone_trade_script_args` (one entry per zone, for `dc-neighbours` and `canada-landing`). The flow between two DIM zones is handed to each case as trade with a neighbouring zone (the trade script already treats in-system zones this way), so the trade script stays single-zone. `inputs_case/dim<year>i<n>/dim_runs.csv` (r, dim_run) replaces `dim_run.txt`; the previous-year run is looked up per zone. `ingest.py` reads one fleet per zone and stops if a zone's DIM run holds capacity in another zone. The Utah link file and template in the old scratchpad were moved to the new format.
- C107 (Canada, ReEDS side): `7_dim_handoff.gms` adds `dim_can_import(r)`, `dim_can_export(r)` (MWh over representative hours), `dim_can_import_stress(r,allh)`, `dim_can_export_stress(r,allh)` (MW) and `dim_can_cap(r)` (MW). `export.py` writes `outputs/canada_net_import.csv` (r, county, t, Value MWh, capacity_mw) and `outputs/canada_net_import_stress.csv` (r, county, h, t, Value MW): imports and capacity are split among a zone's counties by the county shares of `inputs/canada_imports/can_imports.csv`, exports by those of `can_exports.csv` (checked to add up to the zone values in `inputs_case`); stress timeslices GAMS does not store are written as 0, as for the stress flows. Checked on the utw6 inputs (WA, MT): county values add up to the zone totals.
- C108 (Canada, DIM-v2 side, uncommitted): `reeds_neighbour_trade.py` gains `--canada-landing` (`none`, or `county=border` / `county=dc_line:<DC line>` per county). Each county is a neighbour `CAN_<county>`; `border` uses the border buses that lie in no US county and are tied to that county, `dc_line` the terminal bus of the named DC line. The script stops if the ReEDS Canadian counties of the zone and the named counties differ, or if border buses outside the US are tied to a county that is not named. With `none` and no Canada table in the ReEDS folder (a plain ReEDS run, not a hand-off) the Canadian trade is not read. One new test; 134 tests pass.
- Link files for NY are kept in `reeds/dim/links/`.
- NY build `ny_years_z54_v1` published 2026-12-10 10:57 (2,926 s; 2 build questions open): zones NY_UP (60 counties, 2,043 buses) and NY_NYCLI (2 counties, 275 buses). In z54 the five New York City boroughs are in NY_UP; NY_NYCLI is Nassau and Suffolk only. DC lines: dc0 Neptune, dc1 Cross Sound, dc2 Sunrise Wind export, all ending in NY_NYCLI. ReEDS (earlier Northeast run) has LCC lines NJ to Long Island (660 MW) and CT to Long Island (330 MW).
- Border buses (17): NY_UP faces NJ 4, PA 5, MA 2, CT 1, VT 1 and 2 outside the US tied to St. Lawrence County; NY_NYCLI faces CT 1 and 1 offshore tied to Suffolk County (the South Fork Wind export cable end). No Canada-crossing border bus at Niagara; no DC line into Queens.
- Raw OSM (2026-11-06 fetch): at Niagara three line ways (one 230 kV, two 345 kV) end 0.2-0.6 km outside Niagara County, mid-river, with their Canadian halves not in the fetch; the 765 kV line to Chateauguay ends 0.1 km outside Franklin County the same way; no way for the Champlain Hudson Power Express.
- U91 (question dialog): Canada ties "Add ties in DIM-Make, rebuild" (proposal to be shown first; ratings need an accepted source); offshore Suffolk bus "Leave it out of trade".
- C109 (DIM-v2, uncommitted): `reeds_neighbour_trade.py` gains `--no-trade-border-counties` (`none` or county list): border buses outside the US counties tied to a named county carry no neighbour trade; the script stops if a named county has no such bus or is also a Canada border county.
- Disclosure: while reading the NY `exports.log` I printed six border-bus rows (bus ids, ratings, positions) and the three DC terminal bus ids into the session output. Not copied anywhere else.
- `DIMnyReal` added to `cases_tradelimit_dimstub.csv` (region MA, RI, CT, NY, NJ, PA, OH, VT; otherwise as `DIMutahWestReal`; link file `reeds/dim/links/dim_link_ny.yaml`, not yet written).
- U92: locations and ratings for the Canada ties: "Use public sources".
- Findings for the tie proposal (nothing entered yet): (a) the three Niagara lines and the 765 kV Chateauguay line are already in the built system; each ends at a junction bus at the border (one 230 kV dead end 595 m beyond Niagara County, one junction shared by the two 345 kV lines 211 m beyond, the 765 kV dead end 128 m beyond Franklin County). They count as in-state only because they are within `unit_nearest_tol_m` (2,000 m); a site listed in `outside_sites.csv` is outside at any distance. (b) Current OpenStreetMap (base 2026-12-10) has seven ways named Champlain Hudson Power Express (400 kV DC, last edited 2026-11-10, after the 2026-11-06 NY fetch), 167 km from Queens to Greene County; the part north of Greene County is not mapped. DIM-Make makes a DC terminal only when one end is at an in-region site and another end leaves the region, so the Greene County end would need to be treated as leaving. (c) The public OSM query service is reachable only with the trust-store setup the DIM-Make fetch stage uses; plain curl and requests fail certificate checks here and were not bypassed.
- U93: tie proposal approved ("Yes, enter and rebuild").
- C110 (DIM-Make, uncommitted): (a) `states/NY/outside_sites.csv`: two rows, the border junction of the Niagara 230 kV line and the junction the two 345 kV lines share, each at its own position from build `ny_years_z54_v1`. (b) New raw file `raw/NY/osm_power_20261210T193229Z.json` = the 2026-11-06 fetch plus the seven Champlain Hudson Power Express DC ways fetched 2026-12-10 (one connected piece, two open ends); the addition is recorded in the file under `dim_added_elements`. (c) New per-region settings file `dc_open_ends.csv` (osm_way, source; header-only in every other region, added to `init_region.py`): a DC line whose way is listed has its end inside the region at no site counted as leaving the region (`build_network.py`, flag `dc_line_open_end`; stops if a listed way is not a DC way or has no such end). NY row: way 1322904647. (d) `states/NY/dc_contract_settings.csv`: CHPE 1,250 MW, 0 MWh in the 2023 PCM year (in service 2026), as for the Sunrise Wind cable. Sources in the rows: S&P Global 2026-05-13 (1,250 MW, commercial operation), Utility Dive (route to Hertel, Quebec; Astoria Annex).
- Rebuild `ny_years_z54_v2` started 12:33; network stage: 4 DC lines (dc0 Neptune, dc1 Cross Sound, dc2 Sunrise Wind, dc3 CHPE with its terminal at a Queens site), 19 outside-state buses, 2 outside sites.
- C111: `reeds/dim/links/dim_link_ny.yaml` and `ny_reeds_link_template.yaml` (system `ny_years_z54_v2`). Runner options as the Utah run plus `--free-by rank_then_county --rank-share-percent 2.5 --sweep-stop-after-steps 5`; run folders `runs/NY/{year}/ranked_then_county_steps_tx_on/*`. NY_UP: `canada-landing p36063=border,p36089=border,p36081=dc_line:dc3`, no DC neighbours. NY_NYCLI: `dc-neighbours dc0=NJ:LCC,dc1=CT:LCC`, `no-trade-border-counties p36103`. The Chateauguay 765 kV border end in Franklin County is left as built (in-state dead end).
- Run `v20261210_ny1_DIMnyReal` launched 2026-12-10 while the rebuild was still running; the DIM link first needs the published system at the 2030 solve.
- Run `v20261210_ny1_DIMnyReal` reached the 2030 free solve in about 15 minutes and stopped at the first DIM hand-off (trade script, return code 1) before build `ny_years_z54_v2` was published. Its 2030i0 hand-off shows the Canada tables working: NY_UP net imports St. Lawrence 12.33 TWh / 2,022 MW, Queens 6.16 TWh / 1,011 MW, Niagara 5.87 TWh / 1,142 MW, at capacity in all 40 stress timeslices; ReEDS DC lines around NY are CT-NY_NYCLI LCC 330 MW and NJ-NY_NYCLI LCC 660 MW; NY_UP to NY_NYCLI 9.44 TWh.
- Build `ny_years_z54_v2` published 2026-12-10 13:28 (3,307 s; 2 build questions open, not yet read).
- Trade script checked by hand on the ny1 2030i0 hand-off against `ny_years_z54_v2`: NY_UP nine neighbours (CT, MA, NJ, NY_NYCLI, PA, VT, CAN_p36063 on 2 buses, CAN_p36081 on 1, CAN_p36089 on 2; net import 27.26 TWh); NY_NYCLI four (CT, CT_LCC, NJ_LCC, NY_UP; net import 9.46 TWh; one offshore bus without trade).
- U94: "relaunch once the build publishes". Run `v20261210_ny2_DIMnyReal` launched 2026-12-10 about 13:40.
- U95: "read the two open build questions"; U96: "go with the propsed close". The two questions (opened by build `ny_years_z54_v2`) are one FERC Form 1 record fitting two Rockland County sites, the Bowline Point Power Plant and West Haverstraw Substation, each with a 345/138 kV transformer at the class median.
- C112 (DIM-Make, uncommitted): `states/NY/ferc_match_answers.csv`: accept the Orange and Rockland 2025 record "Bowline, Haverstraw" (345/138 kV, 400 MVA, 1 transformer) at the Bowline Point Power Plant site; reject it at West Haverstraw Substation, which keeps the class median. The choice of site is the assistant's judgement from the names (the FERC schedule has no separate 345/138 kV row naming West Haverstraw). Takes effect at the next network build; run `ny2` uses `ny_years_z54_v2` as published, without it.
- U97: FERC rebuild "After the run".
- Run `v20261210_ny2_DIMnyReal` stopped at the first NY_UP DIM case (2030i0). Three causes found by rerunning the DIM command by hand:
  1. `--free-by rank_then_county` refuses `--county-order` and `--stop-counts`; both removed from `dim_link_ny.yaml` (C113).
  2. DIM-v2 only cut a zone scope at its edge when a boundary run was given; with neighbour trade alone it kept the whole island, so the zone-border buses matched no crossing branch. C114 (DIM-v2 `dim/core_inputs.py`, uncommitted, made without a prior plan): the scope is also cut when a neighbour trade folder is given. C115 (`dim/core_exports.py`): DC terminals outside a cut scope are left out of that case with a run flag instead of stopping it. 134 DIM-v2 tests pass.
  3. Open: the NY_UP case then reads its inputs (2,043 of 2,318 buses) but its first whole-system solve is infeasible. The ReEDS stress-timeslice imports are fixed at the border buses and exceed the rating of the in-scope branches at those buses for four neighbours (largest stress import over that rating): Connecticut 15.1 (1,192 MW on one bus), Vermont 2.4 (434 MW on one bus), Canada at St. Lawrence 1.9 (2,022 MW on two buses), Massachusetts 1.15 (1,666 MW on two buses). Not yet confirmed as the only cause.
- Disclosure: a DIM-v2 error message printed four zone-border bus ids into the session output.
- U98: "Diagnose further first"; U99: "show me the twelve tie candidates mapped".
- Diagnosis of the infeasible NY_UP case (2030i0), build `ny_years_z54_v2`:
  - Twelve line ends (>=100 kV) were built as in-state dead ends because they stop within the 2 km tolerance beyond the NY counties: Connecticut 1 (345 kV), Canada/Franklin 1 (765 kV Chateauguay), New Jersey 6, Pennsylvania 2, Vermont 2. Counting them as ties would bring the largest stress import over border line rating to: Connecticut 15.1 -> 1.03, St. Lawrence 1.87 -> 0.24, Vermont 2.40 -> 0.93, New Jersey 0.69 -> 0.32; Massachusetts stays 1.15 (no missed tie).
  - Diagnostic run (not a result): with the stress imports of Connecticut, Vermont, Massachusetts and Canada/St. Lawrence set to zero the first whole-system solve is optimal, so those fixed stress imports are the cause of the infeasibility. Which of the four are each needed was not separated.
  - Two further problems seen in that diagnostic: the first relaxed whole-system solve took 6,002 s (the link allows 14,400 s per DIM case), and the run then stopped with a memory error (2.48 GiB array of shape 120 x 2,542 x 2,184) in the ranked phase.
- U100: "Add ties, rebuild". C116 (DIM-Make, uncommitted): eleven of the twelve missed border line ends entered in `states/NY/outside_sites.csv` (Bayonne - Gowanus left out as a likely plant lead, assistant judgement); build `ny_years_z54_v3` published (2,621 s, 0 open build questions, FERC answers of C112 applied; 30 outside-state buses, was 19).
- C117 (DIM-v2 `input_processing/reeds_neighbour_trade.py`, uncommitted): `--canada-landing` accepts `county=border:<bus county>+<bus county>`, so a Canadian trade county can name the in-state counties of its border buses; NY link uses `p36089=border:p36089+p36033` (the Chateauguay 765 kV end is in Franklin County, ReEDS books the trade to St. Lawrence County). Link and template now point at `ny_years_z54_v3`. DIM-v2 link tests: 10 pass.
- Trade script on the ny2 2030i0 hand-off against v3, largest stress import over branch rating at the border buses: NY_UP: Canada/St. Lawrence 0.24 (3 buses), Vermont 0.93 (3), Connecticut 1.03 (2), Massachusetts 1.15 (2), New Jersey 0.37 (9), Pennsylvania 0.30 (7); NY_NYCLI: Connecticut 1.20 (1 bus). Three neighbours remain above 1, so the cases are expected to stay infeasible on stress timeslices. Open with the user, together with the case size (6,002 s first solve, memory error).
- U101: "do both, check the line ratings first then price a shortfall".
- Rating check (build `ny_years_z54_v3`): the New England border of NY is complete in the build (345 kV Alps - Berkshire, 230 kV Bear Swamp, 345 kV Cricket Valley - Long Mountain, 69 kV Salisbury - Smithfield, three 115 kV Vermont ties, the 138 kV Northport - Norwalk cable; Cross Sound as DC). Every one carries a typical-by-voltage rating, none a utility rating. No tie is missing, so the remaining excess (Massachusetts 1.15, Connecticut 1.03 and 1.20) is ReEDS zonal stress trade above what these lines are rated for, not a build gap.
- U102: priced stress shortfall "Yes, at 10,000 $/MWh". C118 (DIM-v2, uncommitted): optional case-config key `scope.neighbour_stress_departure_usd_per_mwh`. Absent: stress-step neighbour imports stay fixed (Utah and existing cases unchanged). Given: on each stress step a neighbour's import may fall short of or exceed the ReEDS value (variables NEIGHBOUR_STRESS_SHORT / NEIGHBOUR_STRESS_EXCESS), priced at the key with the same step weight as unserved load; cost row "neighbour trade away from its stress-step value". Files: `dimv2/case.py`, `dim/core_inputs.py`, `dim/core_exports.py`, `dim/core_model.py`, `dim/core_costs.py`, new test in `tests/test_core.py`; 135 tests pass. Departure from the plan shown to the user: a case-config scope key, not a core setting, because core settings must exist in every published system's core_settings.csv; and no per-step departure table yet, because the county-steps runner writes no dispatch tables. NY link template sets 10000.
- U103: "Swap to the same region but use the z90". U104: "Away until 6 am, log any decisions." Decisions taken without the user from here to 2026-12-11 06:00 are marked (away).
- z90 divides New York into NY_W (36 counties, incl. Niagara, St. Lawrence, Franklin), NY_E (19), NY_NYC (5 boroughs), NY_LI (Nassau, Suffolk); Pennsylvania becomes PA_E/PA_W and Ohio OH_N/OH_S.
- C119 (away): DIM-Make `states/NY/region.csv` reeds_zoneset z54 -> z90; new config `configs/ny_years_z90_v1.yaml`; build `ny_years_z90_v1` with the same ties, outside sites and FERC answers as `ny_years_z54_v3`. The z54 builds stay published; the z54 link files stay as they are.
- C120 (away): the z90 link keeps what was decided for z54: ranked steps at 2.5% then county sweep stopping after 5 steps without gain, one DIM case per NY zone run one after another, Canada landings (Niagara and St. Lawrence at the border incl. the Franklin tie, Queens on the CHPE DC line), Suffolk offshore bus without trade, stress departures priced at 10,000 $/MWh.
- Long Island trial (z54 NY_NYCLI, 2030 hand-off of run ny2, build `ny_years_z54_v3`, stress departures priced): the case runs end to end in 4,454 s (ranked phase stopped after 5 steps without gain, county sweep found no county left; 18 steps, 6 kept; 13 units, 627 MW built; 0.21% above the lower bound). Priced plan: total 49.7 billion $/yr, of which 48.8 billion is unserved energy (0.49 TWh/yr, in 112 of 120 steps, up to 359 MW on representative and 1,266 MW on stress steps). All of it is at 69 kV buses, 88% in Nassau County, 77% at five buses; the relaxed lower bound carries the same cost, so no candidate build removes it. This is a load-pocket problem of the NY build (69 kV network against the ReEDS-scaled 2030 load), not of the link. Stress departures cost 0.057 billion, annual trade departures 0.099 billion (NY_UP imports 0.99 TWh short of 9.44). Open for the user: cause of the 69 kV pockets (not investigated further while away).
- Disclosure: a search printed the positions of four rows of `states/NY/outside_sites.csv` into the session output.
- Build `ny_years_z90_v1` published 2026-12-10 23:31 (6,030 s, of which the years stage 5,306 s; 0 open build questions).
- First-pass run `v20261210_nyz90a_DIMnyZ90` (away) was launched before the build was published only to get a z90 hand-off; it stopped at the 2030 hand-off as expected and is not a result.
- Trade script by hand on that 2030i0 hand-off against `ny_years_z90_v1`, link arguments unchanged: all four zones return a trade set-up. Border buses per neighbour: NY_W: NY_E 13, PA_W 7, VT 1, Canada/Niagara 2, Canada/St. Lawrence 3; NY_E: CT 2, MA 2, NJ 6, NY_LI 2, NY_NYC 4, NY_W 14, VT 2; NY_NYC: NJ 3, NY_E 6, NY_LI 2, Canada/Queens 1 (DC); NY_LI: CT 1, CT_LCC 1, NJ_LCC 1, NY_E 1, NY_NYC 3. Annual net import: NY_W -21.8 TWh, NY_E +12.6, NY_NYC +37.3, NY_LI +6.3. Stress import over border rating was not rechecked for z90 (the priced departure of C118 covers an excess).
- C121 (away): run `v20261210_nyz90b_DIMnyZ90` launched 2026-12-10 23:40 through 2035 with `dim_link_ny_z90.yaml` as written in C120.
- Run `v20261210_nyz90b_DIMnyZ90` stopped in its first DIM case (NY_W, 2030i0) at 00:28, about 5 minutes into the ranked phase, with return code 1 and no error text in the ReEDS log. The same command run by hand finished without error (run folder `2026-12-11_002911`, 6,991 s): scope 1,237 of 2,318 buses; first whole-system solve optimal in 1,466 s (z54 NY_UP: 6,002 s then a memory error); start plan 193.3 M$/yr, 3.74% above the lower bound; no step improved it (ranked: 2 steps; sweep: 10 steps); 1 unit of 40 MW and 22 transmission builds. Of the 12 steps, 5 ended at the 300 s step limit with no plan at all, so "no gain" there means not solved, not "nothing to gain". The cause of the failure inside the ReEDS run is not known (not reproduced).
- C122 (away; ReEDS `reeds/dim/launch.py`, uncommitted, made without a prior plan): `run_in_dim_env` now captures the child's error output, prints it into the ReEDS log and puts it in the error it raises, so a failed DIM command no longer loses its message.
- C123 (away): run `v20261210_nyz90c_DIMnyZ90` launched 2026-12-11 02:30 with C122, otherwise identical to nyz90b.
- Disclosure: a DIM run-log flag line printed four DC terminal bus ids into the session output.
- Run `v20261210_nyz90c_DIMnyZ90` stopped at the same place (NY_W, 2030i0, 03:24); with C122 the message is now in the ReEDS log: "the whole system did not solve with the plan held and the other whole numbers relaxed: unknown". That pricing solve for the ranking runs under the step time limit of 300 s and needs about 300 s at NY_W size (311 s in the hand run, which just passed). The same limit is why 5 of 12 steps in the hand run ended with no plan.
- C124 (away): `dim_link_ny_z90.yaml` `--step-seconds` 300 -> 900 (z90 NY link only; z54 and Utah links unchanged). The per-case limit stays 14,400 s. Run `v20261210_nyz90d_DIMnyZ90` launched 2026-12-11 03:27.
- Run `v20261210_nyz90d_DIMnyZ90` (step limit 900 s): all four 2030i0 DIM cases ran one after another, 03:47 - 06:58. NY_W: 1,237 buses, first solve 1,618 s, 11 steps, 0 units, 23 transmission builds, 193.3 M$/yr (3.74% above the lower bound; no step improved the start plan), about 8,800 s in all. NY_E: 712 buses, 124 s, 0 units, 25 transmission builds, 743.8 M$/yr (0.33%). NY_NYC: 94 buses, 24 s, 5 units / 360 MW, 19 transmission builds, 4.12 B$/yr (1.53%). NY_LI: 275 buses, 24 s, 14 units / 608 MW, 68 transmission builds, 58.2 B$/yr (0.17%). The NY_LI and NY_NYC totals are far above the others; for NY_LI this is the unserved-energy pocket already seen at z54, for NY_NYC the cost make-up was not looked at.
- The run then stopped in the ingest (as designed, no fallback added): DIM holds more capacity than ReEDS in tech groups where ReEDS cannot invest, so the capacity fix would be infeasible: biomass NY_E 42.0 MW (ReEDS 0.0), lfill-gas NY_W 121.2 MW (ReEDS 87.0), lfill-gas NY_E 81.1 MW (ReEDS 68.8). No iteration 1 and no 2035 yet. Open for the user: how to treat an existing DIM fleet above the ReEDS fleet in these groups.
- U105: "How did DIM build these? are they in the catalog? If this is an input data error in that ReEDS NEMS input is different than the initial DIM set, then it is Make side issue."
- Finding: DIM built none of it (no biomass or landfill-gas rows in built_units of NY_W or NY_E); every MW is an existing unit of build `ny_years_z90_v1` with status kept. Three Make-side differences from the ReEDS unit data (run nyz90d `inputs_case/unitdata.csv`), units online in 2030:
  1. Make adds five plants with origin "EIA-860M non-utility unit not in the ReEDS database": Finch Paper 23.0 MW (biopower, NY_E); as lfill-gas Dutchess County Resource Recovery 7.2 and Wheelabrator Hudson Falls 11.5 (NY_E), Onondaga County Resource Recovery 30.0 and Reworld Niagara I 36.0 (NY_W).
  2. TBE-Montgomery LLC (biopower, NY_E, 19 MW) has start year 2039 on both sides, but the DIM 2030 fleet counts it as kept; ReEDS has 0 MW in 2030.
  3. Seven landfill-gas plants ReEDS has online in 2030 are not in the Make build: Colonie 6.4 MW (NY_E); Auburn 3.3, Chaffee 6.4, Chautauqua 9.6, DANC 6.4, Nanticoke 4.0, Oneida Herkimer 3.2 (NY_W). The ingest check does not flag DIM below ReEDS.
- Disclosure: the fleet summary rows printed about twenty bus ids into the session output.
- U106: "Yes, trace it". Trace of the three differences (generator stage reports of build `ny_years_z90_v1`, DIM-Make `work/NY/generators/20261211T045246Z`):
  1. Added plants: Make setting `native_added_sectors` adds every EIA-860M unit of the listed non-utility sectors that is not in the ReEDS database (`added_non_utility_units` in `dimmake/build_generators.py`). Statewide, online in 2030: 818.7 MW in 276 units (o-g-s 360.1, lfill-gas 206.4, gas-cc 104.2, gas-ct 95.0, biopower 23.0, hydEND 13.3, upv 10.9, wind-ons 5.8). The five plants of the ingest error are commercial / industrial units (four waste-to-energy plants classed lfill-gas, one paper mill).
  2. Future unit: TBE-Montgomery LLC is a ReEDS database unit with status "under construction" and start year 2039; Make keeps it in `generators.csv` (the only future units there, 19 MW). DIM-v2 removes units by retire year only (`exogenous_retirements` in `dim/core_fleet.py`); nothing holds a unit back before its start year, so it runs in 2030.
  3. Missing plants: six of the seven are ReEDS database units dropped by Make for having no bus within 2,000 m (`no_bus_units.csv`; Colonie and Chautauqua have a tagged OSM plant site without a bus, Chaffee, DANC, Nanticoke and Oneida Herkimer have no tagged OSM plant). Auburn is excluded because EIA-860M lists it retired / out of service. Statewide the no-bus drop is 4,004.7 MW online in 2030: upv 2,414.2, wind-ofs 810.0, wind-ons 340.0, hydEND 153.6, o-g-s 131.3, battery_li 90.8, lfill-gas 39.4, hydED 13.4, gas-ct 12.0.
- U107: fixes "all good, but make the non-utility drop optional".
- C125 (DIM-Make, uncommitted): new region key `native_non_utility_units` (`add` / `leave_out`; required for native regions, blank for built ones) in `dimmake/core/schema.py`; row added to `tables/region_defaults_native.csv` and to all 18 `states/*/region.csv` with value `add` (behaviour unchanged). `leave_out`: `build_generators.py` adds no EIA-860M non-utility units, and `build_load_native.py` places no direct-use (on-site) load, since that load is carried by those units; the load step stops if the generator build still holds added units. NY set to `leave_out`. DIM-Make tests: 140 pass (region test extended).
- C126 (DIM-v2, uncommitted): units whose start year is after the model year are held out of that year's run with a run flag (`split_not_yet_started` in `dim/core_fleet.py`, applied in `dim/core_inputs.py` after the exogenous retirements). DIM-v2 tests: 136 pass (one new).
- No-bus units of NY online in 2030 (4,004.7 MW, 568 plants): four plants under construction make 1,987 MW (Empire Wind 1 810, Hecate Energy Cider Solar 557, Alle-Catt Wind 340, Excelsior Energy Center 280); the other 564 plants are each 20 MW or less and total 2,018 MW (mostly operating distributed solar, 1,394 MW of upv operating). 3,893 MW are ReEDS database units. Not fixed: the four large plants need a bus each from their real point of interconnection, and the small ones need a rule; both open with the user.
- C127: build `ny_years_z90_v2` launched 2026-12-11 with C125 (NY `leave_out`); `ny_years_z90_v1` stays published.
- U108: small no-bus plants: "Nearest bus, any distance".
- C128 (DIM-Make, uncommitted): new region key `no_bus_nearest_max_plant_mw` (0 = off; all regions 0 except NY 20). Units still without a bus after the EIA tag, the 2,000 m rule and the overrides, whose plant totals at most this many MW, are attached to the nearest in-state plant or substation at any distance (`assign_far_buses_to_small_plants` in `dimmake/build_generators.py`); bus within the site chosen as for other units (EIA-860 grid voltage, else lowest voltage). Assistant choices within the user's rule: the 20 MW plant limit (the group the question was about), plant and substation sites only (no taps or junctions), and no outside-state buses. DIM-Make tests: 141 pass (one new).
- The first `ny_years_z90_v2` build (C127) was stopped by the assistant a few minutes in and restarted with C128 included. The four large no-bus plants (1,987 MW) are still dropped in this build.
- The restarted v2 build stopped at once because the stopped build's work folder existed; relaunched with `--overwrite` at 10:14 (replaces only the assistant's own partial build).
- Public-source points of interconnection for the four large no-bus plants (proposed to the user, no override rows written): Empire Wind 1 -> Con Edison Gowanus 345 kV substation, Brooklyn (Article VII exhibit, FERC-approved interconnection agreement); Hecate Energy Cider Solar -> new Graham substation on the NYPA Dysinger - New Rochester 345 kV line, Oakfield / Elba (NYSERDA bid document); Excelsior Energy Center -> new NYPA Byron 345 kV substation on the Niagara - North Rochester 345 kV line, Byron (FERC interconnection agreement filing); Alle-Catt Wind -> Stolle Road - Five Mile Road 345 kV line (secondary source only, queue-data aggregator).
- U109: bus overrides for the four large plants: "Yes, write them".
- The `--overwrite` v2 build stopped in the generators stage: six existing rows of `states/NY/plant_bus_overrides.csv` name non-utility plants that `leave_out` no longer adds. C129 (DIM-Make `build_generators.py`, uncommitted): with `leave_out`, override rows for plants that would only have been added as non-utility units are skipped with a printed list; any other unknown plant still stops the build. Tests: 141 pass.
- C130 (DIM-Make `states/NY/plant_bus_overrides.csv`, uncommitted): four rows added. Empire Wind 1 -> Gowanus 345 kV (confidence high). Hecate Energy Cider Solar and Excelsior Energy Center -> the existing unnamed 345 kV substation tapped on the Dysinger - Station 255 (New Rochester) line, the nearest existing bus on the line both connect to through new substations not in the network (medium; the choice of that bus is the assistant's). Alle-Catt Wind -> Five Mile Road 345 kV, the nearer end of the Stolle Road - Five Mile Road line (low; secondary source only).
- Open: EIA-860M and ReEDS place Empire Wind 1 in Nassau County (NY_LI at z90), while Gowanus is in Kings County (NY_NYC). DIM will hold its 810 MW in NY_NYC and ReEDS in NY_LI; the ingest may flag this.
- Build `ny_years_z90_v2` relaunched with C125, C128, C129, C130.
- U110: "relaunch the ReEDS case when the build finishes"; U111: resume the failed run `v20261210_nyz90d_DIMnyZ90` from its 2030 solve instead of a new run ("resume it that way when the build finishes"): old `handoff/dim/2030i0` renamed to `2030i0_build_v1`, 2030 re-solved from the saved 2025 state, DIM cases rerun on the new build, then 2035 and output processing as in the run's call script.
- Build `ny_years_z90_v2` attempt of 10:17: generators stage passed (non-utility units left out; six override rows for left-out plants not used; 620 units of plants up to 20 MW attached to the nearest in-state plant or substation; no unit dropped for having no bus or sitting on an island; 1,639 units, 43,182 MW; direct use of 2,663,590 MWh left out). It stopped in pcm_inputs: hydro unit 10116_05 (Hampshire Paper, 1.8 MW, newly attached by the small-plant rule) has no 2023 EIA-923 monthly generation under that unit id.
- C131 (DIM-Make `states/NY/eia923_generator_aliases.csv`, uncommitted): alias row 10116 / 05 -> EIA-923 generator 5 (12 months in each of 2021-2024, the plant's only generator), same kind of row as the existing Ogdensburg alias (user decision 2026-11-06 on the alias table). No generation data was filled in. Build relaunched 10:27.
- The 10:27 build passed pcm_inputs and stopped in rep_periods: Empire Wind 1 is now the first existing offshore unit and `vre_techs` of `states/NY/rep_period_settings.csv` did not list wind-ofs. C132 (DIM-Make, uncommitted, NY only): `vre_techs` wind-ons;upv -> wind-ons;upv;wind-ofs and `cluster_weights` load_1/upv_1/wind-ons_1 -> load_1/upv_1/wind-ons_1/wind-ofs_0, the ReEDS default of GSw_HourlyClusterWeights (offshore weight 0, so the clustering features are unchanged; offshore wind does join the min-VRE stress seeds). Build relaunched 10:33.
- The 10:33 build stopped in rep_periods again: DIM-Make does not implement a tech that has both existing units and candidate-site profiles (wind-ofs: Empire Wind 1 plus the offshore candidate sites of the user decision of 2026-11-12). Combining the two needs a method choice (how existing and candidate capacity are weighted in the regional offshore profile), which is the user's.
- C133 (DIM-Make, uncommitted, temporary): the Empire Wind 1 row is taken out of `states/NY/plant_bus_overrides.csv` again (so the plant is dropped for having no bus, as in v1) and C132 is reverted (`rep_period_settings.csv` back to its earlier values). Three of the four large-plant overrides stay. Build relaunched 10:40. Open with the user: how to carry Empire Wind 1.
- U112: "implement the combined offshore profile, show me the plan first"; "Base the plan on how ReEDS does it"; plan approved ("Yes, implement").
- How ReEDS does it (`reeds/input_processing/hourly_repperiods.py`): clustering techs are upv, wind-ons and, with offshore on, wind-ofs; each (tech, region) profile is the supply-curve available-capacity-weighted average of the resource-class profiles, with no separate term for existing plants; default weights load_1/upv_1/wind-ons_1/wind-ofs_0; min-RE periods are seeded for upv and wind-ons only (`techs_min_vre`).
- C134 (DIM-Make `dimmake/build_rep_periods.py`, uncommitted): the "combining is not implemented" stop is replaced. For a tech with a candidate-site table the regional profile comes from the candidate sites only (weighted by max_mw, as before) and existing units of that tech add no separate term, with a printed line (`existing_unit_columns`). Min-VRE stress seeds are taken only for techs in ReEDS's own `techs_min_vre`. Tests: 142 pass (one new; the stress-seed list has no unit test and is exercised by the build).
- Finding: offshore candidate sites carry the full supply-curve point capacity as max_mw; unlike the onshore existing-point sites, existing offshore capacity is not subtracted. With Empire Wind 1 in the fleet its 810 MW is therefore also available as candidate room at its supply-curve points. Not changed; open with the user.
- Pending until the running build (without Empire Wind 1) has finished, so its inputs are not changed under it: restore the Empire Wind 1 override row and set NY `vre_techs` wind-ons;upv;wind-ofs and `cluster_weights` load_1/upv_1/wind-ons_1/wind-ofs_0, then build with Empire Wind 1 after the resumed ReEDS run.
- U113: "Remove any yet to be built sites from the total capacity in the candidate sets." / "For all techs". Asked back: where the MW of a plant larger than its nearest site come from -> "Next-nearest sites"; whether the per-bus placeholder caps of the non-resource techs are netted too -> "only VREs that build on reV".
- C135 (DIM-Make `dimmake/build_generation_candidates.py`, new `dimmake/rev_sites.py`, uncommitted): offshore candidate sites now give up the capacity of every wind-ofs unit in generators.csv (built or not yet built). `net_fleet_capacity_from_sites` takes each unit's MW from the offshore supply-curve points in order of distance from the unit, emptying the nearest first, and raises if all sites together are too small; the total candidate capacity falls by exactly the fleet MW. A site left with 0 MW stays in offshore_sites.csv (its `source` says what was taken) and gets no candidate row. upv and wind-ons existing-point sites already subtracted all fleet units at their point; unchanged. `read_sites` / `SITE_FILES` moved from build_vre_native.py to `dimmake/rev_sites.py` to avoid an import cycle. DIM-Make tests: 143 passed. No effect on the running build `ny_years_z90_v2` (no offshore unit in its fleet).
- Open: upv / wind-ons sites whose fleet MW exceed the point capacity are only dropped ("no room left"); the excess is not taken from neighbouring sites. NY build 20261211T174514Z: 5 wind-ons points, 568 MW over, against 2,670 MW of wind-ons candidate room; upv none. Asked the user whether the next-nearest rule applies there too.
- U114: "Actually if there is a planned site, this should override a reV estimate." Confirmed reading ("Same rule everywhere"): a planned plant larger than the reV capacity of its point stands, the point has no room left, nothing is taken from neighbouring points; one rule for upv, wind-ons and wind-ofs. This reverses the "Next-nearest sites" answer of U113.
- C136 (DIM-Make `dimmake/build_generation_candidates.py`, uncommitted): `net_fleet_capacity_from_sites` now takes each offshore unit's MW from its nearest supply-curve point only, not below zero (replaces the spill of C135). upv / wind-ons unchanged (already this rule; the 568 MW of wind-ons over its points is not taken from neighbours).
- Build `ny_years_z90_v2` published 2026-12-11 11:57 (4,731 s), without Empire Wind 1 and without C134-C136 effects on offshore (no offshore unit in its fleet). Build questions open: 523 (v1: 0): 514 `plant_bus_nearest` (units attached to the nearest bus, mostly from the small-plant rule of U109) and 9 `load_bus_role` (load on substations of unresolved role). Review items, not stops; not answered.
- C137 (ReEDS, uncommitted): `dim_link_ny_z90.yaml` and `ny_z90_reeds_link_template.yaml` point at `ny_years_z90_v2`. Run `v20261210_nyz90d_DIMnyZ90` resumed at 12:02 per U111: `handoff/dim/2030i0` renamed `2030i0_build_v1`; `resume_from_2030.bat` in the run folder = the call script's first two lines plus everything from the 2030 solve.py line on (2030 solve + DIM link, 2035, output processing). The separate hand run of the trade script was skipped: the resume reaches the trade script within about a minute. Log: scratchpad `run_nyz90d_resume.log`.
- The 12:02 resume (actual clock 11:58) stopped in the first DIM case within a minute: DIM-v2 `dim/schema.py` keeps its own region key list and raised "unknown keys ['native_non_utility_units', 'no_bus_nearest_max_plant_mw']" on the v2 system's region.csv. C138 (DIM-v2 `dim/schema.py`, uncommitted): new `MAKE_ONLY_REGION_KEYS` names the two keys; `read_region_file` accepts them without requiring or reading them, so systems published before the keys existed (Utah, NY v1) still load. DIM-v2 tests: 136 passed. The failed hand-off is kept as `handoff/dim/2030i0_failed_1159`; resume relaunched, log scratchpad `run_nyz90d_resume2.log`.
- U115: "Accepted and ignored is fine" (C138 stays). Computer slept during the afternoon and was shut down ("died") at about 21:39 on 2026-12-11; "please continue from where it is possible"; "I will be back at 8 am."
- 2030i0 on build v2 before the shutdown: NY_W finished 20:37 at 176.3 M$/yr, 0.65% above the lower bound (v1: 193.3 M$/yr, 3.74%), three sweep steps kept; the sleep fell in sweep step 6 (20,614 s wall clock, no plan, discarded) and the sweep then stopped at its overall time limit with 31 counties untried. NY_E finished 21:19, NY_NYC 21:25. NY_LI was killed by the shutdown (return code 1073807364).
- C139 (run folder only, not the repo): `finish_2030i0_after_shutdown.py` + `resume_after_shutdown.bat` in `runs/v20261210_nyz90d_DIMnyZ90`. The script reuses the three finished DIM run folders (checks each holds its config copy and a finished line), reruns NY_LI with the config and neighbour-trade folder already written, then does what link.main and solve.main do after the DIM cases: ingest, convergence.csv, run_reeds(onlyra), reuse_stress_periods if no new stress periods. The batch then calls solve.py 2030 (which skips iteration 0 as finished and goes on with iteration 1), then 2035 and output processing as in the call script. Caveat: NY_W's sweep was cut short by the sleep; not rerun. Log: scratchpad `run_nyz90d_resume3.log`. Keep-awake requested for the session (idle sleep only).
- U116: "When this run continues, then run with the Empire Wind run": after run `v20261210_nyz90d_DIMnyZ90` ends, rebuild NY with Empire Wind 1 and run ReEDS-DIM against that build.
- C140 (DIM-Make, uncommitted; prepared while the run goes on, it reads only the published v2): Empire Wind 1 row restored in `states/NY/plant_bus_overrides.csv` (Gowanus 345 kV); NY `rep_period_settings.csv` `vre_techs` wind-ons;upv;wind-ofs and `cluster_weights` load_1/upv_1/wind-ons_1/wind-ofs_0 (the ReEDS default, note text changed to "ReEDS GSw_HourlyClusterWeights default"); `configs/ny_years_z90_v3.yaml` = copy of v2. Build `ny_years_z90_v3` to start when the run ends (not in parallel, because of the timed DIM solves), then a new ReEDS case on it.
- 2030i0 ingest on build v2 (22:51, after NY_LI reran): the capacity check that stopped v1 passed. The battery energy check stopped it: NY_W DIM 231.32 MWh vs ReEDS 251.32 MWh before additions. Cause: Willis Battery Storage (plant 63238, 20 MW / 20 MWh, EIA status OA "out of service but expected to return next calendar year") is in ReEDS unitdata.csv and not in the DIM fleet. DIM-Make excluded 224 NY units (9,769 MW over all years) by status; of those online in 2030: OA 26 units 212.9 MW, OS 43 units 772.0 MW (683 MW of it o-g-s). ReEDS `process_unitdata.py` treats OP, OS, OA and SB as operating and keeps them all in unitdata.csv.
- C141 (DIM-Make `tables/reeds_method/settings.csv`, uncommitted, shared by all regions; made while the user was away, FOR REVIEW): `operating_status_codes` OP;SB -> OP;SB;OA;OS with a new source note, so the Make fleet keeps the same status codes as ReEDS (U106 principle: a fleet difference from the ReEDS input is a Make-side issue). The old note said "ReEDS keeps OP only (b_aeo_cleaning.py)". Other regions' published systems are not rebuilt. DIM-Make tests: 143 passed.
- C142: run `v20261210_nyz90d_DIMnyZ90` (build v2) cannot pass the 2030 ingest and is left stopped; not enough hours before 8 am for a v2-fix run and an Empire Wind run, so the next build carries both changes. Build `ny_years_z90_v3` started 23:05 on 2026-12-11 with Empire Wind 1 (C140), the offshore netting (C136), the ReEDS-style offshore profile (C134) and C141. Then a new ReEDS case on v3.
- Build v3 attempt of 22:54 stopped in pcm_inputs: eight small hydro units newly kept by C141 had no 12 months of 2023 EIA-923 generation under their unit ids: Ogdensburg 52058 units 01, 02, 03, 05 (OA; EIA-923 reports them as generators 1, 2, 3, 5 with 12 months in 2023) and Herkimer 52057 units 01-04 (OS, 1.3 MW; EIA-923 reports zeros in 2021-2022 and blanks in 2023-2024).
- C143 (DIM-Make, uncommitted, FOR REVIEW; replaces C141): `operating_status_codes` is OP;SB;OA, not OP;SB;OA;OS. OA (expected to return) is what the battery check needs (Willis); OS (not expected to return; NY online 2030: 43 units, 772 MW, 683 MW o-g-s) stays left out until the user decides, because keeping it needs a ruling on Herkimer (no generation data; nothing estimated). ReEDS itself keeps OS, so DIM stays below ReEDS there, as in v1/v2 where the ingest accepted it. Four alias rows added to `states/NY/eia923_generator_aliases.csv` for Ogdensburg 01, 02, 03, 05 (same kind as the existing unit 04 row; note wording for approval). Build v3 relaunched 23:20 with --overwrite (only the failed partial v3 existed).
- Build `ny_years_z90_v3` published 2026-12-12 00:30 (5,231 s). Build questions open: 527 (v2: 523); not answered. Fleet check: Empire Wind 1 (68443, 810 MW, start 2027, zone NY_LI from its county, bus from the Gowanus override), Willis battery (63238, 20 MW / 20 MWh, OA) and the five Ogdensburg units are in `system/generators.csv`; 26 OA units, no OS unit.
- C144 (ReEDS, uncommitted): `dim_link_ny_z90.yaml` and `ny_z90_reeds_link_template.yaml` point at `ny_years_z90_v3`. New ReEDS case `v20261212_nyz90e_DIMnyZ90` started 00:38 (`runreeds.py -b v20261212_nyz90e -c tradelimit_dimstub -s DIMnyZ90 -r 1`), log scratchpad `run_nyz90e.log`. To watch at the 2030 ingest: Empire Wind 1 is in zone NY_LI by county (as in ReEDS) while its bus is at Gowanus in Kings County (NY_NYC area); not worked around.
- Run `v20261212_nyz90e_DIMnyZ90` (build v3) stopped 02:32 in the first DIM case (NY_W, DIM run folder `2026-12-12_005444`): ranked steps ended at 177.55 M$/yr (step 0 kept, 2.2% gain; relaxed bound 174.49 M$/yr, start plan 1.72% above it), then the first county-sweep step raised `xpress.SolverError ?9999 Critical error encountered during the MIP solve` after about 855 s. Cause not known: the Xpress log goes to the console of the run window and was not kept; no sleep or power event in the Windows log, 21 GB memory free afterwards, 13 GB disk free. The same code finished the NY_W sweep on build v2.
- C145 (run folder only): hand-off renamed `handoff/dim/2030i0_failed_0232`; `resume_from_2030.bat` (first two lines of the call script plus everything from the 2030 solve.py line on) started 02:34 (a first try at 02:33 did not find the script; relaunched with its full path) with all output, solver log included, written to scratchpad `run_nyz90e_resume.log`, so a repeat of the error can be diagnosed. No code changed, no error caught or retried in code.
- The 02:34 rerun stopped at 04:09 at the same point, now with the solver log (scratchpad `run_nyz90e_resume_oom.log`): Xpress `?20 Out of memory` in the first county-sweep step of NY_W (county 36055, 304 decisions freed; presolved 573,354 rows, 479,506 columns, 1,193 whole decisions). The solve ran "up to 20 threads and up to 31GB memory"; the heap reached 24 GB at 846 s and 29 GB at the failure (B&B tree itself 128 MB, 122 nodes), 47 s before the 900 s step limit. A better plan (175.95 M$/yr against 176.28) had just been found and was lost with the process. Ranked phase and start plan were identical to the 00:54 run (177.55 M$/yr, 1.72% above the 174.49 M$/yr bound). On build v2 the same county step finished in 1,196 s without the error.
- C146 (ReEDS `reeds/dim/links/dim_link_ny_z90.yaml`, uncommitted, FOR REVIEW): `runner_args` gets `--step-tree-threads 8` (an existing option of `run_county_steps.py`, sets Xpress MIPTHREADS on the step solves; default "solver" = all 20 threads), to keep the per-thread memory of the tree search inside the 32 GB of this computer. Not a model change, but under the 900 s step limit fewer tree threads can end a step at a different plan. No out-of-memory error is caught or retried in code. Hand-off renamed `handoff/dim/2030i0_failed_0409`; resume started 04:10, log scratchpad `run_nyz90e_resume2.log`.
- The 04:10 rerun with 8 tree threads passed all four DIM cases of 2030i0 on build v3 (no out-of-memory error): NY_W 04:10-06:22 (ranked 177.55 M$/yr, sweep ended after 7 steps), NY_E 06:22-06:45 (ranked 735.8 M$/yr), NY_NYC 06:45-06:47 (ranked 3,906 M$/yr), NY_LI 06:47-07:28 (ranked 71,341 M$/yr, i.e. unserved energy at the 100,000 $/MWh value of lost load; its one county step ended at the time limit with no plan). The ingest passed both reachability checks for the first time (07:28) and wrote `inputs_case/dim2030i1`; no new stress periods.
- The ReEDS re-solve 2030i1 with the DIM capacities fixed is infeasible (07:34, CPLEX "proven infeasible", also with dual simplex; solve.py_2030 returned 1). The conflict CPLEX lists sits in NY_NYC at stress step sy2023d249h018: NYC generation, battery charging, wind-ofs capacity limits and the NYC flows to NJ, NY_E and NY_LI. Capacities, ReEDS 2030i0 total -> DIM fix: NY_NYC gas 11,691 -> 7,387.5 MW (ReEDS had built 3,613 MW there, DIM built none), NY_NYC battery 1,833 -> 124 MW, NY_NYC wind-ofs 132 -> 810 MW, NY_LI wind-ofs 1,734 -> 707 MW, NY_LI pv 2,581 -> 207 MW, NY_LI battery 880 -> 491 MW, NY_E battery 1,327 -> 78 MW, NY_E wind-ons 3,005 MW -> not in the DIM table, NY_W pv 4,107 -> 3,162 MW.
- Empire Wind 1 zone: generators.csv carries it in NY_LI (its county, as ReEDS does) but the DIM capacity table reports its 810 MW under NY_NYC (its bus at Gowanus). The ingest did not flag it (wind-ofs can be built in NY_NYC in ReEDS). Not worked around; open with the user.
- Not changed, not rerun: the infeasibility is a method question (DIM zone cases accept unserved energy at the value of lost load and build less than ReEDS needs for its stress periods; ReEDS then cannot meet NYC with those capacities fixed). Run `v20261212_nyz90e_DIMnyZ90` is left stopped after 2030i0; 2035 not reached.
- U117 (2026-12-12): "Diagnose NYC first"; then "Diagnose then troubleshoot and then fix the empire issue, then rerun. Minimize work, and maximize runtime (24 hours is allowable)".
- NYC diagnosis (run `v20261212_nyz90e_DIMnyZ90`, 2030i0). ReEDS side: NYC load at stress step sy2023d249h018 is 13,999 MW (15,679 MW with the 12% margin); ReEDS met it in 2030i0 with 11,691 MW gas (3,613 MW new: 2,272 Gas-CC, 1,341 Gas-CT), 1,833 MW batteries and 4,655 MW of imports (NJ 1,628, NY_E 1,839, NY_LI 177, Canada DC 1,011). With the DIM fleet fixed (gas 7,387.5 MW, battery 124 MW, no new firm capacity) ReEDS cannot serve that step: infeasible.
- NYC diagnosis, DIM side: the NYC DIM case was rerun unchanged with plan pricing on (DIM run `2026-12-12_122153`, config `configs/reeds_link/diag_nyz90e_2030i0_NY_NYC_priced.yaml` = the link config plus a figures block; same plan, 3,906.0 M$/yr). Cost: unserved energy 2,417.7 M$/yr of the 3,906 (fuel and VOM 1,144, trade away from annual volume 317, away from stress-step value 17, existing FOM 128, new capital 7). Unserved: 19,235 MWh on representative days (one bus, 5 steps, peak 50 MW) and a stress-day peak of 4,058 MW (2,394 MW beyond the stress margin; 24 of 40 stress steps, 26 of 94 buses; 4,942 MWh at the stress weight = 494 M$/yr). At the worst step the fleet gave 6,564 MW (most on any step 7,661 MW) and imports 4,904 MW. Built: 46 MW battery, 19 of 173 line candidates; no hydrogen turbine (28 candidates, 419 MW units, 108 k$/MW-yr).
- Cause 1: NY candidates hold no new gas or coal (`exclude_candidates`, user decision 2026-11-11, New York law), while ReEDS in this case builds 3,613 MW of new gas in NYC by 2030. Cause 2: DIM prices a stress-step shortfall at the value of lost load times the stress weight (all stress steps together weigh 6 hours a year, user decision 2026-10-30), so shedding stress-day load costs 494 M$/yr and is cheaper than building for it; ReEDS has to serve stress-period load. The two models therefore disagree on whether stress-day load must be served, and the fixed DIM fleet leaves ReEDS short.
- C147 (ReEDS `inputs/capacity_exogenous/ReEDS_generator_database_final_EIA-NEMS.csv`, uncommitted, FOR REVIEW): Empire Wind 1 (68443) FIPS p36059 (Nassau, NY_LI) -> p36047 (Kings, NY_NYC), the county of its point of interconnection (Gowanus 345 kV, user decision 2026-12-11), so ReEDS places its 810 MW in the zone where the DIM network has it. One field of one row. Build v3 keeps p36059 / NY_LI in the FIPS and zone columns of its generators.csv (taken from the DIM-Make ReEDS mirror); DIM cases and the ingest go by the bus, so no rebuild for it.
- Seen, not changed: ReEDS also carries 924 MW of offshore wind in NY_LI from 2027 (wind-ofs_5) that is not in the DIM fleet; the DIM LI case built 707 MW of new offshore instead.
- NYC test 1 (DIM run `2026-12-12_122635`, value of lost load 10,000,000 $/MWh instead of 100,000, nothing else changed): still unserved (19,235 MWh on representative days unchanged; stress peak 3,485 MW, 1,823 MW beyond the margin), still no hydrogen turbine; it built 1,413 MW battery and 2,409 MW offshore wind. The unserved buses are not line pockets (most have several times the shortfall in line rating and unbuilt line candidates). So price was not what stopped the build, and "Cause 2" above is secondary.
- Cause found: the link template sets `invest.queue_limit: zone`. DIM then caps new builds per zone and tech group at the 2030 column of `interconnection_queues.csv` (NY_NYC: h2 0 MW, gas 370, battery 3,005, wind-ofs 7,536; NY_LI: h2 0, gas 0, battery 4,072, pv 36, wind-ofs 9,991). ReEDS keeps only the queue years below this_year + GSw_QueueConstraintYears (`copy_files.py`: 2026-2028 in this case), so its 2030 solve has no queue cap and builds 3,613 MW of gas in NYC against a 2030 queue of 370 MW. DIM is stricter than ReEDS in 2030, and with new gas left out its only firm candidate in NYC (hydrogen turbine) is capped at 0 MW. (For 2035 the table has no column and DIM would stop.)

#### ERCOT case and HPC package (forked Utah session, 2026-12-12)

Entries here are numbered TX-U / TX-C so they cannot collide with the New York session, which appends to this file at the same time.

- TX-U1 (2026-12-12): "please use these lessons to build ERCOT for DIM and then do a very quick (MIP >25%?) to test the run. Then package the ERCOT runs, UT in WECC, and NY in the northeast for runs on an hpc"; then "build and test so it is ready for tomorrow morning". Worked without plan approval, as told; every choice below is FOR REVIEW.
- TX-C1 (data handling, FOR REVIEW): no clearance for Texas was on file (only UT and NY). Read as covered by TX-U1, since the user named ERCOT and the build uses the same public sources (OSM, Census, EIA) as UT and NY. Same handling as UT/NY: logs, counts, ranges and run outputs only; no network tables read, no coordinates or electrical parameters printed. No NARIS/NTP data used.
- TX-C2 (DIM-Make, uncommitted): `raw/TX` is a directory junction to `C:/Users/MVANATTA/GitHub/DIM/raw/TX` (snapshot of 2026-11-16, 3.3 GB) instead of a copy, because C: had 11 GB free. Nothing was downloaded.
- TX-C3 (DIM-Make, uncommitted): `states/TX/years_settings.csv` added (the NY file with `inputs/TX/` paths). `states/TX/region.csv`: `reeds_zoneset` z90 -> z54, `native_non_utility_units` add -> leave_out, `no_bus_nearest_max_plant_mw` 0 -> 20 (the NY values, from the NY lessons). `configs/tx_years_z54_v1.yaml` = `configs/ny_years_z54_v3.yaml` with region TX and timezone America/Chicago. The scaffold answers of the 2026-11-18 build are otherwise unchanged.
- TX-C4 (zone set): z54, where ERCOT is two zones (`TX_ERCOT_E` 135 counties, `TX_ERCOT_W` 58), rather than z90 (six ERCOT zones), to keep the first ERCOT loop to two DIM cases. ReEDS footprint `GSw_Region interconnect/texas` (the two ERCOT zones only), so ERCOT has no AC neighbour in ReEDS; the rest of Texas (`TX_SPP`, `TX_MISO`, El Paso) is in the DIM-Make system but in no DIM case.
- TX-C5 (ReEDS, uncommitted): link files `reeds/dim/links/dim_link_tx.yaml` + `tx_reeds_link_template.yaml` (the NY z90 runner settings: rank then county, 900 s steps, 8 tree threads, stress departure price 10000, `dc-neighbours: none` for both zones) and a quick-test pair `dim_link_tx_quick.yaml` + `tx_reeds_link_template_quick.yaml` (county steps, at most 1 step, step gap 25%, `mip_rel_gap` 0.25, 600 s per step). The Utah link file and template were copied from the old scratchpad to `reeds/dim/links/dim_link_ut.yaml` and `ut_reeds_link_template.yaml` (only the template path changed) so they survive a scratchpad cleanup.
- TX-C6 (ReEDS, uncommitted): new cases file `cases_tradelimit_dimhpc.csv` with `DIMercot`, `DIMercotQuick` (ends 2030, quick link), `DIMutahWestReal` (now pointing at the copied Utah link file) and `DIMnyZ90`; `cases_tradelimit_dimstub.csv` was not edited (the NY session uses it).
- TX-C7 (ReEDS, uncommitted; new files `reeds/dim/hpc/make_hpc_package.py`, `setup_hpc.sh`, `submit_cases.sh`): the HPC package holds, for each repo, the base commit (must be on a remote branch), the tracked changes as a patch and the untracked files; the published DIM-Make systems the cases use; the county shape file; and the link files and cases file with the local folders replaced by tokens that `setup_hpc.sh` fills in on the HPC. `setup_hpc.sh` stops unless each clone is clean and at the base commit. Checked here: the ReEDS patch applies to the base commit (`git apply --check --cached`), tokens fill correctly. Not checked: anything on the HPC itself. Needed there by hand: conda environments `reeds` and `dim`, a full Xpress licence for the `dim` environment (the pip package alone carries a size-limited community licence), and the account in `reeds/hpc/srun_template.sh`.
- TX-C8 (ReEDS `reeds/dim/links/tx_reeds_link_template.yaml` and `..._quick.yaml`, uncommitted, FOR REVIEW): `invest.queue_limit` zone -> none, after the NY session's finding (its message of 2026-12-12) that `zone` makes DIM cap 2030 builds at the 2030 queue column while ReEDS applies queue years 2026-2028 only. The Utah template is left at `zone`, as it ran in `v20261209_utw6`; whether Utah should change too is open.
- NYC tests 2 and 3 (DIM runs `2026-12-12_123106` and `2026-12-12_123351`; configs `diag_nyz90e_2030i0_NY_NYC_noqueue*.yaml`). Queue cap off, value of lost load 100,000 $/MWh: 1,829 MW hydrogen turbines and 22 MW battery built, no unserved energy on representative days, cost 1,777.5 M$/yr (was 3,906.0), but stress days still shed up to 2,311 MW (648 MW beyond the margin; 108 M$/yr, cheaper than building for it). Queue cap off and 10,000,000 $/MWh: 4,109 MW hydrogen turbines and 46 MW battery, stress peak unserved 55 MW (0 MW beyond the margin), cost 2,237.4 M$/yr.
- C148 (ReEDS `reeds/dim/links/ny_z90_reeds_link_template.yaml`, uncommitted, FOR REVIEW): `invest.queue_limit` zone -> none, because ReEDS applies no queue cap in the solve years of this case (2030, 2035; its queue years are 2026-2028), so DIM no longer caps what ReEDS may build. NY template only; no shared code changed.
- C149 (same file, FOR REVIEW; a parameter of the user's, changed while the user was away): `settings.voll_usd_per_mwh` 100,000 -> 10,000,000 for the ReEDS-linked NY runs only (the published system keeps 100,000). Reason: ReEDS has to serve stress-period load with its margin and has no unserved-energy option, so a DIM fleet that sheds stress-day load leaves the ReEDS re-solve infeasible; at 100,000 $/MWh and a stress weight of 6 h/yr DIM sheds 648 MW beyond the margin in NYC even with the queue cap off (test 2), at 10,000,000 it does not (test 3). Not tested for the other three zones. Alternative not taken: keep 100,000 and accept that the re-solve may be infeasible again.
- New ReEDS case `v20261212_nyz90f_DIMnyZ90` launched 12:37 from the first solve year; that launch failed at once (WinError 32: `inputs/profiles_cf/cf_upv_reference.h5` in use by another process, the Texas DIM-Make build of the TX session, while ReEDS re-links its remote files at every launch), so the launch is retried each minute until the file is free (only for that error) (needed because C147 changes a ReEDS input), on build v3 with C146 (8 tree threads), C147, C148, C149. Log scratchpad `run_nyz90f.log`. Run `v20261212_nyz90e_DIMnyZ90` left as it stopped. Diagnostic DIM run folders of today 12:21-12:36 and the four `diag_nyz90e_*` configs in DIM-v2 `configs/reeds_link/` are kept.
- Run `v20261212_tx1_DIMercotQuick` stopped at 12:39 in `transmission.py`: "GSw_TradeLimit=1 but no historical boundary has both regions inside this run". ERCOT alone is one trade-limit region (transreg ERCOT), so no boundary exists to limit.
- TX-C9 (`cases_tradelimit_dimhpc.csv`, FOR REVIEW): `DIMercot` and `DIMercotQuick` run with `GSw_TradeLimit` 0 and `GSw_TradeLimitPartialRegions` 0. The ERCOT cases therefore test the ReEDS-DIM loop but not the trade limit; a footprint with ERCOT's DC neighbours (SPP, the West, MISO) would be needed for that and was not set up.
- Build `tx_years_z54_v1` (started 12:28) stopped at 12:39 in the generators stage: `foreign_plants.csv` lists three plants with no units in the build (EIA 10789, 50625, 50973: MISO-area industrial cogeneration in the Beaumont / Port Arthur area). They are non-utility units outside the ReEDS database, so `native_non_utility_units = leave_out` (TX-C3) already leaves them out.
- TX-C10 (DIM-Make `states/TX/foreign_plants.csv`, uncommitted, FOR REVIEW): those three rows removed (30 -> 27 rows). If `native_non_utility_units` goes back to `add`, the three rows must be restored (git has them), or the plants would enter the ERCOT-only build.
- Second build attempt (12:40) passed generators but stopped at 12:54 in pcm_inputs: `node_flat_mw.csv` has no rows. Cause: Texas places no industrial load at sites (user decision 2026-11-19 "Population, no sites": `msha_canvass`, `industrial_oilgas_categories`, `eia860m_industrial_sectors` all none) and, with `native_non_utility_units = leave_out`, has no direct-use units either, so the flat-load table is legitimately empty (manifest `industrial_fraction_placed_at_sites` 0.0). No earlier region reached pcm_inputs in that state.
- TX-C11 (DIM-Make shared code, uncommitted, FOR REVIEW): `dimmake/build_pcm_inputs.py` `native_node_load` accepts an empty `node_flat_mw.csv` only when the node-load manifest says 0 of the industrial fraction is placed at sites (otherwise it raises), prints that there is no flat load, and returns the node-share load alone. `dimmake/build_years.py` raises on a model year without flat rows only when the flat table has rows for other years. Regions with flat load take the same path as before.
- `configs/tx_years_z54_v1_resume.yaml` (stages hierarchy to unit_limits false) resumes build `tx_years_z54_v1` from pcm_inputs on the stage builds of the 12:40 attempt.
- Build `tx_years_z54_v1` published 13:44 on 2026-12-12 (`DIM-Make/inputs/TX/tx_years_z54_v1`, 132 MB; resumed part 2,889 s, earlier stages about 14 min).
- ReEDS run `v20261212_tx2_DIMercotQuick` (trade limit off) solved 2010-2025 and 2030i0 in about 18 min and wrote the 2030i0 hand-off (including the new `reeds_gen_total.csv` and `reeds_storage_in_total.csv`, their first live use), then stopped at 12:57 because the Texas system was not yet published. Hand-off renamed `handoff/dim/2030i0_stopped_1257`; `resume_from_2030.bat` (first two lines of the call script plus everything from the 2030 block on) started 13:46.
- Resume of 13:46 stopped in the trade script for TX_ERCOT_E: "border buses not placed outside the state" for 4 buses. They are the four ERCOT seam ties of `states/TX/seam_ties.csv` (user decision 2026-11-20: two DC ties with SPP, a DC tie and a VFT with Mexico), in-state buses in `export_buses.csv`. With `GSw_Region interconnect/texas` ReEDS has no flow on those ties. (The error message printed the four bus identifiers into the ReEDS log; names only.)
- TX-C12 (DIM-v2 `input_processing/reeds_neighbour_trade.py`, shared, uncommitted, FOR REVIEW): new option `--in-state-export-buses stop|no_trade` (default stop = the old behaviour). `no_trade` leaves export buses that are not outside-state sites without neighbour trade and prints their count. The Texas link files set `no_trade`. Consequence: the ERCOT cases model no exchange over the SPP and Mexico ties.
- Next stop, same script: the network has AC border buses from TX_ERCOT_E facing `TX_MISO` (38 buses) and from TX_ERCOT_W facing `TX_SPP` (16 buses), zones outside the ReEDS footprint. The ERCOT-connected network reaches into counties that z54 assigns to the MISO and SPP parts of Texas (zones follow counties, the ERCOT seam does not).
- TX-C13 (same script, FOR REVIEW): new option `--no-trade-neighbours <zone,...>` (default none). Border buses facing the named zones carry no neighbour trade (count printed); it raises if a named zone has no border bus or if ReEDS has flow with it. Texas link files: TX_ERCOT_E `TX_MISO`, TX_ERCOT_W `TX_SPP`. Consequence: the ERCOT-connected buses, load and plants in those counties are in no DIM case and the lines to them end at the zone edge. Open: whether such counties should instead be re-assigned to the ERCOT zones in DIM-Make. Trade script dry run on the 2030i0 hand-off: TX_ERCOT_E imports 74,329,123 MWh from TX_ERCOT_W over 7,150.8 MW (36 border buses on each side).
- Third resume (13:47): both trade scripts passed and the first DIM case (TX_ERCOT_E) started, then stopped in `dimv2/prepare_case.py` `bus_load`: "the flat load has no row for weather year and month (2009, 7)" - the same empty flat-load table as TX-C11, now on the DIM-v2 side.
- TX-C14 (DIM-v2 `dimv2/prepare_case.py`, shared, uncommitted, FOR REVIEW): `bus_load` returns the bus-share load alone, with a printed line, when the model year's flat-load table has no rows at all; a table with rows is checked as before. DIM-v2 tests after TX-C12/13: 136 passed.
- Fourth resume (13:50) stopped in DIM-v2 `reeds_handoff.py`: `prm.csv` has no planning reserve margin for `TX_MISO`, `TX_SPP`. DIM-v2 asked ReEDS for the margin of every zone of the system; the Texas system holds those two zones (TX-C13), which are outside the ReEDS footprint.
- TX-C15 (DIM-v2 `dimv2/reeds_handoff.py`, shared, uncommitted, FOR REVIEW): new `prm_zones`: a case with `scope.level: zone` takes the ReEDS reserve margin of its scope members only; any other case still takes it for every zone of the system. For UT and NY the result is the same value as before unless zones of one system carry different margins (then the old code stopped and the new one uses the member's own margin).
- Fifth resume (13:52) stopped in DIM-v2 `read_neighbour_trade`: the zone border buses of `neighbour_buses.csv` must equal the scope ends of all branches that leave the scope, and TX-C13 had dropped the no-trade ones. (The error printed bus identifiers into the ReEDS log and my console; names only.)
- TX-C16 (DIM-v2, shared, uncommitted, FOR REVIEW; completes TX-C13): the trade script writes the no-trade border buses to `no_trade_buses.csv` in the trade folder (only when there are any); `dim/core_exports.py` `read_neighbour_trade` reads that file when it is present, requires its buses to be scope ends of crossing branches and not also trading, counts them towards the scope-end check, and adds a flag with their count. No capacity or flow is written for the no-trade neighbours (ReEDS has none), so nothing is invented for them.
- Sixth resume (13:54) stopped in the new TX-C16 check: 9 of the 38 no-trade border buses of TX_ERCOT_E are not scope ends in the DIM case (they are not among the case's buses; Texas has load on other network islands, `extra_load_islands` 1;2;3;4, user decision 2026-11-20). TX-C16 amended: no-trade buses outside the run scope are counted in the flag and otherwise ignored; a no-trade bus inside the scope that is not a scope end still raises.
- Seventh resume (13:56) passed the trade tables and stopped in the load scaling: "the ReEDS zonal load has no zones" for the Texas zones outside the footprint. `dim/core_inputs.py` scaled the bus load of every zone of the system to ReEDS, then kept the run's buses.
- TX-C17 (DIM-v2 `dim/core_inputs.py`, shared, uncommitted, FOR REVIEW): the load scaling now takes only the buses of the zones that have a bus in the run (all buses of those zones, in or out of the run, as before), and raises if a bus of the run is left without scaled load. Zones are scaled independently, so UT and NY cases get the same loads as before.
- Eighth resume (13:58): the TX_ERCOT_E case passed case set-up (trade tables, reserve margin, load scaling) and stopped building the model: "Unable to allocate 13.2 GiB for an array with shape (56, 6552, 4845)" in `dim/core_model.py` `add_dc_power_flow` (56 model steps; the two other numbers are the case's branch and bus counts). This 32 GB machine had about 17 GB free, with the NY session's DIM solves running. Not a data problem; the z54 ERCOT East zone is too large for this machine in one DIM case.
- TX-C18 (FOR REVIEW): the quick local test links TX_ERCOT_W only (`dim_link_tx_quick.yaml` `reeds_zones: [TX_ERCOT_W]`); TX_ERCOT_E stays free in ReEDS in that test. The full link file `dim_link_tx.yaml` (both zones) is kept for the HPC, where the East case needs a large-memory node; it is untested for East beyond case set-up. Open: a z90 build (six ERCOT zones) would give smaller DIM cases.

### 2026-12-12 14:40 — run `v20261212_nyz90f_DIMnyZ90`: first stop and resume
- Launch went through at 12:38 (second try, once the Texas build released `cf_upv_reference.h5`). ReEDS reached 2030 at 13:03.
- 2030i0 NY_W DIM case (`DIM-v2/runs/NY/2030/ranked_then_county_steps_tx_on/2026-12-12_130313`): ranked phase ended at 190.50 M$/yr (start plan 193.25, lower bound 174.49; steps 1 and 2 ended with no plan inside 900 s). The process then died at 14:27:58, 50 s into the relaxed whole-system solve that opens the county sweep: Windows application log shows an access violation (0xc0000005) in `xprs.dll`. No Python traceback, no Windows memory-exhaustion event. The same solve passed at 13:03–13:20 in the same run. A Texas DIM case (`v20261212_tx2_DIMercotQuick_2030i1_TX_ERCOT_W`, 8.5 GB) had started on the same machine at 14:16. Cause not proven.
- **C150** — No setting changed. `handoff/dim/2030i0` renamed `2030i0_failed_1428`; case resumed from the 2030 solve with `resume_from_2030.bat` (14:40), output captured.
- Quick ERCOT test passed: run `v20261212_tx2_DIMercotQuick` (ninth resume, 13:59-14:53) converged in 2030 and finished through reporting. Convergence: i1 capacity change 0.0 MW, flow change 10,111.7 GWh; i2 0.0 MW / 0.0 GWh, converged. Three DIM cases for TX_ERCOT_W (DIM runs `runs/TX/2030/county_steps_tx_on/2026-12-12_140024`, `_141608`, `_143328`; 12 to 17 min each). First case: 1,690 of 8,345 buses kept; relaxed bound 6,269.4 M$/yr solved in 356 s; start plan 6,276.9 M$/yr, 0.12% above the bound (4 unit builds, 11 new lines, 4 reconductors); the single county step found nothing cheaper. Test settings: one county step, step gap 25%, `mip_rel_gap` 0.25.
- Fleet, 2030, TX_ERCOT_W (MW; ReEDS free -> linked = DIM): battery 6,360.3 -> 5,586.7; gas 6,235.6 -> 9,040.4; hydro 58.0 -> 58.0; pv 20,499.5 -> 12,660.7; wind-ons 20,542.8 -> 19,963.7. TX_ERCOT_E (free in this test) moved with it: gas 62,452.3 -> 59,882.2, pv 41,133.2 -> 42,301.4, wind-ons 15,966.7 -> 20,062.4. `reeds_rsc_excess.csv` empty.
- Seen, not resolved (FOR REVIEW): DIM's 2030 PV in TX_ERCOT_W (12,660.7 MW) is below ReEDS's PV before 2030 investment (14,451.4 MW), so the DIM-Make West fleet holds about 1,790 MW less PV than ReEDS's existing fleet. Candidate causes not yet checked: the ERCOT-connected plants in counties of `TX_SPP` that are in no DIM case (TX-C13), units held out for starting after the model year, and county-versus-bus zone assignment. The ingest capacity check passed and the ReEDS re-solve was feasible.
- Not tested: TX_ERCOT_E as a DIM case (memory, TX-C18); 2035; the full runner settings of `dim_link_tx.yaml`; per-stress-step imports. Routine post-processing messages in the run (`reeds_to_rev.py` could not reach the supply-curve share, three `single_case_plots.py` plots failed) are not from the link.
- Tests after all changes of today: DIM-v2 136 passed, DIM-Make 143 passed.
- HPC package written 14:58: `ReEDS_main/runs/hpc_package_20261212` (425 MB): cases `DIMercot`, `DIMercotQuick`, `DIMutahWestReal`, `DIMnyZ90`; systems `tx_years_z54_v1`, `ut_years_v6`, `ny_years_z90_v3`; ReEDS base commit 733df306 (on `origin/mv/interconnection_limit`) plus patch and 29 untracked files; DIM-v2 base commit 70ec693 (on `origin/main`) plus patch. Both patches apply to their base commits (`git apply --check --cached`). It holds the NY link files as they were at 14:58 (`queue_limit: none` in the NY template, set by the NY session); rerun `make_hpc_package.py` into a new folder after further NY or code changes. Nothing was copied off this machine. Not tested: anything on Linux or the HPC (the link code has only run on Windows).

### 2026-12-12 18:20 — run `v20261212_nyz90f_DIMnyZ90`: 2030i0 DIM passed, ReEDS re-solve infeasible again (stopped, waiting on user)
- Resume from 2030 (14:40) passed all four DIM zone cases (NY_W `2026-12-12_143032`, NY_E `_170731`, NY_NYC `_173330`, NY_LI `_173529`) and the ingest; no solver crash this time.
- DIM fix for NY_NYC 2030: gas 7,387.5 MW, h2 4,109.2 MW, battery 124.4 MW, wind-ofs 810 MW, pv 14.8 MW.
- ReEDS 2030i1 re-solve: CPLEX proven infeasible (17:41), conflict again in NY_NYC at stress step `sy2023d249h018` (load with margin 15,678 MW; import limits NJ 1,628, NY_E 1,839, NY_LI 176.7; Canada 1,010.9).
- Cause found: the two models derate firm capacity differently on stress steps. ReEDS: `avail = (1 - outage_forced_h) * (1 - outage_scheduled_h)` (`2_temporal_params.gms`); at this step gas-cc 0.959 x 0.943, gas-ct and h2-ct 0.961 x 0.946, o-g-s forced 0.143. DIM: `1 - forced_outage_rate` from the ReEDS static forced rates only (`core_inputs.hourly_availability`, `core_invest.candidate_availability`); no scheduled outage. DIM therefore sizes NYC to a requirement ReEDS cannot meet with the same MW; my estimate of the gap is 500-600 MW (about 5% of 11.5 GW gas + h2), not computed exactly.
- No change made. Options put to the user: (A) DIM takes ReEDS's own stress-step availability per tech and zone through the handoff (code in ReEDS export and DIM-v2); (B) raise DIM `stress_prm` (config only, approximate); (C) drop scheduled outages from ReEDS stress steps in linked runs.

### 2026-12-12 22:45 — stress-step availability from ReEDS in DIM (U118, C151–C153)
- **U118** — User chose option A ("Yes, build it"): DIM takes ReEDS's stress-step availability through the handoff.
- **C151** — ReEDS side: `reeds/dim/export.py` `copy_stress_availability` writes `stress_availability.csv` (i, r, h, available) into the handoff, `available = (1 - outage_forced_h) * (1 - outage_scheduled_h)` from `inputs_case/stress{t}i{iteration}`; raises if a forced-outage row has no scheduled-outage row. `reeds/dim/launch.py` adds `stress_availability` to the config's `reeds_handoff` block.
- **C152** — DIM-v2 side: `dimv2/reeds_handoff.py` accepts the optional key `stress_availability` and copies the file to the case as `reeds_stress_availability.csv` (key optional so link configs written by older run copies still load; the run summary records which source was used). `dim/reeds_load.py` gains `read_reeds_stress_availability`, `reeds_outage_tech`, `apply_reeds_stress_availability`; `dim/core_inputs.py` and `dim/core_invest.candidate_availability` apply it on stress steps to units and candidates of treatment thermal and engine, by lower-case DIM tech (or lower-case ReEDS financial name) and the zone of the bus; a missing row raises. FOR REVIEW: hydro and storage keep the static forced outage rate (ReEDS treats dispatchable hydro through other equations; battery differs by at most 1.4 points) — these remain possible sources of mismatch.
- Check on NY_NYC 2030 (`diag_nyz90f_2030i0_NY_NYC_stressavail.yaml`, DIM run `2026-12-12_223412`): MW built 6,200 (16 units) against 4,155 (8 units) without it; cost 2,448 M$/yr against 2,237. At the conflict step ReEDS availability is gas-cc 0.904, gas-ct and h2-ct 0.909, o-g-s 0.591, so my earlier 500-600 MW gap estimate was too low. DIM-v2 tests: 136 pass.
- **C153** — Run f resumed from 2030 (22:45) with iteration 0 forced to run again: set aside `handoff/dim/2030i0`, `convergence.csv`, `inputs_case/dim2030i1`, `inputs_case/stress2030i1`, `g00files/..._2030i1.g00` (all renamed with `infeasible_1741`); new `export.py` and `launch.py` copied into the run's code copy.
- TX-U2 (2026-12-12, answer to "Should I build ERCOT at the z90 zone set so the DIM cases are smaller?"): "Yes, build z90".
- TX-C19 (DIM-Make, uncommitted): `states/TX/region.csv` `reeds_zoneset` z54 -> z90 (the published z54 build is unaffected; a z54 rebuild needs the key set back). `configs/tx_years_z90_v1.yaml` = the z54 config with `init.zoneset: z90`. Build `tx_years_z90_v1` published 23:49 (4,701 s; validation 0 blocking, 0 for review). ERCOT at z90 is four zones: `TX_N` (55 counties), `TX_S` (67), `TX_HOU` (8), `TX_W` (60).
- TX-C20 (ReEDS, uncommitted): link files `dim_link_tx_z90.yaml` + `tx_z90_reeds_link_template.yaml` and the quick pair `dim_link_tx_z90_quick.yaml` + `tx_z90_reeds_link_template_quick.yaml` (settings as the z54 files; zones TX_N, TX_S, TX_HOU, TX_W in that order; no-trade neighbours TX_N: TX_MISO, TX_SPP; TX_HOU: TX_MISO; TX_W: TX_EP, TX_PAN; TX_S none). Cases `DIMercotZ90` and `DIMercotZ90Quick` added to `cases_tradelimit_dimhpc.csv` (as the z54 cases with `GSw_ZoneSet z90`). ReEDS run `v20261212_tx3_DIMercotZ90Quick` wrote its 2030i0 hand-off and waited for the build.
- Trade script on the z90 hand-off stopped with "buses with lines into two neighbouring zones" (NotImplementedError) in TX_N, TX_S and TX_W: one bus each with lines into two traded ERCOT zones.
- TX-C21 (DIM-v2 `input_processing/reeds_neighbour_trade.py`, `dim/core_exports.py`, `dim/core_inputs.py`; shared, uncommitted, FOR REVIEW): the trade script writes one border link per zone for such a bus (prints their count) instead of stopping. `read_neighbour_trade` takes a new required argument `zone_of_bus`; when no bus faces two zones the link limits are computed as before (the bus's crossing ratings); when one does, each zone border link is limited by the ratings of the branches from its bus into its own neighbour zone, a link with no such branch raises, and a flag reports the count. UT and NY cases have no such bus (the old script would have stopped), so they are unchanged. DIM-v2 tests: 136 passed. Trade script dry run, 2030, net import MWh: TX_N 47,436,001; TX_S -1,028,492; TX_HOU 26,688,814; TX_W -73,096,323 (sum 0).
- z90 quick run, first resume (23:55): the TX_N case (2,185 buses, 2,738 branches in the case) solved its relaxed problem in 1,448 s (52,501 M$/yr), then stopped at 00:21 building the next model: "Unable to allocate 1.25 GiB". The machine was short of memory (about 10 GB free at the start; the NY session's DIM solve held 9.5 GB). Not a data problem.
- TX-C22 (FOR REVIEW): the local z90 quick test links TX_HOU, TX_W and TX_S (`dim_link_tx_z90_quick.yaml`); TX_N stays free in ReEDS in that test and is left for the HPC with the full link file `dim_link_tx_z90.yaml` (all four zones). TX_N's relaxed cost is high next to TX_ERCOT_W's 6,269 M$/yr at z54; whether that is unserved energy was not checked.

### 2026-12-13 03:15 — run f: stress conflict gone, re-solve now infeasible on the NY RPS (stopped, waiting on user)
- Restart of 22:45 ran 2030 iteration 0 in full with the ReEDS stress availability: four DIM zone cases (NY_W `2026-12-12_223747`, NY_E `2026-12-13_021058`, NY_NYC `_023936`, NY_LI `_024132`) and ingest passed, no solver crash.
- DIM fix 2030: NY_NYC h2 5,987 MW, gas 7,387.5; NY_LI h2 1,000 MW, battery 2,340, wind-ofs 684, pv 1,722; NY_W pv 3,162, wind-ons 3,478; NY_E pv 1,062.
- ReEDS 2030i1 re-solve: infeasible (02:5x). The conflict no longer contains a stress timeslice. It contains `eq_REC_Requirement(RPS_All,NY,2030)`, the REC generation rows of every NY renewable, representative-period load of all four zones and the DIM capacity fixes of pv, wind, hydro and h2.
- Cause: DIM runs with `rps_policy none` and `ces_policy none` (user decision 2026-10-28, simple native run), ReEDS enforces the New York RPS as a hard constraint, and the DIM fix leaves ReEDS no freedom to add renewables.
- No change made. Options put to the user: DIM `rps_policy state` / `ces_policy state` in the NY link template (each zone case would apply the state share to its own zone); or leave pv and wind out of the ReEDS capacity fix; or allow the ACP in ReEDS.
- z90 quick run `v20261212_tx3_DIMercotZ90Quick`, second resume (00:23-05:15 on 2026-12-13), zones TX_HOU, TX_W, TX_S linked, TX_N free: all twelve DIM cases solved (four rounds of three; about an hour a round) and every ReEDS re-solve was feasible, with linked ReEDS = DIM in the three zones each round. The loop did NOT converge within `GSw_DIM_IterateMax` 3: capacity change / flow change were 3,990.0 MW / 24,555.3 GWh (i1), 1,135.9 / 7,769.9 (i2), 3,136.4 / 3,235.7 (i3); ReEDS logged "DIM capacity did not converge for 2030 in 4 iterations" and went on to reporting. Largest movers between the last two rounds (MW, DIM i3 -> i4): TX_S gas 18,208 -> 15,072 and battery 9,430 -> 7,378; TX_S pv 12,623 -> 14,493; TX_HOU pv 5,389 -> 6,194. TX_N (free) gas rose 18,494 -> 27,244 over the rounds. Test settings (one county step, 25% gap) leave DIM plans loose, which may be the cause; not checked with the full settings.
- The run ended with ReEDS's check "Your system cost error is 0.0207, which is too big!" (reporting); not investigated.
- HPC package rebuilt 05:20 on 2026-12-13 as `ReEDS_main/runs/hpc_package_20261213` (557 MB; the 2026-12-12 package was deleted): cases `DIMercotZ90`, `DIMercotZ90Quick`, `DIMercot`, `DIMercotQuick`, `DIMutahWestReal`, `DIMnyZ90`; systems `tx_years_z90_v1`, `tx_years_z54_v1`, `ut_years_v6`, `ny_years_z90_v3`. It carries the code of both sessions as of 05:20 (including the NY session's stress-availability hand-off, C151-C153); both patches apply to their base commits. In the package `DIMercotZ90Quick` links three zones and `DIMercotQuick` one (the local test settings); `DIMercotZ90` and `DIMercot` link all ERCOT zones and are untested for TX_N and TX_ERCOT_E.

### 2026-12-13 09:30 — RPS on in DIM zone cases: not possible with the county-steps runner as it stands (U119)
- **U119** — User chose "Yes, RPS on" (DIM `rps_policy state`, `ces_policy state` for New York).
- Test on NY_NYC (`diag_nyz90f_2030i0_NY_NYC_rps.yaml`): `run_county_steps.py` stops at once in `dim/decomp_regions.check_regional_support` with "the regional split does not cover these inputs yet: ['policy.rps', 'policy.ces']". The runner refuses statewide policies by design (`STATEWIDE_POLICY_PARTS`). My statement that this option was config only was wrong.
- Template change reverted (`ny_z90_reeds_link_template.yaml` has no rps/ces lines again). The guard was not removed. Run f stays stopped at 2030.

### 2026-12-14 — whole-state NY case for the HPC (U120, U121; plan put to the user, nothing built)
- **U120** — User chose "Add RPS to runner". Investigation: the core builder already adds RPS/CES to whole-system models; the county-steps runner's guard refuses them because some plan methods split regions. In a one-zone case the core RPS would require the state share from generation inside that zone (imports carry no credit), which NYC cannot meet. Plan with a ReEDS-apportioned floor per zone was put to the user.
- **U121** — User: "please package for an hpc solve of the whole state together to avoid this issue." This replaces the per-zone RPS plan.
- Found: the link runs exactly one DIM case per zone (`launch.write_config` refuses scope members from the template; `write_neighbour_trade`, `previous_year_dim_run` and `ingest.fleet_in_service_by_group_and_zone` are keyed by one zone; `input_processing/reeds_neighbour_trade.py` takes one `--zone`). A whole-state case therefore needs new code in both repos before it can be packaged. Plan put to the user for confirmation.

### 2026-12-14 — check of the Texas runs: does the loop iterate (U122)
- **U122** — User: "check the TX branch to see if it can iteratively run". There is no separate Texas git branch; the Texas work is uncommitted in the same working trees. Checked from the run folders.
- `v20261212_tx2_DIMercotQuick` (z54, TX_ERCOT_W linked, quick settings): 2030 converged at iteration 2 (`convergence.csv`: i1 0.0 MW / 10,111.7 GWh, i2 0.0 / 0.0, converged); 15 optimal LP statuses, 0 infeasible; reporting outputs written.
- `v20261212_tx3_DIMercotZ90Quick` (z90, TX_HOU, TX_W, TX_S linked, TX_N free, quick settings): iterations 0-3 all completed; capacity change 3,990 -> 1,136 -> 3,136 MW, not converged within `GSw_DIM_IterateMax` 3; ReEDS went on to reporting. In each of iterations 1-3 the barrier solve returned infeasible with "Problem is feasible; no conflict available" and the existing dual-simplex re-solve (`cplex.op9`) was optimal. In New York both solves were infeasible with a real conflict.
- Texas cases are one DIM case per zone, as New York's; no whole-state case exists there either.

### 2026-12-14 — whole-state New York case built and packaged for the HPC (U123, C154–C159)
- **U123** — User approved the whole-state plan ("Yes, build it").
- **C154** — DIM-v2 `input_processing/reeds_neighbour_trade.py`: `--zone` takes one zone or a comma-separated list. Lines between member zones stay inside the model; only lines to other zones, the DC lines of `--dc-neighbours` and the Canadian ties become border trade. A DC neighbour that is a member zone raises. Check: one zone (NY_NYC) gives byte-identical `neighbour_trade.csv`, `neighbour_buses.csv` and `neighbour_stress_import.csv` to the files of run f; the four NY zones together give ten neighbours (CT, CT_LCC, MA, NJ, NJ_LCC, PA_W, VT and three Canadian ties), net import 34,271,876 MWh in 2030.
- **C155** — ReEDS `reeds/dim/launch.py`: optional link key `case_zones` (a list of zone lists that places every zone of `reeds_zones` in exactly one DIM case; without it every zone is its own case as before). One trade folder, config and DIM run per case, named by the member zones joined with `-`. Per-zone trade options are combined: the list options (`dc-neighbours`, `canada-landing`, `no-trade-border-counties`, `no-trade-neighbours`) are joined, any other option must be equal across the members or the link raises. The previous-year DIM run must be the same for all members. `run_zone` renamed `run_case`.
- **C156** — ReEDS `reeds/dim/ingest.py`: a DIM run shared by several zones is split by the zone of each unit's bus; fleet outside the case's zones still raises. Check on the NY_NYC run of 2026-12-13: same totals with the one-zone and the four-zone case list.
- **C157** — DIM-v2 RPS and CES in the county-steps runner: `decomp_regions.check_regional_support` takes `whole_system_policy_parts`; `dimv2/case.read_county_case` passes `("rps", "ces")`; `run_county_steps.py` raises if reduced steps (`--step-reduce-rings`) are asked for with an RPS or CES. Basis: with rings `none` the ranked and county steps build every model with `build_joint_check` -> `build_monolithic` -> `build_investment_model`, which adds the policy constraints; the region-split builders are used by other plan methods only. Not verified by a solve.
- **C158** (FOR REVIEW) — new link files `dim_link_ny_z90_state.yaml` (as `dim_link_ny_z90.yaml` plus `case_zones: [[NY_W, NY_E, NY_NYC, NY_LI]]`, `--step-seconds` 900 -> 3600, `--max-seconds` 14400 -> 86400; both time limits are my guesses for a case about twice the size of NY_W) and `ny_z90_state_reeds_link_template.yaml` (as the z90 template plus `rps_policy: state`, `ces_policy: state`; this reverses the 2026-10-28 "no RPS, no CES" setting for this case only). New case `DIMnyZ90State` in `cases_tradelimit_dimhpc.csv` (as `DIMnyZ90` with the new link file).
- Local check of the whole-state case (inputs only, no solve): DIM reads 2,318 of 2,318 buses, 329 thermal and engine units on the ReEDS stress availability, "RPS 70% of served load (rps_fraction.csv NY row 2030); hard constraint", "CES 70% of served load (ces_fraction.csv NY row 2030); hard constraint". DIM-v2 tests 136 pass (`tests/test_dimv2.py` calls of the trade functions changed to the list form).
- **C159** — HPC package `runs/hpc_package_20261214` (557 MB; `hpc_package_20261213` left in place): cases `DIMnyZ90State`, `DIMnyZ90`, `DIMercotZ90`, `DIMercotZ90Quick`, `DIMercot`, `DIMercotQuick`, `DIMutahWestReal`. Both patches apply to their base commits (ReEDS 733df306, DIM-v2 70ec693). Nothing copied off this machine.
- Not tested: any solve of the whole state (not possible on this machine); the ReEDS re-solve with a whole-state DIM fleet; 2035 carry-over for a multi-zone case; anything on Linux. Known differences that may still break the re-solve (FOR REVIEW): DIM gives no RPS credit to imports while the ReEDS conflict listed `can-imports` among the NY REC rows; ReEDS has solar and wind carve-outs only if `rps_fraction.csv` gives them (not checked for NY); hydro and storage keep static outage rates on stress steps.
- Recheck after the NY session's multi-zone case change (C154-C159), 2026-12-14: the Texas z90 trade script was re-run on the new code against the hand-off of `v20261212_tx3_DIMercotZ90Quick` (2030i0). TX_HOU, TX_W and TX_S give files identical to the ones that run used; TX_N runs and gives the same net import as before (47,436,001 MWh). DIM-v2 tests: 136 pass. The NY session's package `runs/hpc_package_20261214` holds all Texas and Utah cases, link files and systems, its two patches equal the current working trees and apply to the base commits, and no local path is left in its link or cases files. It supersedes `runs/hpc_package_20261213`. No Texas or Utah ReEDS-DIM loop has been run on the new launch code (`run_case`, `case_zones`).

### 2026-12-16 — ReEDS outage rates on every DIM step; contracted and scheduled DC lines (TX-U3–TX-U9, TX-C23–TX-C28)
- **TX-U3** — User, on Utah coal running far more in DIM than in ReEDS: "Yes, plan it" (ReEDS outage rates on DIM's representative steps); then "Go ahead" without picking names or scope, so the "stress_availability" names were kept and the scope stays thermal and engine units.
- **TX-C23** (ReEDS `reeds/dim/export.py`; DIM-v2 `dim/reeds_load.py`, `dim/core_inputs.py`; uncommitted) — the export writes (1 - forced) x (1 - scheduled) for `inputs_case/rep/` and `inputs_case/stress{t}i{n}/` together (raises if a timeslice is in both, or a scheduled rate is missing); DIM applies it on every step and raises if a step has no row. Hand-offs written before this change hold stress rows only and now stop DIM, so both repos must be pulled together. Utah 2030i2 (utw6 hand-off, same runner settings, local): coal 36.73 -> 31.47 TWh, gas-CC 0 -> 5.51 TWh (ReEDS 2030i2: coal 25.33, gas 13.69); plan cost 962.8 -> 1,017.9 M$ (run `runs/UT/2030/county_steps_tx_on/2026-12-16_120517`). Spring flat coal on representative days remains.
- **TX-U4** — IPP fleet check: keeping IPP coal units 1-2 is the user decision of 2026-11-29 (`kept_retired_units.csv`); unchanged.
- **TX-U5** — Contracted DC flows: contract only on the line (no ReEDS trade on top); tied units keep full costs; the export leaves at the DC terminal bus in both modes ("for standalone, the wind should not be removed"); the value is the CA_S energy price plus a factor on the CA_S capacity price ("Add a factor for the value (net cone in CA_S)"), taken from ReEDS ("ReEDS capacity price").
- **TX-C24** (DIM-v2 `dim/core_exports.py` `read_plant_ties`, `dim/core_model.py`, `dim/core_inputs.py`) — standalone tie mode: tied units inject full output at their bus; the contracted share is withdrawn at the DC terminal through `DC_CONTRACT`; units with a share and units with a terminal must match.
- **TX-C25** (ReEDS `reeds/core/solve/7_dim_handoff.gms` `dim_capacity_price`, `export.py` `capacity_price_h.csv`, `launch.py`; DIM-v2 `reeds_load.reeds_export_value`, `dimv2/reeds_handoff.py`, `core_exports.contract_links`, `core_inputs.py`, `core_costs.py`, `dimv2/case.py`, `input_processing/run_core.py`) — linked tie mode: the contracted line leaves neighbour trade, `DC_CONTRACT` is capped at the ReEDS line capacity, the objective credits CA_S energy price x step weight on representative steps and `dc_capacity_value_factor` x CA_S stress capacity price on stress steps (2004$ deflated to the system dollar year); must-take of tied wind and the cost scaling apply in standalone only. `ut_reeds_link_template.yaml`: `dc_terminals: tied_to_plants`, `dc_capacity_value_factor: 1.0` (FOR REVIEW: 1.0 is my starting value). The capacity price is empty with `Sw_PRM_CapCredit=1`, and DIM then stops. Not yet run on a Utah case.
- **TX-U6** — "also show DC flow/exports in a different hatch or color for figures".
- **TX-C26** (DIM-v2 `input_processing/plot_core_run.py`, `compare_runs.py`, `run_core.py`) — DC trade (terminal series, DC neighbour links, contracted export) drawn in `#d95f02`, AC trade grey; `neighbour_links.csv` and `dc_contract_mw.csv` written with the priced outputs. Runs priced before this change cannot be replotted until repriced.
- **TX-U7** — "allow for both" (scheduled DC energy: historical total or scaled to ReEDS's annual flow) "and also look past DIM-Make and verify with actual data".
- **TX-C27** (DIM-v2 `core_exports.schedule_dc_links`, `core_inputs.py`, `dimv2/case.py`) — `dc_terminals: scheduled` with required `dc_schedule_energy: historical | reeds_annual`: DC trade links leave trade and follow the DIM-Make historical series; scaling raises if the history is zero against nonzero ReEDS flow or runs the other way. No template uses it yet.
- **TX-C28** — Public-data check of the DC schedules (research subagent; it fetched the 14 MB NYISO 2025 SOM PDF to the scratchpad against my instruction not to download files): Neptune and Cross-Sound match their 2023 SOM sources; Cross-Sound 2023 was cut by an August outage (2024 177 MW, 2025 166 MW); CHPE in commercial operation since 2026-05-13, contract about 10.4 TWh/yr, model 0; Sunrise Wind first power 2026-12-10, operation expected 2027; IPP coal idle since about late November 2025, gas units (840 MW) in service Oct/Dec 2025; the 78.943% California share for the gas units is unverified. Open for the user: NY schedule update, IPP coal in the 2030 fleet, IPP gas-unit share.
- DIM-v2 tests: 140 passed before the scheduled mode; scheduled-mode tests 7 pass in `tests/test_dc_ties.py`; full suite not yet rerun after it.

### 2026-12-16 (later) — 2025 validation, IPP share, coal price, contract run (TX-U8–TX-U10, TX-C29–TX-C33)
Analysis files (configs, scripts, EIA pulls, research PDFs) copied to `DIM-v2/runs/UT/analysis_2026-12-16/` (gitignored; on disk only).
- **TX-U8** — User: "data pulls are fine" for these tests; research Utah coal (fuel switch vs continue) and the IPP California share ("then is the 79% if that is the best we have"); "potentially run a 2025 case and then compare with historical truth"; "plan the plant-level coal price fix".
- **TX-C29** — IPP California share (research: IPA 2023 and 2024 bond official statements, CEC TN 224844): 78.943% remains the California contract total; from 2027-06-16 the Utah purchasers' 21.057% is sold to LADWP (Renewal Excess Power), so about 100% of IPP Renewed output goes to California over the STS (Utah recall up to 21.057%, about 177 MW; election appears to bind to about mid-2030 — subagent reading, not stated); late 2025 to mid-2027 about 92.6-96% by season. Renewal shares: LADWP 71.442%, Burbank 3.334%, Glendale 4.167%. Also over the STS: Milford Wind I/II (confirmed), about 900 MW contracted Utah solar 2027-28 (Milford Solar II, Utah Solar 1, Notch Peak). Not yet applied to `plant_ties`; user decision pending.
- **TX-C30** — 2025 Utah validation run (dispatch only, ut_years_v6 2025 fleet, historical DC series, static outage rates): `DIM-v2/runs/UT/2025/whole/validate_2025_history`. EIA API 2025 Utah actuals vs DIM: coal 18.01 vs 23.73 TWh; gas 11.52 vs 9.16; utility PV 6.62 vs 5.95; wind 0.79 vs 0.98; total 38.14 vs 41.56. Plants (actual 2024 full year from local PUDL EIA-923, which ends 2025-03): Hunter 4.07 vs DIM 10.95; Huntington 2.66 vs 7.60; Bonanza 3.22 vs 3.83; Lake Side + Currant Creek 8.96 vs 1.06; IPP coal 2025 actual 4.20 vs 1.33; IPP gas 2025 actual 0.59 vs 7.95 (DIM has units 3-4 all of 2025; actual start Oct/Dec 2025).
- **TX-C31** — Cause found: DIM prices all coal at the ReEDS coal price ($2.40/MMBtu 2025, 2024$; ut_years_v6 built with `--fuel-price-method reeds`). EIA-923 delivered coal (PUDL fuel receipts): 2023 $2.31-2.66, 2024 $3.36-3.93, 2025 Q1 $3.38-3.71/MMBtu (Bonanza, Hunter, Huntington, IPP, Sunnyside). At actual prices coal is about $37-40/MWh against about $28/MWh for the gas CCs, matching history. DIM-Make already has `--fuel-price-method eia_scaled` (base-year plant EIA price x ReEDS ratio) but the base year is the PCM year (2023), when Utah coal was still cheap. Plan for the fix in progress (user asked to plan it).
- **TX-C32** — Utah contract-mode run (utw6 2030i2, `dc_terminals: tied_to_plants`, factor 1.0, capacity price from `reqt_price.csv` res_marg CA_S 2030 stress rows): relaxed solve optimal at 109.3 M$ (export credit), then the rounded start plan was infeasible with builds fixed; run stopped, no decisions saved (`runs/UT/2030/county_steps_tx_on/2026-12-16_131722`). Diagnostic rerun (`analysis_2026-12-16/ut_contract/diag_start.py`, writes start plan, bound check and Xpress IIS to `ut_contract/diag`) started; cause not yet known.
- **TX-C33** — DIM-v2 full suite: 142 passed after the scheduled DC mode and plot changes.
- **Open:** NY DC schedule update (CHPE 10.4 TWh/yr contract; Neptune 618 MW; Cross-Sound 2024-25 average); IPP coal 1-2 in the 2030 fleet; IPP share value; coal price plan; contract-run infeasibility; Utah coal research (running).
- **TX-C34 (plan, not built)** — Plant-level coal price: add `fuel_price_year` to `states/{region}/pcm_settings.csv` (prices only; the PCM profile year stays 2023); `build_pcm_inputs.py` reads EIA-923 receipts for that year (or years) instead of `pcm_year`; `build_years.py` method `eia_scaled` anchors the ReEDS ratio at `fuel_price_year` instead of `pcm_year`, with a per-fuel-group choice of method (open: coal only, or gas too). Rebuild Utah as ut_years_v7 and rerun the 2025 validation and the 2030i2 linked case. Awaiting user answers on price year(s), fuel scope, and escalation.
- **TX-U9** — User chose "2024–25, download PUDL" for the coal price year. Downloaded PUDL stable (2026-12-09) `out_eia923__fuel_receipts_costs.parquet` (22 MB) and `out_eia923__generation_fuel_combined.parquet` (84 MB) to `DIM-Make/raw/shared/pudl_20261209/` (gitignored); data through 2026-08. Delivered coal 2024/2025 ($/MMBtu, nominal): Bonanza 3.36/3.38, Hunter 3.45/3.56, Huntington 3.72/3.81, IPP 3.93/3.52, Sunnyside 3.62/3.58. 2025 plant generation (TWh): Hunter 6.83, Huntington 4.26, Bonanza 2.51, IPP coal 4.21, IPP gas 0.59, Lake Side 6.05, Currant Creek 2.81 (DIM 2025 case: 10.95, 7.60, 3.83, 1.33, 7.95, 0.67, 0.39).
- **TX-C35** — Utah coal outlook (research subagent; files in `analysis_2026-12-16/research_ut_coal/`): IPP 1-2 off since 2025-11-26 and listed RETIRED in EIA-860M (Oct 2026); state sale RFP issued 2026-08-05, no buyer or restart; transmission rights not included by default; California cannot buy coal power (SB 1368). Hunter 1-3 and Huntington 1-2: PacifiCorp 2025 IRP Update keeps them on coal to 2045+, no gas pipeline access ("cannot convert to gas"), minimum-take coal contracts 2026-2029 then economic dispatch. Bonanza: SCR approved (life to about 2041-42), but in forced outage since April 2026, cause and return redacted; coal contract expires 12/2026. Sunnyside: zero output since Sep 2025. No Utah coal unit has a credible fuel-switch path. Bearing on DIM: the kept-retired decision for IPP 1-2 (2026-11-29) now conflicts with EIA status; user decision pending.
- **TX-U10** — User redirected the coal price fix: "DIM should have a fuel cost modifier that takes the regional AEO price and adjusts it to the per plant value (since ReEDS uses AEO with adders this should be somewhat aligned)". Supersedes TX-C34.
- **TX-C36 (plan, not built)** — Per-plant fuel price modifier: modifier = plant EIA-923 delivered price (2024-25 receipts, PUDL 2026-12-09, restated to the ReEDS fuel dollar year 2025 with the ReEDS deflator) / ReEDS regional price (`coal_AEO_2026_baseline.csv` / `ng_AEO_2026_baseline.csv`, column Mountain, mean of 2024-25); model-year plant price = ReEDS regional price in the model year x modifier. Rough Utah values: coal Bonanza 1.50, Hunter 1.56, Huntington 1.67, IPP 1.66 (ReEDS Mountain coal 2024-25 mean 2.28 2025$/MMBtu); gas Lake Side about 0.99, Currant Creek about 0.93 (ReEDS Mountain gas 2024-25 mean 3.30). Written as `fuel_price_modifiers.csv` in the PCM build and applied in the years stage as a new fuel price method. Open: ratio vs adder; fuels covered; plants with no 2024-25 receipts.
- **TX-U11** — User: "Using a historical trend, compare ratio and adder".
- **TX-C37** — Backtest (`DIM-v2/runs/UT/analysis_2026-12-16/fuel_modifier_backtest/`, `backtest.py`, outputs `*_w2.csv`, `*_w5.csv`, consoles): Mountain-division plants (AZ CO ID MT NV NM UT WY) with EIA-923 receipts 2010-2025 (PUDL 2026-12-09), 2025$ by ReEDS deflator; modifier fitted on a 2- or 5-year window, plant price predicted 1/3/5 years ahead from the ReEDS AEO 2026 Mountain series; MMBtu-weighted MAE. 2-year window, MAE $/MMBtu (ratio / adder / ReEDS regional only / hold flat): coal h1 0.259/0.259/0.686/0.238, h5 0.410/0.420/0.750/0.398 (40 plants); gas h1 0.960/1.007/0.766/1.967, h5 0.945/1.036/0.887/2.303 (87 plants). Utah coal h1 0.231/0.233/0.382/0.235. 5-year window gives the same ordering. Coal plant prices do not follow the regional series (weighted slope -0.09, median corr -0.18: contract-driven); gas follows it (slope 1.05, corr 0.89, mean ratio 1.03). Reading: ratio ties or beats adder in every row; the modifier cuts coal error by about 0.4 $/MMBtu against the regional price; for gas the regional price alone beats either modifier. All coal forecasts are biased low (the 2024 jump).
- **TX-U12** — User: "Ratio, coal only". The no-receipts case was not answered, so the build stops and lists such plants (no fill-in).
- **TX-C38** (DIM-Make, uncommitted) — `dimmake/build_years.py`: new `plant_price_modifiers` (plant EIA-923 receipts per year restated to the target dollar year with `deflate_factor`, averaged over `plant_modifier_years`, over the mean ReEDS regional price of the same years; raises if a plant lacks priced receipts in any year); `model_year_fuel_prices` takes `modifiers` and `plant_of_key` and prices modified groups at ReEDS price x modifier (raises unless method `reeds`); main reads `plant_modifier_fuel_groups` / `plant_modifier_years` from `years_settings.csv`, writes `fuel_price_modifiers.csv` and the modifiers into the years manifest. Settings rows added to all seven `states/*/years_settings.csv` (UT: coal, 2024;2025; others none) and `tables/native_settings/years_settings.csv` (none). `tables/sources.csv`: `pudl_fuel_receipts_recent` -> `raw/shared/pudl_20261209/...` (URL is PUDL "stable", which moves; a fresh fetch elsewhere gets a newer release). Tests: 4 new in `tests/test_years.py`, 12 pass. Config `configs/ut_years_v7_coalmod.yaml` (v6 config without the generation_candidates stage) building `ut_years_v7`. Contract diagnosis restarted with durable output in `analysis_2026-12-16/ut_contract/diag`.
- **TX-U13** — User: "Use the state average modifier for missing plants".
- **TX-C39** (DIM-Make `build_years.py`, uncommitted) — `plant_price_modifiers` now gives a plant without priced receipts in any modifier year the MMBtu-weighted mean modifier of the state's plants of the same fuel that have every year (`basis` column says which; the price source text names the basis); raises only if no plant of that fuel has every year. Settings descriptions updated in all `years_settings.csv`. Tests: 13 pass in `tests/test_years.py`. Utah ratios (all five coal plants have both years, so no state average used): Bonanza 1.499, Hunter 1.559, Sunnyside 1.602, IPP 1.658, Huntington 1.674 (ReEDS Mountain coal 2024-25 mean 2.22 in 2024$). v7 build restarted so its archived code matches; log `DIM-v2/runs/UT/analysis_2026-12-16/make_ut_years_v7.log`.
- **TX-U14** — User: "save both reports in full". Saved verbatim: `DIM-v2/runs/UT/analysis_2026-12-16/research_ipp_share/IPP_Renewed_California_share_report.md` and `.../research_ut_coal/Utah_coal_outlook_2025_2035_report.md`.
- **TX-U15** — User: "Retire them in DIM" (IPP coal units 1-2). Reverses the 2026-11-29 keep decision.
- **TX-C40** (DIM-Make, uncommitted) — `tables/reeds_method/kept_retired_units.csv` reduced to its header (old copy: `DIM-v2/runs/UT/analysis_2026-12-16/kept_retired_units_before_2026-12-16.csv`); the units fall back to their EIA-860M "(R) Retired" status. IPP tie unchanged (`states/UT/dc_line_settings.csv` plant 6481 share 0.78943 now applies to gas units 3-4 only). Rebuild needs the generators stage onward (`configs/ut_years_v8_ipp_retired.yaml`, building `ut_years_v8`); that code has uncommitted changes since the v6 fleet build (11 files, 1-97 lines each, ignoring line endings), so v8 will be diffed against v6/v7 to find any change beyond IPP. v8 starts after the v7 build finishes.
- **TX-U16** — User: "use 100% California share from 2027 on".
- **TX-C41 (plan, awaiting confirmation)** — Year-dependent tie share: new `DIM-Make/states/UT/dc_tie_shares.csv` (plant_id_eia, plant_name, from_year, share, source), published with the other settings; DIM-v2 `read_plant_ties` takes the model year and uses, per plant, the row with the latest from_year at or before it (raises if the file is missing in tied mode, if a tied plant has no row, or none covers the model year). `dc_line_settings.csv` share stays the historical (2023) share for DIM-Make's DC series. Utah rows: IPP 2025 0.78943, IPP 2027 1.0, Milford I and II 2025 1.0.
- **TX-U17** — User: "Build it" (TX-C41).
- **TX-C42** (uncommitted) — DIM-Make `states/UT/dc_tie_shares.csv` (IPP 2025 0.78943, IPP 2027 1.0, Milford I and II 2025 1.0, each with source; Milford contract ends and the 92.5% Milford I share noted, not modelled). DIM-v2 `dim/core_exports.py`: `TIE_SHARE_COLUMNS`, new `tie_shares_for_year` (latest from_year at or before the model year; raises on missing file, missing plant, repeated plant-year, all rows after the model year), `read_plant_ties` takes `model_year` and uses it; `dim/core_inputs.py` passes `model_year_of(settings)` and flags the chosen share per plant. Tests: `tests/test_dc_ties.py` 11 pass (4 new). Systems published before v8 lack the file and stop in tied mode.
- **TX-C43** — Contract diagnosis (`analysis_2026-12-16/ut_contract/diag`): the rounded start plan has 0 decisions outside variable bounds; Xpress presolve reports "infeasible due to row R4219" (IIS write failed, error 729). Rerun with a row-to-constraint map (`diag2/infeasible_rows.txt`) started.
- **TX-U18** — User: "update the NY DC schedules as proposed".
- **TX-C44** (DIM-Make, uncommitted) — `states/NY/dc_contract_settings.csv` (old copy: `DIM-v2/runs/UT/analysis_2026-12-16/ny_dc_contract_settings_before_2026-12-16.csv`): Neptune 5,527,560 -> 5,413,680 MWh (618 MW, 2025 NYISO SOM Table A-7 p. A-81), wheeled = import; Cross-Sound 1,357,800 -> 1,502,340 MWh (171.5 MW = mean of 2024 177 MW and 2025 166 MW, SOM Table A-7), wheeled = import; CHPE 0 -> 10,400,000 MWh (Hydro-Quebec release only), wheeled 0 because CHPE is not in the 2023 EIA-930 interchange, so its energy is added to NY imports. Sunrise Wind unchanged (0). Takes effect only after a NY rebuild (NY session's builds; not started here).
- **TX-U19** — User confirmed CHPE wheeled_mwh = 0 ("Yes, add it"): its 10.4 TWh/yr counts as new NY imports on top of the 2023 interchange. No file change; TX-C44 already has it.
- **TX-U20 / TX-C45** — User: "rebuild the NY system with the new DC schedules". Building `ny_years_z90_v4` (`DIM-Make/configs/ny_years_z90_v4_dc.yaml` = z90_v3 with exports onward; hierarchy through vre reuse the v3 stage builds, which are still the newest NY ones). Code changes since v3 in those stages: pcm_inputs empty-flat-load branch and the years plant modifier (NY none), so v4 should differ from v3 only in DC terminal series and what follows from them. Log: `DIM-v2/runs/UT/analysis_2026-12-16/make_ny_years_z90_v4.log`.
