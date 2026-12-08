# First cuOpt generation increment

This component plan covers the prepared, deterministic one-region and one-year LP in the first-slice inventory. It uses four hand-solved cases and one valid but infeasible case. The fixtures start after data preparation. Real-input transformation and full switch coverage have separate scope. The new candidate entry point leaves the default ReEDS path behavior unchanged.

## Proposed implementation and ownership

- The Backend Engineer owns the Linopy generation builder in reeds_optimization/backends/linopy_generation.py. Validate PreparedInput before creating native objects. Use one one-dimensional variable per family over its exact sparse keys, with a reversible key-to-position map. Integer positions simplify joins without constructing a Cartesian product.
- The Platform Engineer owns reeds_optimization/solvers/cuopt.py. Use the pinned native Linopy direct interface with an explicit cuOpt solver selection. Normalize termination and capture native status and objective. Keep native objects within the backend and solver boundary.
- The coordinator owns neutral output contracts. Return separate CAP, INV, GEN and LOAD records keyed by PreparedInput domains. Keep solver termination separate from independent solution checks.
- QA owns analytical fixture data and independent objective and feasibility checks under tests/optimization. A reviewer with no authorship overlap reruns the frozen component checks.

Construct CAP for existing and new keys, INV for new eligible keys, GEN for active generation keys, and LOAD for balance keys. Cover nonnegative bounds, optional investment caps, existing capacity equality, new capacity linkage using the prepared factor, available generation limits, fixed LOAD and the balance equality. Apply prepared fixed operating costs to CAP. Group hourly operating terms by balance key and apply its represented hours. Apply capital and operating PV factors once each. Add the objective offset once before scale. Keep the fixed LOAD and balance rows separate for RHS sensitivity tests. The interface draft records the canonical orientation.

Direct Linopy solves allow cuOpt to retain native sparse transfer and status behavior. A custom matrix exporter would add an independent translation layer and extra coefficient parity work. Synthetic inputs with precomputed coefficients let numerical checks isolate the LP construction while the data workstream maps GAMS transformations.

## Verification

Freeze fixture hashes, supported inputs, solver options and tolerances before evaluating the full increment. Use F-GEN-01, F-GEN-01-P1, F-GEN-01-P2 and F-GEN-02 for feasible cases, and F-GEN-03 for infeasibility. Check exact keys and statuses plus independent row, bound, objective and hand-solved primal predicates. Preserve both load-equation and balance-equation identities. Direct perturbation of the balance RHS and calibrated dual tolerances are still required for the price claim.

The cuOpt toy smoke proves GPU runtime readiness only. In addition to scoped gates and tests, a change with default-neutral behavior requires the repository's Pacific comparison tier before merge. That reference operation remains separately authorized.


## Observed fixture results

The builder, cuOpt bridge and independent checker ran from the source snapshot at C:/Users/Savan/AppData/Local/Temp/reeds-cuopt-fixture-verified-2972158dd8c14f39bdf1fefa8f90d6dd. The manifest is files.sha256. The corresponding results directory adds the suffix -results and contains the summary, primal records, native status and SHA-256 of each solver log. The command in WSL set PYTHONPATH to the snapshot directory and selected the same physical CUDA device used by the GPU smoke. It ran the guest Python with -B and the snapshot's checks/verify_cuopt_generation.py, passing the results directory as its sole argument.

| Case | Termination | Expected USD | Observed USD |
|---|---|---:|---:|
| F-GEN-01 | optimal | 274 | 274 |
| F-GEN-01-P1 | optimal | 279.5 | 279.5 |
| F-GEN-01-P2 | optimal | 287.25 | 287.25 |
| F-GEN-02 | optimal | 94 | 94 |
| F-GEN-03 | infeasible | — | — |

The runner exited 0. The checker compared sparse keys, primals, residuals, scaled native cost with offset and normalized USD objective against the fixed cuOpt barrier threshold profile. Each native log reported the selected physical device UUID. cuOpt presolve resolved these tiny fixtures. The separate GPU smoke showed barrier iterations on the card. Real-input transformation, direct balance RHS perturbation and reference parity are still open.


Independent reviewer c0_review verified all 20 SHA-256 manifest entries and reproduced the five-case result from the frozen snapshot. The independent result directory adds the suffix -independent-results. The manifest SHA-256 is `6957a9497924b460b1ed02fd3c59e9a38c53f5be36731f122318dd33fef6126f`. This verdict covers these specific primal and objective predicates and the infeasible status.

The independent summary SHA-256 is `3e7547341b367ba095063d59db5d47453acfb8c57c7bbe722299f392589fe69`. Its saved semantic-key primals, objectives and statuses exactly matched the first run after excluding per-run log digests. QA verified both sets of native log digests separately.


## Compare the F-GEN-01 GAMS/CPLEX and Linopy/cuOpt results

The standalone [GAMS fixture](../../tests/optimization/reference/f_gen_01_cplex.gms) solves the same hand-specified generation, investment and load-balance LP as F-GEN-01. It selects CPLEX explicitly. The [comparison harness](../../tests/optimization/compare_gams_cplex.py) uses the saved results and invokes neither solver.

1. Under the [approved reference license procedure](../../documentation.md#license-session-procedure), run the reference from a new directory. Keep the GAMS listing and solver log with the generated CSV. Confirm that the listing identifies CPLEX.
2. Produce a fresh Linopy/cuOpt summary with the [cuOpt checkpoint recipe](../../documentation.md#reproduce-the-current-cuopt-checkpoint), or use a saved summary from the same fixture revision. Keep the solver log and the source and environment hashes with both runs.
3. From the repository root, use the same Python environment as the candidate fixture checks to compare the two artifacts.

```bash
# Reference operator only, from the new reference run directory.
gams /absolute/path/to/ReEDS/tests/optimization/reference/f_gen_01_cplex.gms

# From the repository root, in the candidate environment.
PYTHONPATH="$PWD" python -B tests/optimization/compare_gams_cplex.py \
  /absolute/path/to/reference-run/f_gen_01_cplex.csv \
  /absolute/path/to/candidate-run/summary.json
```

The comparison requires optimal status on both sides and normal GAMS completion, checks all 12 semantic-key primals against the independent analytical fixture, and recomputes feasibility and cost. It then directly compares both sets of primals (absolute tolerance 0.00001 MW) and both scaled and unscaled objectives (absolute tolerance 0.0001 USD in their respective conventions). F-GEN-01 has a unique optimum of USD 274 with a scaled objective of 137. Its cuOpt native objective is 130.5 before restoring the scaled offset of 6.5.

The ordinary test suite exercises the comparator with fabricated records, including mismatched dispatch and invalid reference evidence. A passing artifact comparison establishes numerical agreement for this synthetic fixture. Whole-model equivalence still requires matching real-input formulations and cases. The GAMS/CPLEX reference run is pending separate authorization.
