# How the ReEDS optimization port fits together

The port aims to run ReEDS without a GAMS runtime by separating ReEDS input preparation, optimization model construction, and solver execution. Linopy builds the first Python model and NVIDIA cuOpt solves it. Keeping the two choices separate lets a contributor evaluate another solver against the same model, or implement the same formulation in another modeling framework while keeping the prepared data and result checks.

The existing `runreeds.py` and GAMS workflow remain available. The new path lives in `reeds_optimization/`. Today it accepts prepared inputs for a single-region, single-year continuous linear program (LP) covering generation, capacity, investment, load balance, and their associated costs. Separate checks verified the cuOpt runtime on the RTX 5080 and reproduced the generation fixture results. A real-input ReEDS case and broader model coverage are still pending. [Recorded runtime and fixture results](generation-slice.md)

## If you know ReEDS through GAMS and CPLEX

In the existing workflow, GAMS uses ReEDS sets, parameters, variables and equations to generate an optimization problem. CPLEX can solve that problem. On the new path, Linopy takes the model-building role for the implemented slice and cuOpt takes the solver role. Other GAMS responsibilities, including input transformations and solve-year orchestration, need their own implementations as the port expands.

| Familiar part of the GAMS/CPLEX workflow | Equivalent in the candidate |
| --- | --- |
| Input parameters and sets that determine which variables and equations exist | `PreparedInput` and `PreparedDomains` describe coefficients and the exact active keys. A missing key means no corresponding variable or row, while an explicit zero remains valid data. |
| Variable declarations, equation definitions, and model generation | The Linopy generation builder constructs sparse `CAP`, `INV`, `GEN` and `LOAD` variables and their named equation families. For example, it keeps `eq_loadcon` and `eq_supply_demand_balance` separate so each row can be checked individually. |
| Solver selection and solver-specific options | The candidate selects the model builder and solver separately. The cuOpt adapter invokes the solver through Linopy's direct interface and validates its own option names and values. |
| Solve status, variable levels, and objective values | The candidate returns detached primal values indexed by ReEDS keys, an objective in USD and a normalized termination status alongside the native status. Separate fixture checks evaluate feasibility and recompute the objective. Dual and price validation remains open. |

Changing a solver with the same builder should leave the optimization problem unchanged. Different solvers may choose different optimal primal values when several solutions have the same objective. Compare feasibility and objective as well as any reported quantity that needs to match.

## What is pluggable

```mermaid
flowchart LR
    A["Prepared inputs and active ReEDS keys"] --> B["Linopy modeling backend"]
    B --> C["cuOpt solver adapter"]
    C --> D["Neutral status, objective and primals"]
    D --> E["Independent fixture checks"]
```

The Python entry point accepts separate identifiers and option maps. The current generation entry point wires the Linopy/cuOpt pair explicitly. It validates compatibility before constructing a native model. Installing another solver or changing an identifier alone does not register a new pair. The current package has no real-input command-line entry point or automatic plugin discovery.

```python
from reeds_optimization.generation import run_generation
from reeds_optimization.selection import Selection

# prepared is a validated PreparedInput for the supported generation slice.
result = run_generation(
    prepared,
    Selection(model="linopy", solver="cuopt"),
    model_options={},
    solver_options={"method": 3},  # cuOpt barrier
)
```

### Keep Linopy and add another solver

1. Check that Linopy can pass this LP to the solver through a supported interface. Confirm which bounds, termination states, primal values and duals the integration exposes.
2. Add a solver adapter alongside [the cuOpt adapter](../../reeds_optimization/solvers/cuopt.py). Give it its own option validation, declare its supported problem types and capabilities, and normalize native statuses and objective values. In particular, preserve the objective scale and include the constant offset once.
3. Register the solver and allow the new pair in [the generation entry point](../../reeds_optimization/generation.py). Route the solve call to the new adapter. Keep preparation and Linopy model construction shared.
4. Run the same [analytical fixtures](analytical-fixtures.md), including the infeasible case, with the new solver. Check the semantic keys, residuals and objective independently. Validate row sensitivities before advertising dual support.

The optional HiGHS smoke test is an example of exercising another solver through Linopy. The ReEDS generation entry point currently registers cuOpt. [Runtime evidence](local-runtime.md)

### Keep prepared inputs and replace Linopy

1. Build the same rows and variables from [the prepared inputs](../../reeds_optimization/prepared.py) and [sparse domains](../../reeds_optimization/contracts.py). Use the existing [Linopy formulation](../../reeds_optimization/backends/linopy_generation.py) as an implementation reference. Preserve row senses, eligibility, bounds, represented hours, cost units and objective scale.
2. Connect the new builder to a compatible solver interface. Reusing cuOpt means implementing that connection for the new framework. The current adapter calls Linopy's native API, so it cannot consume a model object from another framework as-is.
3. Extend orchestration to select the new builder and route its solver call. Keep native handles and solution extraction inside the backend integration. Return the [same detached status and result fields](../../reeds_optimization/generation.py) keyed by ReEDS variable family and indices.
4. Compare the new model's active rows, columns, coefficients, right-hand sides and bounds against the existing formulation. Run the same fixture and infeasibility checks before using it on larger cases.

## How we test equivalence with GAMS and CPLEX

The tests separate solver behavior, formulation translation and end-to-end ReEDS behavior. A shared objective value alone leaves room for different constraints, units or reported outputs. Each layer has its own evidence.

| Layer | What to compare | Status at this checkpoint |
| --- | --- | --- |
| Hand-solved fixtures | Check exact variable and row keys, bounds, weighted costs and objective offsets. Use an independent checker to recompute feasibility and cost from the returned primal values. Include an infeasible case. | Four optimum objectives and the expected infeasible status were independently reproduced through Linopy/cuOpt. The fixtures use synthetic prepared inputs. |
| Solver comparison | Solve the same frozen LP with cuOpt and a reference solver. Preserve the objective scale and offset and cross-check each solver's primal values against the same rows and bounds. This isolates solver differences from formulation differences. | The cuOpt runtime smoke test and optional HiGHS smoke test used separate analytical problems. A common ReEDS matrix comparison is pending. |
| Formulation comparison | For the same resolved ReEDS case, compare the parameters produced by GAMS and the Python port. Then compare the two generated LPs before presolve. Match rows and columns by their ReEDS keys and check row senses, variable types, coefficients, right-hand sides, bounds and objective terms. Account explicitly for fixed variables that either backend substitutes out. Use a common solver where available to isolate translation differences. | Named-row and coefficient checks cover the analytical Linopy slice. Matched GAMS reference artifacts and real-input LP comparisons are pending. |
| End-to-end case comparison | Run the original and candidate workflows on the same pinned inputs and switches. Compare capacity, generation, transmission, system cost and runtime, plus year-to-year state and reliability feedback as those stages become available. For prices, verify the sign and units of row duals with small right-hand-side changes before comparing reported values. | Real-input results, price and dual validation, and ReEDS comparison reports are pending. |

Before a comparison, freeze the source and input hashes, resolved switches, solver settings and per-quantity tolerances. Match keys, units and row senses exactly. Use agreed absolute and relative tolerances for numeric results and record the largest residuals and their semantic keys. If both solvers reach the same objective with different dispatch or investments, independently check both solutions for feasibility and objective agreement. Evaluate any claimed output equivalence separately. Give a second reviewer the same frozen inputs, commands and checks to reproduce the result.

Resume by selecting and freezing the first restricted real-input case, then obtaining the corresponding GAMS reference artifacts through the approved license procedure. The acceptance ladder proceeds from that case through Pacific and the applicable national default and decarbonization cases. Use [the execution plan](../../plans.md#test-ladder-and-acceptance-policy) for the comparison gates and [the fixture results](generation-slice.md#observed-fixture-results) for the evidence already collected.

### F-GEN-01 proof of equivalence for the generation slice

F-GEN-01 is the first executable equivalence test for the two configurations. The standalone GAMS/CPLEX fixture and the Linopy/cuOpt builder solve the same prepared generation and investment problem. To pass, both must return an optimal, independently feasible solution, match all 12 primal values within 0.00001 MW, and agree on the USD 274 objective within 0.0001 USD after restoring the objective offset. A pass demonstrates numerical equivalence for this fixture. [Reference fixture](../../tests/optimization/reference/f_gen_01_cplex.gms) · [Comparison test](../../tests/optimization/compare_gams_cplex.py) · [Run instructions](generation-slice.md#compare-the-f-gen-01-gamscplex-and-linopycuopt-results)

The Linopy/cuOpt side has been independently reproduced. Automated tests verify that the comparator accepts matching records and rejects mismatches. The licensed GAMS/CPLEX reference run is pending, so the cross-configuration proof has yet to be completed.

For a runnable example with the current pair, follow [the cuOpt checkpoint recipe](../../documentation.md#reproduce-the-current-cuopt-checkpoint). For the proposed real-input case and remaining work, see the [candidate assessment](real-input-candidates.md).
