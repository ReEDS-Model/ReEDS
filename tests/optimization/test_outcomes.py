from dataclasses import replace
import unittest

from reeds_optimization.outcomes import Outcome, Termination, Validation


class OutcomeTest(unittest.TestCase):
    def test_optimal_solve_still_requires_validation(self):
        outcome = Outcome(Termination.OPTIMAL, "optimal", objective_usd=0.0)
        self.assertFalse(outcome.accepted)
        self.assertFalse(replace(outcome, validation=Validation.FAILED).accepted)
        self.assertTrue(replace(outcome, validation=Validation.ACCEPTED).accepted)

    def test_nonoptimal_solve_cannot_be_accepted(self):
        for status in set(Termination) - {Termination.OPTIMAL}:
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "nonoptimal"):
                Outcome(status, "native status", Validation.ACCEPTED)

    def test_optimal_solve_requires_finite_objective(self):
        for objective in (None, float("inf"), float("nan"), 10**400):
            with self.subTest(objective=objective), self.assertRaisesRegex(ValueError, "finite"):
                Outcome(Termination.OPTIMAL, "optimal", objective_usd=objective)
