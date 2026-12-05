"""Synthetic correctness and adversarial checks, separate from OA experiments."""

import copy
import itertools
import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
from exact_auditor import InputError, BudgetExceeded, analyze_scenario, _interval_images


def unit(name, triples):
    return {"id": name, "denominator": 10,
            "options": [{"id": str(i), "counts": dict(zip(("a", "b", "c"), values))}
                        for i, values in enumerate(triples)]}


def control(disagree=False):
    return {
        "schema_version": "TASM-CA-1", "scenario_id": "synthetic_coupling",
        "states": ["a", "b", "c"],
        "units": [unit("u1", [(2, 8, 0), (6, 0, 4)] if disagree else [(2, 4, 4), (6, 4, 0)]),
                  unit("u2", [(3, 4, 3)])],
        "priority": ["u1", "u2"], "definitions": {"narrow": ["a"], "broad": ["a", "b"]},
        "constraints": [], "queries": [{"id": "q", "candidate": "broad", "reference": "narrow",
                                          "rule": {"kind": "highest_k", "k": 1}, "cost_fp": "1", "cost_fn": "1"}],
    }


class AuditorTests(unittest.TestCase):
    def test_existing_distinct_joint_couplings(self):
        a = analyze_scenario(control())
        b = analyze_scenario(control(True))
        self.assertEqual(a["queries"]["q"]["losses"], ["0"])
        self.assertEqual(b["queries"]["q"]["losses"], ["2"])
        self.assertEqual(a["definition_vector_counts"], b["definition_vector_counts"])
        for result in (a, b):
            self.assertEqual(result["queries"]["q"]["vector_product_ablation"]["losses"], ["0", "2"])
            self.assertEqual(result["queries"]["q"]["coordinate_rectangle_ablation"]["losses"], ["0", "2"])

    def test_value_holes_and_separate_coordinate_relaxation(self):
        spec = control()
        spec["units"] = [unit(u, [(8, 1, 1), (1, 1, 8)]) for u in ("A", "B", "C", "D")]
        spec["priority"] = ["A", "B", "C", "D"]
        spec["definitions"] = {"same": ["a"]}
        spec["queries"] = [{"id": "q", "candidate": "same", "reference": "same", "rule": {"kind": "highest_k", "k": 2}, "cost_fp": "1", "cost_fn": "1"}]
        spec["allowed_assignments"] = [{"A": "0", "B": "0", "C": "1", "D": "1"},
                                       {"A": "1", "B": "1", "C": "0", "D": "0"}]
        result = analyze_scenario(spec)["queries"]["q"]
        self.assertEqual(result["losses"], ["0"])
        self.assertEqual(result["vector_product_ablation"]["losses"], ["0", "4"])
        self.assertEqual(result["coordinate_rectangle_ablation"]["losses"], ["0", "2", "4"])
        self.assertEqual(result["coordinate_rectangle_ablation"]["extra_losses_relative_to_vector_product"], ["2"])
        self.assertEqual(result["coordinate_rectangle_ablation"]["candidate_selected_set_count"], 6)

    def test_fixed_common_ties_and_strict_threshold(self):
        spec = control()
        spec["units"] = [unit("u1", [(2, 4, 4)]), unit("u2", [(2, 4, 4)])]
        for priority in (["u1", "u2"], ["u2", "u1"]):
            spec["priority"] = priority
            result = analyze_scenario(spec)["queries"]["q"]
            self.assertEqual(result["losses"], ["0"])
            self.assertEqual(result["loss_witnesses"]["0"]["candidate"], [priority[0]])
        spec["queries"][0]["rule"] = {"kind": "below", "threshold": "1/5"}
        self.assertEqual(analyze_scenario(spec)["queries"]["q"]["loss_witnesses"]["0"]["reference"], [])

    def test_asymmetric_fractional_cost_and_normalisation(self):
        spec = control(True)
        spec["queries"][0].update(cost_fp="3/2", cost_fn="2/3")
        result = analyze_scenario(spec)["queries"]["q"]
        self.assertEqual(result["losses"], ["13/6"])
        self.assertEqual(result["normalised_losses"], ["13/12"])
        self.assertEqual(result["possible"]["fp"], ["u1", "u2"])
        self.assertEqual(result["guaranteed"]["fp"], [])

    def test_linear_constraints_filter_exact_worlds(self):
        spec = control(True)
        spec["constraints"] = [{"terms": [{"unit": "u1", "state": "a", "coefficient": 1}], "relation": "eq", "rhs": 2}]
        result = analyze_scenario(spec)
        self.assertEqual(result["domain"]["feasible_assignments"], 1)
        self.assertEqual(result["domain"]["rejected_by_constraints"], 1)
        self.assertEqual(result["queries"]["q"]["guaranteed"]["fp"], ["u1"])
        spec["constraints"][0]["rhs"] = 3
        with self.assertRaises(InputError):
            analyze_scenario(spec)

    def test_explicit_domain_bypasses_huge_cartesian_product(self):
        spec = control()
        names = [f"u{i:02}" for i in range(27)]
        spec["units"] = [unit(u, [(2, 4, 4), (3, 3, 4), (4, 2, 4)]) for u in names]
        spec["priority"] = names
        spec["allowed_assignments"] = [{u: "0" for u in names}]
        result = analyze_scenario(spec, max_domain_size=1)
        self.assertEqual(result["domain"]["raw_local_product_size"], 3**27)
        self.assertEqual(result["domain"]["feasible_assignments"], 1)
        del spec["allowed_assignments"]
        with self.assertRaises(BudgetExceeded):
            analyze_scenario(spec, max_domain_size=1)

    def test_contract_rejects_bad_inputs(self):
        bad = []
        spec = control(); spec["units"][0]["options"][0]["counts"]["a"] = -1; bad.append(spec)
        spec = control(); spec["units"][0]["denominator"] = 11; bad.append(spec)
        spec = control(); spec["priority"] = ["u1", "u1"]; bad.append(spec)
        spec = control(); spec["queries"][0]["cost_fp"] = 0.1; bad.append(spec)
        spec = control(); spec["queries"][0]["cost_fn"] = "0"; bad.append(spec)
        spec = control(); spec["definitions"]["narrow"] = ["unknown"]; bad.append(spec)
        spec = control(); spec["allowed_assignments"] = [{"u1": "not_an_option", "u2": "0"}]; bad.append(spec)
        spec = control(); spec["allowed_assignments"] = [{"u1": "0", "u2": "0"}]*2; bad.append(spec)
        spec = control(); spec["queries"][0]["rule"]["k"] = 3; bad.append(spec)
        for index, value in enumerate(bad):
            with self.subTest(case=index), self.assertRaises(InputError):
                analyze_scenario(value)
        with self.assertRaises(BudgetExceeded):
            analyze_scenario(control(), max_domain_size=1)
        with self.assertRaises(BudgetExceeded):
            analyze_scenario(control(), max_seconds=-1)
        with self.assertRaises(BudgetExceeded):
            analyze_scenario(control(), max_ablation_pairs=1)

    def test_interval_images_against_independent_grid_rank_counts(self):
        # 216 rectangles x 3 priorities x 9 rules = 5,832 finite comparisons.
        grid = [Fraction(0), Fraction(1, 2), Fraction(1)]
        intervals = [(a, b) for a in grid for b in grid if a <= b]
        priorities = [(0, 1, 2), (1, 2, 0), (2, 0, 1)]
        rules = [{"kind": kind, "k": k} for kind in ("highest_k", "lowest_k") for k in range(4)]
        rules.append({"kind": "below", "threshold": "1/2"})
        comparisons = 0
        for choices in itertools.product(intervals, repeat=3):
            lower = tuple(x[0] for x in choices)
            upper = tuple(x[1] for x in choices)
            worlds = list(itertools.product(*[[v for v in grid if a <= v <= b] for a, b in choices]))
            for priority in priorities:
                for rule in rules:
                    expected = set()
                    for scores in worlds:
                        if rule["kind"] == "below":
                            mask = sum(1 << i for i in range(3) if scores[i] < Fraction(1, 2))
                        else:
                            mask = 0
                            for i in range(3):
                                preceding = 0
                                for j in range(3):
                                    if j == i:
                                        continue
                                    better = scores[j] > scores[i] if rule["kind"] == "highest_k" else scores[j] < scores[i]
                                    if better or (scores[j] == scores[i] and priority[j] < priority[i]):
                                        preceding += 1
                                if preceding < rule["k"]:
                                    mask |= 1 << i
                        expected.add(mask)
                    actual = _interval_images(lower, upper, rule, priority, lambda: None, 100)
                    self.assertEqual(set(actual), expected)
                    comparisons += 1
        self.assertEqual(comparisons, 5832)


if __name__ == "__main__":
    unittest.main(verbosity=2)
