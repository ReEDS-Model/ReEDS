"""Exercise the independent checker with fabricated solver results."""

from dataclasses import replace
import unittest

from generation_checks import GPU_THRESHOLDS, check_generation
from generation_fixture_data import F_GEN_01, F_GEN_01_P1, F_GEN_01_P2, F_GEN_02


def _result(fixture):
    return {
        "load_mw": dict(fixture.load_mw),
        "capacity_mw": dict(fixture.capacity_mw),
        "investment_mw": dict(fixture.investment_mw),
        "generation_mw": dict(fixture.generation_mw),
        "scaled_objective": fixture.scaled_objective,
        "unscaled_objective_usd": fixture.unscaled_objective_usd,
    }


class GenerationChecksTest(unittest.TestCase):
    def assertFailure(self, fixture, result, message):
        failures = check_generation(fixture, **result)
        self.assertTrue(any(message in failure for failure in failures), failures)

    def test_accepts_hand_solved_results(self):
        for fixture in (F_GEN_01, F_GEN_01_P1, F_GEN_01_P2, F_GEN_02):
            with self.subTest(fixture=fixture.fixture_id):
                self.assertEqual(check_generation(fixture, **_result(fixture)), ())

    def test_accepts_small_float_error(self):
        result = _result(F_GEN_01)
        key = F_GEN_01.prepared.domains.generation[0]
        result["generation_mw"][key] += 1e-8
        result["scaled_objective"] += 1e-8
        self.assertEqual(check_generation(F_GEN_01, **result), ())

    def test_gpu_profile_accepts_small_noise_but_rejects_material_error(self):
        result = _result(F_GEN_01)
        key = F_GEN_01.prepared.domains.generation[0]
        result["generation_mw"][key] += 0.0001
        self.assertTrue(check_generation(F_GEN_01, **result))
        self.assertEqual(check_generation(F_GEN_01, thresholds=GPU_THRESHOLDS, **result), ())
        result["generation_mw"][key] += 0.25
        self.assertTrue(check_generation(F_GEN_01, thresholds=GPU_THRESHOLDS, **result))

    def test_rejects_missing_extra_and_nonfinite_data(self):
        result = _result(F_GEN_01)
        result["load_mw"].pop(F_GEN_01.prepared.domains.balance[0])
        result["investment_mw"][F_GEN_01.prepared.domains.existing_capacity[0]] = 0
        result["generation_mw"][F_GEN_01.prepared.domains.generation[0]] = float("nan")
        result["scaled_objective"] = float("inf")
        self.assertFailure(F_GEN_01, result, "missing key")
        self.assertFailure(F_GEN_01, result, "extra key")
        self.assertFailure(F_GEN_01, result, "expected finite numeric value")
        self.assertFailure(F_GEN_01, result, "Scaled objective oracle: nonfinite")

    def test_rejects_balance_violation_without_changing_load(self):
        result = _result(F_GEN_01)
        result["generation_mw"][F_GEN_01.prepared.domains.generation[0]] -= 0.25
        self.assertFailure(F_GEN_01, result, "Supply-demand balance")

    def test_rejects_moved_demand_even_when_supply_matches_load(self):
        result = _result(F_GEN_01)
        result["load_mw"][F_GEN_01.prepared.domains.balance[0]] -= 0.25
        result["generation_mw"][F_GEN_01.prepared.domains.generation[0]] -= 0.25
        self.assertFailure(F_GEN_01, result, "Fixed load")

    def test_missing_active_generation_is_rejected_at_zero_or_positive_demand(self):
        for period in ("p1", "p3"):
            with self.subTest(period=period):
                result = _result(F_GEN_01)
                removed = [key for key in result["generation_mw"] if key[-2] == period]
                for key in removed:
                    result["generation_mw"].pop(key)
                self.assertFailure(F_GEN_01, result, "GEN")
                self.assertFailure(F_GEN_01, result, "missing key")

    def test_period_without_eligible_generation_is_valid_only_at_zero_load(self):
        base = F_GEN_01.prepared
        for period in ("p1", "p3"):
            with self.subTest(period=period):
                generation = tuple(row for row in base.generation if row[0][-2] != period)
                domains = replace(base.domains, generation=tuple(key for key, _ in generation))
                fixture = replace(
                    F_GEN_01,
                    prepared=replace(base, domains=domains, generation=generation),
                    generation_mw=tuple(row for row in F_GEN_01.generation_mw if row[0][-2] != period),
                )
                failures = check_generation(fixture, **_result(fixture))
                if period == "p3":
                    self.assertEqual(failures, ())
                else:
                    self.assertTrue(
                        any("Supply-demand balance" in failure for failure in failures), failures
                    )

    def test_rejects_dispatch_above_zero_availability(self):
        result = _result(F_GEN_02)
        wind = F_GEN_02.prepared.domains.generation[2]
        gas = F_GEN_02.prepared.domains.generation[5]
        result["generation_mw"][wind] += 0.25
        result["generation_mw"][gas] -= 0.25
        self.assertFailure(F_GEN_02, result, "Generation availability")

    def test_rejects_investment_bound_and_linkage(self):
        result = _result(F_GEN_01)
        result["investment_mw"][F_GEN_01.prepared.domains.investment[0]] = 7
        self.assertFailure(F_GEN_01, result, "Investment upper bound")
        self.assertFailure(F_GEN_01, result, "Investment linkage")

    def test_rejects_missing_fixed_operating_cost_and_wrong_scale_order(self):
        result = _result(F_GEN_02)
        result["unscaled_objective_usd"] = 72
        self.assertFailure(F_GEN_02, result, "Recomputed unscaled objective")

        result = _result(F_GEN_01)
        result["scaled_objective"] = 143.5  # Adds the offset after applying the scale.
        self.assertFailure(F_GEN_01, result, "Recomputed scaled objective")

    def test_nonunit_pv_factors_and_capacity_conversion(self):
        base = F_GEN_01.prepared
        key, investment = base.investment[0]
        existing = base.domains.existing_capacity[0]
        fixture = replace(
            F_GEN_01,
            prepared=replace(
                base,
                objective=replace(base.objective, capital_pv=1.25, operating_pv=2),
                investment=((key, replace(investment, capacity_factor=1.5)),),
                fixed_usd_per_mw_year=((existing, 0), (key, 2)),
            ),
            investment_mw=((key, 2),),
            investment_usd=40,
            fixed_operating_usd=6,
            unscaled_objective_usd=477,  # 1.25 × 40 + 2 × (201 + 6) + 13.
            scaled_objective=238.5,
        )
        result = _result(fixture)
        self.assertEqual(check_generation(fixture, **result), ())
        result["investment_mw"][key] = 3
        self.assertFailure(fixture, result, "Investment linkage")
        result["investment_mw"][key] = 2
        result["unscaled_objective_usd"] = 260
        self.assertFailure(fixture, result, "Recomputed unscaled objective")
