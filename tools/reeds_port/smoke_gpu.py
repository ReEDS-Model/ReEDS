"""Verify Linopy's direct cuOpt path on one explicitly selected CUDA device."""

import importlib.metadata
import importlib.util
import json
from math import isclose
import os
import sys
from uuid import UUID

from cuda.bindings import runtime
import linopy


def _cuda_value(call):
    status, *values = call
    if int(status):
        raise RuntimeError(f"CUDA runtime failed: {status}")
    return values[0] if len(values) == 1 else values


def main():
    gpu_uuid = os.environ.get("CUDA_VISIBLE_DEVICES", "")
    if not gpu_uuid.startswith("GPU-") or len(gpu_uuid) != 40:
        raise RuntimeError("Select exactly one physical GPU UUID with CUDA_VISIBLE_DEVICES")
    if _cuda_value(runtime.cudaGetDeviceCount()) != 1:
        raise RuntimeError("Expected one visible CUDA device")
    properties = _cuda_value(runtime.cudaGetDeviceProperties(0))
    actual_uuid = UUID(bytes=bytes(properties.uuid.bytes))
    if actual_uuid != UUID(gpu_uuid.removeprefix("GPU-")):
        raise RuntimeError(f"CUDA device UUID differs from selected device: {actual_uuid}")
    cuda_version = _cuda_value(runtime.cudaRuntimeGetVersion())
    excluded = ("gams", "gdxpds", "highspy")
    if any(importlib.util.find_spec(name) is not None for name in excluded):
        raise RuntimeError("Unexpected GAMS or HiGHS module in the GPU environment")

    model = linopy.Model()
    x = model.add_variables(lower=0, name="x")
    y = model.add_variables(lower=0, name="y")
    model.add_constraints(2 * x + y >= 3, name="first")
    model.add_constraints(x + 2 * y >= 3, name="second")
    model.add_objective(x + y)
    status, termination = model.solve(
        solver_name="cuopt", io_api="direct", method=3, log_to_console=True
    )
    if (status, termination) != ("ok", "optimal"):
        raise RuntimeError(f"Unexpected cuOpt outcome: {status}, {termination}")

    actual_x = float(x.solution.item())
    actual_y = float(y.solution.item())
    objective = float(model.objective.value)
    tolerance = 1e-4
    for label, actual, expected in (("x", actual_x, 1), ("y", actual_y, 1), ("objective", objective, 2)):
        if not isclose(actual, expected, abs_tol=tolerance, rel_tol=0):
            raise RuntimeError(f"{label}: expected {expected}, observed {actual}")
    row_violation = max(0, 3 - (2 * actual_x + actual_y), 3 - (actual_x + 2 * actual_y))
    if row_violation > tolerance:
        raise RuntimeError("Returned primals violate a smoke-test constraint")
    if any(name.split(".")[0] in excluded for name in sys.modules):
        raise RuntimeError("GPU smoke test loaded a GAMS or HiGHS module")

    print(json.dumps({
        "solver": "cuopt",
        "termination": termination,
        "gpu_uuid": f"GPU-{actual_uuid}",
        "gpu": properties.name.decode().rstrip("\0"),
        "cuda_runtime": cuda_version,
        "versions": {name: importlib.metadata.version(name) for name in ("linopy", "cuopt-cu12")},
        "actual": {"x": actual_x, "y": actual_y, "objective": objective},
        "independent_objective": actual_x + actual_y,
        "max_row_violation": row_violation,
        "absolute_tolerance": tolerance,
        "expected": {"x": 1, "y": 1, "objective": 2},
    }, indent=2))


if __name__ == "__main__":
    main()
