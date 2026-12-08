from dataclasses import replace
import unittest

from reeds_optimization.contracts import PreparedDomains
from reeds_optimization.prepared import Demand, Generation, Investment, Objective, PreparedInput


class PreparedInputTest(unittest.TestCase):
    def setUp(self):
        self.balance = ("base", "r1", "h1", 2030)
        initial = ("gas", "initial", "r1", 2030)
        self.new = ("wind", "new", "r1", 2030)
        generation = ("base", *initial[:3], "h1", 2030)
        self.prepared = PreparedInput(
            year=2030,
            dollar_year=2004,
            domains=PreparedDomains(
                (initial,), (self.new,), (self.new,), (generation,), (self.balance,)
            ),
            demand=((self.balance, Demand(0, 4)),),
            generation=((generation, Generation("dispatchable", 0, -5)),),
            initial_mw=((initial, 4),),
            fixed_usd_per_mw_year=((initial, 0), (self.new, 0)),
            investment=((self.new, Investment(20, 1, 0)),),
            objective=Objective(scale=0.5, offset_usd=13),
        )

    def test_accepts_explicit_zero_values_and_signed_cost(self):
        self.prepared.validate()

    def test_rejects_missing_duplicate_and_foreign_coefficients(self):
        for values, reason in [
            ((), "active domain"),
            (self.prepared.investment * 2, "Duplicate"),
            (((("wind", "other", "r1", 2030), Investment(20, 1)),), "active domain"),
        ]:
            with self.subTest(values=values), self.assertRaisesRegex(ValueError, reason):
                replace(self.prepared, investment=values).validate()

    def test_rejects_invalid_numbers_and_unsupported_schema(self):
        for updates, reason in [
            ({"demand": ((self.balance, Demand(float("nan"), 4)),)}, "Demand MW"),
            ({"demand": ((self.balance, Demand(0, 0)),)}, "hours"),
            ({"investment": ((self.new, Investment(20, 1, -1)),)}, "upper MW"),
            ({"objective": Objective(scale=0)}, "scale"),
            ({"schema_version": 2}, "schema version"),
        ]:
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, reason):
                replace(self.prepared, **updates).validate()

    def test_rejects_mutable_or_one_shot_rows(self):
        for updates in (
            {"demand": list(self.prepared.demand)},
            {"investment": iter(((self.new, None),))},
        ):
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, "immutable"):
                replace(self.prepared, **updates).validate()

    def test_rejects_wrong_record_type_and_oversized_integer(self):
        with self.assertRaisesRegex(ValueError, "invalid record"):
            replace(self.prepared, demand=((self.balance, {}),)).validate()
        with self.assertRaisesRegex(ValueError, "finite"):
            replace(self.prepared, demand=((self.balance, Demand(10**400, 4)),)).validate()
