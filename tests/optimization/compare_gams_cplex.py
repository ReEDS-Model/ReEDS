"""Compare a saved GAMS/CPLEX fixture solve with the Linopy/cuOpt fixture run."""

import argparse
import csv
import json
from math import isclose, isfinite
from pathlib import Path

from generation_checks import GPU_THRESHOLDS, check_generation
from generation_fixture_data import F_GEN_01

from reeds_optimization.contracts import _unique_keys

_FIXTURE = F_GEN_01
_FIELDS = ("metric", "vintage", "period", "value")
# Frozen cross-solver limits for this uniquely solved synthetic fixture.
_MW_ATOL = 1e-5
_USD_ATOL = 1e-4
_TABLES = {
    "capacity": ("CAP", _FIXTURE.capacity_mw, 1, None),
    "investment": ("INV", _FIXTURE.investment_mw, 1, None),
    "load": ("LOAD", _FIXTURE.load_mw, None, 2),
    "generation": ("GEN", _FIXTURE.generation_mw, 2, 4),
}


def _read_reference(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        if tuple(next(reader, ())) != _FIELDS:
            raise ValueError("Unexpected GAMS reference CSV header")
        values = {}
        for line, row in enumerate(reader, start=2):
            if len(row) != len(_FIELDS):
                raise ValueError(f"Malformed GAMS reference row {line}")
            metric, vintage, period, raw_value = (field.strip() for field in row)
            key = (metric, vintage, period)
            value = float(raw_value)
            if key in values or not isfinite(value):
                raise ValueError(f"Duplicate or nonfinite GAMS reference value for {key}")
            values[key] = value

    if (values.pop(("modelstat", "", ""), None), values.pop(("solvestat", "", ""), None)) != (1, 1):
        raise ValueError("GAMS reference must report optimal and normal completion")
    scaled = values.pop(("objective_scaled", "", ""), None)
    if scaled is None:
        raise ValueError("GAMS reference is missing its scaled objective")

    primals = {}
    for name, (family, expected, vintage_index, period_index) in _TABLES.items():
        primals[name] = {}
        for key, _ in expected:
            vintage = "" if vintage_index is None else key[vintage_index]
            period = "" if period_index is None else key[period_index]
            identity = (family, vintage, period)
            if identity not in values:
                raise ValueError(f"GAMS reference is missing {identity}")
            primals[name][key] = values.pop(identity)
    if values:
        raise ValueError(f"Unexpected GAMS reference keys: {sorted(values)}")
    return scaled, primals


def _json_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate member in cuOpt summary")
    return obj


def _read_candidate(path: Path):
    report = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_json_object)
    if report["thresholds"] != GPU_THRESHOLDS.profile_id:
        raise ValueError("Unexpected cuOpt fixture profile")
    case = report["results"][_FIXTURE.fixture_id]
    if case["termination"] != "optimal" or case["native_status"] != "ok/optimal":
        raise ValueError("cuOpt candidate must report optimal termination")

    primals = {}
    if case["primal_mw"].keys() != _TABLES.keys():
        raise ValueError("Unexpected cuOpt primal families")
    for name, rows in case["primal_mw"].items():
        keys = tuple(tuple(key) for key, _ in rows)
        _, expected, _, _ = _TABLES[name]
        _unique_keys(f"cuOpt {name}", keys, len(expected[0][0]))
        primals[name] = {key: row[1] for key, row in zip(keys, rows, strict=True)}
    controls = _FIXTURE.prepared.objective
    scaled = case["native_scaled_objective"] + controls.scale * controls.offset_usd
    return scaled, case["observed_usd"], primals


def compare(reference: Path, candidate: Path) -> tuple[str, ...]:
    """Check each result against the fixture and compare both solutions directly."""
    gams_scaled, gams = _read_reference(reference)
    cuopt_scaled, cuopt_usd, cuopt = _read_candidate(candidate)
    gams_usd = gams_scaled / _FIXTURE.prepared.objective.scale
    errors = []
    for name, scaled, usd, primals in (
        ("GAMS/CPLEX", gams_scaled, gams_usd, gams),
        ("Linopy/cuOpt", cuopt_scaled, cuopt_usd, cuopt),
    ):
        failures = check_generation(
            _FIXTURE,
            load_mw=primals["load"],
            capacity_mw=primals["capacity"],
            investment_mw=primals["investment"],
            generation_mw=primals["generation"],
            scaled_objective=scaled,
            unscaled_objective_usd=usd,
            thresholds=GPU_THRESHOLDS,
        )
        errors.extend(f"{name}: {message}" for message in failures)
    if errors:
        return tuple(errors)

    for label, expected, actual in (
        ("Scaled objective", gams_scaled, cuopt_scaled),
        ("Unscaled USD objective", gams_usd, cuopt_usd),
    ):
        if not isclose(expected, actual, rel_tol=0, abs_tol=_USD_ATOL):
            errors.append(f"{label}: GAMS/CPLEX {expected}, Linopy/cuOpt {actual}")
    for family, reference_rows in gams.items():
        for key, expected in reference_rows.items():
            actual = cuopt[family][key]
            if not isclose(expected, actual, rel_tol=0, abs_tol=_MW_ATOL):
                errors.append(f"{family} {key}: GAMS/CPLEX {expected}, Linopy/cuOpt {actual}")
    return tuple(errors)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_csv", type=Path)
    parser.add_argument("candidate_summary", type=Path)
    args = parser.parse_args()
    try:
        failures = compare(args.reference_csv, args.candidate_summary)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Invalid equivalence evidence: {error}\n")
    if failures:
        parser.exit(1, "\n".join(failures) + "\n")
    print("F-GEN-01: saved optimal results match within the fixed objective and primal tolerances.")


if __name__ == "__main__":
    main()
