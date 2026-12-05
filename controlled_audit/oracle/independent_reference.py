"""Independent exact reference for TASM-CA-1 finite assignment domains.

This module uses no production-auditor imports. Ranking compares integer
cross-products; rational arithmetic is used for reported rates and costs.
It certifies only the finite domain supplied in the input, not a continuum.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import time
from fractions import Fraction
from functools import cmp_to_key
from pathlib import Path


SCHEMA_VERSION = "TASM-CA-1"


def _integer(value, description):
    if type(value) is not int:
        raise ValueError(f"{description} must be an integer")
    return value


def _rational(value, description):
    if not isinstance(value, str):
        raise ValueError(f"{description} must be an exact rational string")
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError(f"invalid {description}") from error


def _unique(values, description):
    if len(set(values)) != len(values):
        raise ValueError(f"duplicate {description}")


def validate_spec(spec):
    """Reject malformed domains before any scientific result is returned."""
    if spec.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported schema_version")
    states = spec.get("states", [])
    if not states or any(not isinstance(s, str) or not s for s in states):
        raise ValueError("states must be nonempty strings")
    _unique(states, "states")
    units = spec.get("units", [])
    if not units:
        raise ValueError("units must be nonempty")
    identifiers = [unit["id"] for unit in units]
    if any(not isinstance(u, str) or not u for u in identifiers):
        raise ValueError("unit identifiers must be nonempty strings")
    _unique(identifiers, "unit identifiers")
    lookups = {}
    for unit in units:
        n = _integer(unit["denominator"], "denominator")
        if n <= 0:
            raise ValueError("denominator must be positive")
        options = unit["options"]
        if not options:
            raise ValueError("each unit needs a local option")
        _unique([option["id"] for option in options], "option identifiers")
        for option in options:
            if not isinstance(option["id"], str) or not option["id"]:
                raise ValueError("option identifiers must be nonempty strings")
            counts = option["counts"]
            if set(counts) != set(states):
                raise ValueError("option category keys differ from states")
            for count in counts.values():
                if _integer(count, "category count") < 0:
                    raise ValueError("negative category count")
            if sum(counts.values()) != n:
                raise ValueError("option violates mass conservation")
        lookups[unit["id"]] = {option["id"]: option for option in options}
    if sorted(spec["priority"]) != sorted(identifiers):
        raise ValueError("priority must be a strict permutation of the units")
    definitions = spec["definitions"]
    if not definitions:
        raise ValueError("at least one definition is required")
    for name, members in definitions.items():
        if not isinstance(name, str) or not name:
            raise ValueError("invalid definition identifier")
        _unique(members, "definition category")
        if not set(members) <= set(states):
            raise ValueError("unknown definition category")
    for constraint in spec.get("constraints", []):
        if constraint["relation"] not in ("eq", "le", "ge"):
            raise ValueError("unknown constraint relation")
        _integer(constraint["rhs"], "constraint rhs")
        for term in constraint["terms"]:
            if term["unit"] not in identifiers or term["state"] not in states:
                raise ValueError("unknown constraint unit or state")
            _integer(term["coefficient"], "constraint coefficient")
    if "allowed_assignments" in spec:
        seen = set()
        for assignment in spec["allowed_assignments"]:
            if set(assignment) != set(identifiers):
                raise ValueError("explicit assignment has wrong unit keys")
            key = tuple(assignment[u] for u in identifiers)
            if key in seen:
                raise ValueError("duplicate explicit assignment")
            seen.add(key)
            for u, option_id in assignment.items():
                if option_id not in lookups[u]:
                    raise ValueError("unknown option in explicit assignment")
    queries = spec["queries"]
    if not queries:
        raise ValueError("at least one query is required")
    _unique([query["id"] for query in queries], "query identifier")
    for query in queries:
        if query["candidate"] not in definitions or query["reference"] not in definitions:
            raise ValueError("query references unknown definition")
        rule = query["rule"]
        if rule["kind"] in ("highest_k", "lowest_k"):
            k = _integer(rule["k"], "quota")
            if not 0 <= k <= len(units):
                raise ValueError("quota outside unit range")
        elif rule["kind"] == "below":
            _rational(rule["threshold"], "threshold")
        else:
            raise ValueError("unknown selection rule")
        if _rational(query["cost_fp"], "cost_fp") <= 0:
            raise ValueError("cost_fp must be positive")
        if _rational(query["cost_fn"], "cost_fn") <= 0:
            raise ValueError("cost_fn must be positive")
    return lookups


def _feasible(spec, counts):
    for constraint in spec.get("constraints", []):
        lhs = sum(term["coefficient"] * counts[term["unit"]][term["state"]]
                  for term in constraint["terms"])
        rhs = constraint["rhs"]
        relation = constraint["relation"]
        if relation == "eq" and lhs != rhs:
            return False
        if relation == "le" and lhs > rhs:
            return False
        if relation == "ge" and lhs < rhs:
            return False
    return True


def _assignments(spec, lookups):
    units = spec["units"]
    if "allowed_assignments" in spec:
        for mapping in spec["allowed_assignments"]:
            yield tuple(lookups[unit["id"]][mapping[unit["id"]]] for unit in units)
    else:
        yield from itertools.product(*(unit["options"] for unit in units))


def _select(spec, numerators, rule):
    identifiers = [unit["id"] for unit in spec["units"]]
    denominators = {unit["id"]: unit["denominator"] for unit in spec["units"]}
    if rule["kind"] == "below":
        threshold = Fraction(rule["threshold"])
        return sorted(u for u in identifiers
                      if numerators[u] * threshold.denominator <
                      threshold.numerator * denominators[u])
    priority = {u: index for index, u in enumerate(spec["priority"])}
    highest = rule["kind"] == "highest_k"

    def compare(u, v):
        cross = numerators[u] * denominators[v] - numerators[v] * denominators[u]
        if cross:
            sign = 1 if cross > 0 else -1
            return -sign if highest else sign
        return (priority[u] > priority[v]) - (priority[u] < priority[v])

    selected = sorted(identifiers, key=cmp_to_key(compare))[:rule["k"]]
    return sorted(selected)


def _query_result(spec, counts, query, numerator_cache=None):
    if numerator_cache is None:
        numerator_cache = {}
    selections = []
    rate_maps = []
    for definition in (query["candidate"], query["reference"]):
        if definition not in numerator_cache:
            numerator_cache[definition] = {
                unit["id"]: sum(counts[unit["id"]][state]
                                for state in spec["definitions"][definition])
                for unit in spec["units"]
            }
        numerators = numerator_cache[definition]
        selections.append(_select(spec, numerators, query["rule"]))
        rate_maps.append({unit["id"]: str(Fraction(numerators[unit["id"]], unit["denominator"]))
                          for unit in spec["units"]})
    candidate, reference = selections
    fp = sorted(set(candidate) - set(reference))
    fn = sorted(set(reference) - set(candidate))
    loss = Fraction(query["cost_fp"]) * len(fp) + Fraction(query["cost_fn"]) * len(fn)
    return {
        "candidate": candidate, "reference": reference, "fp": fp, "fn": fn,
        "loss": str(loss), "rates_candidate": rate_maps[0], "rates_reference": rate_maps[1]
    }


def validate_witness(spec, query_id, witness):
    """Validate one supplied common-world witness, raising ValueError on failure."""
    lookups = validate_spec(spec)
    query = next((q for q in spec["queries"] if q["id"] == query_id), None)
    if query is None:
        raise ValueError("unknown witness query")
    units = spec["units"]
    assignment = witness.get("assignment")
    if not isinstance(assignment, list) or len(assignment) != len(units):
        raise ValueError("witness assignment has wrong dimension")
    mapping = dict(zip((unit["id"] for unit in units), assignment))
    counts = {}
    for unit in units:
        u = unit["id"]
        option_id = mapping[u]
        if option_id not in lookups[u]:
            raise ValueError("witness uses an unavailable local option")
        counts[u] = lookups[u][option_id]["counts"]
    if "allowed_assignments" in spec and mapping not in spec["allowed_assignments"]:
        raise ValueError("witness tuple is outside the explicit common domain")
    if not _feasible(spec, counts):
        raise ValueError("witness violates a joint constraint")
    if witness.get("counts") != counts:
        raise ValueError("witness category counts do not match its assignment")
    expected = _query_result(spec, counts, query)
    for field in ("candidate", "reference", "fp", "fn", "loss", "rates_candidate", "rates_reference"):
        if witness.get(field) != expected[field]:
            raise ValueError(f"witness {field} does not reproduce")
    return {"valid": True, "query_id": query_id, "loss": expected["loss"]}


def reconstruct_assignment(spec, query_id, assignment):
    """Rebuild an independently checked full witness from an option tuple."""
    lookups = validate_spec(spec)
    units = spec["units"]
    if not isinstance(assignment, list) or len(assignment) != len(units):
        raise ValueError("assignment has wrong dimension")
    mapping = dict(zip((unit["id"] for unit in units), assignment))
    counts = {}
    for unit in units:
        uid = unit["id"]
        if mapping[uid] not in lookups[uid]:
            raise ValueError("assignment uses an unavailable option")
        counts[uid] = lookups[uid][mapping[uid]]["counts"]
    if "allowed_assignments" in spec and mapping not in spec["allowed_assignments"]:
        raise ValueError("assignment outside explicit common domain")
    if not _feasible(spec, counts):
        raise ValueError("assignment violates joint constraint")
    query = next((q for q in spec["queries"] if q["id"] == query_id), None)
    if query is None:
        raise ValueError("unknown query")
    return {"assignment": assignment, "counts": counts, **_query_result(spec, counts, query)}


def reference(spec, max_assignments=100000, max_seconds=30.0):
    """Enumerate the complete supplied finite domain and return exact summaries.

    The cap applies to tuples examined before joint constraints; a timeout or
    cap breach is an exception, never a partial result labelled exact.
    """
    started = time.perf_counter()
    lookups = validate_spec(spec)
    n_units = len(spec["units"])
    if "allowed_assignments" in spec:
        domain_size = len(spec["allowed_assignments"])
    else:
        domain_size = 1
        for unit in spec["units"]:
            domain_size *= len(unit["options"])
    if domain_size > max_assignments:
        raise ValueError(f"assignment cap exceeded: {domain_size}>{max_assignments}")
    aggregate = {}
    for query in spec["queries"]:
        aggregate[query["id"]] = {
            "losses": set(), "witnesses": {},
            "possible": {field: set() for field in ("candidate", "reference", "fp", "fn")},
            "guaranteed": {field: None for field in ("candidate", "reference", "fp", "fn")}
        }
    examined = 0
    feasible = 0
    digest = hashlib.sha256()
    for options in _assignments(spec, lookups):
        examined += 1
        if time.perf_counter() - started > max_seconds:
            raise TimeoutError("exact reference time limit exceeded before completion")
        counts = {unit["id"]: option["counts"] for unit, option in zip(spec["units"], options)}
        if not _feasible(spec, counts):
            continue
        feasible += 1
        assignment = [option["id"] for option in options]
        numerator_cache = {}
        digest_record = {"assignment": assignment, "queries": {}}
        for query in spec["queries"]:
            qid = query["id"]
            result = _query_result(spec, counts, query, numerator_cache)
            item = aggregate[qid]
            loss = Fraction(result["loss"])
            item["losses"].add(loss)
            if loss not in item["witnesses"]:
                item["witnesses"][loss] = {"assignment": assignment, "counts": counts, **result}
            for field in ("candidate", "reference", "fp", "fn"):
                members = set(result[field])
                item["possible"][field].update(members)
                prior = item["guaranteed"][field]
                item["guaranteed"][field] = members if prior is None else prior & members
            digest_record["queries"][qid] = {field: result[field] for field in ("candidate", "reference", "loss")}
        digest.update((json.dumps(digest_record, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
    if not feasible:
        raise ValueError("empty feasible joint domain")
    output = {
        "schema_version": SCHEMA_VERSION,
        "scenario_id": spec["scenario_id"],
        "method": "independent explicit enumeration with integer cross-product ordering",
        "domain_tuples_examined": examined,
        "feasible_world_count": feasible,
        "infeasible_tuple_count": examined - feasible,
        "world_query_digest_sha256": digest.hexdigest(),
        "queries": {},
    }
    for qid, item in aggregate.items():
        losses = sorted(item["losses"])
        output["queries"][qid] = {
            "loss_values": [str(loss) for loss in losses],
            "normalised_loss_values": [str(loss / n_units) for loss in losses],
            "min_loss": str(losses[0]), "max_loss": str(losses[-1]),
            "interval_hull": [str(losses[0]), str(losses[-1])],
            "interval_hull_is_attainability_claim": False,
            "witnesses": {str(loss): item["witnesses"][loss] for loss in losses},
            "possible": {field: sorted(values) for field, values in item["possible"].items()},
            "guaranteed": {field: sorted(values) for field, values in item["guaranteed"].items()},
        }
    output["runtime_seconds"] = time.perf_counter() - started
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--max-assignments", type=int, default=100000)
    parser.add_argument("--max-seconds", type=float, default=30.0)
    arguments = parser.parse_args()
    spec = json.loads(arguments.spec.read_text(encoding="utf-8"))
    result = reference(spec, arguments.max_assignments, arguments.max_seconds)
    text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if arguments.out:
        arguments.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
