# ReEDS pluggable optimization port: mission

Build a faithful, reviewable alternative ReEDS execution path that runs without GAMS or CPLEX. Use Linopy as the first modeling backend and cuOpt as the first GPU solver; treat HiGHS as optional for CPU comparisons. Keep modeling backends and solver backends independently replaceable. Preserve the original GAMS path as a reference.

The GoAppGo team executes this project under the engineering manager/coordinator. Optimize elapsed time through independent workstreams with exclusive ownership, with numerical validation and independent agent technical review. Use at most four concurrent agents including the coordinator.

## Deliverables

- A small, real-input ReEDS scenario executable on the user's PC, plus analytical component fixtures and a two-region/two-year integration fixture.
- Backend-neutral input, domain, state, solution, and reporting contracts; a Linopy modeling adapter and independently selectable cuOpt solver adapter.
- A documented successful real-input ReEDS run using Linopy and cuOpt, including exact commands, source/input provenance, hardware/environment, solver logs, numerical checks, reference comparisons where available, timings, memory and limitations. A toy LP is insufficient.
- Reproducible local-to-AWS execution and larger Pacific, USA_defaults and decarbonization validation, subject to hardware, reference availability and paid-execution approval.
- Evidence of GAMS-free candidate execution: no required GAMS installation, license, runtime imports or subprocesses. Keep licensed reference tooling isolated.
- A switch support matrix and explicit early errors for unsupported configurations. Do not claim complete ReEDS parity until coverage supports it.

## Hard requirements

Preserve sparse domains, conditional equation/term/assignment semantics, rounding, units, objective offsets, bounds, temporal weighting, vintage eligibility, sequential state and reliability feedback. Validate intermediate data and matrices, not only final objective values. Keep reference artifacts immutable and reuse them to minimize licensed execution.

Treat the user's timed GAMS checkout history as an operational constraint. No parallel licensed processes, speculative checkout probes, automatic retries or assumption of immediate release at solve completion. Establish the actual license/session policy and an approved single-run reference protocol first.

Do not silently add dependencies, modify CI, change large input data, or refactor unrelated code. Do not edit AGENTS.md, model_documentation.md, or bibliography entries. Preserve release/deployment holds. The kickoff authorizes scoped implementation. The user separately authorized committing and pushing the current checkpoint to the feature branch. Further Git publication, PRs and releases require separate authorization.

Execute M0 and proceed through the scoped implementation gates in plans.md. Record evidence and separately authorized operations as they become available. Start now. Planning comes before coding. Do NOT start coding until plans.md exists and is coherent, and the objective gate register and applicable dependency/operation authorizations are recorded. The user delegates technical gate review to the agents; AWS readiness activates only at the AWS milestone and must not block local work.
