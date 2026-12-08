"""Test artifact comparison using fabricated records without a solver or license."""

import csv
import json

import pytest

from compare_gams_cplex import compare
from generation_checks import GPU_THRESHOLDS
from generation_fixture_data import F_GEN_01


@pytest.fixture
def artifacts(tmp_path):
    reference = tmp_path / "reference.csv"
    candidate = tmp_path / "summary.json"
    reference_rows = [
        ("modelstat", "", "", 1),
        ("solvestat", "", "", 1),
        ("objective_scaled", "", "", 137),
        ("CAP", "initial", "", 4),
        ("CAP", "new", "", 3),
        ("INV", "new", "", 3),
        ("LOAD", "", "p1", 3),
        ("LOAD", "", "p2", 7),
        ("LOAD", "", "p3", 0),
        ("GEN", "initial", "p1", 2),
        ("GEN", "initial", "p2", 4),
        ("GEN", "initial", "p3", 0),
        ("GEN", "new", "p1", 1),
        ("GEN", "new", "p2", 3),
        ("GEN", "new", "p3", 0),
    ]
    with reference.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("metric", "vintage", "period", "value"))
        writer.writerows(reference_rows)

    summary = {
        "thresholds": GPU_THRESHOLDS.profile_id,
        "results": {
            "F-GEN-01": {
                "termination": "optimal",
                "native_status": "ok/optimal",
                "observed_usd": 274,
                "native_scaled_objective": 130.5,
                "primal_mw": {
                    "capacity": F_GEN_01.capacity_mw,
                    "investment": F_GEN_01.investment_mw,
                    "load": F_GEN_01.load_mw,
                    "generation": F_GEN_01.generation_mw,
                },
            }
        },
    }
    candidate.write_text(json.dumps(summary), encoding="utf-8")
    return reference, candidate


def test_matching_artifacts(artifacts):
    assert compare(*artifacts) == ()


def test_changed_dispatch_fails_cross_solver_check(artifacts):
    reference, candidate = artifacts
    summary = json.loads(candidate.read_text(encoding="utf-8"))
    case = summary["results"]["F-GEN-01"]
    case["primal_mw"]["generation"][0][1] = 2.0001
    candidate.write_text(json.dumps(summary), encoding="utf-8")
    assert any("generation" in failure and "GAMS/CPLEX" in failure for failure in compare(*artifacts))


def test_invalid_reference_status_fails(artifacts):
    reference, candidate = artifacts
    contents = reference.read_text(encoding="utf-8").replace("modelstat,,,1", "modelstat,,,4")
    reference.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match="normal completion"):
        compare(reference, candidate)


def test_duplicate_reference_key_fails(artifacts):
    reference, candidate = artifacts
    with reference.open("a", encoding="utf-8") as stream:
        stream.write("GEN,new,p2,3\n")
    with pytest.raises(ValueError, match="Duplicate"):
        compare(reference, candidate)


def test_float_year_fails_key_contract(artifacts):
    reference, candidate = artifacts
    summary = json.loads(candidate.read_text(encoding="utf-8"))
    summary["results"]["F-GEN-01"]["primal_mw"]["capacity"][0][0][-1] = 2030.0
    candidate.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed key"):
        compare(reference, candidate)


def test_duplicate_json_member_fails(artifacts):
    reference, candidate = artifacts
    contents = candidate.read_text(encoding="utf-8")
    candidate.write_text(contents.replace('"results":', '"results": {}, "results":'), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate member"):
        compare(reference, candidate)
