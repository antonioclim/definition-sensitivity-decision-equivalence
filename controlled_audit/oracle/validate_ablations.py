"""Independent reconstruction of both information ablations and their witnesses.

No production-auditor source is imported or inspected. Rectangle possibilities
are checked by exact pairwise ordering conditions represented as bit masks.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
import time
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
from independent_reference import (
    _assignments, _feasible, _select, reconstruct_assignment, validate_spec,
)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rule_key(rule):
    return json.dumps(rule, sort_keys=True, separators=(",", ":"))


def reconstruct_images_and_bounds(spec, deadline=None):
    lookups = validate_spec(spec)
    identifiers = [unit["id"] for unit in spec["units"]]
    definition_names = list(spec["definitions"])
    definitions = spec["definitions"]
    definitions_rules = {}
    for query in spec["queries"]:
        for definition in (query["candidate"], query["reference"]):
            definitions_rules[definition, _rule_key(query["rule"])] = query["rule"]
    images = {key: set() for key in definitions_rules}
    vectors = {definition: set() for definition in definitions}
    minima = {definition: None for definition in definitions}
    maxima = {definition: None for definition in definitions}
    feasible = 0
    for options in _assignments(spec, lookups):
        if deadline is not None and time.perf_counter() > deadline:
            raise TimeoutError("independent ablation case time cap exceeded")
        counts = {unit["id"]: option["counts"] for unit, option in zip(spec["units"], options)}
        if not _feasible(spec, counts):
            continue
        feasible += 1
        numerators = {
            definition: {uid: sum(counts[uid][state] for state in definitions[definition])
                         for uid in identifiers} for definition in definition_names
        }
        for definition in definition_names:
            vector = tuple(numerators[definition][uid] for uid in identifiers)
            vectors[definition].add(vector)
            if minima[definition] is None:
                minima[definition] = list(vector)
                maxima[definition] = list(vector)
            else:
                minima[definition] = [min(x, y) for x, y in zip(minima[definition], vector)]
                maxima[definition] = [max(x, y) for x, y in zip(maxima[definition], vector)]
        for key, rule in definitions_rules.items():
            images[key].add(tuple(_select(spec, numerators[key[0]], rule)))
    if not feasible:
        raise ValueError("empty feasible joint domain")
    bounds = {}
    for definition in definition_names:
        bounds[definition] = {
            "lower": {unit["id"]: str(Fraction(value, unit["denominator"]))
                      for unit, value in zip(spec["units"], minima[definition])},
            "upper": {unit["id"]: str(Fraction(value, unit["denominator"]))
                      for unit, value in zip(spec["units"], maxima[definition])},
        }
    return images, {name: len(values) for name, values in vectors.items()}, bounds


def rectangle_selected_sets(spec, bounds, rule, set_cap=100000, deadline=None):
    """All selected sets of the independent closed coordinate rectangle.

    For highest-k, put selected scores at their upper endpoints and excluded
    scores at their lower endpoints. A set is feasible iff every selected unit
    precedes every excluded unit, using the fixed priority at equality. These
    are necessary pairwise conditions and this single endpoint vector proves
    sufficiency. Lowest-k reverses endpoints. The implementation uses the
    equivalent set-containment test for pairwise-violation bit masks.
    """
    identifiers = [unit["id"] for unit in spec["units"]]
    n = len(identifiers)
    priority = {uid: rank for rank, uid in enumerate(spec["priority"])}
    lower = [Fraction(bounds["lower"][uid]) for uid in identifiers]
    upper = [Fraction(bounds["upper"][uid]) for uid in identifiers]
    if rule["kind"] == "below":
        threshold = Fraction(rule["threshold"])
        forced = [uid for i, uid in enumerate(identifiers) if upper[i] < threshold]
        optional = [uid for i, uid in enumerate(identifiers) if lower[i] < threshold <= upper[i]]
        if 2 ** len(optional) > set_cap:
            raise ValueError("rectangle selected-set cap exceeded")
        return {tuple(sorted(forced + [uid for uid, keep in zip(optional, bits) if keep]))
                for bits in itertools.product((False, True), repeat=len(optional))}
    k = rule["k"]
    if math.comb(n, k) > 1000000:
        raise ValueError("independent rectangle checker combination scope exceeded")
    highest = rule["kind"] == "highest_k"
    selected_extreme = upper if highest else lower
    excluded_extreme = lower if highest else upper
    violations = []
    for i, uid in enumerate(identifiers):
        mask = 0
        for j, vid in enumerate(identifiers):
            if i == j:
                continue
            selected = selected_extreme[i]
            excluded = excluded_extreme[j]
            succeeds = selected > excluded if highest else selected < excluded
            if selected == excluded:
                succeeds = priority[uid] < priority[vid]
            if not succeeds:
                mask |= 1 << j
        violations.append(mask)
    possibilities = set()
    all_mask = (1 << n) - 1
    for indices in itertools.combinations(range(n), k):
        if deadline is not None and time.perf_counter() > deadline:
            raise TimeoutError("independent rectangle check time cap exceeded")
        selected_mask = sum(1 << i for i in indices)
        excluded_mask = all_mask ^ selected_mask
        if all(not (violations[i] & excluded_mask) for i in indices):
            possibilities.add(tuple(sorted(identifiers[i] for i in indices)))
            if len(possibilities) > set_cap:
                raise ValueError("rectangle selected-set cap exceeded")
    return possibilities


def spectrum(candidate_sets, reference_sets, cost_fp, cost_fn, pair_cap=1000000):
    if len(candidate_sets) * len(reference_sets) > pair_cap:
        raise ValueError("selected-set pair cap exceeded")
    c_fp, c_fn = Fraction(cost_fp), Fraction(cost_fn)
    values = set()
    for candidate in candidate_sets:
        c = set(candidate)
        for reference in reference_sets:
            r = set(reference)
            values.add(c_fp*len(c-r) + c_fn*len(r-c))
    return [str(value) for value in sorted(values)]


def _rate_selection(spec, rates, rule):
    values = {uid: Fraction(value) for uid, value in rates.items()}
    expected_ids = {unit["id"] for unit in spec["units"]}
    if set(values) != expected_ids:
        raise AssertionError("ablation rate vector has incorrect unit keys")
    selection_spec = {"units": [{"id": unit["id"], "denominator": values[unit["id"]].denominator}
                                for unit in spec["units"]], "priority": spec["priority"]}
    return _select(selection_spec, {uid: value.numerator for uid, value in values.items()}, rule)


def validate_case(spec, production, max_seconds=30.0):
    started = time.perf_counter()
    deadline = started + max_seconds
    images, vector_counts, bounds = reconstruct_images_and_bounds(spec, deadline)
    if production["rate_bounds"] != bounds:
        raise AssertionError("rate bounds differ from independently enumerated bounds")
    if production["definition_vector_counts"] != vector_counts:
        raise AssertionError("complete vector counts differ")
    totals = {"vector_product_loss_witnesses": 0, "rectangle_loss_witnesses": 0,
              "full_ablation_spectra_compared": 0, "source_assignment_checks": 0}
    query_records = {}
    rectangle_cache = {}
    for query in spec["queries"]:
        if time.perf_counter() > deadline:
            raise TimeoutError("independent ablation case time cap exceeded")
        qid = query["id"]
        actual = production["queries"][qid]
        rule = query["rule"]
        keys = [(query[side], _rule_key(rule)) for side in ("candidate", "reference")]
        vector_sets = [images[key] for key in keys]
        rectangle_sets = []
        for key in keys:
            if key not in rectangle_cache:
                rectangle_cache[key] = rectangle_selected_sets(spec, bounds[key[0]], rule, deadline=deadline)
            rectangle_sets.append(rectangle_cache[key])
        for side, sets in zip(("candidate", "reference"), vector_sets):
            sources = actual[f"{side}_selected_set_sources"]
            if {tuple(source["selected"]) for source in sources} != sets:
                raise AssertionError(f"{qid}/{side}: selected-set source image incomplete")
        expected_product = spectrum(*vector_sets, query["cost_fp"], query["cost_fn"])
        expected_rectangle = spectrum(*rectangle_sets, query["cost_fp"], query["cost_fn"])
        for ablation_key, expected_losses, source_sets, witness_counter in (
            ("vector_product_ablation", expected_product, vector_sets, "vector_product_loss_witnesses"),
            ("coordinate_rectangle_ablation", expected_rectangle, rectangle_sets, "rectangle_loss_witnesses"),
        ):
            ablation = actual[ablation_key]
            if ablation["losses"] != expected_losses:
                raise AssertionError(f"{qid}/{ablation_key}: full spectrum differs")
            if ablation["normalised_losses"] != [str(Fraction(loss)/len(spec["units"])) for loss in expected_losses]:
                raise AssertionError("ablation normalised spectrum differs")
            if ablation["candidate_selected_set_count"] != len(source_sets[0]) or ablation["reference_selected_set_count"] != len(source_sets[1]):
                raise AssertionError("ablation selected-set count differs")
            if ablation["selected_set_pair_count"] != len(source_sets[0])*len(source_sets[1]):
                raise AssertionError("ablation selected-set pair count differs")
            if set(ablation["loss_witnesses"]) != set(expected_losses):
                raise AssertionError("ablation loss-witness coverage differs")
            expected_extra = sorted(set(map(Fraction, expected_losses))-set(map(Fraction, actual["losses"])))
            if ablation["extra_losses_relative_to_common"] != list(map(str, expected_extra)):
                raise AssertionError("ablation extra-loss claim differs")
            totals["full_ablation_spectra_compared"] += 1
            for loss, witness in ablation["loss_witnesses"].items():
                if witness["joint_categorical_feasibility_claimed"] is not False:
                    raise AssertionError("ablation witness wrongly claims common categorical feasibility")
                for side in ("candidate", "reference"):
                    rates = witness[f"rates_{side}"]
                    selected = _rate_selection(spec, rates, rule)
                    if witness[side] != selected:
                        raise AssertionError("ablation witness selection does not reproduce")
                    if ablation_key == "vector_product_ablation":
                        rebuilt = reconstruct_assignment(spec, qid, witness[f"{side}_source_assignment"])
                        if rates != rebuilt[f"rates_{side}"] or selected != rebuilt[side]:
                            raise AssertionError("vector-product source assignment does not reproduce")
                        totals["source_assignment_checks"] += 1
                    else:
                        definition_bounds = bounds[query[side]]
                        for uid, value in rates.items():
                            if not Fraction(definition_bounds["lower"][uid]) <= Fraction(value) <= Fraction(definition_bounds["upper"][uid]):
                                raise AssertionError("rectangle witness falls outside coordinate interval")
                fp = sorted(set(witness["candidate"])-set(witness["reference"]))
                fn = sorted(set(witness["reference"])-set(witness["candidate"]))
                reconstructed_loss = Fraction(query["cost_fp"])*len(fp) + Fraction(query["cost_fn"])*len(fn)
                if witness["fp"] != fp or witness["fn"] != fn or witness["loss"] != loss or str(reconstructed_loss) != loss:
                    raise AssertionError("ablation witness FP/FN or loss does not reproduce")
                totals[witness_counter] += 1
        rect = actual["coordinate_rectangle_ablation"]
        expected_extra = sorted(set(map(Fraction, expected_rectangle))-set(map(Fraction, expected_product)))
        if rect["extra_losses_relative_to_vector_product"] != list(map(str, expected_extra)):
            raise AssertionError("rectangle versus vector-product extra-loss claim differs")
        if not set(actual["losses"]) <= set(expected_product) <= set(expected_rectangle):
            raise AssertionError("information-ablation nesting fails")
        query_records[qid] = {"common_losses": actual["losses"], "vector_product_losses": expected_product,
                              "rectangle_losses": expected_rectangle}
    return {"status": "PASS", "totals": totals, "queries": query_records,
            "runtime_seconds": time.perf_counter()-started}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--engine-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--total-seconds", type=float, default=900.0)
    parser.add_argument("--case-seconds", type=float, default=30.0)
    args = parser.parse_args()
    index = json.loads(args.index.read_text(encoding="utf-8"))
    started = time.perf_counter()
    report = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "input_index_sha256": sha256(args.index), "validator_source_sha256": sha256(Path(__file__)),
        "oracle_source_sha256": sha256(Path(__file__).with_name("independent_reference.py")),
        "independence": "Original scenario JSON and production result JSON only; no production implementation imported or inspected.",
        "method": "Independent finite-world reconstruction for vector images and bounds; exact pairwise bit-mask feasibility for closed coordinate-rectangle selected sets.",
        "limits": "Rectangle checker considers at most 1,000,000 quota subsets, returns at most 100,000 sets and compares at most 1,000,000 selected-set pairs.",
        "interpretation": "Ablation witnesses certify their declared relaxed domains. They do not certify a common feasible categorical world.",
        "case_time_cap_seconds": args.case_seconds, "total_time_cap_seconds": args.total_seconds,
        "planned_cases": len(index["scenarios"]), "cases": [],
    }
    for sequence, item in enumerate(index["scenarios"]):
        record = {"scenario_id": item["scenario_id"], "sequence": sequence}
        try:
            remaining = args.total_seconds - (time.perf_counter()-started)
            if remaining <= 0:
                raise TimeoutError("independent ablation batch budget exhausted; case not started")
            source = Path(item["path"])
            if not source.is_absolute():
                source = args.index.parent/source
            result_path = args.engine_dir/f"audit_{sequence:04d}.json"
            spec = json.loads(source.read_text(encoding="utf-8"))
            production = json.loads(result_path.read_text(encoding="utf-8"))
            record.update(validate_case(spec, production, max_seconds=min(args.case_seconds, remaining)))
        except Exception as error:
            record.update(status="FAIL", error_type=type(error).__name__, error=str(error))
        report["cases"].append(record)
        if (sequence+1) % 100 == 0:
            print(json.dumps({"checked_positions": sequence+1, "planned": len(index["scenarios"]),
                              "elapsed_seconds": round(time.perf_counter()-started, 3)}), flush=True)
    report.update(passed_cases=sum(case["status"] == "PASS" for case in report["cases"]),
                  failed_cases=sum(case["status"] == "FAIL" for case in report["cases"]),
                  elapsed_seconds=time.perf_counter()-started)
    report["status"] = "PASS" if not report["failed_cases"] else "FAIL"
    report["totals"] = {key: sum(case.get("totals", {}).get(key, 0) for case in report["cases"])
                        for key in ("vector_product_loss_witnesses", "rectangle_loss_witnesses", "full_ablation_spectra_compared", "source_assignment_checks")}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("status", "planned_cases", "passed_cases", "failed_cases", "totals", "elapsed_seconds")}))


if __name__ == "__main__":
    main()
