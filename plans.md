# ReEDS port execution plan

## Status and authority

Execution started on 2026-12-07. Source baseline is main at 34b7a3e8. The local implementation branch carries the four planning commits through 3c66d84f. M0 discovery and contract drafting are underway. This file is the execution source of truth; mark gates complete only with artifact evidence.

The user explicitly requests GoAppGo parallel execution, independent modeling/solver plugins, local small cases, AWS larger cases, a documented successful Linopy/cuOpt ReEDS run, and careful GAMS checkout management. The user's 2026-12-07 instruction delegates technical gate review to the agents. Record a plan before formulation edits; use an independent QA agent for technical checkpoints and continue on PASS without asking for milestone confirmation. This delegation replaces routine human technical sign-off, but does not authorize dependencies, paid resources, licensed sessions or release actions beyond their separately recorded scope.

## Implementation handoff

The feature branch is `codex/reeds-pluggable-port`. The user explicitly authorized committing and pushing this checkpoint to that branch. Commit/push authorization is limited to this checkpoint. Reference GAMS commands, paid cloud use, PRs and releases retain their separate authorization.

| Scope | Current verdict | Evidence |
|---|---|---|
| Local cuOpt runtime, M1.GPU | PASS | Locked WSL2 install, physical RTX 5080 UUID, 11 GPU barrier iterations, and independent reproduction. See docs/port/local-runtime.md. |
| First generation slice, synthetic primals/objective/status | PASS for the five frozen cases | Four exact objectives and one expected infeasible result. Independent QA reproduced the semantic-key results and verified the source and solver log hashes. See docs/port/generation-slice.md. |
| Full M0 and M2–M3 | Open | Real scenario scope, full portable schemas, remaining numerical cases, dual checks and component coverage are pending. |
| Real-input execution and downstream milestones, M4–M8 | Open | No candidate real-input, licensed reference, cloud or national run has been performed. |

### Decisions to revisit

- **Real-input case.** Evaluate ND_small and Simple using the resolved switches, active technology/vintage domains, boundary flows and input availability. The current recommendation is a restricted two-zone ND_small first solve in 2010, conditional on a verified internal interface, explicit external boundary and complete provenance. Six required ND profile assets are absent from the checked local caches. Pre-market dropped and excess load must be modeled explicitly for 2010. Neither case is frozen. See docs/port/real-input-candidates.md for the one-zone diagnostic alternative, missing assets and active constraints.
- **Scope expansion.** Prioritize the transformations and equations actually active in the selected case. Revisit no-generation periods and nonunit PV/capacity-linkage inputs with numerical fixtures. Validate canonical row duals with direct RHS perturbations before reporting prices.
- **Data handoff and portability.** Freeze the portable prepared-input and result wire schemas, input provenance and the state/reliability exchange. The current prepared data are in-memory synthetic fixtures. Treat absolute evidence paths as local references and regenerate their artifacts on a fresh checkout when needed.
- **GPU headroom.** The smoke and tiny fixtures establish runtime readiness. Free VRAM before those runs varied considerably. Set measured RAM/VRAM limits for the real-input run after its matrix dimensions are known.
- **Reference and AWS.** Reuse verified reference artifacts where available. Keep new license checkout and cloud spending separately authorized. Activate AWS readiness at M7.

## Architecture and decisions

Proposed source layout (not present yet):

- `reeds_optimization/contracts.py`: versioned prepared data, sparse domains, scenario configuration, explicit prior state, result/status and capabilities.
- `reeds_optimization/data/`: Python transformations replacing active GAMS setup calculations.
- `reeds_optimization/backends/base.py`: modeling-backend protocol.
- `reeds_optimization/backends/linopy/`: variables, constraints, objective and model construction.
- `reeds_optimization/solvers/base.py`: solver capability/options/results protocol.
- `reeds_optimization/solvers/{highs,cuopt}.py`: adapters; prefer tested native Linopy integrations to reimplementing solver APIs.
- `reeds_optimization/{state,handoff,reporting}/`: sequential state, reliability exchange and compatible outputs.
- `tools/reeds_port/`: environment discovery, reference supervision, runner, comparison and metrics.
- `tests/optimization/`: independent fixtures, contract tests and parity tests.
- `docs/port/`: inventories, interface spec, support/tolerance matrices, run evidence and successful-run report.

These names are proposals to freeze at M0; existing `reeds/solver/` option files remain distinct.

Flow: existing preprocessing -> backend-neutral prepared data/state -> selected modeling backend -> compatible selected solver -> normalized result -> independent checks -> state/reliability/reporting. Keep Linopy/xarray model objects and cuOpt handles inside adapters. Shared contracts use documented tables, arrays and sparse semantic keys; new serialization dependencies require separately recorded user authorization. Do not require a universal symbolic algebra layer as a prerequisite: build the minimal data/result interfaces and backend entry point, then prove them with contract tests. A future modeling backend supplies its own faithful formulation implementation against the same contracts.

Model-backend and solver selection are separate configuration fields. A compatibility registry checks LP/MIP needs, dual availability, precision, warm-start/basis capabilities and file/native API support before constructing a model. Unknown options and unsupported pairs fail clearly. Solver-specific tuning is namespaced; common status, primal values, duals, objective offset and timing normalization have explicit conventions. Missing duals cannot silently become zero. Optional imports allow CPU-only environments and avoid loading GAMS in candidate execution.

Choose native Linopy solver integrations first, with thin adapters that normalize results. Use the existing HiGHS environment only for optional CPU comparison. Reject the alternative of coupling all data/state/reporting directly to Linopy, and avoid a speculative generic modeling language. Preserve existing GAMS defaults; initial candidate support is a deliberately restricted sequential LP scenario, not all defaults. In this checkout H2, Canada and storage are not generally off by default; resolve overlays before declaring supported configurations. Defer FINITO, MGA and nonsequential modes until individually inventoried and validated.

## Team ownership and scheduling

Coordinator/GoAppGo Engineering Manager owns shared contracts, launcher integration and these four files. A task may delegate a bounded shared-code edit to exactly one named agent under an exclusive file lease; coordinator does not edit those files until the handoff ends. Root control documents remain coordinator-only. The coordinator also owns manifest/schema definitions. Platform owns doctor.py, run.py, reference supervision and resource metrics; QA owns compare.py and independent residual/objective checkers. Agents propose interface changes to the coordinator. Workers are not alone in the codebase; never revert others' edits. Use file ownership, not competing branches in the shared tree. Do not commit/push during implementation without further explicit authorization.

| Track | GoAppGo owner | Exclusive ownership |
|---|---|---|
| Data | Backend Engineer (data) | data/, sparse domains, parameter transformation inventory |
| Model integration | Backend Engineer (model) | backends/linopy/model.py, variables.py, objective.py and constraint registry |
| Model components | Backend Engineers assigned per slice | Disjoint constraints/generation.py, constraints/storage.py, constraints/transmission.py; exact paths frozen before dispatch |
| Runtime | Platform Engineer | solvers/, tools/reeds_port runtime scripts except compare.py, experimental environment and AWS recipes |
| Quality | QA Engineer | tests/optimization/, tools/reeds_port/compare.py and independent residual/objective/comparison modules, tolerance and switch matrices |
| State/output | Backend Engineer (state) | state/, handoff/, reporting/ after contracts freeze |
| Runbook | Technical Writer | docs/port/ operator and successful-run reports; coordinator owns root runbook |

With four slots run coordinator plus three tracks at a time. QA expected answers must not be generated by the implementation under test. The final gate reviewer must also be distinct from the agent authoring those expected answers; coordinator assigns a separate reviewer turn/agent with read-only evidence access. Roster is a schedule of roles, not six simultaneous agents.

Execution uses the task graph below; aggregate milestone labels report completion and are not scheduler barriers. Initial critical path: minimal contracts/domain semantics -> CPU adapter plus core data -> generation/balance/objective slice -> storage/transmission integration -> restricted real-input execution -> multiyear/no-GAMS integration -> successful GPU reproduction/report. Data, independent QA fixtures and runtime work advance alongside the model path. GPU and reference work join only at the checks requiring them. Full M0/M2/M3 and all parity checks still must PASS before their aggregate completion or corresponding validation claims.

### Task readiness and dependency graph

- **C0 contract seed:** freeze versioned prepared-data/domain/variable/result/capability interfaces and a component plan. Validate schema examples and assign exact ownership. C0 is the relevant scoped M0.2 check, not a new unreviewed bypass.
- **F0 environment:** local discovery and dependency proposal can start alongside inventory; approved environment installation and M1.CPU smoke tests do not wait on the full equation inventory. GPU discovery similarly proceeds when access exists, without blocking CPU work.
- **D[s] data slice:** after C0 and the slice's M0.1 inventory, implement only that component's transformations/domains. No dependence on solver availability for pure data work.
- **Q[s] independent fixtures:** after the slice spec freezes, develop analytical inputs/expected values, comparison checks and M0.3 thresholds in parallel with D[s], without using implementation-generated expected answers.
- **R0 runtime:** after C0, implement fake adapters/status/capability/error handling; numerical CPU tests require M1.CPU and relevant frozen thresholds. GPU adapter work can use mocks while GPU checks await M1.GPU.
- **B[s] model slice:** after C0 and scoped M0.1/M0.2, implement planned component against schema-valid fixture data; do not wait for all production data or all solver pairs. Execute numerical tests only after Q[s] thresholds and the applicable runtime readiness PASS.
- **I[s] integration:** join D[s], Q[s], B[s] and the needed adapter; freeze a snapshot, run independent review and scoped M3 checks. A component cannot be declared accepted on mocks alone. Generation core fixes the shared variable interface; storage and transmission can then develop concurrently in disjoint files.
- **S0/O0 state/output:** start state controller, handoff schemas and report calculations after C0/result/state contracts using synthetic records; do not wait for all M3 or M4. Integrate with actual single-year outputs once that slice passes; production M5 acceptance still requires real-input evidence. CPU integration requires M4.EXEC.CPU, not aggregate M4.EXEC.
- **REAL:** M4.EXEC.CPU and M4.EXEC.GPU independently require full selected-scenario M0 inventory/contracts/thresholds and integration checks for every active component, plus their respective CPU or GPU readiness. M4.EXEC.CPU enables CPU-only multiyear/output integration while GPU work remains pending. M4.EXEC requires the GPU instance. CPU execution is an optional comparison. Reference checks join separately; no license/reference/AWS readiness edge into unrelated implementation.
- **REPORT:** M4.EXEC plus M5.EXEC/M5.2/M5.3 -> M6. New licensed reference jobs require M1.REF; verified existing exports require provenance checks only. Missing parity evidence remains BLOCKED for parity/overall completion, not for truthful execution reporting.
- **CLOUD:** M6 -> M7.READY -> M7.PILOT -> M7.PACIFIC -> M8. AWS account/quota/budget/provisioning gates activate only when the pilot is ready. Offline cloud-runner design and mocks can run earlier without paid resources or AWS credentials.

M0 checks are scoped by immutable component/scenario IDs: a slice may start once its own inventory/contracts and applicable authorization exist; numerical acceptance also requires its thresholds. Full M0 PASS requires the union of all selected real-case slices, with zero missing active items. Freeze each slice before its work; do not redefine scope after seeing failures. Full real-input acceptance cannot use a partial inventory.

### Four-slot rolling schedule

The coordinator is one of four slots; only three child agents may run at once. The table is a ready-work queue, not a requirement to wait for every row to finish. Reassign completed/blocked child agents immediately to the highest-priority ready task. Keep the generation/model integrator available on the critical path.

| Window | Child slot A | Child slot B | Child slot C | Coordinator |
|---|---|---|---|---|
| Seed | Data/inventory | QA specs/fixtures | Platform discovery/env proposal | Contracts, task graph, authorization records |
| CPU foundation | Core data slice | Generation model against fixtures | Runtime adapter OR QA harness, whichever is prerequisite-ready | Integrate seed, review disjoint slice evidence |
| Model expansion | Model integrator + generation fixes | Storage component | Transmission component OR QA checks | Shared registry handoffs and review queue |
| Real-case overlap | Real-input data/model integration | State/handoff/reporting | QA checks OR GPU adapter/runtime | Snapshot integration and dependency resolution |
| Acceptance rotation | Critical-path implementation continues | Fixture/check author finishes evidence | Independent eligible reviewer, read-only | Verify scope/hash/authorization, record verdict |
| GPU/report | Runtime/GPU operator | State/output corrections | Independent reproduction/reviewer | Evidence/runbook integration |

Do not reserve slots for waiting agents: finish the current turn, record the blocker and release capacity. Long-running external jobs are supervised by the coordinator/platform runner while an agent performs independent work or yields; agent availability does not imply GPU/CPU/license capacity. Never start a second supervisor for the same job.

Reviewer eligibility is tracked per slice, not per project. Running an unchanged frozen fixture does not make its runner an expected-result author. Record all contributing author IDs as sets; edits to fixture data, expected answers, checker logic or thresholds disqualify that contributor from reviewing the affected check. A reviewer may have authored a disjoint component but cannot review their own implementation, fixtures, expected answers or checker used by that gate. Freeze the author set before dispatching acceptance. Prefer reserving slot C for the eligible reviewer at an integration join; if none is eligible, retire an idle child and spawn a fresh GoAppGo QA reviewer in that slot. No fourth child and no fifth total agent. Reviewer returns a read-only verdict; authors make fixes and obtain a new snapshot review. Coordinator cannot substitute for an independent verdict on coordinator-authored contracts.

### Ownership, handoffs and evidence concurrency

Gate instances are keyed by gate ID, feature increment, scenario, backend/solver pair and contract version (for example M3.1/storage/storage-01/highs/v1). Downstream tasks list the exact instances required; aggregate labels do not imply all-pair or all-feature barriers.

Tasks record ID, component/scope hash, input contract versions, prerequisites, owned paths, author IDs, reviewer eligibility, CPU/GPU/license needs and required output/check IDs. Coordinator records ready/running/review/blocked/done states and blockers in the implementation notes; expected task durations and actual elapsed time are updated from observed work, without claiming a fixed speedup.

Use disjoint test files per component and one QA-owned comparison core; shared registries/contracts have a single writer at a time. Batch additive interface proposals at integration joins. A contract change must identify affected consumers and check IDs before applying; unaffected slices continue on their pinned version. Each acceptance record lists exact implementation, fixture/expected-result, checker, contract, input, environment, solver-setting and threshold dependencies. Invalidate verdicts only for changed dependency hashes and their transitive consumers; retain old evidence with explicit supersession links. Unknown dependency impact marks the affected verdict BLOCKED until rerun. Final full-snapshot suite catches cross-component interactions. This avoids rerunning unrelated expensive/licensed cases after every edit, without treating old evidence as current.

Before numerical acceptance or review, briefly freeze edits to affected paths, materialize a complete source/input/environment snapshot including relevant untracked files, and record hashes plus dirty patch. Release writers after snapshot creation; workers may continue on the shared tree while the runner and reviewer consume the immutable snapshot. Never benchmark or approve a mutable working tree. No git commit is required to create a snapshot and no unauthorized git actions are implied. Future runs must verify source copies against that snapshot.

### Execution resource scheduler

Agent slots and compute resources are separate limits. Platform records per-host numeric CPU thread/RAM/disk reservations with headroom before concurrent jobs; admit jobs only when summed reservations fit available budgets. Pure coding/read-only reviews may overlap jobs. Start with at most one heavy model-build/solve per host and one GPU solve per physical GPU; increase only after a measured concurrency trial passes the same correctness and memory ceilings. Lightweight tests may overlap only within reservations. The job ledger records owner, queued/running/completed/failed/interrupted state, PID/remote ID, CPU threads, RAM/VRAM, GPU UUID, wall limit, snapshot hash and artifact path. Release compute reservations only after child-process cleanup; no automatic retry of numerical, memory or license failures.

Timed benchmark samples reserve the host/GPU exclusively from other model builds, numerical tests, heavy preprocessing and solves. Record background-load checks and stage timing; developer editing on a different host may continue. Freeze thread counts including BLAS/OpenMP, settings, seeds, run order, cold/warm policy and sample count before timed comparisons; retain all samples and flag interference. Include competing data transfers in exclusivity checks. Numerical correctness runs may overlap reserved lightweight work without claiming comparable timing. Shared input caches are immutable and run outputs are unique per run ID. Serialize environment installation or use isolated environments; never mutate an environment used by an active job.

GAMS reference execution remains globally serialized across every agent/host under one operator and lease-state lock, including any hidden licensed preprocessing/export steps. A process exit does not release the lock until supported lease evidence confirms availability. License-unknown state blocks only licensed jobs; local unlicensed work proceeds. AWS concurrency is chosen only at M7.READY inside the authorized resource/cost envelope; local parallelism grants no cloud spending scope.


## Milestones and verification gates

### M0 — Freeze scope, contracts and approvals

Scope/files: four root documents; proposed docs/port/{inventory,interfaces,support-matrix,license-protocol}.md. Inventory setup, equations, reporting, data registrations and GAMS-dependent imports across launcher/preprocessing/reliability/postprocessing. Select exact resolved small scenario; inspect existing Simple (Kansas) and ND_small (North Dakota), rather than inventing geography blindly. ND_small disables important features and cannot alone prove storage/retirement support.

Acceptance: M0.1-M0.3 in the objective gate register below PASS. Local hardware and license discovery are separately scoped readiness checks activated only when their operations are scheduled; unavailable GPU/license access does not block interface design or unlicensed CPU work. Record dependency proposals before requesting authorization for concrete installs. No promises of national reference coverage from a free license.

Verification: read-only inventory with rg; `git status --short`; resolve cases overlay precedence from launcher; inspect license metadata using a confirmed non-checkout method only. Agent review records use the evidence schema below; separate authorization records name the actual user instruction, date, scope and limits.

### M1 — Reference protocol and environment foundations

Scope: runtime doctor, experimental environment specification, immutable reference artifacts, manifest/schema and QA analytical input specifications.

Acceptance: M1.CPU, M1.GPU and M1.REF are independently evaluated readiness tracks. M1.CPU permits CPU work to advance; GPU and licensed-reference checks become mandatory only for work using those resources. GPU readiness is required for candidate GPU execution. CPU readiness supports optional comparison work. Reference operations keep their separate authorization and parity gates. No changes to canonical environment.yml or new dependencies without recorded authorization. Current environment pins Python 3.14 and includes GAMS APIs; compatibility must be measured.

Reference protocol: one global reference-job mutex across local agents and participating machines; designate one operator/host. Record known license occupancy, permitted checkout duration, normal release/expiry semantics and supported cleanup procedure. Generate a reviewed batch manifest before running. Use one supervised licensed invocation at a time, no retries on checkout errors/timeouts. Collect reusable transformed parameters, semantic row/column mapping and model exports where permitted in the fewest sessions. On failure, retain artifacts and stop reference scheduling; do not retry until occupancy is confirmed clear. Terminating a process is not proof of license release. Do not manipulate license files, clock or vendor lease mechanisms. Keep credentials/license contents out of artifacts. Alternative without a safe session: continue unlicensed contract/unit work and obtain reviewed reference exports from an authorized operator; mark parity gates pending.

Verification: approved doctor command must prove versions and solver availability; inspect reference-supervisor tests for mutual exclusion, no retry, interrupted-process handling and lease-unknown state. No real checkout tests until operational approval.

### M2 — Pluggable runtime and independent QA harness

Scope: contracts, base modeling/solver interfaces, Linopy adapter shell and cuOpt adapter, result normalization, independent residual/objective checker and fixtures.

Acceptance: M2.1-M2.3 require Linopy/cuOpt. Optional CPU checks may advance independently. Missing GPU evidence leaves the required GPU check BLOCKED. Capability errors, duals, metrics and backend isolation are asserted by tests, not narrative review.

Proposed verification commands (not implemented): `python -m pytest tests/optimization/test_contracts.py tests/optimization/test_solvers.py`; `python tools/reeds_port/doctor.py --output <artifact-dir>`.

### M3 — Component formulation fixtures

Scope: backends/linopy/, QA fixtures, data transformations for declared domains. One-region/one-year 2–4-period hand-solvable examples; then two regions/two planning years, gas/wind/solar/battery, limited transmission, retirement and investment carryover. Assign a minimal fixture-only state controller to the state owner in M3; production orchestration and reliability remain in M5. Add emissions, demand growth, cheap storage and no-expansion variants, including binding constraints and expected infeasibility.

Acceptance: M3.1-M3.3 PASS using a frozen, enumerated fixture list and populated tolerance table. Corresponding GAMS fixtures are useful only under the reference protocol; synthetic examples do not establish actual ReEDS parity. Preserve GAMS conditional assignment versus row/term masks, aliases, missing/zero handling, rounding (including ceiling), fixed variable substitution, scales and offsets. Avoid Cartesian domain expansion.

Proposed verification: `python -m pytest tests/optimization/test_analytical.py tests/optimization/test_coupled.py`; named matrix comparison before presolve where permitted, normalizing fixed-variable substitution (`holdfixed=1`). QA applies M3 checks to generation/balance/objective before storage/transmission.

### M4 — Small real-input ReEDS single-year path

Scope: complete active transformation/equation coverage for a selected restricted real-input case, input prep/launcher integration and minimal compatible reporting. Inspect geography boundary exchanges and representative chronology explicitly. Reject unsupported settings before building a partial model. Keep reliability disabled/fixed only if explicitly part of the declared experimental scope; never imply full reliability equivalence.

Acceptance: M4.EXEC and M4.PARITY are separate required verdicts. M4.EXEC asserts real-input CPU/GPU execution and numeric resource ceilings; M4.PARITY asserts transformed-data/matrix/reference comparisons. Missing reference evidence leaves parity BLOCKED and cannot pass by explaining differences. No silent omission of active equations. Successful original preprocessing copied into a candidate run is not a fully GAMS-free end-to-end demonstration until all required dependencies are removed.

Proposed verification: `python tools/reeds_port/run.py --manifest <small-case.json> --modeling-backend linopy --solver cuopt` and independent comparator. Replace placeholders with verified absolute commands in run evidence.

### M5 — Sequential state, resource adequacy and GAMS-free reporting

Scope: state/, handoff/, reporting/, active financial/temporal calculations and post-solve updates. Replace mandatory GDX exchange with the versioned neutral schema validated at M0; isolate optional legacy compatibility readers. Preserve PRAS/reliability feedback, seeds, source copies and sequential ordering. Implement actual consumer schema needs rather than fake GDX compatibility.

Acceptance: M5.EXEC, M5.PARITY, M5.2 and M5.3 PASS for full M5: every year and selected reliability branch, exact output schemas, independent numeric checks and clean no-GAMS execution. Original GAMS-path neutrality has explicit file/configuration and, where required, output comparison evidence. Declare unsupported consumers before running acceptance.

Verification: `python -m pytest tests/optimization`; completed-run output smoke check `pytest tests/test_outputs.py --casepath <absolute-run-path>`; independent numerical comparisons and package/subprocess audit. Run repo-root `pytest` and `ruff check` in the correct environment; preserve and diagnose pre-existing failures, do not relax tests.

### M6 — Document a successful local Linopy/cuOpt ReEDS run

Required outcome: proposed `docs/port/successful_run.md` plus immutable artifact manifest. A real-input case must actually complete, using the native candidate path and GPU cuOpt; a plan, toy fixture, CPU-only result or reused licensed candidate execution is not success.

Report exact reproducible commands, source/input checksums, resolved scenario, supported restrictions, environment lock, GPU/driver/CPU/RAM, status/objective, feasibility evidence, reference comparisons (or explicit unavailable status), dual checks, output list, build/solve/report timings, peak RAM/VRAM and interpretation. Include a minimal reproduction recipe and read-only evidence locations. Distinguish execution success from established reference parity; M6 can report successful execution while marking broader parity pending, but cannot declare the overall port complete without the required gates.

Prerequisites: M4.EXEC, M5.EXEC, M5.2 and M5.3 PASS; M4.PARITY/M5.PARITY may remain BLOCKED and must be labeled in the report.

Acceptance: M6.1-M6.2 PASS from a separate QA agent rerun and artifact-to-report checks. Local execution/report reproduction does not depend on AWS readiness or national parity. Runbook records only commands actually verified.

### M7 — AWS reproduction and Pacific validation

Scope: portable artifact runner and AWS recipes, then approved pilot replicating local case before scaling. Existing reeds/hpc/aws_setup.sh is legacy guidance with disk-formatting commands; do not execute it for this work.

Activation: AWS readiness is evaluated only when M6 is complete and an M7 AWS pilot is ready for execution. Account, quota, pricing, budget, instance and provisioning prerequisites must not block M0-M6 or independent unlicensed/local work. Preparing portable tooling earlier does not activate AWS authorization.

Acceptance: M7.READY, M7.PILOT, M7.PACIFIC and M7.CLEANUP PASS. Choose instance only after measured CPU/GPU memory needs; confirm quota, current price, region, numeric maximum concurrency/runtime and recorded cost authorization. Run one GPU solve per GPU initially. Watchdog/termination and cleanup verification are required; budget alarms are not a hard cap. No paid execution is authorized by the planning request. Verify pilot source/input identity and numerical agreement, then full Pacific including feedback. Save failures and results before cleanup. Avoid licensed AWS jobs unless entitlement and lease policy explicitly permit them.

Verification: exact authorized provisioning command and cleanup check captured in report; `python postprocessing/compare_cases.py <absolute-reference-run> <absolute-candidate-run>` where output compatibility permits. Reference command in licensed environment: `python runreeds.py -b port_reference -c test -s Pacific`; use `-t` for dry run only after confirming license behavior, not as a license-free assumption.

### M8 — National validation and release-quality handoff

Scope: USA_defaults plus USA_decarb (or documented developer-guideline alternative), switch expansion and independent review.

Acceptance: M8.1-M8.3 PASS for the frozen national/default/decarbonization case list and required switch cells. Numeric failures cannot be overridden by an explanation of capacity, generation, transmission, price, cost, emissions or state differences. Runtime is measured against predeclared ceilings; no GPU speedup is required unless explicitly included in the manifest. Full-port claims require broader coverage than one national case. All applicable CI checks pass before human merge; preserve deployment/release approval holds. Deliver final validated runbook and evidence index. Missing reference/license/cloud availability remains a pending gate, never a completed checkbox.

Verification: repo-root pytest/ruff; numerical/switch/adapter tests; national comparison reports and final no-GAMS audit. Human controls any future commits, pushes, PRs and merges unless explicitly authorized.

## Test ladder and acceptance policy

Analytical -> coupled fixture -> restricted real input -> multiyear/reliability -> Pacific -> national/decarbonization. Size selection follows measured rows/columns/nonzeros and build/solve memory, not region count. Region restriction changes the study boundary and needs explicit import/export treatment. Synthetic local tests are fast checks, not substitutes for the required regular testing tier.

Separate solver validation (identical exported problem, multiple solvers), translation validation (original and candidate with common solver when possible), and end-to-end validation. Canonical semantic keys normalize order and fixed substitutions. Set per-quantity absolute/relative tolerances before runs, including scaled primal residuals, objective gap, bounds and output units, under the objective rubric below. Never change tolerances to conceal failure. Alternate optima can change dispatch/build patterns; explain aggregate differences with objective/feasibility evidence. Price claims require dual correctness, not only primal agreement.

Switch matrix columns: name; documented values; resolved selected value; owning transformations/equations; support status; tests; interaction coverage; evidence. Priority: Region, HourlyType, HourlyNumClusters, AnnualCap, H2, Canada, PRM_CapCredit and Storage, plus solve mode, FINITO and MGA. Deferred values fail clearly.

## Objective review protocol

All technical gates are self-reviewable by the coordinator and GoAppGo QA agent. The implementing agent supplies evidence; a separate QA agent, which did not produce the implementation or expected results, evaluates frozen artifacts without editing them. Coordinator checks evidence identity and records the verdict. No gate passes on words such as reviewed, signed-off, explained or complete alone. These milestone criteria supersede descriptive acceptance wording elsewhere in these documents.

Each gate emits proposed `docs/port/gates/<gate-id>/<instance-id>/<run-id>/acceptance.json` (large raw artifacts may live outside git). Instance IDs encode feature/scenario/backend-pair/contract version; unique run IDs prevent concurrent reviewers overwriting evidence. Evidence is immutable with supersession links; a coordinator-owned index points to the current verdict without replacing prior records. Required fields: gate/check IDs, declared scope, source/input/schema/tolerance/fixture hashes, exact command and working directory, tool versions, exit code, expected/actual values, artifact paths and SHA-256 hashes, implementation-author IDs, expected-result/checker/threshold-author IDs, reviewer identity/role, timestamp and verdict. Reviewer ID must be absent from all contributing author ID sets; coordinator schedules a different GoAppGo agent when QA authored the fixtures. States: PASS, FAIL, BLOCKED, NOT_APPLICABLE. Missing required evidence is BLOCKED; an executed violated assertion is FAIL. NOT_APPLICABLE needs a scope rule frozen before the run; lack of hardware/reference is not that rule. Every required assertion must PASS for its gate to PASS. Aggregate milestone PASS requires all required gates; partial CPU/execution progress retains separate verdicts.

Keep authorization separate: record actual user-instruction reference/date/scope/limits for dependency additions, licensed operations, paid cloud usage and release actions. Agents can verify the record exists and an operation fits it; they cannot fabricate authorization. User-directed agent technical review needs no additional human formulation sign-off. A new ambiguity or change outside the approved scope is still surfaced under repository rules. Start scoped model implementation after the applicable inventory, contracts and independent reviews pass.

### Numerical predicates and frozen inputs

M0 must populate a versioned machine-readable tolerance table, not just promise one: each quantity has units, atol, rtol, scaling formula, threshold rationale, fixture ID and solver precision/settings. No numeric check executes until those fields are finite, nonnegative and populated; no default tolerance or post-result relaxation. QA verifies thresholds against independently computed analytical fixtures and recorded solver tolerances before evaluating candidate comparison runs. A changed table creates a new validation campaign and invalidates affected verdicts; it does not erase the earlier failure. Threshold justification is recorded; the objective gate is schema completeness, fixture calibration and the explicit inequality, not a subjective claim of reasonableness.

For aligned numeric quantities require `abs(candidate-reference) <= atol + rtol*max(abs(candidate),abs(reference))`; record every failing semantic key. For constraints, compute violation independently from the canonical coefficients and returned primals: equality abs(lhs-rhs), <= max(lhs-rhs,0), >= max(rhs-lhs,0); bounds similarly. Normalize by each row's frozen scale (strictly positive, defined before the run), apply frozen residual thresholds and record maximum/raw/normalized violations. Recompute objective including offsets, weights and scaling; compare both solver-reported and reference/analytical values. Key sets, shapes, row senses, variable types, schema/order and unit labels compare exactly. Reject nonfinite numeric evidence unless the schema explicitly permits an infinite bound.

For alternate optima require both solutions independently feasible and objective-equivalent under frozen thresholds. Where both matrices exist, cross-evaluate both primals against both matrices. Record differing outputs as a separate category, never as automatic proof of formulation parity. Any output claimed equivalent still needs its own predicate. Dual-dependent prices require finite-difference tests and unit/sign conversion checks; otherwise that claim remains BLOCKED. Reports may describe differences but cannot turn a failed assertion into PASS.

### Objective gate register

| Gate | Required assertions / evidence |
|---|---|
| M0.1 Scope | Frozen resolved scenario and input/source hashes validate; every active transformation/equation/symbol maps to source location, owning module and test ID; count of unclassified active items = 0. Every excluded feature has an early-rejection test ID. |
| M0.2 Contracts | Versioned prepared-data/state/result/capability schemas validate positive and negative fixtures; model/solver option keys are independent; expected status/dual/units conventions are populated; ownership paths do not overlap. |
| M0.3 Thresholds | Numeric table and fixture list meet the rules above; each mandatory check references a threshold or exact-equality rule. Zero empty limits, unresolved mandatory cells or unknown fixture IDs. |
| M1.CPU | After dependency authorization, fresh pinned CPU environment creation, package imports and analytical smoke solve all exit 0; environment inventory captured; GAMS/cuOpt imports absent from candidate CPU path. |
| M1.GPU | Before GPU execution, local inventory has OS, CPU/RAM/disk, GPU/VRAM/driver and runtime versions; fresh pinned GPU environment and analytical cuOpt smoke run exit 0 with intended physical GPU logged. |
| M1.REF | Before any licensed job, policy/entitlement evidence and authorized batch manifest exist, lease availability confirmed through supported means; supervisor tests prove at most one job, zero automatic retries, lock retention/blocking after unknown lease, and rejection of a second host/job. Unknown occupancy blocks licensed work only. Reference artifacts carry source/input identities and hashes. |
| M2.1 Adapters | Enumerated required backend/solver pairs pass status, primal, objective and dual perturbation fixtures; observed residuals and errors satisfy frozen predicates. Linopy/cuOpt is required for full PASS. An optional CPU comparison has its own scoped checks. |
| M2.2 Isolation | Fake model backend runs through orchestration without Linopy; CPU-only process runs without cuOpt; candidate imports/subprocess traces show zero GAMS dependencies; model/solver pair and option rejection tests exit with the expected error before construction. |
| M2.3 Failure/metrics | Fixtures simulate infeasible, interrupted, solver-error and missing-dual states with exact expected classifications; required timing/memory fields validate; failures do not emit success. |
| M3.1 Analytical | Every frozen one-region fixture ID passes independent expected objective, primal/balance invariants and expected status; infeasible fixture is classified infeasible. |
| M3.2 Coupled | Both regions/years covered; binding transmission, storage loss/chronology, retirement, carryover, emissions, high-demand and cheap-battery variant assertions all pass. Minimum fixture state controller belongs to M3. |
| M3.3 Formulation | Named domains/senses/types match exactly, numeric transformed parameters/bounds/coefficient/RHS/offset checks pass; every active item has a passing check. Missing original reference leaves the ReEDS-parity subcheck BLOCKED even if analytical checks pass. |
| M4.EXEC.CPU / M4.EXEC.GPU | Separate per-backend gate instances: real input provenance/scenario validate; zero unimplemented active items for the selected case; run exits 0 with accepted optimal termination, independent feasible/objective checks PASS, and measured RAM/VRAM/time below frozen numeric ceilings. CPU PASS enables CPU state/output integration; aggregate M4.EXEC and M6 require GPU PASS. CPU execution is optional. |
| M4.PARITY | Reference identity matches declared baseline/input/switch manifests; all required transformed-data/matrix/output checks PASS. Missing reference is BLOCKED, never waived by 'where available'. |
| M5.EXEC State execution | Every modeled year has required prior/post-state and selected reliability feedback tables; exact schemas and independent state-transition/retirement/carryover invariants PASS. No missing year. |
| M5.PARITY State reference | Every modeled year's state/feedback tables match reference under frozen numeric predicates. Missing reference is BLOCKED. Required for full M5/overall parity, not for M6 execution reporting. |
| M5.2 Outputs | All predeclared required output files exist and exact headers/index order/units/dollar-year checks PASS; independent derived-output calculation checks PASS; reference-equivalence claims remain under the parity gates; unsupported consumers listed in frozen scope. |
| M5.3 Independence | Clean candidate environment contains no GAMS packages/binaries/license and completes required case; executed-process/import evidence agrees. Original default path files/configuration unchanged, or original-path neutral rerun passes all frozen comparisons if touched. |
| M6.1 Reproduction | Separate QA agent executes exact report recipe with frozen inputs/environment on GPU; exit 0, cuOpt backend and physical GPU recorded, expected outputs and independent checks PASS, second-run comparison meets predicates. No AWS readiness dependency. |
| M6.2 Report | Every required report field links to a hashed artifact; reported numeric values equal artifact values after declared display rounding; all commands are the exact successful commands; unavailable broader parity is explicitly BLOCKED, never labeled validated. |
| M7.READY | Activated only when M6 PASS and pilot is ready: resource request fits measured peak plus frozen headroom; current price/region/quota, maximum instances/runtime/storage and actual spending authorization recorded. Watchdog timeout and cleanup behavior tests PASS. No prerequisites from this gate are demanded at M0-M6. |
| M7.PILOT | Portable experiment-spec hashes match local: source snapshot, inputs, resolved scenario, schemas, thresholds and applicable solver settings. Per-run manifests separately record hardware/environment/run IDs; any allowed environment differences are frozen before the pilot and validated. Independent numeric/schema checks and local comparison PASS before Pacific launches. Full hardware-specific manifest hashes need not match. |
| M7.PACIFIC | Full Pacific state/reliability/output checks and reference comparison PASS; no missing stages or unexplained failed predicates. |
| M7.CLEANUP | Every resource created by run ID reconciled against provisioning inventory; zero unapproved continuing billable resources. Explicitly authorized retained storage identified with size/cost/lifetime. Logs and evidence retained. |
| M8.1 National | Both USA_defaults and USA_decarb (or predeclared guideline-compliant case list) have original/candidate run evidence and PASS all mandatory numeric/schema/state predicates. |
| M8.2 Coverage | Every supported switch value and predeclared interaction cell references PASS tests; every unsupported value has PASS rejection tests. No required support cell missing. Claims limited to tested scope. |
| M8.3 Final | Required pytest/ruff/CI command list frozen before final sweep; commands exit 0 and checks are green. Existing failures remain FAIL with baseline comparison, not silently excluded. All required gate evidence hashes verify and runbook recipe passes reproduction. |

### Resource activation and dependency rules

M0 is a scoped technical inventory/contract/threshold gate, not a whole-project coding barrier or a requirement to obtain every future resource. The task graph above governs execution readiness; aggregate gate completion still requires all scoped evidence. M1.CPU enables CPU-only M2/M3 tasks; M1.GPU enables GPU subchecks; M1.REF enables licensed reference execution or reuse of verified preexisting reference artifacts without a new checkout. Missing reference leaves parity gates pending but must not stop unrelated unlicensed implementation. Record partial progress without calling the aggregate milestone complete.

AWS readiness has no dependency edge into M0-M6. Only M7 AWS execution and dependent cloud/national validation wait on M7.READY authorization and capacity. Prepare platform code earlier using mocks/local tests. If M7 is BLOCKED, continue any independent local work and report the specific missing resource; do not reopen local acceptance or require AWS setup in advance.

## Artifact contract

Every unique run directory has manifest.json, config/, logs/, metrics/, model/, outputs/, comparison/ and completion.json. Include source revision and dirty-patch checksum, frozen-copy source hashes, input hashes, resolved switches, seeds, environment/container digest, solver/options and hardware. Stable symbols, bounds, sense, offset, counts and model exports are recorded where practical and licensed. Keep reference bundles read-only; register creation policy and provenance.

Measure preprocessing/build/export/transfer/solve/reliability/report time separately, peak host RAM and GPU VRAM. Status distinguishes success, infeasible, solver failure, memory failure, interrupted and validation failure; license occupancy unknown is separate from process completion. Store no secrets. One portable experiment specification drives local and cloud runs; its source/input/scenario/schema/threshold/solver-setting hashes match. Hardware, timestamps, run IDs and approved environment differences belong to separate per-run provenance manifests, not the portable identity hash.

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
- [x] User delegates technical gate review to agents; technical PASS does not require routine human sign-off.
- [x] Scoped CPU and WSL2 cuOpt dependency installation authorization recorded. Additional packages require separate authorization.
- [x] M1.GPU runtime smoke and independent reproduction passed.
- [x] Five synthetic generation primal/objective/status checks passed and were independently reproduced.
- [ ] M0 scope/contracts/scenario/threshold checks PASS; future resource readiness is separate.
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

2026-12-07 objective-gate revision: user delegates technical reviews to agents and defers AWS readiness until the AWS milestone is executable. Added explicit gate IDs, required evidence/verdict schema, numerical predicates, partial-resource readiness tracks and separate authorization records. QA agent independently identified subjective wording and missing pass predicates; incorporated its rubric. No implementation or runtime gate has been passed by this document review.

Objective-review follow-up: resolved aggregate-milestone dependency ambiguity by separating M5.EXEC from M5.PARITY and specifying M6 prerequisite IDs. Removed obsolete M0 license requirement. Evidence explicitly records implementation/expected-result author IDs and a distinct reviewer ID. AWS readiness remains exclusively M7-scoped.

2026-12-07 concurrency revision: replaced aggregate execution barriers with scoped task readiness and a four-slot rolling queue; split disjoint model constraint ownership; started state/output against frozen schemas; added independent reviewer rotation, immutable snapshot reviews, dependency-aware evidence invalidation and separate host/GPU/license resource admission. AWS readiness remains M7-only. This changes scheduling, not acceptance predicates or authorized implementation scope.

Concurrency review follow-up: architecture and QA agents found evidence-path collisions and a local/AWS hardware-manifest hash contradiction; evidence now uses unique instance/run paths and immutable supersession records, while AWS reproduction compares portable experiment identity and validates per-run environment differences separately. Structural and whitespace checks passed; runtime gates remain unexecuted.

2026-12-07 kickoff: the user requested execution of kickoff-prompt.txt, authorizing M0 and scoped local implementation once prerequisite gates pass. Dependency installation, GAMS reference jobs and paid cloud execution remain separately gated. The implementation branch is codex/reeds-pluggable-port. Direct comparison with main showed only the five kickoff/control files on the planning branch.

2026-12-07 GoAppGo prerequisite: verified the clean catalog at d117eac829147db4736453a6f89956998377244f, the installer and shared context, all 16 user-scope role files under C:/Users/Savan/.codex/agents against the catalog, and both skill installations under C:/Users/Savan/.agents/skills with user-scope metadata. The named Backend, QA and Platform agents were dispatched successfully. No refresh or backup was needed.

| Task | Status | Exclusive path | Evidence expected |
|---|---|---|---|
| C0 contract seed | Partial | docs/port/interfaces.md, reeds_optimization/contracts.py, tests/optimization/test_contracts.py and root control files | Sparse domain validator and eight tests implemented. Full M0.2 is BLOCKED pending the remaining schemas and evidence. |
| Generation M0.1 inventory | Draft complete | docs/port/inventory.md | Source/test mapping and case overlay analysis |
| Generation M0.3 fixture design | Draft complete | docs/port/analytical-fixtures.md | Hand-derived results, test IDs and threshold proposal |
| F0 environment discovery | Proposal ready | docs/port/local-runtime.md | Actual machine and package facts plus pinned dependency proposal |

The candidate package lives at reeds_optimization rather than under reeds. Importing a reeds subpackage runs the existing eager reeds initializer. A separate package preserves the original initializer and gives the candidate a standard import path with no legacy runtime imports. Its current scope is only the first sparse-domain validation slice.

Local validation ran python -B -m unittest discover -s tests/optimization -v (eight tests passed) and a fresh interpreter asserted that importing the contract loaded none of reeds, gams, gdxpds, linopy, cuopt or highspy. The existing repository pytest command could not start in the selected Windows interpreter because pytest was absent. Ruff was not on PATH. No runtime readiness, full M0 gate or default-case comparison has passed.

Independent GoAppGo QA reviewed the interface draft and the initial sparse validator. The initial suite passed, but reviewer probes exposed accepted malformed keys, non-integer years and multiple regions. The validator and regression tests now cover those cases. The CPU package lock resolves 28 distributions. The provisional WSL GPU lock resolves 71 distributions. CPU environment authorization was requested in this chat. The proposed GPU environment still needs separate approval and verified resolution in the guest.

GoAppGo QA reviewer c0_review independently reran the corrected sparse increment, with no authorship overlap with the coordinator. The unittest command exited 0 with eight passing tests. Separate probes confirmed rejection of malformed capacity, float year and multiple regions. This is component evidence, with full M0.2 BLOCKED. Reviewed working-tree hashes:

- `reeds_optimization/contracts.py` SHA-256 `0a992ad8b6752f1684d6e1acb5cdc8808676807750ddf6e82f030a8e2ddcbc85`
- `tests/optimization/test_contracts.py` SHA-256 `92f12f473ee9237c3e5a75dc47ae389441d4d33b044e0c9d443b326936b8198b`


C0 continuation added version 1 prepared coefficient validation in reeds_optimization/prepared.py and normalized termination/validation records in reeds_optimization/outcomes.py. Coefficients cover demand/hours, initial capacity, generation mode and availability, variable and fixed operating cost, investment bounds and objective controls. The single operational scenario has implicit probability one in this increment. Independent QA reproduced an iterator bypass, mutable rows, invalid records and an oversized numeric conversion. Implementation and regression tests now reject those cases. The updated dependency-free suite passed 16 tests. The full prepared/result wire schema, provenance, state, duals and independent gate review remain open. No new packages or licensed workflows were used.

2026-12-07 CPU authorization: the user approved the isolated CPU environment in this chat after reviewing the proposal. The install uses the existing Windows Python 3.13.5, C:/Users/Savan/.venvs/reeds-port-cpu, and the exact hash-pinned CPU lock. GPU dependency installation, licensed operations and AWS remain outside this approval.

CPU runtime M1.CPU evidence: installation, pip check, and the analytical CPU smoke succeeded. Independent QA reproduced the exact status and objective. See docs/port/local-runtime.md for commands, observed values and hashes. M0.1, full M0.2 and M0.3 remain pending for the formulation slice. A separate dependency-free selection contract now tests model/solver compatibility, option namespaces, LP/MIP requirements and dual capability rejection. Candidate pytest passed 18 tests and 32 subtests. Full repo pytest failed at collection because this isolated lane lacks h5py and gdxpds. No GAMS or GPU solve was attempted.


2026-12-07 solver scope correction: the user clarified that cuOpt is the required solver. The earlier HiGHS result is optional runtime evidence. It does not satisfy solver acceptance or gate completion for the real-input path. Reorder work toward the cuOpt runtime and selected formulation. Today's WSL2 query showed 479 MiB free out of 16,303 MiB on the RTX 5080. The isolated GPU dependencies remain outside the CPU installation authorization.

GPU authorization: the user selected option one, approving the isolated Ubuntu WSL2 cuOpt package lock and the required Python venv support. The new environment is /home/avan/.venvs/reeds-port-cuopt. An Ubuntu package index refresh recovered the initial 404 for the venv package. The approved venv package required matching Python 3.12 and libexpat patch packages. No driver changes, reference operations or AWS operations were authorized or attempted.


GPU runtime first execution passed its analytical oracle with Linopy 0.10.1/cuOpt 26.10.1, physical RTX 5080 UUID verified in CUDA and cuOpt logs. Independent reproduction is pending. The separate first generation increment has a reviewed formulation plan and executable analytical fixtures. QA cleared scoped builder implementation and identified remaining acceptance checks for nonunit PV and capacity linkage, periods with no generation, frozen GPU thresholds, and dual perturbations.


M1.GPU runtime verified: isolated hash-checked install, pip check, CUDA device identity, native barrier smoke and independent reproduction all succeeded. Linopy/cuOpt both used the verified physical device. Do not take smoke headroom as the real-input limit.

The first generation builder, bridge, detached output and independent checker are present. WSL candidate suite exited 0 with 61 tests and 40 subtests. Five prepared generation fixture outcomes matched their oracles on the cuOpt path. Evidence is in docs/port/generation-slice.md. Achieving complete scoped numerical acceptance still requires the declared dual/price checks and expanded numerical fixtures for nonunit coefficients and empty generation. Full real-input gates still require an active-feature inventory, preprocessing replacement and validated scenario selection.


Independent GoAppGo QA reproduced the five-case generation run from the frozen snapshot and verified the 20 source/fixture/lock hashes. The next scoped inventory compares Simple and ND_small for a restricted real-input run, including region boundaries, actual source availability and additional active equations. This keeps real-input qualification separate from the passing analytical fixtures.

Publication checkpoint: the implementation branch was fast-forwarded to the latest planning commit d9d5aeff, preserving the portable kickoff and skill setup. The candidate verification suite passed 61 tests and 40 subtests in WSL before staging. The tracked control documents and candidate code carry the execution checkpoint. Raw machine-local logs and environments are kept outside Git.


Added an opt-in standalone GAMS/CPLEX reference fixture and an offline artifact comparison for F-GEN-01. The configured comparison checks normal completion, optimal status, independent feasibility/cost, and direct agreement of primal values and objectives. The comparator tests use fabricated records and do not invoke either solver. The licensed reference execution and full ReEDS model comparison remain pending.

Independent QA reviewed the reference equations, CSV mappings and objective scaling without running GAMS. The candidate suite passed 67 tests and 40 subtests after adding regression coverage for mismatched dispatch, invalid reference status, duplicate records and malformed semantic keys.
