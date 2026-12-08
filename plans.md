# ReEDS port execution plan

## Status and authority

Planning baseline: 2026-12-07. Source baseline inspected: main at 34b7a3e8. Planning documents are the only changes authorized for the current commit. No port implementation, dependency installation, licensed solve or AWS provisioning has occurred. This file is the execution source of truth; mark gates complete only with artifact evidence.

The user explicitly requests GoAppGo parallel execution, independent modeling/solver plugins, local small cases, AWS larger cases, a documented successful Linopy/cuOpt ReEDS run, and careful GAMS checkout management. The user's 2026-12-07 instruction delegates technical gate review to the agents. Record a plan before formulation edits; use an independent QA agent for technical checkpoints and continue on PASS without asking for milestone confirmation. This delegation replaces routine human technical sign-off, but does not authorize dependencies, paid resources, licensed sessions or release actions beyond their separately recorded scope.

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

Flow: existing preprocessing -> backend-neutral prepared data/state -> selected modeling backend -> compatible selected solver -> normalized result -> independent checks -> state/reliability/reporting. Keep Linopy/xarray model objects and cuOpt handles inside adapters. Shared contracts use documented tables, arrays and sparse semantic keys; new serialization dependencies require separately recorded user authorization. Do not require a universal symbolic algebra layer as a prerequisite: build the minimal data/result interfaces and backend entry point, then prove them with contract tests. A future modeling backend supplies its own faithful formulation implementation against the same contracts.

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

With four slots run coordinator plus three tracks at a time. QA expected answers must not be generated by the implementation under test. The final gate reviewer must also be distinct from the agent authoring those expected answers; coordinator assigns a separate reviewer turn/agent with read-only evidence access. Roster is a schedule of roles, not six simultaneous agents.

Execution dependency graph: M0 -> M1.CPU -> CPU portions of M2/M3 -> M4.EXEC; GPU portions additionally require M1.GPU. M4.EXEC plus M5.EXEC/M5.2/M5.3 -> M6 -> M7 -> M8. Reference comparisons run alongside these tasks using verified artifacts or M1.REF for new licensed jobs; missing reference blocks parity acceptance, not independent execution development or the truthful M6 report. Full M3/M4/M5 parity verdicts remain mandatory for overall completion. M5 development starts once M2 contracts and M3 model interfaces stabilize; real-input M5 execution integration requires M4.EXEC. This allows state/reporting development to overlap real-input data/model validation. Runtime discovery, reporting inventory and AWS runner design can proceed alongside M1-M4; paid cloud execution cannot. M3 splits into generation/balance/objective and storage/transmission increments, each evaluated by QA against the gate rubric. Once model interfaces stabilize, schedule state/output alongside QA and platform. Assign the critical-path model agent uninterrupted ownership; coordinator integrates only at contract boundaries. Reuse agents and send bounded tasks with owned paths, dependency inputs, acceptance evidence and handoff requirements.

## Milestones and verification gates

### M0 — Freeze scope, contracts and approvals

Scope/files: four root documents; proposed docs/port/{inventory,interfaces,support-matrix,license-protocol}.md. Inventory setup, equations, reporting, data registrations and GAMS-dependent imports across launcher/preprocessing/reliability/postprocessing. Select exact resolved small scenario; inspect existing Simple (Kansas) and ND_small (North Dakota), rather than inventing geography blindly. ND_small disables important features and cannot alone prove storage/retirement support.

Acceptance: M0.1-M0.3 in the objective gate register below PASS. Local hardware and license discovery are separately scoped readiness checks activated only when their operations are scheduled; unavailable GPU/license access does not block interface design or unlicensed CPU work. Record dependency proposals before requesting authorization for concrete installs. No promises of national reference coverage from a free license.

Verification: read-only inventory with rg; `git status --short`; resolve cases overlay precedence from launcher; inspect license metadata using a confirmed non-checkout method only. Agent review records use the evidence schema below; separate authorization records name the actual user instruction, date, scope and limits.

### M1 — Reference protocol and environment foundations

Scope: runtime doctor, experimental environment specification, immutable reference artifacts, manifest/schema and QA analytical input specifications.

Acceptance: M1.CPU, M1.GPU and M1.REF are independently evaluated readiness tracks. M1.CPU permits CPU work to advance; GPU and licensed-reference checks become mandatory only for work using those resources. Full M1 acceptance requires all three, but the full-M1 label is not a dependency of CPU-only M2/M3 development. No changes to canonical environment.yml or new dependencies without recorded authorization. Current environment pins Python 3.14 and includes GAMS APIs; compatibility must be measured.

Reference protocol: one global reference-job mutex across local agents and participating machines; designate one operator/host. Record known license occupancy, permitted checkout duration, normal release/expiry semantics and supported cleanup procedure. Generate a reviewed batch manifest before running. Use one supervised licensed invocation at a time, no retries on checkout errors/timeouts. Collect reusable transformed parameters, semantic row/column mapping and model exports where permitted in the fewest sessions. On failure, retain artifacts and stop reference scheduling; do not retry until occupancy is confirmed clear. Terminating a process is not proof of license release. Do not manipulate license files, clock or vendor lease mechanisms. Keep credentials/license contents out of artifacts. Alternative without a safe session: continue unlicensed contract/unit work and obtain reviewed reference exports from an authorized operator; mark parity gates pending.

Verification: approved doctor command must prove versions and solver availability; inspect reference-supervisor tests for mutual exclusion, no retry, interrupted-process handling and lease-unknown state. No real checkout tests until operational approval.

### M2 — Pluggable runtime and independent QA harness

Scope: contracts, base modeling/solver interfaces, Linopy adapter shell, HiGHS/cuOpt adapters, result normalization, independent residual/objective checker and fixtures.

Acceptance: M2.1-M2.3 PASS for every required pair (initially Linopy/HiGHS and Linopy/cuOpt). CPU checks may advance independently, but missing GPU evidence leaves the GPU check BLOCKED; it is never silently omitted as an unavailable pair. Capability errors, duals, metrics and backend isolation are asserted by tests, not narrative review.

Proposed verification commands (not implemented): `python -m pytest tests/optimization/test_contracts.py tests/optimization/test_solvers.py`; `python tools/reeds_port/doctor.py --output <artifact-dir>`.

### M3 — Component formulation fixtures

Scope: backends/linopy/, QA fixtures, data transformations for declared domains. One-region/one-year 2–4-period hand-solvable examples; then two regions/two planning years, gas/wind/solar/battery, limited transmission, retirement and investment carryover. Assign a minimal fixture-only state controller to the state owner in M3; production orchestration and reliability remain in M5. Add emissions, demand growth, cheap storage and no-expansion variants, including binding constraints and expected infeasibility.

Acceptance: M3.1-M3.3 PASS using a frozen, enumerated fixture list and populated tolerance table. Corresponding GAMS fixtures are useful only under the reference protocol; synthetic examples do not establish actual ReEDS parity. Preserve GAMS conditional assignment versus row/term masks, aliases, missing/zero handling, rounding (including ceiling), fixed variable substitution, scales and offsets. Avoid Cartesian domain expansion.

Proposed verification: `python -m pytest tests/optimization/test_analytical.py tests/optimization/test_coupled.py`; named matrix comparison before presolve where permitted, normalizing fixed-variable substitution (`holdfixed=1`). QA applies M3 checks to generation/balance/objective before storage/transmission.

### M4 — Small real-input ReEDS single-year path

Scope: complete active transformation/equation coverage for a selected restricted real-input case, input prep/launcher integration and minimal compatible reporting. Inspect geography boundary exchanges and representative chronology explicitly. Reject unsupported settings before building a partial model. Keep reliability disabled/fixed only if explicitly part of the declared experimental scope; never imply full reliability equivalence.

Acceptance: M4.EXEC and M4.PARITY are separate required verdicts. M4.EXEC asserts real-input CPU/GPU execution and numeric resource ceilings; M4.PARITY asserts transformed-data/matrix/reference comparisons. Missing reference evidence leaves parity BLOCKED and cannot pass by explaining differences. No silent omission of active equations. Successful original preprocessing copied into a candidate run is not a fully GAMS-free end-to-end demonstration until all required dependencies are removed.

Proposed verification: `python tools/reeds_port/run.py --manifest <small-case.json> --modeling-backend linopy --solver highs` and same command with `--solver cuopt`; independent comparator. Replace placeholders with verified absolute commands in run evidence.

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

Each gate emits proposed `docs/port/gates/<gate-id>/acceptance.json` (large raw artifacts may live outside git). Required fields: gate/check IDs, declared scope, source/input/schema/tolerance/fixture hashes, exact command and working directory, tool versions, exit code, expected/actual values, artifact paths and SHA-256 hashes, implementation-author ID, expected-result-author ID, reviewer identity/role, timestamp and verdict. Reviewer ID must differ from both author IDs; coordinator schedules a different GoAppGo agent when QA authored the fixtures. States: PASS, FAIL, BLOCKED, NOT_APPLICABLE. Missing required evidence is BLOCKED; an executed violated assertion is FAIL. NOT_APPLICABLE needs a scope rule frozen before the run; lack of hardware/reference is not that rule. Every required assertion must PASS for its gate to PASS. Aggregate milestone PASS requires all required gates; partial CPU/execution progress retains separate verdicts.

Keep authorization separate: record actual user-instruction reference/date/scope/limits for dependency additions, licensed operations, paid cloud usage and release actions. Agents can verify the record exists and an operation fits it; they cannot fabricate authorization. User-directed agent technical review needs no additional human formulation sign-off. A new ambiguity or change outside the approved scope is still surfaced under repository rules. This plan review does not start model implementation.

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
| M2.1 Adapters | Enumerated required backend/solver pairs pass status, primal, objective and dual perturbation fixtures; observed residuals and errors satisfy frozen predicates. Both initial pairs required for full PASS. |
| M2.2 Isolation | Fake model backend runs through orchestration without Linopy; CPU-only process runs without cuOpt; candidate imports/subprocess traces show zero GAMS dependencies; model/solver pair and option rejection tests exit with the expected error before construction. |
| M2.3 Failure/metrics | Fixtures simulate infeasible, interrupted, solver-error and missing-dual states with exact expected classifications; required timing/memory fields validate; failures do not emit success. |
| M3.1 Analytical | Every frozen one-region fixture ID passes independent expected objective, primal/balance invariants and expected status; infeasible fixture is classified infeasible. |
| M3.2 Coupled | Both regions/years covered; binding transmission, storage loss/chronology, retirement, carryover, emissions, high-demand and cheap-battery variant assertions all pass. Minimum fixture state controller belongs to M3. |
| M3.3 Formulation | Named domains/senses/types match exactly, numeric transformed parameters/bounds/coefficient/RHS/offset checks pass; every active item has a passing check. Missing original reference leaves the ReEDS-parity subcheck BLOCKED even if analytical checks pass. |
| M4.EXEC | Real input provenance and scenario validate; zero unimplemented active items; CPU and GPU runs exit 0 with accepted optimal termination, independent feasible/objective checks PASS, and measured RAM/VRAM/time below numeric ceilings frozen before run. |
| M4.PARITY | Reference identity matches declared baseline/input/switch manifests; all required transformed-data/matrix/output checks PASS. Missing reference is BLOCKED, never waived by 'where available'. |
| M5.EXEC State execution | Every modeled year has required prior/post-state and selected reliability feedback tables; exact schemas and independent state-transition/retirement/carryover invariants PASS. No missing year. |
| M5.PARITY State reference | Every modeled year's state/feedback tables match reference under frozen numeric predicates. Missing reference is BLOCKED. Required for full M5/overall parity, not for M6 execution reporting. |
| M5.2 Outputs | All predeclared required output files exist and exact headers/index order/units/dollar-year checks PASS; independent derived-output calculation checks PASS; reference-equivalence claims remain under the parity gates; unsupported consumers listed in frozen scope. |
| M5.3 Independence | Clean candidate environment contains no GAMS packages/binaries/license and completes required case; executed-process/import evidence agrees. Original default path files/configuration unchanged, or original-path neutral rerun passes all frozen comparisons if touched. |
| M6.1 Reproduction | Separate QA agent executes exact report recipe with frozen inputs/environment on GPU; exit 0, cuOpt backend and physical GPU recorded, expected outputs and independent checks PASS, second-run comparison meets predicates. No AWS readiness dependency. |
| M6.2 Report | Every required report field links to a hashed artifact; reported numeric values equal artifact values after declared display rounding; all commands are the exact successful commands; unavailable broader parity is explicitly BLOCKED, never labeled validated. |
| M7.READY | Activated only when M6 PASS and pilot is ready: resource request fits measured peak plus frozen headroom; current price/region/quota, maximum instances/runtime/storage and actual spending authorization recorded. Watchdog timeout and cleanup behavior tests PASS. No prerequisites from this gate are demanded at M0-M6. |
| M7.PILOT | Same local manifest/source/input/schema hashes used on AWS; independent numeric/schema checks and local comparison PASS before Pacific launches. |
| M7.PACIFIC | Full Pacific state/reliability/output checks and reference comparison PASS; no missing stages or unexplained failed predicates. |
| M7.CLEANUP | Every resource created by run ID reconciled against provisioning inventory; zero unapproved continuing billable resources. Explicitly authorized retained storage identified with size/cost/lifetime. Logs and evidence retained. |
| M8.1 National | Both USA_defaults and USA_decarb (or predeclared guideline-compliant case list) have original/candidate run evidence and PASS all mandatory numeric/schema/state predicates. |
| M8.2 Coverage | Every supported switch value and predeclared interaction cell references PASS tests; every unsupported value has PASS rejection tests. No required support cell missing. Claims limited to tested scope. |
| M8.3 Final | Required pytest/ruff/CI command list frozen before final sweep; commands exit 0 and checks are green. Existing failures remain FAIL with baseline comparison, not silently excluded. All required gate evidence hashes verify and runbook recipe passes reproduction. |

### Resource activation and dependency rules

M0 is a technical scope/contract/threshold gate, not a requirement to obtain every future resource. M1.CPU enables CPU-only M2/M3 tasks; M1.GPU enables GPU subchecks; M1.REF enables licensed reference execution or reuse of verified preexisting reference artifacts without a new checkout. Missing reference leaves parity gates pending but must not stop unrelated unlicensed implementation. Record partial progress without calling the aggregate milestone complete.

AWS readiness has no dependency edge into M0-M6. Only M7 AWS execution and dependent cloud/national validation wait on M7.READY authorization and capacity. Prepare platform code earlier using mocks/local tests. If M7 is BLOCKED, continue any independent local work and report the specific missing resource; do not reopen local acceptance or require AWS setup in advance.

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
- [x] User delegates technical gate review to agents; technical PASS does not require routine human sign-off.
- [ ] Concrete new-dependency authorization recorded before installs (separate from technical verdict).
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
