# C0 optimization interfaces

Status as of 2026-12-07. Draft v1 for independent M0.2 review. No schema has been frozen and no gate has passed.

## First formulation increment

Implement a single-year deterministic continuous LP against prepared analytical inputs. Include nonretiring initial and new capacity, eligible new investment, dispatchable and curtailable generation limits, fixed load, demand balance and the corresponding investment, fixed and variable operating costs. Trace the exact active row predicates and coefficient transforms to b_inputs.gms, c_model.gms, d_objective.gms and solve preparation in the M0.1 inventory. Freeze the active row set and rejection tests after that inventory. Storage, transmission, retirement, reliability and policy terms need their own scoped increments before a case using them can run.

Keep source data transformations separate from the Linopy builder, and use domain keys for model construction and comparison. Directly passing Linopy objects would tie the state and reporting interfaces to the initial backend. A general algebra interface would require defining semantics beyond this slice. Use native backend/solver integrations when the frozen pair capabilities and adapter tests support them.

This increment uses new candidate-only entry points. Existing launcher switches and the default GAMS path should produce identical results. The repository comparison tier for a default-neutral code change is Pacific plus a comparison report. A licensed comparison requires separate reference authorization.

## Prepared data and domains

Each input bundle carries schema version, case ID, modeled year, dollar year, resolved switch values, scenario IDs, and provenance. The case ID identifies a configuration. Content hashes establish the identity of the exact inputs. Keep GAMS source labels in checked provenance so serialized keys remain traceable.

| Table | Key order | Values |
|---|---|---|
| Capacity domain | i, v, r, t | Existing or new vintage category |
| Investment domain | i, v, r, t | Sparse subset of the capacity domain with optional explicit upper bound in MW |
| Generation domain | s, i, v, r, h, t | Effective dispatch fraction or curtailable profile and composite variable operating cost in USD/MWh |
| Balance domain | s, r, h, t | Active LOAD and balance keys |
| Demand and duration | s, r, h, t | Demand in MW and represented hours |
| Initial capacity | i, v, r, t | Fixed capacity in MW for existing vintages |
| Fixed operating coefficients | i, v, r, t | Fixed operating cost in USD/MW-year |
| Investment coefficients | i, v, r, t | Investment cost in USD/MW after declared financial multipliers |
| Objective controls | t | Capital and operating discount factors, cost scale and offset in USD |
| Scenario probabilities | s | Finite nonnegative weights summing to one |

Generation keys must map to capacity and balance keys and explicitly identify dispatchable or curtailable mode. Demand and duration keys must equal the balance domain. Initial capacity keys must equal the existing capacity domain. Fixed operating cost keys must equal the capacity domain. Investment cost keys must equal the investment domain. The initial slice requires an investment key for every new capacity key. Scenario probability keys must equal the scenario domain. Investment and existing-capacity keys are disjoint for the first slice. A missing required row is an error. An explicit zero is a valid value. A missing domain key forbids variable or row generation, including in reports. Data preparation retains source assignment and rounding semantics and records where each transform occurs. Timeslice hours weight energy and operating cost. The balance stays in MW. Keep the fixed LOAD row separate from the supply-demand balance so each row retains its own semantic key and dual. Apply fixed operating cost to capacity, not to hourly generation. Preserve the source orientation and sense of each row in the frozen inventory. A demand perturbation changes the fixed LOAD row RHS while the supply-demand row has zero canonical RHS. Record both sensitivities and explicitly map demand perturbations to the fixed LOAD row.

CAP, INV, GEN and LOAD have nonnegative continuous bounds. Use the optional investment upper bound only on the declared investment key. Canonical rows are CAP = initial capacity for existing keys, CAP - current-year investment times its prepared degradation factor = 0 for new keys, effective fraction times CAP - GEN >= 0 for generation keys, LOAD = prepared demand and sum(GEN) - LOAD = 0 for balance keys.

The unscaled objective in USD is the offset plus capital PV factor times the sum of prepared investment coefficient times INV, plus operating PV factor times the expected fixed and variable operating cost. Fixed operating cost sums annual coefficients times CAP. Variable operating cost sums hours times prepared variable cost times GEN. Expected costs are weighted by scenario probabilities. Investment coefficients include the financing multiplier but exclude capital PV. All probability, PV and solver scale factors are dimensionless. Add the USD offset once before applying solver scale.

## Prior state and result

Prior state is a versioned record tied to a case and predecessor model year. Its capacity records use semantic technology, vintage and region keys. For the first modeled year the predecessor is null and fixed capacity comes from prepared inputs. The first slice rejects nonempty prior state until carryover semantics are implemented and validated.

A result records the case/hash, schema version, selected modeling and solver backends, normalized status, raw solver status, stage timings, and primal/dual tables keyed by named variable or equation families and their sparse keys. A success candidate carries a finite solver objective and finite primal values for all required keys. Independently recompute the objective and test bounds, row residuals and domain coverage before acceptance. Failed or interrupted results may retain diagnostic partial data. They cannot enter state or reporting as accepted solutions.

Normalize statuses to optimal, infeasible, unbounded, interrupted, solver_error and memory_error. Record validation outcome separately as pending, accepted or failed. Store native objective, scaled canonical objective, unscaled canonical objective, scale and offset with the result. Accepted primals have exactly one value per active variable key. Dual records use the applicable row keys and distinguish null or unsupported from zero. Results carry the exact prepared-input and model manifest hashes. Represent duals as nullable and require explicit availability. The canonical convention is the sensitivity of the unscaled USD objective to an increase in the canonical row RHS, with units USD per RHS unit. Verify using finite differences before claiming price support.

## Independent selection

Modeling and solver IDs and their option maps are separate fields. The compatibility registry checks supported problem class, dual requirements, precision, basis/warm start and native/file execution capabilities before constructing a model. Reject unknown options and unsupported pairs explicitly. Backend-native objects are private to adapters. The first CPU and GPU configurations target Linopy with HiGHS and cuOpt, respectively.

## Schema review examples

- Accept a synthetic one-region, one-year bundle with two periods, one initial dispatchable unit, one eligible new vintage, explicit zero demand in one period, and complete sparse keys across tables.
- Reject duplicate keys, a generation key referencing missing capacity, missing explicit demand on an active balance key, a nonfinite cost, an unsupported state payload, and a solver option provided in the modeling namespace.
- Verify baseline-neutrality at source review and run objective and residual checks only after M0.3 and runtime readiness pass. Initial code paths are proposed in plans.md. C0 owns contracts and root integration. Backend owns data and model slices, QA owns fixture/check logic, and Platform owns runtime adapters. Assign individual files before dispatch.

## Executable validation increment

Implement the dependency-free prepared-input domain validator first in reeds_optimization/contracts.py. Coordinator owns that file and the corresponding contract unit checks. It validates coverage and cross-references for CAP, INV, GEN, LOAD and separately supplied demand keys before model construction. Backend owns data and formulation, Platform owns solver adapters, and QA owns independent numerical fixtures and checkers. Runtime capabilities, state, and result validation require a subsequent increment. Review this validator with positive and negative examples before freezing the complete contract.


The in-memory prepared-input contract is now versioned and validates immutable coefficient rows against the sparse domains. Its one permitted scenario has probability one. Outcome records distinguish native and normalized termination from acceptance, with a finite normalized USD objective required for optimal termination. Serialized provenance, prior-state payloads and primal/dual result tables remain contract work.
