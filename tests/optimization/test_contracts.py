"""Exercise sparse prepared-domain validation without optimizer dependencies."""

from dataclasses import replace
import unittest

from reeds_optimization.contracts import PreparedDomains


class PreparedDomainsTest(unittest.TestCase):
    def setUp(self):
        self.balance = ("base", "r1", "h1", 2030)
        self.initial = ("gas", "init", "r1", 2030)
        self.new = ("gas", "new", "r1", 2030)
        self.domains = PreparedDomains(
            existing_capacity=(self.initial,),
            new_capacity=(self.new,),
            investment=(self.new,),
            generation=(("base", "gas", "init", "r1", "h1", 2030),),
            balance=(self.balance,),
        )

    def test_accepts_sparse_generation(self):
        self.domains.validate(2030, (self.balance,))

    def test_rejects_missing_and_duplicate_demand(self):
        for demand, reason in [
            ((), "match"),
            ((("base", "r1", "other", 2030),), "match"),
            ((self.balance, self.balance), "Duplicate"),
        ]:
            with self.subTest(demand=demand), self.assertRaisesRegex(ValueError, reason):
                self.domains.validate(2030, demand)

    def test_rejects_foreign_generation_keys(self):
        for vintage, period, reason in [
            ("unknown", "h1", "capacity"),
            ("init", "unknown", "balance"),
        ]:
            with self.subTest(vintage=vintage, period=period):
                domains = replace(
                    self.domains, generation=(("base", "gas", vintage, "r1", period, 2030),)
                )
                with self.assertRaisesRegex(ValueError, reason):
                    domains.validate(2030, (self.balance,))

    def test_rejects_investment_in_existing_capacity(self):
        domains = replace(self.domains, investment=(self.initial,))
        with self.assertRaisesRegex(ValueError, "new capacity"):
            domains.validate(2030, (self.balance,))

    def test_rejects_wrong_model_year(self):
        with self.assertRaisesRegex(ValueError, "modeled year"):
            self.domains.validate(2035, (self.balance,))

    def test_rejects_malformed_keys(self):
        for bad_key in [("gas", 2030), ("gas", "init", "r1", 2030.0)]:
            with self.subTest(key=bad_key):
                domains = replace(self.domains, existing_capacity=(bad_key,))
                with self.assertRaisesRegex(ValueError, "Malformed"):
                    domains.validate(2030, (self.balance,))

    def test_rejects_invalid_capacity_domains(self):
        for updates, reason in [
            ({"new_capacity": (self.initial,)}, "overlap"),
            ({"existing_capacity": (self.initial, self.initial)}, "Duplicate"),
            ({"investment": ()}, "new capacity"),
        ]:
            with self.subTest(updates=updates):
                domains = replace(self.domains, **updates)
                with self.assertRaisesRegex(ValueError, reason):
                    domains.validate(2030, (self.balance,))

    def test_rejects_multiple_regions_or_scenarios_and_empty_balance(self):
        for balance, reason in [
            ((), "one scenario"),
            ((self.balance, ("other", "r1", "h1", 2030)), "one scenario"),
            ((self.balance, ("base", "r2", "h1", 2030)), "one region"),
        ]:
            with self.subTest(balance=balance):
                domains = replace(self.domains, balance=balance)
                with self.assertRaisesRegex(ValueError, reason):
                    domains.validate(2030, balance)
