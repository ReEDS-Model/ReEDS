import unittest

from reeds_optimization.selection import ModelBackend, Selection, SolverBackend, validate_selection


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.models = {"model": ModelBackend("model", frozenset({"cpu"}), frozenset({"chunk"}))}
        self.solvers = {
            "cpu": SolverBackend("cpu", frozenset({"lp"}), frozenset({"threads"})),
            "gpu": SolverBackend("gpu", frozenset({"lp"})),
        }

    def validate(self, solver="cpu", **overrides):
        options = {"problem_type": "lp", "model_options": {"chunk": 10}, "solver_options": {"threads": 1}}
        options.update(overrides)
        validate_selection(Selection("model", solver), self.models, self.solvers, **options)

    def test_valid_selection_checks_options_in_their_own_namespace(self):
        self.validate()
        with self.assertRaisesRegex(ValueError, "modeling options: threads"):
            self.validate(model_options={"threads": 1})
        with self.assertRaisesRegex(ValueError, "solver options: chunk"):
            self.validate(solver_options={"chunk": 10})

    def test_rejects_incompatible_capabilities(self):
        with self.assertRaisesRegex(ValueError, "support solver gpu"):
            self.validate(solver="gpu")
        with self.assertRaisesRegex(ValueError, "support mip"):
            self.validate(problem_type="mip")
        with self.assertRaisesRegex(ValueError, "required duals"):
            self.validate(require_duals=True)
