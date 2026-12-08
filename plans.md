# ReEDS port execution plan

## Status and authority

Planning baseline: 2026-12-07. Source baseline inspected: main at 34b7a3e8. Planning documents are the only changes authorized for the current commit. No port implementation, dependency installation, licensed solve or AWS provisioning has occurred. This file is the execution source of truth; mark gates complete only with artifact evidence.

The user explicitly requests GoAppGo parallel execution, independent modeling/solver plugins, local small cases, AWS larger cases, a documented successful Linopy/cuOpt ReEDS run, and careful GAMS checkout management. Initial formulation and dependency implementation requires the repository's human review gate. After approval, proceed within that scope without routine confirmation; pause at required logical review checkpoints and scope changes.

## Architecture and decisions

Proposed source layout (not present yet):

- `reeds/optimization/contracts.py`: versioned prepared data, sparse domains, scenario configuration, explicit prior state, result/status and capabilities.
- `reeds/optimization/data/`: Python transformations replacing active GAMS setup calculations.
- `reeds/optimization/backends/base.py`: modeling-backend protocol.
- `reeds/optimization/backends/linopy/`: variables, constraints, objective and model construction.
- `reeds/optimization/solvers/base.py`: solver capability/options/results protocol.
- `reeds/optimization/solvers/{highs,cuopt}.py`: adapters; prefer tested native Linopy integrations to reimplementing solver APIs.
- `reeds/optimization/{state,handoff,reporting}/`: sequential state, reliability exchange and compatible outputs.
- `tools/reeds_port/`: environment discovery, reference supervision, runner, comparison and metrics.
- `tests/optimization/`: independent fixtures, contract tests and parity tests.
- `docs/port/`: inventories, interface spec, support/tolerance matrices, run evidence and successful-run report.

These names are proposals to freeze at M0; existing `reeds/solver/` option files remain distinct.

Flow: existing preprocessing -> backend-neutral prepared data/state -> selected modeling backend -> compatible selected solver -> normalized result -> independent checks -> state/reliability/reporting. Keep Linopy/xarray model objects and cuOpt handles inside adapters. Shared contracts use documented tables, arrays and sparse semantic keys; serialization library choices require dependency review. Do not require a universal symbolic algebra layer as a prerequisite: build the minimal data/result interfaces and backend entry point, then prove them with contract tests. A future modeling backend supplies its own faithful formulation implementation against the same contracts.

Model-backend and solver selection are separate configuration fields. A compatibility registry checks LP/MIP needs, dual availability, precision, warm-start/basis capabilities and file/native API support before constructing a model. Unknown options and unsupported pairs fail clearly. Solver-specific tuning is namespaced; common status, primal values, duals, objective offset and timing normalization have explicit conventions. Missing duals cannot silently become zero. Optional imports allow CPU-only environments and avoid loading GAMS in candidate execution.

Choose native Linopy solver integrations first, with thin adapters that normalize results. Retain HiGHS for CPU validation. Reject the alternative of coupling all data/state/reporting directly to Linopy, and avoid a speculative generic modeling language. Preserve existing GAMS defaults; initial candidate support is a deliberately restricted sequential LP scenario, not all defaults. In this checkout H2, Canada and storage are not generally off by default; resolve overlays before declaring supported configurations. Defer FINITO, MGA and nonsequential modes until individually inventoried and validated.

## Team ownership and scheduling

Coordinator/GoAppGo Engineering Manager is sole editor of shared contracts, launcher integration and these four files. The coordinator also owns manifest/schema definitions. Platform owns doctor.py, run.py, reference supervision and resource metrics; QA owns compare.py and independent residual/objective checkers. Agents propose interface changes to the coordinator. Workers are not alone in the codebase; never revert others' edits. Use file ownership, not competing branches in the shared tree. Do not commit/push during implementation without further explicit authorization.

| Track | GoAppGo owner | Exclusive ownership |
|---|---|---|
| Data | Backend Engineer (data) | data/, sparse domains, parameter transformation inventory |
| Model | Backend Engineer (model) | backends/linopy/ and formulation mapping |
| Runtime | Platform Engineer | solvers/, tools/reeds_port runtime scripts except compare.py, experimental environment and AWS recipes |
| Quality | QA Engineer | tests/optimization/, tools/reeds_port/compare.py and independent residual/objective/comparison modules, tolerance and switch matrices |
| State/output | Backend Engineer (state) | state/, handoff/, reporting/ after contracts freeze |
| Runbook | Technical Writer | docs/port/ operator and successful-run reports; coordinator owns root runbook |

With four slots run coordinator plus three tracks at a time. QA expected answers must not be generated by the implementation under test. Roster is a schedule of roles, not six simultaneous agents.

Acceptance dependency graph: M0 -> M1 -> M2 -> M3 -> M4; M4 plus M5 integration -> M6 -> M7 -> M8. M5 development starts once M2 contracts and M3 model interfaces stabilize; M5 integration acceptance requires M4. This allows state/reporting development to overlap real-input data/model validation. Runtime discovery, reporting inventory and AWS runner design can proceed alongside M1-M4; paid cloud execution cannot. M3 splits into reviewed generation/balance/objective and storage/transmission increments. Once model interfaces stabilize, schedule state/output alongside QA and platform. Assign the critical-path model agent uninterrupted ownership; coordinator integrates only at contract boundaries. Reuse agents and send bounded tasks with owned paths, dependency inputs, acceptance evidence and handoff requirements.

## Milestones and verification gates

### M0 — Freeze scope, contracts and approvals

Scope/files: four root documents; proposed docs/port/{inventory,interfaces,support-matrix,license-protocol}.md. Inventory setup, equations, reporting, data registrations and GAMS-dependent imports across launcher/preprocessing/reliability/postprocessing. Select exact resolved small scenario; inspect existing Simple (Kansas) and ND_small (North Dakota), rather than inventing geography blindly. ND_small disables important features and cannot alone prove storage/retirement support.

Acceptance: approved initial approach, separately approved dependency design, per-symbol equation/transformation map, immutable baseline revision/input IDs, signed-off model/solver contracts and unit-aware tolerances. Identify OS, RAM, disk, driver and actual VRAM on user's GPU PC; resolve license type/size/solver entitlements and session rules without checking out a license speculatively. No promises of national reference coverage from a free license.

Verification: read-only inventory with rg; `git status --short`; resolve cases overlay precedence from launcher; inspect license metadata using a confirmed non-checkout method only. Human review records must name date, scope and unresolved questions.

### M1 — Reference protocol and environment foundations

Scope: runtime doctor, experimental environment specification, immutable reference artifacts, manifest/schema and QA analytical input specifications.

Acceptance: reproducible CPU environment and GPU environment wheel/ABI checks; tiny solver smoke tests; single-use reference protocol approved before any licensed process. No changes to canonical environment.yml without approval. Current environment pins Python 3.14 and includes GAMS APIs; compatibility with proposed packages must be measured.

Reference protocol: one global reference-job mutex across local agents and participating machines; designate one operator/host. Record known license occupancy, permitted checkout duration, normal release/expiry semantics and supported cleanup procedure. Generate a reviewed batch manifest before running. Use one supervised licensed invocation at a time, no retries on checkout errors/timeouts. Collect reusable transformed parameters, semantic row/column mapping and model exports where permitted in the fewest sessions. On failure, retain artifacts and stop reference scheduling; do not retry until occupancy is confirmed clear. Terminating a process is not proof of license release. Do not manipulate license files, clock or vendor lease mechanisms. Keep credentials/license contents out of artifacts. Alternative without a safe session: continue unlicensed contract/unit work and obtain reviewed reference exports from an authorized operator; mark parity gates pending.

Verification: approved doctor command must prove versions and solver availability; inspect reference-supervisor tests for mutual exclusion, no retry, interrupted-process handling and lease-unknown state. No real checkout tests until operational approval.

### M2 — Pluggable runtime and independent QA harness

Scope: contracts, base modeling/solver interfaces, Linopy adapter shell, HiGHS/cuOpt adapters, result normalization, independent residual/objective checker and fixtures.

Acceptance: analytical LPs solve through each available pair; select modeling and solver independently; unsupported pairs/options fail early; dual signs verified by finite-difference perturbations on nondegenerate fixtures. Host/GPU metrics and failure states recorded. Dependency injection/fake adapters demonstrate that orchestration does not rely on Linopy internals. CPU runs do not import cuOpt; candidate environment does not need GAMS.

Proposed verification commands (not implemented): `python -m pytest tests/optimization/test_contracts.py tests/optimization/test_solvers.py`; `python tools/reeds_port/doctor.py --output <artifact-dir>`.

### M3 — Component formulation fixtures

Scope: backends/linopy/, QA fixtures, data transformations for declared domains. One-region/one-year 2–4-period hand-solvable examples; then two regions/two planning years, gas/wind/solar/battery, limited transmission, retirement and investment carryover. Assign a minimal fixture-only state controller to the state owner in M3; production orchestration and reliability remain in M5. Add emissions, demand growth, cheap storage and no-expansion variants, including binding constraints and expected infeasibility.

Acceptance: reviewed equation-by-equation correspondence, matching domains/bounds/coefficients, independent feasible objective checks, CPU/GPU agreement within predeclared tolerances. Corresponding GAMS fixtures are useful only under the reference protocol; synthetic examples do not establish actual ReEDS parity. Preserve GAMS conditional assignment versus row/term masks, aliases, missing/zero handling, rounding (including ceiling), fixed variable substitution, scales and offsets. Avoid Cartesian domain expansion.

Proposed verification: `python -m pytest tests/optimization/test_analytical.py tests/optimization/test_coupled.py`; named matrix comparison before presolve where permitted, normalizing fixed-variable substitution (`holdfixed=1`). Review generation/balance/objective before storage/transmission.

### M4 — Small real-input ReEDS single-year path

Scope: complete active transformation/equation coverage for a selected restricted real-input case, input prep/launcher integration and minimal compatible reporting. Inspect geography boundary exchanges and representative chronology explicitly. Reject unsupported settings before building a partial model. Keep reliability disabled/fixed only if explicitly part of the declared experimental scope; never imply full reliability equivalence.

Acceptance: same source/input/switch manifest through original and candidate where reference available; match transformed parameters and optimization problem; solve on CPU and user's GPU with headroom measured against agreed RAM/VRAM/wall-time budgets. Explain differences and missing features; no silent omission of active equations. Successful original preprocessing copied into a candidate run is not a fully GAMS-free end-to-end demonstration until all required dependencies are removed.

Proposed verification: `python tools/reeds_port/run.py --manifest <small-case.json> --modeling-backend linopy --solver highs` and same command with `--solver cuopt`; independent comparator. Replace placeholders with verified absolute commands in run evidence.

### M5 — Sequential state, resource adequacy and GAMS-free reporting

Scope: state/, handoff/, reporting/, active financial/temporal calculations and post-solve updates. Replace mandatory GDX exchange with an approved neutral schema; isolate optional legacy compatibility readers. Preserve PRAS/reliability feedback, seeds, source copies and sequential ordering. Implement actual consumer schema needs rather than fake GDX compatibility.

Acceptance: year-by-year state parity on a small multiyear real case, retirements/carryover and reliability branch tested; reports preserve names, index order, units and dollar year. Candidate execution succeeds in a clean environment without GAMS packages/binaries/license. Default GAMS behavior remains neutral. GAMS report replacements must cover selected output consumers; declare remaining unsupported tools.

Verification: `python -m pytest tests/optimization`; completed-run output smoke check `pytest tests/test_outputs.py --casepath <absolute-run-path>`; independent numerical comparisons and package/subprocess audit. Run repo-root `pytest` and `ruff check` in the correct environment; preserve and diagnose pre-existing failures, do not relax tests.

### M6 — Document a successful local Linopy/cuOpt ReEDS run

Required outcome: proposed `docs/port/successful_run.md` plus immutable artifact manifest. A real-input case must actually complete, using the native candidate path and GPU cuOpt; a plan, toy fixture, CPU-only result or reused licensed candidate execution is not success.

Report exact reproducible commands, source/input checksums, resolved scenario, supported restrictions, environment lock, GPU/driver/CPU/RAM, status/objective, feasibility evidence, reference comparisons (or explicit unavailable status), dual checks, output list, build/solve/report timings, peak RAM/VRAM and interpretation. Include a minimal reproduction recipe and read-only evidence locations. Distinguish execution success from established reference parity; M6 can report successful execution while marking broader parity pending, but cannot declare the overall port complete without the required gates.

Acceptance: QA independently reruns the documented command, verifies report against logs/artifacts and confirms no mandatory GAMS dependency. Runbook records only commands actually verified.

### M7 — AWS reproduction and Pacific validation

Scope: portable artifact runner and AWS recipes, then approved pilot replicating local case before scaling. Existing reeds/hpc/aws_setup.sh is legacy guidance with disk-formatting commands; do not execute it for this work.

Acceptance: choose instance only after measured CPU/GPU memory needs; confirm quota, current price, region, maximum concurrency/runtime and approved cost envelope. Run one GPU solve per GPU initially. Watchdog/termination and cleanup verification are required; budget alarms are not a hard cap. No paid execution is authorized by the planning request. Verify pilot source/input identity and numerical agreement, then full Pacific including feedback. Save failures and results before cleanup. Avoid licensed AWS jobs unless entitlement and lease policy explicitly permit them.

Verification: final reviewed provisioning command and cleanup check captured in report; `python postprocessing/compare_cases.py <absolute-reference-run> <absolute-candidate-run>` where output compatibility permits. Reference command in licensed environment: `python runreeds.py -b port_reference -c test -s Pacific`; use `-t` for dry run only after confirming license behavior, not as a license-free assumption.

### M8 — National validation and release-quality handoff

Scope: USA_defaults plus USA_decarb (or documented developer-guideline alternative), switch expansion and independent review.

Acceptance: reproduce required original-vs-candidate runs; explain capacity, generation, transmission, bulk price, cost, emissions, runtime and year-state differences. Cover every documented value of supported switches and tracked interactions. Full-port claims require broader coverage than one national case. All applicable CI checks pass before human merge; preserve deployment/release approval holds. Deliver final validated runbook and evidence index. Missing reference/license/cloud availability remains a pending gate, never a completed checkbox.

Verification: repo-root pytest/ruff; numerical/switch/adapter tests; national comparison reports and final no-GAMS audit. Human controls any future commits, pushes, PRs and merges unless explicitly authorized.

## Test ladder and acceptance policy

Analytical -> coupled fixture -> restricted real input -> multiyear/reliability -> Pacific -> national/decarbonization. Size selection follows measured rows/columns/nonzeros and build/solve memory, not region count. Region restriction changes the study boundary and needs explicit import/export treatment. Synthetic local tests are fast checks, not substitutes for the required regular testing tier.

Separate solver validation (identical exported problem, multiple solvers), translation validation (original and candidate with common solver when possible), and end-to-end validation. Canonical semantic keys normalize order and fixed substitutions. Set per-quantity absolute/relative tolerances before runs, including scaled primal residuals, objective gap, bounds and output units. Never change tolerances to conceal failure. Alternate optima can change dispatch/build patterns; explain aggregate differences with objective/feasibility evidence. Price claims require dual correctness, not only primal agreement.

Switch matrix columns: name; documented values; resolved selected value; owning transformations/equations; support status; tests; interaction coverage; evidence. Priority: Region, HourlyType, HourlyNumClusters, AnnualCap, H2, Canada, PRM_CapCredit and Storage, plus solve mode, FINITO and MGA. Deferred values fail clearly.

## Artifact contract

Every unique run directory has manifest.json, config/, logs/, metrics/, model/, outputs/, comparison/ and completion.json. Include source revision and dirty-patch checksum, frozen-copy source hashes, input hashes, resolved switches, seeds, environment/container digest, solver/options and hardware. Stable symbols, bounds, sense, offset, counts and model exports are recorded where practical and licensed. Keep reference bundles read-only; register creation policy and provenance.

Measure preprocessing/build/export/transfer/solve/reliability/report time separately, peak host RAM and GPU VRAM. Status distinguishes success, infeasible, solver failure, memory failure, interrupted and validation failure; license occupancy unknown is separate from process completion. Store no secrets. One portable manifest drives local and cloud runs.

## Risks and mitigations

| Risk | Mitigation / gate |
|---|---|
| Timed license checkout remains occupied | Single operator, global mutex, reviewed batch, no auto retries, vendor-supported policy; reuse artifacts; halt licensed work on uncertain release |
| Free license cannot fit reference case/export | Confirm entitlements and generated dimensions; use smaller fixtures or authorized external reference, leave larger parity pending |
| Silent formulation drift | Symbol inventory, sparse domain/matrix comparison, independent checks and explicit review gates |
| Linopy/cuOpt lock-in | Neutral contracts, adapter capability negotiation, fake-backend contract tests and CPU comparison |
| VRAM exhaustion or slower GPU | Measure early, record method-specific memory, retain CPU backend and scale based on evidence |
| GDX still required indirectly | Dependency audit across entire pipeline and clean no-GAMS environment acceptance |
| Python ABI/package mismatch | Approved isolated pinned environment; no assumed Python 3.14 wheel availability |
| Cloud cost escalation | Approved bounded pilot, watchdog, concurrency/runtime limits and verified cleanup |
| Alternate optima and dual discrepancies | Feasibility/objective evidence and perturbation tests; explain output differences |
| Parallel agents collide | Exclusive files, sole contract editor, bounded handoffs and integration gates |
| Small fixture omits important behavior | Real-input milestone, switch matrix, sequential/reliability and national/decarbonization gates |

## Verification checklist

- [x] Read skill and operating pattern; scaffold four documents.
- [x] GoAppGo engineering, QA and platform planning contributions integrated.
- [x] Record independent modeling/solver plugins, local/AWS ladder, required successful-run report and license-session constraints.
- [ ] Human approves initial implementation scope/formulation and new dependency approach.
- [ ] M0 contracts/scenario/license policy frozen.
- [ ] M1 environment and safe reference artifacts verified.
- [ ] M2 adapters/QA contracts pass.
- [ ] M3 analytical and coupled cases pass.
- [ ] M4 restricted real-input case passes.
- [ ] M5 multiyear/reliability and no-GAMS workflow pass.
- [ ] M6 documented successful GPU ReEDS run independently reproduced.
- [ ] M7 approved AWS pilot and Pacific pass.
- [ ] M8 national/decarbonization, coverage and final sweep pass.

## Decisions and handoff log

2026-12-07: planning only; no existing control files or runs directory found. No .goappgo/team.md found; supplied role agents used without modifying team definitions. User authorizes feature-branch commit of these four documents only. User adds documented successful run, timed-checkout protection and replaceable modeling/solver architecture. Current interpreter has python3 but no python alias; attempted compare_cases --help fails at missing numpy, so no runtime validation claimed. Existing source is roughly 15,000 lines across GAMS setup/solve/report, including conditional FINITO/MGA and multiple solve modes. This is a substantial migration, with subset milestones explicitly separated from full parity.

Planning review: GoAppGo architecture and QA reviewers identified and resolved a fixture-state dependency mismatch, comparison-tool ownership overlap and unnecessarily serial acceptance/development scheduling. M3 owns minimal fixture state, QA exclusively owns compare.py, and M5 development overlaps M4 while integration acceptance remains gated.
