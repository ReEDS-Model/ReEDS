"""Verify the prepared ReEDS generation increment on cuOpt."""

from hashlib import sha256
import json
import os
import sys
from pathlib import Path

from generation_checks import GPU_THRESHOLDS, check_generation
from generation_fixture_data import F_GEN_01, F_GEN_01_P1, F_GEN_01_P2, F_GEN_02, F_GEN_03

from reeds_optimization.generation import run_generation
from reeds_optimization.outcomes import Termination
from reeds_optimization.selection import Selection


def main(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=False)
    selection = Selection("linopy", "cuopt")
    gpu_uuid = os.environ["CUDA_VISIBLE_DEVICES"].removeprefix("GPU-")
    results = {}

    def log_evidence(fixture_id):
        log_path = output / f"{fixture_id}.log"
        contents = log_path.read_bytes()
        if f"CUDA device UUID: {gpu_uuid}".encode() not in contents:
            raise RuntimeError(f"{fixture_id}: native log has no matching CUDA device UUID")
        return sha256(contents).hexdigest()
    for fixture in (F_GEN_01, F_GEN_01_P1, F_GEN_01_P2, F_GEN_02):
        result = run_generation(
            fixture.prepared, selection, model_options={}, solver_options={"method": 3},
            log_path=output / f"{fixture.fixture_id}.log",
        )
        outcome = result.outcome
        if outcome.termination is not Termination.OPTIMAL:
            raise RuntimeError(f"{fixture.fixture_id}: {outcome.native_status}")
        objective = fixture.prepared.objective
        scaled_total = result.native_scaled_objective + objective.offset_usd * objective.scale
        failures = check_generation(
            fixture,
            load_mw=dict(result.load_mw),
            capacity_mw=dict(result.capacity_mw),
            investment_mw=dict(result.investment_mw),
            generation_mw=dict(result.generation_mw),
            scaled_objective=scaled_total,
            unscaled_objective_usd=outcome.objective_usd,
            thresholds=GPU_THRESHOLDS,
        )
        if failures:
            raise RuntimeError(f"{fixture.fixture_id}: " + "\n".join(failures))
        results[fixture.fixture_id] = {
            "termination": outcome.termination.value,
            "expected_usd": fixture.unscaled_objective_usd,
            "observed_usd": outcome.objective_usd,
            "native_scaled_objective": result.native_scaled_objective,
            "native_status": outcome.native_status,
            "log_sha256": log_evidence(fixture.fixture_id),
            "primal_mw": {
                "load": result.load_mw,
                "capacity": result.capacity_mw,
                "investment": result.investment_mw,
                "generation": result.generation_mw,
            },
        }

    infeasible = run_generation(
        F_GEN_03, selection, model_options={}, solver_options={"method": 3},
        log_path=output / "F-GEN-03.log",
    )
    if infeasible.outcome.termination is not Termination.INFEASIBLE:
        raise RuntimeError(f"F-GEN-03: {infeasible.outcome.native_status}")
    if infeasible.outcome.objective_usd is not None or any((
        infeasible.load_mw, infeasible.capacity_mw, infeasible.investment_mw, infeasible.generation_mw,
    )):
        raise RuntimeError("F-GEN-03 unexpectedly returned an objective or primals")
    results["F-GEN-03"] = {
        "termination": infeasible.outcome.termination.value,
        "native_status": infeasible.outcome.native_status,
        "log_sha256": log_evidence("F-GEN-03"),
    }
    summary = json.dumps({"thresholds": GPU_THRESHOLDS.profile_id, "results": results}, indent=2)
    (output / "summary.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
