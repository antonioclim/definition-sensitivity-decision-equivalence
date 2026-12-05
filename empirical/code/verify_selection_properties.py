#!/usr/bin/env python3
"""Finite exact checks for nested categorical definitions and shared assignments.

This program uses rational arithmetic and the Python standard library. It checks
the top-k separation statement on a finite grid and verifies two finite models
with identical marginal score sets but different attainable action losses.
It is computational corroboration within the stated domains, not a proof over
all real-valued state masses or an exhaustive analysis of the literature.
"""

import argparse
import itertools
import json
from fractions import Fraction
from pathlib import Path


class CheckFailure(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailure(message)


def rates(world, included_states):
    return tuple(sum((row[s] for s in included_states), Fraction(0)) for row in world)


def selected(values, k, direction):
    # Priority is ascending unit index and is constant across definitions.
    key = (lambda i: (-values[i], i)) if direction == "highest" else (lambda i: (values[i], i))
    return frozenset(sorted(range(len(values)), key=key)[:k])


def boundary_is_tie_free(values, k, direction):
    ordered = sorted(values, reverse=direction == "highest")
    return ordered[k - 1] != ordered[k]


def encode_world(world):
    return [[str(value) for value in row] for row in world]


def finite_top_k_check():
    denominator = 3
    unit_counts = (2, 3, 4)
    simplex = tuple(
        (Fraction(a, denominator), Fraction(b, denominator), Fraction(denominator - a - b, denominator))
        for a in range(denominator + 1)
        for b in range(denominator - a + 1)
    )
    counts = {"worlds": 0, "rule_cases": 0, "tie_free_cases": 0,
              "boundary_tied_cases_excluded_from_P4": 0,
              "initial_boundary_tie_free_cases": 0,
              "sufficient_margin_certificates": 0}
    unnecessary_margin = None
    weak_inequality_failure = None
    for number_of_units in unit_counts:
        for world in itertools.product(simplex, repeat=number_of_units):
            counts["worlds"] += 1
            narrow = rates(world, (0,))
            broad = rates(world, (0, 1))
            added = tuple(row[1] for row in world)
            for k in range(1, number_of_units):
                for direction in ("highest", "lowest"):
                    counts["rule_cases"] += 1
                    old_set = selected(narrow, k, direction)
                    new_set = selected(broad, k, direction)
                    outside = frozenset(range(number_of_units)) - old_set
                    initial_free = boundary_is_tie_free(narrow, k, direction)
                    final_free = boundary_is_tie_free(broad, k, direction)
                    if direction == "highest":
                        exact_separation = min(broad[i] for i in old_set) > max(broad[i] for i in outside)
                        weak_separation = min(broad[i] for i in old_set) >= max(broad[i] for i in outside)
                    else:
                        exact_separation = max(broad[i] for i in old_set) < min(broad[i] for i in outside)
                        weak_separation = max(broad[i] for i in old_set) <= min(broad[i] for i in outside)
                    if initial_free and final_free:
                        counts["tie_free_cases"] += 1
                        require(exact_separation == (old_set == new_set), "P4 equivalence failed")
                    else:
                        counts["boundary_tied_cases_excluded_from_P4"] += 1
                    if initial_free:
                        counts["initial_boundary_tie_free_cases"] += 1
                        if direction == "highest":
                            margin = min(narrow[i] for i in old_set) - max(narrow[i] for i in outside)
                            adverse_addition = max(added[j] - added[i] for i in old_set for j in outside)
                        else:
                            margin = min(narrow[i] for i in outside) - max(narrow[i] for i in old_set)
                            adverse_addition = max(added[i] - added[j] for i in old_set for j in outside)
                        if adverse_addition < margin:
                            counts["sufficient_margin_certificates"] += 1
                            require(final_free and old_set == new_set, "Sufficient margin certificate failed")
                        elif final_free and old_set == new_set and unnecessary_margin is None:
                            unnecessary_margin = {
                                "world": encode_world(world), "k": k, "direction": direction,
                                "initial_margin": str(margin), "largest_adverse_added_mass": str(adverse_addition),
                                "unchanged_set": sorted(old_set)
                            }
                        if weak_separation and not final_free and weak_inequality_failure is None:
                            # List admissible tied selections by every order of tied identifiers.
                            alternatives = set()
                            for priority in itertools.permutations(range(number_of_units)):
                                priority_rank = {unit: pos for pos, unit in enumerate(priority)}
                                key = (lambda i: (-broad[i], priority_rank[i])) if direction == "highest" else (lambda i: (broad[i], priority_rank[i]))
                                alternatives.add(tuple(sorted(sorted(range(number_of_units), key=key)[:k])))
                            if any(frozenset(s) != old_set for s in alternatives):
                                weak_inequality_failure = {
                                    "world": encode_world(world), "k": k, "direction": direction,
                                    "initial_set": sorted(old_set), "final_admissible_sets": sorted(alternatives)
                                }
    require(counts["tie_free_cases"] > 0, "No tie-free cases checked")
    require(unnecessary_margin is not None, "Missing negative control for necessity")
    require(weak_inequality_failure is not None, "Missing negative control for tie handling")
    return {
        "status": "PASS_FINITE_DOMAIN", "state_count": 3,
        "unit_counts": list(unit_counts), "state_mass_denominator": denominator,
        "simplex_rows": len(simplex), "definitions": [[0], [0, 1]],
        "k_values": "1 through G-1", "directions": ["highest", "lowest"],
        "counts": counts,
        "negative_controls": {
            "sufficient_margin_is_not_necessary": unnecessary_margin,
            "weak_separation_does_not_guarantee_tie_independent_invariance": weak_inequality_failure
        }
    }


def coupled_models_check():
    f = Fraction
    fixed_second_unit = (f(3, 10), f(2, 5), f(3, 10))
    models = {
        "agreement": (((f(1, 5), f(2, 5), f(2, 5)), fixed_second_unit),
                      ((f(3, 5), f(2, 5), f(0)), fixed_second_unit)),
        "disagreement": (((f(1, 5), f(4, 5), f(0)), fixed_second_unit),
                         ((f(3, 5), f(0), f(2, 5)), fixed_second_unit))
    }
    marginals = {}
    results = {}
    for name, worlds in models.items():
        projections = [set(), set()]
        losses = set()
        cases = []
        for world in worlds:
            require(all(min(row) >= 0 and sum(row) == 1 for row in world), "Invalid simplex row")
            narrow, broad = rates(world, (0,)), rates(world, (0, 1))
            require(all(x <= y for x, y in zip(narrow, broad)), "Nesting violated")
            require(narrow[0] != narrow[1] and broad[0] != broad[1], "Unexpected boundary tie")
            projections[0].add(narrow)
            projections[1].add(broad)
            objective_set = selected(narrow, 1, "highest")
            candidate_set = selected(broad, 1, "highest")
            loss = len(objective_set ^ candidate_set)
            losses.add(loss)
            cases.append({"state_masses": encode_world(world),
                          "narrow_rates": list(map(str, narrow)), "broad_rates": list(map(str, broad)),
                          "objective_set": sorted(objective_set), "candidate_set": sorted(candidate_set),
                          "unit_cost_count_loss": loss})
        marginals[name] = projections
        results[name] = {"cases": cases, "attainable_count_losses": sorted(losses),
                         "attainable_normalised_losses": [str(Fraction(x, 2)) for x in sorted(losses)]}
    require(marginals["agreement"] == marginals["disagreement"], "Marginal rate sets differ")
    require(results["agreement"]["attainable_count_losses"] == [0], "Agreement loss set differs")
    require(results["disagreement"]["attainable_count_losses"] == [2], "Disagreement loss set differs")
    return {"status": "PASS_EXACT_FINITE_CONSTRUCTIONS", "identical_marginal_rate_sets": True,
            "nested_definitions": True, "boundary_ties": False,
            "objective": "narrow definition", "rule": "highest one, fixed ascending index priority",
            "models": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional JSON result path; stdout is always produced.")
    args = parser.parse_args()
    result = {
        "status": "PASS",
        "arithmetic": "fractions.Fraction, exact rational values",
        "top_k": finite_top_k_check(),
        "common_assignment": coupled_models_check(),
        "limits": ["The grid is finite; universal statements rely on their analytical proofs.",
                   "This check does not establish historical novelty or empirical prevalence.",
                   "No Monte Carlo experiment is run or altered."]
    }
    encoded = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output is not None:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


if __name__ == "__main__":
    main()
