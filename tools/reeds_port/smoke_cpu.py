"""Verify the isolated Linopy and HiGHS CPU runtime with a hand-solvable LP."""

import importlib.metadata
import importlib.util
import json
from math import isclose
import sys

import linopy


def main():
    excluded = ("gams", "gdxpds", "cuopt")
    if any(importlib.util.find_spec(name) is not None for name in excluded):
        raise RuntimeError("Unexpected GAMS or cuOpt module in the CPU environment")

    model = linopy.Model()
    existing = model.add_variables(lower=0, upper=4, name="existing_mw")
    new = model.add_variables(lower=0, name="new_mw")
    model.add_constraints(existing + new == 7, name="balance")
    model.add_objective(5 * existing + 11 * new)
    status, termination = model.solve(solver_name="highs", threads=1, log_to_console=False)

    if (status, termination) != ("ok", "optimal"):
        raise RuntimeError(f"Unexpected solver outcome: {status}, {termination}")

    observed = {
        "existing_mw": float(existing.solution.item()),
        "new_mw": float(new.solution.item()),
        "objective_usd": float(model.objective.value),
    }
    expected = {"existing_mw": 4.0, "new_mw": 3.0, "objective_usd": 53.0}
    for key, value in expected.items():
        if not isclose(observed[key], value, abs_tol=1e-8, rel_tol=0):
            raise RuntimeError(f"{key}: expected {value}, observed {observed[key]}")
    if any(name.split(".")[0] in excluded for name in sys.modules):
        raise RuntimeError("CPU smoke test loaded a GAMS or cuOpt module")

    print(json.dumps({
        "versions": {
            name: importlib.metadata.version(name) for name in ("linopy", "highspy")
        },
        "status": status,
        "termination": termination,
        "expected": expected,
        "observed": observed,
    }, indent=2))


if __name__ == "__main__":
    main()
