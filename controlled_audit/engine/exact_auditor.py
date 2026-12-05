"""Exact finite common-assignment audit, TASM controlled (new, exploratory evidence).

Standard-library implementation. This module does not import the independent
oracle or alter any frozen TASM input. It makes no algorithmic novelty claim.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import time
from fractions import Fraction
from pathlib import Path

SCHEMA_VERSION = "TASM-CA-1"


class InputError(ValueError):
    """The finite-domain input contract is not satisfied."""


class BudgetExceeded(RuntimeError):
    """A declared computational limit was reached; no partial exact claim."""


def _integer(value, name, minimum=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{name} must be an integer")
    if minimum is not None and value < minimum:
        raise InputError(f"{name} must be >= {minimum}")
    return value


def _rational(value, name):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise InputError(f"{name} must be an exact integer or rational string")
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise InputError(f"Invalid rational {name}") from exc


def _unique_strings(values, name, nonempty=True):
    if not isinstance(values, list) or (nonempty and not values):
        raise InputError(f"{name} must be a {'nonempty ' if nonempty else ''}list")
    if any(not isinstance(v, str) or not v for v in values):
        raise InputError(f"{name} entries must be nonempty strings")
    if len(set(values)) != len(values):
        raise InputError(f"Duplicate entries in {name}")
    return values


def _rule_key(rule):
    return (rule["kind"], rule.get("k"), rule.get("threshold"))


def _compile(spec, max_domain_size):
    if spec.get("schema_version") != SCHEMA_VERSION:
        raise InputError(f"schema_version must equal {SCHEMA_VERSION}")
    states = _unique_strings(spec.get("states"), "states")
    state_set = set(states)
    units = spec.get("units")
    if not isinstance(units, list) or not units:
        raise InputError("units must be a nonempty list")
    ids = _unique_strings([u.get("id") for u in units], "unit IDs")
    id_position = {u: i for i, u in enumerate(ids)}
    option_maps = []
    options = []
    denominators = []
    for unit in units:
        denominator = _integer(unit.get("denominator"), "denominator", 1)
        denominators.append(denominator)
        local = unit.get("options")
        if not isinstance(local, list) or not local:
            raise InputError(f"No finite options for {unit['id']}")
        _unique_strings([o.get("id") for o in local], "option IDs")
        for option in local:
            counts = option.get("counts")
            if not isinstance(counts, dict) or set(counts) != state_set:
                raise InputError("Every option must provide exactly the state register")
            for count in counts.values():
                _integer(count, "category count", 0)
            if sum(counts.values()) != denominator:
                raise InputError("An option does not conserve its fixed denominator")
        options.append(local)
        option_maps.append({o["id"]: o for o in local})
    priority = _unique_strings(spec.get("priority"), "priority")
    if set(priority) != set(ids):
        raise InputError("priority must be a permutation of all unit IDs")
    priority_index = {u: i for i, u in enumerate(priority)}
    priority_positions = [priority_index[u] for u in ids]
    definitions = spec.get("definitions")
    if not isinstance(definitions, dict) or not definitions:
        raise InputError("definitions must be a nonempty object")
    for definition, members in definitions.items():
        if not isinstance(definition, str) or not definition:
            raise InputError("Invalid definition name")
        _unique_strings(members, "definition membership", nonempty=False)
        if not set(members) <= state_set:
            raise InputError("Unknown state in definition")
    queries = spec.get("queries")
    if not isinstance(queries, list) or not queries:
        raise InputError("queries must be nonempty")
    _unique_strings([q.get("id") for q in queries], "query IDs")
    compiled_queries = []
    for query in queries:
        if query.get("candidate") not in definitions or query.get("reference") not in definitions:
            raise InputError("Query references an unknown definition")
        rule = query.get("rule")
        if not isinstance(rule, dict):
            raise InputError("Missing rule")
        kind = rule.get("kind")
        if kind in ("highest_k", "lowest_k"):
            k = _integer(rule.get("k"), "k", 0)
            if k > len(ids):
                raise InputError("k exceeds the number of units")
            normal_rule = {"kind": kind, "k": k}
        elif kind == "below":
            normal_rule = {"kind": kind, "threshold": str(_rational(rule.get("threshold"), "threshold"))}
        else:
            raise InputError("Unknown selection rule")
        cost_fp = _rational(query.get("cost_fp", "1"), "cost_fp")
        cost_fn = _rational(query.get("cost_fn", "1"), "cost_fn")
        if cost_fp <= 0 or cost_fn <= 0:
            raise InputError("Both costs must be strictly positive")
        compiled_queries.append({**query, "rule": normal_rule, "cost_fp": cost_fp, "cost_fn": cost_fn})
    constraints = spec.get("constraints", [])
    if not isinstance(constraints, list):
        raise InputError("constraints must be a list")
    compiled_constraints = []
    for constraint in constraints:
        relation = constraint.get("relation")
        if relation not in ("eq", "le", "ge"):
            raise InputError("Invalid constraint relation")
        rhs = _integer(constraint.get("rhs"), "constraint rhs")
        terms = constraint.get("terms")
        if not isinstance(terms, list):
            raise InputError("Constraint terms must be a list")
        compiled_terms = []
        for term in terms:
            if term.get("unit") not in id_position or term.get("state") not in state_set:
                raise InputError("Unknown unit/state in constraint")
            coefficient = _integer(term.get("coefficient"), "constraint coefficient")
            compiled_terms.append((id_position[term["unit"]], term["state"], coefficient))
        compiled_constraints.append((compiled_terms, relation, rhs))
    raw_product_size = math.prod(len(local) for local in options)
    allowed = spec.get("allowed_assignments")
    if allowed is not None:
        if not isinstance(allowed, list) or not allowed:
            raise InputError("allowed_assignments must be nonempty when provided")
        if len(allowed) > max_domain_size:
            raise BudgetExceeded("Explicit domain exceeds max_domain_size")
        explicit = []
        seen = set()
        for row in allowed:
            if not isinstance(row, dict) or set(row) != set(ids):
                raise InputError("Allowed assignment must provide exactly all unit IDs")
            key = tuple(row[u] for u in ids)
            if key in seen:
                raise InputError("Duplicate explicit assignment")
            seen.add(key)
            try:
                explicit.append(tuple(option_maps[i][key[i]] for i in range(len(ids))))
            except (KeyError, TypeError) as exc:
                raise InputError("Unknown option in explicit assignment") from exc
        iterator = iter(explicit)
        enumerated_input_size = len(explicit)
        domain_mode = "explicit_allowed_assignments_filtered_by_constraints"
    else:
        if raw_product_size > max_domain_size:
            raise BudgetExceeded("Cartesian input domain exceeds max_domain_size")
        iterator = itertools.product(*options)
        enumerated_input_size = raw_product_size
        domain_mode = "local_option_product_filtered_by_constraints"
    return {
        "states": states, "units": units, "ids": ids, "options": options,
        "denominators": denominators, "priority": priority_positions,
        "definitions": definitions, "queries": compiled_queries,
        "constraints": compiled_constraints, "iterator": iterator,
        "raw_product_size": raw_product_size,
        "enumerated_input_size": enumerated_input_size, "domain_mode": domain_mode,
    }


def _feasible(world, constraints):
    for terms, relation, rhs in constraints:
        lhs = sum(coefficient * world[i]["counts"][state] for i, state, coefficient in terms)
        if (relation == "eq" and lhs != rhs) or (relation == "le" and lhs > rhs) or (relation == "ge" and lhs < rhs):
            return False
    return True


def _select(scores, rule, priority):
    kind = rule["kind"]
    if kind == "below":
        threshold = Fraction(rule["threshold"])
        return sum(1 << i for i, score in enumerate(scores) if score < threshold)
    if kind == "highest_k":
        ordering = sorted(range(len(scores)), key=lambda i: (-scores[i], priority[i]))
    else:
        ordering = sorted(range(len(scores)), key=lambda i: (scores[i], priority[i]))
    return sum(1 << i for i in ordering[:rule["k"]])


def _ids(mask, ids):
    return sorted(unit for i, unit in enumerate(ids) if mask & (1 << i))


def _loss(candidate, reference, cost_fp, cost_fn):
    fp = candidate & ~reference
    fn = reference & ~candidate
    return cost_fp * fp.bit_count() + cost_fn * fn.bit_count(), fp, fn


def _interval_images(lower, upper, rule, priority, check_budget, max_sets):
    """Exact selected-set image of an independent closed score rectangle."""
    n = len(lower)
    kind = rule["kind"]
    images = {}
    if kind == "below":
        threshold = Fraction(rule["threshold"])
        mandatory = [i for i in range(n) if upper[i] < threshold]
        optional = [i for i in range(n) if lower[i] < threshold <= upper[i]]
        if 2 ** len(optional) > max_sets:
            raise BudgetExceeded("Threshold rectangle selected-set image exceeds max_interval_sets")
        mandatory_mask = sum(1 << i for i in mandatory)
        for bits in range(2 ** len(optional)):
            check_budget()
            selected = mandatory_mask | sum(1 << i for j, i in enumerate(optional) if bits & (1 << j))
            scores = tuple(lower[i] if selected & (1 << i) else upper[i] for i in range(n))
            if _select(scores, rule, priority) != selected:
                raise AssertionError("Threshold rectangle witness failed")
            images[selected] = scores
        return images
    k = rule["k"]

    def precedes(a, ap, b, bp):
        return ((a > b) if kind == "highest_k" else (a < b)) or (a == b and ap < bp)

    possible = []
    guaranteed = []
    for i in range(n):
        if kind == "highest_k":
            best_own, best_others = upper[i], lower
            worst_own, worst_others = lower[i], upper
        else:
            best_own, best_others = lower[i], upper
            worst_own, worst_others = upper[i], lower
        best_predecessors = sum(j != i and precedes(best_others[j], priority[j], best_own, priority[i]) for j in range(n))
        worst_predecessors = sum(j != i and precedes(worst_others[j], priority[j], worst_own, priority[i]) for j in range(n))
        if best_predecessors < k:
            possible.append(i)
        if worst_predecessors < k:
            guaranteed.append(i)
    guaranteed_set = set(guaranteed)
    optional = [i for i in possible if i not in guaranteed_set]
    remainder = k - len(guaranteed)
    if remainder < 0 or remainder > len(optional):
        raise AssertionError("Inconsistent exact interval pruning")
    candidate_count = math.comb(len(optional), remainder)
    if candidate_count > max_sets:
        raise BudgetExceeded("Rectangle top-k candidate sets exceed max_interval_sets")
    fixed_mask = sum(1 << i for i in guaranteed)
    for remainder_set in itertools.combinations(optional, remainder):
        check_budget()
        selected = fixed_mask | sum(1 << i for i in remainder_set)
        if kind == "highest_k":
            scores = tuple(upper[i] if selected & (1 << i) else lower[i] for i in range(n))
        else:
            scores = tuple(lower[i] if selected & (1 << i) else upper[i] for i in range(n))
        if _select(scores, rule, priority) == selected:
            images[selected] = scores
    if not images:
        raise AssertionError("A nonempty score rectangle must have a selected set")
    return images


def analyze_scenario(spec, *, max_domain_size=100_000, max_seconds=30,
                     max_interval_sets=100_000, max_ablation_pairs=1_000_000):
    """Return complete exact results or raise; never silently return a bound.

    Explicit allowed assignments bypass the raw Cartesian product limit. The
    explicit list itself remains limited and is still filtered by constraints.
    Runtime is descriptive, not a claim of superiority over another method.
    """
    started = time.perf_counter()

    def check_budget():
        if time.perf_counter() - started > max_seconds:
            raise BudgetExceeded("Scenario runtime exceeded max_seconds")

    compiled = _compile(spec, max_domain_size)
    ids = compiled["ids"]
    n = len(ids)
    full_mask = (1 << n) - 1
    queries = compiled["queries"]
    definitions = compiled["definitions"]
    # These are cached exact scores, not rounded floating-point comparisons.
    score_cache = {
        name: [{option["id"]: Fraction(sum(option["counts"][s] for s in members), compiled["denominators"][i])
                for option in local} for i, local in enumerate(compiled["options"])]
        for name, members in definitions.items()
    }
    images = {name: set() for name in definitions}
    bounds = {name: [None, None] for name in definitions}
    accumulators = {}
    for query in queries:
        accumulators[query["id"]] = {
            "loss_counts": {}, "loss_witnesses": {},
            "possible": {label: 0 for label in ("candidate", "reference", "fp", "fn")},
            "guaranteed": {label: full_mask for label in ("candidate", "reference", "fp", "fn")},
            "candidate_images": {}, "reference_images": {}, "pair_images": set(),
            "possible_fp_witness_assignments": {}, "possible_fn_witness_assignments": {},
        }
    digest = hashlib.sha256()
    feasible_count = 0
    rejected_count = 0
    for world in compiled["iterator"]:
        check_budget()
        if not _feasible(world, compiled["constraints"]):
            rejected_count += 1
            continue
        feasible_count += 1
        assignment = [option["id"] for option in world]
        scores_by_definition = {
            name: tuple(score_cache[name][i][option["id"]] for i, option in enumerate(world))
            for name in definitions
        }
        for name, scores in scores_by_definition.items():
            images[name].add(scores)
            if bounds[name][0] is None:
                bounds[name] = [list(scores), list(scores)]
            else:
                for i, score in enumerate(scores):
                    bounds[name][0][i] = min(bounds[name][0][i], score)
                    bounds[name][1][i] = max(bounds[name][1][i], score)
        selections = {}
        row = {"assignment": assignment, "queries": {}}
        for query in queries:
            query_id = query["id"]
            acc = accumulators[query_id]
            rule_key = _rule_key(query["rule"])
            for name in (query["candidate"], query["reference"]):
                key = (name, rule_key)
                if key not in selections:
                    selections[key] = _select(scores_by_definition[name], query["rule"], compiled["priority"])
            candidate = selections[(query["candidate"], rule_key)]
            reference = selections[(query["reference"], rule_key)]
            loss, fp, fn = _loss(candidate, reference, query["cost_fp"], query["cost_fn"])
            loss_key = str(loss)
            candidate_ids = _ids(candidate, ids)
            reference_ids = _ids(reference, ids)
            row["queries"][query_id] = {"candidate": candidate_ids, "reference": reference_ids, "loss": loss_key}
            acc["loss_counts"][loss] = acc["loss_counts"].get(loss, 0) + 1
            if loss_key not in acc["loss_witnesses"]:
                acc["loss_witnesses"][loss_key] = {
                    "assignment": assignment,
                    "counts": {unit: dict(world[i]["counts"]) for i, unit in enumerate(ids)},
                    "candidate": candidate_ids, "reference": reference_ids,
                    "fp": _ids(fp, ids), "fn": _ids(fn, ids), "loss": loss_key,
                    "rates_candidate": {unit: str(scores_by_definition[query["candidate"]][i]) for i, unit in enumerate(ids)},
                    "rates_reference": {unit: str(scores_by_definition[query["reference"]][i]) for i, unit in enumerate(ids)},
                }
            for label, mask in (("candidate", candidate), ("reference", reference), ("fp", fp), ("fn", fn)):
                acc["possible"][label] |= mask
                acc["guaranteed"][label] &= mask
            for label, mask in (("fp", fp), ("fn", fn)):
                witness_map = acc[f"possible_{label}_witness_assignments"]
                for unit in _ids(mask, ids):
                    if unit not in witness_map:
                        witness_map[unit] = assignment
            if candidate not in acc["candidate_images"]:
                acc["candidate_images"][candidate] = {"assignment": assignment, "rates": scores_by_definition[query["candidate"]]}
            if reference not in acc["reference_images"]:
                acc["reference_images"][reference] = {"assignment": assignment, "rates": scores_by_definition[query["reference"]]}
            acc["pair_images"].add((candidate, reference))
        digest.update((json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8"))
    enumeration_seconds = time.perf_counter() - started
    if not feasible_count:
        raise InputError("The stated finite joint domain has no feasible assignment")
    rectangle_cache = {}
    results = {}

    def ablation(first, second, query, mode):
        pair_count = len(first) * len(second)
        if pair_count > max_ablation_pairs:
            raise BudgetExceeded("Ablation selected-set pair count exceeds max_ablation_pairs")
        loss_witnesses = {}
        for candidate, source_c in first.items():
            for reference, source_r in second.items():
                check_budget()
                loss, fp, fn = _loss(candidate, reference, query["cost_fp"], query["cost_fn"])
                key = str(loss)
                if key not in loss_witnesses:
                    witness = {"candidate": _ids(candidate, ids), "reference": _ids(reference, ids),
                               "fp": _ids(fp, ids), "fn": _ids(fn, ids), "loss": key,
                               "joint_categorical_feasibility_claimed": False}
                    if mode == "pairing":
                        witness["candidate_source_assignment"] = source_c["assignment"]
                        witness["reference_source_assignment"] = source_r["assignment"]
                        c_rates, r_rates = source_c["rates"], source_r["rates"]
                    else:
                        c_rates, r_rates = source_c, source_r
                    witness["rates_candidate"] = {unit: str(c_rates[i]) for i, unit in enumerate(ids)}
                    witness["rates_reference"] = {unit: str(r_rates[i]) for i, unit in enumerate(ids)}
                    loss_witnesses[key] = witness
        losses = sorted(Fraction(value) for value in loss_witnesses)
        return {
            "losses": [str(value) for value in losses],
            "normalised_losses": [str(value / n) for value in losses],
            "loss_witnesses": {str(value): loss_witnesses[str(value)] for value in losses},
            "candidate_selected_set_count": len(first),
            "reference_selected_set_count": len(second),
            "selected_set_pair_count": pair_count,
        }

    for query in queries:
        check_budget()
        query_id = query["id"]
        acc = accumulators[query_id]
        common_losses = sorted(acc["loss_counts"])
        common_set = set(common_losses)
        marginal = ablation(acc["candidate_images"], acc["reference_images"], query, "pairing")
        for name in (query["candidate"], query["reference"]):
            cache_key = (name, _rule_key(query["rule"]))
            if cache_key not in rectangle_cache:
                rectangle_cache[cache_key] = _interval_images(bounds[name][0], bounds[name][1], query["rule"], compiled["priority"], check_budget, max_interval_sets)
        c_rectangle = rectangle_cache[(query["candidate"], _rule_key(query["rule"]))]
        r_rectangle = rectangle_cache[(query["reference"], _rule_key(query["rule"]))]
        rectangle = ablation(c_rectangle, r_rectangle, query, "rectangle")
        marginal_set = {Fraction(x) for x in marginal["losses"]}
        rectangle_set = {Fraction(x) for x in rectangle["losses"]}
        if not common_set <= marginal_set <= rectangle_set:
            raise AssertionError("Required common <= vector product <= rectangle inclusions failed")
        marginal["extra_losses_relative_to_common"] = [str(x) for x in sorted(marginal_set - common_set)]
        marginal["complete_candidate_vector_count"] = len(images[query["candidate"]])
        marginal["complete_reference_vector_count"] = len(images[query["reference"]])
        marginal["semantics"] = "Cartesian product of complete feasible rate-vector images; evaluated exactly through their deterministic selected-set images"
        rectangle["extra_losses_relative_to_common"] = [str(x) for x in sorted(rectangle_set - common_set)]
        rectangle["extra_losses_relative_to_vector_product"] = [str(x) for x in sorted(rectangle_set - marginal_set)]
        rectangle["semantics"] = "Independent closed coordinate rectangles for candidate and reference; categorical and common-world constraints are removed"
        results[query_id] = {
            "candidate_definition": query["candidate"], "reference_definition": query["reference"],
            "rule": query["rule"], "cost_fp": str(query["cost_fp"]), "cost_fn": str(query["cost_fn"]),
            "losses": [str(x) for x in common_losses],
            "normalised_losses": [str(x / n) for x in common_losses],
            "minimum": str(common_losses[0]), "maximum": str(common_losses[-1]),
            "interval_hull": {"lower": str(common_losses[0]), "upper": str(common_losses[-1]),
                              "intermediate_values_are_not_asserted_attainable": True},
            "loss_assignment_counts": {str(x): acc["loss_counts"][x] for x in common_losses},
            "assignment_count_interpretation": "Finite enumerated assignments, not empirical probabilities",
            "loss_witnesses": {str(x): acc["loss_witnesses"][str(x)] for x in common_losses},
            "possible": {key: _ids(mask, ids) for key, mask in acc["possible"].items()},
            "guaranteed": {key: _ids(mask, ids) for key, mask in acc["guaranteed"].items()},
            "member_quantifiers": {"possible": "For each listed unit there exists a feasible common assignment",
                                   "guaranteed": "The unit is present in every feasible common assignment",
                                   "possible_members_are_not_asserted_simultaneous": True},
            "possible_fp_witness_assignments": acc["possible_fp_witness_assignments"],
            "possible_fn_witness_assignments": acc["possible_fn_witness_assignments"],
            "common_selected_pair_count": len(acc["pair_images"]),
            "candidate_selected_set_sources": [
                {"selected": _ids(mask, ids), "assignment": source["assignment"],
                 "rates": {unit: str(source["rates"][i]) for i, unit in enumerate(ids)}}
                for mask, source in sorted(acc["candidate_images"].items())],
            "reference_selected_set_sources": [
                {"selected": _ids(mask, ids), "assignment": source["assignment"],
                 "rates": {unit: str(source["rates"][i]) for i, unit in enumerate(ids)}}
                for mask, source in sorted(acc["reference_images"].items())],
            "vector_product_ablation": marginal, "coordinate_rectangle_ablation": rectangle,
        }
    total_seconds = time.perf_counter() - started
    return {
        "schema_version": SCHEMA_VERSION,
        "scenario_id": spec.get("scenario_id", spec.get("id", "unnamed")),
        "status": "EXACT_FINITE_DOMAIN_COMPLETE",
        "domain": {"mode": compiled["domain_mode"], "raw_local_product_size": compiled["raw_product_size"],
                   "enumerated_input_assignments": compiled["enumerated_input_size"],
                   "feasible_assignments": feasible_count, "rejected_by_constraints": rejected_count,
                   "unit_count": n, "state_count": len(compiled["states"])},
        "world_digest_sha256": digest.hexdigest(),
        "world_digest_encoding": "Input assignment order; compact sort_keys=True ASCII JSON row plus LF; row keys assignment and queries; each query candidate,reference,loss",
        "definition_vector_counts": {name: len(images[name]) for name in definitions},
        "rate_bounds": {name: {"lower": {unit: str(bounds[name][0][i]) for i, unit in enumerate(ids)},
                               "upper": {unit: str(bounds[name][1][i]) for i, unit in enumerate(ids)}} for name in definitions},
        "queries": results,
        "limits": {"max_domain_size": max_domain_size, "max_seconds": max_seconds,
                   "max_interval_sets": max_interval_sets, "max_ablation_pairs": max_ablation_pairs},
        "timings_seconds": {"enumeration": enumeration_seconds, "ablations_and_finalisation": total_seconds-enumeration_seconds, "total": total_seconds},
        "method_claim": "Exact finite enumeration and elementary image/rectangle calculations; no algorithmic novelty or efficiency superiority claim",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    spec = json.loads(args.input.read_text(encoding="utf-8"))
    result = analyze_scenario(spec)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"scenario_id": result["scenario_id"], "status": result["status"], "feasible_assignments": result["domain"]["feasible_assignments"], "output": str(args.output.resolve())}))


if __name__ == "__main__":
    main()
