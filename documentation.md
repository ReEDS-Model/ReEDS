# ReEDS alternative backend operator runbook

## Current state

The pluggable ReEDS optimization port is in M0 discovery and interface design. The prepared generation slice runs through Linopy and cuOpt on analytical fixtures. The real-input runner and successful-run report are future deliverables. Read plans.md for milestones and approval gates.

The intended path preserves existing input preparation and replaces GAMS calculations/model construction/state/reporting as required. Linopy is the first modeling plugin. cuOpt is the required solver for the real-input path. HiGHS is available for optional CPU comparisons. The finished candidate must run without GAMS; reference tools stay separate.

See the [optimization architecture explainer](docs/port/architecture-explainer.md) for a GAMS/CPLEX walkthrough and guidance on adding a solver or modeling framework.

## Setup and discovery

Existing environment.yml specifies the original ReEDS environment and GAMS-related packages; it is not a verified installation recipe for the new backend. New dependency installation requires separate user authorization; agents perform technical review using the objective gate register. User GPU PC OS, CPU/RAM/disk, driver and package compatibility remain unknown. Hardware available by user report: RTX 5080; actual memory and available headroom must be measured. AWS account/region/quota/budget are not established.

Use the M0 local runtime inventory to identify the Windows Python interpreter and existing packages before running port commands. The previous planning shell's environment is historical.

There is currently no one-command start for the port. M4 must provide and verify a manifest-driven command; M6 must replace the proposed example below with an exact successful recipe.

The candidate sparse-domain validator is in reeds_optimization/contracts.py. From the repository root, its standard-library checks run with `python -B -m unittest discover -s tests/optimization -v`. The test cases cover sparse generation eligibility and rejection of missing or duplicate demand, foreign generation keys, invalid investment domains and the wrong modeled year.

The [local runtime proposal](docs/port/local-runtime.md) records the machine inventory and CPU/GPU dependency locks. The isolated Windows CPU and Ubuntu WSL2 cuOpt environments are installed and verified. The CPU environment is optional. The first slice starts with prepared analytical inputs. The next proposed real-input case is a restricted two-zone ND_small first solve in 2010. It still needs the missing profiles, a verified interface and boundary, pre-market slack and the remaining active equations. The [candidate assessment](docs/port/real-input-candidates.md) also covers a one-zone diagnostic and Simple.

## Proposed commands — not implemented

```bash
python tools/reeds_port/doctor.py --output <artifact-dir>
python tools/reeds_port/run.py --manifest <scenario.json> --modeling-backend linopy --solver highs
python tools/reeds_port/run.py --manifest <scenario.json> --modeling-backend linopy --solver cuopt
python tools/reeds_port/compare.py --reference <reference-run> --candidate <candidate-run>
```

Do not treat these as working instructions. Freeze interfaces at M0 and update this runbook after executing real commands.

## Existing verification interfaces

Run from repository root in the correctly configured environment:

```bash
pytest
ruff check
pytest tests/test_outputs.py --casepath /absolute/path/to/completed/run
python postprocessing/compare_cases.py /absolute/path/to/reference /absolute/path/to/candidate
```

Existing output tests check file presence, not model equivalence. Plain pytest can depend on completed-run fixtures and required inputs. Record failures without skipping or relaxing them to pass. Comparison requires real compatible outputs and postprocessing dependencies. Original reference launcher example, requiring license-protocol approval first: `python runreeds.py -b port_reference -c test -s Pacific`. Never assume a dry run cannot contact licensing.

## Reproduce the current cuOpt checkpoint

Use the WSL2 environment and GPU smoke commands in [the runtime runbook](docs/port/local-runtime.md). From a WSL shell at the repository root, set CUDA_VISIBLE_DEVICES to the verified physical GPU UUID. Then run the following with the installed guest environment:

```bash
/home/avan/.venvs/reeds-port-cuopt/bin/python -B -m pytest tests/optimization -q
PYTHONPATH="$PWD" /home/avan/.venvs/reeds-port-cuopt/bin/python -B \
  tests/optimization/verify_cuopt_generation.py /absolute/path/to/new-fixture-results
```

Use a new output directory per run. Expect four optimal cases with USD objectives 274, 279.50, 287.25 and 94, plus the expected infeasible case. The runner writes status, semantic-key primals, objectives and native log hashes. [Recorded validation](docs/port/generation-slice.md)

## Resume equivalence testing

Start with the [equivalence-testing walkthrough](docs/port/architecture-explainer.md#how-we-test-equivalence-with-gams-and-cplex). It maps the reproduced fixture checks to the remaining same-matrix solver, GAMS-to-Linopy formulation and end-to-end case comparisons. The current checkpoint validates the synthetic generation slice. Real-input equivalence remains pending.

## License-session procedure

Before the first GAMS execution, record actual license category, entitlements, checkout/expiry policy, supported release method and occupancy check with the operator. The user has experienced long timed checkouts. Use one reference operator and one global lock across agents/machines; no parallel licensed jobs or automatic retries. Review a batch once, export reusable reference evidence in as few sessions as practical, then reuse those artifacts. If occupancy is unknown or a checkout fails, stop reference jobs. A terminated process does not prove release. Never expose license files/credentials or alter vendor lease mechanisms.

## Demo and evidence recipe

Planned demos: hand-solvable component -> two-region/two-year fixture -> small real-input case on CPU -> same real-input case on cuOpt -> multiyear/reliability -> AWS pilot/Pacific -> national comparisons. Reuse Simple/ND_small configurations only after checking resolved switches and boundaries. They are candidates, not approved final fixtures.

Required future report: docs/port/successful_run.md. Record exact command, source/input manifest, environment, actual GPU identity, logs, objective/status, independent feasibility checks, reference comparison availability, outputs, timings, RAM/VRAM, supported restrictions and reproduction steps. It must describe an actual real-input Linopy/cuOpt run. Keep numerical parity and execution success distinct.

Run artifacts: manifest.json, config/, logs/, metrics/, model/, outputs/, comparison/, completion.json. Preserve semantic row/column identities and unit/schema metadata; status distinguishes solve and validation outcomes. Keep references immutable; keep failed-run evidence.

## Repository map and handoff

Existing: reeds/core/setup (GAMS data/model/objective), reeds/core/solve (temporal/financial/year-state), reeds/core/terminus (reporting), reeds/resource_adequacy (feedback and GDX consumers), cases*.csv (switches/overlays), tests (smoke coverage). Proposed: reeds_optimization (contracts/plugins/data/state/reporting), tools/reeds_port (operations), tests/optimization (correctness), docs/port (evidence). Paths are not shipped until milestones mark them complete.

## Troubleshooting and limits

- No cuOpt/driver or insufficient VRAM: retain CPU checks, record unavailable GPU gate, measure before scaling; do not claim a GPU run.
- GAMS checkout failure/unknown lease: halt licensed scheduling, retain logs and contact the designated operator under the established policy.
- Same result after source edit: launcher runs frozen source copies; verify executed-source checksums.
- Objective matches but outputs differ: inspect alternate optima, feasibility, scaling, coefficients and duals before concluding parity.
- GDX import required in candidate: no-GAMS acceptance remains incomplete; inventory producer/consumer exchange rather than silently retaining runtime dependency.
- AWS capacity/cost: select hardware after measurement and explicit bounded approval; do not execute legacy reeds/hpc/aws_setup.sh as a provisioning recipe.

No unrelated issues were changed. Prerequisites are scoped to the operation: dependencies before installation, hardware before GPU execution, safe lease policy before licensed jobs, and cloud spending/capacity only when M7 is ready. AWS setup cannot block local M0-M6 work.

## Technical gate review

Agents evaluate the objective gate register in plans.md. Each acceptance.json records exact checks, expected/actual values, command exit codes, source/input/tolerance/artifact hashes and an independent QA verdict. Missing evidence is BLOCKED, failed assertions are FAIL; only all required checks passing yields PASS. Human operation authorization is a separate record. M6 documents actual execution and reproduction; broader parity remains explicitly pending if reference evidence is unavailable. The cuOpt runtime and scoped synthetic generation checks have passed. Full real-input and broader parity gates remain open.

## Concurrency operation

Use the scoped task graph and four-slot rolling schedule in plans.md. Keep one coordinator plus at most three child agents; exact file ownership and reviewer eligibility are recorded per slice. Run acceptance from immutable source/input/environment snapshots, with per-run output directories. CPU/RAM/GPU reservations are separate from agent slots; timed benchmarks reserve compute exclusively, and licensed reference sessions remain globally serialized. AWS capacity checks activate only at M7. No scheduler/tooling described here is implemented yet.
